import json
import os
import re
import sys
import threading
import uuid
from dataclasses import fields
from datetime import date, datetime, time, timedelta
from pathlib import Path

from nudge.models import HistoryEntry, Parsed, Recurrence, Reminder, Settings


def legacy_dir() -> Path:
    """%APPDATA%/Nudge on Windows, ~/.local/share/nudge on Linux."""
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "Nudge"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nudge"


def app_dir() -> Path:
    """Where reminders, settings, the log and the speech model live.
    Nudge.exe is portable: a "data" folder next to the exe, unless that folder isn't writable
    (e.g. under Program Files). Running from source (python -m nudge) uses %APPDATA%\\Nudge."""
    if getattr(sys, "frozen", False):
        d = Path(sys.executable).parent / "data"
        try:
            d.mkdir(exist_ok=True)
            probe = d / ".write-test"
            probe.write_text("ok")
            probe.unlink()
            return d
        except OSError:
            pass
    return legacy_dir()


def data_path() -> Path:
    return app_dir() / "data.json"


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def next_occurrence(rec: Recurrence, after: datetime, day_start: time) -> datetime:
    t = _hm(rec.time) if rec.time else day_start
    if rec.kind == "every_n_days":
        cand = datetime.combine(after.date(), t)
        return cand if cand > after else datetime.combine(after.date() + timedelta(days=max(1, rec.n)), t)
    for i in range(8):
        d = after.date() + timedelta(days=i)
        cand = datetime.combine(d, t)
        if cand <= after:
            continue
        if (rec.kind == "daily" or (rec.kind == "weekdays" and d.weekday() < 5)
                or (rec.kind == "weekly" and d.weekday() in rec.days)):
            return cand
    raise ValueError(f"no occurrence for {rec}")  # e.g. weekly with no days


def streak(rec: Recurrence, done: set[date], today: date) -> int:
    """How many occurrences in a row were done, counting back from today. Today's occurrence not
    done yet doesn't break it (the day isn't over). every_n_days: done dates no more than n apart."""
    if rec.kind == "every_n_days":
        ds = sorted(done, reverse=True)
        if not ds or (today - ds[0]).days > rec.n:
            return 0
        n = 1
        for a, b in zip(ds, ds[1:]):
            if (a - b).days > rec.n:
                break
            n += 1
        return n
    n, d = 0, today
    for _ in range(800):  # ~2 years of daily, plenty for any rule
        if (rec.kind == "daily" or (rec.kind == "weekdays" and d.weekday() < 5)
                or (rec.kind == "weekly" and d.weekday() in rec.days)):
            if d in done:
                n += 1
            elif d != today:
                break
        d -= timedelta(days=1)
    return n


def _dt(s):
    return datetime.fromisoformat(s) if s else None


def _iso(d):
    return d.isoformat() if d else None


def _rec_to(r):
    return None if r is None else {"kind": r.kind, "days": r.days, "n": r.n, "time": r.time}


def _rec_from(d):
    return None if d is None else Recurrence(d["kind"], list(d.get("days", [])), d.get("n", 1), d.get("time"))


# Allowed values per setting; a callable validates free-form values. Booleans are checked by type.
_CHOICES = {
    "position": {f"{v}-{h}" for v in ("top", "middle", "bottom") for h in ("left", "center", "right")},
    "window_style": {"solid", "clear", "frosted"},
    "opacity": lambda v: isinstance(v, int) and 20 <= v <= 100,
    "auto_hide": {0, 10, 30, 60},
    "animation": {"slide", "fade", "none"},
    "banner_size": {"regular", "compact"},
    "banner_items": {3, 5, 8},
    "sound_when": {"off", "timed", "all"},
    "theme": {"dark", "light", "auto"},
    "nag_min": lambda v: isinstance(v, int) and 10 <= v <= 240,
    "nag_max": lambda v: isinstance(v, int) and 15 <= v <= 480,
    "volume": lambda v: isinstance(v, int) and 0 <= v <= 100,
    "accent": lambda v: v == "system" or isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None,
    "screen": lambda v: isinstance(v, str) and 0 < len(v) < 64,
    "sound": lambda v: isinstance(v, str) and re.fullmatch(r"[\w .()-]+\.wav", v) is not None,
}
_TIMES = {"quiet_start", "quiet_end"}


def set_setting(s: Settings, key: str, value) -> bool:
    """Validates and applies one setting; False (and no change) if the key or value is invalid."""
    if key not in {f.name for f in fields(Settings)}:
        return False
    if key in _TIMES:
        try:
            value = _hm(value)
        except (ValueError, AttributeError):
            return False
    elif isinstance(getattr(s, key), bool):
        if not isinstance(value, bool):
            return False
    else:
        if isinstance(value, float) and value.is_integer():
            value = int(value)  # JS numbers arrive as floats
        rule = _CHOICES[key]
        if not (rule(value) if callable(rule) else value in rule):
            return False
    setattr(s, key, value)
    if s.nag_max < s.nag_min + 5:  # keep a usable random range whichever end was moved
        s.nag_max = s.nag_min + 5
    return True


def settings_to(s: Settings) -> dict:
    return {f.name: (getattr(s, f.name).strftime("%H:%M") if f.name in _TIMES else getattr(s, f.name))
            for f in fields(Settings)}


def settings_from(d: dict) -> Settings:
    s = Settings()
    for k, v in d.items():
        set_setting(s, k, v)  # unknown or invalid values keep their defaults
    return s


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.bak = self.path.with_name(self.path.name + ".bak")
        self.reminders: list[Reminder] = []
        self.history: list[HistoryEntry] = []
        self.settings = Settings()
        self.state: dict = {}
        self._lock = threading.Lock()  # ponytail: global lock, fine for one user

    # ---- persistence ----
    def _read(self, path: Path):
        d = json.loads(path.read_text(encoding="utf-8-sig"))  # tolerate a BOM from hand edits
        reminders = [Reminder(
            id=r["id"], text=r["text"], created_at=_dt(r["created_at"]), due_at=_dt(r.get("due_at")),
            recurrence=_rec_from(r.get("recurrence")), snoozed_until=_dt(r.get("snoozed_until")),
            done_at=_dt(r.get("done_at")), fired=bool(r.get("fired", False)),
            deadline=_dt(r.get("deadline")), important=bool(r.get("important", False)))
            for r in d["reminders"]]
        history = [HistoryEntry(h["reminder_id"], h["text"], _dt(h["done_at"])) for h in d["history"]]
        settings = settings_from(d.get("settings", {}))
        state = d.get("state", {})
        if not isinstance(state, dict):
            raise ValueError("bad state")
        return reminders, history, settings, state

    def load(self) -> None:
        with self._lock:
            if not self.path.exists():
                return
            try:
                got = self._read(self.path)
            except Exception:
                try:
                    got = self._read(self.bak)
                except Exception:
                    got = None
                # never delete the bad file: move it aside
                self.path.rename(self.path.with_name(
                    f"{self.path.name}.corrupt-{datetime.now():%Y%m%d-%H%M%S-%f}"))
            if got:
                self.reminders, self.history, self.settings, self.state = got

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "reminders": [{"id": r.id, "text": r.text, "created_at": _iso(r.created_at),
                               "due_at": _iso(r.due_at), "recurrence": _rec_to(r.recurrence),
                               "snoozed_until": _iso(r.snoozed_until), "done_at": _iso(r.done_at),
                               "fired": r.fired, "deadline": _iso(r.deadline), "important": r.important}
                              for r in self.reminders],
                "history": [{"reminder_id": h.reminder_id, "text": h.text, "done_at": _iso(h.done_at)}
                            for h in self.history],
                "settings": settings_to(self.settings),
                "state": self.state,
            }
            if self.path.exists():
                try:
                    self._read(self.path)
                    self.bak.write_bytes(self.path.read_bytes())
                except Exception:
                    pass  # current file is bad: keep the existing .bak
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    # ---- helpers ----
    @property
    def _day_start(self) -> time:
        return self.settings.quiet_end

    def _schedule(self, r: Reminder, now: datetime, after: datetime, first: bool = False) -> None:
        rec = r.recurrence
        if first and rec.kind == "every_n_days" and not rec.time:
            occ = datetime.combine(now.date(), self._day_start)  # untimed every-N-days: first one is today
        else:
            occ = next_occurrence(rec, after, self._day_start)
        r.due_at = occ if r.recurrence.time else None
        start = datetime.combine(occ.date(), self._day_start)
        r.snoozed_until = start if start > now else None
        r.fired = False

    def _after_for_new(self, rec: Recurrence, now: datetime) -> datetime:
        if rec.time:
            return now - timedelta(minutes=1)
        return datetime.combine(now.date(), time.min) - timedelta(minutes=1)

    def _get(self, id: str) -> Reminder | None:
        return next((r for r in self.reminders if r.id == id), None)

    # ---- operations ----
    def add(self, p: Parsed, now: datetime) -> Reminder:
        with self._lock:
            r = Reminder(id=uuid.uuid4().hex, text=p.text, created_at=now, due_at=p.due_at,
                         recurrence=p.recurrence, deadline=p.deadline)
            if r.recurrence:
                self._schedule(r, now, self._after_for_new(r.recurrence, now), first=True)
            self.reminders.append(r)
            return r

    def complete(self, id: str, now: datetime) -> None:
        with self._lock:
            r = self._get(id)
            if r is None:
                return
            if r.done_at is not None:
                return
            self.history.append(HistoryEntry(r.id, r.text, now))
            if r.recurrence:
                # ticked before it's due: skip the current occurrence, not just past `now`
                self._schedule(r, now, max(now, r.due_at) if r.due_at else now)
            else:
                r.done_at = now

    def uncomplete(self, id: str) -> None:
        with self._lock:
            h = None
            for i in range(len(self.history) - 1, -1, -1):
                if self.history[i].reminder_id == id:
                    h = self.history.pop(i)
                    break
            r = self._get(id)
            if r:
                r.done_at = None
                if r.recurrence and h:  # bring it back now instead of at the next occurrence
                    r.snoozed_until = None
                    if r.due_at:
                        r.due_at = min(r.due_at, h.done_at)
                    r.fired = True

    def snooze(self, id: str, until: datetime) -> None:
        with self._lock:
            r = self._get(id)
            if r:
                r.snoozed_until = until
                r.fired = False

    def edit(self, id: str, p: Parsed, now: datetime) -> None:
        with self._lock:
            r = self._get(id)
            if r is None:
                return
            r.text, r.deadline = p.text, p.deadline
            # recurring due_at is derived (Parsed.due_at is None), so compare the rule only
            same = r.recurrence == p.recurrence and (p.recurrence or r.due_at == p.due_at)
            if same:
                return  # text/deadline-only edit: keep fired/snooze state
            r.due_at, r.recurrence, r.snoozed_until, r.fired = p.due_at, p.recurrence, None, False
            if r.recurrence:
                self._schedule(r, now, self._after_for_new(r.recurrence, now), first=True)

    def clear_time(self, id: str) -> None:
        with self._lock:
            r = self._get(id)
            if r:
                r.due_at, r.recurrence, r.snoozed_until, r.fired, r.deadline = None, None, None, False, None

    def set_important(self, id: str, on: bool) -> None:
        with self._lock:
            r = self._get(id)
            if r:
                r.important = bool(on)

    def delete(self, id: str) -> None:
        with self._lock:
            self.reminders = [r for r in self.reminders if r.id != id]

    def get(self, id: str) -> Reminder | None:
        with self._lock:
            return self._get(id)

    def open_items(self, now: datetime) -> list[Reminder]:
        with self._lock:
            items = [r for r in self.reminders
                     if r.done_at is None and (r.snoozed_until is None or r.snoozed_until <= now)]

            def key(r):  # starred first; then overdue timed, deadlines, future timed, untimed
                first = 0 if r.important else 1
                if r.due_at is not None and r.due_at <= now:
                    return (first, 0, r.due_at)
                if r.deadline is not None:
                    return (first, 1, r.deadline)
                if r.due_at is not None:
                    return (first, 2, r.due_at)
                return (first, 3, r.created_at)
            return sorted(items, key=key)

    def later_items(self, now: datetime) -> list[Reminder]:
        with self._lock:
            return sorted((r for r in self.reminders
                           if r.done_at is None and r.snoozed_until is not None and r.snoozed_until > now),
                          key=lambda r: r.snoozed_until)

    def active_since(self, r: Reminder) -> datetime:  # lock-free: pure read of the passed Reminder
        return max(r.created_at, r.snoozed_until or datetime.min)
