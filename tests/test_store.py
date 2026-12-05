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


def test_bom_file_loads(tmp_path):
    p = tmp_path / "d.json"; s = Store(p); s.add(Parsed("A"), NOW); s.save()
    p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
    t = Store(p); t.load(); assert [r.text for r in t.reminders] == ["A"]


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


def test_complete_timed_recurring_before_due_skips_to_next(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("Pills", recurrence=Recurrence("daily", time="09:00")), NOW)  # due Dec 2 09:00
    s.complete(r.id, datetime(2026,12,2,8,30))
    assert r.due_at == datetime(2026,12,3,9,0)


def test_complete_untimed_daily_after_midnight_hides_until_day_start(tmp_path):
    s = Store(tmp_path/"d.json"); r = s.add(Parsed("Water", recurrence=Recurrence("daily")), NOW)
    s.complete(r.id, datetime(2026,12,2,0,30))
    assert r.snoozed_until == datetime(2026,12,2,8,0)


def test_uncomplete_recurring_brings_it_back(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("Pills", recurrence=Recurrence("daily", time="09:00")), NOW)  # due Dec 2 09:00
    done = datetime(2026,12,2,9,30)
    s.complete(r.id, done)
    assert s.open_items(done) == []
    s.uncomplete(r.id)
    assert s.open_items(done) == [r] and r.fired and r.due_at <= done and s.history == []


def test_edit_text_only_keeps_fired_and_snooze(tmp_path):
    s = Store(tmp_path/"d.json")
    r = s.add(Parsed("A", due_at=NOW - timedelta(hours=1)), NOW); r.fired = True
    s.edit(r.id, Parsed("B", due_at=NOW - timedelta(hours=1)), NOW)
    assert (r.text, r.fired) == ("B", True)
    w = s.add(Parsed("Water", recurrence=Recurrence("daily")), NOW)
    s.complete(w.id, NOW)
    hidden = w.snoozed_until
    s.edit(w.id, Parsed("Water plants", recurrence=Recurrence("daily")), NOW)
    assert w.text == "Water plants" and w.snoozed_until == hidden


def test_settings_round_trip_and_old_files(tmp_path):
    from nudge.store import set_setting
    p = tmp_path / "d.json"
    s = Store(p)
    assert set_setting(s.settings, "position", "bottom-right") and set_setting(s.settings, "volume", 30)
    assert not set_setting(s.settings, "sound", "..\\evil.wav")
    s.save()
    t = Store(p); t.load()
    assert t.settings.position == "bottom-right" and t.settings.volume == 30 and t.settings.autostart is True
    p.write_text('{"reminders": [], "history": [], "settings": {"quiet_start": "22:00", "theme": "neon"}}')
    u = Store(p); u.load()  # old/hand-edited file: known values load, unknown or invalid keep defaults
    assert u.settings.quiet_start == time(22, 0) and u.settings.theme == "dark" and u.settings.nag_min == 20


# ---- deadlines, stars, streaks ----

def test_deadline_and_star_persist_and_sort(tmp_path):
    s = Store(tmp_path / "d.json")
    plain = s.add(Parsed("plain"), NOW)
    dl = s.add(Parsed("deadline", deadline=datetime(2026, 12, 4, 23, 59)), NOW)
    star = s.add(Parsed("star"), NOW)
    s.set_important(star.id, True)
    assert [r.text for r in s.open_items(NOW)] == ["star", "deadline", "plain"]
    s.save()
    t = Store(tmp_path / "d.json"); t.load()
    assert t.get(dl.id).deadline == datetime(2026, 12, 4, 23, 59) and t.get(star.id).important
    t.clear_time(dl.id)
    assert t.get(dl.id).deadline is None


def test_streak():
    from datetime import date
    from nudge.store import streak
    today = date(2026, 12, 10)  # Thursday
    days = {date(2026, 12, d) for d in (7, 8, 9)}
    assert streak(Recurrence("daily"), days, today) == 3            # today not done yet: no break
    assert streak(Recurrence("daily"), days | {today}, today) == 4
    assert streak(Recurrence("daily"), {date(2026, 12, 7)}, today) == 0  # missed the 8th and 9th
    wk = {date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)}  # Fri, Mon, Tue, Wed
    assert streak(Recurrence("weekdays"), wk, today) == 4           # the weekend doesn't break it
    mondays = {date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7)}
    assert streak(Recurrence("weekly", days=[0]), mondays, today) == 3
    assert streak(Recurrence("every_n_days", n=3), {date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 9)}, today) == 3


def test_app_dir_portable_when_frozen(tmp_path, monkeypatch):
    import sys
    from nudge.store import app_dir, legacy_dir
    assert app_dir() == legacy_dir()                     # from source: %APPDATA%\Nudge
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Nudge.exe"))
    assert app_dir() == tmp_path / "data" and (tmp_path / "data").is_dir()
