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
    deadline: datetime | None = None      # "by Friday": nags until then, never fires a timed banner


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
    deadline: datetime | None = None       # "by …": 23:59 of the day when no time was said
    important: bool = False                # starred: sorts first, ignores "Snooze all"


@dataclass
class HistoryEntry:
    reminder_id: str
    text: str
    done_at: datetime


@dataclass
class Settings:
    # defaults = the behaviour before the settings page existed
    quiet_start: time = time(23, 0)
    quiet_end: time = time(8, 0)
    quiet_weekends: bool = False
    over_fullscreen: bool = False
    screen: str = "primary"            # "primary" | "mouse" | a monitor device name like \\.\DISPLAY1
    position: str = "top-center"       # {top,middle,bottom}-{left,center,right}
    auto_hide: int = 0                 # seconds; 0 = stay until clicked
    animation: str = "slide"           # slide (from the edge it sits on) | fade | none
    banner_size: str = "regular"       # regular | compact
    banner_items: int = 5
    nag_min: int = 20                  # minutes
    nag_max: int = 60
    escalation: bool = True
    summary: bool = True
    sound_when: str = "timed"          # off | timed | all
    sound: str = "Windows Notify System Generic.wav"  # a file in C:\Windows\Media
    volume: int = 80
    theme: str = "dark"                # dark | light | auto
    accent: str = "#F26B3A"            # #RRGGBB or "system" (the Windows accent colour)
    window_style: str = "solid"        # solid | clear (see-through) | frosted (blurred glass)
    opacity: int = 85                  # % of the background tint kept for clear/frosted; text stays solid
    autostart: bool = True
    check_updates: bool = True         # once a day, asks GitHub whether a newer release exists
    welcome_done: bool = False         # the first-start intro guide was seen


@dataclass
class Banner:
    kind: Literal["nag", "timed", "summary"]
    items: list[Reminder]   # at most 5
    more: int = 0           # count not shown
