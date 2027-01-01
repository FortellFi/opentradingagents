"""An entry signal to the other side of a trade the same strategy holds says two things: leave this
trade, and open the other one. Whatever stops the second must not stop the first. Fakes only."""
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


@pytest.fixture
def t():
    """A trader that holds a long of s1."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    return tr


def sig(action="long", ago=30, strategy="s1"):
    stop, target = (59_400.0, 61_200.0) if action == "long" else (60_600.0, 58_800.0)
    return signals.make(strategy, "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000, action,
                        60_000.0, stop, target, "test")


def events(name):
    return [e for e in trader.journal(1000) if e["event"] == name]


def only_closed(t):
    return t.positions() == {} and len(events("closed")) == 1 and len(events("opened")) == 1


@pytest.mark.parametrize("risk", [RISK, {**RISK, "allow_short": False}])
def test_off(t, risk):
    ev = t.handle_signal(sig("short"), {**AUTO, "mode": "off"}, risk)
    assert ev["event"] == "closed" and "turned short" in ev["reason"]
    assert only_closed(t) and t.approvals() == []


@pytest.mark.parametrize("mode", ["auto", "ask", "off"])
def test_an_expired_reversal(t, mode):
    late = sig("short", ago=3600)
    assert time.time() > late["expires_at"]
    ev = t.handle_signal(late, {**AUTO, "mode": mode}, RISK)
    assert ev["event"] == "closed" and only_closed(t) and t.approvals() == []


def test_new_trades_stopped(t):
    t.set_stop_entries(True)
    assert t.handle_signal(sig("short"), AUTO, RISK)["event"] == "rejected"
    assert only_closed(t)


def test_ask_closes_now_and_asks_for_the_entry(t):
    assert t.handle_signal(sig("short"), {**AUTO, "mode": "ask"}, RISK)["status"] == "pending"
    assert only_closed(t)


def test_the_kill_switch(t, monkeypatch):
    """It closes everything itself; a trade still there then is also closed by its reversal."""
    monkeypatch.setattr(t, "kill_on", lambda *a, **k: True)
    assert t.handle_signal(sig("short"), AUTO, RISK)["event"] == "rejected"
    assert only_closed(t)


def test_a_strategy_that_may_not_short(t):
    assert t.handle_signal(sig("short"), AUTO, {**RISK, "allow_short": False})["event"] == "closed"
    assert only_closed(t)


@pytest.mark.parametrize("mode, ago", [("off", 30), ("auto", 3600)])
def test_what_is_not_a_reversal_of_this_trade_closes_nothing(t, mode, ago):
    s = {**AUTO, "mode": mode}
    t.handle_signal(sig("long", ago=ago), s, RISK)                    # the side it holds
    t.handle_signal(sig("short", ago=ago, strategy="s2"), s, RISK)    # another strategy
    older = {**sig("short", ago=ago), "fingerprint": "a" * 64}
    p = t.positions()
    p["test:BTCUSDT"]["fingerprint"] = "b" * 64
    t._save_positions(p)
    t.handle_signal(older, s, RISK)                                   # another version of it
    assert "test:BTCUSDT" in t.positions() and events("closed") == []


def test_a_retry_of_an_expired_entry_never_closes(t):
    ev = t._handle_signal(sig("short", ago=3600), AUTO, RISK, {"id": "x", "first_at": time.time()})
    assert "test:BTCUSDT" in t.positions() and events("closed") == [] and (ev or {}).get("event") != "closed"
