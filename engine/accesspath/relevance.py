"""Does a disruption matter to this plan? Rules over resolved facts, not text similarity."""

from __future__ import annotations

from .models import DisruptionState, Impact, Notice, Origin, Phase, Request
from .places import all_places

PHYSICAL = {"elevator", "ramp", "entrance", "path", "building"}


def closes_link(n: Notice) -> set[str]:
    """Documented campus links a notice takes out. Any elevator notice at Dodge is assumed to mean
    the College Walk elevator: wrongly closing it costs a detour, wrongly keeping it strands people."""
    if n.category in {"elevator", "building"} and "building:dodge-hall" in n.entities:
        return {"dodge-elevator"}
    return set()


def assess(n: Notice, state: DisruptionState, req: Request, uses: set[str] | None = None) -> tuple[Impact, str]:
    """`uses` holds the documented links the planned route depends on."""
    if state.phase in {Phase.RESOLVED, Phase.EXPIRED}:
        return Impact.IRRELEVANT, state.reason
    if state.phase is Phase.UPCOMING:
        return Impact.IRRELEVANT, state.reason
    if not n.entities and n.origin is Origin.LIVE:
        return Impact.IRRELEVANT, "It is not next to any building we cover."
    if not n.entities:
        return Impact.INSUFFICIENT, "The notice does not name a place we recognise."
    targets = {*req.places, *([req.origin] if req.origin in all_places() else [])}
    if not targets:
        return Impact.INSUFFICIENT, "The plan does not name a place."
    on_route = closes_link(n) & (uses or set())
    if not targets & set(n.entities) and not on_route:
        return Impact.IRRELEVANT, "It is somewhere else."
    if n.category == "street":
        return Impact.POTENTIAL, "Street work next to your destination may affect the sidewalk."
    if state.phase in {Phase.UNCONFIRMED, Phase.CONFLICTING}:
        return Impact.POTENTIAL, state.reason
    if n.category not in PHYSICAL:
        return Impact.POTENTIAL, "It mentions your destination."
    if n.category == "building":
        return Impact.DIRECT, "The building itself is reported closed."
    if not req.prefs.step_free:
        return Impact.POTENTIAL, "Stairs may still be usable."
    if n.note and "covers the same path" in n.note:
        return Impact.POTENTIAL, "Another elevator covers the same path."
    if on_route:
        return Impact.DIRECT, "Your step-free route depends on it."
    return Impact.DIRECT, "It is at your destination, and you asked for step-free access."
