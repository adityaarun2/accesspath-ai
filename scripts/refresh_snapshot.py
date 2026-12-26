"""Fetch every live source, merge with the previous snapshot, and write the result.

    python scripts/refresh_snapshot.py snapshot.json

Run hourly by .github/workflows/refresh.yml, which keeps the file on the `data` branch. The website
uses it for history (first seen, no longer listed) and as a fallback when a feed is down.
Exits 0 without writing when nothing changed and the stored copy is recent.
"""

import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT)]

from accesspath.clock import NY  # noqa: E402
from accesspath.snapshot import Snapshot, build  # noqa: E402
from server.app import fetch_feeds  # noqa: E402

REWRITE_AFTER = timedelta(hours=6)


def fingerprint(s: Snapshot) -> tuple:
    return sorted(n.content_hash for n in s.notices), sorted((x.id, x.status) for x in s.sources)


async def main(path: Path) -> int:
    previous = Snapshot.model_validate_json(path.read_text()) if path.exists() else None
    async with httpx.AsyncClient(headers={"User-Agent": "AccessPath snapshot"}, follow_redirects=True) as client:
        raw = await fetch_feeds(client)
    snap = build(raw, datetime.now(NY), previous)
    print(
        json.dumps(
            {"notices": len(snap.notices), "gone": len(snap.gone), "sources": {s.id: s.status for s in snap.sources}}
        )
    )
    if all(v is None for v in raw.values()):
        print("every source failed; keeping the stored snapshot", file=sys.stderr)
        return 1
    if previous and fingerprint(previous) == fingerprint(snap) and snap.generated - previous.generated < REWRITE_AFTER:
        print("unchanged")
        return 0
    path.write_text(snap.model_dump_json(indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(Path(sys.argv[1]))))
