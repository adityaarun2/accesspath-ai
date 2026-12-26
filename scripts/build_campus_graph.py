"""Build engine/accesspath/data/campus.json from an OpenStreetMap (Overpass) extract.

Usage: python scripts/build_campus_graph.py [extract.json]
Without an argument the extract is downloaded. Map data (c) OpenStreetMap contributors, ODbL.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

BBOX = "40.8045,-73.9665,40.8125,-73.9575"
QUERY = f"""[out:json][timeout:40];(way["building"]({BBOX});node["entrance"]({BBOX});
way["highway"]({BBOX});node["wheelchair"]({BBOX}););out body geom;"""
OUT = Path(__file__).parents[1] / "engine/accesspath/data/campus.json"
WALKABLE = {"footway", "path", "pedestrian", "steps", "elevator", "residential", "service",
            "secondary", "primary", "tertiary", "living_street"}  # fmt: skip
SNAP_LIMIT_M = 25.0

# Buildings we answer questions about. OSM holds many apartment houses; those are left out.
SUPPORTED = [
    "Alfred Lerner Hall", "Avery Hall", "Buell Hall", "Butler Library", "Carman Hall",
    "Casa Italiana", "Chandler Hall", "Computer Science", "Dodge Hall", "Earl Hall",
    "East Campus Residence Hall", "Faculty House", "Fairchild Hall", "Fayerweather Hall",
    "Furnald Hall", "Hartley Hall", "Havemeyer Hall", "Heyman Center for the Humanities",
    "Jerome Greene Hall", "John Jay Hall", "Kent Hall", "Lenfest Hall", "Lewisohn Hall",
    "Low Memorial Library", "Mathematics", "Mudd Hall", "Northwest Corner Building",
    "Philosophy Hall", "Pulitzer Hall", "Pupin Hall", "Saint Paul's Chapel",
    "Schapiro Center (CEPSR)", "Schermerhorn Hall", "Schermerhorn Extension",
    "School of Social Work", "University Hall", "Uris Hall", "Wallach Hall", "Wien Hall",
    "William and June Warren Hall",
]  # fmt: skip


def metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    dy = (a[0] - b[0]) * 111_320
    dx = (a[1] - b[1]) * 111_320 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(dx, dy)


def edge_kind(tags: dict[str, str]) -> str:
    """Collapse OSM tags to the only distinction routing relies on."""
    if tags.get("highway") == "steps":
        return "ramp" if tags.get("ramp:wheelchair") == "yes" else "steps"
    if tags.get("wheelchair") == "no" or tags.get("access") in {"no", "private"}:
        return "blocked"
    if tags.get("highway") == "elevator":
        return "elevator"
    if tags.get("wheelchair") in {"yes", "designated"}:
        return "confirmed"
    if tags.get("incline") not in (None, "0", "0%"):
        return "slope"
    return "path"


def build(elements: list[dict]) -> dict:
    nodes: dict[int, tuple[float, float]] = {}
    edges: list[list] = []
    for e in elements:
        tags = e.get("tags", {})
        if e["type"] != "way" or tags.get("highway") not in WALKABLE:
            continue
        kind = edge_kind(tags)
        # Roadways are only walkable along mapped sidewalks; keep them out of the graph.
        if tags["highway"] not in {"footway", "path", "pedestrian", "steps", "elevator"}:
            continue
        points = [(p["lat"], p["lon"]) for p in e["geometry"]]
        for n, p in zip(e["nodes"], points, strict=True):
            nodes[n] = p
        for (n1, p1), (n2, p2) in zip(
            zip(e["nodes"], points, strict=True),
            list(zip(e["nodes"], points, strict=True))[1:],
            strict=False,
        ):
            edges.append([n1, n2, round(metres(p1, p2), 1), kind, tags.get("name", "")])

    walk_nodes = dict(nodes)
    entrance_nodes = {e["id"]: e for e in elements if e["type"] == "node" and "entrance" in e.get("tags", {})}
    buildings = []
    for e in elements:
        name = e.get("tags", {}).get("name")
        if e["type"] != "way" or "building" not in e.get("tags", {}) or name not in SUPPORTED:
            continue
        outline = [(p["lat"], p["lon"]) for p in e["geometry"]]
        centre = [sum(p[i] for p in outline[:-1]) / (len(outline) - 1) for i in (0, 1)]
        entrances = []
        for n in dict.fromkeys(e["nodes"]):
            node = entrance_nodes.get(n)
            if not node:
                continue
            here = (node["lat"], node["lon"])
            snapped = 0.0
            if n not in walk_nodes:
                near, dist = min(((k, metres(here, p)) for k, p in walk_nodes.items()), key=lambda x: x[1])
                if dist > SNAP_LIMIT_M:
                    continue
                nodes[n] = here
                edges.append([n, near, round(dist, 1), "assumed", ""])
                snapped = round(dist, 1)
            entrances.append(
                {
                    "node": n,
                    "kind": node["tags"]["entrance"],
                    "wheelchair": node["tags"].get("wheelchair"),
                    "level": node["tags"].get("level"),
                    "snapped_m": snapped,
                }
            )
        buildings.append(
            {
                "osm_id": e["id"],
                "name": name,
                "centre": [round(c, 6) for c in centre],
                "outline": [[round(a, 6), round(b, 6)] for a, b in outline],
                "entrances": entrances,
            }
        )
    return {
        "source": "OpenStreetMap",
        "licence": "ODbL 1.0",
        "retrieved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "nodes": {str(k): [round(v[0], 6), round(v[1], 6)] for k, v in nodes.items()},
        "edges": edges,
        "buildings": sorted(buildings, key=lambda b: b["name"]),
    }


def main() -> None:
    if len(sys.argv) > 1:
        raw = json.loads(Path(sys.argv[1]).read_text())
    else:
        response = httpx.post("https://overpass-api.de/api/interpreter", data={"data": QUERY},
                              headers={"User-Agent": "AccessPath/0.1"}, timeout=60)  # fmt: skip
        response.raise_for_status()
        raw = response.json()
    campus = build(raw["elements"])
    OUT.write_text(json.dumps(campus, separators=(",", ":")))
    print(len(campus["nodes"]), "nodes", len(campus["edges"]), "edges",
          len(campus["buildings"]), "buildings", OUT.stat().st_size // 1024, "KB")  # fmt: skip


if __name__ == "__main__":
    main()
