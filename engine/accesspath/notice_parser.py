"""Turns free-text notices (pasted emails, announcements) into structured Notice records.

The text is data. It is matched against fixed patterns and never interpreted as instructions.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, time, timedelta

from .clock import NY, find_date, find_times
from .models import Category, DailyHours, Notice, NoticeStatus, Origin
from .places import find_places

RESTORED = re.compile(
    r"\b(restored|back in (?:service|operation)|has (?:re)?opened|reopened|resolved|"
    r"now (?:open|working|operational)|(?:repairs?|work) (?:is|are|has been|have been) complete[d]?|"
    r"returned to service|operational again)\b", re.I)  # fmt: skip
OUTAGE = re.compile(
    r"\b(out of (?:service|order)|outage|clos(?:ed|ure|ing)|unavailable|not (?:working|available|"
    r"operational|in service)|inoperable|blocked|shut ?down|offline|suspended|no access|"
    r"will be (?:down|serviced)|under repair|broken|disruption)\b", re.I)  # fmt: skip
NEGATED = re.compile(
    r"\b(?:not|never|yet to be|until|once|when|before|expected to be|will be|to be)\s+(?:\w+\s+){0,3}"
    r"(?:restored|back in|reopened|resolved|complete|returned)", re.I)  # fmt: skip
CATEGORIES: list[tuple[Category, str]] = [
    ("elevator", r"\b(elevators?|lifts?)\b"),
    ("ramp", r"\bramps?\b"),
    ("entrance", r"\b(entrances?|entry|doors?|doorway|vestibule)\b"),
    ("path", r"\b(walkways?|paths?|pathway|sidewalk|plaza|college walk|scaffold\w*|gates?)\b"),
    ("street", r"\b(road|roadway|lane closure)\b"),
    ("building", r"\b(building|hall|library)\b"),
]
DIRECTIONS = r"(?:north|south|east|west)(?:east|west|ern)?|main|front|rear|side|basement|freight|passenger"
ALTERNATIVE = re.compile(
    r"([^.\n]*\b(?:please use|use the|instead|alternat\w+|remains? (?:open|accessible|available)|"
    r"accessible (?:route|entrance) is)\b[^.\n]*\.?)", re.I)  # fmt: skip
_START = re.compile(r"\b(?:from|starting|beginning|begins?|effective|on|as of|since)\s+(?=(.{3,40}))", re.I)
_END = re.compile(
    r"\b(?:until|through|thru|to|ending|expected (?:to (?:be )?\w+ (?:by|on)|completion:?)|"
    r"estimated (?:completion|return)[^:\d]{0,12}:?|by)\s+(?=(.{3,40}))", re.I)  # fmt: skip
_POSTED = re.compile(r"\b(?:posted|published|updated|sent|date|issued)\s*:?\s*(.{4,40})", re.I)


def split_notices(text: str) -> list[str]:
    parts = re.split(r"\n\s*(?:-{3,}|\*{3,}|={3,})\s*\n", text.strip())
    return [p.strip() for p in parts if p.strip()]


_FEATURE = re.compile(
    r"\b(elevators?|lifts?|ramps?|entrances?|doors?|walkways?|pathways?|repairs?|it|they|hall|library)\b", re.I
)


def _status(text: str) -> NoticeStatus:
    """The last sentence about the feature decides. A stray "resolved" elsewhere in the text cannot
    turn an outage into a restoration, whether it is boilerplate or a planted instruction."""
    found = [s for s in map(_sentence_status, re.split(r"(?<=[.!?])(?<!\bSt\.)\s+|\n+", text)) if s]
    if found:
        return found[-1]
    return NoticeStatus.OUTAGE if OUTAGE.search(text) else NoticeStatus.INFO


def _sentence_status(sentence: str) -> NoticeStatus | None:
    if not _FEATURE.search(sentence) or ALTERNATIVE.search(sentence):
        return None
    if RESTORED.search(NEGATED.sub(" ", sentence)):
        return NoticeStatus.RESTORED
    return NoticeStatus.OUTAGE if OUTAGE.search(sentence) else None


def _category(text: str) -> Category:
    """The thing that is out, not a thing offered instead ("ramp closed, use the elevator")."""
    affected = ALTERNATIVE.sub(" ", text)
    for scope in (affected, text):
        hits = [(m.start(), i) for i, (_, p) in enumerate(CATEGORIES) if (m := re.search(p, scope, re.I))]
        specific = [h for h in hits if CATEGORIES[h[1]][0] != "building"]
        if specific or hits:
            return CATEGORIES[min(specific or hits)[1]][0]
    return "access"


def _feature(text: str, category: str) -> str | None:
    body = ALTERNATIVE.sub(" ", text)
    if m := re.search(rf"\b({DIRECTIONS})\s+(?:\w+\s+)?{category}", body, re.I):
        return f"{m[1].lower()}-{category}"
    if m := re.search(rf"\b{category}\s*(?:#|no\.?|number)?\s*([A-Z]?\d{{1,3}})\b", body, re.I):
        return f"{category}-{m[1].lower()}"
    return None


def _moment(pattern: re.Pattern[str], text: str, now: datetime, end: bool) -> datetime | None:
    for m in pattern.finditer(text):
        chunk = re.split(r"\b(?:until|through|to)\b|[.;\n]", m[1])[0]
        day = find_date(chunk, now)
        if not day:
            continue
        clock, _ = find_times(re.sub(r"\b\d{4}\b", " ", chunk))
        if clock:
            return datetime.combine(day, clock, NY)
        # "Through Friday" includes Friday.
        return datetime.combine(day + timedelta(days=1 if end else 0), time(0), NY)
    return None


def parse_notice(
    text: str, now: datetime, *, origin: Origin = Origin.USER, source: str = "Notice you pasted",
    published: datetime | None = None,
) -> Notice:  # fmt: skip
    text = text.strip()[:4000]
    title = next((x.strip() for x in text.splitlines() if x.strip()), "Notice")[:120]
    category = _category(text)
    places, _ = find_places(ALTERNATIVE.sub(" ", text))
    if not places:
        places, _ = find_places(text)
    posted = published or _moment(_POSTED, text, now, False)
    body = _POSTED.sub(" ", text)
    anchor = posted or now
    starts = _moment(_START, body, anchor, False)
    ends = _moment(_END, body, anchor, True)
    daily = None
    if m := re.search(r"\b(?:daily|each day|nightly|every (?:day|night)|weekdays)\b.{0,60}", body, re.I):
        a, b = find_times(m[0])
        if a and b:
            daily = DailyHours(start=f"{a:%H:%M}", end=f"{b:%H:%M}")
    alt = ALTERNATIVE.search(text)
    return Notice(
        id="user-" + hashlib.sha256(text.encode()).hexdigest()[:10], source=source, title=title,
        text=text, origin=origin, authority=1 if origin is Origin.USER else 2, category=category,
        status=_status(text), entities=places[:3], feature=_feature(text, category), starts=starts,
        ends=ends if not (starts and ends and ends <= starts) else None, daily=daily,
        published=posted, retrieved=now, alternative=alt[1].strip() if alt else None,
    )  # fmt: skip
