"""Place names: resolves what people call a building or station to one canonical entity."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"

# Canonical short name -> OpenStreetMap name (None when OSM has no matching outline) and aliases.
BUILDINGS: dict[str, tuple[str | None, list[str]]] = {
    "Avery Hall": ("Avery Hall", ["avery", "avery library"]),
    "Buell Hall": ("Buell Hall", ["buell", "maison francaise"]),
    "Butler Library": ("Butler Library", ["butler"]),
    "Carman Hall": ("Carman Hall", ["carman"]),
    "Casa Italiana": ("Casa Italiana", ["italian academy"]),
    "Chandler Hall": ("Chandler Hall", ["chandler"]),
    "Computer Science Building": ("Computer Science", ["computer science", "cs building"]),
    "Dodge Hall": ("Dodge Hall", ["dodge", "miller theatre", "miller theater", "neiman center"]),
    "Earl Hall": ("Earl Hall", ["earl"]),
    "East Campus": ("East Campus Residence Hall", ["ec residence"]),
    "Faculty House": ("Faculty House", []),
    "Fairchild Hall": ("Fairchild Hall", ["fairchild"]),
    "Fayerweather Hall": ("Fayerweather Hall", ["fayerweather"]),
    "Furnald Hall": ("Furnald Hall", ["furnald"]),
    "Hamilton Hall": (None, ["hamilton"]),
    "Hartley Hall": ("Hartley Hall", ["hartley"]),
    "Havemeyer Hall": ("Havemeyer Hall", ["havemeyer"]),
    "Heyman Center": ("Heyman Center for the Humanities", ["heyman"]),
    "Jerome Greene Hall": ("Jerome Greene Hall", ["jerome greene", "law school"]),
    "John Jay Hall": ("John Jay Hall", ["john jay"]),
    "Kent Hall": ("Kent Hall", ["kent"]),
    "Lenfest Hall": ("Lenfest Hall", ["lenfest hall"]),
    "Lerner Hall": ("Alfred Lerner Hall", ["lerner", "alfred lerner"]),
    "Lewisohn Hall": ("Lewisohn Hall", ["lewisohn"]),
    "Low Library": ("Low Memorial Library", ["low memorial library", "low rotunda", "low lib"]),
    "Mathematics Hall": ("Mathematics", ["math building", "mathematics", "math hall"]),
    "Mudd Hall": ("Mudd Hall", ["mudd", "seeley w mudd", "engineering building"]),
    "Northwest Corner Building": (
        "Northwest Corner Building", ["northwest corner", "nwc", "nw corner"]),
    "Philosophy Hall": ("Philosophy Hall", ["philosophy"]),
    "Pulitzer Hall": ("Pulitzer Hall", ["pulitzer", "journalism school", "journalism building"]),
    "Pupin Hall": ("Pupin Hall", ["pupin", "physics building"]),
    "St. Paul's Chapel": ("Saint Paul's Chapel", ["st pauls chapel", "saint pauls chapel"]),
    "Schapiro Center": ("Schapiro Center (CEPSR)", ["cepsr", "schapiro cepsr"]),
    "Schermerhorn Hall": ("Schermerhorn Hall", ["schermerhorn"]),
    "Schermerhorn Extension": ("Schermerhorn Extension", ["schermerhorn ext"]),
    "School of Social Work": ("School of Social Work", ["social work building"]),
    "Uris Hall": ("Uris Hall", ["uris"]),
    "Wallach Hall": ("Wallach Hall", ["wallach"]),
    "Wien Hall": ("Wien Hall", ["wien"]),
    "Warren Hall": ("William and June Warren Hall", ["william and june warren"]),
}  # fmt: skip

# Named so we can say "not covered yet" rather than guess at a similar name.
NOT_COVERED = ["barnard", "milstein", "diana center", "milbank", "altschul", "teachers college",
               "manhattanville", "jerome l greene", "forum", "uris theater", "irving medical",
               "riverside church", "dodge fitness", "levien", "kravis", "geffen"]  # fmt: skip
STATION_WORDS = re.compile(r"\b(station|subway|train|platform|mta)\b", re.I)


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    kind: str  # "building" or "station"
    lat: float | None = None
    lon: float | None = None
    info: dict[str, Any] = field(default_factory=dict, hash=False, compare=False)


def normalise(text: str) -> str:
    text = text.lower().replace("&", " and ").replace("'", "").replace("’", "")
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", text)
    text = re.sub(r"\bstreet\b", "st", text)
    text = re.sub(r"\bavenue\b", "av", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def slug(name: str) -> str:
    return normalise(name).replace(" ", "-")


@lru_cache(maxsize=1)
def campus() -> dict[str, Any]:
    return json.loads((DATA / "campus.json").read_text())


@lru_cache(maxsize=1)
def reference() -> dict[str, Any]:
    """Stations and elevators for the whole subway, from the MTA and NY Open Data."""
    return json.loads((DATA / "transit.json").read_text())


@lru_cache(maxsize=1)
def all_places() -> dict[str, Place]:
    outlines = {b["name"]: b for b in campus()["buildings"]}
    out: dict[str, Place] = {}
    for name, (osm, _) in BUILDINGS.items():
        b = outlines.get(osm or "")
        lat, lon = b["centre"] if b else (None, None)
        pid = f"building:{slug(name)}"
        out[pid] = Place(pid, name, "building", lat, lon, b or {})
    for s in reference()["stations"]:
        out[s["id"]] = Place(s["id"], s["name"], "station", s["lat"], s["lon"], s)
    return out


@lru_cache(maxsize=1)
def _aliases() -> list[tuple[str, str]]:
    pairs = []
    for name, (_, extra) in BUILDINGS.items():
        pid = f"building:{slug(name)}"
        pairs += [(normalise(a), pid) for a in [name, *extra]]
    return sorted(pairs, key=lambda p: -len(p[0]))


@lru_cache(maxsize=1)
def _station_index() -> tuple[list[tuple[str, list[dict[str, Any]], bool]], set[str]]:
    """(alias, stations, needs a cue) longest first, plus the set of complete station names."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for s in reference()["stations"]:
        for alias in s["aliases"]:
            groups.setdefault(alias, []).append(s)
    whole = {normalise(s["name"]) for s in reference()["stations"]} - {"broadway"}
    # "125 St" and halves of names ("Broadway") are usually addresses, not stations.
    rows = [
        (a, groups[a], a not in whole or bool(re.fullmatch(r"\d+ (st|av)", a)) or len(a) < 8)
        for a in sorted(groups, key=len, reverse=True)
    ]
    return rows, whole


def _stations(text: str) -> list[tuple[int, str]]:
    """Station mentions with their position. Requires a cue so "116 Street" alone is an address."""
    rows, whole = _station_index()
    found: list[tuple[int, str]] = []
    taken: list[tuple[int, int]] = []
    cue = bool(STATION_WORDS.search(text))
    for alias, options, generic in rows:
        if alias not in text or (generic and not cue):
            continue  # substring test first: compiling a pattern per station dominated latency
        for m in re.finditer(rf"\b{re.escape(alias)}\b", text):
            half = alias not in whole and not re.match(r" (?:st )?(?:subway )?station\b", text[m.end() :])
            if half or any(a < m.end() and m.start() < b for a, b in taken):
                continue
            pick = _pick_line(options, text[m.end() : m.end() + 40], text)
            taken.append((m.start(), m.end()))
            found += [(m.start(), s["id"]) for s in pick]
    return found


def _pick_line(options: list[dict[str, Any]], tail: str, text: str) -> list[dict[str, Any]]:
    """Several stations share a name; a mentioned line ("125 St A train") picks between them."""
    if len(options) == 1:
        return options
    for scope in (tail, text):
        lines = set(re.findall(r"\b([a-gj-nqrsz1-7])\b(?=(?: [a-z1-7])* (?:train|line)|$| )", scope))
        lines -= {"a"} if not re.search(r"\ba (train|line)|\ba c\b|\bthe a\b", scope) else set()
        hits = [s for s in options if lines & {x.lower() for x in s["lines"]}]
        if hits:
            return hits[:1]
    near = [s for s in options if s["near_campus"]]
    return near[:1] or options[:3]


def find_places(text: str) -> tuple[list[str], list[str]]:
    """Return (supported place ids in order of mention, names we recognise but do not cover)."""
    t = normalise(text)
    unsupported = [n for n in NOT_COVERED if re.search(rf"\b{n}\b", t)]
    masked = t
    for n in unsupported:
        masked = re.sub(rf"\b{n}(?: (?:hall|college|center|library))?\b", lambda m: "#" * len(m[0]), masked)
    hits: list[tuple[int, str]] = _stations(masked)
    for a, b in {(m.start(), m.end()) for pos, sid in hits
                 for al in all_places()[sid].info["aliases"]
                 for m in re.finditer(rf"\b{re.escape(al)}\b", masked) if m.start() == pos}:  # fmt: skip
        masked = masked[:a] + "#" * (b - a) + masked[b:]
    for alias, pid in _aliases():
        if alias not in masked:
            continue
        for m in re.finditer(rf"\b{re.escape(alias)}\b", masked):
            hits.append((m.start(), pid))
            masked = masked[: m.start()] + "#" * len(m[0]) + masked[m.end() :]
    if not hits and not unsupported:
        hits = _fuzzy(masked)
    return list(dict.fromkeys(pid for _, pid in sorted(hits))), unsupported


def _fuzzy(text: str) -> list[tuple[int, str]]:
    """Catch one-word misspellings ("Schermerhorne"); short words are too risky to guess."""
    singles = {a: p for a, p in _aliases() if " " not in a and len(a) >= 5}
    for m in re.finditer(r"[a-z]{6,}", text):
        close = get_close_matches(m[0], singles, n=1, cutoff=0.86)
        if close:
            return [(m.start(), singles[close[0]])]
    return []


def place_name(pid: str) -> str:
    p = all_places().get(pid)
    if not p:
        return pid
    if p.kind == "station":
        return f"{p.name} station ({'/'.join(p.info['lines'])})"
    return p.name
