"""The event pause and an entry that goes out late (events.mark_sending): a signal found when the app was back
on, a second try after a passing fault, a slow price source, an approval that waited. The pause holds it when it
covers the moment of the signal or the moment of sending. An entry on time, a backtest and a practice run are
decided at the candle close alone, as before. Made-up data, the fake exchange, no network."""
import time

import pytest
from test_entry_retry import (ASK, AUTO, CONN, KEY, RISK, dead_pid, deploy, due, edit_record,  # noqa: F401
                              fail_reads, rec, rows, sig, t)
from test_events import fake_cal, fresh_cache, no_network  # noqa: F401 - fixtures

from dashboard import adapters, events, late_signal, risk, whatif
from dashboard.adapters import fake

HOUR = 3600


@pytest.fixture(autouse=True)
def pause():
    """The person's rule: from 1.5 hours before an event to 1 hour after."""
    events.set_rule({"on": True, "kinds": list(events.KINDS), "before_hours": 1.5, "after_hours": 1.0},
                    source="dashboard", page=True)


def event_in(mp, seconds, **k):
    at = int((time.time() + seconds) * 1000)
    mp.setattr(events, "calendar", lambda: fake_cal([at], **k))


def came_near(ev):
    why = (ev.get("reasons") or [""])[0]
    return (ev["event"] == "rejected" and len(ev["reasons"]) == 1 and events.PHRASE in why
            and why.startswith("The event came near while this entry waited") and "entries resume at" in why)


def sent():
    return [o for o in fake.BOOK["orders"] if o[0] == "open"]


def test_a_late_automatic_entry_is_held_by_a_window_that_started_since(t, monkeypatch):  # noqa: F811
    late_signal.mark_run(time.time() - 60)             # the app was off when the candle closed
    event_in(monkeypatch, HOUR)
    ev = t.handle_signal(sig(age_s=2 * HOUR), AUTO, RISK)      # decided 3 hours before the event
    assert came_near(ev) and not sent() and not t.positions()
    assert rec(sig(bar=int(ev["signal"].split(":")[2])))["state"] == "done"      # not queued for later
    assert whatif.reason_group(ev["reasons"][0]) == "event_pause" and events.held_recently()[-1]["reasons"] == ev["reasons"]


def test_an_entry_on_time_is_decided_at_its_candle_close_alone(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, 1.5 * HOUR - 20)             # the window started 20 seconds ago, the candle closed 60 ago
    assert t.handle_signal(sig(age_s=60), AUTO, RISK)["event"] == "opened"


def test_an_entry_a_slow_price_source_brought_late_is_held_too(t, monkeypatch):  # noqa: F811
    late_signal.mark_run(time.time() - 9 * HOUR)       # awake all the time: nothing was missed
    late_signal.beat()
    event_in(monkeypatch, 1.5 * HOUR - 20)
    assert came_near(t.handle_signal(sig(age_s=events.ON_TIME_S + 30), AUTO, RISK))


def test_a_late_entry_is_held_by_the_moment_of_its_signal_or_sent_when_both_are_free(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, -1.5 * HOUR)                 # over half an hour ago, but the signal was inside it
    ev = t.handle_signal(sig(age_s=2 * HOUR), AUTO, RISK)
    assert ev["event"] == "rejected" and ev["reasons"][0].startswith("No new entries around a scheduled event")
    event_in(monkeypatch, 9 * HOUR)
    deploy(symbol="NODE")
    assert t.handle_signal(sig("NODE", age_s=2 * HOUR), AUTO, RISK)["event"] == "opened"


def test_a_strategys_own_pause_is_checked_again_with_the_persons_off(t, monkeypatch):  # noqa: F811
    events.set_rule({"on": False}, source="dashboard", page=True)
    event_in(monkeypatch, HOUR)
    s = {**sig(age_s=4 * HOUR - 60), events.SIGNAL_KEY: events.own({"before_hours": 2, "after_hours": 1})}
    assert came_near(t.handle_signal(s, AUTO, RISK))


def test_a_second_try_is_held_and_not_tried_again(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, 9 * HOUR)
    s = sig(age_s=30)
    fail_reads(monkeypatch)
    assert t.handle_signal(s, AUTO, RISK)["next_step"] == "retry"
    event_in(monkeypatch, 1.5 * HOUR - 5)              # the window started 5 seconds ago: even a quick retry is late
    assert due(t) == 1
    assert came_near(rows("rejected")[-1]) and not sent() and rec(s)["state"] == "done" and due(t) == 0


def test_a_second_try_outside_every_window_still_opens(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, 9 * HOUR)
    fail_reads(monkeypatch)
    t.handle_signal(sig(age_s=30), AUTO, RISK)
    assert due(t) == 1 and len(sent()) == 1 and KEY in t.positions()


def test_an_entry_a_stopped_run_never_sent_is_checked_after_the_restart(t, monkeypatch):  # noqa: F811
    from dashboard import entry_retry
    s = sig(age_s=30)
    entry_retry.begin(s, CONN, RISK)
    edit_record(s, run="gone", pid=dead_pid())
    event_in(monkeypatch, 1.5 * HOUR - 5)
    assert due(t) == 1 and came_near(rows("rejected")[-1]) and not sent()


def test_an_order_that_missed_its_fill_is_checked_as_late_again(t, monkeypatch):  # noqa: F811
    """The approval passed the check; the window starts between the order that did not fill and the next one."""
    event_in(monkeypatch, 9 * HOUR)
    a = t.handle_signal(sig(age_s=30), ASK, RISK)
    tried = []

    def no_fill(ad, *x, **k):
        tried.append(x)
        event_in(monkeypatch, 1.5 * HOUR - 5)
        raise adapters.NoFillError("nothing filled within the allowed slippage")
    monkeypatch.setattr(fake.FakeAdapter, "open", no_fill)
    assert came_near(t.decide(a["id"], True)) and len(tried) == 1


def test_a_late_signal_that_is_asked_is_checked_when_it_is_approved(t, monkeypatch):  # noqa: F811
    late_signal.set_choice("ask", source="dashboard", page=True)
    late_signal.mark_run(time.time() - 60)
    event_in(monkeypatch, HOUR)
    a = t.handle_signal(sig(age_s=2 * HOUR), AUTO, RISK)
    assert a["status"] == "pending"                    # nothing goes out by asking
    assert came_near(t.decide(a["id"], True)) and not sent()


def test_a_late_exit_and_the_close_of_a_reversal_never_wait_for_it(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, 9 * HOUR)
    assert t.handle_signal(sig(age_s=3 * HOUR), AUTO, RISK)["event"] == "opened"
    event_in(monkeypatch, HOUR)
    ev = t.handle_signal({**sig(age_s=2 * HOUR), "action": "short", "stop": 105.0, "target": 80.0, "id": "x:ZEPH:1:short"},
                         AUTO, RISK)
    assert came_near(ev) and not t.positions() and len(rows("closed")) == 1
    event_in(monkeypatch, 9 * HOUR)
    assert t.handle_signal(sig(age_s=20), AUTO, RISK)["event"] == "opened"
    event_in(monkeypatch, HOUR)
    assert t.handle_signal(sig(age_s=2 * HOUR, action="exit"), AUTO, RISK)["event"] == "closed"


def test_a_calendar_that_cannot_be_read_or_ends_holds_a_late_entry_as_it_holds_any(t, monkeypatch):  # noqa: F811
    monkeypatch.setattr(events, "calendar", lambda: (_ for _ in ()).throw(ValueError("damaged")))
    ev = t.handle_signal(sig(age_s=2 * HOUR), AUTO, RISK)
    assert ev["event"] == "rejected" and ev["reasons"] == [events._unread(ValueError("damaged"))["why"]]
    deploy(symbol="NODE")
    event_in(monkeypatch, -9 * HOUR, hi=int((time.time() + HOUR) * 1000))       # the known days end in an hour
    ev = t.handle_signal(sig("NODE", age_s=2 * HOUR), AUTO, RISK)
    assert "does not cover" in ev["reasons"][0] and "came near" not in ev["reasons"][0]


def test_a_practice_run_keeps_the_decision_of_the_candle_close(t, monkeypatch):  # noqa: F811
    event_in(monkeypatch, HOUR)
    order = t._size(sig(age_s=2 * HOUR), {"connection": CONN}, RISK)
    assert "event_recheck_now" not in order
    assert risk.check(order, t.practice_ctx(CONN, t.adapter(CONN)), t.cfg) == []


def test_with_no_rule_a_late_order_is_exactly_as_before(t):  # noqa: F811
    events.set_rule({"on": False}, source="dashboard", page=True)
    order = t._size(sig(age_s=2 * HOUR), {"connection": CONN}, RISK)
    assert events.mark_sending(dict(order), waited=True) == order
