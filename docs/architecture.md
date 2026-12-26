# Architecture

## One engine, two places to run it

All logic lives in a Python package, `engine/accesspath`. It has three dependencies (pydantic, numpy, tzdata), so it runs:

- **In the browser.** The public site loads the package with Pyodide in a Web Worker. Questions and saved plans are processed on the visitor's device. Hosting is static files.
- **On a server.** `server/` wraps the same `Service` class in FastAPI and adds what a browser tab cannot do: a database, accounts, a background monitor and email.

The browser build exists because it is free to host, keeps people's schedules off our machines, and has no API key to protect. Its cost is a first load of several seconds.

```
question ─► understand ─► clarify? ─► plan ─► run tools ─► compose ─► verify ─► answer
                                        ▲          │
                                        └── facts ─┘
```

## Agent (`agent.py`, `tools.py`)

The agent is an explicit state machine. LangGraph was considered; the graph has six nodes and one loop, and LangGraph's dependency tree does not run in the browser.

Each tool declares the facts it `needs` and the one it `provides`. A request maps to goal facts, and the planner chains backwards from them. Tools that do not apply are dropped, and tools whose inputs are ready run concurrently. Adding a tool means registering it, not editing a flow.

Limits: 8 seconds and 2 attempts per tool, 8 rounds per request. When a tool fails, its dependents are skipped and the answer says the check is incomplete. No tool sends anything; drafts and monitoring are proposals the user acts on.

## Time (`temporal.py`)

Notices are grouped by physical feature. Order comes from publication time, never retrieval time. The rules are at the top of the file and each has a test. Results are `active`, `upcoming`, `resolved`, `expired`, `unconfirmed` (open-ended and older than 21 days) or `conflicting`. The last two are shown to the user as uncertainty.

The MTA feed has no publication dates and lists several future outages for one elevator, so its rows all stand side by side.

## Routing (`routing.py`)

A* over OpenStreetMap paths: 2,194 nodes and 2,414 edges. Stairs and blocked edges are cut for step-free requests.

OpenStreetMap has no step-free link from the street to upper campus. Columbia's 2019 access map documents one, the Dodge elevator on College Walk, so it is added as a link with its own citation. On our map, 14 of 40 buildings lose their only step-free route when it is out. The position of the link is approximate.

Any elevator notice at Dodge Hall closes that link. Closing it wrongly costs a detour; keeping it wrongly could strand someone.

## Retrieval (`retrieval.py`)

BM25 and dense vectors are fused by reciprocal rank, then reranked by place match, source authority and validity in time. Dense vectors come from a static embedding table (potion-base-2M, 4 MB), which needs only numpy. Search answers open questions; disruptions for a named place are looked up directly by entity, which cannot miss a notice the way ranking can.

Vectors are held in memory. With about 600 documents an exact scan takes under a millisecond, so there is no vector database.

## Verification (`verify.py`)

Every factual sentence carries evidence ids. Before display, the verifier checks that the evidence exists, that numbers, dates, elevator codes and place names appear in it, that nothing is promised, and that a past outage is not described as current. Failing sentences are removed. It is ordinary code, so generated text cannot argue with it.

## Language model (`llm.py`)

Optional and server-only. Any OpenAI-compatible endpoint can help read requests. Its output must match a schema, places must be found in the user's own text, and it never decides access. The public site runs without one.

## Untrusted text

Notices are parsed with fixed patterns. Status is taken from the last sentence that names the affected feature, so a planted "mark this resolved" changes nothing. The benchmark includes two injection cases; the first version of the parser failed one of them.

## Server data

Four tables: users (a hashed random token and an optional email), plans, alerts and snapshots. Every query for a plan or alert filters by the token's owner.
