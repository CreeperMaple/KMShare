"""Windows low-level keyboard/mouse hooks and monitor geometry (ctypes)."""
import ctypes
import ctypes.wintypes as wt
import logging
import threading

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_QUIT = 0x0012
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_MOUSEMOVE = 0x200
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x201, 0x202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x204, 0x205
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x207, 0x208
WM_MOUSEWHEEL, WM_XBUTTONDOWN, WM_XBUTTONUP, WM_MOUSEHWHEEL = 0x20A, 0x20B, 0x20C, 0x20E
LLKHF_EXTENDED = 0x01
MONITOR_DEFAULTTONULL, MONITOR_DEFAULTTONEAREST = 0, 2
# dwExtraInfo tag on input we inject ourselves; the hooks let it straight through.
INJECTED_TAG = 0x4B4D5348  # "KMSH"
WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
RIDEV_INPUTSINK = 0x00000100   # receive raw input even when our window is not in front
MOUSE_MOVE_ABSOLUTE = 0x01
HWND_MESSAGE = wt.HWND(-3)

_BUTTONS = {
    WM_LBUTTONDOWN: (1, True), WM_LBUTTONUP: (1, False),
    WM_RBUTTONDOWN: (2, True), WM_RBUTTONUP: (2, False),
    WM_MBUTTONDOWN: (4, True), WM_MBUTTONUP: (4, False),
}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD),
                ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE),
                ("wParam", wt.WPARAM)]


class RAWMOUSE(ctypes.Structure):
    _fields_ = [("usFlags", wt.USHORT), ("_pad", wt.USHORT),   # union below is 4-aligned
                ("usButtonFlags", wt.USHORT), ("usButtonData", wt.USHORT),
                ("ulRawButtons", wt.ULONG), ("lLastX", wt.LONG), ("lLastY", wt.LONG),
                ("ulExtraInformation", wt.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE),
                ("_rest", ctypes.c_byte * 64)]   # room for larger (keyboard/HID) payloads


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU,
                                   wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.DestroyWindow.argtypes = [wt.HWND]
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
user32.GetRawInputData.restype = wt.UINT
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT


def set_dpi_aware() -> None:
    """Use physical pixels everywhere so hook coordinates match SetCursorPos."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        pass


def _signed_hiword(value: int) -> int:
    return ctypes.c_short((value >> 16) & 0xFFFF).value


class WinGeometry:
    # How far inside the edge the cursor lands when coming back. One accelerated
    # mouse step can exceed 40 px, so keep it well clear of the edge.
    MIN_INSET = 100
    INSET_FRACTION = 0.05

    @staticmethod
    def cursor() -> tuple:
        p = wt.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    @staticmethod
    def _monitor_rect(x: int, y: int) -> wt.RECT:
        mon = user32.MonitorFromPoint(wt.POINT(x, y), MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(mon, ctypes.byref(info))
        return info.rcMonitor

    def beyond_edge(self, x: int, y: int, edge: str) -> bool:
        r = self._monitor_rect(*self.cursor())
        past = {"right": x >= r.right, "left": x < r.left,
                "top": y < r.top, "bottom": y >= r.bottom}[edge]
        if not past:
            return False
        # Another monitor there? Then the cursor should simply move onto it.
        return not user32.MonitorFromPoint(wt.POINT(x, y), MONITOR_DEFAULTTONULL)

    def enter_point(self, x: int, y: int) -> tuple:
        r = self._monitor_rect(x, y)
        return (r.left + r.right) // 2, (r.top + r.bottom) // 2

    def return_point(self, x: int, y: int, edge: str) -> tuple:
        r = self._monitor_rect(x, y)
        x = min(max(x, r.left), r.right - 1)
        y = min(max(y, r.top), r.bottom - 1)
        inset_x = max(self.MIN_INSET, int((r.right - r.left) * self.INSET_FRACTION))
        inset_y = max(self.MIN_INSET, int((r.bottom - r.top) * self.INSET_FRACTION))
        if edge == "right":
            x = r.right - 1 - inset_x
        elif edge == "left":
            x = r.left + inset_x
        elif edge == "top":
            y = r.top + inset_y
        else:
            y = r.bottom - 1 - inset_y
        return x, y

    def set_cursor(self, x: int, y: int) -> None:
        user32.SetCursorPos(int(x), int(y))


class InputHook:
    """Runs the low-level hooks on their own thread and feeds a Switcher.

    Also receives raw mouse input (WM_INPUT) on the same thread: raw counts still
    arrive while the hook blocks a move, and carry no Windows pointer acceleration.
    """

    def __init__(self, switcher, ipad_window=None):
        self._sw = switcher
        self._ipad = ipad_window    # created/destroyed on this thread (needs its message loop)
        self._thread = None
        self._tid = 0
        self._ready = threading.Event()
        # Keep references so the callbacks are not garbage-collected.
        self._kb_proc = HOOKPROC(self._on_keyboard)
        self._ms_proc = HOOKPROC(self._on_mouse)
        self._wnd_proc = WNDPROC(self._on_window_message)
        self._raw = RAWINPUT()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="input-hook", daemon=True)
        self._thread.start()
        self._ready.wait(5)

    def stop(self) -> None:
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(2)

    def _run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        kb = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, None, 0)
        ms = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, None, 0)
        if not kb or not ms:
            log.error("SetWindowsHookEx failed: %s", ctypes.get_last_error())
        hwnd = self._create_raw_input_window()
        if self._ipad:
            self._ipad.create()
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(msg))
        for h in (kb, ms):
            if h:
                user32.UnhookWindowsHookEx(h)
        if hwnd:
            user32.DestroyWindow(hwnd)
        if self._ipad:
            self._ipad.destroy()

    def _create_raw_input_window(self):
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wnd_proc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = "KMShareRawInput"
        user32.RegisterClassW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(0, wc.lpszClassName, None, 0, 0, 0, 0, 0,
                                      HWND_MESSAGE, None, wc.hInstance, None)
        rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd)  # generic desktop / mouse
        if not hwnd or not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
            log.error("raw input registration failed: %s", ctypes.get_last_error())
        return hwnd

    def _on_window_message(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            try:
                size = wt.UINT(ctypes.sizeof(self._raw))
                got = user32.GetRawInputData(wt.HANDLE(lparam), RID_INPUT, ctypes.byref(self._raw),
                                             ctypes.byref(size), ctypes.sizeof(RAWINPUTHEADER))
                r = self._raw
                if (got != 0xFFFFFFFF and r.header.dwType == RIM_TYPEMOUSE
                        and not r.mouse.usFlags & MOUSE_MOVE_ABSOLUTE
                        and (r.mouse.lLastX or r.mouse.lLastY)):
                    self._sw.on_raw_move(r.mouse.lLastX, r.mouse.lLastY)
            except Exception:
                log.exception("raw input")
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _on_keyboard(self, code, wparam, lparam):
        if code == 0:
            try:
                k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if k.dwExtraInfo == INJECTED_TAG:   # our own Alt+Tab hand-off
                    return user32.CallNextHookEx(None, code, wparam, lparam)
                down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                if self._sw.on_key(k.vkCode, down, bool(k.flags & LLKHF_EXTENDED)):
                    return 1
            except Exception:  # never let a bug swallow the user's input
                log.exception("keyboard hook")
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_mouse(self, code, wparam, lparam):
        if code == 0:
            try:
                m = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if wparam == WM_MOUSEMOVE:
                    block = self._sw.on_move(m.pt.x, m.pt.y)
                elif wparam in _BUTTONS:
                    block = self._sw.on_button(*_BUTTONS[wparam])
                elif wparam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                    mask = 8 if (m.mouseData >> 16) == 1 else 16
                    block = self._sw.on_button(mask, wparam == WM_XBUTTONDOWN)
                elif wparam == WM_MOUSEWHEEL:
                    block = self._sw.on_wheel(_signed_hiword(m.mouseData), 0)
                elif wparam == WM_MOUSEHWHEEL:
                    block = self._sw.on_wheel(0, _signed_hiword(m.mouseData))
                else:
                    block = False
                if block:
                    return 1
            except Exception:
                log.exception("mouse hook")
        return user32.CallNextHookEx(None, code, wparam, lparam)
