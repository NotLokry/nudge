"""Windows glue: fullscreen detection, single-instance socket, autostart, sound."""
import ctypes
import socket
import threading
import winreg
import winsound
from ctypes import wintypes
from typing import Callable

_SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.MonitorFromWindow.restype = wintypes.HANDLE
_user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
_user32.GetMonitorInfoW.restype = wintypes.BOOL
_user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
_user32.SystemParametersInfoW.restype = wintypes.BOOL
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.IsZoomed.restype = wintypes.BOOL
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]
_user32.GetSystemMetrics.restype = ctypes.c_int
_shell32.SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
_shell32.SHQueryUserNotificationState.restype = ctypes.c_long


def covers_monitor(win, mon, class_name: str, has_caption: bool = False) -> bool:
    # a captioned/maximized window is not fullscreen (it just fills a taskbar-less monitor)
    return (class_name not in _SHELL_CLASSES and not has_caption
            and win[0] <= mon[0] and win[1] <= mon[1]
            and win[2] >= mon[2] and win[3] >= mon[3])


def is_fullscreen_anywhere() -> bool:
    try:
        state = ctypes.c_int()
        if _shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 \
                and state.value in (2, 3, 4):
            return True
        fg = _user32.GetForegroundWindow()
        if not fg:
            return False
        r = wintypes.RECT()
        if not _user32.GetWindowRect(fg, ctypes.byref(r)):
            return False
        buf = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(fg, buf, 256)
        hmon = _user32.MonitorFromWindow(fg, 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if not hmon or not _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        ws_caption = 0x00C00000
        has_caption = bool(_user32.IsZoomed(fg)) or             (_user32.GetWindowLongPtrW(fg, -16) & ws_caption) == ws_caption  # GWL_STYLE
        return covers_monitor((r.left, r.top, r.right, r.bottom),
                              (m.left, m.top, m.right, m.bottom), buf.value, has_caption)
    except Exception:
        return False


def start_instance_server(on_open: Callable[[], None], port: int = 47821) -> bool:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(5)
    except OSError:
        srv.close()
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2) as c:
                c.sendall(b"open")
        except OSError:
            pass
        return False

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            conn.close()
            try:
                on_open()
            except Exception:
                pass

    threading.Thread(target=loop, daemon=True).start()
    return True


def install_autostart(command: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
        winreg.SetValueEx(k, "Nudge", 0, winreg.REG_SZ, command)


def play_timed_sound() -> None:
    winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)


def primary_work_area() -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    if not _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
        return (0, 0, _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1))
    return (r.left, r.top, r.right, r.bottom)
