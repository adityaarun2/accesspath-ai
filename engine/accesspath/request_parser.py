"""Natural language to a validated Request. Deterministic; an LLM parser can replace it (llm.py)."""

from __future__ import annotations

import re
from datetime import datetime

from .clock import find_window
from .models import Preferences, Request
from .places import all_places, find_places, normalise
from .routing import GATES

INTENTS: list[tuple[str, str]] = [
    ("event", r"\b(organi[sz]\w+|host(?:ing)?|venue|checklist|attendees|guests|conference|"
              r"event for \d+|planning an? (?:event|talk|reception|panel))\b"),
    ("monitor", r"\b(monitor|notify|alert me|let me know if|keep (?:an eye|watch)|track|watch)\b"),
    ("contact", r"\b(contact|call|phone|email|report (?:an?|the)|who (?:do|can|should) i|help me (?:reach|ask))\b"),
    ("alternative", r"\b(alternat\w+|another (?:way|route|entrance|elevator)|instead|other (?:way|entrance)|"
                    r"(?:elevator|ramp|entrance) is (?:out|down|closed|unavailable|broken|not working))\b"),
    ("route", r"\b(route|how (?:do|can) i get|get (?:to|from|into)|directions|path to|way (?:to|into)|entrance)\b"),
]  # fmt: skip
VISIT = re.compile(r"\b(class|exam|lecture|seminar|meeting|appointment|event|visit\w*|going|attend\w*|"
                   r"heading|arriv\w*|be (?:at|in)|check|anything|affect\w*|disruption\w*|accessib\w*|"
                   r"step.?free|outage\w*|elevator\w*|working|closed|open)\b", re.I)  # fmt: skip
LABELS = ["class", "exam", "lecture", "seminar", "meeting", "appointment", "event", "concert"]
PASTED = re.compile(r"\b(?:notice|email|announcement|alert|message)\b[^:\n]{0,60}:\s*(.{25,})", re.I | re.S)
PASTED_LEAD = re.compile(r"\b(?:notice|email|announcement|alert|message)\b")
_ORIGIN = re.compile(r"\b(?:from|coming from|starting (?:at|from))\s+(.{3,60})", re.I)


def parse_request(text: str, now: datetime, prefs: Preferences | None = None) -> Request:
    text = text.strip()[:4000]
    pasted = PASTED.search(text)
    question = text[: pasted.start(1)] if pasted else text
    places, unsupported = find_places(question)
    if pasted and not places:
        places, unsupported = find_places(pasted[1])
    origin, places = _origin(question, places)
    # "I got this email about Kent Hall:" introduces a notice; it does not ask us to email anyone.
    t = PASTED_LEAD.sub(" ", question.lower()) if pasted else question.lower()
    intents = [name for name, pattern in INTENTS if re.search(pattern, t)]
    if pasted:
        intents = list(dict.fromkeys(["visit", *intents]))
    elif not intents or (VISIT.search(t) and not set(intents) & {"event", "contact"}):
        intents.append("visit")
    if not places and not unsupported and not VISIT.search(t) and intents == ["visit"]:
        intents = ["question"]
    weekly = bool(re.search(r"\b(every|weekly|each)\b", t) or
                  re.search(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\s+class(?:es)", t))  # fmt: skip
    m = re.search(r"\b(\d{2,5})\s+(?:\w+\s+)?(?:people|students|guests|attendees|participants)\b", t)
    return Request(
        text=question.strip(), intents=intents, places=places, unsupported=unsupported, origin=origin,
        window=find_window(question, now), recurrence="weekly" if weekly else None,
        prefs=_prefs(t, prefs or Preferences()), attendance=int(m[1]) if m else None,
        label=next((x for x in LABELS if re.search(rf"\b{x}(?:s|es)?\b", t)), "visit"),
        pasted_notice=pasted[1].strip() if pasted else None,
    )  # fmt: skip


def _origin(text: str, places: list[str]) -> tuple[str | None, list[str]]:
    for m in _ORIGIN.finditer(text):
        chunk = normalise(m[1])
        for gate in GATES:
            street, avenue = normalise(gate).replace(" st and ", "|").split("|")
            if re.search(rf"\b{street}\b", chunk) and avenue.split()[0] in chunk:
                return gate, places
        first, _ = find_places(re.split(r"\b(?:to|on|at \d)\b", m[1])[0])
        if first and len(places) > 1 and first[0] in places:
            return first[0], [p for p in places if p != first[0]]
    # A station plus a building means travelling from one to the other.
    stations = [p for p in places if all_places()[p].kind == "station"]
    buildings = [p for p in places if p not in stations]
    return (stations[0], buildings) if stations and buildings else (None, places)


def _prefs(t: str, base: Preferences) -> Preferences:
    found: dict[str, object] = {}
    if re.search(r"\b(wheelchair|step.?free|no (?:stairs|steps)|can.?t (?:do|use|climb|manage) (?:the )?stairs|"
                 r"crutches|walker|scooter|avoid (?:the )?stairs|mobility)\b", t):  # fmt: skip
        found["step_free"] = True
    if re.search(
        r"\b(?:stairs|steps) (?:are|is) (?:fine|ok|okay|no problem)|\b(?:can|happy to) (?:use|take|climb|do) (?:the )?(?:stairs|steps)",
        t,
    ):
        found["step_free"] = False
    if re.search(r"\b(avoid|without|no) (?:the |any |using )*(?:elevators?|lifts?)\b", t):
        found["avoid_elevators"] = True
    if m := re.search(r"\b(?:max(?:imum)?|at most|no more than|under|up to|only walk|within)\s+(?:of\s+)?"
                      r"(\d+(?:\.\d+)?)\s*(m|meters?|metres?|feet|ft|blocks?|miles?|mi)\b", t):  # fmt: skip
        unit = m[2]
        scale = 0.305 if unit in {"feet", "ft"} else 80 if unit.startswith("block") else (
            1609 if unit.startswith("mi") else 1)  # fmt: skip
        found["max_walk_m"] = max(50, min(5000, round(float(m[1]) * scale)))
    if re.search(r"\bfewer transfers|no transfers|avoid (?:changing|transfer)", t):
        found["fewer_transfers"] = True
    return base.model_copy(update=found)
