"""Rewrite the tables in docs/evaluation.md from evaluation/results/*.json.

python -m evaluation.report
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]


def load(name: str) -> dict:
    return json.loads((ROOT / f"evaluation/results/{name}.json").read_text())


def table(head: list[str], rows: list[list]) -> str:
    lines = [head, ["---", *["---:"] * (len(head) - 1)], *rows]
    return "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in lines)


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def agent() -> str:
    first, final, llm = load("agent_test_first_run")["systems"], load("agent_test")["systems"], load("llm")["systems"]
    rows = [
        [k, pct(v["test_split"]["accuracy"]), f"{v['test_split']['macro_f1']:.2f}", pct(v["test_split"]["missed_disruptions"]),
         pct(v["test_split"]["irrelevant_alerts"])]
        for k, v in llm.items() if "test_split" in v
    ]  # fmt: skip
    for label, runs in (("first run", first), ("final", final)):
        for k in (
            "agent, no temporal reasoning, no verifier",
            "agent with verifier, no temporal reasoning",
            "full agent",
        ):
            v = runs[k]
            rows.append([f"{k[0].upper() + k[1:]} ({label})", pct(v["accuracy"]), f"{v['macro_f1']:.2f}",
                         pct(v["missed_disruptions"]), pct(v["irrelevant_alerts"])])  # fmt: skip
    return table(["System", "Accuracy", "Macro-F1", "Missed disruptions", "Irrelevant alerts"], rows)


def llm() -> str:
    rows = [[k, v["n"], pct(v["accuracy"]), pct(v["citation_precision"]), v["failed_calls"], v["tokens_in_per_request"],
             v["tokens_out_per_request"], v["latency_p50_ms"], v["latency_p95_ms"]]
            for k, v in load("llm")["systems"].items() if "rows" in v]  # fmt: skip
    return table(
        [
            "System",
            "Requests",
            "Accuracy",
            "Citations correct",
            "Failed calls",
            "Tokens in",
            "Tokens out",
            "P50 ms",
            "P95 ms",
        ],
        rows,
    )


def retrieval() -> str:
    rows = [[k, *(f"{v['all'][m]:.2f}" for m in ("hit@1", "recall@5", "precision@5", "mrr", "ndcg@5")),
             pct(v["all"]["stale_ranked_first"]), v["latency_ms_p50"]] for k, v in load("retrieval")["systems"].items()]  # fmt: skip
    return table(
        ["System", "Hit@1", "Recall@5", "Precision@5", "MRR", "nDCG@5", "Stale notice ranked above current", "P50 ms"],
        rows,
    )


def relevance() -> str:
    rows = [[k, pct(v["accuracy"]), f"{v['macro_f1']:.2f}", pct(v["missed_disruptions"]), pct(v["irrelevant_alerts"])]
            for k, v in load("relevance")["systems"].items()]  # fmt: skip
    return table(["Classifier", "Accuracy", "Macro-F1", "Missed disruptions", "Irrelevant alerts"], rows)


def per_class() -> str:
    v = load("agent_test")["systems"]["full agent"]
    names = list(v["confusion"])
    rows = [
        [g.replace("_", " "), *v["confusion"][g].values(), v["per_class"][g]["precision"], v["per_class"][g]["recall"]]
        for g in names
    ]
    return table(["Gold \\ predicted", *(n.replace("_", " ") for n in names), "Precision", "Recall"], rows)


def verifier() -> str:
    d = load("verifier")
    return table(
        ["Corruption", "Claims", "Caught"], [[k, v["n"], pct(v["caught"])] for k, v in d["corruptions"].items()]
    )


def latency() -> str:
    rows = [[k[0].upper() + k[1:], v["mean_ms"], v["p50_ms"], v["p95_ms"], v["tool_calls_per_task"], pct(v["identical_answers"])]
            for k, v in load("latency")["systems"].items()]  # fmt: skip
    return table(["Configuration", "Mean ms", "P50 ms", "P95 ms", "Tool calls", "Same answer as production"], rows)


def main() -> None:
    path = ROOT / "docs/evaluation.md"
    text = path.read_text()
    for fn in (agent, llm, retrieval, relevance, per_class, verifier, latency):
        mark = fn.__name__
        text, n = re.subn(
            rf"(<!-- {mark} -->\n).*?(<!-- end -->)", lambda m, f=fn: m[1] + f() + "\n" + m[2], text, flags=re.S
        )
        assert n == 1, mark
    path.write_text(text)


if __name__ == "__main__":
    main()
