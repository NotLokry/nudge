"""Windows glue: fullscreen detection, screens, autostart, sound, tray and window styling."""
import ctypes
import os
import subprocess
import winreg
import winsound
from ctypes import wintypes
from pathlib import Path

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


# ---- app plumbing (same functions in linsys) ----

def autostart_command() -> str:
    import sys
    if getattr(sys, "frozen", False):  # Nudge.exe (PyInstaller)
        return f'"{sys.executable}"'
    return f'"{Path(sys.executable).with_name("pythonw.exe")}" -m nudge'


def start_tray(image, items):
    """Tray icon; items = [(label, zero-arg callable)], the first is the left-click default.
    Callbacks run on pystray's thread. Returns stop()."""
    import pystray
    icon = pystray.Icon("Nudge", image, "Nudge", pystray.Menu(
        *(pystray.MenuItem(label, fn, default=i == 0) for i, (label, fn) in enumerate(items))))
    icon.run_detached()
    return icon.stop


# ---- windows: pywebview's WinForms backend, driven with Win32 directly. pywebview's show() calls
# Activate() (focus steal) and its move() adds SWP_SHOWWINDOW; the process is system-DPI-aware
# (pywebview calls SetProcessDPIAware), so positions are physical px and CSS px scale by the DPI.
# The banner is never hidden: "hidden" = parked off-screen. A really hidden WebView shows a stale
# black frame when shown again; a parked one keeps composing, so the slide-in starts clean.

PARKED = -32000
# per theme: (dark title bar?, caption COLORREF, banner border COLORREF) — COLORREF is 0x00BBGGRR
_FRAME = {"dark": (1, 0x241B19, 0x4A3D3A), "light": (0, 0xF7F2F2, 0xDCD8D8)}
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
_dwm = ctypes.WinDLL("dwmapi")
_dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


class _AccentPolicy(ctypes.Structure):
    _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]


class _CompositionData(ctypes.Structure):
    _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]


_user32.SetWindowCompositionAttribute.argtypes = [wintypes.HWND, ctypes.POINTER(_CompositionData)]
# what Windows draws behind the transparent page: (accent state, flags, gradient colour 0xAABBGGRR)
_BACKDROP = {
    "clear": (2, 2, 0x00000000),   # ACCENT_ENABLE_TRANSPARENTGRADIENT, fully transparent: sharp, no blur
    "blur": (3, 0, 0),             # ACCENT_ENABLE_BLURBEHIND (acrylic, state 4, looks the same + grain)
}


def _hwnd(win) -> int:
    return win.native.Handle.ToInt32()


def _backdrop(h: int, kind: str) -> None:
    """Sets what shows behind the window. Unlike the DWM acrylic backdrop this also works while the
    window is inactive (the banner never takes focus). Windows offers no blur radius, only these
    levels. ponytail: undocumented but long-stable API (WCA_ACCENT_POLICY); swap for
    DWMWA_SYSTEMBACKDROP_TYPE if Windows ever drops it."""
    policy = _AccentPolicy(*_BACKDROP[kind], 0)
    data = _CompositionData(19, ctypes.cast(ctypes.byref(policy), ctypes.c_void_p), ctypes.sizeof(policy))
    _user32.SetWindowCompositionAttribute(h, ctypes.byref(data))


def window_scale(win) -> float:
    return _user32.GetDpiForWindow(_hwnd(win)) / 96


def banner_setup(win) -> None:
    """Once, after the banner loaded: no taskbar button / Alt-Tab entry (WS_EX_TOOLWINDOW), then
    shown parked off-screen for good."""
    h = _hwnd(win)
    _user32.SetWindowLongW(h, -20, _user32.GetWindowLongW(h, -20) | 0x80)
    _user32.SetWindowPos(h, -1, PARKED, PARKED, 0, 0, 0x0010 | 0x0001)  # TOPMOST, NOACTIVATE, NOSIZE
    _user32.ShowWindow(h, 4)  # SW_SHOWNOACTIVATE


def place_window(win, x: int, y: int, w: int, h: int) -> None:
    _user32.SetWindowPos(_hwnd(win), -1, x, y, w, h, 0x0010)  # HWND_TOPMOST, SWP_NOACTIVATE


def park_window(win, w: int, h: int) -> None:
    place_window(win, PARKED, PARKED, w, h)


def style_window(win, theme: str, banner: bool = False) -> None:
    """Windows 11 look: dark/light frame, rounded corners, caption (main) or border (banner) colour.
    Older Windows just ignores the attributes (the call returns an error HRESULT, no exception)."""
    if not win.native:  # created by the GUI thread; restyled again by its loaded event
        return
    dark, caption, border = _FRAME[theme]
    for attr, value in ((20, dark), (33, 2),  # DWMWA_USE_IMMERSIVE_DARK_MODE, CORNER_PREFERENCE=round
                        (34 if banner else 35, border if banner else caption)):
        v = wintypes.DWORD(value)
        _dwm.DwmSetWindowAttribute(_hwnd(win), attr, ctypes.byref(v), ctypes.sizeof(v))


def set_glass(win, style: str) -> None:
    """See-through and frosted: the page paints its background at `opacity` %, text stays solid,
    and Windows draws the desktop behind it (sharp for see-through, blurred for frosted).
    The WebView is made transparent over a black form (black = glass for DWM's extended frame);
    solid also uses "clear": the opaque page covers it, and the empty window area around a
    sliding banner stays invisible instead of black."""
    form = win.native
    if not form:
        return
    from System import Func, Type  # pythonnet: loaded by pywebview's WinForms backend
    from System.Drawing import Color

    def do():
        form.BackColor = Color.Black
        form.webview.DefaultBackgroundColor = Color.Transparent
        form.Opacity = 1.0  # never fade the whole window: text must stay solid
    form.Invoke(Func[Type](do))
    _backdrop(form.Handle.ToInt32(), "blur" if style == "frosted" else "clear")
