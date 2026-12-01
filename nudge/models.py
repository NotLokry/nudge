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
