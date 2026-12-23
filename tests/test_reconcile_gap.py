"""Misses of a protected position count as one run only while the reads go on. Proven by a
fault-injection run: one read missed a position whose stop was still listed, the laptop
slept 11 minutes, the first read after it missed again, and the app booked it closed and
cancelled the stop of a live position. Fakes only, no network."""
import time

import pytest

from dashboard import signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0}


class Clock:
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(time, "time", c)
    return c


@pytest.fixture
def t(clock, monkeypatch):
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    sig = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(clock.t) - 30) * 1000,
                       "long", 60_000.0, 59_400.0, 61_200.0, "test")
    assert tr.handle_signal(sig, {"connection": "test", "mode": "auto"}, RISK)["event"] == "opened"
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: True, raising=False)
    return tr


def test_a_sleep_between_two_misses_never_cancels_the_stop(t, clock):
    held = fake.BOOK["positions"].pop("BTCUSDT")      # one read misses it; its stop is listed
    t.reconcile()
    clock.t += 660                                     # the computer sleeps 11 minutes
    t.reconcile()                                      # the first read after waking misses it again
    assert "test:BTCUSDT" in t.positions()
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", []), "the stop of a live position was cancelled"
    assert [e for e in trader.journal(100) if e["event"] in ("closed", "closed_after_missing")] == []
    fake.BOOK["positions"]["BTCUSDT"] = held


def test_misses_that_go_on_across_the_window_still_close_it(t, clock):
    fake.BOOK["positions"].pop("BTCUSDT")
    for _ in range(11):                                # a read every minute for ten minutes
        t.reconcile()
        clock.t += 61
    t.reconcile()
    assert t.positions() == {}
    assert len([e for e in trader.journal(100) if e["event"] == "closed_after_missing"]) == 1


def test_an_outage_in_the_window_starts_the_clock_again(t, clock):
    fake.BOOK["positions"].pop("BTCUSDT")
    for _ in range(5):                                 # five minutes of misses
        t.reconcile()
        clock.t += 61
    clock.t += trader.MISS_GAP_SECONDS + 60            # then no read for three minutes
    for _ in range(6):                                 # six more minutes: 15 in all, 6 since the gap
        t.reconcile()
        clock.t += 61
    assert "test:BTCUSDT" in t.positions()
