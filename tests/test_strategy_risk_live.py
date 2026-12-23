"""A strategy's own risk settings mean the same live as in the backtest.

* ``allow_short: false``: a short signal is "flat". It closes this strategy's position and
  opens nothing (backtest.py turns the action into "flat").
* ``max_leverage``: no entry is larger than max_leverage x the account's equity (backtest.py
  caps qty at equity x max_leverage / price).
Neither ever blocks an exit. Fakes only, no network."""
import time

import pytest

from dashboard import backtest, secrets, signals, state, trader
from dashboard.adapters import fake

from conftest import make_candles

AUTO = {"connection": "test", "mode": "auto"}
NO_SHORT = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": False}


@pytest.fixture
def t(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=1_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True, "leverage": 5}, {"api_key": "k", "secret": "s"})
    return tr


def _sig(action, stop=None, price=60_000.0):
    return signals.make("s1", "1", "BTCUSDT", 3_600_000, "1h", int(time.time() * 1000) - 3_600_000,
                        action, price, stop, None, "test")


def _opens():
    return [o for o in fake.BOOK["orders"] if o[0] == "open"]


def test_a_short_from_a_strategy_that_does_not_short_opens_nothing(t):
    ev = t.handle_signal(_sig("short", 60_600.0), AUTO, NO_SHORT)
    assert ev["event"] == "skipped" and "does not trade short" in ev["reason"]
    assert t.positions() == {} and not _opens()


def test_a_short_from_a_strategy_that_does_not_short_closes_its_long(t):
    assert t.handle_signal(_sig("long", 59_400.0), AUTO, NO_SHORT)["event"] == "opened"
    ev = t.handle_signal(_sig("short", 60_600.0), AUTO, NO_SHORT)
    assert ev["event"] == "closed" and t.positions() == {}
    assert [o[2] for o in _opens()] == ["long"]           # no short was opened after it


def test_an_approval_for_a_short_is_not_placed_either(t):
    a = t.handle_signal(_sig("short", 60_600.0), {"connection": "test", "mode": "ask"},
                        {**NO_SHORT, "allow_short": True})
    a = dict(state.read_json(trader.APPROVALS, {})[a["id"]], strategy_risk=NO_SHORT)
    state.write_json(trader.APPROVALS, {a["id"]: a})       # asked before the rule was enforced
    out = t.decide(a["id"], True)
    assert out["event"] == "skipped" and t.positions() == {} and not _opens()


def test_an_exit_is_never_blocked(t):
    assert t.handle_signal(_sig("long", 59_400.0), AUTO, NO_SHORT)["event"] == "opened"
    # an exit under a cap that would refuse any entry, from a strategy that does not short
    assert t.handle_signal(_sig("flat"), AUTO, {**NO_SHORT, "max_leverage": 0.0001})["event"] == "closed"
    assert t.positions() == {}


@pytest.mark.parametrize("lev", [1.0, 3.0])
def test_no_entry_is_larger_than_max_leverage_times_equity(t, lev):
    ev = t.handle_signal(_sig("long", 59_940.0), AUTO, {**NO_SHORT, "max_leverage": lev})
    assert ev["event"] == "opened"
    assert ev["qty"] * 60_000.0 <= 1_000 * lev * 1.0001
    assert ev["qty"] * 60_000.0 >= 1_000 * lev * 0.95     # the cap binds, nothing else does


def test_the_cap_means_what_the_backtest_means(strategy_factory):
    """The same rule, in the backtest: notional never above max_leverage x equity."""
    s = strategy_factory(name="tight-stop", risk={"risk_per_trade_pct": 5.0, "max_leverage": 1.0,
                                                   "allow_short": False},
                         body="return {'action': 'long' if position == 'flat' else 'hold', "
                              "'stop': candles[-1]['close'] * 0.999, 'target': None, 'reason': 't'}")
    res = backtest.run(s, make_candles(300))
    t0 = res["trades"][0]
    assert t0["qty"] * t0["entry"] <= 10_000 * 1.0 * 1.0001
