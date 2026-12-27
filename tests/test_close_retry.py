"""A close the venue refuses is tried again, never forgotten.

Seen live: Fortell answered an exit with 503 "server fault, retry: true". ``Trader._close``
journalled "failed" and nothing tried again: the exit signal had been used up, so the position
rode to its stop, its target or the kill switch, and a refused kill-switch close was not
retried either.
"""
import time

import pytest

from dashboard import adapters, secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}
REFUSAL = 'Fortell refused the request (503): {"error": "server fault", "retry": true}'


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


class Clock:
    """The engine's clock, moved by hand."""

    def __init__(self, monkeypatch):
        self.now = time.time()
        monkeypatch.setattr(trader.time, "time", lambda: self.now)

    def advance(self, seconds):
        self.now += seconds


class Refusing:
    """The venue refuses the next ``n`` closes, then takes them."""

    def __init__(self, monkeypatch, n):
        self.left, self.calls = n, 0
        real = fake.FakeAdapter.close

        def close(ad, symbol):
            self.calls += 1
            if self.left > 0:
                self.left -= 1
                raise adapters.AdapterError(REFUSAL)
            return real(ad, symbol)

        monkeypatch.setattr(fake.FakeAdapter, "close", close)


def sig(action="long", stop=59_400.0, target=61_200.0, ago=30):
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, stop, target, "test")


def events(name):
    return [e for e in trader.journal(1000)[::-1] if e["event"] == name]


def test_a_refused_close_is_retried_until_it_closes(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    clock = Clock(monkeypatch)
    venue = Refusing(monkeypatch, 2)
    ev = t.handle_signal(sig("flat"), AUTO, RISK)
    assert ev["event"] == "failed" and ev["action"] == "close"
    pending = t.positions()["test:BTCUSDT"]["pending_close"]
    assert pending["reason"] == "exit signal" and pending["attempts"] == 1

    t.reconcile()                                    # too soon: no retry yet
    assert venue.calls == 1
    clock.advance(trader.CLOSE_RETRY_DELAYS[0])
    t.reconcile()                                    # retry 1: refused again, journalled
    assert venue.calls == 2
    assert t.positions()["test:BTCUSDT"]["pending_close"]["attempts"] == 2
    clock.advance(trader.CLOSE_RETRY_DELAYS[1])
    t.reconcile()                                    # retry 2: taken
    assert venue.calls == 3
    assert t.positions() == {}
    fails = events("failed")
    assert [f["attempt"] for f in fails] == [1, 2] and all(f["error"] == REFUSAL for f in fails)
    closes = events("closed")
    assert len(closes) == 1 and closes[0]["reason"] == "exit signal" and closes[0]["exit"] == 60_000.0


def test_after_the_fast_retries_it_fails_loudly_and_keeps_trying_slowly(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    clock = Clock(monkeypatch)
    fast = len(trader.CLOSE_RETRY_DELAYS) + 1
    venue = Refusing(monkeypatch, fast + 2)
    t.handle_signal(sig("flat"), AUTO, RISK)
    for delay in trader.CLOSE_RETRY_DELAYS:
        clock.advance(delay)
        t.reconcile()
    assert venue.calls == fast
    loud = events("close_failed")
    assert len(loud) == 1 and loud[0]["attempts"] == fast and loud[0]["symbol"] == "BTCUSDT"
    assert "still open" in loud[0]["message"]
    assert loud[0]["unprotected"] is False
    clock.advance(trader.CLOSE_RETRY_DELAYS[-1])     # the slow pace now: not yet
    t.reconcile()
    assert venue.calls == fast
    clock.advance(trader.CLOSE_RETRY_SLOW)
    t.reconcile()
    assert venue.calls == fast + 1 and "test:BTCUSDT" in t.positions()   # never dropped
    clock.advance(trader.CLOSE_RETRY_SLOW)
    t.reconcile()
    clock.advance(trader.CLOSE_RETRY_SLOW)
    t.reconcile()
    assert t.positions() == {} and len(events("closed")) == 1
    assert len(events("close_failed")) == 1                               # said loudly once


def test_a_refused_kill_switch_close_is_retried(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    clock = Clock(monkeypatch)
    Refusing(monkeypatch, 1)
    res = t.kill(True)
    assert res["closed"] == [] and res["failed"][0]["event"] == "failed"   # never counted as closed
    assert t.positions()["test:BTCUSDT"]["pending_close"]["reason"] == "kill switch"
    clock.advance(trader.CLOSE_RETRY_DELAYS[0])
    t.reconcile()
    assert t.positions() == {}
    assert events("closed")[0]["reason"] == "kill switch"


def test_a_pending_close_the_venue_already_did_is_recorded_once(t, monkeypatch):
    """While a close waits to be retried, the stop fires at the venue. The stop is recorded
    once, as soon as a second read confirms the position gone (one read is never enough), and
    the close is not sent again meanwhile."""
    t.handle_signal(sig(), AUTO, RISK)
    clock = Clock(monkeypatch)
    venue = Refusing(monkeypatch, 1)
    t.handle_signal(sig("flat"), AUTO, RISK)
    fake.BOOK["positions"].clear()
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    clock.advance(trader.CLOSE_RETRY_DELAYS[0])
    t.reconcile()                              # the retry finds nothing: one read, kept open
    assert "test:BTCUSDT" in t.positions() and events("closed") == []
    clock.advance(trader.CLOSE_RETRY_DELAYS[0])
    t.reconcile()                              # the second read confirms it gone
    assert t.positions() == {}
    closes = events("closed")
    assert len(closes) == 1 and closes[0]["exit"] == 59_400.0
    assert venue.calls <= 2


def test_a_reversal_whose_close_is_refused_does_not_open_the_other_side(t, monkeypatch):
    """Opening the short with the long still open would overwrite the long's record: the long
    stays open at the venue with nothing tracking it."""
    t.handle_signal(sig(), AUTO, RISK)
    Refusing(monkeypatch, 1)
    ev = t.handle_signal(sig("short", stop=60_600.0, target=58_800.0, ago=20), AUTO, RISK)
    assert ev["event"] == "failed"
    held = t.positions()["test:BTCUSDT"]
    assert held["side"] == "long" and held["pending_close"]["reason"] == "reversed by a new signal"
    assert [o[0] for o in fake.BOOK["orders"]].count("open") == 1


def test_a_stale_retry_never_closes_the_position_that_replaced_it(t, monkeypatch):
    """Reconcile retries from its snapshot. If the refused position was closed and a new one
    opened on the same market before the retry runs, the retry must leave the new one alone."""
    t.handle_signal(sig(), AUTO, RISK)
    stale = t.positions()
    stale["test:BTCUSDT"]["pending_close"] = {"reason": "exit signal", "attempts": 1, "next_try": 0}
    t.handle_signal(sig("flat"), AUTO, RISK)                  # closed by the exit signal
    new = t.handle_signal(sig(ago=10), AUTO, RISK)            # a new long on the same market
    assert new["event"] == "opened"
    real = trader.Trader.positions
    served = []

    def positions(self):
        if not served:                                        # reconcile's snapshot: stale
            served.append(1)
            return {k: dict(v) for k, v in stale.items()}
        return real(self)

    monkeypatch.setattr(trader.Trader, "positions", positions)
    t.reconcile()
    held = real(t).get("test:BTCUSDT")
    assert held and held["order_id"] == new["order_id"], "the retry closed the new position"
    assert len(events("closed")) == 1
