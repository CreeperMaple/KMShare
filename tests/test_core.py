import json

from kmshare import hid_reports, keymap, settings
from kmshare.switcher import IPAD, PC, Switcher

LCTRL, LALT, LSHIFT, LEFT, A = 0xA2, 0xA4, 0xA0, 0x25, 0x41


# ---- keymap -----------------------------------------------------------------
def test_letters_digits_and_specials():
    assert keymap.hid_usage(A) == 0x04
    assert keymap.hid_usage(0x5A) == 0x1D          # Z
    assert keymap.hid_usage(0x31) == 0x1E          # 1
    assert keymap.hid_usage(0x30) == 0x27          # 0
    assert keymap.hid_usage(0x0D) == 0x28          # Enter
    assert keymap.hid_usage(0x0D, extended=True) == 0x58  # keypad Enter
    assert keymap.hid_usage(0x7B) == 0x45          # F12
    assert keymap.hid_usage(0xFF) == 0


def test_modifiers_win_is_gui():
    assert keymap.modifier_bit(LCTRL) == 0x01
    assert keymap.modifier_bit(0x5B) == 0x08       # LWin -> Left GUI (Cmd)
    assert keymap.modifier_bit(0x11) == 0x01       # generic Ctrl
    assert keymap.modifier_bit(A) == 0


def test_hotkey_label():
    assert keymap.hotkey_label(["alt", "ctrl"], LEFT) == "Ctrl+Alt+←"


# ---- reports ----------------------------------------------------------------
def test_report_map_is_balanced():
    rm = hid_reports.REPORT_MAP
    assert rm.count(bytes([0xA1])) >= 3 and rm.endswith(bytes([0xC0, 0xC0]))


def test_keyboard_report():
    assert hid_reports.keyboard_report(0x01, [0x04]) == bytes([1, 0, 4, 0, 0, 0, 0, 0])
    assert len(hid_reports.keyboard_report(0, range(1, 10))) == 8


def test_mouse_report_clamps():
    r = hid_reports.mouse_report(1, 500, -500, 1, -1)
    assert r == bytes([1, 127, 0x81, 1, 0xFF])


def test_split_motion():
    steps = hid_reports.split_motion(300, -10)
    assert sum(s[0] for s in steps) == 300 and sum(s[1] for s in steps) == -10
    assert all(abs(s[0]) <= 127 and abs(s[1]) <= 127 for s in steps)


# ---- settings ---------------------------------------------------------------
def test_settings_roundtrip_and_sanitize(tmp_path):
    p = tmp_path / "s.json"
    assert settings.load(p) == settings.Settings()          # missing file -> defaults
    settings.save(settings.Settings(edge="left", speed=2.0), p)
    assert settings.load(p).edge == "left"
    p.write_text(json.dumps({"edge": "nowhere", "speed": 99, "hotkey_mods": [], "junk": 1}))
    s = settings.load(p)
    assert s.edge == "right" and s.speed == settings.SPEED_MAX and s.hotkey_mods == ["ctrl", "alt"]
    p.write_text("{not json")
    assert settings.load(p) == settings.Settings()


# ---- switcher ---------------------------------------------------------------
class FakeGeo:
    W, H = 1920, 1080

    def __init__(self):
        self.cursor = None

    def beyond_edge(self, x, y, edge):
        return {"right": x >= self.W, "left": x < 0, "top": y < 0, "bottom": y >= self.H}[edge]

    def enter_point(self, x, y):
        return (960, 540)

    def return_point(self, x, y, edge):
        return (self.W - 40, min(max(y, 0), self.H - 1))

    def set_cursor(self, x, y):
        self.cursor = (x, y)


class FakeSink:
    def __init__(self):
        self.events = []

    def key(self, vk, down, extended):
        self.events.append(("key", vk, down))

    def move(self, dx, dy):
        self.events.append(("move", dx, dy))

    def button(self, mask, down):
        self.events.append(("button", mask, down))

    def wheel(self, v, h):
        self.events.append(("wheel", v, h))

    def release_all(self):
        self.events.append(("release",))


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def make(clock=None, **kw):
    geo, sink, modes = FakeGeo(), FakeSink(), []
    sw = Switcher(geo, sink, on_change=modes.append, clock=clock or FakeClock(),
                  return_cooldown=0.0 if clock is None else 0.5, **kw)
    sw.set_connected(True)
    return sw, geo, sink, modes


def test_no_immediate_bounce_back_after_hotkey():
    clock = FakeClock()
    sw, *_ = make(clock=clock)
    sw.on_move(1925, 500)
    press(sw, LCTRL, LALT)
    sw.on_key(LEFT, True)
    assert sw.mode == PC
    clock.t += 0.2
    assert sw.on_move(1925, 500) is False      # hand still moving right: stay on the PC
    clock.t += 0.4
    assert sw.on_move(1925, 500) is True       # a deliberate push later still works


def press(sw, *vks):
    return [sw.on_key(v, True) for v in vks]


def release(sw, *vks):
    return [sw.on_key(v, False) for v in vks]


def test_pc_mode_passes_everything():
    sw, _, sink, _ = make()
    assert press(sw, A) == [False]
    assert sw.on_move(100, 100) is False
    assert sw.on_button(1, True) is False
    assert sink.events == []


def test_push_past_edge_switches_and_parks_cursor():
    sw, geo, sink, modes = make()
    assert sw.on_move(1919, 500) is False      # touching the edge is not enough
    assert sw.on_move(1925, 500) is True
    assert sw.mode == IPAD and modes == [IPAD]
    assert geo.cursor == (960, 540)
    assert sink.events == [("release",)]


def test_no_switch_when_disconnected_disabled_or_dragging():
    sw, *_ = make()
    sw.set_connected(False)
    assert sw.on_move(1925, 500) is False
    sw.set_connected(True)
    sw.set_enabled(False)
    assert sw.on_move(1925, 500) is False
    sw.set_enabled(True)
    sw.on_button(1, True)                      # dragging a window to the edge
    assert sw.on_move(1925, 500) is False
    sw.on_button(1, False)
    assert sw.on_move(1925, 500) is True


def test_other_edge_setting():
    sw, *_ = make(edge="left")
    assert sw.on_move(1925, 500) is False
    assert sw.on_move(-3, 500) is True


def test_ipad_mode_uses_raw_motion_with_speed():
    """iPad motion comes from raw mouse counts (no Windows acceleration), scaled by speed."""
    sw, _, sink, _ = make(speed=0.5)
    sw.on_move(1925, 500)
    sink.events.clear()
    assert sw.on_move(1990, 540) is True       # accelerated pointer event: blocked, not sent
    assert sink.events == []
    sw.on_raw_move(10, -4)
    sw.on_raw_move(1, 0)                       # 0.5 px -> fraction carried
    sw.on_raw_move(1, 0)
    assert sink.events == [("move", 5, -2), ("move", 1, 0)]


def test_raw_motion_ignored_in_pc_mode():
    sw, _, sink, _ = make()
    sw.on_raw_move(10, 10)
    assert sink.events == []


def test_ipad_mode_forwards_keys_buttons_wheel():
    sw, _, sink, _ = make()
    sw.on_move(1925, 500)
    sink.events.clear()
    assert press(sw, A) == [True]
    assert release(sw, A) == [True]
    assert sw.on_button(2, True) is True
    assert sw.on_wheel(1, 0) is True
    assert sink.events == [("key", A, True), ("key", A, False), ("button", 2, True), ("wheel", 1, 0)]


def test_hotkey_returns_to_pc_without_leaking_to_ipad():
    sw, geo, sink, modes = make()
    sw.on_move(1925, 500)
    sink.events.clear()
    press(sw, LCTRL, LALT)
    assert sw.on_key(LEFT, True) is True
    assert sw.mode == PC and modes == [IPAD, PC]
    assert ("key", LEFT, True) not in sink.events
    assert sink.events[-1] == ("release",)
    assert geo.cursor == (1880, 500)
    assert sw.on_key(LEFT, False) is True      # hotkey key-up is swallowed
    assert release(sw, LCTRL, LALT) == [False, False]


def test_hotkey_needs_its_modifiers():
    sw, *_ = make()
    sw.on_move(1925, 500)
    assert sw.on_key(LEFT, True) is True       # plain arrow goes to the iPad
    assert sw.mode == IPAD
    press(sw, LCTRL)
    sw.on_key(LEFT, True)
    assert sw.mode == IPAD                     # Ctrl alone is not Ctrl+Alt


def test_hotkey_survives_a_stuck_extra_modifier():
    sw, *_ = make()
    sw.on_move(1925, 500)
    press(sw, LSHIFT, LCTRL, LALT)              # Shift key-up was missed somewhere
    sw.on_key(LEFT, True)
    assert sw.mode == PC


def test_keys_held_in_windows_release_to_windows():
    sw, _, sink, _ = make()
    press(sw, LSHIFT)                          # Windows saw Shift go down
    sw.on_move(1925, 500)
    sink.events.clear()
    assert sw.on_key(LSHIFT, True) is True     # auto-repeat: eaten, not sent
    assert sw.on_key(LSHIFT, False) is False   # release reaches Windows
    assert sink.events == []


def test_disconnect_or_disable_returns_to_pc():
    sw, _, sink, modes = make()
    sw.on_move(1925, 500)
    sw.set_connected(False)
    assert sw.mode == PC
    sw.set_connected(True)
    sw.on_move(1925, 500)
    sw.set_enabled(False)
    assert sw.mode == PC and modes == [IPAD, PC, IPAD, PC]


def test_record_hotkey():
    sw, *_ = make()
    got = []
    sw.record_hotkey(lambda mods, vk: got.append((sorted(mods), vk)))
    press(sw, LCTRL, LSHIFT)                   # modifiers alone don't finish recording
    assert got == []
    assert sw.on_key(0x48, True) is True       # H is captured and blocked
    assert got == [(["ctrl", "shift"], 0x48)]
    assert sw.on_key(0x48, False) is True
    assert sw.on_key(0x48, True) is False      # recording is one-shot


K = 0x4B


def test_toggle_hotkey_flips_enabled_in_pc_mode():
    toggles = []
    sw, *_ = make(on_toggle=toggles.append)
    press(sw, LCTRL, LALT)
    assert sw.on_key(K, True) is True          # eaten, Windows never sees it
    assert sw.on_key(K, False) is True
    assert sw.enabled is False and toggles == [False]
    assert sw.on_move(1925, 500) is False      # disabled: no switching
    sw.on_key(K, True)
    assert sw.enabled is True and toggles == [False, True]


def test_toggle_hotkey_in_ipad_mode_returns_to_pc():
    toggles = []
    sw, _, sink, modes = make(on_toggle=toggles.append)
    sw.on_move(1925, 500)
    sink.events.clear()
    press(sw, LCTRL, LALT)
    assert sw.on_key(K, True) is True
    assert sw.mode == PC and sw.enabled is False and toggles == [False]
    assert ("key", K, True) not in sink.events


def test_toggle_hotkey_is_configurable():
    sw, *_ = make()
    sw.configure(toggle_mods=["shift", "alt"], toggle_vk=0x54)
    press(sw, LCTRL, LALT)
    assert sw.on_key(K, True) is False         # old combo no longer special
    release(sw, LCTRL, LALT, K)
    press(sw, LSHIFT, LALT)
    sw.on_key(0x54, True)
    assert sw.enabled is False


def test_settings_toggle_hotkey_defaults_and_conflict(tmp_path):
    p = tmp_path / "s.json"
    s = settings.load(p)
    assert (s.toggle_mods, s.toggle_vk) == (["ctrl", "alt"], 0x4B)
    p.write_text(json.dumps({"hotkey_mods": ["ctrl", "alt"], "hotkey_vk": 0x4B,
                             "toggle_mods": ["alt", "ctrl"], "toggle_vk": 0x4B}))
    s = settings.load(p)
    # Same combo as the default toggle: toggle stays Ctrl+Alt+K. Harmless, since toggling
    # off also returns to the PC; the GUI refuses to record a duplicate in the first place.
    assert s.toggle_vk == 0x4B and s.hotkey_vk == 0x4B
    p.write_text(json.dumps({"toggle_mods": [], "toggle_vk": 0x41, "speed": 0.01}))
    s = settings.load(p)
    assert (s.toggle_mods, s.toggle_vk) == (["ctrl", "alt"], 0x4B)
    assert s.speed == settings.SPEED_MIN == 0.05


# ---- Alt+Tab / "iPad window" -------------------------------------------------
TAB = 0x09


class FakeFocus:
    def __init__(self):
        self.calls = []

    def entered(self):
        self.calls.append("entered")

    def left(self, alt_tab):
        self.calls.append(("left", alt_tab))


def make_focus(**kw):
    sw, geo, sink, modes = make(**kw)
    focus = FakeFocus()
    sw.focus = focus
    return sw, geo, sink, focus


def test_activating_ipad_window_enters_ipad_and_alt_tab_returns_to_same_spot():
    sw, geo, sink, focus = make_focus()
    assert sw.enter_from_window(700, 300) is True
    assert sw.mode == IPAD and geo.cursor == (960, 540)
    sink.events.clear()
    press(sw, LALT)
    assert sw.on_key(TAB, True) is True        # Tab is not sent to the iPad
    assert sw.mode == PC
    assert geo.cursor == (700, 300)            # cursor back where it was, not at an edge
    assert focus.calls == ["entered", ("left", True)]
    assert ("key", TAB, True) not in sink.events
    assert sw.on_key(TAB, False) is True       # its key-up is eaten too
    assert sw.on_key(LALT, False) is False     # Alt release reaches Windows (ends Alt+Tab)
    assert sw.alt_held() is False


def test_enter_from_window_refused_when_disabled_or_disconnected():
    sw, *_ = make_focus()
    sw.set_enabled(False)
    assert sw.enter_from_window(1, 1) is False
    sw.set_enabled(True)
    sw.set_connected(False)
    assert sw.enter_from_window(1, 1) is False
    assert sw.mode == PC


def test_edge_entry_and_hotkey_return_tell_focus():
    sw, geo, _, focus = make_focus()
    sw.on_move(1925, 500)
    press(sw, LCTRL, LALT)
    sw.on_key(LEFT, True)
    assert focus.calls == ["entered", ("left", False)]
    assert geo.cursor == (1880, 500)           # edge entry still returns inside the edge


def test_plain_tab_and_ctrl_alt_tab_go_to_ipad():
    sw, _, sink, _ = make_focus()
    sw.enter_from_window(5, 5)
    sink.events.clear()
    sw.on_key(TAB, True)
    assert sw.mode == IPAD and ("key", TAB, True) in sink.events
    press(sw, LCTRL, LALT)
    sw.on_key(TAB, True)
    assert sw.mode == IPAD                     # only Alt(+Shift)+Tab means "back to Windows"


def test_edge_switching_can_be_turned_off():
    sw, *_ = make()
    sw.configure(edge_enabled=False)
    assert sw.on_move(1925, 500) is False      # pushing past the edge does nothing
    assert sw.mode == PC
    assert sw.enter_from_window(5, 5) is True  # Alt+Tab still works
    sw.configure(edge_enabled=True)


def test_settings_edge_enabled_default_and_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    assert settings.load(p).edge_enabled is True
    settings.save(settings.Settings(edge_enabled=False), p)
    assert settings.load(p).edge_enabled is False


# ---- fallback when raw input does not arrive (e.g. UIPI) ------------------------
def test_falls_back_to_hook_motion_when_raw_input_is_missing():
    clock = FakeClock()
    sw, _, sink, _ = make(clock=clock)
    sw.on_move(1925, 500)                      # park at (960, 540)
    sink.events.clear()
    sw.on_move(970, 540)                       # hook sees motion, raw input silent...
    clock.t += 0.1
    sw.on_move(970, 540)
    assert sink.events == []                   # ...not long enough yet
    clock.t += 0.1
    sw.on_move(975, 545)                       # > 0.15 s of hook motion without raw
    assert sink.events == [("move", 15, 5)]
    assert sw.stats["fallback_moves"] == 1


def test_no_fallback_while_raw_input_flows():
    clock = FakeClock()
    sw, _, sink, _ = make(clock=clock)
    sw.on_move(1925, 500)
    sink.events.clear()
    for _ in range(10):
        sw.on_move(965, 540)                   # hook event first...
        sw.on_raw_move(3, 0)                   # ...then its raw input
        clock.t += 0.05
    assert all(e == ("move", 3, 0) for e in sink.events) and len(sink.events) == 10
    assert sw.stats["fallback_moves"] == 0 and sw.stats["raw"] == 10


def test_raw_input_resuming_ends_fallback():
    clock = FakeClock()
    sw, _, sink, _ = make(clock=clock)
    sw.on_move(1925, 500)
    sw.on_move(961, 540); clock.t += 0.2; sw.on_move(961, 540)   # fallback active
    sink.events.clear()
    sw.on_raw_move(4, 0)
    sw.on_move(970, 540)                       # hook motion ignored again
    assert sink.events == [("move", 4, 0)]


def test_settings_device_name_roundtrip_and_sanitize(tmp_path):
    p = tmp_path / "s.json"
    assert settings.load(p).device_name == ""
    settings.save(settings.Settings(device_name="小明的 iPad"), p)
    assert settings.load(p).device_name == "小明的 iPad"
    p.write_text(json.dumps({"device_name": 123}))
    assert settings.load(p).device_name == ""
    p.write_text(json.dumps({"device_name": "x" * 500}))
    assert len(settings.load(p).device_name) <= 64


# ---- guide text ---------------------------------------------------------------
from kmshare.guide import guide_sections


def _guide_text(**kw):
    args = dict(pc="DESKTOP-1", device="小明的 iPad", hotkey="Ctrl+Alt+←", toggle="Ctrl+Alt+K",
                edge_enabled=True, edge="右")
    args.update(kw)
    return "\n".join(p for _, _, ps in guide_sections(**args) for p in ps)


def test_guide_uses_real_names_and_hotkeys():
    t = _guide_text(hotkey="Alt+`", toggle="Ctrl+Shift+F")
    assert "DESKTOP-1" in t and "小明的 iPad" in t and "Alt+`" in t and "Ctrl+Shift+F" in t
    assert "Ctrl+Alt+←" not in t


def test_guide_edge_sentence_follows_setting():
    assert "往右推出螢幕" in _guide_text(edge_enabled=True)
    assert "推出螢幕" not in _guide_text(edge_enabled=False)


def test_guide_without_known_device_is_generic():
    t = _guide_text(device="")
    assert "平板或手機" in t


def test_guide_english():
    t = _guide_text(lang="en", edge="right", hotkey="Alt+`")
    assert "DESKTOP-1" in t and "小明的 iPad" in t and "Alt+`" in t
    assert "off the right edge" in t
    assert not any("\u4e00" <= ch <= "\u9fff" for ch in t.replace("小明的", ""))
    assert "your tablet or phone" in _guide_text(lang="en", device="")
    assert "edge" not in _guide_text(lang="en", edge_enabled=False).split("Switch to")[1].split(".")[0]


# ---- i18n ---------------------------------------------------------------------
from kmshare import i18n


def test_every_string_exists_in_both_languages_with_same_placeholders():
    import string
    zh, en = i18n.STRINGS["zh"], i18n.STRINGS["en"]
    assert zh.keys() == en.keys()
    fields = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
    for k in zh:
        assert fields(zh[k]) == fields(en[k]), k
    assert i18n.EDGE_LABELS["zh"].keys() == i18n.EDGE_LABELS["en"].keys()


def test_set_language_and_lookup():
    try:
        i18n.set_language("en")
        assert i18n.t("status_connected", name="iPad") == "iPad connected"
        assert i18n.edge_word("bottom") == "bottom"
        i18n.set_language("xx")
        assert i18n.language() == "en"
        i18n.set_language("zh")
        assert i18n.t("status_connected", name="iPad") == "iPad 已連線"
    finally:
        i18n.set_language("zh")


def test_settings_language_sanitized(tmp_path):
    p = tmp_path / "s.json"
    assert settings.load(p).language == ""
    settings.save(settings.Settings(language="en"), p)
    assert settings.load(p).language == "en"
    p.write_text(json.dumps({"language": "fr"}))
    assert settings.load(p).language == ""
