import random
from datetime import datetime, time, timedelta

from nudge.models import Parsed
from nudge.schedule import Scheduler, in_quiet_hours, nag_range
from nudge.store import Store

D = datetime(2026, 12, 2)


def at(h, m=0, s=0):
    return D.replace(hour=h, minute=m, second=s)


class Rig:
    def __init__(self, tmp_path, start, summary_done=True):
        self.store = Store(tmp_path / "d.json")
        self.clock = [start]
        self.shown = []  # (time, Banner)
        self.fs = [False]
        if summary_done:
            self.store.state["last_summary_date"] = start.date().isoformat()
        self.sch = Scheduler(self.store, lambda b: self.shown.append((self.clock[0], b)),
                             lambda: self.fs[0], clock=lambda: self.clock[0], rng=random.Random(1))

    def add(self, text, due=None, created=None):
        r = self.store.add(Parsed(text, due_at=due), created or self.clock[0])
        return r

    def run(self, until, step=15):
        while self.clock[0] < until:
            self.clock[0] += timedelta(seconds=step)
            self.sch.tick()

    @property
    def banners(self):
        return [b for _, b in self.shown]


def test_nag_range():
    assert nag_range(0) == (20, 60) and nag_range(1.9) == (20, 60)
    assert nag_range(2) == (20, 50) and nag_range(6) == (20, 30) and nag_range(100) == (20, 30)


def test_quiet_hours_wrap():
    q = (time(23, 0), time(8, 0))
    assert in_quiet_hours(datetime(2026, 12, 1, 23, 30), *q)
    assert in_quiet_hours(datetime(2026, 12, 2, 7, 59), *q)
    assert not in_quiet_hours(datetime(2026, 12, 2, 8, 0), *q)
    assert not in_quiet_hours(datetime(2026, 12, 1, 12, 0), *q)
    assert not in_quiet_hours(datetime(2026, 12, 1, 12, 0), time(9, 0), time(9, 0))


def test_no_open_items_no_banner(tmp_path):
    g = Rig(tmp_path, at(9), summary_done=False)
    g.run(at(12))
    assert g.shown == []


def test_nag_interval_never_below_20_minutes(tmp_path):
    g = Rig(tmp_path, at(9))
    g.add("old", created=at(9) - timedelta(hours=50))
    g.run(at(21))
    times = [t for t, b in g.shown if b.kind == "nag"]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert len(gaps) > 10
    assert min(gaps) >= timedelta(minutes=20) and max(gaps) <= timedelta(minutes=30, seconds=15)


def test_summary_once_per_day_first_tick(tmp_path):
    g = Rig(tmp_path, at(9), summary_done=False)
    g.add("x")
    g.run(at(9, 5))
    assert [b.kind for b in g.banners] == ["summary"]
    assert g.store.state["last_summary_date"] == D.date().isoformat()
    g.run(at(9, 10))
    assert [b.kind for b in g.banners] == ["summary"]


def test_fullscreen_holds_then_one_banner(tmp_path):
    g = Rig(tmp_path, at(9, 55))
    g.fs[0] = True
    a = g.add("a", due=at(10))
    b = g.add("b", due=at(10, 5))
    g.run(at(10, 30))
    assert g.shown == []
    g.fs[0] = False
    g.run(at(10, 31))
    assert len(g.shown) == 1 and g.banners[0].kind == "timed"
    assert {r.id for r in g.banners[0].items} == {a.id, b.id}
    assert a.fired and b.fired


def test_overnight_missed_timed_one_banner(tmp_path):
    g = Rig(tmp_path, at(1), summary_done=False)
    for h in (2, 3, 4):
        g.add(f"t{h}", due=at(h))
    g.clock[0] = at(10)
    g.sch.tick()
    g.run(at(10, 5))
    assert len(g.shown) == 1 and g.banners[0].kind == "timed" and len(g.banners[0].items) == 3


def test_wake_from_sleep_no_burst(tmp_path):
    g = Rig(tmp_path, at(10))
    g.add("x")
    g.clock[0] = at(15, 30)
    for _ in range(4):
        g.clock[0] += timedelta(seconds=15)
        g.sch.tick()
    assert len([b for b in g.banners if b.kind == "nag"]) == 1


def test_quiet_hours_hold_timed_until_end(tmp_path):
    g = Rig(tmp_path, at(23), summary_done=True)
    g.add("x", due=at(23, 30))
    g.run(at(8, 15) + timedelta(days=1))
    assert g.shown[0][0] == at(8) + timedelta(days=1, seconds=15) or g.shown[0][0].time() <= time(8, 1)
    assert g.shown[0][0].time() >= time(8, 0)
    assert g.banners[0].kind == "timed"


def test_nag_merges_into_visible_timed(tmp_path):
    g = Rig(tmp_path, at(9))
    plain = g.add("plain")
    t = g.add("timed", due=at(9, 1))
    g.run(at(9, 2))
    assert g.banners[-1].kind == "timed" and g.sch.current is g.banners[-1]
    g.run(at(11))  # banner never closed; nags come due
    assert len(g.shown) > 1
    last = g.banners[-1]
    assert last.kind == "timed" and last.items[0].id == t.id
    assert plain.id in [r.id for r in last.items]
    g.sch.banner_closed()
    assert g.sch.current is None


def test_pause_nags_still_allows_timed(tmp_path):
    g = Rig(tmp_path, at(9))
    g.add("plain")
    g.sch.pause_nags(at(12))
    g.run(at(11, 30))
    assert g.shown == []
    g.add("timed", due=at(11, 40))
    g.run(at(11, 45))
    assert [b.kind for b in g.banners] == ["timed"]
    g.sch.banner_closed()
    g.run(at(12, 40))
    assert any(b.kind == "nag" for b in g.banners)


def test_more_count_and_user_action(tmp_path):
    g = Rig(tmp_path, at(9), summary_done=False)
    for i in range(7):
        g.add(f"i{i}")
    g.run(at(9, 1))
    assert len(g.banners[0].items) == 5 and g.banners[0].more == 2
    g.sch.on_user_action()
    assert g.sch._next_nag_at > at(9, 1)


def test_merge_without_open_timed_is_plain_nag(tmp_path):
    g = Rig(tmp_path, at(9))
    t = g.add("timed", due=at(9, 1))
    g.add("plain")
    g.run(at(9, 2))
    assert g.sch.new_timed
    g.store.complete(t.id, at(9, 2))
    g.run(at(11))
    assert g.banners[-1].kind == "nag" and not g.sch.new_timed


def test_banner_closed_only_if_current(tmp_path):
    g = Rig(tmp_path, at(9))
    g.add("x", due=at(9, 1))
    g.run(at(9, 2))
    from nudge.models import Banner
    g.sch.banner_closed(Banner("nag", []))
    assert g.sch.current is not None
    g.sch.banner_closed(g.sch.current)
    assert g.sch.current is None


def test_quiet_day_summary_used_up(tmp_path):
    g = Rig(tmp_path, at(8, 1), summary_done=False)
    g.run(at(8, 2))
    assert g.shown == []
    g.clock[0] = at(14)
    g.add("x")
    g.run(at(14, 1))
    assert "summary" not in [b.kind for b in g.banners]


def test_second_timed_banner_keeps_first_item(tmp_path):
    g = Rig(tmp_path, at(8, 59))
    a = g.add("a", due=at(9))
    b = g.add("b", due=at(9, 30))
    g.run(at(9, 1))
    assert [r.id for r in g.banners[-1].items] == [a.id]
    g.run(at(9, 31))
    assert g.banners[-1].kind == "timed" and {r.id for r in g.banners[-1].items} == {a.id, b.id}


def test_future_timed_items_do_not_nag(tmp_path):
    g = Rig(tmp_path, at(9))
    fut = g.add("call mom", due=at(9) + timedelta(days=3))
    g.run(at(12))
    assert g.shown == []
    g.add("plain")
    g.run(at(15))
    nags = [b for b in g.banners if b.kind == "nag"]
    assert nags and all(fut.id not in [r.id for r in b.items] for b in nags)


def test_summary_day_starts_at_quiet_end(tmp_path):
    g = Rig(tmp_path, at(23, 50))
    g.store.settings.quiet_start, g.store.settings.quiet_end = time(1, 0), time(9, 0)
    g.add("x")
    g.run(at(0, 50) + timedelta(days=1))
    assert "summary" not in [b.kind for b in g.banners]
    g.run(at(9, 1) + timedelta(days=1))
    assert "summary" in [b.kind for b in g.banners]


# ---- settings page ----

def test_nag_range_settings():
    assert nag_range(0, 45, 90) == (45, 90)
    assert nag_range(100, 45, 90) == (45, 55)            # escalates down to min + 10
    assert nag_range(100, 45, 50) == (45, 50)            # range narrower than 10 stays as set
    assert nag_range(100, 20, 60, escalation=False) == (20, 60)


def test_custom_interval_respected(tmp_path):
    g = Rig(tmp_path, at(9))
    g.store.settings.nag_min, g.store.settings.nag_max, g.store.settings.escalation = 45, 50, False
    g.sch.on_user_action()
    g.add("x", created=at(9) - timedelta(hours=50))
    g.run(at(15))
    times = [t for t, b in g.shown if b.kind == "nag"]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert gaps and min(gaps) >= timedelta(minutes=45) and max(gaps) <= timedelta(minutes=50, seconds=15)


def test_over_fullscreen_skips_the_hold(tmp_path):
    g = Rig(tmp_path, at(9, 59))
    g.add("due", due=at(10))
    g.fs[0] = True
    g.run(at(10, 1))
    assert g.shown == []
    g.store.settings.over_fullscreen = True
    g.run(at(10, 2))
    assert [b.kind for b in g.banners] == ["timed"]


def test_quiet_weekends(tmp_path):
    sat = datetime(2026, 12, 5, 9, 59)  # Saturday
    g = Rig(tmp_path, sat)
    g.store.settings.quiet_weekends = True
    g.add("due", due=sat + timedelta(minutes=1))
    g.run(sat + timedelta(hours=3))
    assert g.shown == []


def test_summary_off(tmp_path):
    g = Rig(tmp_path, at(9), summary_done=False)
    g.store.settings.summary = False
    g.add("x")
    g.run(at(9, 5))
    assert all(b.kind != "summary" for b in g.banners)


def test_banner_items_setting(tmp_path):
    g = Rig(tmp_path, at(9, 59))
    g.store.settings.banner_items = 3
    for i in range(5):
        g.add(f"t{i}", due=at(10))
    g.run(at(10, 1))
    b = g.banners[0]
    assert len(b.items) == 3 and b.more == 2


def test_deadline_pressure_shrinks_the_gap():
    from nudge.schedule import deadline_pressure
    from nudge.models import Reminder
    now = at(9)
    far = Reminder("a", "far", now, deadline=now + timedelta(days=5))
    soon = Reminder("b", "soon", now, deadline=now + timedelta(hours=40))
    today = Reminder("c", "today", now, deadline=now + timedelta(hours=5))
    assert deadline_pressure([far], now) == 0 and deadline_pressure([soon], now) == 2
    assert deadline_pressure([far, today], now) == 6
    assert nag_range(deadline_pressure([today], now)) == (20, 30)
