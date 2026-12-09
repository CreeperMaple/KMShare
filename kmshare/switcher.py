"""Mode state machine: decides, for every input event, whether Windows or the iPad gets it.

Pure logic: the screen geometry and the iPad output are injected, so it can be unit-tested.
All public methods are thread-safe (hook thread, BLE thread and GUI thread all call in).
"""
import logging
import threading
import time
from typing import Callable, Optional, Protocol

from . import keymap

PC, IPAD = "pc", "ipad"
# If the hook sees the mouse moving but no raw input arrives for this long, use the
# hook's (accelerated) deltas instead, so the iPad pointer never just freezes.
RAW_FALLBACK_AFTER = 0.15

log = logging.getLogger(__name__)


class Geometry(Protocol):
    def beyond_edge(self, x: int, y: int, edge: str) -> bool:
        """True if (x, y) is past `edge` of the cursor's monitor and on no other monitor."""

    def enter_point(self, x: int, y: int) -> tuple:
        """Where to park the Windows cursor while the iPad is controlled."""

    def return_point(self, x: int, y: int, edge: str) -> tuple:
        """Where to put the Windows cursor when coming back (just inside the edge)."""

    def set_cursor(self, x: int, y: int) -> None: ...


class Sink(Protocol):
    """Receives input destined for the iPad."""
    def key(self, vk: int, down: bool, extended: bool) -> None: ...
    def move(self, dx: int, dy: int) -> None: ...
    def button(self, mask: int, down: bool) -> None: ...
    def wheel(self, vertical: int, horizontal: int) -> None: ...
    def release_all(self) -> None: ...


class Focus(Protocol):
    """Windows-side focus handling for the "iPad" window that lives in Alt+Tab."""
    def entered(self) -> None:
        """Now controlling the iPad: make the iPad window the foreground window."""

    def left(self, alt_tab: bool) -> None:
        """Back on Windows. alt_tab=True: hand Windows an Alt+Tab to continue;
        otherwise give focus back to the window that had it before."""


VK_TAB = 0x09


class Switcher:
    def __init__(self, geometry: Geometry, sink: Sink, *, edge="right",
                 hotkey_mods=("ctrl", "alt"), hotkey_vk=0x25, speed=1.0, enabled=True,
                 toggle_mods=("ctrl", "alt"), toggle_vk=0x4B,
                 on_change: Optional[Callable[[str], None]] = None,
                 on_toggle: Optional[Callable[[bool], None]] = None,
                 clock: Callable[[], float] = time.monotonic, return_cooldown: float = 0.5):
        self._geo = geometry
        self._sink = sink
        self._lock = threading.RLock()
        self.edge = edge
        self.edge_enabled = True
        self.hotkey_mods = frozenset(hotkey_mods)
        self.hotkey_vk = hotkey_vk
        self.speed = speed
        self.enabled = enabled
        self.toggle_mods = frozenset(toggle_mods)
        self.toggle_vk = toggle_vk
        self._on_toggle = on_toggle
        self.connected = False
        self.mode = PC
        self._on_change = on_change
        self._clock = clock
        self._cooldown = return_cooldown
        self._edge_armed_at = 0.0    # no edge switching before this time (just came back)
        self._on_record: Optional[Callable[[list, int], None]] = None

        self._pressed = set()        # VKs physically held (as seen by the hook)
        self._pc_held = set()        # VKs held when we left Windows; their key-up goes to Windows
        self._swallow_up = set()     # VKs whose next key-up must be eaten
        self._pc_buttons = 0         # mouse buttons held in Windows (no switching mid-drag)
        self._park = (0, 0)           # where the Windows cursor waits while on the iPad
        self._exit = (0, 0)
        self._entered_via = ""
        self._frac = [0.0, 0.0]
        self._restore_exact = False  # entered from the iPad window: return to the same spot
        self._hook_since = None      # first hook motion since the last raw input
        self._fallback = False
        self.stats = {"raw": 0, "hook_moves": 0, "fallback_moves": 0}
        self.focus: Optional[Focus] = None

    # ---- configuration (GUI / BLE threads) --------------------------------
    def configure(self, *, edge=None, hotkey_mods=None, hotkey_vk=None, speed=None,
                  toggle_mods=None, toggle_vk=None, edge_enabled=None):
        with self._lock:
            if edge is not None:
                self.edge = edge
            if edge_enabled is not None:
                self.edge_enabled = edge_enabled
            if hotkey_mods is not None:
                self.hotkey_mods = frozenset(hotkey_mods)
            if hotkey_vk is not None:
                self.hotkey_vk = hotkey_vk
            if speed is not None:
                self.speed = speed
            if toggle_mods is not None:
                self.toggle_mods = frozenset(toggle_mods)
            if toggle_vk is not None:
                self.toggle_vk = toggle_vk

    def set_enabled(self, enabled: bool):
        with self._lock:
            self.enabled = enabled
            if not enabled and self.mode == IPAD:
                self._to_pc(reason="disabled")

    def set_connected(self, connected: bool):
        with self._lock:
            self.connected = connected
            if not connected and self.mode == IPAD:
                self._to_pc(reason="disconnected")

    def enter_from_window(self, x: int, y: int) -> bool:
        """The iPad window was activated (Alt+Tab, taskbar). Returns False if refused."""
        with self._lock:
            if self.mode == IPAD:
                return True
            if not (self.enabled and self.connected):
                return False
            self._to_ipad(x, y, restore_exact=True, via="window")
            return True

    def alt_held(self) -> bool:
        with self._lock:
            return "alt" in self._held_mod_groups()

    def record_hotkey(self, callback: Optional[Callable[[list, int], None]]):
        """Capture the next key combination (non-modifier key + held modifiers)."""
        with self._lock:
            self._on_record = callback

    # ---- events from the hook thread; return True to block from Windows ----
    def on_key(self, vk: int, down: bool, extended: bool = False) -> bool:
        with self._lock:
            if down:
                self._pressed.add(vk)
            else:
                self._pressed.discard(vk)

            if not down and vk in self._swallow_up:
                self._swallow_up.discard(vk)
                return True

            if down and self._on_record and keymap.modifier_group(vk) is None:
                cb, self._on_record = self._on_record, None
                cb(self._held_mod_groups(exclude=vk), vk)
                self._swallow_up.add(vk)
                return True

            if down and self._matches(self.toggle_mods, self.toggle_vk, vk):
                self._swallow_up.add(vk)
                self.set_enabled(not self.enabled)
                if self._on_toggle:
                    self._on_toggle(self.enabled)
                return True

            if self.mode == PC:
                return False

            if down and self._matches(self.hotkey_mods, self.hotkey_vk, vk):
                self._swallow_up.add(vk)
                self._to_pc(reason="hotkey")
                return True
            if (down and vk == VK_TAB
                    and self._held_mod_groups(exclude=vk) - {"shift"} == {"alt"}):
                # Alt+Tab on the iPad: back to Windows, which continues the Alt+Tab.
                self._swallow_up.add(vk)
                self._to_pc(alt_tab=True, reason="alt+tab")
                return True
            if vk in self._pc_held:
                if not down:
                    self._pc_held.discard(vk)
                    return False      # Windows saw the press, let it see the release
                return True           # auto-repeat of a key held before switching
            self._sink.key(vk, down, extended)
            return True

    def on_move(self, x: int, y: int) -> bool:
        with self._lock:
            if self.mode == IPAD:
                self._hook_motion(x - self._park[0], y - self._park[1])
                return True   # keep the Windows cursor still; motion comes from on_raw_move
            if (self.enabled and self.edge_enabled and self.connected and not self._pc_buttons
                    and self._clock() >= self._edge_armed_at
                    and self._geo.beyond_edge(x, y, self.edge)):
                self._to_ipad(x, y, via="edge")
                return True
            return False

    def on_raw_move(self, dx: int, dy: int) -> None:
        """Raw mouse counts (before Windows pointer speed/acceleration). The iPad applies
        its own acceleration, so using Windows' accelerated deltas would accelerate twice."""
        with self._lock:
            if self.mode != IPAD:
                return
            self.stats["raw"] += 1
            self._hook_since = None
            if self._fallback:
                self._fallback = False
                log.info("raw input is back; fallback off")
            self._emit(dx, dy)

    def _hook_motion(self, hx: int, hy: int) -> None:
        if not (hx or hy):
            return
        self.stats["hook_moves"] += 1
        if not self._fallback:
            now = self._clock()
            if self._hook_since is None:
                self._hook_since = now
                return
            if now - self._hook_since < RAW_FALLBACK_AFTER:
                return
            self._fallback = True
            log.warning("no raw mouse input while the hook sees motion; using hook deltas "
                        "(entered via %s)", self._entered_via)
        self.stats["fallback_moves"] += 1
        self._emit(hx, hy)

    def _emit(self, dx, dy) -> None:
        fx = dx * self.speed + self._frac[0]
        fy = dy * self.speed + self._frac[1]
        ix, iy = int(fx), int(fy)
        self._frac = [fx - ix, fy - iy]
        if ix or iy:
            self._sink.move(ix, iy)

    def on_button(self, mask: int, down: bool) -> bool:
        with self._lock:
            if self.mode == IPAD:
                self._sink.button(mask, down)
                return True
            if down:
                self._pc_buttons |= mask
            else:
                self._pc_buttons &= ~mask
            return False

    def on_wheel(self, vertical: int, horizontal: int) -> bool:
        with self._lock:
            if self.mode == IPAD:
                self._sink.wheel(vertical, horizontal)
                return True
            return False

    # ---- internals ---------------------------------------------------------
    def _matches(self, mods, hotkey_vk, vk) -> bool:
        # Subset match on purpose: a modifier whose key-up we missed must never
        # make the way back to Windows unreachable.
        return vk == hotkey_vk and mods <= self._held_mod_groups(exclude=vk)

    def _held_mod_groups(self, exclude=None) -> set:
        return {g for v in self._pressed if v != exclude
                for g in [keymap.modifier_group(v)] if g}

    def _to_ipad(self, x, y, restore_exact=False, via="edge"):
        self.mode = IPAD
        self._restore_exact = restore_exact
        self._entered_via = via
        self._hook_since = None
        self._fallback = False
        self.stats = {"raw": 0, "hook_moves": 0, "fallback_moves": 0}
        log.info("-> iPad (via %s)", via)
        self._pc_held = set(self._pressed)
        self._frac = [0.0, 0.0]
        self._exit = (x, y)
        self._park = self._geo.enter_point(x, y)
        self._geo.set_cursor(*self._park)
        self._sink.release_all()
        if self.focus:
            self.focus.entered()
        self._notify()

    def _to_pc(self, alt_tab=False, reason="?"):
        self.mode = PC
        log.info("-> PC (%s); session: %s", reason, self.stats)
        self._pc_held.clear()
        self._sink.release_all()
        if self._restore_exact:
            self._geo.set_cursor(*self._exit)
        else:
            self._geo.set_cursor(*self._geo.return_point(*self._exit, self.edge))
        self._edge_armed_at = self._clock() + self._cooldown
        if self.focus:
            self.focus.left(alt_tab)
        self._notify()

    def _notify(self):
        if self._on_change:
            self._on_change(self.mode)
