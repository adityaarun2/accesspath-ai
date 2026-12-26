"""Checks a drafted answer against its evidence before anyone sees it.

Runs without a language model, so generated wording cannot talk its way past it. Claims that fail
are withheld and listed in `Answer.withheld`; the status is lowered when evidence is weak.
"""

from __future__ import annotations

import re

from .clock import local, say, say_day, say_time
from .models import AccessStatus, Answer, Claim, Impact, Notice, Phase
from .places import all_places, find_places, normalise, place_name
from .relevance import closes_link
from .routing import feet

OVERCLAIM = re.compile(
    r"\b(guarantee\w*|definitely|certainly|fully accessible|completely accessible|100%|"
    r"no (?:problems|issues|barriers)|will be accessible|is accessible for you|\d+% (?:sure|confident))\b", re.I)  # fmt: skip
PRESENT_OUTAGE = re.compile(r"\b(is|are) (?:reported )?(?:out of service|closed|unavailable|out)\b", re.I)
_CODE = re.compile(r"\bEL\d+\b|\b\d[\d:.,-]*\b", re.I)


def _evidence_text(n: Notice) -> str:
    dates = [d for d in (n.starts, n.ends, n.published, n.retrieved) if d]
    said = " ".join(f"{say(d)} {say_day(d)} {say_time(d)} {local(d).year}" for d in dates)
    names = " ".join(place_name(e) for e in n.entities)
    return f"{n.title} {n.text} {n.alternative or ''} {n.note or ''} {n.feature or ''} {names} {said}"


def _shares_link(docs: list[Notice], claim: Claim) -> bool:
    """A claim about one building may rest on the shared elevator that serves it."""
    return any(closes_link(d) or d.feature == "dodge-elevator" for d in docs)


def _supported(claim: Claim, library: dict[str, Notice], context: str, asked: set[str]) -> str | None:
    """Return why a claim fails, or None."""
    if OVERCLAIM.search(claim.text):
        return "It promises more than any source can support."
    missing = [e for e in claim.evidence if e not in library]
    if missing:
        return f"It cites a source that does not exist ({missing[0]})."
    if claim.kind != "fact":
        return None
    if not claim.evidence:
        return "It has no source."
    docs = [library[e] for e in claim.evidence]
    text = " ".join(_evidence_text(d) for d in docs)
    known = set(_CODE.findall(f"{text} {context}".upper()))
    loose = [c for c in _CODE.findall(claim.text.upper()) if c.rstrip(".,:-") not in
             {k.rstrip(".,:-") for k in known}]  # fmt: skip
    if loose:
        return f"“{loose[0]}” does not appear in the cited source."
    named = {p for p in find_places(claim.text)[0] if p.startswith("building:") or place_name(p) in claim.text}
    cited = {e for d in docs for e in d.entities}
    if named and all(d.entities for d in docs) and not named & cited and not _shares_link(docs, claim):
        return "The cited source is about somewhere else."
    backed = {e for d in docs for e in d.entities} | asked
    names = {all_places()[p].name for p in backed if p in all_places()}
    stray = [p for p in named - backed if all_places()[p].name not in names
             and normalise(all_places()[p].name) not in normalise(text)]  # fmt: skip
    return f"The cited source does not mention {place_name(stray[0])}." if stray else None


def verify(answer: Answer, library: dict[str, Notice], fresh: bool) -> Answer:
    req = answer.request
    asked = set(req.places) | ({req.origin} if req and req.origin else set()) if req else set()
    context = req.text if req else ""
    if req and req.window:
        context += f" {say(req.window.start)} {say(req.window.end)}"
    if answer.route:
        context += f" {feet(answer.route.distance_m or 0)} {answer.route.origin}"
    phase = {e: d.phase for d in answer.disruptions for e in d.evidence}

    def keep(claims: list[Claim]) -> list[Claim]:
        out = []
        for c in claims:
            why = _supported(c, library, context, asked)
            if (
                not why
                and PRESENT_OUTAGE.search(c.text)
                and any(phase.get(e) in {Phase.RESOLVED, Phase.EXPIRED} for e in c.evidence)
            ):
                why = "It describes a past disruption as current."
            if why:
                answer.withheld.append(f"{c.text} [{why}]")
            else:
                out.append(c)
        return out

    answer.happening = keep(answer.happening)
    answer.effect = keep(answer.effect)
    answer.access = keep(answer.access)
    answer.options = keep(answer.options)
    if answer.checklist:
        answer.checklist = {k: keep(v) for k, v in answer.checklist.items()}
    if OVERCLAIM.search(answer.headline):
        answer.withheld.append(answer.headline)
        answer.headline = "Please confirm access before you go."
        answer.status = AccessStatus.VERIFY

    closed = {f for d in answer.disruptions if d.phase in {Phase.ACTIVE, Phase.CONFLICTING,
              Phase.UNCONFIRMED} and d.notice_id in library for f in closes_link(library[d.notice_id])}  # fmt: skip
    if answer.route and answer.route.found and closed & set(answer.route.uses):
        answer.withheld.append("Route through a disrupted elevator")
        answer.route = None
    weak = [d for d in answer.disruptions if d.impact in {Impact.DIRECT, Impact.POTENTIAL}]
    if answer.status is AccessStatus.DOCUMENTED and (weak or not fresh or answer.withheld):
        answer.status = AccessStatus.VERIFY
    order = [e for c in answer.claims() for e in c.evidence]
    answer.sources = [library[i] for i in dict.fromkeys(order) if i in library]
    return answer
