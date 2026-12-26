import asyncio
from datetime import datetime, timedelta

from accesspath.agent import Agent
from accesspath.clock import NY, local
from accesspath.models import NoticeStatus
from accesspath.monitor import Plan, check, next_window
from accesspath.snapshot import build

from .conftest import NOW, agent_with, ago, notice

PLAN = Plan(id="p1", label="Seminar", place="building:lerner-hall", start=NOW + timedelta(hours=2))


def run(plan, agent, now=NOW):
    return asyncio.run(check(plan, agent, now))


def test_alert_once_then_update_when_restored():
    plan, alerts = run(PLAN, agent_with(notice()))
    assert [a.kind for a in alerts] == ["disruption"]
    plan, alerts = run(plan, agent_with(notice()))
    assert alerts == []
    fixed = agent_with(notice(published=ago(days=1)), notice("r", NoticeStatus.RESTORED, published=ago(hours=1)))
    plan, alerts = run(plan, fixed)
    assert [a.kind for a in alerts] == ["update"]
    assert run(plan, fixed)[1] == []


def test_no_alert_for_unrelated_or_paused():
    assert run(PLAN, agent_with(notice(place="building:wien-hall")))[1] == []
    assert run(PLAN.model_copy(update={"paused": True}), agent_with(notice()))[1] == []


def test_weekly_plan_keeps_wall_clock_time_across_dst():
    p = Plan(id="p", place="building:kent-hall", start=datetime(2027, 3, 8, 10, tzinfo=NY), weekly=True)
    before = next_window(p, datetime(2027, 3, 8, 8, tzinfo=NY))
    after = next_window(p, datetime(2027, 3, 14, 12, tzinfo=NY))  # clocks changed that morning
    assert (before.start.hour, after.start.hour) == (10, 10)
    assert after.start.date().isoformat() == "2027-03-15"
    assert after.start.timestamp() - before.start.timestamp() == 7 * 86400 - 3600


def test_event_across_the_clock_change_keeps_its_length():
    p = Plan(id="p", place="building:kent-hall", start=datetime(2027, 3, 14, 1, 30, tzinfo=NY), minutes=60)
    w = next_window(p, datetime(2027, 3, 14, 0, tzinfo=NY))
    assert w.end.timestamp() - w.start.timestamp() == 3600 and local(w.end).hour == 3


def test_finished_plans_stop():
    assert next_window(PLAN, NOW + timedelta(days=2)) is None
    weekly = PLAN.model_copy(update={"weekly": True, "until": NOW + timedelta(days=3)})
    assert next_window(weekly, NOW + timedelta(days=4)) is None


# --- ingestion ---


def test_failed_feed_keeps_old_notices_and_is_marked_stale(raw):
    first = build(raw, NOW)
    second = build({**raw, "mta": None}, NOW + timedelta(hours=1), first)
    assert second.source("mta").status == "stale" and second.source("mta").retrieved == NOW
    assert {n.id for n in second.notices} == {n.id for n in first.notices} and not second.gone


def test_empty_or_malformed_feed_counts_as_failure(raw):
    for bad in ([], {"error": 1}, [{"x": 1}], "nope"):
        assert build({**raw, "streets": bad}, NOW).source("streets").status == "failed"


def test_history_first_seen_and_no_longer_listed(raw):
    first = build(raw, NOW)
    later = build({**raw, "mta": raw["mta"][1:]}, NOW + timedelta(hours=1), first)
    assert [g.notice.feature for g in later.gone] == [raw["mta"][0]["equipment"]]
    assert all(n.first_seen == NOW for n in later.notices)


def test_escalators_and_duplicate_permits_are_dropped(raw):
    snap = build(raw, NOW)
    assert not [n for n in snap.notices if (n.feature or "").startswith("ES")]
    assert len([n for n in snap.notices if n.id.startswith("nyc")]) == 5


def test_unlisted_outage_gives_cautious_update(raw):
    first = build(raw, NOW)
    n = next(n for n in first.notices if n.feature == "EL142")
    p = Plan(id="p", place="station:153-a15", start=n.starts + timedelta(hours=1))
    plan, alerts = run(p, Agent(first))
    assert any("EL142" in a.detail for a in alerts)
    rest = [r for r in raw["mta"] if r["equipment"] != "EL142"]
    _, alerts = run(plan, Agent(build({**raw, "mta": rest}, NOW + timedelta(hours=1), first)))
    assert [a.kind for a in alerts] == ["update"] and "confirm before you rely on it" in alerts[0].detail
