"""One consistent view of every source at a moment in time, with provenance and version history."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from .clock import local
from .ingestion import streets, transit
from .models import Notice, Origin, SourceState
from .places import DATA, reference

STALE_AFTER = timedelta(hours=3)
KEEP_GONE = timedelta(days=30)

FEEDS: dict[str, tuple[str, str, str, Callable[[list[dict[str, Any]], datetime], list[Notice]]]] = {
    "mta": ("MTA elevator status", transit.ENE_URL, transit.STATUS_PAGE,
            lambda rows, at: transit.parse_outages(rows, reference(), at)),
    "streets": ("NYC street closures", streets.URL, streets.PAGE, streets.parse_closures),
}  # fmt: skip
COLUMBIA = SourceState(
    id="columbia", name="Columbia accessibility alerts",
    url="https://operations.cufo.columbia.edu/accessibility-alerts", status="not_connected",
    detail="Columbia's site does not allow automated checks. Open the page to see current alerts.",
)  # fmt: skip


class Gone(BaseModel):
    """A notice its source stopped listing. That is not proof the feature works again."""

    notice: Notice
    last_seen: datetime


class Snapshot(BaseModel):
    generated: datetime
    sources: list[SourceState]
    notices: list[Notice]
    gone: list[Gone] = Field(default_factory=list)
    demo: bool = False

    def source(self, sid: str) -> SourceState:
        return next(s for s in self.sources if s.id == sid)

    def with_freshness(self, now: datetime) -> Snapshot:
        """Downgrade sources that have not been read recently."""
        states = [s.model_copy(update={"status": "stale"})
                  if s.status == "ok" and s.retrieved and now - s.retrieved > STALE_AFTER else s
                  for s in self.sources]  # fmt: skip
        return self.model_copy(update={"sources": states})


def curated() -> list[Notice]:
    raw = json.loads((DATA / "curated.json").read_text())
    return [Notice(**{**raw["defaults"], **n}) for n in raw["notices"]]


def build(raw: dict[str, Any], now: datetime, previous: Snapshot | None = None) -> Snapshot:
    """Merge raw payloads (None = fetch failed) with the previous snapshot."""
    now = local(now)
    old = {n.id: n for n in previous.notices} if previous else {}
    notices: list[Notice] = []
    sources: list[SourceState] = []
    refreshed: set[str] = set()
    for sid, (name, _, page, parse) in FEEDS.items():
        rows, error = raw.get(sid), None
        try:
            # Both feeds always list something, so an empty reply is a fault, not good news.
            if not isinstance(rows, list) or not rows:
                raise ValueError("no data returned")
            fresh = parse(rows, now)
        except (ValueError, KeyError, TypeError) as exc:
            error = f"{type(exc).__name__}: {exc}"
        if error is None:
            refreshed.add(name)
            for n in fresh:
                before = old.get(n.id)
                n.first_seen = before.first_seen if before else now
            notices += fresh
            sources.append(SourceState(id=sid, name=name, url=page, status="ok", retrieved=now))
            continue
        last = previous.source(sid).retrieved if previous else None
        notices += [n for n in old.values() if n.source == name]
        sources.append(SourceState(id=sid, name=name, url=page, status="stale" if last else "failed",
                                   retrieved=last, detail="The latest check failed."))  # fmt: skip
    current = {n.id for n in notices}
    gone = [g for g in (previous.gone if previous else [])
            if g.notice.id not in current and now - g.last_seen < KEEP_GONE]  # fmt: skip
    known = {g.notice.id for g in gone}
    for n in old.values():
        if n.id not in current | known and n.source in refreshed and n.origin is Origin.LIVE:
            gone.append(Gone(notice=n, last_seen=n.retrieved or now))
    return Snapshot(generated=now, sources=[*sources, COLUMBIA], notices=notices, gone=gone)


def demo(now: datetime) -> Snapshot:
    """Invented notices with dates relative to today. Every record is marked synthetic."""
    from .notice_parser import parse_notice

    raw = json.loads((DATA / "demo.json").read_text())
    now = local(now)
    out = []
    for i, d in enumerate(raw["notices"]):
        at = {k: now + timedelta(days=v) for k, v in d["days"].items()}
        n = parse_notice(d["text"], now, origin=Origin.SYNTHETIC, source="Demonstration notice (invented)",
                         published=at["published"])  # fmt: skip
        n.id, n.authority = f"demo-{i}", 2
        n.starts, n.ends = at.get("starts", n.starts), at.get("ends")
        out.append(n)
    src = SourceState(id="demo", name="Demonstration notices (invented)", url="", status="ok", retrieved=now)
    return Snapshot(generated=now, sources=[src], notices=out, demo=True)
