"""Shared data types. Everything that crosses a module or network boundary is defined here."""

from __future__ import annotations

import hashlib
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Origin(StrEnum):
    LIVE = "live"  # fetched from an official feed
    CURATED = "curated"  # official statement transcribed by hand
    USER = "user"  # pasted by the user, unverified
    SYNTHETIC = "synthetic"  # demonstration or test data


class NoticeStatus(StrEnum):
    OUTAGE = "outage"
    RESTORED = "restored"
    INFO = "info"


class Phase(StrEnum):
    ACTIVE = "active"
    UPCOMING = "upcoming"
    RESOLVED = "resolved"
    EXPIRED = "expired"
    UNCONFIRMED = "unconfirmed"  # open-ended and old: may or may not still apply
    CONFLICTING = "conflicting"


class Impact(StrEnum):
    DIRECT = "directly_relevant"
    POTENTIAL = "potentially_relevant"
    IRRELEVANT = "irrelevant"
    INSUFFICIENT = "insufficient_information"


class AccessStatus(StrEnum):
    DOCUMENTED = "Documented access"
    DISRUPTION = "Reported disruption"
    ALTERNATIVE = "Alternative documented"
    VERIFY = "Verification needed"
    UNAVAILABLE = "Information unavailable"


class DailyHours(BaseModel):
    """A restriction that applies only between two local times each day, e.g. 22:00 to 06:00."""

    start: str
    end: str


Category = Literal["elevator", "escalator", "ramp", "entrance", "path", "street", "building", "access"]


class Notice(BaseModel):
    id: str
    source: str
    url: str = ""
    title: str
    text: str
    origin: Origin
    authority: int = Field(2, ge=0, le=3, description="3 operator feed, 2 official page, 0 user")
    category: Category = "access"
    status: NoticeStatus = NoticeStatus.INFO
    entities: list[str] = Field(default_factory=list)
    feature: str | None = None
    starts: datetime | None = None
    ends: datetime | None = None
    daily: DailyHours | None = None
    published: datetime | None = None
    retrieved: datetime | None = None
    first_seen: datetime | None = None
    alternative: str | None = None
    note: str | None = None

    @property
    def content_hash(self) -> str:
        """Identity of what the notice says, ignoring when it was fetched."""
        parts = (self.source, self.title, self.text, self.status, self.starts, self.ends)
        return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]


class SourceState(BaseModel):
    id: str
    name: str
    url: str
    status: Literal["ok", "stale", "failed", "not_connected"]
    retrieved: datetime | None = None
    detail: str | None = None


class Window(BaseModel):
    start: datetime
    end: datetime
    assumed: bool = False


class Preferences(BaseModel):
    step_free: bool = True
    avoid_elevators: bool = False
    max_walk_m: int | None = Field(default=None, ge=50, le=5000)
    fewer_transfers: bool = False


class Request(BaseModel):
    """What the user asked for, as structured data."""

    text: str
    intents: list[str] = Field(default_factory=list)
    places: list[str] = Field(default_factory=list)
    unsupported: list[str] = Field(default_factory=list)
    origin: str | None = None
    window: Window | None = None
    recurrence: Literal["weekly"] | None = None
    prefs: Preferences = Field(default_factory=Preferences)
    attendance: int | None = None
    label: str = "visit"
    pasted_notice: str | None = None


class DisruptionState(BaseModel):
    """The resolved status of one physical feature during one time window."""

    key: str
    phase: Phase
    notice_id: str
    evidence: list[str]
    superseded: list[str] = Field(default_factory=list)
    reason: str
    impact: Impact = Impact.INSUFFICIENT


class RouteResult(BaseModel):
    found: bool
    origin: str
    destination: str
    distance_m: float | None = None
    entrance: str | None = None
    entrance_confirmed: bool = False
    uses: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    line: list[tuple[float, float]] = Field(default_factory=list)
    reason: str = ""
    evidence: list[str] = Field(default_factory=list)


class Claim(BaseModel):
    text: str
    kind: Literal["fact", "recommendation", "limitation"] = "fact"
    evidence: list[str] = Field(default_factory=list)


class Action(BaseModel):
    kind: Literal["monitor", "contact", "draft", "link", "ask"]
    label: str
    value: str = ""


class ToolRecord(BaseModel):
    tool: str
    ok: bool
    summary: str
    ms: float = 0.0
    attempts: int = 1


class Answer(BaseModel):
    status: AccessStatus
    headline: str
    happening: list[Claim] = Field(default_factory=list)
    effect: list[Claim] = Field(default_factory=list)
    access: list[Claim] = Field(default_factory=list)
    options: list[Claim] = Field(default_factory=list)
    checklist: dict[str, list[Claim]] | None = None
    clarification: str | None = None
    draft: str | None = None
    route: RouteResult | None = None
    actions: list[Action] = Field(default_factory=list)
    sources: list[Notice] = Field(default_factory=list)
    disruptions: list[DisruptionState] = Field(default_factory=list)
    activity: list[ToolRecord] = Field(default_factory=list)
    checked: datetime | None = None
    request: Request | None = None
    withheld: list[str] = Field(default_factory=list)

    def claims(self) -> list[Claim]:
        extra = [c for group in (self.checklist or {}).values() for c in group]
        return [*self.happening, *self.effect, *self.options, *self.access, *extra]
