import random
import threading
from datetime import datetime, time, timedelta
from typing import Callable

from nudge.models import Banner


def nag_range(age_hours: float, lo: int = 20, hi: int = 60, escalation: bool = True) -> tuple[int, int]:
    """Random gap in minutes. Escalation shrinks the top end by 10 min per 2 h ignored, down to lo+10."""
    if not escalation:
        return lo, hi
    return lo, max(min(hi, lo + 10), hi - 10 * int(age_hours // 2))


def in_quiet_hours(now: datetime, start: time, end: time) -> bool:
    t = now.time()
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


def is_quiet(now: datetime, s) -> bool:
    return (s.quiet_weekends and now.weekday() >= 5) or in_quiet_hours(now, s.quiet_start, s.quiet_end)


def deadline_pressure(items, now: datetime) -> float:
    """Counts as hours ignored for escalation: a deadline within 3 days nags a bit more, within 24 h
    (or already passed) the most — the same as something ignored for 6 h."""
    left = [(r.deadline - now).total_seconds() / 3600 for r in items if r.deadline]
    if not left:
        return 0.0
    soonest = min(left)
    return 6.0 if soonest <= 24 else 2.0 if soonest <= 72 else 0.0


def naggable(items, now: datetime) -> list:
    """R9: timed items not yet due get their own banner; they don't nag or age the nag interval."""
    return [r for r in items if not (r.due_at and r.due_at > now)]


class Scheduler:
    def __init__(self, store, show_banner: Callable[[Banner], None], is_fullscreen: Callable[[], bool],
                 clock: Callable[[], datetime] = datetime.now, rng: random.Random | None = None):
        self.store, self._show, self._fs, self._clock = store, show_banner, is_fullscreen, clock
        self._rng = rng or random.Random()
        self._lock = threading.RLock()
        self.current: Banner | None = None
        self.new_timed = False  # True when the banner just shown holds newly fired timed items (play chime)
        self._paused_until = datetime.min
        self._next_nag_at = datetime.min
        self._reschedule(self._clock(), [])  # no nag at startup: summary covers it

    def _reschedule(self, now: datetime, open_items) -> None:  # also records last_nag_at
        age = 0.0
        if open_items:
            oldest = min(self.store.active_since(r) for r in open_items)
            age = max(0.0, (now - oldest).total_seconds() / 3600)
            age = max(age, deadline_pressure(open_items, now))
        s = self.store.settings
        lo, hi = nag_range(age, s.nag_min, s.nag_max, s.escalation)
        self._next_nag_at = now + timedelta(minutes=self._rng.uniform(lo, hi))
        self.store.state["last_nag_at"] = now.isoformat()

    def tick(self) -> None:
        now = self._clock()
        s = self.store.settings
        if (not s.over_fullscreen and self._fs()) or is_quiet(now, s):
            return
        n = s.banner_items
        banner = None
        with self._lock:
            items = self.store.open_items(now)
            nag_items = naggable(items, now)
            timed = [r for r in items if r.due_at and r.due_at <= now and not r.fired]
            # the day starts at quiet end, so quiet hours past midnight don't start a new day at 00:00
            today = (now - timedelta(hours=s.quiet_end.hour, minutes=s.quiet_end.minute)).date().isoformat()
            summary_due = self.store.state.get("last_summary_date") != today
            if summary_due:
                self.store.state["last_summary_date"] = today  # used up even if nothing is open
            cur = self.current
            ids = {r.id for r in items}
            if timed:
                tids = {r.id for r in timed}
                keep = [r for r in cur.items if r.id in ids and r.id not in tids] if cur and cur.kind == "timed" else []
                allt = timed + keep
                banner = Banner("timed", allt[:n], max(0, len(allt) - n))
                for r in timed:
                    r.fired = True
                self.new_timed = True
                self._reschedule(now, nag_items)
            elif items and summary_due and s.summary:
                banner = Banner("summary", items[:n], max(0, len(items) - n))
                self.new_timed = False
                self._reschedule(now, nag_items)
            elif nag_items and now >= self._next_nag_at and now >= self._paused_until:
                self.new_timed = False  # merged refresh: Task 8 must not replay the chime
                first = [r for r in cur.items if r.id in ids and r.due_at and r.due_at <= now] if cur and cur.kind == "timed" else []
                if first:
                    seen = {r.id for r in first}
                    merged = first + [r for r in nag_items if r.id not in seen]
                    banner = Banner("timed", merged[:n], max(0, len(merged) - n))
                else:
                    banner = Banner("nag", nag_items[:n], max(0, len(nag_items) - n))
                self._reschedule(now, nag_items)
            if banner is not None:
                self.current = banner
            elif not summary_due:
                return
        self.store.save()
        if banner is not None:
            self._show(banner)

    def on_user_action(self) -> None:
        now = self._clock()
        with self._lock:
            self._reschedule(now, naggable(self.store.open_items(now), now))

    def banner_closed(self, banner: Banner | None = None) -> None:
        with self._lock:
            if banner is None or banner is self.current:
                self.current = None

    def pause_nags(self, until: datetime) -> None:
        with self._lock:
            self._paused_until = until
