"""Reads events from an .ics file. Only title, place and time are kept; attendees and notes are not."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel

from .clock import NY, local
from .places import find_places

MAX_BYTES = 1_000_000
WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


class Event(BaseModel):
    title: str
    location: str
    place: str | None
    start: datetime
    minutes: int
    weekly: bool = False
    until: datetime | None = None


def _when(params: str, value: str) -> datetime | None:
    value = value.strip()
    try:
        if len(value) == 8:
            return datetime.strptime(value, "%Y%m%d").replace(tzinfo=NY)
        if value.endswith("Z"):
            return local(datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC")))
        naive = datetime.strptime(value, "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    zone = re.search(r'TZID="?([^";:]+)', params)
    try:
        return local(naive.replace(tzinfo=ZoneInfo(zone[1]) if zone else NY))
    except (ZoneInfoNotFoundError, ValueError):
        return naive.replace(tzinfo=NY)


def _text(value: str) -> str:
    return re.sub(r"\\([,;\\])", r"\1", value.replace("\\n", " ").replace("\\N", " ")).strip()[:120]


def read_events(ics: str, now: datetime, limit: int = 200) -> list[Event]:
    if len(ics) > MAX_BYTES:
        raise ValueError("That calendar file is too large. Export a shorter date range.")
    if "BEGIN:VCALENDAR" not in ics[:2000]:
        raise ValueError("That doesn't look like a calendar file. Choose a file that ends in .ics.")
    lines = re.sub(r"\r?\n[ \t]", "", ics).splitlines()
    out: list[Event] = []
    fields: dict[str, tuple[str, str]] | None = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            fields = {}
        elif line == "END:VEVENT" and fields is not None:
            out += _event(fields, now)
            fields = None
        elif fields is not None and (m := re.match(r"([A-Z-]+)((?:;[^:\"]*(?:\"[^\"]*\")?)*):(.*)", line)):
            fields.setdefault(m[1], (m[2], m[3]))
    return sorted(out, key=lambda e: e.start)[:limit]


def _event(f: dict[str, tuple[str, str]], now: datetime) -> list[Event]:
    start = _when(*f["DTSTART"]) if "DTSTART" in f else None
    if not start or f.get("STATUS", ("", ""))[1] == "CANCELLED":
        return []
    end = _when(*f["DTEND"]) if "DTEND" in f else None
    minutes = max(5, min(1440, int((end - start).total_seconds() // 60))) if end else 60
    rule = dict(p.split("=", 1) for p in f.get("RRULE", ("", ""))[1].split(";") if "=" in p)
    weekly = rule.get("FREQ") == "WEEKLY" and rule.get("INTERVAL", "1") == "1"
    until = _when("", rule["UNTIL"]) if weekly and "UNTIL" in rule else None
    title, location = (_text(f.get(k, ("", ""))[1]) for k in ("SUMMARY", "LOCATION"))
    if (until and until < now) or (not weekly and start + timedelta(minutes=minutes) < now):
        return []
    places = find_places(location)[0] or find_places(title)[0]
    base = Event(title=title or "Event", location=location, place=places[0] if places else None,
                 start=start, minutes=minutes, weekly=weekly, until=until)  # fmt: skip
    days = [d for d in rule.get("BYDAY", "").split(",") if d in WEEKDAYS] if weekly else []
    if not days:
        return [base]
    out = []
    for d in days:
        ahead = (WEEKDAYS.index(d) - start.weekday()) % 7
        moved = datetime.combine(start.date() + timedelta(days=ahead), start.time(), NY)
        out.append(base.model_copy(update={"start": moved}))
    return out
