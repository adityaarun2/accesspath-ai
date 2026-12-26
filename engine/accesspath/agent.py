"""The agent: an explicit state machine over the tool registry.

    understand -> clarify? -> plan -> act (repeat until goals met) -> compose -> verify

Planning is goal-directed. A request is turned into goal facts, and the planner chains backwards
through what each tool needs. Tools whose inputs are ready run concurrently. No answer is tied to
a particular phrasing: a new tool becomes reachable as soon as a goal needs what it provides.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime

from .clock import local
from .compose import compose
from .llm import LLM, LLMError
from .models import AccessStatus, Action, Answer, Preferences, Request, ToolRecord
from .places import place_name
from .request_parser import parse_request
from .retrieval import Index
from .snapshot import Snapshot, curated
from .tools import REGISTRY, State, Tool, map_doc
from .verify import verify

TOOL_TIMEOUT_S = 8.0
MAX_ATTEMPTS = 2
MAX_ROUNDS = 8

GOALS: dict[str, list[str]] = {
    "visit": ["impact", "alternatives", "transit", "stations"],
    "route": ["route", "impact", "alternatives", "transit"],
    "alternative": ["alternatives", "contacts", "draft"],
    "contact": ["contacts", "draft"],
    "event": ["venue", "impact", "alternatives", "transit", "contacts", "draft"],
    "monitor": ["impact", "monitoring"],
    "question": ["documents", "contacts"],
}


def goals_for(req: Request) -> list[str]:
    goals = [g for i in req.intents for g in GOALS.get(i, [])]
    return list(dict.fromkeys(goals))


def plan(goals: list[str], state: State) -> list[Tool]:
    """Every tool needed to reach `goals`, dependencies first. Tools that do not apply are dropped."""
    providers = {t.provides: t for t in REGISTRY.values()}
    order: list[Tool] = []

    def visit(fact: str) -> None:
        t = providers[fact]
        if t in order or not t.applies(state):
            return
        for need in t.needs:
            visit(need)
        order.append(t)

    for g in goals:
        visit(g)
    return order


@dataclass
class Options:
    """Switches for ablation studies. Production uses the defaults."""

    verify: bool = True
    parallel: bool = True


class Agent:
    def __init__(self, snapshot: Snapshot, llm: LLM | None = None, options: Options | None = None) -> None:
        self.snapshot = snapshot
        self.llm = llm
        self.options = options or Options()
        base = [*curated(), map_doc(), *snapshot.notices]
        self.library = {n.id: n for n in base}
        self.index = Index([n for n in base if n.id != "osm-campus"])

    async def ask(
        self, text: str, now: datetime, prefs: Preferences | None = None, previous: Request | None = None
    ) -> Answer:
        now = local(now)
        activity: list[ToolRecord] = []
        req = await self._understand(text, now, prefs, activity)
        if previous:
            req = carry_over(req, previous)
        return await self.run(req, now, activity)

    async def _understand(
        self, text: str, now: datetime, prefs: Preferences | None, activity: list[ToolRecord]
    ) -> Request:
        if self.llm:
            started = time.perf_counter()
            try:
                req = await self.llm.parse(text, now, prefs)
                activity.append(ToolRecord(tool="understand_request", ok=True, summary="Read your request with a language model",
                                           ms=(time.perf_counter() - started) * 1000))  # fmt: skip
                return req
            except LLMError as exc:
                activity.append(ToolRecord(tool="understand_request", ok=False,
                                           summary=f"Language model unavailable ({exc}); used built-in rules"))  # fmt: skip
        return parse_request(text, now, prefs)

    async def run(self, req: Request, now: datetime, activity: list[ToolRecord] | None = None) -> Answer:
        activity = activity if activity is not None else []
        now = local(now)
        snapshot = self.snapshot.with_freshness(now)
        if question := clarify(req):
            question.request, question.activity = req, activity
            return question
        state = State(req, snapshot, self.index, dict(self.library), now)
        await self._act(state, activity)
        answer = compose(state)
        answer.request, answer.activity = req, activity
        fresh = all(s.status == "ok" for s in snapshot.sources if s.id == "mta" or s.id == "demo")
        if self.options.verify:
            before = len(answer.claims())
            answer = verify(answer, state.library, fresh)
            kept = len(answer.claims())
            activity.append(ToolRecord(tool="verify_recommendation", ok=True,
                                       summary=f"{kept} of {before} statements matched their sources"))  # fmt: skip
        else:
            cited = {e for c in answer.claims() for e in c.evidence}
            answer.sources = [n for i, n in state.library.items() if i in cited]
        return answer

    async def _act(self, state: State, activity: list[ToolRecord]) -> None:
        pending = plan(goals_for(state.request), state)
        coming = {t.provides for t in pending}
        for _ in range(MAX_ROUNDS):
            # A need that no planned tool will provide is optional context, not a blocker.
            ready = [t for t in pending if all(n in state.facts or n not in coming for n in t.needs)]
            if not ready:
                break
            if not self.options.parallel:
                ready = ready[:1]
            records = await asyncio.gather(*(self._call(t, state) for t in ready))
            activity += records
            for t, r in zip(ready, records, strict=True):
                pending.remove(t)
                if not r.ok:
                    # Whatever depended on this cannot run; compose() reports the gap.
                    pending = [p for p in pending if t.provides not in p.needs]

    @staticmethod
    async def _call(t: Tool, state: State) -> ToolRecord:
        started = time.perf_counter()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                value, summary = await asyncio.wait_for(t.run(state), TOOL_TIMEOUT_S)
                state.facts[t.provides] = value
                return ToolRecord(tool=t.name, ok=True, summary=summary, attempts=attempt,
                                  ms=round((time.perf_counter() - started) * 1000, 2))  # fmt: skip
            except Exception as exc:
                error = type(exc).__name__
        return ToolRecord(tool=t.name, ok=False, summary=f"This check failed ({error})", attempts=MAX_ATTEMPTS,
                          ms=round((time.perf_counter() - started) * 1000, 2))  # fmt: skip


def clarify(req: Request) -> Answer | None:
    """Ask one short question when the plan cannot be checked as stated."""
    if req.places or set(req.intents) == {"question"} or set(req.intents) == {"contact"}:
        return None
    ask = Action(kind="ask", label="Answer")
    if req.unsupported:
        name = req.unsupported[0].title()
        return Answer(status=AccessStatus.UNAVAILABLE, headline=f"We don't cover {name} yet.",
                      clarification="We cover 40 buildings on Columbia's Morningside campus and every New York "
                      "City subway station. Is there another place we can check?", actions=[ask])  # fmt: skip
    if req.pasted_notice:
        return Answer(status=AccessStatus.VERIFY, headline="Which building is this notice about?",
                      clarification="We couldn't find a building or station we know in the notice.", actions=[ask])  # fmt: skip
    return Answer(status=AccessStatus.VERIFY, headline="Where are you going?",
                  clarification="Tell us the building or subway station, and the day and time if you know it.",
                  actions=[ask])  # fmt: skip


def carry_over(req: Request, previous: Request) -> Request:
    """A follow-up keeps whatever it does not restate ("what about Friday?")."""
    if set(req.intents) == {"question"} and not req.places and not req.window:
        return req
    update: dict[str, object] = {}
    if not req.places:
        update["places"] = previous.places
        update["origin"] = req.origin or previous.origin
    if not req.window:
        update["window"] = previous.window
    if not req.pasted_notice and previous.pasted_notice and not req.places:
        update["pasted_notice"] = previous.pasted_notice
    if req.intents == ["question"]:
        update["intents"] = ["visit"]
    if req.label == "visit":
        update["label"] = previous.label
    update["prefs"] = previous.prefs.model_copy(update=req.prefs.model_dump(exclude_defaults=True))
    return req.model_copy(update=update)


def describe(req: Request) -> str:
    return " and ".join(place_name(p) for p in req.places) or "your plan"
