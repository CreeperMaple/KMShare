"""Custom controls for the dark settings window: a sliding on/off switch and a
speed slider that never jumps by a big chunk. Drawn with Pillow at 4x and
downsampled, because the Tk canvas has no anti-aliasing on Windows."""
import tkinter as tk
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageTk

from . import theme

SS = 4  # supersampling factor


def _rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a: str, b: str, t: float):
    ca, cb = _rgb(a), _rgb(b)
    return tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


class ToggleSwitch(tk.Label):
    """Pill-shaped switch bound to a BooleanVar. Click, Space or Enter toggles it."""

    FRAMES = 6  # slide animation steps

    def __init__(self, parent, th: theme.Theme, variable: tk.BooleanVar,
                 command: Optional[Callable[[], None]] = None, bg: str = theme.BG):
        super().__init__(parent, bg=bg, bd=0, cursor="hand2", takefocus=1,
                         highlightthickness=th.px(1.5), highlightcolor=theme.ACCENT,
                         highlightbackground=bg)
        self._var = variable
        self._command = command
        self._enabled = True
        w, h = th.px(40), th.px(22)
        self._frames = {en: [self._render(w, h, i / (self.FRAMES - 1), en, bg)
                             for i in range(self.FRAMES)] for en in (True, False)}
        self._pos = self.FRAMES - 1 if variable.get() else 0
        self._anim = None
        self._show()
        for seq in ("<Button-1>", "<space>", "<Return>"):
            self.bind(seq, self._toggle)
        variable.trace_add("write", lambda *_: self._animate())

    @staticmethod
    def _render(w, h, t, enabled, bg):
        W, H = w * SS, h * SS
        img = Image.new("RGB", (W, H), _rgb(bg))
        d = ImageDraw.Draw(img)
        off_track, on_track = "#3A414D", theme.ACCENT
        track = _mix(off_track, on_track, t)
        knob = _mix("#C9CED6", "#FFFFFF", t)
        if not enabled:
            track = _mix(bg, "#" + "".join(f"{c:02x}" for c in track), 0.45)
            knob = _mix(bg, "#" + "".join(f"{c:02x}" for c in knob), 0.45)
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, fill=track)
        pad = int(H * 0.16)
        r = H // 2 - pad
        cx = int(pad + r + (W - 2 * (pad + r)) * t)
        d.ellipse((cx - r, H // 2 - r, cx + r, H // 2 + r), fill=knob)
        return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))

    def _show(self):
        self.config(image=self._frames[self._enabled][self._pos])

    def _toggle(self, _evt=None):
        if not self._enabled:
            return "break"
        self.focus_set()
        self._var.set(not self._var.get())
        if self._command:
            self._command()
        return "break"

    def _animate(self):
        target = self.FRAMES - 1 if self._var.get() else 0
        if self._anim:
            self.after_cancel(self._anim)
            self._anim = None
        if self._pos == target:
            self._show()
            return
        self._pos += 1 if target > self._pos else -1
        self._show()
        self._anim = self.after(16, self._animate)

    def set_enabled(self, enabled: bool):
        self._enabled = enabled
        self.config(cursor="hand2" if enabled else "arrow")
        self._show()


class StepSlider(tk.Canvas):
    """Horizontal slider. Drag the knob for continuous changes (snapped to `step`);
    clicking the track, the mouse wheel and the arrow keys move exactly one step."""

    def __init__(self, parent, th: theme.Theme, *, from_: float, to: float, step: float,
                 value: float, width: int, on_change: Callable[[float], None],
                 on_commit: Callable[[float], None], bg: str = theme.BG):
        h = th.px(26)
        super().__init__(parent, width=width, height=h, bg=bg, bd=0, highlightthickness=0,
                         takefocus=1, cursor="hand2")
        self._th, self._bg = th, bg
        self._lo, self._hi, self._step = from_, to, step
        self._width, self._height = width, h
        self._r = th.px(8)                 # knob radius
        self._value = value
        self._on_change, self._on_commit = on_change, on_commit
        self._dragging = False
        self._focused = False
        self._img = None
        self._item = self.create_image(0, 0, anchor="nw")
        self._draw()
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Left>", lambda e: self.nudge(-1))
        self.bind("<Right>", lambda e: self.nudge(1))
        self.bind("<Down>", lambda e: self.nudge(-1))
        self.bind("<Up>", lambda e: self.nudge(1))
        self.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.bind("<FocusOut>", lambda e: self._set_focus(False))

    # ---- geometry ----------------------------------------------------------
    def _x_of(self, v):
        span = self._width - 2 * self._r - 2
        return self._r + 1 + span * (v - self._lo) / (self._hi - self._lo)

    def _v_of(self, x):
        span = self._width - 2 * self._r - 2
        v = self._lo + (x - self._r - 1) / span * (self._hi - self._lo)
        return self._snap(v)

    def _snap(self, v):
        v = round(round((v - self._lo) / self._step) * self._step + self._lo, 2)
        return max(self._lo, min(self._hi, v))

    # ---- drawing -----------------------------------------------------------
    def _draw(self):
        W, H, S = self._width * SS, self._height * SS, SS
        img = Image.new("RGB", (W, H), _rgb(self._bg))
        d = ImageDraw.Draw(img)
        cy = H // 2
        th = int(self._th.px(4) * S)
        kx = int(self._x_of(self._value) * S)
        x0, x1 = (self._r + 1) * S, W - (self._r + 1) * S
        d.rounded_rectangle((x0, cy - th // 2, x1, cy + th // 2), radius=th // 2,
                            fill=_rgb(theme.BORDER))
        d.rounded_rectangle((x0, cy - th // 2, kx, cy + th // 2), radius=th // 2,
                            fill=_rgb(theme.ACCENT))
        r = self._r * S
        if self._focused:
            ring = r + self._th.px(3) * S
            d.ellipse((kx - ring, cy - ring, kx + ring, cy + ring),
                      fill=_mix(self._bg, theme.ACCENT, 0.35))
        d.ellipse((kx - r, cy - r, kx + r, cy + r), fill=_rgb("#FFFFFF"))
        inner = int(r * 0.45)
        d.ellipse((kx - inner, cy - inner, kx + inner, cy + inner), fill=_rgb(theme.ACCENT))
        self._img = ImageTk.PhotoImage(img.resize((self._width, self._height), Image.LANCZOS))
        self.itemconfig(self._item, image=self._img)

    # ---- value -------------------------------------------------------------
    def get(self) -> float:
        return self._value

    def set(self, v: float, *, notify=False, commit=False):
        v = max(self._lo, min(self._hi, round(v, 2)))
        changed = v != self._value
        self._value = v
        self._draw()
        if changed and notify:
            self._on_change(v)
        if commit:
            self._on_commit(v)

    # ---- interaction -------------------------------------------------------
    def _press(self, e):
        self.focus_set()
        if abs(e.x - self._x_of(self._value)) <= self._r + self._th.px(4):
            self._dragging = True          # grabbed the knob
        else:
            self.nudge(1 if e.x > self._x_of(self._value) else -1)
        return "break"

    def _drag(self, e):
        if self._dragging:
            self.set(self._v_of(e.x), notify=True)

    def _release(self, _e):
        if self._dragging:
            self._dragging = False
            self._on_commit(self._value)

    def _wheel(self, e):
        self.nudge(1 if e.delta > 0 else -1)
        return "break"

    def nudge(self, direction):
        self.set(self._snap(self._value + direction * self._step), notify=True, commit=True)
        return "break"

    def _set_focus(self, focused):
        self._focused = focused
        self._draw()
