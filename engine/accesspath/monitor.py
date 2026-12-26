"""Saved plans: find the next occurrence, re-check it, and alert only when something is new."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from .agent import Agent
from .clock import NY, local, say
from .models import Impact, Phase, Preferences, Request, Window
from .places import all_places, place_name


class Plan(BaseModel):
    id: str
    label: str = Field("Visit", max_length=80)
    place: str
    start: datetime
    minutes: int = Field(60, ge=5, le=24 * 60)
    weekly: bool = False
    until: datetime | None = None
    prefs: Preferences = Field(default_factory=Preferences)
    paused: bool = False
    seen: list[str] = Field(default_factory=list)


class Alert(BaseModel):
    id: str
    plan_id: str
    kind: Literal["disruption", "update"]
    title: str
    detail: str
    created: datetime
    url: str = ""


def next_window(p: Plan, now: datetime) -> Window | None:
    """Next occurrence. Weekly plans keep their wall-clock time across daylight saving changes."""
    start, now = local(p.start), local(now)
    length = timedelta(minutes=p.minutes)
    if p.weekly and start + length < now:
        weeks = (now.date() - start.date()).days // 7
        for w in (weeks, weeks + 1):
            candidate = datetime.combine(start.date() + timedelta(weeks=w), start.time(), NY)
            if candidate + length >= now:
                start = candidate
                break
    if start + length < now or (p.until and start > local(p.until)):
        return None
    # Add in absolute time, then return to New York time, so an event across 2 AM keeps its length.
    end = local(datetime.fromtimestamp(start.timestamp() + length.total_seconds(), NY))
    return Window(start=start, end=end)


def to_request(p: Plan, window: Window) -> Request:
    return Request(text=p.label, intents=["visit"], places=[p.place], window=window, prefs=p.prefs, label="plan")


def _key(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]


async def check(p: Plan, agent: Agent, now: datetime) -> tuple[Plan, list[Alert]]:
    """Returns the plan with updated `seen` keys and any new alerts."""
    window = None if p.paused or p.place not in all_places() else next_window(p, now)
    if not window:
        return p, []
    answer = await agent.run(to_request(p, window), now)
    alerts: list[Alert] = []
    seen = set(p.seen)
    when = say(window.start, now)
    texts = {e: c.text for c in answer.happening for e in c.evidence}
    for d in answer.disruptions:
        n = agent.library.get(d.notice_id)
        if not n:
            continue
        reported = _key(p.id, window.start.date(), d.key, n.starts, n.ends)
        if d.impact in {Impact.DIRECT, Impact.POTENTIAL} and reported not in seen:
            alerts.append(Alert(id=reported, plan_id=p.id, kind="disruption", created=now, url=n.url,
                                title=f"{p.label} at {place_name(p.place)}, {when}",
                                detail=texts.get(n.id, n.title)))  # fmt: skip
        elif d.phase is Phase.RESOLVED and reported in seen:
            alerts.append(Alert(id=_key(reported, "resolved"), plan_id=p.id, kind="update", created=now,
                                title=f"Update for {p.label}, {when}", detail=texts.get(n.id, d.reason), url=n.url))  # fmt: skip
    for g in agent.snapshot.gone:
        n = g.notice
        key = f"{n.entities[0] if n.entities else 'unknown'}/{n.feature or n.category}"
        reported = _key(p.id, window.start.date(), key, n.starts, n.ends)
        if reported in seen:
            alerts.append(Alert(id=_key(reported, "gone"), plan_id=p.id, kind="update", created=now, url=n.url,
                                title=f"Update for {p.label}, {when}",
                                detail=f"{n.source} no longer lists: {n.title}. That often means it is fixed, but "
                                       "confirm before you rely on it."))  # fmt: skip
    alerts = [a for a in {a.id: a for a in alerts}.values() if a.id not in seen]
    kept = [*p.seen, *(a.id for a in alerts)][-200:]
    return p.model_copy(update={"seen": kept}), alerts
