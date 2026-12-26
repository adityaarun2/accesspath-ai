"""Rebuild engine/accesspath/data/transit.json from NY Open Data and the MTA equipment feed.

python scripts/build_transit_reference.py
"""

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from accesspath.ingestion.transit import EQUIPMENT_URL, STATIONS_URL, build_reference  # noqa: E402


def main() -> None:
    stations, equipment = (httpx.get(u, timeout=40).raise_for_status().json() for u in (STATIONS_URL, EQUIPMENT_URL))
    ref = build_reference(stations, equipment)
    out = ROOT / "engine/accesspath/data/transit.json"
    out.write_text(json.dumps(ref, separators=(",", ":")))
    print(len(ref["stations"]), "stations", len(ref["elevators"]), "elevators")


if __name__ == "__main__":
    main()
