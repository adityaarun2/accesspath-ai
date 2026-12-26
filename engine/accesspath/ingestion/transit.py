"""MTA elevator feed and station reference data.

Feed: https://api.mta.info (elevator and escalator status). Times in the feed are local to New York.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..clock import NY
from ..models import Notice, NoticeStatus, Origin
from ..places import normalise

ENE_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/nyct%2Fnyct_ene.json"
EQUIPMENT_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/nyct%2Fnyct_ene_equipments.json"
STATIONS_URL = "https://data.ny.gov/resource/39hk-dx4f.json?$limit=600"
STATUS_PAGE = "https://www.mta.info/elevator-escalator-status"
CAMPUS = (40.8075, -73.9626)
NEAR_KM = 2.0


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value or "", "%m/%d/%Y %I:%M:%S %p").replace(tzinfo=NY)
    except ValueError:
        return None


def build_reference(stations: list[dict[str, Any]], equipment: list[dict[str, Any]]) -> dict[str, Any]:
    """Join NY Open Data stations with MTA equipment on the station complex."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for s in stations:
        key = (s["complex_id"], s["stop_name"])
        lat, lon = float(s["gtfs_latitude"]), float(s["gtfs_longitude"])
        g = groups.setdefault(key, {
            "id": f"station:{s['complex_id']}-{s['gtfs_stop_id'].lower()}", "name": s["stop_name"],
            "complex": s["complex_id"], "lines": [], "ada": 0, "lat": round(lat, 5),
            "lon": round(lon, 5),
        })  # fmt: skip
        g["lines"] += [x for x in s["daytime_routes"].split() if x not in g["lines"]]
        g["ada"] = max(g["ada"], int(s["ada"]))
        km = ((lat - CAMPUS[0]) ** 2 + ((lon - CAMPUS[1]) * 0.757) ** 2) ** 0.5 * 111.3
        g["near_campus"] = km < NEAR_KM
        g["km"] = round(km, 2)
        g["aliases"] = _station_aliases(s["stop_name"])
    lifts = {}
    for e in equipment:
        if e["equipmenttype"] != "EL" or e.get("isactive") != "Y":
            continue
        lifts[e["equipmentno"]] = {
            "complex": e["stationcomplexid"], "station": e["station"], "serving": e["serving"],
            "lines": e["trainno"], "redundant": bool(e.get("redundant")),
            "ada": e["ADA"] == "Y", "alternative": (e.get("alternativeroute") or "").strip(),
        }  # fmt: skip
    return {"stations": sorted(groups.values(), key=lambda g: g["km"]), "elevators": lifts}


def _station_aliases(name: str) -> list[str]:
    base = normalise(re.sub(r"\(.*?\)", " ", name))
    inner = [normalise(x) for x in re.findall(r"\((.*?)\)", name)]
    parts = [normalise(p) for p in name.split("-")] if "-" in name else []
    return list(dict.fromkeys(x for x in [normalise(name), base, *inner, *parts] if len(x) >= 5))


def parse_outages(rows: list[dict[str, Any]], ref: dict[str, Any], retrieved: datetime) -> list[Notice]:
    """One notice per elevator outage. Escalators do not affect step-free access and are skipped."""
    by_complex: dict[str, list[str]] = {}
    for s in ref["stations"]:
        by_complex.setdefault(s["complex"], []).append(s["id"])
    out = []
    for r in rows:
        if r.get("equipmenttype") != "EL":
            continue
        no = r["equipment"]
        lift = ref["elevators"].get(no, {})
        starts, ends = _when(r.get("outagedate")), _when(r.get("estimatedreturntoservice"))
        planned = r.get("isupcomingoutage") == "Y"
        verb = "is scheduled to be out of service" if planned else "is out of service"
        out.append(Notice(
            id=f"mta-{no.lower()}-{starts:%Y%m%d%H%M}" if starts else f"mta-{no.lower()}",
            source="MTA elevator status", url=STATUS_PAGE, origin=Origin.LIVE, authority=3,
            title=f"Elevator {no} at {r['station']} ({r['trainno']})",
            text=f"Elevator {no} at {r['station']} {verb}. It serves: {r['serving']}. "
                 f"Reason: {r.get('reason') or 'not given'}.",
            category="elevator", status=NoticeStatus.OUTAGE,
            entities=by_complex.get(lift.get("complex", ""), []), feature=no, starts=starts, ends=ends,
            retrieved=retrieved, alternative=lift.get("alternative") or None,
            note="Another elevator covers the same path." if lift.get("redundant") else None,
        ))  # fmt: skip
    return out
