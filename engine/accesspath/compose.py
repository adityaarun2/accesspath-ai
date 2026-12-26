"""Turns gathered facts into a plain-language answer. Every factual sentence carries its evidence."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from .clock import local, say, say_day, say_time
from .models import (
    AccessStatus,
    Action,
    Answer,
    Claim,
    DisruptionState,
    Impact,
    Notice,
    Origin,
    Phase,  # fmt: skip
)
from .places import place_name
from .routing import feet
from .tools import State, station_doc_id


def fact(text: str, *evidence: str) -> Claim:
    return Claim(text=text, evidence=[e for e in evidence if e])


def advice(text: str, *evidence: str) -> Claim:
    return Claim(text=text, kind="recommendation", evidence=list(evidence))


def limit(text: str, *evidence: str) -> Claim:
    return Claim(text=text, kind="limitation", evidence=list(evidence))


def _thing(n: Notice) -> str:
    """ "elevator EL142 at 125 St" / "the north entrance at Philosophy Hall"."""
    where = place_name(n.entities[0]) if n.entities else "an unnamed location"
    if n.origin is Origin.LIVE and n.category == "elevator":
        return f"elevator {n.feature} at {where}"
    if n.category == "building":
        return where
    feature = (n.feature or n.category).replace("-", " ")
    if n.feature == "dodge-elevator" or ("building:dodge-hall" in n.entities and n.category == "elevator"):
        return "the Dodge Hall elevator"
    return f"the {feature} at {where}"


def _period(n: Notice, s: State) -> str:
    whole_days = n.ends and local(n.ends).time() == time(0) and (not n.starts or local(n.starts).time() == time(0))
    if n.ends and whole_days:
        last = say_day(n.ends - timedelta(days=1), s.now)  # stored as the first moment after the last day
        return f" from {say_day(n.starts, s.now)} through {last}" if n.starts else f" through {last}"
    if n.starts and n.ends:
        if n.starts.date() == n.ends.date():
            return f" on {say_day(n.starts, s.now)}, {say_time(n.starts)} to {say_time(n.ends)}"
        return f" from {say(n.starts, s.now)} to {say(n.ends, s.now)}"
    if n.ends:
        return f" until {say(n.ends, s.now)}"
    if n.starts:
        return f" since {say_day(n.starts, s.now)}, with no end date given"
    return ", in a notice with no date"


def _upper(text: str) -> str:
    return text[0].upper() + text[1:]


def describe_state(x: DisruptionState, s: State) -> Claim:
    n = s.library[x.notice_id]
    thing = _thing(n)
    if x.phase is Phase.RESOLVED:
        return fact(f"{_upper(thing)} had an outage, since reported restored.", *x.evidence)
    if n.category == "street" and x.phase is Phase.EXPIRED:
        return fact(
            f"Street work on {n.title.removeprefix('Street work on ')} was permitted{_period(n, s)}, before your visit.",
            n.id,
        )
    if x.phase is Phase.EXPIRED:
        return fact(
            f"{_upper(thing)} had an outage that was due to end {say(n.ends, s.now) if n.ends else 'earlier'}.", n.id
        )
    if x.phase is Phase.UPCOMING:
        verb = "Street work is scheduled on" if n.category == "street" else "is scheduled to be out"
        if n.category == "street":
            return fact(f"{verb} {n.title.removeprefix('Street work on ')}{_period(n, s)}.", n.id)
        return fact(f"{_upper(thing)} {verb}{_period(n, s)}.", n.id)
    if x.phase is Phase.CONFLICTING:
        return fact(f"Notices disagree about {thing}: one reports an outage, another says it is restored.", *x.evidence)
    if x.phase is Phase.UNCONFIRMED:
        return fact(f"{_upper(thing)} was reported out some time ago, and we found no update.", n.id)
    if n.category == "street":
        return fact(f"Street work is permitted on {n.title.removeprefix('Street work on ')}{_period(n, s)}.", n.id)
    return fact(f"{_upper(thing)} is reported out of service{_period(n, s)}.", n.id)


def compose(s: State) -> Answer:
    if set(s.request.intents) == {"question"}:
        return _question(s)
    if set(s.request.intents) == {"contact"} and not s.request.places:
        return _contacts_only(s)
    impact: list[DisruptionState] = s.facts.get("impact", [])
    direct = [x for x in impact if x.impact is Impact.DIRECT]
    maybe = [x for x in impact if x.impact is Impact.POTENTIAL]
    other = [x for x in impact if x.impact not in {Impact.DIRECT, Impact.POTENTIAL}]
    alternatives: list[Claim] = s.facts.get("alternatives", [])
    failed = "impact" not in s.facts and "contact" not in s.request.intents

    a = Answer(status=AccessStatus.VERIFY, headline="", disruptions=impact, checked=_checked(s))
    a.headline, a.status = _headline(s, direct, maybe, alternatives, failed)
    a.happening = [describe_state(x, s) for x in [*direct, *maybe, *other][:6]]
    a.effect = _effect(s, direct, maybe)
    a.access = [*_access(s), *_transit(s)]
    a.options = [*alternatives, *_help(s)]
    routes = s.facts.get("route", {})
    if len(routes) == 1:
        a.route = next(iter(routes.values()))[1]
    if "event" in s.request.intents and s.buildings:
        a.checklist = _checklist(s, a)
        # The checklist now holds every statement; leaving copies would cite sources nobody sees.
        a.happening, a.effect, a.options, a.access = [], [], [], []
    a.draft = s.facts.get("draft")
    a.actions = _actions(s, a)
    return a


def _checked(s: State) -> datetime | None:
    times = [x.retrieved for x in s.snapshot.sources if x.retrieved]
    return min(times) if times else None


def _name(s: State) -> str:
    return " and ".join(place_name(p) for p in s.request.places[:2])


def _headline(s: State, direct, maybe, alternatives, failed) -> tuple[str, AccessStatus]:
    label = s.request.label
    if failed:
        return "We couldn't finish checking. Please confirm access before you go.", AccessStatus.UNAVAILABLE
    if direct:
        n = s.library[direct[0].notice_id]
        what = {"elevator": "An elevator outage", "ramp": "A ramp closure", "entrance": "An entrance closure",
                "building": "A building closure"}.get(n.category, "A disruption")  # fmt: skip
        status = AccessStatus.ALTERNATIVE if alternatives else AccessStatus.DISRUPTION
        return f"{what} is likely to affect your {label}.", status
    if maybe:
        return f"Something near {_name(s)} may affect your {label}.", AccessStatus.VERIFY
    stations = s.facts.get("stations", {})
    if stations and not s.buildings:
        if any(v["station"]["ada"] == 0 for v in stations.values()) and s.request.prefs.step_free:
            return f"{_name(s)} is not listed as step-free.", AccessStatus.VERIFY
        mta = next((x for x in s.snapshot.sources if x.id == "mta"), None)
        if not mta or mta.status != "ok":
            return "We don't have a recent elevator status for this station.", AccessStatus.UNAVAILABLE
        return f"No elevator outage is reported at {_name(s)} for that time.", AccessStatus.DOCUMENTED
    blocked = [b for b, (_, now) in s.facts.get("route", {}).items() if not now.found]
    if blocked and s.request.prefs.step_free:
        return f"We can't confirm a step-free way into {place_name(blocked[0])}.", AccessStatus.VERIFY
    return f"No reported problems at {_name(s)}, but confirm before you go.", AccessStatus.VERIFY


def _effect(s: State, direct, maybe) -> list[Claim]:
    out: list[Claim] = []
    reasons: dict[str, list[str]] = {}
    for x in [*direct, *maybe]:
        reasons.setdefault(x.reason, []).extend(x.evidence)
    out += [fact(why, *docs) for why, docs in reasons.items()]
    for b, (usual, now) in s.facts.get("route", {}).items():
        if usual.found and not now.found:
            out.append(fact(f"With that out, our map has no other step-free path to {place_name(b)}.", *usual.evidence,
                            *[x.notice_id for x in direct]))  # fmt: skip
    for sid, v in s.facts.get("stations", {}).items():
        doc = station_doc_id(sid)
        ada = v["station"]["ada"]
        if ada == 1 and not direct:
            out.append(fact(f"{place_name(sid)} is listed as accessible.", doc))
        elif ada == 2:
            out.append(fact(f"{place_name(sid)} is listed as accessible in one direction only.", doc))
        else:
            out.append(fact(f"{place_name(sid)} is not listed as accessible.", doc))
    if (
        s.buildings
        and not s.snapshot.demo
        and not any(s.library[x.notice_id].origin is Origin.USER for x in [*direct, *maybe])
    ):
        out.append(limit("We can't read Columbia's own alerts automatically, so there may be a closure we don't "
                         "know about.", "cu-contact-alerts"))  # fmt: skip
    if s.window.end < s.now:
        out.append(limit(f"{say_day(s.window.start, s.now)} has already passed. Did you mean another date?"))
    if s.window.assumed and "event" not in s.request.intents:
        when = say_day(s.window.start) if s.request.window else "the next few hours"
        out.append(limit(f"You didn't give a time, so we checked {when}."))
    return out


def _access(s: State) -> list[Claim]:
    out: list[Claim] = []
    for b in s.buildings:
        now = s.facts["route"][b][1] if "route" in s.facts else None
        for n in s.facts.get("building", {}).get(b, {}).get("documents", []):
            if n.feature == "dodge-elevator" and any(
                x.notice_id and s.library[x.notice_id].category == "elevator" for x in s.facts.get("impact", [])
                if x.impact is Impact.DIRECT):  # fmt: skip
                continue
            out.append(fact(f"Columbia's {n.published:%B %Y} access map says: “{n.text}”", n.id))
        if now and now.found and s.request.prefs.step_free:
            via = ", using the Dodge elevator" if now.uses else ""
            door = ("That entrance is marked wheelchair accessible." if now.entrance_confirmed
                    else "The map doesn't say whether the door itself has a step.")  # fmt: skip
            out.append(fact(f"OpenStreetMap shows a step-free path of about {feet(now.distance_m or 0)} feet from {now.origin} "
                            f"to {now.entrance} of {place_name(b)}{via}. {door}", *now.evidence))  # fmt: skip
        elif now and s.request.prefs.step_free and not now.found:
            out.append(limit(f"We have no step-free path mapped to {place_name(b)}. One may exist that isn't on our map.",
                             "osm-campus"))  # fmt: skip
    return out


def _transit(s: State) -> list[Claim]:
    t = s.facts.get("transit")
    if not t:
        return []
    names, docs = [], [station_doc_id(t["home"]["id"])]
    for x in t["options"]:
        out = t["outages"][x["id"]]
        names.append(place_name(x["id"]) + (" (elevator outage reported)" if out else ""))
        docs += [station_doc_id(x["id"]), *[o.notice_id for o in out]]
    listed = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 1 else "".join(names)
    lead = "Coming by subway? " if s.buildings else ""
    return [fact(f"{lead}{place_name(t['home']['id'])} is not listed as accessible. The nearest that are: "
                 f"{listed}.", *docs)]  # fmt: skip


def _help(s: State) -> list[Claim]:
    out = []
    for n in s.facts.get("contacts", []):
        if n.feature == "contact-facilities":
            out.append(
                fact(
                    "Columbia Facilities takes reports of elevator, door opener and snow problems at 212-854-2222.",
                    n.id,
                )
            )
    if not out and s.buildings:
        out.append(advice("Call Columbia Facilities at 212-854-2222 to confirm, ideally the day before.",
                          "cu-contact-facilities"))  # fmt: skip
    return out


def _checklist(s: State, a: Answer) -> dict[str, list[Claim]]:
    b = s.buildings[0]
    n = s.request.attendance
    entrances = [c for c in a.access if c.kind == "fact" and ("access map says" in c.text or "OpenStreetMap" in c.text)]
    missing = [limit("Accessible restrooms, seating and hearing support are not in our sources.")]
    if not s.facts["building"][b]["documents"]:
        missing.insert(0, limit(f"We have no official statement about which entrance of {place_name(b)} is step-free."))
    concerns = [advice(f"One elevator serves this route and {k} buildings depend on it. Plan for it being out.",
                       "cu-map-dodge-elevator") for f, k in s.facts.get("venue", {}).items() if f == "dodge-elevator"]  # fmt: skip
    missing = [*[c for c in a.effect if c.kind == "limitation"], *missing]
    current = [*a.happening, *[c for c in a.effect if c.kind == "fact"]]
    guests = f"for {n} guests" if n else "for your guests"
    return {
        "What is documented": entrances or [limit("Nothing we can cite.")],
        "Current disruptions": current or [limit("None reported in the sources we can read.")],
        "Possible concerns": [*concerns, *[c for c in a.access if "by subway" in c.text]],
        "Not known": missing,
        "Ask the venue": [
            *a.options,
            advice("Which entrance is step-free, and will it be unlocked for the whole event?"),
            advice("Is there a backup if the elevator stops working, and who do we call?"),
            advice(f"How many wheelchair spaces fit in the room {guests}, and where?"),
            advice("Where are the nearest accessible restrooms?"),
        ],
        "Plan ahead": [
            advice("Ask guests about access needs when they register, with a reply date. Don't ask for diagnoses."),
            advice("Put the step-free route and a contact number in the invitation."),
            advice("Check again the day before and on the morning of the event."),
        ],
    }


def _actions(s: State, a: Answer) -> list[Action]:
    out = []
    if s.request.places:
        out.append(Action(kind="monitor", label="Monitor this plan"))
    if a.draft:
        out.append(Action(kind="draft", label="Review the draft message"))
    elif s.buildings:
        out.append(
            Action(kind="ask", label="Draft a message to confirm access", value="Help me contact the right office")
        )
    if s.buildings and not s.snapshot.demo:
        out.append(Action(kind="link", label="Open Columbia's alerts page",
                          value="https://operations.cufo.columbia.edu/accessibility-alerts"))  # fmt: skip
    return out


def _question(s: State) -> Answer:
    docs: list[Notice] = s.facts.get("documents", [])[:3]
    if not docs:
        return Answer(status=AccessStatus.UNAVAILABLE, headline="We couldn't find that in our sources.",
                      clarification="Try naming a building or a subway station.", checked=_checked(s))  # fmt: skip
    return Answer(status=AccessStatus.VERIFY, headline="Here is the closest information we have.",
                  happening=[fact(f"{n.source}: “{n.text[:300]}”", n.id) for n in docs],
                  options=_help(s), checked=_checked(s))  # fmt: skip


def _contacts_only(s: State) -> Answer:
    return Answer(status=AccessStatus.DOCUMENTED, headline="Here is who to contact.", options=_help(s),
                  happening=[fact(f"{n.title}: “{n.text}”", n.id) for n in s.facts.get("contacts", [])
                             if n.feature == "contact-alerts"], checked=_checked(s))  # fmt: skip
