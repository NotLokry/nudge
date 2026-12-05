"""Wires store, scheduler, speech, API, windows and tray together."""
import ctypes
from ctypes import wintypes
import json
import logging
import os
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pystray
import webview
from PIL import Image, ImageDraw

from nudge.api import Api, item_view
from nudge.models import Banner, Reminder
from nudge.schedule import Scheduler
from nudge.speech import Recorder, Transcriber
from nudge.store import Store, app_dir, data_path, legacy_dir
from nudge import __version__
from nudge.winsys import (ensure_start_menu_shortcut, install_autostart, is_fullscreen_anywhere, play_sound,
                          remove_autostart, start_instance_server, work_area_for)

log = logging.getLogger("nudge")
UI = Path(__file__).with_name("ui")
BANNER_W = {"regular": 460, "compact": 380}  # CSS px
MARGIN = 12  # CSS px from the screen edge
# per theme: (dark title bar?, caption COLORREF, banner border COLORREF) — COLORREF is 0x00BBGGRR
FRAME = {"dark": (1, 0x241B19, 0x4A3D3A), "light": (0, 0xF7F2F2, 0xDCD8D8)}
_user32 = ctypes.WinDLL("user32")  # private instance: pywebview uses windll.user32 untyped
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
    "none": (0, 0, 0),             # ACCENT_DISABLED (solid: the page paints an opaque background)
    "clear": (2, 2, 0x00000000),   # ACCENT_ENABLE_TRANSPARENTGRADIENT, fully transparent: sharp, no blur
    "blur": (3, 0, 0),             # ACCENT_ENABLE_BLURBEHIND (acrylic, state 4, looks the same + grain)
}


def _backdrop(h: int, kind: str) -> None:
    """Sets what shows behind the window. Unlike the DWM acrylic backdrop this also works while the
    window is inactive (the banner never takes focus). Windows offers no blur radius, only these
    levels. ponytail: undocumented but long-stable API (WCA_ACCENT_POLICY); swap for
    DWMWA_SYSTEMBACKDROP_TYPE if Windows ever drops it."""
    policy = _AccentPolicy(*_BACKDROP[kind], 0)
    data = _CompositionData(19, ctypes.cast(ctypes.byref(policy), ctypes.c_void_p), ctypes.sizeof(policy))
    _user32.SetWindowCompositionAttribute(h, ctypes.byref(data))


def _style_window(h: int, dark: int = 1, **colors) -> None:
    """Windows 11 look: dark/light frame, rounded corners, optional caption/border COLORREF (0x00BBGGRR).
    Older Windows just ignores the attributes (the call returns an error HRESULT, no exception)."""
    for attr, value in ((20, dark), (33, 2),  # DWMWA_USE_IMMERSIVE_DARK_MODE, CORNER_PREFERENCE=round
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
    if b.kind == "test":
        return "Test banner — change Settings to see it update"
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
    home = app_dir()  # portable "data" folder next to Nudge.exe, else %APPDATA%\Nudge
    home.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=home / "nudge.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if sys.stderr is None:  # pythonw: libraries that print (tqdm, warnings) would crash
        sys.stdout = sys.stderr = open(os.devnull, "w")

    port = int(os.environ.get("NUDGE_PORT", 47821))  # NUDGE_PORT: test runs beside the real app
    if not start_instance_server(on_open=lambda: main_win.show(), port=port):
        return
    path = Path(os.environ.get("NUDGE_DATA") or data_path())  # NUDGE_DATA: test override
    legacy = legacy_dir() / "data.json"
    if not path.exists() and legacy.exists() and legacy != path and "NUDGE_DATA" not in os.environ:
        shutil.copy2(legacy, path)  # first portable start: bring the reminders along (original kept)
        log.info("imported reminders from %s", legacy)
    first_run = not path.exists()
    store = Store(path)
    store.load()
    if first_run:
        store.save()  # the main window only auto-opens on the very first run
    autostart_cmd = (f'"{sys.executable}"' if getattr(sys, "frozen", False)  # Nudge.exe (PyInstaller)
                     else f'"{Path(sys.executable).with_name("pythonw.exe")}" -m nudge')

    def apply_autostart():
        if "NUDGE_DATA" in os.environ:  # test copy: never repoint the real startup entry
            return
        try:
            install_autostart(autostart_cmd) if store.settings.autostart else remove_autostart()
        except OSError:
            log.exception("autostart")
    apply_autostart()
    if getattr(sys, "frozen", False) and "NUDGE_DATA" not in os.environ:
        threading.Thread(target=lambda: ensure_start_menu_shortcut(sys.executable), daemon=True).start()
    log.info("starting %s, data=%s", __version__, path)

    recorder, transcriber = Recorder(), Transcriber(models_dir=home / "models")

    def warm():
        try:
            transcriber.warm_up()
        except Exception:
            log.exception("whisper warm-up failed")
    threading.Thread(target=warm, daemon=True).start()

    # ---- banner: placed with Win32 directly. pywebview's show() calls Activate() (focus steal)
    # and its move() adds SWP_SHOWWINDOW; the process is system-DPI-aware (pywebview calls
    # SetProcessDPIAware), so the work area is physical px and CSS px scale by the window DPI.
    # The window is never hidden: "hidden" = parked off-screen with an empty, transparent page.
    # A really hidden WebView shows a stale black frame when shown again; a parked one keeps
    # composing, so the slide-in animation starts clean.
    banner_h = [120]
    banner_area = [None]  # work area picked when the banner appears ("mouse" screen doesn't jump mid-show)
    on_screen = [False]
    hide_gen = [0]
    PARKED = -32000

    def hwnd() -> int:
        return banner_win.native.Handle.ToInt32()

    def place_banner():
        h, st = hwnd(), store.settings
        s = _user32.GetDpiForWindow(h) / 96
        l, t, r, b = banner_area[0] or work_area_for(st.screen)
        w, ht, m = round(BANNER_W[st.banner_size] * s), round(banner_h[0] * s), round(MARGIN * s)
        vert, horiz = st.position.split("-")
        x = {"left": l + m, "center": l + (r - l - w) // 2, "right": r - w - m}[horiz]
        y = {"top": t + m, "middle": t + (b - t - ht) // 2, "bottom": b - ht - m}[vert]
        if not on_screen[0]:
            x = y = PARKED
        _user32.SetWindowPos(h, -1, x, y, w, ht, 0x0010)  # HWND_TOPMOST, SWP_NOACTIVATE

    def park_banner():
        on_screen[0] = False
        place_banner()

    def render(b: Banner):
        now = datetime.now()
        view = {"kind": b.kind, "title": _title(b, store, now), "look": api.look(),
                "items": [item_view(r, now, store.history) for r in b.items], "more": b.more}
        banner_win.evaluate_js(f"render({json.dumps(view)})")

    def _raise_banner():
        banner_area[0] = work_area_for(store.settings.screen)
        on_screen[0] = True
        place_banner()
        _user32.ShowWindow(hwnd(), 4)  # SW_SHOWNOACTIVATE (no-op once shown parked at startup)

    def arm_auto_hide(b: Banner):
        hide_gen[0] += 1
        gen, secs = hide_gen[0], store.settings.auto_hide
        if not secs:
            return

        def fire():
            if hide_gen[0] == gen and scheduler.current is b:  # still the same, untouched banner
                scheduler.banner_closed(b)
                hide_banner()
        threading.Timer(secs, fire).start()

    def show_banner(b: Banner):
        st, fresh = store.settings, not on_screen[0]
        # new_timed is read synchronously: tick() sets it right before calling us
        if st.sound_when == "all" and (fresh or scheduler.new_timed) or \
                st.sound_when == "timed" and scheduler.new_timed:
            play_sound(st.sound, st.volume)
        if fresh:
            _raise_banner()
        render(b)
        arm_auto_hide(b)

    def hide_banner():
        if on_screen[0] and store.settings.animation != "none":
            banner_win.evaluate_js("leave()")  # slide/fade out toward its edge, then park
            time.sleep(0.2)
        park_banner()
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
        if cur.kind == "test":  # demo items aren't real reminders: just re-render with the new look
            if cur.items:
                render(cur)
            else:
                scheduler.banner_closed(cur)
                hide_banner()
            return
        now = datetime.now()
        open_ids = {r.id for r in store.open_items(now)}
        items = [r for r in cur.items if r.id in open_ids]
        if items:
            render(Banner(cur.kind, items, cur.more))
        else:
            scheduler.banner_closed(cur)
            hide_banner()

    applied_theme = [None]

    def style_frames():
        theme = api.look()["theme"]
        dark, caption, border = FRAME[theme]
        if main_win.native:  # created by the GUI thread; restyled again by its loaded event
            _style_window(main_win.native.Handle.ToInt32(), dark, caption=caption)
        if banner_win.native:
            _style_window(hwnd(), dark, border=border)
        applied_theme[0] = theme

    def apply_glass():
        """See-through and frosted: the page paints its background at `opacity` %, text stays solid,
        and Windows draws the desktop behind it (sharp for see-through, blurred for frosted).
        The WebView is made transparent once over a black form (black = glass for DWM's extended frame);
        in solid mode the page paints an opaque background, so it looks exactly as before."""
        from System import Func, Type  # pythonnet: loaded by pywebview's WinForms backend
        from System.Drawing import Color
        st = store.settings
        for win in (main_win, banner_win):
            form = win.native
            if not form:
                continue

            def do(form=form):
                form.BackColor = Color.Black
                form.webview.DefaultBackgroundColor = Color.Transparent
                form.Opacity = 1.0  # never fade the whole window: text must stay solid
            # solid also uses "clear": the opaque card/page covers it, and the empty window area
            # around a sliding banner stays invisible instead of black
            kind = {"solid": "clear", "clear": "clear", "frosted": "blur"}[st.window_style]
            try:
                form.Invoke(Func[Type](do))
                _backdrop(form.Handle.ToInt32(), kind)
            except Exception:
                log.exception("window style")

    def test_banner():
        now, st = datetime.now(), store.settings
        demo = [Reminder("demo-1", "This is how a reminder looks", now - timedelta(hours=2), due_at=now),
                Reminder("demo-2", "Change Position or Size and watch me move", now),
                Reminder("demo-3", "Done, Snooze or Dismiss closes this", now)]
        b = Banner("test", demo[:st.banner_items])
        scheduler.current = b
        if st.sound_when != "off":
            play_sound(st.sound, st.volume)
        if not on_screen[0]:
            _raise_banner()
        render(b)
        arm_auto_hide(b)

    def on_window(action):
        if action == "test":
            test_banner()
        elif action == "minimize":
            main_win.minimize()
        elif action == "hide":
            main_win.hide()
        elif action == "quit":  # the updater's helper restarts Nudge once this process is gone
            quit_app(icon)

    def on_settings(key):
        try:  # the setting is already saved; applying it to the windows must never undo that
            if key == "autostart":
                apply_autostart()
            if key in ("window_style", "opacity"):
                apply_glass()
            if key == "theme":
                style_frames()
            if key in ("screen", "position", "banner_size") and on_screen[0]:
                banner_area[0] = work_area_for(store.settings.screen)
                place_banner()
            if key == "auto_hide" and scheduler.current is not None:
                arm_auto_hide(scheduler.current)
        except Exception:
            log.exception("applying setting %s", key)

    scheduler = Scheduler(store, show_banner, is_fullscreen_anywhere)
    api = Api(store, scheduler, recorder, transcriber)
    api.on_change, api.on_banner_action, api.on_banner_resize = on_change, on_banner_action, on_banner_resize
    api.on_settings, api.on_window = on_settings, on_window

    # custom title bar: drag by the bar itself (not its buttons/text), fixed size
    webview.settings["DRAG_REGION_DIRECT_TARGET_ONLY"] = True
    main_win = webview.create_window(
        "Nudge", str(UI / "main.html"), js_api=api, width=400, height=620,
        hidden=not first_run, frameless=True, resizable=False, easy_drag=False,
        background_color="#191B24")
    banner_win = webview.create_window(
        "Nudge banner", str(UI / "banner.html"), js_api=api, width=BANNER_W["regular"], height=120,
        frameless=True, on_top=True, focus=False, hidden=True, easy_drag=False,
        background_color="#23252F")
    main_win.events.loaded += style_frames
    main_win.events.loaded += apply_glass
    quitting = False

    def on_closing():
        if quitting:
            return True
        main_win.hide()
        return False  # cancel: closing the window only hides it
    main_win.events.closing += on_closing

    def on_banner_closing():
        # The banner lives for the whole session (parked off-screen when idle). Something outside
        # Nudge once closed it (a WM_CLOSE from Windows or another app), which left a disposed
        # form behind and broke every later banner call. Only Quit may close it.
        if quitting:
            return True
        log.warning("blocked an outside request to close the banner window")
        return False
    banner_win.events.closing += on_banner_closing

    def follow_mouse():
        """"Screen with the mouse": a banner already showing moves to the screen the mouse goes to."""
        while True:
            time.sleep(0.3)
            try:
                if on_screen[0] and store.settings.screen == "mouse":
                    area = work_area_for("mouse")
                    if area != banner_area[0]:
                        banner_area[0] = area
                        place_banner()
                        banner_win.evaluate_js("enter()")
            except Exception:
                log.exception("follow mouse failed")
                time.sleep(30)  # don't flood the log if it keeps failing

    def tick_loop():
        banner_win.events.loaded.wait()  # never wait on the main window: it may stay hidden all day
        # no taskbar button / Alt-Tab entry for the banner (WS_EX_TOOLWINDOW)
        _user32.SetWindowLongW(hwnd(), -20, _user32.GetWindowLongW(hwnd(), -20) | 0x80)
        style_frames()  # rounded corners, title bar and banner border in the theme's colours
        apply_glass()
        park_banner()
        _user32.ShowWindow(hwnd(), 4)  # shown once, parked off-screen, for good (see place_banner)
        threading.Thread(target=follow_mouse, daemon=True).start()
        while True:
            try:
                if api.look()["theme"] != applied_theme[0]:  # "Match Windows" and Windows switched
                    style_frames()
                last = store.state.get("last_update_check")
                if store.settings.check_updates and "NUDGE_DATA" not in os.environ and (
                        not last or datetime.now() - datetime.fromisoformat(last) > timedelta(days=1)):
                    threading.Thread(target=lambda: (api.check_update(), on_change()), daemon=True).start()
                # a fullscreen app started after the banner appeared: get out of its way, come back after
                fs = not store.settings.over_fullscreen and is_fullscreen_anywhere()
                shown = on_screen[0]
                if fs and shown:
                    park_banner()  # keeps the rendered content for when it comes back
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
