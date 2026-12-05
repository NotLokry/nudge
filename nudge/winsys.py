"""Windows glue: fullscreen detection, single-instance socket, autostart, sound."""
import ctypes
import os
import socket
import subprocess
import threading
import winreg
import winsound
from ctypes import wintypes
from pathlib import Path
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


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
MEDIA = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Media"


def install_autostart(command: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
        winreg.SetValueEx(k, "Nudge", 0, winreg.REG_SZ, command)


def ensure_start_menu_shortcut(exe: str) -> None:
    """Start-menu entry "Nudge" -> this exe (portable folder can move: refreshed every start)."""
    lnk = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Nudge.lnk"
    q = lambda s: str(s).replace("'", "''")  # noqa: E731 — PowerShell single-quote escaping
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(lnk)}');"
              f"$s.TargetPath='{q(exe)}';$s.WorkingDirectory='{q(Path(exe).parent)}';"
              f"$s.IconLocation='{q(exe)},0';$s.Description='Nudge reminders';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   creationflags=0x08000000, timeout=20, check=False)  # CREATE_NO_WINDOW


def remove_autostart() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "Nudge")
    except FileNotFoundError:
        pass


def mic_blocked() -> bool:
    """True if Windows privacy settings block the microphone for desktop apps (then recording
    silently captures nothing). Settings → Privacy & security → Microphone."""
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, base), (winreg.HKEY_CURRENT_USER, base),
                      (winreg.HKEY_CURRENT_USER, base + r"\NonPackaged")):
        try:
            with winreg.OpenKey(hive, key) as k:
                if str(winreg.QueryValueEx(k, "Value")[0]).lower() == "deny":
                    return True
        except OSError:
            continue
    return False


def open_mic_settings() -> None:
    os.startfile("ms-settings:privacy-microphone")


def open_folder(path) -> None:
    os.startfile(str(path))


def windows_light_theme() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 1
    except OSError:
        return False


def windows_accent(default: str = "#0A84FF") -> str:
    """The Windows accent colour as #RRGGBB (stored as 0xAABBGGRR)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
            v = winreg.QueryValueEx(k, "AccentColor")[0] & 0xFFFFFFFF
        return f"#{v & 0xFF:02X}{(v >> 8) & 0xFF:02X}{(v >> 16) & 0xFF:02X}"
    except OSError:
        return default


def list_sounds() -> list[str]:
    return sorted((p.name for p in MEDIA.glob("*.wav")), key=str.lower)


_winmm = ctypes.WinDLL("winmm")
_winmm.waveOutSetVolume.argtypes = [wintypes.HANDLE, wintypes.DWORD]


def play_sound(name: str, volume: int) -> None:
    """Plays a C:\\Windows\\Media sound at Nudge's own volume (0-100); Windows keeps it per app."""
    v = round(max(0, min(100, volume)) * 0xFFFF / 100)
    _winmm.waveOutSetVolume(None, v | (v << 16))
    path = MEDIA / name
    if path.is_file():
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    else:
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)


class _MONITORINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


_MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                      ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
_user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, _MONITORENUMPROC, wintypes.LPARAM]
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
_user32.MonitorFromPoint.restype = wintypes.HANDLE


def _monitor(hmon) -> dict | None:
    mi = _MONITORINFOEX()
    mi.cbSize = ctypes.sizeof(mi)
    if not _user32.GetMonitorInfoW(hmon, ctypes.cast(ctypes.byref(mi), ctypes.POINTER(_MONITORINFO))):
        return None
    r, w = mi.rcMonitor, mi.rcWork
    return {"name": mi.szDevice, "primary": bool(mi.dwFlags & 1), "size": (r.right - r.left, r.bottom - r.top),
            "left": r.left, "work": (w.left, w.top, w.right, w.bottom)}


def monitors() -> list[dict]:
    """All monitors, left to right."""
    found = []
    cb = _MONITORENUMPROC(lambda h, _dc, _r, _l: bool(found.append(h)) or True)
    _user32.EnumDisplayMonitors(None, None, cb, 0)
    return sorted(filter(None, map(_monitor, found)), key=lambda m: m["left"])


def work_area_for(screen: str) -> tuple[int, int, int, int]:
    """Work area of the screen a setting names: "primary", "mouse", or a device name."""
    try:
        if screen == "mouse":
            p = wintypes.POINT()
            _user32.GetCursorPos(ctypes.byref(p))
            m = _monitor(_user32.MonitorFromPoint(p, 2))  # MONITOR_DEFAULTTONEAREST
            if m:
                return m["work"]
        elif screen != "primary":
            for m in monitors():
                if m["name"] == screen:
                    return m["work"]
    except Exception:
        pass
    return primary_work_area()  # unplugged monitor or any failure: fall back to the main screen


def primary_work_area() -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    if not _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
        return (0, 0, _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1))
    return (r.left, r.top, r.right, r.bottom)
