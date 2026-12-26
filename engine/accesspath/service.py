"""JSON-in, JSON-out facade. The server and the in-browser worker both call exactly this."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from .agent import Agent
from .calendar_import import read_events
from .clock import NY
from .llm import LLM
from .models import Preferences, Request
from .monitor import Plan, check
from .places import all_places, campus
from .snapshot import FEEDS, Snapshot, build, demo


class Service:
    def __init__(self, llm: LLM | None = None) -> None:
        self.llm = llm
        self.live: Agent | None = None
        self.demo_agent: Agent | None = None

    @staticmethod
    def feeds() -> dict[str, str]:
        return {sid: url for sid, (_, url, _, _) in FEEDS.items()}

    def load(self, snapshot: Snapshot) -> None:
        self.live = Agent(snapshot, self.llm)

    def refresh(self, raw: dict[str, Any], previous: Snapshot | None = None) -> Snapshot:
        snap = build(raw, datetime.now(NY), previous or (self.live.snapshot if self.live else None))
        self.load(snap)
        return snap

    def agent(self, use_demo: bool) -> Agent:
        if use_demo:
            self.demo_agent = self.demo_agent or Agent(demo(datetime.now(NY)), self.llm)
            return self.demo_agent
        if not self.live:
            raise RuntimeError("No data has been loaded yet")
        return self.live

    async def ask(self, text: str, prefs: dict[str, Any] | None = None, previous: dict[str, Any] | None = None,
                  use_demo: bool = False) -> dict[str, Any]:  # fmt: skip
        answer = await self.agent(use_demo).ask(
            text, datetime.now(NY), Preferences.model_validate(prefs or {}),
            Request.model_validate(previous) if previous else None)  # fmt: skip
        return answer.model_dump(mode="json")

    async def check_plans(self, plans: list[dict[str, Any]]) -> dict[str, Any]:
        agent, now = self.agent(False), datetime.now(NY)
        out, alerts = [], []
        for raw in plans:
            p, new = await check(Plan.model_validate(raw), agent, now)
            out.append(p.model_dump(mode="json"))
            alerts += [a.model_dump(mode="json") for a in new]
        return {"plans": out, "alerts": alerts}

    @staticmethod
    def read_calendar(ics: str) -> list[dict[str, Any]]:
        return [e.model_dump(mode="json") for e in read_events(ics, datetime.now(NY))]

    @staticmethod
    def places() -> dict[str, Any]:
        """Reference data for the interface: names for menus and outlines for the map."""
        return {
            "places": [{"id": p.id, "name": p.name if p.kind == "building" else f"{p.name} ({'/'.join(p.info['lines'])})",
                        "kind": p.kind} for p in all_places().values()],
            "outlines": [{"name": b["name"], "outline": b["outline"]} for b in campus()["buildings"]],
        }  # fmt: skip

    def sources(self) -> list[dict[str, Any]]:
        snap = self.agent(False).snapshot.with_freshness(datetime.now(NY))
        return [s.model_dump(mode="json") for s in snap.sources]


# --- entry points for the Pyodide worker, which passes strings across the language boundary ---
_service = Service()


def browser_load(raw: str, previous: str) -> str:
    prev = Snapshot.model_validate_json(previous) if previous else None
    _service.refresh(json.loads(raw), prev)
    return json.dumps(_service.sources())


async def browser_call(method: str, payload: str) -> str:
    args = json.loads(payload)
    if method == "ask":
        result: Any = await _service.ask(**args)
    elif method == "check_plans":
        result = await _service.check_plans(**args)
    elif method in {"read_calendar", "places"}:
        result = getattr(_service, method)(**args)
    else:
        raise ValueError(f"unknown method {method}")
    return json.dumps(result)


def browser_feeds() -> str:
    return json.dumps(Service.feeds())
