import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from accesspath.agent import Agent
from accesspath.clock import NY
from accesspath.models import Notice, NoticeStatus, Origin, SourceState
from accesspath.snapshot import Snapshot, build

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 28, 9, 0, tzinfo=NY)  # a Monday


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


@pytest.fixture
def raw():
    return {"mta": load("mta"), "streets": load("streets")}


@pytest.fixture
def live(raw):
    return Agent(build(raw, NOW))


def ago(**kw):
    return NOW - timedelta(**kw)


def notice(nid="n1", status=NoticeStatus.OUTAGE, place="building:lerner-hall", **kw):
    base = {"category": "elevator", "origin": Origin.SYNTHETIC, "source": "test", "title": "Elevator notice",
            "text": "Elevator notice.", "published": ago(days=1)}  # fmt: skip
    return Notice(id=nid, status=status, entities=[place] if place else [], **{**base, **kw})


def agent_with(*notices):
    ok = SourceState(id="mta", name="test", url="", status="ok", retrieved=NOW)
    return Agent(Snapshot(generated=NOW, sources=[ok], notices=list(notices)))


def ask(agent, text, now=NOW, **kw):
    return asyncio.run(agent.ask(text, now, **kw))
