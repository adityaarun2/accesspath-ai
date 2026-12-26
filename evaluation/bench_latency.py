"""Optimised versus unoptimised configurations on identical requests, answers compared for equality."""

from __future__ import annotations

import asyncio
import time

import numpy as np

from accesspath import retrieval, routing, tools
from accesspath.agent import Agent, Options, goals_for

from .common import NOW, read, save, world

REQUESTS = [s["request"] for s in read("scenarios")[:60]] + [
    "How do I report a broken elevator?", "What does Columbia say about ramps to lower campus?"]  # fmt: skip
SIMULATED_IO_S = 0.02


def signature(a) -> tuple:
    return a.headline, a.status, tuple(c.text for c in a.claims())


async def measure(agent_for, slow_io: bool = False) -> dict:
    ms, sigs, calls = [], [], []
    saved = dict(tools.REGISTRY)
    if slow_io:
        for name, t in saved.items():

            async def delayed(s, run=t.run):
                await asyncio.sleep(SIMULATED_IO_S)
                return await run(s)

            tools.REGISTRY[name] = tools.Tool(t.name, t.description, t.provides, delayed, t.needs, t.applies)
    for q in REQUESTS:
        t0 = time.perf_counter()
        a = await agent_for().ask(q, NOW)
        ms.append((time.perf_counter() - t0) * 1000)
        sigs.append(signature(a))
        calls.append(len(a.activity))
    tools.REGISTRY.update(saved)
    return {"mean_ms": round(float(np.mean(ms)), 2), "p50_ms": round(float(np.median(ms)), 2),
            "p95_ms": round(float(np.percentile(ms, 95)), 2), "tool_calls_per_task": round(float(np.mean(calls)), 2), "sig": sigs}  # fmt: skip


async def main() -> None:
    snap = world(read("scenarios")[0])
    warm = Agent(snap)
    await warm.ask(REQUESTS[0], NOW)
    out = {}

    def rebuild():
        routing.graph.cache_clear()
        retrieval.embedder.cache_clear()
        return Agent(snap)

    out["no caching: index, embeddings and graph rebuilt per request"] = await measure(rebuild)
    out["cached per snapshot (production)"] = await measure(lambda: warm)
    serial = Agent(snap, options=Options(parallel=False))
    out["20 ms simulated I/O per tool, sequential"] = await measure(lambda: serial, slow_io=True)
    out["20 ms simulated I/O per tool, parallel"] = await measure(lambda: warm, slow_io=True)

    # Selective planning against calling every applicable tool.
    original = goals_for
    from accesspath import agent as module

    module.goals_for = lambda req: [t.provides for t in tools.REGISTRY.values()]
    out["every tool called"] = await measure(lambda: warm, slow_io=True)
    module.goals_for = original
    base = out["cached per snapshot (production)"]["sig"]
    for v in out.values():
        v["identical_answers"] = round(float(np.mean([a == b for a, b in zip(v.pop("sig"), base, strict=True)])), 3)
    save("latency", {"requests": len(REQUESTS), "systems": out})
    for k, v in out.items():
        print(f"{k:62}", v)


if __name__ == "__main__":
    asyncio.run(main())
