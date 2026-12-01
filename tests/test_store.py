import json
from datetime import datetime, time, timedelta

from nudge.models import Parsed, Recurrence
from nudge.store import Store, next_occurrence

NOW = datetime(2026, 12, 1, 10, 0)  # Tuesday


def Store_loads_ok(path):
    json.loads(path.read_text())
    return True


def test_round_trip(tmp_path):
    s = Store(tmp_path/"d.json"); s.add(Parsed("Buy milk"), NOW)
    s.add(Parsed("Pills", recurrence=Recurrence("daily", time="09:00")), NOW); s.save()
    t = Store(tmp_path/"d.json"); t.load()
    assert [r.text for r in t.reminders] == ["Buy milk", "Pills"]
    assert t.reminders[1].recurrence == Recurrence("daily", time="09:00")


def test_missing_file_is_empty(tmp_path):
    s = Store(tmp_path/"d.json"); s.load(); assert s.reminders == []


def test_corrupt_file_falls_back_to_bak(tmp_path):
    p = tmp_path/"d.json"; s = Store(p); s.add(Parsed("A"), NOW); s.save(); s.add(Parsed("B"), NOW); s.save()
    p.write_text("{garbage")
    t = Store(p); t.load(); assert [r.text for r in t.reminders] == ["A"]
    t.save(); assert Store_loads_ok(p.with_suffix(".json.bak"))  # bak not replaced by garbage


def test_corrupt_without_bak_keeps_bad_file(tmp_path):
    p = tmp_path/"d.json"; p.write_text("{garbage")
    s = Store(p); s.load(); assert s.reminders == []
    assert list(tmp_path.glob("d.json.corrupt-*"))


def test_next_occurrence():
    ds = time(8, 0)
    assert next_occurrence(Recurrence("daily", time="09:00"), NOW, ds) == datetime(2026,12,2,9,0)
    assert next_occurrence(Recurrence("daily", time="11:00"), NOW, ds) == datetime(2026,12,1,11,0)
    assert next_occurrence(Recurrence("weekdays"), datetime(2026,12,4,10,0), ds) == datetime(2026,12,7,8,0)
    assert next_occurrence(Recurrence("weekly", days=[0, 2]), NOW, ds) == datetime(2026,12,2,8,0)
    assert next_occurrence(Recurrence("every_n_days", n=3), NOW, ds) == datetime(2026,12,4,8,0)


def test_weekly_created_midweek_is_hidden_until_day(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("Call mum", recurrence=Recurrence("weekly", days=[0])), NOW)
    assert r.snoozed_until == datetime(2026,12,7,8,0)
    assert s.open_items(NOW) == [] and s.later_items(NOW) == [r]


def test_untimed_daily_created_today_is_open(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("Water", recurrence=Recurrence("daily")), NOW)
    assert s.open_items(NOW) == [r]


def test_missed_recurring_stays_one_item_then_advances(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("Pills", recurrence=Recurrence("daily", time="11:00")), NOW)   # today 11:00
    three_days_later = datetime(2026,12,4,12,0)
    assert s.open_items(three_days_later) == [r]                                  # one overdue item
    s.complete(r.id, three_days_later)
    assert r.due_at == datetime(2026,12,5,11,0) and r.snoozed_until == datetime(2026,12,5,8,0)
    assert len(s.history) == 1 and r.done_at is None


def test_complete_and_uncomplete(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("A"), NOW)
    s.complete(r.id, NOW); assert s.open_items(NOW) == [] and len(s.history) == 1
    s.uncomplete(r.id); assert s.open_items(NOW) == [r] and s.history == []


def test_open_items_order(tmp_path):
    s = Store(tmp_path/"d.json")
    u = s.add(Parsed("untimed"), NOW)
    f = s.add(Parsed("future", due_at=NOW + timedelta(hours=2)), NOW)
    o = s.add(Parsed("overdue", due_at=NOW + timedelta(minutes=5)), NOW)
    assert [x.text for x in s.open_items(NOW + timedelta(minutes=10))] == ["overdue", "future", "untimed"]


def test_snooze_resets_fired(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("A", due_at=NOW), NOW); r.fired = True
    s.snooze(r.id, NOW + timedelta(minutes=10)); assert r.fired is False


def test_untimed_every_n_days_first_today_then_n_later(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("Water plants", recurrence=Recurrence("every_n_days", n=3)), NOW)
    assert r in s.open_items(NOW)
    s.complete(r.id, NOW)
    assert r.snoozed_until == datetime(2026,12,4,8,0)


def test_complete_twice_no_duplicate_history(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("A"), NOW)
    s.complete(r.id, NOW); s.complete(r.id, NOW); assert len(s.history) == 1


def test_edit_changes_and_resets_fired(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("A", due_at=NOW), NOW); r.fired = True
    due = NOW + timedelta(hours=3)
    s.edit(r.id, Parsed("B", due_at=due), NOW)
    assert (r.text, r.due_at, r.fired) == ("B", due, False)


def test_clear_time_makes_recurring_plain_and_visible(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("Call", recurrence=Recurrence("weekly", days=[0])), NOW)
    assert r.snoozed_until is not None
    s.clear_time(r.id)
    assert (r.due_at, r.recurrence, r.snoozed_until, r.fired) == (None, None, None, False)
    assert s.open_items(NOW) == [r]
