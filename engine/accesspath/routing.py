"""Step-free routing over the campus graph.

Edges come from OpenStreetMap plus links that an official source documents (DOCUMENTED_LINKS).
The router only traverses edges that exist in that data; nothing here can add a path at run time.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .models import RouteResult
from .places import all_places, campus

GATES = {
    "116th Street and Broadway": (40.80775, -73.96405),
    "116th Street and Amsterdam Avenue": (40.80645, -73.96095),
    "115th Street and Broadway": (40.80705, -73.96455),
    "120th Street and Broadway": (40.8103, -73.9622),
}
DEFAULT_ORIGIN = "116th Street and Broadway"
STEPPED = {"steps"}
CLOSED = {"blocked"}


@dataclass(frozen=True)
class Link:
    """A connection OSM lacks. Its position is approximate; its existence is documented."""

    feature: str
    label: str
    evidence: str
    low: tuple[float, float]
    metres: float


DOCUMENTED_LINKS = [
    Link("dodge-elevator", "the Dodge elevator on College Walk", "cu-map-dodge-elevator",
         (40.80781, -73.96318), 30.0),
]  # fmt: skip


@dataclass(frozen=True)
class Edge:
    to: int
    metres: float
    kind: str
    name: str
    feature: str | None = None


class CampusGraph:
    def __init__(self) -> None:
        data = campus()
        self.pos = {int(k): (v[0], v[1]) for k, v in data["nodes"].items()}
        self.adj: dict[int, list[Edge]] = defaultdict(list)
        for a, b, metres, kind, name in data["edges"]:
            self._join(a, b, metres, kind, name)
        for link in DOCUMENTED_LINKS:
            low, high = self._link_ends(link)
            self._join(low, high, link.metres, "elevator", link.label, link.feature)

    def _join(self, a: int, b: int, m: float, kind: str, name: str, feat: str | None = None) -> None:
        self.adj[a].append(Edge(b, m, kind, name, feat))
        self.adj[b].append(Edge(a, m, kind, name, feat))

    def _link_ends(self, link: Link) -> tuple[int, int]:
        """Attach each end to the nearest node on its own level."""
        street = self.reachable(self.nearest(GATES[DEFAULT_ORIGIN]), STEPPED | CLOSED)
        low = min(street, key=lambda n: self._metres(self.pos[n], link.low))
        upper = [n for n in self.pos if n not in street
                 and any(e.kind not in STEPPED | CLOSED for e in self.adj[n])]  # fmt: skip
        # Skip isolated fragments: the top must open onto a sizeable step-free area.
        for n in sorted(upper, key=lambda n: self._metres(self.pos[n], self.pos[low])):
            if len(self.reachable(n, STEPPED | CLOSED)) > 50:
                return low, n
        raise ValueError(f"no upper level near {link.feature}")

    @staticmethod
    def _metres(a: tuple[float, float], b: tuple[float, float]) -> float:
        dx = (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
        return math.hypot((a[0] - b[0]) * 111_320, dx)

    @lru_cache(maxsize=32)  # noqa: B019 - one long-lived graph, a handful of gates
    def nearest(self, p: tuple[float, float]) -> int:
        return min(self.pos, key=lambda n: self._metres(self.pos[n], p))

    def reachable(self, start: int, avoid: set[str]) -> set[int]:
        seen, stack = {start}, [start]
        while stack:
            for e in self.adj[stack.pop()]:
                if e.kind not in avoid and e.to not in seen:
                    seen.add(e.to)
                    stack.append(e.to)
        return seen

    def shortest(
        self, start: int, goals: set[int], avoid: set[str], closed: set[str], limit: float
    ) -> tuple[float, list[int]] | None:
        """A* with a straight-line lower bound. Kinds in `avoid` and features in `closed` are cut."""
        targets = [self.pos[g] for g in goals]
        # The elevator link's nominal length can undercut geometry, so shrink the bound slightly.
        bound = {n: 0.0 for n in goals}

        def h(n: int) -> float:
            if n not in bound:
                bound[n] = max(0.0, min(self._metres(self.pos[n], t) for t in targets) - 40)
            return bound[n]

        best = {start: 0.0}
        prev: dict[int, int] = {}
        queue = [(h(start), start)]
        done: set[int] = set()
        while queue:
            _, n = heapq.heappop(queue)
            if n in done:
                continue
            done.add(n)
            if n in goals:
                path = [n]
                while path[-1] != start:
                    path.append(prev[path[-1]])
                return best[n], path[::-1]
            for e in self.adj[n]:
                if e.kind in avoid or (e.feature and e.feature in closed):
                    continue
                d = best[n] + e.metres
                if d <= limit and d < best.get(e.to, math.inf):
                    best[e.to], prev[e.to] = d, n
                    heapq.heappush(queue, (d + h(e.to), e.to))
        return None

    def edge(self, a: int, b: int) -> Edge:
        return min((e for e in self.adj[a] if e.to == b), key=lambda e: e.metres)


@lru_cache(maxsize=1)
def graph() -> CampusGraph:
    return CampusGraph()


def route(
    building: str,
    origin: str = DEFAULT_ORIGIN,
    *,
    step_free: bool = True,
    avoid_elevators: bool = False,
    closed: set[str] | None = None,
    max_metres: float | None = None,
) -> RouteResult:
    place = all_places()[building]
    origin = origin if origin in GATES else DEFAULT_ORIGIN
    fail = RouteResult(found=False, origin=origin, destination=place.name)
    doors = [e for e in place.info.get("entrances", [])
             if not (step_free and (e["wheelchair"] == "no" or e["kind"] in {"staircase", "service"}))
             ]  # fmt: skip
    if not doors:
        fail.reason = "No usable entrance is mapped for this building."
        return fail
    g = graph()
    avoid = set(CLOSED)
    if step_free:
        avoid |= STEPPED
    if avoid_elevators:
        avoid |= {"elevator"}
    hit = g.shortest(g.nearest(GATES[origin]), {d["node"] for d in doors}, avoid, closed or set(),
                     max_metres or math.inf)  # fmt: skip
    if not hit:
        fail.reason = ("No step-free path to this building is mapped from there"
                       f"{' within your walking limit' if max_metres else ''}.")  # fmt: skip
        return fail
    _, path = hit
    edges = [g.edge(a, b) for a, b in itertools.pairwise(path)]
    features = [e.feature for e in edges if e.feature]
    # The elevator link's length is a routing cost, not a distance anyone walks.
    walked = sum(e.metres for e in edges if not e.feature)
    door = next(d for d in doors if d["node"] == path[-1])
    return RouteResult(
        found=True, origin=origin, destination=place.name, distance_m=walked,
        entrance=_door_name(door), uses=features, steps=_describe(origin, place.name, _door_name(door), edges),
        entrance_confirmed=door["wheelchair"] in {"yes", "designated"},
        line=[g.pos[n] for n in path],
        evidence=["osm-campus", *(k.evidence for k in DOCUMENTED_LINKS if k.feature in features)],
    )  # fmt: skip


def feet(metres: float) -> int:
    """Rounded for reading: the map is not precise enough for more."""
    return max(50, round(metres * 3.281 / 50) * 50)


def _door_name(door: dict) -> str:
    if door["wheelchair"] in {"yes", "designated"}:
        return "an entrance marked wheelchair accessible"
    return "the main entrance" if door["kind"] == "main" else "a mapped entrance"


def _describe(origin: str, name: str, door: str, edges: list[Edge]) -> list[str]:
    """Legs between landmarks. The data does not support turn-by-turn directions."""

    def leg(metres: float, to: str) -> str:
        return f"Go about {feet(metres)} feet to {to}."

    out, run = [f"Start at {origin}."], 0.0
    for e in edges:
        if e.feature:
            out += [leg(run, e.name), "Take the elevator to upper campus."]
            run = 0.0
        else:
            run += e.metres
    return [*out, leg(run, f"{door} of {name}")]


def dependents(feature: str) -> list[str]:
    """Buildings that lose their only mapped step-free route when `feature` is out."""
    lost = []
    for pid, p in all_places().items():
        if p.kind != "building":
            continue
        if route(pid).found and not any(route(pid, o, closed={feature}).found for o in GATES):
            lost.append(pid)
    return lost
