"""Linux glue, made for KDE Plasma (pywebview picks its Qt backend there): screens, fullscreen,
autostart, sound, tray, theme and window placement. Same functions as winsys.

Rough first port, untested on a real Plasma desktop. Known limits:
- Wayland doesn't let apps place their own windows, so Nudge runs through XWayland
  (QT_QPA_PLATFORM=xcb) unless you set QT_QPA_PLATFORM yourself.
- Fullscreen detection sees X11/XWayland windows (most games) and Plasma's Do Not Disturb;
  a native-Wayland fullscreen window (e.g. a Wayland video player) isn't seen.
- "Screen with the mouse" on Wayland asks KWin for its active screen (follows the mouse or the
  focused window, per System Settings > Window Management > Active screen follows mouse).
Qt is imported lazily so this module (and its pure helpers) import fine anywhere."""
import configparser
import io
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


# ---- Qt plumbing: everything Qt runs on the GUI (main) thread ----

_invoker = _app = None


def _boot_qt():
    """Creates the QApplication (pywebview reuses it) and a GUI-thread invoker. Main thread only,
    before webview.start()."""
    global _invoker, _app
    if _invoker:
        return
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")  # XWayland: window positions work
    import qtpy.QtWebEngineWidgets  # noqa: F401 — QtWebEngine must load before QApplication exists
    from qtpy.QtCore import QObject, Signal, Slot
    from qtpy.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication(sys.argv)  # kept: a dropped reference destroys it
    _app.setQuitOnLastWindowClosed(False)  # closing the main window only hides it; the tray stays

    class Invoker(QObject):
        call = Signal(object)

        def __init__(self):
            super().__init__()
            self.call.connect(self.run)  # receiver lives on the GUI thread: emits from others queue

        @Slot(object)
        def run(self, job):
            job()

    _invoker = Invoker()


def gui_call(fn, timeout: float = 5):
    """Runs fn on the Qt GUI thread and returns its result."""
    if threading.current_thread() is threading.main_thread() or _invoker is None:
        return fn()
    done, box = threading.Event(), {}

    def job():
        try:
            box["v"] = fn()
        except Exception as e:
            box["e"] = e
        finally:
            done.set()
    _invoker.call.emit(job)
    if not done.wait(timeout):
        raise TimeoutError("GUI thread busy")
    if "e" in box:
        raise box["e"]
    return box.get("v")


def _xcb() -> bool:
    from qtpy.QtGui import QGuiApplication
    return QGuiApplication.platformName() == "xcb"


# ---- screens ----

def _rect(g) -> tuple[int, int, int, int]:
    return (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())


def monitors() -> list[dict]:
    """All monitors, left to right (work = area without panels)."""
    def read():
        from qtpy.QtGui import QGuiApplication
        prim = QGuiApplication.primaryScreen()
        return [{"name": s.name(), "primary": s is prim or s.name() == prim.name(),
                 "size": (s.geometry().width(), s.geometry().height()), "left": s.geometry().x(),
                 "work": _rect(s.availableGeometry())} for s in QGuiApplication.screens()]
    try:
        return sorted(gui_call(read), key=lambda m: m["left"])
    except Exception:
        return []


def _kwin_active_output() -> str:
    from qtpy.QtDBus import QDBusInterface
    reply = QDBusInterface("org.kde.KWin", "/KWin", "org.kde.KWin").call("activeOutputName")
    args = reply.arguments()
    return str(args[0]) if args else ""


def _mouse_screen():
    from qtpy.QtGui import QCursor, QGuiApplication
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":  # XWayland's pointer goes stale over Wayland windows
        try:
            name = _kwin_active_output()
            for s in QGuiApplication.screens():
                if s.name() == name:
                    return s
        except Exception:
            pass
    return QGuiApplication.screenAt(QCursor.pos())


def work_area_for(screen: str) -> tuple[int, int, int, int]:
    """Work area of the screen a setting names: "primary", "mouse", or a screen name."""
    def read():
        from qtpy.QtGui import QGuiApplication
        s = None
        if screen == "mouse":
            s = _mouse_screen()
        elif screen != "primary":
            s = next((x for x in QGuiApplication.screens() if x.name() == screen), None)
        return _rect((s or QGuiApplication.primaryScreen()).availableGeometry())
    try:
        return gui_call(read)
    except Exception:
        return primary_work_area()


def primary_work_area() -> tuple[int, int, int, int]:
    def read():
        from qtpy.QtGui import QGuiApplication
        return _rect(QGuiApplication.primaryScreen().availableGeometry())
    try:
        return gui_call(read)
    except Exception:
        return (0, 0, 1920, 1080)


# ---- fullscreen / do not disturb ----

def _dnd_on() -> bool:
    """Plasma's Do Not Disturb (it can also switch on by itself for fullscreen apps)."""
    from qtpy.QtDBus import QDBusInterface
    i = QDBusInterface("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                       "org.freedesktop.Notifications")
    return bool(i.property("Inhibited"))


def _x11_active_fullscreen() -> bool:
    if not shutil.which("xprop"):
        return False
    run = lambda *a: subprocess.run(["xprop", *a], capture_output=True, text=True, timeout=2).stdout  # noqa: E731
    active = run("-root", "_NET_ACTIVE_WINDOW").rsplit(" ", 1)[-1].strip()
    if not active.startswith("0x") or int(active, 16) == 0:
        return False
    return "_NET_WM_STATE_FULLSCREEN" in run("-id", active, "_NET_WM_STATE")


def is_fullscreen_anywhere() -> bool:
    try:
        if gui_call(_dnd_on):
            return True
    except Exception:
        pass
    try:
        return _x11_active_fullscreen()
    except Exception:
        return False


# ---- autostart, launcher, folders ----

def _desktop_entry(command: str) -> str:
    return (f"[Desktop Entry]\nType=Application\nName=Nudge\nComment=Voice reminders that nag\n"
            f"Exec={command}\nIcon=nudge\nTerminal=false\nCategories=Utility;\n"
            f"X-GNOME-Autostart-enabled=true\n")


def autostart_command() -> str:
    return f'"{sys.executable}" -m nudge'


def install_autostart(command: str) -> None:
    f = _config_home() / "autostart" / "nudge.desktop"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(_desktop_entry(command), encoding="utf-8")


def remove_autostart() -> None:
    (_config_home() / "autostart" / "nudge.desktop").unlink(missing_ok=True)


def ensure_start_menu_shortcut(command: str) -> None:
    """Application-menu entry (and its icon) for Nudge."""
    apps = data_home() / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / "nudge.desktop").write_text(_desktop_entry(command), encoding="utf-8")


def mic_blocked() -> bool:
    return False  # no per-app microphone switch to check on Linux desktops


def open_mic_settings() -> None:
    subprocess.Popen(["systemsettings", "kcm_pulseaudio"], start_new_session=True)


def open_folder(path) -> None:
    subprocess.Popen(["xdg-open", str(path)], start_new_session=True)


# ---- theme (KDE's kdeglobals) ----

def _kde(section: str, key: str) -> str:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(_config_home() / "kdeglobals", encoding="utf-8")
    except configparser.Error:
        return ""
    return cp.get(section, key, fallback="")


def _rgb(value: str) -> tuple[int, int, int] | None:
    try:
        r, g, b = (int(x) for x in value.split(",")[:3])
        return r, g, b
    except ValueError:
        return None


def windows_light_theme() -> bool:
    """True if the Plasma colour scheme is light (name kept from Windows: it's the shared API)."""
    rgb = _rgb(_kde("Colors:Window", "BackgroundNormal"))
    return True if rgb is None else (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) > 128  # Breeze is light


def windows_accent(default: str = "#3DAEE9") -> str:
    """Plasma's accent colour (it can follow the wallpaper), else the selection colour."""
    rgb = _rgb(_kde("General", "AccentColor")) or _rgb(_kde("Colors:Selection", "BackgroundNormal"))
    return "#%02X%02X%02X" % rgb if rgb else default


# ---- sound ----

_SOUND_DIRS = [Path("/usr/share/sounds/ocean/stereo"), Path("/usr/share/sounds/freedesktop/stereo")]
_FALLBACK_SOUNDS = ("message-new-instant.oga", "message.oga", "bell.oga")


def _sounds() -> dict[str, Path]:
    found = {}
    for d in reversed(_SOUND_DIRS):  # Plasma's own (ocean) win over the freedesktop ones
        for p in d.glob("*.og[ag]"):
            found[p.name] = p
    return found


def list_sounds() -> list[str]:
    return sorted(_sounds(), key=str.lower)


def play_sound(name: str, volume: int) -> None:
    sounds = _sounds()
    path = sounds.get(name) or next((sounds[n] for n in _FALLBACK_SOUNDS if n in sounds), None)
    if not path:
        return
    v = max(0, min(100, volume))
    for cmd in (["paplay", f"--volume={round(v * 65536 / 100)}", str(path)],
                ["pw-play", f"--volume={v / 100:.2f}", str(path)]):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return


# ---- tray ----

_keep = []  # Qt objects that must outlive start_tray


def start_tray(image, items):
    """Tray icon (Plasma's system tray, via StatusNotifierItem). items = [(label, zero-arg callable)],
    the first is the left-click default. Also boots Qt, so call it on the main thread before
    webview.start(). Callbacks run on a worker thread (they may wait on the GUI). Returns stop()."""
    _boot_qt()
    from qtpy.QtGui import QIcon, QPixmap
    from qtpy.QtWidgets import QMenu, QSystemTrayIcon

    def bg(fn):
        return lambda *_: threading.Thread(target=fn, daemon=True).start()
    buf = io.BytesIO()
    image.save(buf, "PNG")
    pm = QPixmap()
    pm.loadFromData(buf.getvalue())
    tray, menu = QSystemTrayIcon(QIcon(pm)), QMenu()
    for label, fn in items:
        menu.addAction(label).triggered.connect(bg(fn))
    tray.setContextMenu(menu)
    click = getattr(QSystemTrayIcon, "Trigger", None) or QSystemTrayIcon.ActivationReason.Trigger
    tray.activated.connect(lambda reason: reason == click and bg(items[0][1])())
    tray.setToolTip("Nudge")
    tray.show()
    _keep.extend((tray, menu))
    return lambda: gui_call(tray.hide)


# ---- windows (pywebview Qt backend: win.native is its QMainWindow) ----

def window_scale(win) -> float:
    return 1.0  # Qt positions are in logical px, the same as CSS px


def banner_setup(win) -> None:
    """Once, after the banner loaded: no taskbar entry (Qt.Tool), kept above other windows."""
    from qtpy.QtCore import Qt

    def do():
        n = win.native
        n.setWindowFlag(Qt.Tool, True)  # also hides it (flag changes do): it's parked anyway
        n.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    gui_call(do)


def place_window(win, x: int, y: int, w: int, h: int) -> None:
    def do():
        n = win.native
        n.resize(w, h)
        n.move(x, y)
        if not n.isVisible():
            n.show()  # WA_ShowWithoutActivating (focus=False): doesn't take focus
    gui_call(do)


def park_window(win, w: int, h: int) -> None:
    def do():
        win.native.hide()
        win.native.resize(w, h)
    gui_call(do)


def style_window(win, theme: str, banner: bool = False) -> None:
    pass  # frameless windows: the page draws everything


def _set_blur(wid: int, on: bool) -> None:
    """KWin's blur behind an X11 window (_KDE_NET_WM_BLUR_BEHIND_REGION, empty = whole window)."""
    import ctypes
    import ctypes.util
    x = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    x.XDeleteProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    d = x.XOpenDisplay(None)
    if not d:
        return
    try:
        atom = x.XInternAtom(d, b"_KDE_NET_WM_BLUR_BEHIND_REGION", 0)
        if on:
            cardinal = x.XInternAtom(d, b"CARDINAL", 0)
            x.XChangeProperty(d, wid, atom, cardinal, 32, 0, None, 0)  # PropModeReplace, no rects
        else:
            x.XDeleteProperty(d, wid, atom)
    finally:
        x.XCloseDisplay(d)  # flushes


def set_glass(win, style: str) -> None:
    """The windows are created transparent; the page paints its own background (opaque for solid,
    `opacity` % for see-through/frosted). Frosted asks KWin to blur what's behind (X11 only)."""
    if not win.native:
        return
    wid = gui_call(lambda: int(win.native.winId()) if _xcb() else 0)
    if wid:
        _set_blur(wid, style == "frosted")
