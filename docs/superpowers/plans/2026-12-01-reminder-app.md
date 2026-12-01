# Nudge (Reminder App) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows tray app that saves spoken/typed reminders and nags with a styled top-centre banner every 20–60 min until they're ticked off.

**Architecture:** One Python process. `pywebview` owns the main thread and hosts two HTML windows (main + banner); `pystray` runs the tray icon on its own thread; a scheduler thread ticks every 15 s. Pure logic (parser, store, schedule) is separate from OS glue (winsys, speech) and UI, so they build in parallel.

**Tech Stack:** Python 3.14 (stdlib `venv`), faster-whisper, sounddevice, numpy, pywebview, pystray, Pillow, pytest. All verified to have Python 3.14 Windows wheels on 2026-12-01.

**Spec:** `docs/superpowers/specs/2026-12-01-reminder-app-design.md`

## Global Constraints

- Python 3.14, venv at `.venv`, package `nudge` installed editable (`pip install -e .`) so `pythonw -m nudge` works from any cwd.
- Naive local `datetime` everywhere (no time zones).
- Data file: `%APPDATA%\Nudge\data.json`; backup `%APPDATA%\Nudge\data.json.bak`. Written atomically (temp + `os.replace`).
- Nag range 20–60 min. Escalation: max drops 10 min per full 2 h of age, max floored at 30. **Never below 20 min.**
- Quiet hours default 23:00–08:00. "Day start" for recurring = quiet-hours end.
- Bare hour 1–7 (one digit, no leading zero, no am/pm) → pm. Morning 09:00, afternoon 14:00, evening 19:00, tonight 20:00. Date with no time → 09:00 (plan's call).
- Up to 5 items in a banner + "and N more".
- English only. Whisper forced to `language="en"`.
- No network calls except the one-time Whisper model download.
- Palette (fixed): bg `#1A1D26`, surface `#232734`, text `#E8E6E3`, secondary `#8A90A8`, accent `#F26B3A`, highlight `#F5B04A`.
- Subagents do **not** run git; the coordinator commits after each wave.

## Review Focus

1. Desktop/shell (`Progman`, `WorkerW`) as foreground covers the whole monitor → must NOT count as fullscreen, or banners never show. Test in Task 4.
2. Silent recording or Whisper hallucination ("Thank you.", "you") → no junk reminder, window shows "Didn't catch that". Test in Task 7.
3. Missing or corrupt `data.json` (first run, crash mid-write) → app starts; corrupt file falls back to `.bak`; never overwrites the `.bak` with garbage. Test in Task 2.
4. PC off overnight, app starts at 10:00 with 3 missed timed reminders → exactly one banner listing all three, not three banners. Test in Task 3.
5. Laptop/PC wakes from 5 h sleep (next nag far in the past) → exactly one nag, then a fresh random delay. Test in Task 3.

## Execution waves

- **Wave 0 (coordinator):** Task 0.
- **Wave 1 (parallel):** Tasks 1, 2, 4, 5, 6.
- **Wave 2 (parallel):** Tasks 3, 7.
- **Wave 3:** Task 8.

## File Structure

```
pyproject.toml
nudge/
  __init__.py
  __main__.py      # `from nudge.app import main; main()`
  models.py        # dataclasses shared by everything (Task 0)
  parser.py        # text -> Parsed, Reminder -> editable text (Task 1)
  store.py         # JSON persistence + reminder operations + recurrence math (Task 2)
  schedule.py      # nag timing, quiet hours, Scheduler.tick (Task 3)
  winsys.py        # fullscreen check, single instance, autostart, sound, work area (Task 4)
  speech.py        # Recorder + Transcriber (Task 5)
  api.py           # pywebview js_api + view formatting (Task 7)
  app.py           # wiring: windows, tray, scheduler thread (Task 8)
  ui/
    main.html  banner.html  style.css  main.js  banner.js  mock.js   (Task 6)
tests/
  test_parser.py  test_store.py  test_schedule.py  test_winsys.py  test_api.py
```

---

### Task 0: Scaffold (coordinator)

**Files:**
- Create: `pyproject.toml`, `nudge/__init__.py`, `nudge/__main__.py`, `nudge/models.py`, `.gitignore` (`.venv/`, `__pycache__/`)

**Interfaces — Produces (`nudge/models.py`), exactly:**

```python
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Literal

@dataclass
class Recurrence:
    kind: Literal["daily", "weekdays", "weekly", "every_n_days"]
    days: list[int] = field(default_factory=list)  # weekly: 0=Mon..6=Sun
    n: int = 1                                      # every_n_days
    time: str | None = None                         # "HH:MM" or None (untimed)

@dataclass
class Parsed:
    text: str
    due_at: datetime | None = None        # always None when recurrence is set
    recurrence: Recurrence | None = None

@dataclass
class Reminder:
    id: str
    text: str
    created_at: datetime
    due_at: datetime | None = None
    recurrence: Recurrence | None = None
    snoozed_until: datetime | None = None  # also "hidden until first occurrence"
    done_at: datetime | None = None
    fired: bool = False                    # timed banner already shown for current due_at

@dataclass
class HistoryEntry:
    reminder_id: str
    text: str
    done_at: datetime

@dataclass
class Settings:
    quiet_start: time = time(23, 0)
    quiet_end: time = time(8, 0)

@dataclass
class Banner:
    kind: Literal["nag", "timed", "summary"]
    items: list[Reminder]   # at most 5
    more: int = 0           # count not shown
```

- [ ] **Step 1:** Write the files above. `pyproject.toml`: package `nudge`, deps `faster-whisper`, `sounddevice`, `numpy`, `pywebview`, `pystray`, `pillow`, `nvidia-cublas-cu12`, `nvidia-cudnn-cu12`; optional `dev = ["pytest"]`; include `nudge/ui/*` as package data.
- [ ] **Step 2:** `py -3.14 -m venv .venv; .venv\Scripts\pip install -e .[dev]` → completes without error.
- [ ] **Step 3:** `.venv\Scripts\python -c "import nudge.models, webview, pystray, faster_whisper, sounddevice"` → no output, exit 0.
- [ ] **Step 4:** `git init; git add -A; git commit -m "chore: scaffold nudge"`.

---

### Task 1: Parser

**Files:**
- Create: `nudge/parser.py`
- Test: `tests/test_parser.py`

**Interfaces:**
- Consumes: `Parsed`, `Recurrence`, `Reminder` from `nudge.models`.
- Produces:
  - `parse(text: str, now: datetime) -> Parsed`
  - `format_for_edit(r: Reminder, now: datetime) -> str`

Rules (from spec + plan's calls): hand-written regex, **no dateparser** (finite phrase set, predictable, testable). Strip leading "remind me to", "remind me", "remember to", "don't forget to" (case-insensitive). Remove the matched time/recurrence phrase, collapse whitespace, strip trailing `.,!`, capitalise first letter. Accept Whisper styles: `3pm`, `3 pm`, `3 p.m.`, `15:30`, number words one–twelve, "half an hour", "an hour". Past time today → tomorrow. Weekdays only after "on", "this", "next", or "every" (so "Friday's newspaper" stays text). `on YYYY-MM-DD` supported (needed for round-trip). Unparseable time phrase (e.g. "at 33") is left in the text. Parsing never raises.

- [ ] **Step 1: Write failing tests.** `NOW = datetime(2026, 12, 1, 10, 0)` (a Tuesday).

```python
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
```

- [ ] **Step 2:** `.venv\Scripts\pytest tests/test_parser.py -q` → FAIL (ImportError).
- [ ] **Step 3:** Implement `parse` and `format_for_edit` in `nudge/parser.py`. `format_for_edit` writes absolute forms with 2-digit `HH:MM`: today → `"<text> at HH:MM"`, tomorrow → `"tomorrow at HH:MM"`, within 6 days → `"on <Weekday> at HH:MM"`, else `"on YYYY-MM-DD at HH:MM"`; recurrence → `"every day"`, `"every weekday"`, `"every Monday and Wednesday"`, `"every 3 days"`, plus `" at HH:MM"` if timed.
- [ ] **Step 4:** `.venv\Scripts\pytest tests/test_parser.py -q` → all pass.

---

### Task 2: Store

**Files:**
- Create: `nudge/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: all of `nudge.models`.
- Produces:
  - `data_path() -> Path` → `%APPDATA%\Nudge\data.json`
  - `next_occurrence(rec: Recurrence, after: datetime, day_start: time) -> datetime` — first occurrence strictly after `after`; for timed it's that day at `rec.time`, for untimed it's that day at `day_start`. "Today" counts if still after `after`.
  - `class Store(path: Path)`, thread-safe (one `threading.Lock` around every public method; `# ponytail: global lock, fine for one user`). Attributes: `reminders: list[Reminder]`, `history: list[HistoryEntry]`, `settings: Settings`, `state: dict` (keys `last_nag_at`, `last_summary_date`, both may be missing).
  - `load() -> None`, `save() -> None`
  - `add(p: Parsed, now: datetime) -> Reminder`
  - `complete(id: str, now: datetime) -> None`, `uncomplete(id: str) -> None`
  - `snooze(id: str, until: datetime) -> None` (sets `fired=False`)
  - `edit(id: str, p: Parsed, now: datetime) -> None` (sets `fired=False`, recomputes recurring due/snooze like `add`)
  - `clear_time(id: str) -> None` (due_at=None, recurrence=None, fired=False)
  - `delete(id: str) -> None`
  - `get(id: str) -> Reminder | None`
  - `open_items(now: datetime) -> list[Reminder]` — not done, not snoozed (`snoozed_until` None or ≤ now); order: overdue timed by due_at, future timed by due_at, untimed by created_at.
  - `later_items(now: datetime) -> list[Reminder]` — not done, snoozed into the future, by `snoozed_until`.
  - `active_since(r: Reminder) -> datetime` — `max(created_at, snoozed_until)` (snoozed_until treated as min when None).

Behaviour:
- `add` with recurrence: `occ = next_occurrence(rec, now - 1 min, day_start)` (so "every day" said now is today); `due_at = occ` if timed else None; if `occ.date() > now.date()`, `snoozed_until = datetime.combine(occ.date(), day_start)`.
- `complete` non-recurring: `done_at = now`, append `HistoryEntry`. Recurring: append `HistoryEntry`, `occ = next_occurrence(rec, now, day_start)` (missed occurrences collapse — never stacks), set due/snooze as in `add`, `fired=False`, `done_at` stays None.
- `uncomplete`: remove the newest `HistoryEntry` for that id; clear `done_at`.
- `save`: serialise to JSON (ISO strings for datetimes, `"HH:MM"` for settings times); before replacing, copy the current file to `.bak` only if it loads as valid JSON.
- `load`: missing file → empty store. Invalid JSON or wrong shape → load `.bak`; if that also fails → empty store and rename the bad file to `data.json.corrupt-<timestamp>` (never delete it).
- `day_start = settings.quiet_end`.

- [ ] **Step 1: Write failing tests** (use `tmp_path`; `NOW = datetime(2026,12,1,10,0)`, Tuesday):

```python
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
```

(`Store_loads_ok(path)` is a 2-line test helper: `json.loads(path.read_text())` doesn't raise.)

- [ ] **Step 2:** `.venv\Scripts\pytest tests/test_store.py -q` → FAIL.
- [ ] **Step 3:** Implement `nudge/store.py` per the interface and behaviour above.
- [ ] **Step 4:** `.venv\Scripts\pytest tests/test_store.py -q` → all pass.

---

### Task 3: Schedule

**Files:**
- Create: `nudge/schedule.py`
- Test: `tests/test_schedule.py`

**Interfaces:**
- Consumes: `Store` (Task 2: `open_items`, `active_since`, `settings`, `state`, `save`), `Banner`, `Reminder`.
- Produces:
  - `nag_range(age_hours: float) -> tuple[int, int]` → `(20, max(30, 60 - 10 * int(age_hours // 2)))`
  - `in_quiet_hours(now: datetime, start: time, end: time) -> bool` (handles wrap past midnight; start == end → never quiet)
  - `class Scheduler(store, show_banner: Callable[[Banner], None], is_fullscreen: Callable[[], bool], clock: Callable[[], datetime] = datetime.now, rng: random.Random | None = None)`
    - `tick() -> None` — call every 15 s
    - `on_user_action() -> None` — reschedules next nag from now
    - `banner_closed() -> None`
    - `pause_nags(until: datetime) -> None`
    - attribute `current: Banner | None`

`tick()` algorithm:

```
now = clock()
if is_fullscreen() or in_quiet_hours(now): return          # hold everything; nothing is lost
open = store.open_items(now)
timed = [r for r in open if r.due_at and r.due_at <= now and not r.fired]
summary_due = state.last_summary_date != now.date().isoformat() and open
nag_due = now >= next_nag_at and now >= paused_until and open
if timed:   show Banner("timed", timed[:5], more), mark each fired=True, save
elif summary_due: show Banner("summary", open[:5], more), last_summary_date = today, reschedule nag
elif nag_due:
    if current and current.kind == "timed": show Banner("timed", (current timed items + other open)[:5], more)  # merge, never replace
    else: show Banner("nag", open[:5], more)
    reschedule nag
```

- `reschedule nag`: `next_nag_at = now + rng.uniform(lo, hi) minutes`, `(lo, hi) = nag_range(age)`, `age = hours since min(active_since(r) for r in open)`; store `state["last_nag_at"] = now`.
- On construction: `next_nag_at = now + random delay` (no nag at startup — summary covers it).
- If `next_nag_at` is far in the past (sleep/wake), one nag fires and the reschedule is from `now` → no burst.
- Sound is not Scheduler's job (Task 8 plays it for `kind == "timed"`).

- [ ] **Step 1: Write failing tests.** Use a fake clock (mutable list), `rng=random.Random(1)`, a real `Store(tmp_path/...)`, `shown = []` collecting banners, `fs = [False]`.

```python
def test_nag_range():
    assert nag_range(0) == (20, 60); assert nag_range(1.9) == (20, 60)
    assert nag_range(2) == (20, 50); assert nag_range(6) == (20, 30); assert nag_range(100) == (20, 30)

def test_quiet_hours_wrap():
    q = (time(23,0), time(8,0))
    assert in_quiet_hours(datetime(2026,12,1,23,30), *q); assert in_quiet_hours(datetime(2026,12,2,7,59), *q)
    assert not in_quiet_hours(datetime(2026,12,2,8,0), *q); assert not in_quiet_hours(datetime(2026,12,1,12,0), *q)
    assert not in_quiet_hours(datetime(2026,12,1,12,0), time(9,0), time(9,0))

def test_no_open_items_no_banner(...): tick across 3 h -> shown == []

def test_nag_interval_never_below_20_minutes(...):
    # 1 open item created 50 h ago; tick every 15 s for 12 h of fake time
    gaps = differences between consecutive nag banner times
    assert min(gaps) >= timedelta(minutes=20) and max(gaps) <= timedelta(minutes=30, seconds=15)

def test_summary_once_per_day_first_tick(...):
    # open item exists, last_summary_date missing -> first tick shows "summary"; next ticks same day don't

def test_fullscreen_holds_then_one_banner(...):
    # 2 timed items due at 10:00 and 10:05; fs=[True] from 09:55 to 10:30; ticks every 15 s
    assert shown == [] while fullscreen; after fs cleared -> exactly one Banner("timed") with both items

def test_overnight_missed_timed_one_banner(...):
    # summary already done today; 3 timed items due 02:00, 03:00, 04:00; first tick at 10:00
    assert len(shown) == 1 and shown[0].kind == "timed" and len(shown[0].items) == 3

def test_wake_from_sleep_no_burst(...):
    # next nag was due at 10:30; clock jumps to 15:30; tick 4 times 15 s apart
    assert len([b for b in shown if b.kind == "nag"]) == 1

def test_quiet_hours_hold_timed_until_end(...):
    # timed item due 23:30; ticks 23:00–08:15 -> first banner at 08:00 tick, kind "timed"

def test_nag_merges_into_visible_timed(...):
    # current is timed banner; nag due -> shown[-1].kind == "timed", timed items first

def test_pause_nags_still_allows_timed(...)
```

- [ ] **Step 2:** `.venv\Scripts\pytest tests/test_schedule.py -q` → FAIL.
- [ ] **Step 3:** Implement `nudge/schedule.py`.
- [ ] **Step 4:** `.venv\Scripts\pytest tests/test_schedule.py -q` → all pass.

---

### Task 4: Windows glue

**Files:**
- Create: `nudge/winsys.py`
- Test: `tests/test_winsys.py`

**Interfaces — Produces:**
- `covers_monitor(win: tuple[int,int,int,int], mon: tuple[int,int,int,int], class_name: str) -> bool` — rects are `(left, top, right, bottom)`; True when win ⊇ mon and `class_name not in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}`.
- `is_fullscreen_anywhere() -> bool` — `SHQueryUserNotificationState` ∈ {2 busy, 3 D3D fullscreen, 4 presentation} **or** `covers_monitor(GetWindowRect(fg), monitor rect via MonitorFromWindow+GetMonitorInfoW, GetClassNameW(fg))`. ctypes only. Any ctypes failure → False.
- `start_instance_server(on_open: Callable[[], None], port: int = 47821) -> bool` — binds `127.0.0.1:port`; on success starts a daemon thread calling `on_open()` per connection and returns True. If the bind fails, connects, sends `b"open"`, returns False.
- `install_autostart(command: str) -> None` — `winreg` `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `Nudge`. (Plan's call: Run key instead of Startup shortcut — stdlib, no pywin32; same effect.)
- `play_timed_sound() -> None` — `winsound.PlaySound("SystemNotification", SND_ALIAS | SND_ASYNC)`.
- `primary_work_area() -> tuple[int,int,int,int]` — `SystemParametersInfoW(SPI_GETWORKAREA)` as `(left, top, right, bottom)`.

- [ ] **Step 1: Write failing tests:**

```python
def test_desktop_is_not_fullscreen():
    m = (0, 0, 1920, 1080)
    assert not covers_monitor(m, m, "Progman"); assert not covers_monitor(m, m, "WorkerW")

def test_game_window_is_fullscreen():
    assert covers_monitor((0, 0, 1920, 1080), (0, 0, 1920, 1080), "UnityWndClass")
    assert covers_monitor((-1680, 0, 0, 1050), (-1680, 0, 0, 1050), "Chrome_WidgetWin_1")  # left monitor

def test_normal_window_is_not():
    assert not covers_monitor((0, 0, 1920, 1040), (0, 0, 1920, 1080), "Notepad")

def test_single_instance(tmp_path):
    hits = []; assert start_instance_server(lambda: hits.append(1), port=47999)
    assert start_instance_server(lambda: None, port=47999) is False
    wait up to 1 s; assert hits == [1]

def test_live_calls_dont_crash():
    assert isinstance(is_fullscreen_anywhere(), bool)
    l, t, r, b = primary_work_area(); assert r > l and b > t
```

- [ ] **Step 2:** `.venv\Scripts\pytest tests/test_winsys.py -q` → FAIL.
- [ ] **Step 3:** Implement `nudge/winsys.py`.
- [ ] **Step 4:** `.venv\Scripts\pytest tests/test_winsys.py -q` → all pass.

---

### Task 5: Speech

**Files:**
- Create: `nudge/speech.py`

**Interfaces — Produces:**
- `class Recorder`: `start() -> None` (raises `RuntimeError("No microphone")` if no input device), `stop() -> numpy.ndarray` (float32, mono, 16 kHz), property `recording: bool`. Auto-stops after 60 s (keeps the audio; `stop()` still returns it).
- `class Transcriber(model_size: str = "small")`: `transcribe(audio: numpy.ndarray) -> str`. Lazy-loads on first call. Tries `device="cuda", compute_type="float16"`; on any exception falls back to `device="cpu", compute_type="int8"`. `language="en"`, `vad_filter=True`. Returns joined segment text, stripped. Before loading, adds the `nvidia/cublas/bin` and `nvidia/cudnn/bin` dirs from site-packages via `os.add_dll_directory` if they exist.
- `warm_up() -> None` on `Transcriber` (loads the model; Task 8 calls it in a background thread at startup so the first recording is fast).

No automated test (needs mic + model). Verification is a manual script:

- [ ] **Step 1:** Implement `nudge/speech.py`.
- [ ] **Step 2:** Run `.venv\Scripts\python -c "from nudge.speech import *; import numpy as np, time; t=Transcriber(); t0=time.time(); print(repr(t.transcribe(np.zeros(16000*3, dtype='float32')))); print('device ok', time.time()-t0)"` → prints `''` (silence) and finishes; the first run downloads the model.
- [ ] **Step 3:** Run `.venv\Scripts\python -c "from nudge.speech import *; import time; r=Recorder(); r.start(); time.sleep(4); a=r.stop(); print(a.shape, Transcriber().transcribe(a))"` while saying "call the dentist at three" → prints shape ~`(64000,)` and the sentence. (Coordinator asks the user to speak, or skips and notes it if they're away.)
- [ ] **Step 4:** Report whether CUDA or CPU was used and the transcription time for a 4 s clip (must be ≤ ~2 s).

---

### Task 6: UI (HTML/CSS/JS)

**Files:**
- Create: `nudge/ui/main.html`, `nudge/ui/banner.html`, `nudge/ui/style.css`, `nudge/ui/main.js`, `nudge/ui/banner.js`, `nudge/ui/mock.js`

**Interfaces:**
- Consumes the `Api` contract from Task 7 via `window.pywebview.api.<method>(...)` (all return Promises):
  - `list() -> {open: Item[], later: Item[], done: {today: Done[], week: Done[], earlier: Done[]}, settings: {quiet_start: "HH:MM", quiet_end: "HH:MM"}}`
  - `Item = {id, text, meta, overdue: bool, recurring: bool}` (`meta` is a ready label like `"15:00"`, `"overdue 2h"`, `"↻ daily"`, `"2d ago"`, `"until Mon 08:00"`)
  - `Done = {id, text, when}` (`when` like `"14:32"` or `"Mon"`)
  - `add_text(text) -> {ok: bool, error?: str}`
  - `start_recording() -> {ok: bool, error?: str}`; `stop_recording() -> {ok: bool, error?: str, id?: str}`
  - `complete(id)`, `uncomplete(id)`, `snooze(id, what)` (`what` ∈ `"30m" | "1h" | "3h" | "tomorrow"`), `edit_text(id) -> str`, `save_edit(id, text) -> {ok}`, `clear_time(id)`, `delete(id)`, `set_quiet_hours(start, end)`
  - Banner: `banner_action(action, id=null)` (`action` ∈ `"done" | "snooze_all_1h" | "snooze_10m" | "snooze_1h" | "dismiss" | "open"`), `banner_resize(height_px)`
- Produces JS globals that Python calls with `evaluate_js`:
  - main window: `refresh()`, `startRecording()`
  - banner window: `render(b)` where `b = {kind: "nag"|"timed"|"summary", title: str, items: Item[], more: int}`

Look (spec "Look" + mockup): one sans-serif stack (`"Segoe UI Variable", "Segoe UI", system-ui`), radius 10–12 px, palette from Global Constraints via CSS variables in `style.css` (shared by both pages). Main window ~400×600: header "Nudge", row with Record button (coral; pulsing while recording; spinner text "Transcribing…" between stop and result) + text input (Enter saves), "Open" list (circle tick, text, right-aligned `meta`; overdue meta in amber), collapsed "Later" section, collapsed "Done" section grouped Today / This week / Earlier (click ✓ to untick), small "Quiet hours" row with two `<input type="time">` at the bottom. Hover on an item shows: snooze menu (30m, 1h, 3h, tomorrow), edit, clear time, delete ✕. Clicking item text → inline input prefilled from `edit_text(id)`; Enter → `save_edit`, Esc cancels. New item flashes briefly. Errors show as one muted line under the input for 4 s.

Banner ~460 px wide, surface colour, 1 px border in accent (`nag`/`summary`) or highlight (`timed`), slides down + fades in. Title line (e.g. "3 things still open"), up to 5 rows each with a small Done button, "and N more" line, footer buttons: nag/summary → Snooze all 1h · Dismiss · Open; timed → Snooze 10m · Snooze 1h · Open (each row still has Done). After render, call `banner_resize(document.body.scrollHeight)`.

`mock.js`: loaded by both pages only when `window.pywebview` is absent; defines a fake `window.pywebview.api` with sample data so the pages can be opened directly in a browser.

- [ ] **Step 1:** Write the six files.
- [ ] **Step 2:** Open `nudge/ui/main.html` and `nudge/ui/banner.html` in the built-in browser (file URL) with `mock.js` active; screenshot both; check: Enter in the input adds an item, ticking moves it to Done, hover menu appears, banner renders all three kinds (call `render(...)` from the console).
- [ ] **Step 3:** Fix anything off; attach the two screenshots in the report.

---

### Task 7: Api (bridge between UI and Python)

**Files:**
- Create: `nudge/api.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `parse`, `format_for_edit` (Task 1); `Store` (Task 2); `Scheduler.on_user_action`, `Scheduler.banner_closed`, `Scheduler.current` (Task 3); `Recorder`, `Transcriber` (Task 5).
- Produces:
  - `item_view(r: Reminder, now: datetime) -> dict` and `done_view(store, now) -> dict` (shapes in Task 6).
  - `is_junk_transcript(text: str) -> bool` — True if empty after stripping punctuation/space, or lowercase-stripped in `{"thank you", "thanks for watching", "you", "bye"}`.
  - `class Api(store, scheduler, recorder, transcriber, clock=datetime.now)` with every method in the Task 6 contract, plus hooks set by Task 8: `on_change: Callable[[], None]` (refresh windows), `on_banner_action: Callable[[str], None]` (hide/resize/open main), `on_banner_resize: Callable[[int], None]`.
  - Every mutating method: store op → `store.save()` → `scheduler.on_user_action()` (for complete/snooze/banner actions) → `on_change()`.
  - `stop_recording`: audio → `transcriber.transcribe` → junk? `{ok: False, error: "Didn't catch that"}` : `store.add(parse(text, now), now)` → `{ok: True, id}`. Mic errors → `{ok: False, error: "No microphone found"}`.
  - `add_text` with blank text → `{ok: False, error: "Empty reminder"}`.
  - `banner_action`: `"done"` completes `id` (banner stays, re-rendered without it; closes if empty), `"snooze_all_1h"` snoozes all items in `scheduler.current` 1 h, `"snooze_10m"`/`"snooze_1h"` snooze the current timed items, `"dismiss"` closes, `"open"` opens main and closes banner. Closing calls `scheduler.banner_closed()`.
  - `meta` rules: overdue timed → `"overdue 2h"` / `"overdue 15m"`; timed today → `"15:00"`; tomorrow → `"tomorrow 09:00"`; within 6 days → `"Fri 09:00"`; else `"Dec 20"`; recurring prefix `"↻ daily"`, `"↻ weekdays"`, `"↻ Mon, Wed"`, `"↻ every 3 days"` (+ `" 09:00"` if timed); untimed non-recurring older than 1 day → `"2d ago"`, else `""`; later items → `"until Mon 08:00"`.

- [ ] **Step 1: Write failing tests** with fakes for recorder/transcriber/scheduler:

```python
def test_junk_transcripts():
    for t in ["", "  ", ".", "Thank you.", "you", " Thanks for watching! "]: assert is_junk_transcript(t)
    assert not is_junk_transcript("call mum")

def test_silent_recording_creates_nothing(api_with_transcript("Thank you.")):
    api.start_recording(); assert api.stop_recording() == {"ok": False, "error": "Didn't catch that"}
    assert api.store.reminders == []

def test_recording_creates_parsed_item(api_with_transcript("call the dentist at 3")):
    api.start_recording(); res = api.stop_recording()
    assert res["ok"] and api.store.get(res["id"]).due_at == datetime(2026,12,1,15,0)

def test_mic_missing(api_with_recorder_raising):
    assert api.start_recording() == {"ok": False, "error": "No microphone found"}

def test_add_text_blank(api): assert api.add_text("  ") == {"ok": False, "error": "Empty reminder"}

def test_meta_labels():
    now = datetime(2026,12,1,10,0)
    assert item_view(Reminder("a","x",now,due_at=datetime(2026,12,1,8,0)), now)["meta"] == "overdue 2h"
    assert item_view(Reminder("a","x",now,due_at=datetime(2026,12,1,15,0)), now)["meta"] == "15:00"
    assert item_view(Reminder("a","x",now,due_at=datetime(2026,12,2,9,0)), now)["meta"] == "tomorrow 09:00"
    assert item_view(Reminder("a","x",now,recurrence=Recurrence("weekly", days=[0,2])), now)["meta"] == "↻ Mon, Wed"
    assert item_view(Reminder("a","x",now - timedelta(days=2)), now)["meta"] == "2d ago"

def test_banner_done_rerenders_without_item(...)
def test_edit_round_trip_via_api(...)  # save_edit("Call the dentist at 16:00") moves due_at to 16:00 and resets fired
```

- [ ] **Step 2:** `.venv\Scripts\pytest tests/test_api.py -q` → FAIL.
- [ ] **Step 3:** Implement `nudge/api.py`.
- [ ] **Step 4:** `.venv\Scripts\pytest -q` (whole suite) → all pass.

---

### Task 8: App wiring + run

**Files:**
- Create: `nudge/app.py`
- Modify: `nudge/__main__.py` (already calls `app.main`)

**Interfaces:**
- Consumes everything above.
- Produces: `main() -> None`.

`main()`:
1. `if not start_instance_server(on_open=show_main): return`.
2. `store = Store(data_path()); store.load()`; `first_run = not data_path().exists()`.
3. `install_autostart(f'"{Path(sys.executable).with_name("pythonw.exe")}" -m nudge')`.
4. Create `Recorder`, `Transcriber` (start `warm_up()` on a daemon thread), `Scheduler(store, show_banner, is_fullscreen_anywhere)`, `Api(...)`.
5. Windows: `main_win = webview.create_window("Nudge", ui/main.html, js_api=api, width=400, height=600, hidden=not first_run, background_color="#1A1D26")`; `banner_win = webview.create_window("Nudge banner", ui/banner.html, js_api=api, width=460, height=120, frameless=True, on_top=True, focus=False, hidden=True, easy_drag=False, background_color="#232734")`. Main window `closing` event → hide instead of quit.
6. `show_banner(b)`: build `{kind, title, items: [item_view...], more}` (titles: nag → `"N things still open"`, timed → `"Due now"`, summary → `"Good morning — N open"` + `", M timed today"` if any), `banner_win.evaluate_js(f"render({json.dumps(...)})")`, show; `play_timed_sound()` if `kind == "timed"`.
7. `on_banner_resize(h)`: `l, t, r, _ = primary_work_area(); banner_win.resize(460, h); banner_win.move(l + (r - l - 460)//2, t + 12)`.
8. `on_change`: `main_win.evaluate_js("refresh()")` and re-render the banner if one is visible (drop done items).
9. Tray (`pystray`, icon = 64×64 Pillow image: coral `#F26B3A` filled circle on transparent): menu Open (`default=True`, so left-click opens), Record (show main + `evaluate_js("startRecording()")`), Pause nags 1h (`scheduler.pause_nags(now + 1h)`), Quit (stop icon, destroy windows). Start with `icon.run_detached()`.
10. Scheduler thread: daemon loop `scheduler.tick(); time.sleep(15)`, exceptions logged to `%APPDATA%\Nudge\nudge.log` and swallowed (the loop must never die).
11. `webview.start()` on the main thread.

- [ ] **Step 1:** Implement `nudge/app.py`.
- [ ] **Step 2:** `.venv\Scripts\pytest -q` → all pass (nothing broken).
- [ ] **Step 3:** Launch `.venv\Scripts\python -m nudge`; confirm: tray icon appears; left-click opens the window; typing "test banner in 1 minute" adds an item showing its time; after ~1 min a timed banner appears top-centre on the middle monitor without stealing focus; Done on the banner removes it; closing the window hides it; launching `python -m nudge` a second time opens the existing window instead of a second tray icon.
- [ ] **Step 4:** Confirm `HKCU\...\Run\Nudge` exists with the pythonw command.
- [ ] **Step 5:** Coordinator commits; final whole-branch review.
