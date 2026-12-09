"""The "iPad" window: an invisible, click-through window that sits in Alt+Tab and the
taskbar, so the iPad can be switched to like any other Windows window.

Lives on the input-hook thread (it needs that thread's message loop). The public
methods (show / entered / left) are safe from any thread: they only post messages.
"""
import ctypes
import ctypes.wintypes as wt
import logging

from .winhook import INJECTED_TAG, WNDCLASSW, WNDPROC, kernel32, user32

log = logging.getLogger(__name__)

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WM_ACTIVATE, WM_PAINT, WM_CLOSE, WM_ERASEBKGND, WM_TIMER = 0x0006, 0x000F, 0x0010, 0x0014, 0x0113
WM_APP = 0x8000
MSG_SHOW, MSG_ENTERED, MSG_LEFT, MSG_RENAME = WM_APP + 1, WM_APP + 2, WM_APP + 3, WM_APP + 4
WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x00080000, 0x00000020, 0x00000080
GWL_EXSTYLE = -20
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
LWA_ALPHA = 0x2
EVENT_SYSTEM_FOREGROUND = 0x0003
VK_MENU, VK_LMENU, VK_TAB = 0x12, 0xA4, 0x09
KEYEVENTF_KEYUP = 0x0002
STUCK_ALT_TIMER = 1

WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG,
                                  wt.DWORD, wt.DWORD)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):  # only here to give INPUT its full size
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", _MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT),
                ("fRestore", wt.BOOL), ("fIncUpdate", wt.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD]
user32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, WINEVENTPROC, wt.DWORD,
                                   wt.DWORD, wt.DWORD]
user32.SetWinEventHook.restype = wt.HANDLE
user32.UnhookWinEvent.argtypes = [wt.HANDLE]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.LoadIconW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
user32.LoadIconW.restype = wt.HICON
user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wt.HDC
user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
user32.DrawTextW.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
gdi32.CreateSolidBrush.argtypes = [wt.DWORD]
gdi32.CreateSolidBrush.restype = wt.HBRUSH
gdi32.CreateFontW.restype = wt.HFONT
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wt.DWORD] * 8 + [wt.LPCWSTR]
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.DWORD]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]


advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
advapi32.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
advapi32.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD,
                                         ctypes.POINTER(wt.DWORD)]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.SetWindowTextW.argtypes = [wt.HWND, wt.LPCWSTR]
user32.InvalidateRect.argtypes = [wt.HWND, ctypes.c_void_p, wt.BOOL]


def describe_window(hwnd) -> str:
    """'exe "title" [elevated]' for the diagnostic log."""
    if not hwnd:
        return "(none)"
    title = ctypes.create_unicode_buffer(80)
    user32.GetWindowTextW(hwnd, title, 80)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe, elevated = "?", "?"
    proc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if proc:
        name = ctypes.create_unicode_buffer(260)
        size = wt.DWORD(260)
        if kernel32.QueryFullProcessImageNameW(proc, 0, name, ctypes.byref(size)):
            exe = name.value.rsplit("\\", 1)[-1]
        token = wt.HANDLE()
        if advapi32.OpenProcessToken(proc, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            val, ret = wt.DWORD(), wt.DWORD()
            if advapi32.GetTokenInformation(token, 20, ctypes.byref(val), 4, ctypes.byref(ret)):
                elevated = "elevated" if val.value else "normal"
            kernel32.CloseHandle(token)
        else:
            elevated = "elevated?(token access denied)"
        kernel32.CloseHandle(proc)
    return f'{exe} "{title.value}" [{elevated}]'


def _key(vk: int, up: bool = False) -> INPUT:
    return INPUT(1, _INPUTUNION(ki=KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, INJECTED_TAG)))


def send_keys(*events) -> None:
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


class IpadWindow:
    WIDTH, HEIGHT = 480, 360

    def __init__(self, switcher, name: str = "Device", caption: str = ""):
        self._sw = switcher
        self.name = name                   # the connected device, e.g. "小明的 iPad"
        self.caption = caption             # small text under the name in the thumbnail
        self.hwnd = None
        self._history = []                 # recent foreground windows (most recent last)
        self._wnd_proc = WNDPROC(self._proc)
        self._event_proc = WINEVENTPROC(self._on_foreground)
        self._event_hook = None

    # ---- thread-safe API (implements switcher.Focus) -----------------------
    def show(self, visible: bool) -> None:
        self._post(MSG_SHOW, int(visible))

    def set_name(self, name: str, caption: str = None) -> None:
        self.name = name
        if caption is not None:
            self.caption = caption
        self._post(MSG_RENAME, 0)

    def entered(self) -> None:
        self._post(MSG_ENTERED, 0)

    def left(self, alt_tab: bool) -> None:
        self._post(MSG_LEFT, int(alt_tab))

    def _post(self, msg, wparam):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, msg, wparam, 0)

    # ---- lifecycle (hook thread) -------------------------------------------
    def create(self) -> None:
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wnd_proc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.hIcon = user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION
        wc.lpszClassName = "KMShareIpadWindow"
        user32.RegisterClassW(ctypes.byref(wc))
        x = (user32.GetSystemMetrics(0) - self.WIDTH) // 2
        y = (user32.GetSystemMetrics(1) - self.HEIGHT) // 2
        # Layered with alpha 0 + transparent: invisible and click-through on screen,
        # but still a normal top-level window for Alt+Tab and the taskbar.
        self.hwnd = user32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT, wc.lpszClassName,
                                           self.name, WS_OVERLAPPEDWINDOW, x, y,
                                           self.WIDTH, self.HEIGHT, None, None, wc.hInstance, None)
        if not self.hwnd:
            log.error("iPad window creation failed: %s", ctypes.get_last_error())
            return
        user32.SetLayeredWindowAttributes(self.hwnd, 0, 0, LWA_ALPHA)
        self._event_hook = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND,
                                                  None, self._event_proc, 0, 0, 0)

    def destroy(self) -> None:
        if self._event_hook:
            user32.UnhookWinEvent(self._event_hook)
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

    # ---- window procedure (hook thread) ------------------------------------
    def _proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_ACTIVATE and (wparam & 0xFFFF):
                self._on_activated()
            elif msg == MSG_RENAME:
                user32.SetWindowTextW(hwnd, self.name)
                user32.InvalidateRect(hwnd, None, True)   # repaint the Alt+Tab thumbnail
                return 0
            elif msg == MSG_SHOW:
                user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE if wparam else SW_HIDE)
                return 0
            elif msg == MSG_ENTERED:
                fg = user32.GetForegroundWindow()
                if fg != hwnd:
                    log.info("entered from foreground: %s", describe_window(fg))
                    self._force_foreground()
                    if user32.GetForegroundWindow() != hwnd:
                        log.warning("could not take the foreground (still %s)",
                                    describe_window(user32.GetForegroundWindow()))
                return 0
            elif msg == MSG_LEFT:
                if wparam:
                    self._continue_alt_tab()
                elif user32.GetForegroundWindow() == hwnd:
                    self._restore_previous()
                return 0
            elif msg == WM_TIMER and wparam == STUCK_ALT_TIMER:
                self._check_stuck_alt()
                return 0
            elif msg == WM_PAINT:
                self._paint(hwnd)
                return 0
            elif msg == WM_ERASEBKGND:
                return 1
            elif msg == WM_CLOSE:
                return 0       # closed from the taskbar: ignore, the app owns this window
        except Exception:
            log.exception("iPad window message %#x", msg)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _on_foreground(self, hook, event, hwnd, obj, child, thread, time_ms):
        if hwnd and hwnd != self.hwnd:
            if hwnd in self._history:
                self._history.remove(hwnd)
            self._history = (self._history + [hwnd])[-16:]

    def _on_activated(self):
        if self._sw.mode == "ipad":
            return                     # we activated ourselves after an edge switch
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        prev = self._history[-1] if self._history else None
        log.info("iPad window activated; previous foreground: %s", describe_window(prev))
        if not self._sw.enter_from_window(pt.x, pt.y):
            self._restore_previous()   # disabled / not connected: don't keep focus

    def _force_foreground(self):
        """SetForegroundWindow only works for the foreground thread's input queue,
        so briefly share it with the current foreground window."""
        fg = user32.GetForegroundWindow()
        me = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(other and other != me and user32.AttachThreadInput(me, other, True))
        try:
            user32.BringWindowToTop(self.hwnd)
            user32.SetForegroundWindow(self.hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(me, other, False)

    def _restore_previous(self):
        for hwnd in reversed(self._history):
            if (user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd)
                    and not user32.IsIconic(hwnd)
                    and not user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW):
                user32.SetForegroundWindow(hwnd)
                return

    def _continue_alt_tab(self):
        """The user pressed Alt+Tab on the iPad. Windows never saw that Alt (it went to
        the iPad), so press it for Windows now; the user's own Alt release then ends
        the Alt+Tab as usual. If Alt is already up, do a complete quick Alt+Tab."""
        if self._sw.alt_held():
            send_keys(_key(VK_LMENU), _key(VK_TAB), _key(VK_TAB, up=True))
            user32.SetTimer(self.hwnd, STUCK_ALT_TIMER, 300, None)
        else:
            send_keys(_key(VK_LMENU), _key(VK_TAB), _key(VK_TAB, up=True), _key(VK_LMENU, up=True))

    def _check_stuck_alt(self):
        """If the user let go of Alt in the instant before our injected Alt-down was
        processed, Windows would think Alt is still held. Release it."""
        if self._sw.alt_held():
            return                     # still holding Alt: check again later
        user32.KillTimer(self.hwnd, STUCK_ALT_TIMER)
        if user32.GetAsyncKeyState(VK_MENU) & 0x8000:
            send_keys(_key(VK_LMENU, up=True))

    def _paint(self, hwnd):
        """Only visible in the Alt+Tab / taskbar thumbnail."""
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        rc = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rc))
        brush = gdi32.CreateSolidBrush(0x2B2B2B)
        user32.FillRect(hdc, ctypes.byref(rc), brush)
        gdi32.DeleteObject(brush)
        gdi32.SetBkMode(hdc, 1)  # TRANSPARENT
        gdi32.SetTextColor(hdc, 0xFFFFFF)
        size = -96 if len(self.name) <= 6 else -64 if len(self.name) <= 10 else -44
        big = gdi32.CreateFontW(size, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Microsoft JhengHei UI")
        old = gdi32.SelectObject(hdc, big)
        top = wt.RECT(rc.left + 16, rc.top, rc.right - 16, rc.bottom - 40)
        # center | vcenter | single line | end ellipsis
        user32.DrawTextW(hdc, self.name, -1, ctypes.byref(top), 0x25 | 0x8000)
        small = gdi32.CreateFontW(-22, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Microsoft JhengHei UI")
        gdi32.SelectObject(hdc, small)
        gdi32.SetTextColor(hdc, 0xAAAAAA)
        bottom = wt.RECT(rc.left, rc.bottom - 90, rc.right, rc.bottom - 30)
        user32.DrawTextW(hdc, self.caption, -1, ctypes.byref(bottom), 0x25)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(big)
        gdi32.DeleteObject(small)
        user32.EndPaint(hwnd, ctypes.byref(ps))
