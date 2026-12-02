"""Wires store, scheduler, speech, API, windows and tray together."""
import ctypes
from ctypes import wintypes
import json
import logging
import os
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pystray
import webview
from PIL import Image, ImageDraw

from nudge.api import Api, item_view
from nudge.models import Banner
from nudge.schedule import Scheduler
from nudge.speech import Recorder, Transcriber
from nudge.store import Store, data_path
from nudge.winsys import (install_autostart, is_fullscreen_anywhere, play_timed_sound,
                          primary_work_area, start_instance_server)

log = logging.getLogger("nudge")
UI = Path(__file__).with_name("ui")
BANNER_W, BANNER_TOP = 460, 12  # CSS px
_user32 = ctypes.WinDLL("user32")  # private instance: pywebview uses windll.user32 untyped
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
for _f in ("GetDpiForWindow", "IsWindowVisible"):
    getattr(_user32, _f).argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
_dwm = ctypes.WinDLL("dwmapi")
_dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def _style_window(h: int, **colors) -> None:
    """Windows 11 look: dark frame, rounded corners, optional caption/border COLORREF (0x00BBGGRR).
    Older Windows just ignores the attributes (the call returns an error HRESULT, no exception)."""
    for attr, value in ((20, 1), (33, 2),  # DWMWA_USE_IMMERSIVE_DARK_MODE, CORNER_PREFERENCE=round
                        (35, colors.get("caption")), (34, colors.get("border"))):
        if value is not None:
            v = wintypes.DWORD(value)
            _dwm.DwmSetWindowAttribute(h, attr, ctypes.byref(v), ctypes.sizeof(v))


def _icon_image() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((4, 4, 60, 60), fill="#F26B3A")
    return img


def _title(b: Banner, store, now: datetime) -> str:
    n = len(b.items) + b.more
    if b.kind == "timed":
        return "Due now"
    if b.kind == "nag":
        return f"{n} thing{'s' if n != 1 else ''} still open"
    today = now.date()
    m = sum(1 for r in store.open_items(now) + store.later_items(now)
            if r.due_at and r.due_at.date() == today)
    hello = "Good morning" if now.hour < 12 else "Today"
    return f"{hello} — {n} open" + (f", {m} timed today" if m else "")


def main() -> None:
    log_dir = Path(os.environ["APPDATA"]) / "Nudge"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=log_dir / "nudge.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if sys.stderr is None:  # pythonw: libraries that print (tqdm, warnings) would crash
        sys.stdout = sys.stderr = open(os.devnull, "w")

    if not start_instance_server(on_open=lambda: main_win.show()):
        return
    path = Path(os.environ.get("NUDGE_DATA") or data_path())  # NUDGE_DATA: test override
    first_run = not path.exists()
    store = Store(path)
    store.load()
    if first_run:
        store.save()  # the main window only auto-opens on the very first run
    install_autostart(f'"{Path(sys.executable).with_name("pythonw.exe")}" -m nudge')
    log.info("starting, data=%s", path)

    recorder, transcriber = Recorder(), Transcriber()

    def warm():
        try:
            transcriber.warm_up()
        except Exception:
            log.exception("whisper warm-up failed")
    threading.Thread(target=warm, daemon=True).start()

    # ---- banner: placed/shown with Win32 directly. pywebview's show() calls Activate()
    # (focus steal) and its move() adds SWP_SHOWWINDOW; the process is system-DPI-aware
    # (pywebview calls SetProcessDPIAware), so the work area is physical px and CSS px
    # scale by the window DPI.
    banner_h = [120]

    def hwnd() -> int:
        return banner_win.native.Handle.ToInt32()

    def place_banner():
        h = hwnd()
        s = _user32.GetDpiForWindow(h) / 96
        l, t, r, _ = primary_work_area()
        w = round(BANNER_W * s)
        _user32.SetWindowPos(h, -1, l + (r - l - w) // 2, t + round(BANNER_TOP * s),  # HWND_TOPMOST
                             w, round(banner_h[0] * s), 0x0010)  # SWP_NOACTIVATE

    def render(b: Banner):
        now = datetime.now()
        view = {"kind": b.kind, "title": _title(b, store, now),
                "items": [item_view(r, now) for r in b.items], "more": b.more}
        banner_win.evaluate_js(f"render({json.dumps(view)})")

    def _raise_banner():
        place_banner()
        _user32.ShowWindow(hwnd(), 4)  # SW_SHOWNOACTIVATE

    def show_banner(b: Banner):
        if scheduler.new_timed:  # read synchronously: set by tick() right before calling us
            play_timed_sound()
        if not _user32.IsWindowVisible(hwnd()):
            _raise_banner()
        render(b)

    def hide_banner():
        _user32.ShowWindow(hwnd(), 0)  # SW_HIDE
        banner_win.evaluate_js("current = null; document.getElementById('banner').hidden = true")

    def on_banner_resize(h):
        banner_h[0] = int(h)
        place_banner()

    def on_banner_action(action):
        hide_banner()
        if action == "open":
            main_win.show()

    def on_change():
        main_win.evaluate_js("refresh()")
        cur = scheduler.current
        if not cur:  # also re-render while hidden for fullscreen, so it comes back current
            return
        now = datetime.now()
        open_ids = {r.id for r in store.open_items(now)}
        items = [r for r in cur.items if r.id in open_ids]
        if items:
            render(Banner(cur.kind, items, cur.more))
        else:
            scheduler.banner_closed(cur)
            hide_banner()

    scheduler = Scheduler(store, show_banner, is_fullscreen_anywhere)
    api = Api(store, scheduler, recorder, transcriber)
    api.on_change, api.on_banner_action, api.on_banner_resize = on_change, on_banner_action, on_banner_resize

    main_win = webview.create_window(
        "Nudge", str(UI / "main.html"), js_api=api, width=400, height=600,
        hidden=not first_run, background_color="#191B24")
    banner_win = webview.create_window(
        "Nudge banner", str(UI / "banner.html"), js_api=api, width=BANNER_W, height=120,
        frameless=True, on_top=True, focus=False, hidden=True, easy_drag=False,
        background_color="#23252F")
    main_win.events.loaded += lambda: _style_window(main_win.native.Handle.ToInt32(), caption=0x241B19)
    quitting = False

    def on_closing():
        if quitting:
            return True
        main_win.hide()
        return False  # cancel: closing the window only hides it
    main_win.events.closing += on_closing

    def tick_loop():
        banner_win.events.loaded.wait()
        # no taskbar button / Alt-Tab entry for the banner (WS_EX_TOOLWINDOW)
        _user32.SetWindowLongW(hwnd(), -20, _user32.GetWindowLongW(hwnd(), -20) | 0x80)
        _style_window(hwnd(), border=0x4A3D3A)  # rounded corners + subtle hairline border
        while True:
            try:
                # a fullscreen app started after the banner appeared: get out of its way, come back after
                fs, shown = is_fullscreen_anywhere(), _user32.IsWindowVisible(hwnd())
                if fs and shown:
                    _user32.ShowWindow(hwnd(), 0)  # SW_HIDE, keeps the rendered content
                elif not fs and not shown and scheduler.current is not None:
                    _raise_banner()
                scheduler.tick()
            except Exception:
                log.exception("tick failed")
            time.sleep(15)
    threading.Thread(target=tick_loop, daemon=True).start()

    def record():
        main_win.show()
        for _ in range(20):  # main.js ignores startRecording() until pywebview.ready
            if main_win.evaluate_js("ready && (startRecording(), true)"):
                return
            time.sleep(0.25)
        log.warning("startRecording: main window JS not ready")

    def quit_app(icon):
        nonlocal quitting
        quitting = True
        icon.stop()
        threading.Timer(5, os._exit, (0,)).start()  # fallback if the GUI loop doesn't end
        banner_win.destroy()
        main_win.destroy()

    icon = pystray.Icon("Nudge", _icon_image(), "Nudge", pystray.Menu(
        pystray.MenuItem("Open", lambda: main_win.show(), default=True),
        pystray.MenuItem("Record", record),
        pystray.MenuItem("Pause nags 1h", lambda: scheduler.pause_nags(datetime.now() + timedelta(hours=1))),
        pystray.MenuItem("Quit", quit_app)))
    icon.run_detached()

    webview.start()
    log.info("exited")
    logging.shutdown()
    os._exit(0)  # don't wait on CTranslate2/WebView2 threads
