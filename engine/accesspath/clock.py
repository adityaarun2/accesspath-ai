"""Plain-language dates and times, always interpreted in New York time."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .models import Window

NY = ZoneInfo("America/New_York")
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]  # fmt: skip
PARTS = {"morning": (8, 12), "afternoon": (12, 17), "evening": (17, 21), "tonight": (18, 23)}
_DAY = "|".join(f"{d}|{d[:3]}|{d[:4]}" for d in DAYS)
_MONTH = "|".join(f"{m}|{m[:3]}" for m in MONTHS) + "|sept"
_CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?"
_RANGE = re.compile(rf"(?<![\d/]){_CLOCK}\s*(?:-|–|to|until)\s*{_CLOCK}(?![\d/])", re.I)
_AT = re.compile(rf"\b(?:at|by|around|from|before)\s+{_CLOCK}(?![\d/]|\s*(?:st|nd|rd|th)\b)", re.I)
_MERIDIEM = re.compile(r"(?<![\d/:])(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?!\w)", re.I)
_TWENTY_FOUR = re.compile(r"(?<![\d/:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)")


def local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=NY) if dt.tzinfo is None else dt.astimezone(NY)


def _hour(h: str, m: str | None, mer: str | None, fallback: str | None = None) -> time | None:
    hour, minute = int(h), int(m or 0)
    mer = (mer or fallback or "").replace(".", "").lower()
    if hour > 23 or minute > 59 or (mer and not 1 <= hour <= 12):
        return None
    if mer == "pm" and hour != 12:
        hour += 12
    elif mer == "am" and hour == 12:
        hour = 0
    elif not mer and 1 <= hour <= 7:
        hour += 12  # an unlabelled "at 2" on a campus means the afternoon
    return time(hour, minute)


def find_date(text: str, now: datetime) -> date | None:
    t = text.lower()
    today = local(now).date()
    if "day after tomorrow" in t:
        return today + timedelta(days=2)
    if re.search(r"\b(tomorrow|tmrw)\b", t):
        return today + timedelta(days=1)
    if re.search(r"\b(today|tonight|now|this (?:morning|afternoon|evening))\b", t):
        return today
    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        return _date(int(m[1]), int(m[2]), int(m[3]))
    month_first = re.search(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", t)
    day_first = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\b\.?(?:,?\s+(\d{{4}}))?", t)
    if month_first or day_first:
        if month_first:
            name, day, year = month_first[1], int(month_first[2]), month_first[3]
        else:
            assert day_first  # noqa: S101 - narrows the type; one of the two matched
            name, day, year = day_first[2], int(day_first[1]), day_first[3]
        month = next(i for i, m in enumerate(MONTHS, 1) if m.startswith(name[:3]))
        return _roll(month, day, year, today)
    if m := re.search(r"(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?!\d)", t):
        return _roll(int(m[1]), int(m[2]), m[3], today)
    if m := re.search(rf"\b(next\s+)?({_DAY})s?\b", t):
        target = next(i for i, d in enumerate(DAYS) if d.startswith(m[2][:3]))
        ahead = (target - today.weekday()) % 7
        if m[1] and ahead == 0:
            ahead = 7
        return today + timedelta(days=ahead)
    return None


def _date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _roll(month: int, day: int, year: str | None, today: date) -> date | None:
    if year:
        return _date(int(year) + (2000 if len(year) == 2 else 0), month, day)
    d = _date(today.year, month, day)
    # Without a year, a date well in the past means next year.
    return _date(today.year + 1, month, day) if d and d < today - timedelta(days=60) else d


def find_times(text: str) -> tuple[time | None, time | None]:
    if re.search(r"\bnoon\b", text, re.I):
        return time(12), None
    if re.search(r"\bmidnight\b", text, re.I):
        return time(0), None
    for m in _RANGE.finditer(text):
        if m[3] or m[6] or m[2] or m[5]:
            return _hour(m[1], m[2], m[3], m[6]), _hour(m[4], m[5], m[6])
    if labelled := _MERIDIEM.search(text):
        return _hour(labelled[1], labelled[2], labelled[3]), None
    if clock := _TWENTY_FOUR.search(text):
        return time(int(clock[1]), int(clock[2])), None
    if at := _AT.search(text):
        return _hour(at[1], at[2], at[3]), None
    return None, None


def find_window(text: str, now: datetime) -> Window | None:
    """The period a request is about, or None when the text does not say."""
    now = local(now)
    if m := re.search(r"\bin\s+(\d+|an?|one|two|three)\s+(hour|minute)s?\b", text, re.I):
        n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}.get(m[1].lower()) or int(m[1])
        start = now + (timedelta(hours=n) if m[2].lower() == "hour" else timedelta(minutes=n))
        return Window(start=start, end=start + timedelta(hours=1))
    day = find_date(text, now)
    start_t, end_t = find_times(text)
    if day is None and start_t is None:
        return None
    explicit_day = day is not None
    day = day or now.date()
    if start_t:
        start = datetime.combine(day, start_t, NY)
        if not explicit_day and start < now - timedelta(minutes=30):
            start = datetime.combine(day + timedelta(days=1), start_t, NY)
        end = datetime.combine(start.date(), end_t, NY) if end_t else start + timedelta(hours=1)
        if end <= start:
            end += timedelta(days=1)
        return Window(start=start, end=end)
    for word, (a, b) in PARTS.items():
        if re.search(rf"\b{word}\b", text, re.I):
            return Window(start=datetime.combine(day, time(a), NY),
                          end=datetime.combine(day, time(b), NY), assumed=True)  # fmt: skip
    if re.search(r"\bnow\b", text, re.I):
        return Window(start=now, end=now + timedelta(hours=1))
    return Window(start=datetime.combine(day, time(7), NY),
                  end=datetime.combine(day, time(23), NY), assumed=True)  # fmt: skip


def say_time(dt: datetime) -> str:
    dt = local(dt)
    clock = dt.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    return clock


def say_day(dt: datetime, now: datetime | None = None) -> str:
    dt = local(dt)
    out = f"{dt:%A}, {dt:%B} {dt.day}"
    return out if now is None or local(now).year == dt.year else f"{out}, {dt.year}"


def say(dt: datetime, now: datetime | None = None) -> str:
    return f"{say_day(dt, now)} at {say_time(dt)}"
