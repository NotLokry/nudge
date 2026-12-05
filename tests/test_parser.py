from datetime import datetime

import pytest

from nudge.models import Parsed, Recurrence, Reminder
from nudge.parser import format_for_edit, parse

NOW = datetime(2026, 12, 1, 10, 0)  # a Tuesday


@pytest.mark.parametrize("text,exp_text,exp_due", [
    ("call the dentist at 3", "Call the dentist", datetime(2026,12,1,15,0)),
    ("call the dentist at 3 p.m.", "Call the dentist", datetime(2026,12,1,15,0)),
    ("Remind me to call the dentist at 3pm.", "Call the dentist", datetime(2026,12,1,15,0)),
    ("meeting at 9", "Meeting", datetime(2026,12,2,9,0)),          # 9 is past -> tomorrow
    ("at 15:30 stretch", "Stretch", datetime(2026,12,1,15,30)),
    ("at 3:30 stretch", "Stretch", datetime(2026,12,1,15,30)),
    ("at 07:00 run", "Run", datetime(2026,12,2,7,0)),              # leading zero -> literal
    ("take out trash tomorrow", "Take out trash", datetime(2026,12,2,9,0)),
    ("tomorrow morning email Tom", "Email Tom", datetime(2026,12,2,9,0)),
    ("tomorrow afternoon gym", "Gym", datetime(2026,12,2,14,0)),
    ("call mum tonight", "Call mum", datetime(2026,12,1,20,0)),
    ("this evening read", "Read", datetime(2026,12,1,19,0)),
    ("in 2 hours check the oven", "Check the oven", datetime(2026,12,1,12,0)),
    ("in two hours check the oven", "Check the oven", datetime(2026,12,1,12,0)),
    ("in 30 minutes stretch", "Stretch", datetime(2026,12,1,10,30)),
    ("in half an hour stretch", "Stretch", datetime(2026,12,1,10,30)),
    ("in an hour stretch", "Stretch", datetime(2026,12,1,11,0)),
    ("test banner in 1 minute", "Test banner", datetime(2026,12,1,10,1)),
    ("on Friday pay rent", "Pay rent", datetime(2026,12,4,9,0)),
    ("pay rent on Friday at 5", "Pay rent", datetime(2026,12,4,17,0)),
    ("next Tuesday dentist", "Dentist", datetime(2026,12,8,9,0)),
    ("renew passport on 2026-12-20 at 11:00", "Renew passport", datetime(2026,12,20,11,0)),
    ("buy Friday's newspaper", "Buy Friday's newspaper", None),
    ("buy milk", "Buy milk", None),
    ("call at 33", "Call at 33", None),
    ("call at 3 o'clock", "Call", datetime(2026,12,1,15,0)),
    ("call 3 o'clock", "Call", datetime(2026,12,1,15,0)),
    ("call at 3.30", "Call", datetime(2026,12,1,15,30)),
    ("call at noon", "Call", datetime(2026,12,1,12,0)),
    ("lunch noon", "Lunch", datetime(2026,12,1,12,0)),
    ("call at midnight", "Call", datetime(2026,12,2,0,0)),
    ("in 5 min stretch", "Stretch", datetime(2026,12,1,10,5)),
    ("in 5 mins stretch", "Stretch", datetime(2026,12,1,10,5)),
    ("in 2 hrs stretch", "Stretch", datetime(2026,12,1,12,0)),
    ("in 1 hr stretch", "Stretch", datetime(2026,12,1,11,0)),
    ("call tomorrow at 3", "Call", datetime(2026,12,2,15,0)),
    ("Call AT 3PM", "Call", datetime(2026,12,1,15,0)),
    ("call today at 07:00", "Call", datetime(2026,12,1,7,0)),
    ("buy 3.50 apples", "Buy 3.50 apples", None),
])
def test_parse_times(text, exp_text, exp_due):
    p = parse(text, NOW)
    assert (p.text, p.due_at, p.recurrence) == (exp_text, exp_due, None)


@pytest.mark.parametrize("text,exp_text,exp_rec", [
    ("drink water every day", "Drink water", Recurrence("daily")),
    ("daily stretch", "Stretch", Recurrence("daily")),
    ("every day at 9 take pills", "Take pills", Recurrence("daily", time="09:00")),
    ("every weekday stand up", "Stand up", Recurrence("weekdays")),
    ("gym every Monday and Wednesday", "Gym", Recurrence("weekly", days=[0, 2])),
    ("every Monday at 6 call mum", "Call mum", Recurrence("weekly", days=[0], time="18:00")),
    ("water plants every 3 days", "Water plants", Recurrence("every_n_days", n=3)),
])
def test_parse_recurrence(text, exp_text, exp_rec):
    p = parse(text, NOW)
    assert (p.text, p.due_at, p.recurrence) == (exp_text, None, exp_rec)


def test_parse_empty_never_raises():
    assert parse("", NOW) == Parsed("")
    assert parse("   ", NOW) == Parsed("")


@pytest.mark.parametrize("due,rec", [
    (datetime(2026,12,1,15,0), None),
    (datetime(2026,12,1,7,0), None),  # overdue today stays today
    (datetime(2026,12,2,7,0), None),
    (datetime(2026,12,4,17,0), None),
    (datetime(2026,12,20,11,0), None),
    (None, Recurrence("daily", time="09:00")),
    (None, Recurrence("weekly", days=[0, 2])),
    (None, Recurrence("every_n_days", n=3)),
    (None, None),
])
def test_format_for_edit_round_trips(due, rec):
    r = Reminder("x", "Call the dentist", NOW, due_at=due, recurrence=rec)
    p = parse(format_for_edit(r, NOW), NOW)
    assert (p.text, p.due_at, p.recurrence) == ("Call the dentist", due, rec)


# ---- "by ..." deadlines ----

@pytest.mark.parametrize("text,exp_text,exp_dl", [
    ("3d print stuff by Friday", "3d print stuff", datetime(2026, 12, 4, 23, 59)),
    ("pay rent by tomorrow", "Pay rent", datetime(2026, 12, 2, 23, 59)),
    ("send report by 5pm", "Send report", datetime(2026, 12, 1, 17, 0)),
    ("renew passport by Dec 20", "Renew passport", datetime(2026, 12, 20, 23, 59)),
    ("call by 20th of January", "Call", datetime(2027, 1, 20, 23, 59)),
    ("finish essay by 2026-12-10 at 18:00", "Finish essay", datetime(2026, 12, 10, 18, 0)),
    ("Remind me to email Tom by Friday at 3", "Email Tom", datetime(2026, 12, 4, 15, 0)),
    ("look by the window", "Look by the window", None),
])
def test_parse_deadline(text, exp_text, exp_dl):
    p = parse(text, NOW)
    assert (p.text, p.due_at, p.deadline) == (exp_text, None, exp_dl)


def test_deadline_round_trips_through_edit():
    for dl in [datetime(2026, 12, 4, 23, 59), datetime(2026, 12, 1, 17, 0), datetime(2026, 12, 20, 23, 59)]:
        r = Reminder("x", "Do it", NOW, deadline=dl)
        assert parse(format_for_edit(r, NOW), NOW).deadline == dl
