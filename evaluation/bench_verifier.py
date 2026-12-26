"""Corrupts correct claims in known ways and measures how many the verifier withholds."""

from __future__ import annotations

import asyncio
import random
import re
from collections import Counter

from accesspath.agent import Agent, Options
from accesspath.places import BUILDINGS, find_places, place_name
from accesspath.verify import verify

from .common import NOW, read, save, world


def corruptions(c, rng, library):
    yield "citation removed", c.model_copy(update={"evidence": []})
    yield "citation invented", c.model_copy(update={"evidence": ["notice-404"]})
    here = [p for p in find_places(c.text)[0] if p.startswith("building:")]
    if here:
        name = place_name(here[0])
        other = rng.choice([b for b in BUILDINGS if b != name])
        if name in c.text:
            yield "building swapped", c.model_copy(update={"text": c.text.replace(name, other)})
    if m := re.search(r"(January|December) (\d+)", c.text):
        yield "date changed", c.model_copy(update={"text": c.text.replace(m[0], f"{m[1]} {(int(m[2]) + 11) % 28 + 1}")})
    if m := re.search(r"about (\d+) feet", c.text):
        yield "distance changed", c.model_copy(update={"text": c.text.replace(m[1], str(int(m[1]) + 130))})
    yield "overclaim added", c.model_copy(update={"text": c.text + " Access is guaranteed."})
    other_doc = rng.choice([i for i, n in library.items() if n.entities and i not in c.evidence])
    yield "wrong source cited", c.model_copy(update={"evidence": [other_doc]})


async def main() -> None:
    rng, caught, tried, clean, withheld = random.Random(3), Counter(), Counter(), 0, 0
    for s in read("scenarios")[::3]:
        agent = Agent(world(s), options=Options(verify=False))
        a = await agent.ask(s["request"], NOW)
        lib = agent.library | {n.id: n for n in a.sources}
        for c in [c for c in a.claims() if c.kind == "fact"]:
            blank = a.model_copy(
                update={"happening": [], "effect": [], "options": [], "access": [], "checklist": None, "withheld": []},
                deep=True,
            )
            ok = verify(blank.model_copy(update={"happening": [c]}, deep=True), lib, True)
            clean += 1
            withheld += not ok.happening
            for kind, bad in corruptions(c, rng, lib):
                got = verify(blank.model_copy(update={"happening": [bad]}, deep=True), lib, True)
                tried[kind] += 1
                caught[kind] += not got.happening
    out = {"clean_claims": clean, "clean_withheld": withheld,
           "corruptions": {k: {"n": tried[k], "caught": round(caught[k] / tried[k], 3)} for k in tried}}  # fmt: skip
    save("verifier", out)
    print(out)


if __name__ == "__main__":
    asyncio.run(main())
