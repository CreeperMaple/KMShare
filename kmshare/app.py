"""Small tkinter window: status, on/off switch and settings. Closing it ends the program."""
import ctypes
import logging
import os
import queue
import tkinter as tk
from tkinter import ttk

from . import i18n, keymap, settings as settings_mod, theme
from .paths import ICON_PATH, LOG_PATH, ensure_data_dir
from .i18n import t
from .guide import GuideWindow
from .widgets import StepSlider, ToggleSwitch
from .ble_hid import ADVERTISING, CONNECTED, ERROR, RADIO_OFF, BleHid
from .switcher import IPAD, Switcher
from .ipad_window import IpadWindow
from .winhook import InputHook, WinGeometry, set_dpi_aware

WINDOW_TITLES = [i18n.STRINGS[lang]["title"] for lang in i18n.STRINGS]   # for finding a running copy
MUTEX_NAME = "Local\\KMShare.SingleInstance"

# full-width digits/points (and 。) typed with an IME -> ASCII
FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９．。，", "0123456789...")

STATUS_TEXT = {   # BLE status -> (text key, dot colour)
    None: ("status_starting", theme.MUTED),
    RADIO_OFF: ("status_radio_off", theme.RED),
    ADVERTISING: ("status_advertising", theme.AMBER),
    CONNECTED: ("status_connected", theme.GREEN),
    ERROR: ("status_error", theme.RED),
}


class App:
    def __init__(self):
        self.cfg = settings_mod.load()
        i18n.set_language(self.cfg.language or i18n.system_language())
        self.events: "queue.Queue[tuple]" = queue.Queue()   # worker threads -> GUI

        self.ble = BleHid(on_status=lambda s: self.events.put(("status", s)),
                          on_device=lambda n: self.events.put(("device", n)))
        self.switcher = Switcher(
            WinGeometry(), self.ble,
            edge=self.cfg.edge, hotkey_mods=self.cfg.hotkey_mods, hotkey_vk=self.cfg.hotkey_vk,
            speed=self.cfg.speed, enabled=self.cfg.enabled,
            toggle_mods=self.cfg.toggle_mods, toggle_vk=self.cfg.toggle_vk,
            on_change=lambda m: self.events.put(("mode", m)),
            on_toggle=lambda on: self.events.put(("toggled", on)))
        self._recording = None   # "return" / "toggle" while capturing a hotkey
        # the connected device's entry in Alt+Tab
        self.ipad_window = IpadWindow(self.switcher, self.device_name, t("window_caption"))
        self.switcher.focus = self.ipad_window
        self.switcher.configure(edge_enabled=self.cfg.edge_enabled)
        self.hook = InputHook(self.switcher, self.ipad_window)

        self.root = tk.Tk()
        self.root.title(t("title"))
        if ICON_PATH.exists():
            self.root.iconbitmap(default=str(ICON_PATH))   # also used by the help window
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.theme = theme.Theme(self.root)
        self.guide = GuideWindow(self)
        # Tk does not take focus away when you click empty space; do it so the
        # number box commits, drops its highlight and gives the IME back.
        self.root.bind_all("<Button-1>", self._click_away, add="+")
        self.main = None
        self._build()
        self.theme.dark_title_bar()
        if not self.cfg.device_name:          # never connected anything: show how
            self.root.after(300, self.guide.show)

        self.ble.start()
        self.hook.start()
        self.root.after(50, self._pump)

    # ---- layout ------------------------------------------------------------
    def _build(self):
        px = self.theme.px
        self.main = f = ttk.Frame(self.root, padding=px(20))
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(1, weight=1)

        # Status block: which machine the keyboard and mouse control right now.
        panel = ttk.Frame(f, style="Panel.TFrame", padding=(px(18), px(14)))
        panel.grid(row=0, column=0, columnspan=2, sticky="ew")
        sf = ttk.Frame(panel, style="Panel.TFrame")
        sf.pack(anchor="w")
        self.dot = tk.Label(sf, text="●", bg=theme.PANEL, font=self.theme.small)
        self.dot.pack(side="left", padx=(0, px(6)))
        self.status_lbl = ttk.Label(sf, style="Panel.TLabel")
        self.status_lbl.pack(side="left")
        ttk.Label(panel, text=t("controlling"), style="PanelMuted.TLabel").pack(
            anchor="w", pady=(px(12), 0))
        self.mode_lbl = ttk.Label(panel, text=t("pc"), style="Hero.TLabel")
        self.mode_lbl.pack(anchor="w")

        row_pad = (px(12), 0)
        self.enabled_var = tk.BooleanVar(value=self.cfg.enabled)
        ttk.Label(f, text=t("master")).grid(row=1, column=0, sticky="w", pady=(px(18), 0))
        ToggleSwitch(f, self.theme, self.enabled_var, command=self._on_enabled).grid(
            row=1, column=1, sticky="w", pady=(px(18), 0))

        ttk.Label(f, text=t("edge_switch")).grid(row=2, column=0, sticky="w", pady=row_pad)
        ef = ttk.Frame(f)
        ef.grid(row=2, column=1, sticky="w", pady=row_pad)
        self.edge_on_var = tk.BooleanVar(value=self.cfg.edge_enabled)
        ToggleSwitch(ef, self.theme, self.edge_on_var,
                     command=self._on_edge_enabled).pack(side="left")
        self.edge_var = tk.StringVar(value=i18n.edge_labels()[self.cfg.edge])
        self.edge_combo = ttk.Combobox(ef, textvariable=self.edge_var, state="readonly", width=7,
                                       values=list(i18n.edge_labels().values()), font=self.theme.body)
        self.edge_combo.pack(side="left", padx=(px(12), 0))
        self.edge_combo.bind("<<ComboboxSelected>>", self._on_edge)
        self._sync_edge_combo()

        ttk.Label(f, text=t("return_hotkey")).grid(row=3, column=0, sticky="w", pady=row_pad)
        self.hotkey_btn = ttk.Button(f, command=lambda: self._on_record_hotkey("return"), width=20)
        self.hotkey_btn.grid(row=3, column=1, sticky="w", pady=row_pad)

        ttk.Label(f, text=t("toggle_hotkey")).grid(row=4, column=0, sticky="w", pady=row_pad)
        self.toggle_btn = ttk.Button(f, command=lambda: self._on_record_hotkey("toggle"), width=20)
        self.toggle_btn.grid(row=4, column=1, sticky="w", pady=row_pad)
        self._show_hotkey()

        ttk.Label(f, text=t("speed")).grid(row=5, column=0, sticky="w", pady=row_pad)
        sp = ttk.Frame(f)
        sp.grid(row=5, column=1, sticky="w", pady=row_pad)
        self.speed_slider = StepSlider(
            sp, self.theme, from_=settings_mod.SPEED_MIN, to=settings_mod.SPEED_MAX,
            step=settings_mod.SPEED_STEP, value=self.cfg.speed, width=px(190),
            on_change=self._on_speed_change, on_commit=self._on_speed_commit)
        self.speed_slider.pack(side="left")
        self.speed_text = tk.StringVar(value=f"{self.cfg.speed:.2f}")
        self.speed_entry = ttk.Entry(sp, textvariable=self.speed_text, width=5,
                                     justify="center", font=self.theme.body)
        self.speed_entry.pack(side="left", padx=(px(10), 0))
        self.speed_entry.bind("<Return>", self._on_speed_typed)
        self.speed_entry.bind("<FocusOut>", self._on_speed_focus_out)
        self.speed_entry.bind("<Up>", lambda e: self._nudge_speed(1))
        self.speed_entry.bind("<Down>", lambda e: self._nudge_speed(-1))
        self.speed_entry.bind("<FocusIn>", lambda e: self._set_ime(False), add="+")

        f.columnconfigure(0, minsize=px(150))
        for w in f.grid_slaves(column=0):           # keep long (English) labels off the controls
            if isinstance(w, ttk.Label):
                w.grid_configure(padx=(0, px(16)))
        ttk.Separator(f).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(px(18), px(12)))
        bottom = ttk.Frame(f)
        bottom.grid(row=7, column=0, columnspan=2, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        self.hint = ttk.Label(bottom, style="Muted.TLabel", wraplength=px(370), justify="left")
        self.hint.grid(row=0, column=0, sticky="w")
        # Help sits level with the hint text (both centred in row 0); the language
        # link gets its own row underneath so it never pushes the button up.
        ttk.Button(bottom, text=t("help"), command=self.guide.show).grid(
            row=0, column=1, sticky="e", padx=(px(12), 0))
        # Language is not a setting of the sharing itself, so it lives down here as a
        # small link naming the other language: one click switches.
        other = next(k for k in i18n.LANGUAGES if k != i18n.language())
        lang = ttk.Label(bottom, text=i18n.LANGUAGES[other], style="Link.TLabel", cursor="hand2")
        lang.grid(row=1, column=1, sticky="e", pady=(px(8), 0))
        lang.bind("<Button-1>", lambda e: self._on_language(other))
        lang.bind("<Enter>", lambda e: lang.config(style="LinkHover.TLabel"))
        lang.bind("<Leave>", lambda e: lang.config(style="Link.TLabel"))
        self._refresh()

    # ---- settings handlers -------------------------------------------------
    def _save(self):
        settings_mod.save(self.cfg)

    def _on_enabled(self):
        self.cfg.enabled = self.enabled_var.get()
        self.switcher.set_enabled(self.cfg.enabled)
        self._save()
        self._refresh()

    def _on_edge_enabled(self):
        self.cfg.edge_enabled = self.edge_on_var.get()
        self.switcher.configure(edge_enabled=self.cfg.edge_enabled)
        self._sync_edge_combo()
        self._save()
        self._refresh()

    def _sync_edge_combo(self):
        self.edge_combo.config(state="readonly" if self.cfg.edge_enabled else "disabled")

    def _on_edge(self, _evt=None):
        label = self.edge_var.get()
        self.cfg.edge = next(k for k, v in i18n.edge_labels().items() if v == label)
        self.switcher.configure(edge=self.cfg.edge)
        self._save()
        self._refresh()

    def _on_language(self, lang: str):
        self.cfg.language = lang
        self._save()
        i18n.set_language(lang)
        if self._recording:                       # drop a half-finished hotkey capture
            self._recording = None
            self.switcher.record_hotkey(None)
        guide_open = self.guide.win is not None and self.guide.win.winfo_exists()
        self.guide.close()
        self.root.title(t("title"))
        self.ipad_window.set_name(self.device_name, t("window_caption"))
        self.main.destroy()
        self._build()
        if guide_open:
            self.guide.show()

    def _on_speed_change(self, v):
        """Live while dragging: apply at once, save on release."""
        self.cfg.speed = v
        self.switcher.configure(speed=v)
        self.speed_text.set(f"{v:.2f}")

    def _on_speed_commit(self, v):
        self._on_speed_change(v)
        self._save()

    @staticmethod
    def _set_ime(enabled: bool):
        """A number box needs no IME. With Bopomofo on, '.' is the ㄡ key and never
        reaches the entry. Tk keeps the Win32 keyboard focus on an internal window,
        not on the entry's own HWND, so detach the IME from whatever has focus now,
        and give it back (IACE_DEFAULT) when the box loses focus."""
        try:
            hwnd = ctypes.windll.user32.GetFocus()
            if hwnd:
                ctypes.windll.imm32.ImmAssociateContextEx(ctypes.c_void_p(hwnd), None,
                                                          0x10 if enabled else 0)
        except (AttributeError, OSError):
            pass

    def _on_speed_typed(self, _evt=None):
        raw = self.speed_text.get().strip().translate(FULLWIDTH_DIGITS)
        try:
            v = float(raw)
        except ValueError:
            self.speed_text.set(f"{self.cfg.speed:.2f}")   # not a number: put it back
            return "break"
        v = max(settings_mod.SPEED_MIN, min(settings_mod.SPEED_MAX, round(v, 2)))
        self.speed_slider.set(v)
        self._on_speed_commit(v)
        if _evt is not None and _evt.keysym == "Return":
            self.speed_entry.selection_range(0, "end")
        return "break"

    def _on_speed_focus_out(self, _evt=None):
        # One handler on purpose: _on_speed_typed returns "break", which would stop
        # any further <FocusOut> script bound with add="+".
        self._on_speed_typed()
        self.speed_entry.selection_clear()
        self._set_ime(True)

    def _click_away(self, event):
        if event.widget is not self.speed_entry and self.root.focus_get() is self.speed_entry:
            self.root.focus_set()

    def _nudge_speed(self, direction):
        """Up/Down in the number box: apply what was typed, then move one step."""
        self._on_speed_typed()
        self.speed_slider.nudge(direction)
        self.speed_entry.icursor("end")
        return "break"

    def _on_record_hotkey(self, which):
        self._show_hotkey()
        self._recording = which
        btn = self.hotkey_btn if which == "return" else self.toggle_btn
        btn.config(text=t("press_keys"))
        self.switcher.record_hotkey(lambda mods, vk: self.events.put(("hotkey", mods, vk)))

    def _hotkey_recorded(self, mods, vk):
        which, self._recording = self._recording, None
        mods = [m for m in keymap.MOD_ORDER if m in mods]
        other = ((self.cfg.toggle_mods, self.cfg.toggle_vk) if which == "return"
                 else (self.cfg.hotkey_mods, self.cfg.hotkey_vk))
        error = None
        if not mods:
            error = t("err_no_modifier")
        elif (sorted(mods), vk) == (sorted(other[0]), other[1]):
            error = t("err_same_hotkey")
        if error:
            self._show_hotkey()
            self.hint.config(text=error)
            return
        if which == "return":
            self.cfg.hotkey_mods, self.cfg.hotkey_vk = mods, vk
            self.switcher.configure(hotkey_mods=mods, hotkey_vk=vk)
        else:
            self.cfg.toggle_mods, self.cfg.toggle_vk = mods, vk
            self.switcher.configure(toggle_mods=mods, toggle_vk=vk)
        self._save()
        self._show_hotkey()
        self._refresh()

    def _show_hotkey(self):
        self.hotkey_btn.config(text=keymap.hotkey_label(self.cfg.hotkey_mods, self.cfg.hotkey_vk))
        self.toggle_btn.config(text=keymap.hotkey_label(self.cfg.toggle_mods, self.cfg.toggle_vk))

    # ---- status ------------------------------------------------------------
    def _pump(self):
        changed = False
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            if ev[0] == "status":
                self.switcher.set_connected(ev[1] == CONNECTED)
                changed = True
            elif ev[0] == "mode":
                changed = True
            elif ev[0] == "hotkey":
                self._hotkey_recorded(ev[1], ev[2])
            elif ev[0] == "device":
                if ev[1] != self.cfg.device_name:
                    self.cfg.device_name = ev[1]
                    self._save()
                self.ipad_window.set_name(self.device_name)
                changed = True
            elif ev[0] == "toggled":
                self.cfg.enabled = ev[1]
                self.enabled_var.set(ev[1])
                self._save()
                changed = True
        if changed:
            self._refresh()
        self.root.after(50, self._pump)

    @property
    def pc_name(self) -> str:
        return os.environ.get("COMPUTERNAME", t("this_pc"))

    @property
    def known_device_name(self) -> str:
        """Connected (or last connected) device, e.g. "小明的 iPad"; "" if never seen."""
        return self.ble.device_name or self.cfg.device_name

    @property
    def device_name(self) -> str:
        return self.known_device_name or t("device")

    @staticmethod
    def _short(name: str, limit: int = 14) -> str:
        return name if len(name) <= limit else name[:limit - 1] + "…"

    def _refresh(self):
        self.ipad_window.show(self.cfg.enabled and self.ble.status == CONNECTED)
        device = self.device_name
        key, color = STATUS_TEXT.get(self.ble.status, STATUS_TEXT[None])
        self.dot.config(fg=color)
        self.status_lbl.config(text=t(key, name=device))
        on_ipad = self.switcher.mode == IPAD
        self.mode_lbl.config(text=self._short(device) if on_ipad else t("pc"),
                             style="HeroIpad.TLabel" if on_ipad else "Hero.TLabel")
        hotkey = keymap.hotkey_label(self.cfg.hotkey_mods, self.cfg.hotkey_vk)
        pc = self.pc_name
        if self.ble.status == ADVERTISING:
            hint = t("hint_advertising", pc=pc)
        elif not self.cfg.enabled:
            toggle = keymap.hotkey_label(self.cfg.toggle_mods, self.cfg.toggle_vk)
            hint = t("hint_off", toggle=toggle)
        elif on_ipad:
            hint = t("hint_on_device", hotkey=hotkey)
        elif self.ble.status == CONNECTED:
            edge = (t("hint_edge", edge=i18n.edge_word(self.cfg.edge)) if self.cfg.edge_enabled else "")
            hint = t("hint_connected", device=self._short(device, 18), edge=edge, hotkey=hotkey)
        else:
            hint = ""
        self.hint.config(text=hint)

    def close(self):
        self.switcher.set_enabled(False)   # make sure nothing is being captured
        self.hook.stop()
        self.ble.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


_instance_mutex = None   # held for the life of the process


def claim_single_instance() -> bool:
    """True if we are the only copy. Two copies would both hook the keyboard and
    mouse and both act as the Bluetooth keyboard, fighting over every key press."""
    global _instance_mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    _instance_mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.get_last_error() != 183   # ERROR_ALREADY_EXISTS


def show_running_instance() -> None:
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    hwnd = next(filter(None, (user32.FindWindowW("TkTopLevel", title) for title in WINDOW_TITLES)), None)
    if hwnd:
        hwnd = ctypes.c_void_p(hwnd)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        user32.SetForegroundWindow(hwnd)


def main():
    ensure_data_dir()
    logging.basicConfig(filename=LOG_PATH, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    set_dpi_aware()
    if not claim_single_instance():
        logging.getLogger(__name__).info("already running; bringing that window to the front")
        show_running_instance()
        return
    App().run()


if __name__ == "__main__":
    main()
