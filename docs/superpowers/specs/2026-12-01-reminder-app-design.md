# Reminder App — Design

Date: 2026-12-01
Status: draft, awaiting approval (builder check done)

## Intent

The user sits at their Windows PC all day and keeps forgetting things. They want a tiny tray app:
speak a reminder, it gets transcribed and saved, and throughout the day it nags them at random
intervals until they tick things off. Annoying enough to work, not so annoying they kill it.

Success = they actually stop forgetting things, and the app never makes them want to close it.

## Goals

- Add a reminder by voice (primary) or by typing, from the tray or the main window.
- Optional time in the reminder ("at 3", "tomorrow morning", "in 2 hours", "every Monday").
- Random nag every 20–60 min listing all open reminders, as a banner at the **top-centre** of the screen.
- Timed reminders fire at their time.
- Tick off reminders from the banner or the main window.
- Everything free and offline.
- Clean, minimal look in the style of the Claude desktop app, coloured from the user's wallpaper.

## Non-goals

- No cloud, accounts, sync, phone app.
- No paid APIs, no LLM.
- No global hotkey (offered, declined).
- No browser notifications, no native Windows toasts.

## Anti-goals (failure even if it "works")

- Popping up over fullscreen games/videos.
- Nagging more often than every 20 minutes.
- Big windows that steal focus or cover the screen.
- Voice leaving the machine.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Python + native Windows toasts + tkinter window | Least code. Toasts are bottom-right and Windows-styled; window looks dated. |
| **B (picked)** | Python + pywebview (HTML/CSS) window + custom top-centre banner window | Full control of look and pushiness; matches "top of screen" + Claude look. A bit more work. |
| C | Electron/Tauri + whisper.cpp | Polished but heavy, two languages, RAM hog. Dropped. |

Parsing: rule-based (picked) vs local LLM via Ollama (dropped: multi-GB download, VRAM all day,
overkill for short phrases; possible later upgrade if rules miss too often).

**User picked B.**

## Stack

- Python, single process. Tray via `pystray` (own thread); `pywebview` owns the main thread and
  hosts two windows: main window and banner.
- Speech-to-text: `faster-whisper`, local, on the RTX 4060 (CUDA) with CPU int8 fallback.
  Model loaded lazily on first recording, then kept in memory. Model size left to builder
  (`small` suggested; must transcribe a ~5 s clip in about 1–2 s).
- Recording: `sounddevice`, default mic. Click to start, click to stop; hard cap 60 s.
- Time parsing: rules + `dateparser` (or similar) — builder's choice of library.
- Storage: one JSON file at `%APPDATA%\Nudge\reminders.json`, written atomically (temp + replace).
  Settings in the same folder.
- Autostart: shortcut in the user's Startup folder launching with `pythonw` (no console).
- Fullscreen detection: `SHQueryUserNotificationState` via ctypes (busy / D3D fullscreen /
  presentation mode = hold) **plus** a check that the foreground window covers its whole monitor
  (the API misses borderless-windowed games and browser fullscreen video). The user has 3 monitors
  (primary 1920×1080 in the middle, 1600×900 right, 1680×1050 left): hold if the foreground window
  is fullscreen on **any** monitor (user's choice).
- Python 3.14 is installed. If wheels for pywebview/pythonnet or ctranslate2 aren't available
  for 3.14, use a project venv on 3.12 (builder's call how — `uv` is fine).

## Look

Palette from the wallpaper (sunset over misty mountains):

- Background: deep slate navy (~`#1A1D26`), raised surfaces slightly lighter (~`#232734`).
- Text: off-white (~`#E8E6E3`); secondary: misty blue-grey (~`#8A90A8`).
- Accent: sunset coral-orange (~`#F26B3A`); highlight: amber (~`#F5B04A`) for overdue/timed.

The palette is **fixed** (my call): taken once from the current wallpaper; the app does not
re-read the wallpaper at runtime.

Claude-app feel: generous spacing, one sans-serif font, rounded corners, no gradients except maybe
a faint one on the banner edge, no icons beyond the essentials. Exact values left to the builder.

## Behaviour

### Main window

Opened by left-clicking the tray icon (also the tray "Open" menu item). Same window serves as the
"tray popup" and the "app" — one window, not two (my call: the user described both as the same
checklist). Compact (~400×600), closes to tray.

```
┌──────────────────────────────────┐
│  Nudge                       ─ ✕ │
│                                  │
│  [ 🎙 Record ]  [ type here… ⏎ ] │
│                                  │
│  Open ─────────────────────────  │
│  ○ Call the dentist      15:00   │
│  ○ Drink water        ↻ daily    │
│  ○ Email Tom about rent   2d ago │
│                                  │
│  Done today ─────────────────  ▾ │
│  ✓ Buy milk                      │
└──────────────────────────────────┘
```

- Record button: click → recording (pulsing coral), click again → transcribe → parse → **saved
  immediately** (no confirm step; the user said "record, saves the reminder"). New item briefly
  highlighted. Click an item's text to edit it (fixes mistranscriptions); delete via hover ✕.
- Fixing a wrong time (my call, no time picker): in edit mode the time is written back into the
  text ("Call the dentist at 15:00", "Drink water every day"); on save the text is re-parsed.
  Hover menu also has "Clear time".
- Typed input: same parser, Enter saves.
- Per item: tick (done), hover menu with Snooze 30m / 1h / 3h / tomorrow, edit, delete.
- Open list order: overdue timed → timed by time → untimed oldest first.
- "Done" section: collapsible, grouped Today / This week / Earlier. Done items kept forever
  (tiny data). Untick restores.

Tray right-click menu: Open, Record, Pause nags 1h, Quit.

### Parsing

Input: transcribed text. Output: `{text, due_at?, recurrence?}`. The time phrase is stripped from
the stored text ("call the dentist at 3" → "Call the dentist", 15:00 today).

- Absolute/relative times: "at 3", "at 15:30", "tomorrow", "tomorrow morning", "in 2 hours",
  "on Friday", "tonight". Bare hour 1–7 without am/pm → pm (my call). Past time today → tomorrow.
- Vague words map to fixed times (my call): morning 09:00, afternoon 14:00, evening 19:00,
  tonight 20:00.
- Recurrence: "every day", "daily", "every weekday", "every Monday" (any weekday names),
  "every N days". Optional time on recurring ("every day at 9").
- No time found → untimed reminder. Parsing never fails; worst case the whole text is the reminder.
- Language: English only (the user writes in English). Whisper is forced to English.

### Nag banner (random reminders)

- Scheduler picks the next nag at a random time in [min, max] minutes after the last nag/action.
- Base range: 20–60 min.
- Escalation: let `age` = hours since the oldest still-open, un-snoozed item was created or last
  snoozed. Max drops by 10 min per 2 h of `age`, floored at 30 → range shrinks from 20–60 toward
  20–30. Never below 20 min. (Formula is my call; builder may tune but must keep the 20-min floor.)
- Banner content: up to 5 open items (same order as the main window) + "and N more". Each item
  has a Done button. Banner-level buttons: Snooze all 1h, Dismiss (until next nag), Open app.
- Snoozed items are excluded from nags until their snooze ends.
- No open items → no nag.
- Banner stays until the user acts (my call: that's the "annoying enough" part; it's small and
  doesn't take focus). Silent.

### Timed banner

- At `due_at`, a banner for that single item, amber accent, with Done / Snooze 10m / Snooze 1h.
  Plays the default Windows notification sound once (my call).
- If several are due at once, one banner listing them.
- Overdue timed items also appear (first) in nags.

### Banner window

- Frameless, always-on-top, top-centre of the primary monitor, ~460 px wide, height fits content,
  ~12 px below the top edge, slides/fades in. Must not take keyboard focus.
- Only one banner visible at a time. A timed banner replaces a nag banner; a nag never replaces
  a timed banner (it's merged — timed items shown first).

### Holding (fullscreen and quiet hours)

- Before showing any banner, check fullscreen state. If fullscreen: hold. Poll every ~15 s; when
  fullscreen ends, show **one** banner with everything that's pending (no backlog of banners).
- Quiet hours: default 23:00–08:00, editable in a small settings area of the main window. No nags
  during quiet hours; timed reminders falling in quiet hours are held until they end (my call).
- Tray "Pause nags 1h" suppresses nags (not timed) for an hour.

### Recurring

- One row per recurring item (not per occurrence).
- Ticking a recurring item logs a done entry and moves the item to its next occurrence.
- Missed occurrence (user's choice): the item stays open as **one** overdue item and keeps
  nagging until ticked; it never stacks per missed day. Ticking it moves it to the next
  occurrence after now.
- A recurring item created between occurrences (e.g. "every Monday" said on a Wednesday) is
  hidden until its first occurrence (my call).
- Untimed recurring ("every day drink water"): hidden after ticking until the start of the next
  occurrence day (after quiet hours end), then open again.

### Morning summary

Once per day, the first time the app is running outside quiet hours (covers both "PC just started"
and "PC left on overnight"), show a summary banner: count + list of open items, highlighting what's
carried over from yesterday and what's timed today. Skipped if nothing is open.

## Data model (sketch)

```json
{
  "reminders": [
    {
      "id": "uuid",
      "text": "Call the dentist",
      "created_at": "ISO",
      "due_at": "ISO|null",
      "recurrence": null | {"kind": "daily|weekdays|weekly|every_n_days", "days": [0], "n": 2, "time": "09:00|null"},
      "snoozed_until": "ISO|null",
      "done_at": "ISO|null"
    }
  ],
  "history": [{"reminder_id": "uuid", "text": "…", "done_at": "ISO"}],
  "state": {"last_nag_at": "ISO", "last_summary_date": "YYYY-MM-DD"}
}
```

Builder may reshape; recurring completions must land in history.

## Error handling that matters

- No mic / mic error → message in the window, typed input still works.
- CUDA unavailable → CPU fallback, silently.
- Corrupt JSON → keep a `.bak` of the last good file and load it; never silently lose reminders.
- Only one instance runs (second launch just opens the existing window).

## Left to the builder

- App name ("Nudge" is a placeholder), exact colours/spacing/font, icon.
- Whisper model size, parsing library, venv tooling, code layout.
- Animation details, settings UI layout.
- One small runnable check for the parser and the nag-interval/escalation logic (the parts with
  real logic). No large test suites.
