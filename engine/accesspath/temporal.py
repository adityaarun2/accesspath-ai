"""Temporal resolution: what is the status of each physical feature during a given window?

Rules, in order:
1. Notices are grouped by the feature they describe, never by the page they came from.
2. Order comes from publication time. Retrieval time is never used as a substitute: a page
   fetched today may have been written two years ago.
3. A restoration closes an outage only if it covers the same feature and was published after it.
4. A newer outage notice for a feature replaces older ones ("extended until Friday").
5. If sources disagree and publication order cannot settle it, the result is CONFLICTING.
6. An open-ended outage older than STALE_AFTER is UNCONFIRMED. It is neither active nor cleared.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta

from .clock import NY, local, say, say_day
from .models import DailyHours, DisruptionState, Notice, NoticeStatus, Origin, Phase, Window

STALE_AFTER = timedelta(days=21)
SAME_TIME = timedelta(hours=1)


def feature_key(n: Notice) -> str:
    place = n.entities[0] if n.entities else "unknown"
    return f"{place}/{n.feature or n.category}"


def _clock(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def overlaps(n: Notice, w: Window) -> bool:
    start, end = n.starts, n.ends
    if (start and local(start) >= w.end) or (end and local(end) <= w.start):
        return False
    return daily_overlap(n.daily, w) if n.daily else True


def daily_overlap(hours: DailyHours, w: Window) -> bool:
    a, b = _clock(hours.start), _clock(hours.end)
    day = local(w.start).date() - timedelta(days=1)
    while day <= local(w.end).date():
        s = datetime.combine(day, a, NY)
        e = datetime.combine(day if b > a else day + timedelta(days=1), b, NY)
        if s < w.end and e > w.start:
            return True
        day += timedelta(days=1)
    return False


def _covers(restored: Notice, outage: Notice) -> bool:
    if not set(restored.entities) & set(outage.entities):
        return False
    if restored.feature and outage.feature:
        return restored.feature == outage.feature
    # "Elevator service restored" with no elevator named: applies to a building's one unnamed
    # elevator, but is too vague to clear a specifically named one.
    return restored.category == outage.category and outage.feature is None


def resolve(notices: list[Notice], window: Window, now: datetime) -> list[DisruptionState]:
    outages: dict[str, list[Notice]] = defaultdict(list)
    restorations = [n for n in notices if n.status is NoticeStatus.RESTORED]
    for n in notices:
        if n.status is NoticeStatus.OUTAGE:
            outages[feature_key(n)].append(n)
    states = []
    for key, group in outages.items():
        states.extend(_resolve_feature(key, group, restorations, window, now))
    order = [Phase.ACTIVE, Phase.CONFLICTING, Phase.UNCONFIRMED, Phase.UPCOMING, Phase.EXPIRED,
             Phase.RESOLVED]  # fmt: skip
    return sorted(states, key=lambda s: (order.index(s.phase), s.key))


def _same_event(a: Notice, b: Notice) -> bool:
    """Two notices describe one disruption if their periods touch; otherwise both stand."""
    if a.starts and b.ends and a.starts > b.ends:
        return False
    return not (b.starts and a.ends and b.starts > a.ends)


def _resolve_feature(
    key: str, group: list[Notice], restorations: list[Notice], window: Window, now: datetime
) -> list[DisruptionState]:
    dated = sorted((n for n in group if n.published), key=lambda n: n.published or now)
    undated = [n for n in group if not n.published]
    current: list[Notice] = []
    replaced: dict[str, list[str]] = defaultdict(list)
    for n in dated:
        for old in [c for c in current if _same_event(n, c) and n.authority >= c.authority]:
            current.remove(old)
            replaced[n.id] += [old.id, *replaced.pop(old.id, [])]
        current.append(n)
    # Feeds without publication dates (the MTA's) list concurrent rows, so all of them stand.
    current += undated
    return [_state(key, n, replaced[n.id], restorations, window, now) for n in current]


def _state(
    key: str,
    n: Notice,
    replaced: list[str],
    restorations: list[Notice],
    window: Window,
    now: datetime,
) -> DisruptionState:
    evidence = [n.id]

    def out(phase: Phase, reason: str, extra: list[str] | None = None) -> DisruptionState:
        return DisruptionState(key=key, phase=phase, notice_id=n.id, reason=reason,
                               evidence=evidence + (extra or []), superseded=replaced)  # fmt: skip

    for r in sorted(
        (r for r in restorations if _covers(r, n)),
        key=lambda r: r.published.timestamp() if r.published else 0,
        reverse=True,
    ):
        if not r.published or not n.published:
            return out(Phase.CONFLICTING, "One notice reports an outage and another a "
                       "restoration, and they cannot be put in order.", [r.id])  # fmt: skip
        gap = r.published - n.published
        if gap >= SAME_TIME and r.authority >= n.authority:
            if n.starts and local(n.starts) > r.published:
                continue  # work scheduled for after the restoration still stands
            effective = r.starts or r.published
            if local(effective) < window.end:
                when = say_day(effective, now)
                return out(Phase.RESOLVED, f"Reported restored on {when}.", [r.id])
        elif abs(gap) < SAME_TIME or (r.authority < n.authority and gap > timedelta(0)):
            return out(Phase.CONFLICTING, "Sources disagree about whether this has been "
                       "restored.", [r.id])  # fmt: skip

    if n.ends and local(n.ends) <= window.start:
        return out(Phase.EXPIRED, f"Was due to end {say(n.ends, now)}, before this visit.")
    if n.starts and local(n.starts) >= window.end:
        return out(Phase.UPCOMING, f"Starts {say(n.starts, now)}, after this visit.")
    if n.daily and not daily_overlap(n.daily, window):
        return out(Phase.UPCOMING, "Applies only at other hours of the day.")
    if n.origin is Origin.USER and not n.published and not n.starts:
        return out(Phase.ACTIVE, "The notice you pasted has no date, so we assumed it is current.")
    reference = n.published or n.starts
    if not n.ends and reference and window.start - local(reference) > STALE_AFTER:
        return out(Phase.UNCONFIRMED, f"Reported {say_day(reference, now)} with no end date, and "
                   "no update since.")  # fmt: skip
    if not n.ends and not reference:
        return out(Phase.UNCONFIRMED, "The notice is undated.")
    return out(Phase.ACTIVE, "In effect during this visit.")
