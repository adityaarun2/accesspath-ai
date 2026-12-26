"""NYC street closures near campus (NYC Open Data, "Street Closures due to construction activities")."""

from __future__ import annotations

import hashlib
import itertools
import re
from datetime import datetime, timedelta
from typing import Any

from ..clock import NY, say_day
from ..models import Notice, NoticeStatus, Origin
from ..places import all_places
from ..routing import CampusGraph

URL = ("https://data.cityofnewyork.us/resource/i6b5-j7bu.json?$limit=300&$where="
       "within_box(the_geom,40.8125,-73.9665,40.8045,-73.9575)")  # fmt: skip
PAGE = "https://data.cityofnewyork.us/Transportation/Street-Closures-due-to-construction-activities-by-/i6b5-j7bu"
NEAR_METRES = 90.0


def _street(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip().title()
    return re.sub(r"\b(\d+)\b", lambda m: m[1] + _suffix(int(m[1])), name)


def _suffix(n: int) -> str:
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _nearby(geometry: dict[str, Any]) -> list[str]:
    points = [(lat, lon) for line in geometry["coordinates"] for lon, lat in line]
    dense = [(a[0] + (b[0] - a[0]) * t / 8, a[1] + (b[1] - a[1]) * t / 8)
             for a, b in itertools.pairwise(points) for t in range(9)]  # fmt: skip
    out = []
    for p in all_places().values():
        if p.kind == "building" and p.info:
            corners = [(c[0], c[1]) for c in p.info["outline"]]
            if min(CampusGraph._metres(c, d) for c in corners for d in dense) < NEAR_METRES:
                out.append(p.id)
    return out


def parse_closures(rows: list[dict[str, Any]], retrieved: datetime) -> list[Notice]:
    out: dict[str, Notice] = {}
    for r in rows:
        where = f"{_street(r['onstreetname'])} between {_street(r['fromstreetname'])} and {_street(r['tostreetname'])}"
        starts = datetime.fromisoformat(r["work_start_date"][:10]).replace(tzinfo=NY)
        last = datetime.fromisoformat(r["work_end_date"][:10]).replace(tzinfo=NY)
        key = f"{where}|{starts:%Y%m%d}|{last:%Y%m%d}"
        nid = "nyc-" + hashlib.sha256(key.encode()).hexdigest()[:10]
        if nid in out:
            continue  # the feed repeats a segment once per permit
        out[nid] = Notice(
            id=nid, source="NYC street closures", url=PAGE, origin=Origin.LIVE, authority=3,
            title=f"Street work on {where}",
            text=f"Permitted street work on {where}, {say_day(starts)} to {say_day(last)}. The city "
                 "lists the roadway; it does not say whether the sidewalk or curb ramps are blocked.",
            category="street", status=NoticeStatus.OUTAGE, entities=_nearby(r["the_geom"]),
            feature=f"street-{key.split('|')[0].lower()}", starts=starts, ends=last + timedelta(days=1),
            retrieved=retrieved,
        )  # fmt: skip
    return list(out.values())
