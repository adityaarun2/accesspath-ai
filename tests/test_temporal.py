"""Temporal resolution rules. Each test names the real-world situation it protects against."""

from datetime import datetime, timedelta

import pytest

from accesspath.clock import NY
from accesspath.models import DailyHours, NoticeStatus, Phase, Window
from accesspath.temporal import resolve

from .conftest import NOW, ago, notice

VISIT = Window(start=NOW + timedelta(hours=1), end=NOW + timedelta(hours=2))
RESTORED = NoticeStatus.RESTORED


def phases(*notices, window=VISIT):
    return [s.phase for s in resolve(list(notices), window, NOW)]


def test_recent_open_ended_outage_is_active():
    assert phases(notice()) == [Phase.ACTIVE]


def test_restoration_published_later_closes_outage():
    assert phases(notice("a", published=ago(days=5)), notice("b", RESTORED, published=ago(days=2))) == [Phase.RESOLVED]


def test_restoration_published_earlier_does_not_close_outage():
    assert phases(notice("a", published=ago(days=2)), notice("b", RESTORED, published=ago(days=5))) == [Phase.ACTIVE]


def test_retrieval_time_never_orders_notices():
    """The old restoration was fetched a minute ago; that must not make it newer."""
    old = notice("b", RESTORED, published=ago(days=5), retrieved=NOW)
    assert phases(notice("a", published=ago(days=2), retrieved=ago(days=2)), old) == [Phase.ACTIVE]


def test_undated_restoration_is_a_conflict_not_a_fix():
    assert phases(notice("a"), notice("b", RESTORED, published=None)) == [Phase.CONFLICTING]


def test_simultaneous_contradiction_is_a_conflict():
    assert phases(notice("a", published=ago(minutes=20)), notice("b", RESTORED, published=ago(minutes=10))) == [
        Phase.CONFLICTING
    ]


def test_less_authoritative_restoration_is_a_conflict():
    assert phases(notice("a", authority=3, published=ago(days=2)),
                  notice("b", RESTORED, authority=1, published=ago(days=1))) == [Phase.CONFLICTING]  # fmt: skip


def test_restoration_of_another_elevator_does_not_count():
    assert phases(notice("a", feature="elevator-1", published=ago(days=3)),
                  notice("b", RESTORED, feature="elevator-2", published=ago(days=1))) == [Phase.ACTIVE]  # fmt: skip


def test_vague_restoration_does_not_clear_a_named_elevator():
    assert phases(notice("a", feature="elevator-1", published=ago(days=3)),
                  notice("b", RESTORED, published=ago(days=1))) == [Phase.ACTIVE]  # fmt: skip


def test_restoration_elsewhere_does_not_count():
    assert phases(notice("a", published=ago(days=3)),
                  notice("b", RESTORED, place="building:kent-hall")) == [Phase.ACTIVE]  # fmt: skip


def test_newer_outage_notice_replaces_older_one():
    first = notice("a", published=ago(days=5), starts=ago(days=5), ends=ago(days=1))
    extended = notice("b", published=ago(days=2), starts=ago(days=5), ends=NOW + timedelta(days=3))
    states = resolve([first, extended], VISIT, NOW)
    assert [(s.notice_id, s.phase, s.superseded) for s in states] == [("b", Phase.ACTIVE, ["a"])]


def test_separate_future_work_does_not_replace_current_outage():
    now_out = notice("a", published=ago(days=5), starts=ago(days=5), ends=NOW + timedelta(days=1))
    later = notice("b", published=ago(days=1), starts=NOW + timedelta(days=9), ends=NOW + timedelta(days=10))
    assert phases(now_out, later) == [Phase.ACTIVE, Phase.UPCOMING]


def test_expired_and_upcoming():
    assert phases(notice(starts=ago(days=5), ends=ago(hours=1))) == [Phase.EXPIRED]
    assert phases(notice(starts=NOW + timedelta(days=2))) == [Phase.UPCOMING]


def test_outage_after_restoration_for_scheduled_work_still_stands():
    planned = notice("a", published=ago(days=5), starts=NOW, ends=NOW + timedelta(days=1))
    assert phases(planned, notice("b", RESTORED, published=ago(days=2))) == [Phase.ACTIVE]


def test_old_open_ended_outage_is_unconfirmed():
    assert phases(notice(published=ago(days=60))) == [Phase.UNCONFIRMED]


def test_undated_outage_is_unconfirmed():
    assert phases(notice(published=None)) == [Phase.UNCONFIRMED]


@pytest.mark.parametrize(("hour", "expected"), [(23, Phase.ACTIVE), (3, Phase.ACTIVE), (12, Phase.UPCOMING)])
def test_overnight_restriction_applies_only_at_night(hour, expected):
    n = notice(starts=ago(days=3), ends=NOW + timedelta(days=9), daily=DailyHours(start="22:00", end="06:00"))
    start = datetime(2026, 12, 30, hour, tzinfo=NY)
    assert phases(n, window=Window(start=start, end=start + timedelta(hours=1))) == [expected]


def test_overlapping_disruptions_are_both_reported():
    assert phases(notice("a", feature="elevator-1"), notice("b", feature="elevator-2")) == [Phase.ACTIVE, Phase.ACTIVE]


def test_undated_feed_rows_for_one_elevator_all_stand():
    a = notice("a", feature="EL1", published=None, starts=ago(days=1), ends=NOW + timedelta(days=1))
    b = notice("b", feature="EL1", published=None, starts=NOW + timedelta(days=5), ends=NOW + timedelta(days=6))
    assert phases(a, b) == [Phase.ACTIVE, Phase.UPCOMING]
