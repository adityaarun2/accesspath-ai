"""Tools the agent can call. Each declares the facts it needs and the fact it provides.

A tool reads and writes only the shared `State`. None of them sends anything: drafting and
monitoring return proposals that the interface asks the user to approve.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .clock import say, say_day
from .models import (
    Claim,
    DisruptionState,
    Impact,
    Notice,
    NoticeStatus,
    Origin,
    Phase,
    Request,
    RouteResult,  # fmt: skip
    Window,
)
from .notice_parser import parse_notice, split_notices
from .places import all_places, campus, place_name, reference
from .relevance import assess, closes_link
from .retrieval import Hit, Index
from .routing import GATES, dependents, feet, route
from .snapshot import Snapshot
from .temporal import resolve

Fact = tuple[Any, str]  # value, plain-language summary for the activity log


@dataclass
class State:
    request: Request
    snapshot: Snapshot
    index: Index
    library: dict[str, Notice]
    now: datetime
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def window(self) -> Window:
        return self.request.window or Window(start=self.now, end=self.now + timedelta(hours=3), assumed=True)

    @property
    def buildings(self) -> list[str]:
        return [p for p in self.request.places if p.startswith("building:")]

    @property
    def stations(self) -> list[str]:
        named = [*self.request.places, self.request.origin or ""]
        return [p for p in named if p.startswith("station:")]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    provides: str
    run: Callable[[State], Awaitable[Fact]]
    needs: tuple[str, ...] = ()
    applies: Callable[[State], bool] = lambda s: True


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, provides: str, needs: tuple[str, ...] = (),
         applies: Callable[[State], bool] = lambda s: True) -> Callable:  # fmt: skip
    def wrap(fn: Callable[[State], Awaitable[Fact]]) -> Callable[[State], Awaitable[Fact]]:
        REGISTRY[name] = Tool(name, description, provides, fn, needs, applies)
        return fn

    return wrap


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


@tool("get_building_information", "Mapped entrances and official access statements for a building.",
      "building", applies=lambda s: bool(s.buildings))  # fmt: skip
async def get_building_information(s: State) -> Fact:
    info = {}
    for b in s.buildings:
        docs = [n for n in s.library.values() if n.origin is Origin.CURATED and b in n.entities
                and n.published]  # fmt: skip
        info[b] = {"documents": docs, "entrances": all_places()[b].info.get("entrances", [])}
    total = sum(len(v["documents"]) for v in info.values())
    return info, f"Found {_count(total, 'official access statement')}"


@tool("read_pasted_notice", "Extract place, dates and status from a notice the user pasted.",
      "pasted", applies=lambda s: bool(s.request.pasted_notice))  # fmt: skip
async def read_pasted_notice(s: State) -> Fact:
    notices = [parse_notice(t, s.now) for t in split_notices(s.request.pasted_notice or "")[:5]]
    for n in notices:
        if not n.entities and len(s.request.places) == 1:
            n.entities = list(s.request.places)
        s.library[n.id] = n
    return notices, f"Read {_count(len(notices), 'pasted notice')}"


@tool("get_active_disruptions", "Every outage and restoration notice from all connected sources.",
      "notices", needs=("pasted",))  # fmt: skip
async def get_active_disruptions(s: State) -> Fact:
    found = [n for n in s.library.values() if n.status is not NoticeStatus.INFO]
    feeds = [x for x in s.snapshot.sources if x.status != "not_connected"]
    return found, f"Checked {_count(len(found), 'notice')} from {_count(len(feeds), 'source')}"


@tool("resolve_conflicting_notices", "Work out which notices are current, replaced, restored or in conflict "
      "for the time of the visit.", "states", needs=("notices",))  # fmt: skip
async def resolve_conflicting_notices(s: State) -> Fact:
    states = resolve(s.facts["notices"], s.window, s.now)
    live = sum(x.phase is Phase.ACTIVE for x in states)
    return states, f"{live} of {len(states)} apply at the time you gave"


@tool("get_elevator_status", "Whether a subway station is accessible and which elevators are out.",
      "stations", needs=("states",), applies=lambda s: bool(s.stations))  # fmt: skip
async def get_elevator_status(s: State) -> Fact:
    info = {}
    for sid in s.stations:
        st = all_places()[sid].info
        states = [x for x in s.facts["states"] if sid in s.library[x.notice_id].entities]
        info[sid] = {"station": st, "states": states,
                     "elevators": [k for k, e in reference()["elevators"].items()
                                   if e["complex"] == st["complex"]]}  # fmt: skip
        s.library[station_doc_id(sid)] = station_doc(sid, s.now)
    return info, f"Checked {', '.join(place_name(x) for x in s.stations)}"


@tool("find_accessible_stations", "Nearest subway stations listed as accessible, with current outages.",
      "transit", needs=("states",),
      applies=lambda s: s.request.prefs.step_free and ((bool(s.buildings) and not s.stations) or any(
          all_places()[x].info["ada"] == 0 for x in s.stations)))  # fmt: skip
async def find_accessible_stations(s: State) -> Fact:
    every = reference()["stations"]
    home = next((x for x in every if x["id"] in s.stations), min(every, key=lambda x: x["km"]))
    near = sorted(every, key=lambda x: (x["lat"] - home["lat"]) ** 2 + ((x["lon"] - home["lon"]) * 0.757) ** 2)
    options = [x for x in near if x["ada"] == 1][:3]
    for x in [home, *options]:
        s.library[station_doc_id(x["id"])] = station_doc(x["id"], s.now)
    out = {x["id"]: [st for st in s.facts["states"] if st.phase is Phase.ACTIVE
                     and x["id"] in s.library[st.notice_id].entities] for x in options}  # fmt: skip
    return {"home": home, "options": options, "outages": out}, f"Compared {_count(len(options), 'accessible station')}"


@tool("calculate_accessible_route", "Shortest step-free path on the campus map that avoids closed links.",
      "route", needs=("states", "building"), applies=lambda s: bool(s.buildings))  # fmt: skip
async def calculate_accessible_route(s: State) -> Fact:
    closed = {f for x in s.facts["states"] if x.phase in {Phase.ACTIVE, Phase.CONFLICTING, Phase.UNCONFIRMED}
              for f in closes_link(s.library[x.notice_id])}  # fmt: skip
    p = s.request.prefs
    opts: dict[str, Any] = {"step_free": p.step_free, "avoid_elevators": p.avoid_elevators, "max_metres": p.max_walk_m}
    origin = s.request.origin if s.request.origin in GATES else None
    out: dict[str, tuple[RouteResult, RouteResult]] = {}
    for b in s.buildings:
        starts = [origin] if origin else list(GATES)
        usual = route(b, starts[0], **opts)
        # Without a stated start, any gate will do; prefer the usual one when it works.
        now = min((route(b, g, closed=closed, **opts) for g in starts),
                  key=lambda r: (not r.found, r.origin != usual.origin, r.distance_m or 0))  # fmt: skip
        out[b] = usual, now
    ok = sum(now.found for _, now in out.values())
    return out, f"Found {_count(ok, 'mapped step-free route') if p.step_free else _count(ok, 'mapped route')}"


@tool("analyze_schedule_impact", "Decide which disruptions affect this plan.", "impact",
      needs=("states", "route", "stations"))  # fmt: skip
async def analyze_schedule_impact(s: State) -> Fact:
    uses = {f for usual, _ in s.facts.get("route", {}).values() for f in usual.uses}
    out: list[DisruptionState] = []
    for x in s.facts["states"]:
        n = s.library[x.notice_id]
        impact, why = assess(n, x, s.request, uses)
        here = bool(set(n.entities) & {*s.request.places, s.request.origin} or closes_link(n) & uses)
        pasted = n.origin is Origin.USER
        if impact is not Impact.IRRELEVANT or here or pasted:
            out.append(x.model_copy(update={"impact": impact, "reason": why}))
    hit = sum(x.impact in {Impact.DIRECT, Impact.POTENTIAL} for x in out)
    return out, f"{hit} may affect this plan"


@tool("find_alternative_access", "Documented alternatives for what is out of service.", "alternatives",
      needs=("impact", "route"))  # fmt: skip
async def find_alternative_access(s: State) -> Fact:
    out: list[Claim] = []
    for x in s.facts["impact"]:
        n = s.library[x.notice_id]
        if x.impact in {Impact.DIRECT, Impact.POTENTIAL} and n.alternative:
            text = n.alternative if len(n.alternative) < 420 else n.alternative[:417].rsplit(". ", 1)[0] + "."
            who = {Origin.LIVE: "The MTA suggests", Origin.USER: "The notice you pasted says"}.get(
                n.origin, "The notice says"
            )
            out.append(Claim(text=f"{who}: {text}", evidence=[n.id]))
    for b, (usual, now) in s.facts.get("route", {}).items():
        if usual.found and now.found and (usual.uses != now.uses or usual.origin != now.origin):
            out.append(Claim(text=f"Our map has another step-free path to {place_name(b)}, about "
                             f"{feet(now.distance_m or 0)} feet from {now.origin}.", evidence=now.evidence))  # fmt: skip
    return out, f"Found {_count(len(out), 'documented alternative')}"


@tool("retrieve_official_contacts", "Official offices that can confirm or fix an access problem.", "contacts")
async def retrieve_official_contacts(s: State) -> Fact:
    docs = [n for n in s.library.values() if (n.feature or "").startswith("contact-")]
    return docs, f"Found {_count(len(docs), 'official contact')}"


@tool("search_accessibility_documents", "Search all notices and official statements by meaning and keyword.",
      "documents", needs=("states",))  # fmt: skip
async def search_accessibility_documents(s: State) -> Fact:
    phases = {x.notice_id: x.phase for x in s.facts["states"]}
    hits: list[Hit] = s.index.search(s.request.text, 5, window=s.request.window, phases=phases)
    return [h.notice for h in hits], f"Read {_count(len(hits), 'matching document')}"


@tool("draft_accessibility_request", "Write a message the user can review and send themselves.", "draft",
      needs=("impact", "contacts"), applies=lambda s: bool(s.request.places))  # fmt: skip
async def draft_accessibility_request(s: State) -> Fact:
    place = place_name(s.request.places[0])
    when = say(s.window.start) if not s.window.assumed else say_day(s.window.start)
    issues = [s.library[x.notice_id].title.split("\n")[0].rstrip(".") for x in s.facts["impact"]
              if x.impact in {Impact.DIRECT, Impact.POTENTIAL}]  # fmt: skip
    lines = [f"Subject: Step-free access to {place}, {say_day(s.window.start)}", "", "Hello,", "",
             f"I plan to be at {place} on {when} and need step-free access."]  # fmt: skip
    if s.request.attendance:
        lines[-1] = (f"I am organizing an event for about {s.request.attendance} people at {place} on {when}. "
                     "Some guests may need step-free access.")  # fmt: skip
    if issues:
        lines += ["", "I have seen these reports:", *[f"- {i}" for i in dict.fromkeys(issues)]]
    lines += ["", "Could you please confirm:", "1. Which entrance is step-free at that time?",
              "2. Is every elevator on the way working?",
              "3. If something is out of service, what is the alternative, and who can help on the day?",
              "", "Thank you,", "[Your name]"]  # fmt: skip
    return "\n".join(lines), "Drafted a message. Nothing has been sent"


@tool("schedule_monitoring", "Propose saving this plan so it is checked again when notices change.", "monitoring",
      applies=lambda s: bool(s.request.places))  # fmt: skip
async def schedule_monitoring(s: State) -> Fact:
    return True, "Prepared this plan for monitoring, pending your approval"


@tool("assess_venue", "List buildings and links an event at this venue depends on.", "venue",
      needs=("route",), applies=lambda s: bool(s.buildings))  # fmt: skip
async def assess_venue(s: State) -> Fact:
    shared = {f: len(dependents(f)) for usual, _ in s.facts["route"].values() for f in usual.uses}
    return shared, f"{_count(len(shared), 'single point of failure')} on the way in"


def station_doc_id(sid: str) -> str:
    return "ny-" + sid.split(":")[1]


def station_doc(sid: str, now: datetime) -> Notice:
    st = all_places()[sid].info
    word = {0: "not listed as accessible", 1: "listed as accessible",
            2: "listed as accessible in one direction only"}[st["ada"]]  # fmt: skip
    return Notice(
        id=station_doc_id(sid), source="NY Open Data, MTA subway stations",
        url="https://data.ny.gov/Transportation/MTA-Subway-Stations/39hk-dx4f",
        title=f"{st['name']} ({'/'.join(st['lines'])})", origin=Origin.LIVE, authority=3, entities=[sid],
        text=f"{st['name']} station, serving {', '.join(st['lines'])}, is {word}.",
    )  # fmt: skip


def map_doc() -> Notice:
    return Notice(
        id="osm-campus", source="OpenStreetMap", url="https://www.openstreetmap.org/#map=17/40.8075/-73.9626",
        title="Campus paths and entrances", origin=Origin.LIVE, authority=1,
        text="Paths, stairs and entrances mapped by OpenStreetMap volunteers. Not checked by Columbia.",
        retrieved=datetime.fromisoformat(campus()["retrieved_at"]),
    )  # fmt: skip
