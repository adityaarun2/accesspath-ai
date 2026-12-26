"""Retrieval comparison over synthetic campus notices, real MTA outages and elevator documentation."""

from __future__ import annotations

import time

import numpy as np

from accesspath.models import Notice, NoticeStatus, Origin, Window
from accesspath.places import all_places, find_places, reference
from accesspath.retrieval import Index
from accesspath.temporal import resolve

from .build_datasets import day
from .common import CURATED, MTA, NOTICES, NOW, PARSED, read, save

REAL_ASK = ["Is the elevator at {n} station working on {d}?", "Any lift problems at {n} station on {d}, I can't use stairs",
            "wheelchair access {n} station {d}, elevator out?"]  # fmt: skip


def corpus() -> list[Notice]:
    lifts = [Notice(id=f"doc-{no}", source="MTA elevator list", title=f"Elevator {no} at {e['station']}", origin=Origin.LIVE,
                    text=f"Elevator {no} at {e['station']} ({e['lines']}) serves {e['serving']}.", alternative=e["alternative"],
                    entities=[s["id"] for s in reference()["stations"] if s["complex"] == e["complex"]],
                    authority=3) for no, e in reference()["elevators"].items()]  # fmt: skip
    return [*PARSED.values(), *CURATED, *MTA, *lifts]


def queries() -> list[dict]:
    """Relevant = the notice that decides the answer. Stale = notices about it that no longer apply."""
    from accesspath.clock import find_window

    out = []
    for s in read("scenarios"):
        if s["label"] in ("directly_relevant", "potentially_relevant"):
            last = s["notices"][-1:]
            if s["family"] in ("schapiro-conflict", "cs-wrong-lift"):
                last = s["notices"]
            out.append({"q": s["request"], "relevant": set(last), "stale": set(s["notices"]) - set(last), "kind": "synthetic",
                        "window": find_window(s["request"], NOW)})  # fmt: skip
    places = all_places()
    by_station: dict[str, list[Notice]] = {}
    for n in MTA:
        if n.entities and n.starts:
            by_station.setdefault(n.entities[0], []).append(n)
    for i, (sid, group) in enumerate(sorted(by_station.items())):
        if len(find_places(REAL_ASK[0].format(n=places[sid].name, d=""))[0]) != 1:
            continue  # an ambiguous station name has no single right answer
        start = max(group[0].starts, day(1, 12))
        w = Window(start=start, end=start.replace(minute=59))
        now = {n.id for n in group if n.starts < w.end and (not n.ends or n.ends > w.start)}
        if now:
            q = REAL_ASK[i % 3].format(n=places[sid].name, d=f"{start:%B} {start.day} at {start:%I %p}")
            out.append({"q": q, "relevant": now, "stale": {n.id for n in group} - now, "window": w, "kind": "real"})
    return out


def score(run: list[list[str]], qs: list[dict]) -> dict:
    r1, r5, p5, rr, nd, stale = [], [], [], [], [], []
    for got, q in zip(run, qs, strict=True):
        rel = q["relevant"]
        hit = [d in rel for d in got[:5]]
        r1.append(bool(hit[:1] and hit[0]))
        r5.append(sum(hit) / min(5, len(rel)))
        p5.append(sum(hit) / 5)
        rr.append(next((1 / (i + 1) for i, d in enumerate(got) if d in rel), 0.0))
        ideal = sum(1 / np.log2(i + 2) for i in range(min(5, len(rel))))
        nd.append(sum(h / np.log2(i + 2) for i, h in enumerate(hit)) / ideal)
        if q["stale"]:
            first = next((i for i, d in enumerate(got) if d in rel), 99)
            stale.append(any(d in q["stale"] for d in got[: min(first, 5)]))
    named = {"hit@1": r1, "recall@5": r5, "precision@5": p5, "mrr": rr, "ndcg@5": nd}
    return {k: round(float(np.mean(v)), 3) for k, v in named.items()} | {
        "stale_ranked_first": round(float(np.mean(stale)), 3) if stale else None, "queries_with_stale": len(stale)}  # fmt: skip


def main() -> None:
    from sentence_transformers import CrossEncoder, SentenceTransformer

    docs, qs = corpus(), queries()
    index = Index(docs)
    phases = [{x.notice_id: x.phase for x in resolve([d for d in docs if d.status is not NoticeStatus.INFO], q["window"], NOW)}
              for q in qs]  # fmt: skip
    results = {}

    def bench(name: str, fn) -> None:
        run, ms = [], []
        for i, q in enumerate(qs):
            t = time.perf_counter()
            run.append(fn(i, q))
            ms.append((time.perf_counter() - t) * 1000)
        res = {"all": score(run, qs), "latency_ms_p50": round(float(np.median(ms)), 2)}
        for kind in ("synthetic", "real"):
            pick = [i for i, q in enumerate(qs) if q["kind"] == kind]
            res[kind] = score([run[i] for i in pick], [qs[i] for i in pick])
        results[name] = res
        print(f"{name:38}", res["all"], res["latency_ms_p50"], "ms", flush=True)

    def ours(mode: str):
        return lambda i, q: [
            h.notice.id for h in index.search(q["q"], 10, mode=mode, window=q["window"], phases=phases[i])
        ]

    bench("BM25", ours("bm25"))
    bench("Dense, static (potion-base-2M)", ours("dense"))
    mini = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    vectors = mini.encode([c.text for c in index.chunks], normalize_embeddings=True, batch_size=64)

    def mini_scores(q: str) -> dict[str, float]:
        return index._collapse(vectors @ mini.encode([q], normalize_embeddings=True)[0])

    def top(scores: dict[str, float], k: int = 10) -> list[str]:
        return sorted(scores, key=lambda d: (-scores[d], d))[:k]

    bench("Dense, transformer (MiniLM-L6)", lambda i, q: top(mini_scores(q["q"])))
    bench("Hybrid (BM25 + static)", ours("hybrid"))
    bench("Hybrid (BM25 + MiniLM)", lambda i, q: top(index.fuse(index.sparse(q["q"]), mini_scores(q["q"]))))
    cross = CrossEncoder(
        "cross-encoder/ms-marco-MiniLM-L6-v2", device="mps"
    )  # the CPU backend returns NaN for this model with torch 2.16

    def reranked(i: int, q: dict) -> list[str]:
        ids = [h.notice.id for h in index.search(q["q"], 20, mode="hybrid")]
        s = cross.predict([(q["q"], f"{index.notices[d].title} {index.notices[d].text}") for d in ids])
        assert np.isfinite(s).all(), "reranker returned non-finite scores"
        return [d for _, d in sorted(zip(-s, ids, strict=True))]

    bench("Hybrid + cross-encoder rerank (GPU)", reranked)
    bench("Hybrid + structured rerank", ours("rerank"))
    bench("Hybrid + structured + temporal", ours("temporal"))
    save("retrieval", {"documents": len(docs), "chunks": len(index.chunks), "synthetic_documents": len(NOTICES),
                       "queries": len(qs), "real_queries": sum(q["kind"] == "real" for q in qs), "systems": results})  # fmt: skip
    print(len(docs), "documents", len(qs), "queries")


if __name__ == "__main__":
    main()
