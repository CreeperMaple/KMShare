"""Windows virtual-key codes -> USB HID keyboard usages (page 0x07)."""

# Modifier VK -> bit in the HID modifier byte.
# Win key maps to GUI, which iPadOS treats as Cmd; Alt maps to Option.
MODIFIER_BITS = {
    0xA2: 0x01,  # VK_LCONTROL
    0xA0: 0x02,  # VK_LSHIFT
    0xA4: 0x04,  # VK_LMENU (Alt)
    0x5B: 0x08,  # VK_LWIN
    0xA3: 0x10,  # VK_RCONTROL
    0xA1: 0x20,  # VK_RSHIFT
    0xA5: 0x40,  # VK_RMENU
    0x5C: 0x80,  # VK_RWIN
}

# Generic modifier VKs (some sources send these instead of left/right variants).
GENERIC_MODIFIERS = {0x11: 0xA2, 0x10: 0xA0, 0x12: 0xA4}

VK_RETURN = 0x0D
HID_KEYPAD_ENTER = 0x58

_USAGES = {
    0x0D: 0x28,  # Enter
    0x1B: 0x29,  # Esc
    0x08: 0x2A,  # Backspace
    0x09: 0x2B,  # Tab
    0x20: 0x2C,  # Space
    0xBD: 0x2D,  # - _
    0xBB: 0x2E,  # = +
    0xDB: 0x2F,  # [ {
    0xDD: 0x30,  # ] }
    0xDC: 0x31,  # \ |
    0xBA: 0x33,  # ; :
    0xDE: 0x34,  # ' "
    0xC0: 0x35,  # ` ~
    0xBC: 0x36,  # , <
    0xBE: 0x37,  # . >
    0xBF: 0x38,  # / ?
    0x14: 0x39,  # Caps Lock
    0x2C: 0x46,  # Print Screen
    0x91: 0x47,  # Scroll Lock
    0x13: 0x48,  # Pause
    0x2D: 0x49,  # Insert
    0x24: 0x4A,  # Home
    0x21: 0x4B,  # Page Up
    0x2E: 0x4C,  # Delete
    0x23: 0x4D,  # End
    0x22: 0x4E,  # Page Down
    0x27: 0x4F,  # Right
    0x25: 0x50,  # Left
    0x28: 0x51,  # Down
    0x26: 0x52,  # Up
    0x90: 0x53,  # Num Lock
    0x6F: 0x54,  # Keypad /
    0x6A: 0x55,  # Keypad *
    0x6D: 0x56,  # Keypad -
    0x6B: 0x57,  # Keypad +
    0x6E: 0x63,  # Keypad .
    0xE2: 0x64,  # Non-US \ |
    0x5D: 0x65,  # Application / Menu
}
for _i in range(26):                       # A-Z
    _USAGES[0x41 + _i] = 0x04 + _i
for _i in range(9):                        # 1-9
    _USAGES[0x31 + _i] = 0x1E + _i
_USAGES[0x30] = 0x27                       # 0
for _i in range(12):                       # F1-F12
    _USAGES[0x70 + _i] = 0x3A + _i
for _i in range(9):                        # Keypad 1-9
    _USAGES[0x61 + _i] = 0x59 + _i
_USAGES[0x60] = 0x62                       # Keypad 0


def normalize_modifier(vk: int) -> int:
    return GENERIC_MODIFIERS.get(vk, vk)


def modifier_bit(vk: int) -> int:
    """HID modifier bit for a VK, or 0 if it is not a modifier."""
    return MODIFIER_BITS.get(normalize_modifier(vk), 0)


def hid_usage(vk: int, extended: bool = False) -> int:
    """HID usage for a non-modifier VK, or 0 if unsupported."""
    if vk == VK_RETURN and extended:
        return HID_KEYPAD_ENTER
    return _USAGES.get(vk, 0)


# --- Hotkey helpers ---------------------------------------------------------

MOD_CTRL, MOD_SHIFT, MOD_ALT, MOD_WIN = "ctrl", "shift", "alt", "win"
MOD_ORDER = (MOD_CTRL, MOD_ALT, MOD_SHIFT, MOD_WIN)

_MOD_GROUP = {
    0xA2: MOD_CTRL, 0xA3: MOD_CTRL, 0x11: MOD_CTRL,
    0xA0: MOD_SHIFT, 0xA1: MOD_SHIFT, 0x10: MOD_SHIFT,
    0xA4: MOD_ALT, 0xA5: MOD_ALT, 0x12: MOD_ALT,
    0x5B: MOD_WIN, 0x5C: MOD_WIN,
}


def modifier_group(vk: int):
    """'ctrl' / 'shift' / 'alt' / 'win' for a modifier VK, else None."""
    return _MOD_GROUP.get(vk)


_KEY_NAMES = {
    0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓",
    0x0D: "Enter", 0x1B: "Esc", 0x08: "Backspace", 0x09: "Tab", 0x20: "Space",
    0x2D: "Insert", 0x2E: "Delete", 0x24: "Home", 0x23: "End",
    0x21: "PageUp", 0x22: "PageDown", 0x13: "Pause", 0x91: "ScrollLock",
    0x14: "CapsLock", 0x2C: "PrintScreen", 0x5D: "Menu",
    0xC0: "`", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "\\",
    0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/",
}


def key_name(vk: int) -> str:
    if vk in _KEY_NAMES:
        return _KEY_NAMES[vk]
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x60 <= vk <= 0x69:
        return f"Num{vk - 0x60}"
    return f"VK{vk:02X}"


def hotkey_label(mods, vk: int) -> str:
    names = {MOD_CTRL: "Ctrl", MOD_ALT: "Alt", MOD_SHIFT: "Shift", MOD_WIN: "Win"}
    parts = [names[m] for m in MOD_ORDER if m in mods]
    return "+".join(parts + [key_name(vk)])
