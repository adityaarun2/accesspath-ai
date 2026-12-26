"""Agent ablations on the scenario benchmark. Usage: python -m evaluation.bench_agent [dev|test|all]"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import replace

from accesspath import tools
from accesspath.agent import Agent, Options
from accesspath.models import AccessStatus, DisruptionState, Phase
from accesspath.temporal import feature_key
from accesspath.verify import verify

from .common import NOW, RANK, accuracy_interval, read, report, save, split, world

TEMPORAL = "resolve_conflicting_notices"


async def no_temporal(state):
    """Ablation: every outage notice counts as current; restorations and dates are ignored."""
    out = [DisruptionState(key=feature_key(n), phase=Phase.ACTIVE, notice_id=n.id, evidence=[n.id], reason="Reported.")
           for n in state.facts["notices"] if n.status == "outage"]  # fmt: skip
    return out, "temporal reasoning disabled"


SYSTEMS = {
    "agent, no temporal reasoning, no verifier": (False, False),
    "agent with verifier, no temporal reasoning": (False, True),
    "agent with temporal reasoning, no verifier": (True, False),
    "full agent": (True, True),
}


def predicted(answer, demand: str) -> tuple[str, list[str]]:
    best, cited = "irrelevant", []
    for d in answer.disruptions:
        if RANK[d.impact] > RANK[best]:
            best, cited = d.impact.value, list(d.evidence)
        elif d.impact.value == best and best != "irrelevant":
            cited += d.evidence
    return best, cited


async def run(which: str) -> dict:
    scenarios = [s for s in read("scenarios") if which in ("all", split(s["family"]))]
    original = tools.REGISTRY[TEMPORAL]
    results: dict = {}
    agents: dict = {}  # an index is reused only for the identical set of notices
    for name, (temporal, check) in SYSTEMS.items():
        tools.REGISTRY[TEMPORAL] = original if temporal else replace(original, run=no_temporal)
        rows, bad_cites, cites, unsupported, claims, tool_ok, tool_n = [], 0, 0, 0, 0, 0, 0
        for s in scenarios:
            key = (s["place"], *s["notices"])
            agent = agents.get(key) or agents.setdefault(key, Agent(world(s)))
            agent.options = Options(verify=check)
            a = await agent.ask(s["request"], NOW)
            pred, cited = predicted(a, s["place"])
            rows.append({"id": s["id"], "family": s["family"], "gold": s["label"], "pred": pred, "headline": a.headline,
                         "status": a.status.value, "parsed_place": a.request.places == [s["place"]],
                         "parsed_time": bool(a.request.window) and a.request.window.start.isoformat() == s["visit"],
                         "false_clear": s["label"] == "directly_relevant" and a.status is AccessStatus.DOCUMENTED})  # fmt: skip
            cites += len(cited)
            bad_cites += sum(c not in s["notices"] for c in cited)
            tool_n += len(a.activity)
            tool_ok += sum(t.ok for t in a.activity)
            total = len(a.claims())
            audited = verify(
                a.model_copy(deep=True, update={"withheld": []}), agent.library | {n.id: n for n in a.sources}, True
            )
            claims += total
            unsupported += total - len(audited.claims())
        results[name] = {
            **report(rows), "accuracy_95ci": accuracy_interval(rows),
            "citation_precision": round(1 - bad_cites / cites, 3) if cites else None,
            "unsupported_claim_rate": round(unsupported / claims, 4), "claims": claims,
            "false_accessible": sum(r["false_clear"] for r in rows),
            "place_parsed": round(sum(r["parsed_place"] for r in rows) / len(rows), 3),
            "time_parsed": round(sum(r["parsed_time"] for r in rows) / len(rows), 3),
            "tool_success": round(tool_ok / tool_n, 4),
            "errors": [{k: r[k] for k in ("id", "gold", "pred", "headline")} for r in rows if r["gold"] != r["pred"]],
        }  # fmt: skip
    tools.REGISTRY[TEMPORAL] = original
    return results


async def special() -> dict:
    """Abstention, clarification, injection: does the agent do the right kind of thing?"""
    snap = world(read("scenarios")[0]).model_copy(update={"notices": []})
    rows = []
    for s in read("special"):
        a = await Agent(snap).ask(s["request"], NOW)
        got = ("abstain" if a.status is AccessStatus.UNAVAILABLE else "clarify") if a.clarification else (
            "disruption" if a.status in {AccessStatus.DISRUPTION, AccessStatus.ALTERNATIVE} else "answer")  # fmt: skip
        rows.append({"id": s["id"], "expect": s["expect"], "got": got})
    return {"n": len(rows), "correct": sum(r["expect"] == r["got"] for r in rows), "rows": rows}


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = {"split": which, "systems": asyncio.run(run(which)), "special": asyncio.run(special())}
    save(sys.argv[2] if len(sys.argv) > 2 else f"agent_{which}", out)
    for k, v in out["systems"].items():
        print(f"{k:45} acc {v['accuracy']} {v['accuracy_95ci']} F1 {v['macro_f1']} missed {v['missed_disruptions']} "
              f"irrelevant alerts {v['irrelevant_alerts']} cites {v['citation_precision']} unsup {v['unsupported_claim_rate']}")  # fmt: skip
    v = out["systems"]["full agent"]
    print(
        {k: v[k] for k in ("place_parsed", "time_parsed", "tool_success", "false_accessible")},
        "special",
        out["special"]["correct"],
        "/",
        out["special"]["n"],
    )
    if which == "dev":
        for e in v["errors"]:
            print(e)
        print([r for r in out["special"]["rows"] if r["expect"] != r["got"]])


if __name__ == "__main__":
    main()
