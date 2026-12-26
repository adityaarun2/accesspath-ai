from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from accesspath.ingestion.transit import parse_outages
from accesspath.models import Notice, Origin, SourceState
from accesspath.notice_parser import parse_notice
from accesspath.places import reference
from accesspath.snapshot import Snapshot, curated

from .build_datasets import NOW

DATA = Path(__file__).parent / "datasets"
RESULTS = Path(__file__).parent / "results"
LABELS = ["directly_relevant", "potentially_relevant", "irrelevant", "insufficient_information"]
RANK = {"directly_relevant": 3, "potentially_relevant": 2, "insufficient_information": 1, "irrelevant": 0}


def read(name: str):
    return json.loads((DATA / f"{name}.json").read_text())


def save(name: str, data) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n")


def split(family: str) -> str:
    """Fixed before any score was seen: alternate families in file order."""
    order = list(dict.fromkeys(s["family"] for s in read("scenarios")))
    return "dev" if order.index(family) % 2 == 0 else "test"


def structured(raw: dict) -> Notice:
    pub = datetime.fromisoformat(raw["published"]) if raw["published"] else None
    n = parse_notice(raw["text"], NOW, origin=Origin.SYNTHETIC, source="Synthetic benchmark", published=pub)
    return n.model_copy(update={"id": raw["id"]})


NOTICES = {n["id"]: n for n in read("notices")}
PARSED = {k: structured(v) for k, v in NOTICES.items()}
MTA = parse_outages(read("mta_feed"), reference(), NOW)
PLACE_OF = {s["family"]: s["place"] for s in reversed(read("scenarios"))}


def world(s: dict) -> Snapshot:
    """The scenario's notices among real MTA notices and other families that cannot affect it."""
    from .families import F

    home = {f[0]: f[1] for f in F}
    skip = {f for f, p in home.items() if p is None or p == "building:dodge-hall" or p == s["place"]}
    own = [PARSED[i] for i in s["notices"]]
    others = [PARSED[i] for i, n in NOTICES.items() if n["family"] not in skip | {s["family"]}]
    ok = SourceState(id="mta", name="benchmark", url="", status="ok", retrieved=NOW)
    return Snapshot(generated=NOW, sources=[ok], notices=[*own, *others, *MTA])


def report(rows: list[dict]) -> dict:
    """rows: family, gold, pred. Deterministic scoring, no model judges anything."""
    per = {}
    for lab in LABELS:
        tp = sum(r["gold"] == lab == r["pred"] for r in rows)
        p = sum(r["pred"] == lab for r in rows)
        g = sum(r["gold"] == lab for r in rows)
        prec, rec = tp / p if p else 0.0, tp / g if g else 0.0
        per[lab] = {"precision": round(prec, 3), "recall": round(rec, 3), "support": g,
                    "f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0}  # fmt: skip
    present = [v for v in per.values() if v["support"]]
    affected = [r for r in rows if r["gold"] in LABELS[:2]]
    clear = [r for r in rows if r["gold"] == "irrelevant"]
    return {
        "n": len(rows),
        "accuracy": round(sum(r["gold"] == r["pred"] for r in rows) / len(rows), 3),
        "macro_f1": round(sum(v["f1"] for v in present) / len(present), 3),
        "missed_disruptions": round(sum(r["pred"] == "irrelevant" for r in affected) / max(1, len(affected)), 3),
        "irrelevant_alerts": round(sum(r["pred"] in LABELS[:2] for r in clear) / max(1, len(clear)), 3),
        "per_class": per,
        "confusion": {g: {p: sum(r["gold"] == g and r["pred"] == p for r in rows) for p in LABELS} for g in LABELS},
    }  # fmt: skip


def accuracy_interval(rows: list[dict], rounds: int = 1000) -> list[float]:
    """95% interval from resampling whole families, since rows within a family are not independent."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["family"]].append(r["gold"] == r["pred"])
    keys, rng, out = list(groups), random.Random(0), []
    for _ in range(rounds):
        hits = [x for k in rng.choices(keys, k=len(keys)) for x in groups[k]]
        out.append(sum(hits) / len(hits))
    out.sort()
    return [round(out[int(rounds * 0.025)], 3), round(out[int(rounds * 0.975)], 3)]


CURATED = curated()
