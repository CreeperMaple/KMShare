"""HID report descriptor and report packing for the BLE keyboard + mouse."""

KEYBOARD_REPORT_ID = 1
MOUSE_REPORT_ID = 2

REPORT_MAP = bytes.fromhex(
    # ---- Keyboard (Report ID 1) ----
    "05 01 09 06 a1 01"
    "85 01"
    "05 07 19 e0 29 e7 15 00 25 01 75 01 95 08 81 02"   # 8 modifier bits
    "95 01 75 08 81 01"                                  # reserved byte
    "95 05 75 01 05 08 19 01 29 05 91 02"                # 5 LED bits (output)
    "95 01 75 03 91 01"                                  # LED padding
    "95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00"    # 6 key slots
    "c0"
    # ---- Mouse (Report ID 2) ----
    "05 01 09 02 a1 01"
    "85 02"
    "09 01 a1 00"
    "05 09 19 01 29 05 15 00 25 01 95 05 75 01 81 02"   # 5 buttons
    "95 01 75 03 81 01"                                  # padding
    "05 01 09 30 09 31 09 38 15 81 25 7f 75 08 95 03 81 06"  # X, Y, wheel
    "05 0c 0a 38 02 15 81 25 7f 75 08 95 01 81 06"       # AC Pan (horizontal)
    "c0 c0"
)

MAX_KEYS = 6
KEYBOARD_RELEASED = bytes(8)
MOUSE_RELEASED = bytes(5)

BUTTON_LEFT, BUTTON_RIGHT, BUTTON_MIDDLE, BUTTON_BACK, BUTTON_FORWARD = 1, 2, 4, 8, 16


def keyboard_report(modifiers: int, keys) -> bytes:
    keys = list(keys)[:MAX_KEYS]
    return bytes([modifiers & 0xFF, 0] + keys + [0] * (MAX_KEYS - len(keys)))


def _s8(v: int) -> int:
    return max(-127, min(127, int(v))) & 0xFF


def mouse_report(buttons: int, dx: int = 0, dy: int = 0, wheel: int = 0, pan: int = 0) -> bytes:
    return bytes([buttons & 0x1F, _s8(dx), _s8(dy), _s8(wheel), _s8(pan)])


def split_motion(dx: int, dy: int, limit: int = 127):
    """Split a large movement into steps that fit in a signed 8-bit report."""
    steps = []
    while dx or dy:
        sx = max(-limit, min(limit, dx))
        sy = max(-limit, min(limit, dy))
        steps.append((sx, sy))
        dx -= sx
        dy -= sy
    return steps
