"""Two waiting requests for one market never become two positions: the engine keeps one record per
connection and market, so a second fill would overwrite the first and leave part of the position
at the exchange with nothing tracking it."""
import time

import pytest

from dashboard import state, trader
from dashboard.adapters import fake
from test_close_retry import events
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - fixtures

ASK = {"connection": "test", "mode": "ask"}


def bar(ago):
    return (int(time.time()) - ago) * 1000


def opens():
    return [o for o in fake.BOOK["orders"] if o[0] == "open"]


def test_a_newer_request_replaces_the_older_one(t):  # noqa: F811
    old = t.handle_signal(sig(bar_ts=bar(50)), ASK, RISK)
    new = t.handle_signal(sig(bar_ts=bar(20)), ASK, RISK)
    assert [a["id"] for a in t.approvals()] == [new["id"]]
    with pytest.raises(trader.TradeError):
        t.decide(old["id"], True)
    assert t.decide(new["id"], True)["event"] == "opened"
    assert len(opens()) == 1
    assert events("approvals_cancelled")[0]["reason"] == "replaced by a newer signal"


def test_an_opposite_request_replaces_the_older_one(t):  # noqa: F811
    old = t.handle_signal(sig(bar_ts=bar(50)), ASK, RISK)
    new = t.handle_signal(sig("short", stop=60_600.0, target=58_800.0, bar_ts=bar(20)), ASK, RISK)
    with pytest.raises(trader.TradeError):
        t.decide(old["id"], True)
    assert t.decide(new["id"], True)["side"] == "short" and len(opens()) == 1


@pytest.mark.parametrize("second", [
    dict(action="long"), dict(action="short", stop=60_600.0, target=58_800.0)])
def test_a_second_approval_is_refused_while_the_first_is_open(t, second):  # noqa: F811
    """Even when two requests are waiting at once (written before the update, or by a second
    process), approving both opens one position."""
    a = t.handle_signal(sig(bar_ts=bar(50)), ASK, RISK)
    first = state.read_json(trader.APPROVALS, {})[a["id"]]
    b = t.handle_signal(sig(bar_ts=bar(20), **second), ASK, RISK)
    both = state.read_json(trader.APPROVALS, {})
    both[a["id"]] = first
    state.write_json(trader.APPROVALS, both)
    assert len(t.approvals()) == 2
    assert t.decide(a["id"], True)["event"] == "opened"
    before = t.positions()
    ev = t.decide(b["id"], True)
    assert ev["event"] == "rejected" and "already has a long open from this strategy" in ev["reasons"][0]
    assert len(opens()) == 1 and t.positions() == before


def test_requests_on_other_markets_strategies_and_connections_are_left_alone(t):  # noqa: F811
    fake.BOOK["prices"]["ETHUSDT"] = 60_000.0
    t.add_connection("two", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t.handle_signal(sig(), ASK, RISK)
    t.handle_signal(sig(symbol="ETHUSDT"), ASK, RISK)
    t.handle_signal(sig(strategy="s2"), ASK, RISK)
    t.handle_signal(sig(), {"connection": "two", "mode": "ask"}, RISK)
    assert len(t.approvals()) == 4


def test_a_reversal_still_closes_and_enters(t):  # noqa: F811
    auto = {"connection": "test", "mode": "auto"}
    t.handle_signal(sig(bar_ts=bar(50)), auto, RISK)
    ev = t.handle_signal(sig("short", stop=60_600.0, target=58_800.0, bar_ts=bar(20)), auto, RISK)
    assert ev["event"] == "opened" and ev["side"] == "short"
    assert events("closed")[0]["reason"] == "reversed by a new signal"
