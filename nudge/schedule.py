import random
import threading
from datetime import datetime, time, timedelta
from typing import Callable

from nudge.models import Banner


def nag_range(age_hours: float) -> tuple[int, int]:
    return 20, max(30, 60 - 10 * int(age_hours // 2))


def in_quiet_hours(now: datetime, start: time, end: time) -> bool:
    t = now.time()
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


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
        lo, hi = nag_range(age)
        self._next_nag_at = now + timedelta(minutes=self._rng.uniform(lo, hi))
        self.store.state["last_nag_at"] = now.isoformat()

    def tick(self) -> None:
        now = self._clock()
        s = self.store.settings
        if self._fs() or in_quiet_hours(now, s.quiet_start, s.quiet_end):
            return
        banner = None
        with self._lock:
            items = self.store.open_items(now)
            timed = [r for r in items if r.due_at and r.due_at <= now and not r.fired]
            today = now.date().isoformat()
            if timed:
                banner = Banner("timed", timed[:5], max(0, len(timed) - 5))
                for r in timed:
                    r.fired = True
                if items and self.store.state.get("last_summary_date") != today:
                    self.store.state["last_summary_date"] = today  # timed banner covers the summary
                self.new_timed = True
                self._reschedule(now, items)
            elif items and self.store.state.get("last_summary_date") != today:
                banner = Banner("summary", items[:5], max(0, len(items) - 5))
                self.store.state["last_summary_date"] = today
                self.new_timed = False
                self._reschedule(now, items)
            elif items and now >= self._next_nag_at and now >= self._paused_until:
                cur = self.current
                self.new_timed = False  # merged refresh: Task 8 must not replay the chime
                ids = {r.id for r in items}
                first = [r for r in cur.items if r.id in ids and r.due_at and r.due_at <= now] if cur and cur.kind == "timed" else []
                if first:
                    seen = {r.id for r in first}
                    merged = first + [r for r in items if r.id not in seen]
                    banner = Banner("timed", merged[:5], max(0, len(merged) - 5))
                else:
                    banner = Banner("nag", items[:5], max(0, len(items) - 5))
                self._reschedule(now, items)
            if banner is None:
                return
            self.current = banner
        self.store.save()
        self._show(banner)

    def on_user_action(self) -> None:
        now = self._clock()
        with self._lock:
            self._reschedule(now, self.store.open_items(now))

    def banner_closed(self, banner: Banner | None = None) -> None:
        with self._lock:
            if banner is None or banner is self.current:
                self.current = None

    def pause_nags(self, until: datetime) -> None:
        with self._lock:
            self._paused_until = until
