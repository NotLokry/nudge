import logging
import os
import platform
import re
import threading
import urllib.parse
import webbrowser
from datetime import datetime, time, timedelta

from nudge.parser import format_for_edit, parse
from nudge.schedule import naggable
from nudge.store import set_setting, settings_to, streak
from nudge import REPO, __version__
from nudge.update import Updater, frozen, variant
from nudge.system import (list_sounds, mic_blocked, monitors, open_folder, open_mic_settings, play_sound,
                          windows_accent, windows_light_theme)

log = logging.getLogger(__name__)
_JUNK = {"thank you", "thanks for watching", "you", "bye"}
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_BAD = {"ok": False, "error": "Bad request"}
_SNOOZE = {"30m": timedelta(minutes=30), "1h": timedelta(hours=1), "3h": timedelta(hours=3),
           "10m": timedelta(minutes=10)}


def is_junk_transcript(text: str) -> bool:
    t = re.sub(r"[^\w\s]", "", text).strip().lower()
    return not t or t in _JUNK


def _when(dt: datetime, now: datetime) -> str:
    hm = dt.strftime("%H:%M")
    days = (dt.date() - now.date()).days
    if days == 0:
        return hm
    if days == 1:
        return f"tomorrow {hm}"
    if 1 < days <= 6:
        return f"{_DAYS[dt.weekday()]} {hm}"
    return f"{dt:%b} {dt.day}"


def _overdue(mins: int) -> str:
    return f"overdue {mins // 1440}d" if mins >= 1440 else (
        f"overdue {mins // 60}h" if mins >= 60 else f"overdue {mins}m")


def _deadline_meta(dl: datetime, now: datetime) -> str:
    if dl <= now:
        return _overdue(max(1, int((now - dl).total_seconds() // 60)))
    days = (dl.date() - now.date()).days
    hm = "" if dl.time() == time(23, 59) else f" {dl:%H:%M}"
    if days == 0:
        return f"due today{hm}"
    if days == 1:
        return f"due tomorrow{hm}"
    if days <= 6:
        return f"due {_DAYS[dl.weekday()]}{hm}"
    return f"due {dl:%b} {dl.day}"


def _streak_label(r, history, now: datetime) -> str:
    done = {h.done_at.date() for h in history if h.reminder_id == r.id}
    n = streak(r.recurrence, done, now.date()) if done else 0
    if n < 2:
        return ""
    unit = {"daily": "days"}.get(r.recurrence.kind) or (
        "weeks" if r.recurrence.kind == "weekly" and len(r.recurrence.days) == 1 else "in a row")
    return f" · 🔥 {n} {unit}"


def _meta(r, now: datetime, history=()) -> str:
    rec = r.recurrence
    if rec:
        label = {"daily": "daily", "weekdays": "weekdays",
                 "weekly": ", ".join(_DAYS[d] for d in sorted(rec.days)),
                 "every_n_days": f"every {rec.n} days"}[rec.kind]
        return f"↻ {label}" + (f" {rec.time}" if rec.time else "") + _streak_label(r, history, now)
    if r.deadline and not r.due_at:
        return _deadline_meta(r.deadline, now)
    if r.due_at:
        if r.due_at <= now:
            mins = int((now - r.due_at).total_seconds() // 60)
            if mins < 1:
                return "now"
            return _overdue(mins)
        return _when(r.due_at, now)
    age = now - max(r.created_at, r.snoozed_until or datetime.min)
    return f"{age.days}d ago" if age.days >= 1 else ""


def item_view(r, now: datetime, history=()) -> dict:
    due = bool(r.due_at and r.due_at <= now) or bool(r.deadline and r.deadline.date() <= now.date())
    return {"id": r.id, "text": r.text, "meta": _meta(r, now, history), "overdue": due,
            "recurring": r.recurrence is not None, "important": r.important}


def done_view(store, now: datetime) -> dict:
    out = {"today": [], "week": [], "earlier": []}
    week_start = datetime.combine(now.date() - timedelta(days=now.weekday()), time.min)
    for h in sorted(store.history, key=lambda h: h.done_at, reverse=True):
        d = h.done_at
        if d.date() == now.date():
            key, when = "today", d.strftime("%H:%M")
        elif d >= week_start:
            key, when = "week", _DAYS[d.weekday()]
        else:
            key, when = "earlier", f"{d:%b} {d.day}"
        out[key].append({"id": h.reminder_id, "text": h.text, "when": when})
    return out


def issue_url(log_path) -> str:
    """A pre-filled GitHub issue: version, Windows version, build and the last log lines, with the
    user's home folder replaced by %USERPROFILE%. The user sees and edits it before submitting."""
    try:
        lines = [l for l in open(log_path, encoding="utf-8", errors="replace").read().splitlines()
                 if "httpx" not in l][-25:]
    except OSError:
        lines = ["(no log found)"]
    home = os.path.expanduser("~")
    logtxt = "\n".join(lines).replace(home, "%USERPROFILE%")[-3500:]  # keeps the URL under browser limits
    body = (f"**What happened?**\n\n\n**What did you expect?**\n\n\n"
            f"**Steps to reproduce**\n1. \n\n---\n"
            f"Nudge {__version__} ({'portable ' + variant() if frozen() else 'from source'}) · "
            f"{platform.platform()}\n\n<details><summary>Recent log</summary>\n\n```\n{logtxt}\n```\n</details>\n")
    return f"https://github.com/{REPO}/issues/new?" + urllib.parse.urlencode(
        {"title": "Problem: ", "body": body, "labels": "bug"})


class Api:
    def __init__(self, store, scheduler, recorder, transcriber, clock=datetime.now, updater=None):
        self._updater = updater or Updater()
        self._store, self._scheduler = store, scheduler
        self._recorder, self._transcriber, self._clock = recorder, transcriber, clock
        self.on_change = lambda: None
        self.on_banner_action = lambda action: None
        self.on_banner_resize = lambda height: None
        self.on_settings = lambda key: None
        self.on_window = lambda action: None

    # ---- internals ----
    def _commit(self, user_action=False):
        self._store.save()
        if user_action:
            self._scheduler.on_user_action()
        self.on_change()

    def _close_banner(self, cur, action="close"):
        if self._scheduler.current is not None and self._scheduler.current is not cur:
            return  # a newer banner replaced the one acted on: leave it up
        self._scheduler.banner_closed(cur)
        self.on_banner_action(action)

    def _parse(self, text: str, now: datetime):
        p = parse(text, now)
        if not p.text.strip():  # time-only input: keep the time, use the input as the title
            t = text.strip()
            p.text = t[:1].upper() + t[1:]
        return p

    def _snooze_until(self, what: str, now: datetime) -> datetime:
        if what == "tomorrow":
            return datetime.combine(now.date() + timedelta(days=1), self._store.settings.quiet_end)
        return now + _SNOOZE[what]

    # ---- reads ----
    def list(self) -> dict:
        now, s = self._clock(), self._store
        st = s.settings
        return {"open": [item_view(r, now, s.history) for r in s.open_items(now)],
                "later": [{**item_view(r, now), "meta": "until " + _when(r.snoozed_until, now)}
                          for r in s.later_items(now)],
                "done": done_view(s, now),
                "look": self.look(),
                "update": (u if (u := self.update_status())["status"] in ("available", "downloading", "ready")
                           and not u["skipped"] else None),
                "welcome": not st.welcome_done}

    def look(self) -> dict:
        """What both windows need to theme themselves; "auto" and "system" are resolved here."""
        st = self._store.settings
        theme = st.theme if st.theme != "auto" else ("light" if windows_light_theme() else "dark")
        accent = windows_accent() if st.accent == "system" else st.accent
        return {"theme": theme, "accent": accent, "size": st.banner_size,
                "glass": st.window_style, "opacity": st.opacity,
                "position": st.position, "animation": st.animation}

    def get_settings(self) -> dict:
        main = {m["name"] for m in monitors() if m["primary"]}
        screens = [{"value": "primary", "label": "Main screen"},
                   {"value": "mouse", "label": "Screen with the mouse"}]
        screens += [{"value": m["name"],
                     "label": f"Screen {i} · {m['size'][0]}×{m['size'][1]}" + (" · main" if m["name"] in main else "")}
                    for i, m in enumerate(monitors(), 1)]
        return {"values": settings_to(self._store.settings), "screens": screens,
                "sounds": list_sounds(), "look": self.look(),
                "windows_theme": "light" if windows_light_theme() else "dark",
                "windows_accent": windows_accent()}

    # ---- window controls (custom title bar) and the settings preview ----
    def test_banner(self) -> None:
        self.on_window("test")

    def minimize(self) -> None:
        self.on_window("minimize")

    def hide_main(self) -> None:
        self.on_window("hide")

    def set_setting(self, key: str, value) -> dict:
        if not isinstance(key, str) or not set_setting(self._store.settings, key, value):
            return {"ok": False, "error": "That value isn't allowed"}
        self._store.save()
        self._scheduler.on_user_action()  # a new nag range/escalation takes effect from now
        self.on_settings(key)
        self.on_change()
        return {"ok": True, "values": settings_to(self._store.settings)}

    def preview_sound(self, name: str) -> None:
        if isinstance(name, str):
            play_sound(name, self._store.settings.volume)

    def edit_text(self, id: str) -> str:
        r = self._store.get(id)
        return format_for_edit(r, self._clock()) if r else ""

    # ---- adding ----
    def add_text(self, text: str) -> dict:
        if not isinstance(text, str):
            return _BAD
        if not text.strip():
            return {"ok": False, "error": "Empty reminder"}
        now = self._clock()
        r = self._store.add(self._parse(text, now), now)
        self._commit(True)  # restart the nag timer: no nag right after adding on a quiet day
        return {"ok": True, "id": r.id}

    def start_recording(self) -> dict:
        if mic_blocked():  # check first: a blocked mic records silence without any error
            return {"ok": False, "error": "Windows is blocking the microphone for desktop apps", "fix": "mic"}
        try:
            self._recorder.start()
        except RuntimeError:
            return {"ok": False, "error": "No microphone found"}
        return {"ok": True}

    def open_mic_settings(self) -> None:
        open_mic_settings()

    def speech_status(self) -> dict:
        t = self._transcriber
        return {"status": getattr(t, "status", "ready"), "progress": getattr(t, "progress", 0),
                "error": getattr(t, "error", "")}

    def retry_speech(self) -> None:
        def warm():
            try:
                self._transcriber.warm_up()
            except Exception:
                log.exception("speech model retry failed")
        threading.Thread(target=warm, daemon=True).start()

    def about(self) -> dict:
        return {"version": __version__, "data_dir": str(self._store.path.parent), "repo": REPO}

    # ---- updates, problem reports, documents ----
    def update_status(self) -> dict:
        u = self._updater.view()
        u["skipped"] = self._store.state.get("skipped_version") == u["version"]
        return u

    def check_update(self) -> dict:
        self._store.state["last_update_check"] = self._clock().isoformat()
        self._store.save()
        return self._updater.check()

    def install_update(self) -> dict:
        u = self._updater
        if u.status != "available":
            return _BAD
        if not u.view()["can_install"]:  # running from source: show the release page instead
            webbrowser.open(u.page)
            return {"ok": True, "opened": True}
        threading.Thread(target=u.download_and_install, args=(lambda: self.on_window("quit"),),
                         daemon=True).start()
        return {"ok": True}

    def skip_update(self) -> None:
        self._store.state["skipped_version"] = self._updater.version
        self._store.save()

    def report_problem(self) -> None:
        webbrowser.open(issue_url(self._store.path.parent / "nudge.log"))

    def open_doc(self, which: str) -> dict:
        page = {"terms": "TERMS.md", "privacy": "PRIVACY.md", "guide": "README.md#how-to-use",
                "releases": "releases"}.get(which)
        if not page:
            return _BAD
        base = f"https://github.com/{REPO}"
        webbrowser.open(f"{base}/{page}" if page == "releases" else f"{base}/blob/main/{page}")
        return {"ok": True}

    def open_data_folder(self) -> None:
        open_folder(self._store.path.parent)

    def stop_recording(self) -> dict:
        # stop() is idempotent: after the max-length auto-stop it still returns the kept audio
        audio = self._recorder.stop()
        if audio is None or len(audio) == 0:
            return {"ok": False, "error": "Not recording"}
        try:
            text = self._transcriber.transcribe(audio)
        except Exception:
            log.exception("transcription failed")
            return {"ok": False, "error": "Transcription failed"}
        if is_junk_transcript(text):
            return {"ok": False, "error": "Didn't catch that"}
        return self.add_text(text)

    # ---- mutations ----
    def complete(self, id: str) -> None:
        self._store.complete(id, self._clock())
        self._commit(True)

    def uncomplete(self, id: str) -> None:
        self._store.uncomplete(id)
        self._commit()

    def snooze(self, id: str, what: str):
        if what not in ("30m", "1h", "3h", "tomorrow"):
            return _BAD
        self._store.snooze(id, self._snooze_until(what, self._clock()))
        self._commit(True)

    def save_edit(self, id: str, text: str) -> dict:
        if not isinstance(text, str):
            return _BAD
        if not text.strip():
            return {"ok": False, "error": "Empty reminder"}
        now = self._clock()
        self._store.edit(id, self._parse(text, now), now)
        self._commit()
        return {"ok": True}

    def clear_time(self, id: str) -> None:
        self._store.clear_time(id)
        self._commit()

    def set_important(self, id: str, on: bool) -> None:
        self._store.set_important(id, on)
        self._commit()

    def open_link(self, url: str) -> dict:
        """Opens a link from a reminder's text in the default browser — web links only."""
        if not isinstance(url, str) or not re.fullmatch(r"https?://[^\s\"'<>]+", url):
            return _BAD
        webbrowser.open(url)
        return {"ok": True}

    def delete(self, id: str) -> None:
        self._store.delete(id)
        self._commit()

    # ---- banner ----
    def banner_action(self, action: str, id: str = None):
        now, cur = self._clock(), self._scheduler.current
        if action == "done":
            self._store.complete(id, now)
            if cur:
                cur.items = [r for r in cur.items if r.id != id]  # ponytail: no refill from `more`
            self._store.save()
            self._scheduler.on_user_action()
            self.on_change()
            if not (cur and cur.items):
                self._close_banner(cur)
            return
        if action in ("snooze_all_1h", "snooze_10m", "snooze_1h"):
            until = now + (_SNOOZE["10m"] if action == "snooze_10m" else _SNOOZE["1h"])
            targets = ([r for r in naggable(self._store.open_items(now), now) if not r.important]
                       if action == "snooze_all_1h"  # starred reminders keep nagging
                       else cur.items if cur else [])
            for r in targets:
                self._store.snooze(r.id, until)
            self._store.save()
            self._scheduler.on_user_action()
            self.on_change()
            self._close_banner(cur)
        elif action == "dismiss":
            self._scheduler.on_user_action()
            self._close_banner(cur)
        elif action == "open":
            self._close_banner(cur, "open")
        else:
            return _BAD

    def banner_resize(self, height_px: int) -> None:
        self.on_banner_resize(height_px)
