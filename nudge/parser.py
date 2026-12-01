"""Hand-written parser for natural-language reminders (English, naive local times)."""
import re
from datetime import date, datetime, time, timedelta

from nudge.models import Parsed, Recurrence, Reminder

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY = "(?:" + "|".join(DAYS) + ")"
NUMS = {w: i for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)}
NUMW = "|".join(NUMS)
PART = {"morning": (9, 0), "afternoon": (14, 0), "evening": (19, 0), "tonight": (20, 0)}
PARTS = "morning|afternoon|evening"

_I = re.I
PREFIX = re.compile(r"^(?:remind me to|remind me|remember to|don['’]t forget to)\s+", _I)
TIME = re.compile(
    r"\b(at\s+)?(?:(noon|midnight)|(\d{1,2})(?:([:.])(\d{2}))?"
    r"(?:\s*(?:([ap])\.?m\.?|(o['’]clock)))?)(?![\w:])", _I)
ISO = re.compile(r"\bon\s+(\d{4})-(\d{2})-(\d{2})\b", _I)
IN = re.compile(rf"\bin\s+(?:half an hour|(an?|\d+|{NUMW})\s+(minutes?|mins?|hours?|hrs?|days?))\b", _I)
TOM = re.compile(rf"\b(tomorrow|today)\b(?:\s+({PARTS})\b)?", _I)
THIS = re.compile(rf"\bthis\s+({PARTS})\b", _I)
TONIGHT = re.compile(r"\btonight\b", _I)
WEEKDAY = re.compile(rf"\b(?:on|this|next)\s+({DAY})\b", _I)

RECS = [
    (re.compile(r"\bevery\s+(\d+)\s+days?\b", _I), lambda m: Recurrence("every_n_days", n=int(m[1]))),
    (re.compile(r"\bevery\s+weekday\b", _I), lambda m: Recurrence("weekdays")),
    (re.compile(r"\bevery\s+day\b|\bdaily\b", _I), lambda m: Recurrence("daily")),
    (re.compile(rf"\bevery\s+({DAY}(?:\s*(?:,|and)\s*{DAY})*)\b", _I),
     lambda m: Recurrence("weekly", days=sorted({DAYS.index(d.lower())
                                                 for d in re.findall(DAY, m[1], _I)}))),
]


def _cut(rx, t):
    m = rx.search(t)
    return (m, t[:m.start()] + " " + t[m.end():]) if m else (None, t)


def _clean(t):
    t = re.sub(r"\s+", " ", t).strip().rstrip(".,! ").strip()
    return t[:1].upper() + t[1:]


def _find_time(t):
    """First valid clock time in t -> (match, (h, m)); needs 'at', am/pm or a colon."""
    for m in TIME.finditer(t):
        at, word, hs, sep, ms, mer, oc = m.groups()
        if word:
            return m, (12 if word.lower() == "noon" else 0, 0)
        # bare "3" or "3.30" is not a time; "3:30" is
        if not (at or mer or oc or sep == ":"):
            continue
        if sep == "." and not (at or mer):
            continue
        h, mi = int(hs), int(ms or 0)
        if mi > 59:
            continue
        if mer:
            if not 1 <= h <= 12:
                continue
            h = h % 12 + (12 if mer.lower() == "p" else 0)
        else:
            if h > 23:
                continue
            if len(hs) == 1 and 1 <= h <= 7:  # bare 1-7 -> pm
                h += 12
        return m, (h, mi)
    return None, None


def parse(text: str, now: datetime) -> Parsed:
    try:
        return _parse(text, now)
    except Exception:
        return Parsed(_clean(text))


def _parse(text, now):
    t = PREFIX.sub("", text.strip(), count=1)

    for rx, build in RECS:
        m, t2 = _cut(rx, t)
        if m:
            rec = build(m)
            tm, hm = _find_time(t2)
            if tm:
                rec.time = f"{hm[0]:02d}:{hm[1]:02d}"
                t2 = t2[:tm.start()] + " " + t2[tm.end():]
            return Parsed(_clean(t2), None, rec)

    m, t2 = _cut(IN, t)
    if m:
        if m[1] is None:
            delta = timedelta(minutes=30)
        else:
            q = 1 if m[1].lower() in ("a", "an") else int(m[1]) if m[1].isdigit() else NUMS[m[1].lower()]
            delta = timedelta(**{{"m": "minutes", "h": "hours", "d": "days"}[m[2][0].lower()]: q})
        due = (now + delta).replace(second=0, microsecond=0)
        return Parsed(_clean(t2), due)

    d: date | None = None
    hm = None
    m = ISO.search(t)
    if m:
        try:
            d = date(*map(int, m.groups()))
            _, t = _cut(ISO, t)
        except ValueError:
            pass
    if d is None:
        for rx in (TOM, THIS, TONIGHT):
            m, t2 = _cut(rx, t)
            if m:
                word = "tonight" if rx is TONIGHT else m[1].lower()
                part = m[2] if rx is TOM else m[1] if rx is THIS else "tonight"
                d = now.date() + timedelta(days=1 if word == "tomorrow" else 0)
                hm = PART.get((part or "").lower())
                t = t2
                break
        else:
            m, t2 = _cut(WEEKDAY, t)
            if m:
                ahead = (DAYS.index(m[1].lower()) - now.weekday()) % 7 or 7
                d, t = now.date() + timedelta(days=ahead), t2

    tm, thm = _find_time(t)
    if tm:
        hm = thm
        t = t[:tm.start()] + " " + t[tm.end():]
    if d is None and hm is None:
        return Parsed(_clean(t))
    due = datetime.combine(d or now.date(), time(*(hm or (9, 0))))
    if d is None and due <= now:
        due += timedelta(days=1)
    return Parsed(_clean(t), due)


def format_for_edit(r: Reminder, now: datetime) -> str:
    c = r.recurrence
    if c:
        s = {"daily": "every day", "weekdays": "every weekday",
             "every_n_days": f"every {c.n} days"}.get(c.kind) \
            or "every " + " and ".join(DAYS[i].capitalize() for i in c.days)
        if c.time:
            s += f" at {c.time}"
    elif r.due_at:
        n = (r.due_at.date() - now.date()).days
        hm = r.due_at.strftime("%H:%M")
        if n == 0:
            s = f"today at {hm}"
        elif n == 1:
            s = f"tomorrow at {hm}"
        elif 2 <= n <= 6:
            s = f"on {DAYS[r.due_at.weekday()].capitalize()} at {hm}"
        else:
            s = f"on {r.due_at:%Y-%m-%d} at {hm}"
    else:
        return r.text
    return f"{r.text} {s}"
