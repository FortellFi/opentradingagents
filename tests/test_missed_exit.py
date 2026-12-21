"""An exit the live engine missed is caught up, and only when the match is certain.

Two holes: an exit signal for a held position expired like an entry, and a process asleep on
the exit bar never sent the exit at all (the simulated position is flat by the next bar, so
no exit signal is generated again). Now an exit never expires for a position this app holds
for that strategy, and the live loop closes a live position whose own entry's simulated
trade has since ended by an exit SIGNAL: same strategy, market and side, the same entry
signal, the exit later than the entry. A simulated stop or target is the venue's to handle.
Fakes only, no network."""
import threading
import time

import pytest

from dashboard import dashboard, deployments, secrets, signals, state, trader
from dashboard.adapters import fake

from conftest import make_candles

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}
H = 3_600_000


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


def named(ev):
    return [e for e in trader.journal(1000) if e["event"] == ev]


# ---------------------------------------------------------------- exits never expire when held

@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    return tr


def sig(action="long", ago=30, strategy="s1"):
    return signals.make(strategy, "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, 59_400.0, 61_200.0, "test")


@pytest.mark.parametrize("mode", ["auto", "ask", "off"])
def test_a_late_exit_for_a_held_position_still_closes_it(t, mode):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    late = sig("flat", ago=3600)                                    # expired long ago
    assert time.time() > late["expires_at"]
    ev = t.handle_signal(late, {"connection": "test", "mode": mode}, RISK)
    assert ev["event"] == "closed" and t.positions() == {}


def test_a_late_exit_from_another_strategy_is_still_dropped(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    ev = t.handle_signal(sig("flat", ago=3600, strategy="s2"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev is None or ev["event"] == "skipped"
    assert "test:BTCUSDT" in t.positions()


def test_a_late_entry_still_expires(t):
    ev = t.handle_signal(sig(ago=3600), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "skipped" and t.positions() == {}


# ---------------------------------------------------------------- the matcher

CANDLES = [{"ts": i * H} for i in range(20)]


def pos(entry_bar=5, side="long", strategy="s1", symbol="TESTUSDT", **kw):
    act = "enter_long" if side == "long" else "enter_short"
    return {"connection": "test", "strategy": strategy, "symbol": symbol, "side": side, "qty": 1.0,
            "entry": 100.0, "stop": 95.0, "target": None, "order_id": "o1", "opened_at": 1,
            "signal": f"{strategy}:{symbol}:{entry_bar * H}:{act}", **kw}


def trade(entry_bar=6, exit_bar=9, side="long", why="signal"):
    return {"side": side, "entry_ts": entry_bar * H, "exit_ts": exit_bar * H, "exit_reason": why}


def match(p, trades, strategy="s1", symbol="TESTUSDT", timeframe="1h", candles=CANDLES, now_side=None):
    return trader.missed_exit(p, strategy, symbol, timeframe, [c["ts"] for c in candles], trades, now_side)


def test_the_trade_the_position_came_from_ended_by_a_signal():
    got, why = match(pos(), [trade()])
    assert got == trade() and "exit signal" in why


@pytest.mark.parametrize("reason", ["stop", "stop_gap", "target", "trailing_stop", "time_limit", "end"])
def test_a_simulated_stop_target_or_open_trade_is_left_alone(reason):
    got, _ = match(pos(), [trade(why=reason)])
    assert got is None


@pytest.mark.parametrize("p,trades,kw", [
    (pos(strategy="s2"), [trade()], {}),                              # another strategy's position
    (pos(symbol="ETHUSDT"), [trade()], {}),                           # another market
    (pos(side="short"), [trade()], {}),                               # the other side
    (pos(), [trade(side="short")], {}),
    (pos(entry_bar=4), [trade()], {}),                                # a different entry signal
    (pos(), [trade(entry_bar=7)], {}),
    (pos(), [trade(exit_bar=6)], {}),                                 # exit not after the entry
    (pos(), [trade(), trade()], {}),                                  # two candidates: not certain
    (pos(signal="garbage"), [trade()], {}),
    (pos(signal=None), [trade()], {}),
    (pos(signal="s1:TESTUSDT:abc:enter_long"), [trade()], {}),
    (pos(signal="s1:TESTUSDT:18000000:exit"), [trade()], {}),
    (pos(timeframe="4h"), [trade()], {}),                             # recorded on another timeframe
    (pos(entry_bar=30), [trade(entry_bar=31, exit_bar=33)], {}),      # entry bar not in this history
    (pos(), [trade()], {"candles": [{"ts": i * H} for i in range(5, 20) if i != 6]}),  # a gap where the fill was
    (pos(provisional={"since": 1}), [trade()], {}),                  # fill not confirmed yet
])
def test_anything_uncertain_does_nothing(p, trades, kw):
    got, _ = match(p, trades, **kw)
    assert got is None


def test_a_strategy_back_on_the_same_side_keeps_the_position():
    """Seen live: the exit was missed, and two days later the strategy was short again. The
    position is what it wants now; its next exit signal closes it."""
    got, why = match(pos(), [trade()], now_side="long")
    assert got is None and "long again" in why


def test_a_strategy_on_the_other_side_now_does_not_hide_the_exit():
    got, _ = match(pos(), [trade()], now_side="short")
    assert got == trade()


@pytest.mark.parametrize("item,side", [
    ({}, None), ({"open_trade": None, "pending": None}, None),
    ({"open_trade": {"side": "short"}}, "short"),
    ({"open_trade": {"side": "short"}, "pending": {"kind": "exit", "side": "short"}}, None),
    ({"open_trade": {"side": "short"}, "pending": {"kind": "entry", "side": "long"}}, "long"),
    ({"pending": {"kind": "entry", "side": "short"}}, "short")])
def test_the_side_the_strategy_is_on_now(item, side):
    assert dashboard.strategy_side(item) == side


def test_a_position_from_the_reentry_is_left_open():
    got, _ = match(pos(entry_bar=11), [trade(), trade(entry_bar=12, exit_bar=19, why="end")])
    assert got is None


def test_the_fill_bar_is_the_candle_after_the_signal_even_across_a_gap():
    candles = [{"ts": i * H} for i in (0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12)]   # bars 6 and 7 missing
    got, _ = match(pos(entry_bar=5), [trade(entry_bar=8, exit_bar=10)], candles=candles)
    assert got is not None


# ---------------------------------------------------------------- the live loop catches up

ENTRY_BAR, EXIT_BAR = 300, 320

BODY = (f"ts = candles[-1]['ts'] // {H}\n"
        f"    if position == 'flat' and ts == {ENTRY_BAR}:\n"
        f"        return {{'action': 'long', 'stop': candles[-1]['close'] * 0.5, 'reason': 'in'}}\n"
        f"    if position == 'long' and ts == {EXIT_BAR}:\n"
        f"        return {{'action': 'flat', 'reason': 'out'}}\n"
        f"    return {{'action': 'hold'}}")


@pytest.fixture
def setup(strategy_factory):
    s = strategy_factory(name="s1", body=BODY)
    fake.reset(balance=10_000, prices={"TESTUSDT": 100.0})
    deployments._save([
        {"strategy": "s1", "symbol": "TESTUSDT", "mode": "paper", "venue": None, "account": None, "since": 1},
        {"strategy": "s1", "symbol": "TESTUSDT", "mode": "live", "venue": "test", "approval": "off", "since": 1},
    ])
    live = dashboard.Live(state.load_config())
    live.trader.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    candles = make_candles(n=400)
    live.candles[("binance", "TESTUSDT", "1h")] = candles
    return s, live, candles


def _hold(live, entry_bar, **extra):
    fake.BOOK["positions"]["TESTUSDT"] = {"side": "long", "qty": 1.0, "entry": 100.0,
                                          "liquidation": None, "unrealized_pnl": 0.0}
    p = {"connection": "test", "strategy": "s1", "symbol": "TESTUSDT", "side": "long", "qty": 1.0,
         "entry": 100.0, "stop": 50.0, "target": None, "order_id": "o1", "stop_order_id": "s1",
         "target_order_id": None, "signal": f"s1:TESTUSDT:{entry_bar * H}:enter_long",
         "opened_at": int(time.time()) - 3600, "expected_price": 100.0, **extra}
    state.write_json(trader.POSITIONS, {"test:TESTUSDT": p})


def _settle(live):
    for th in list(live._catchups.values()):
        th.join(5)


def test_a_missed_exit_is_caught_up_even_with_trading_off(setup):
    s, live, candles = setup
    _hold(live, ENTRY_BAR)
    live._recompute("binance", "TESTUSDT", "1h")
    _settle(live)
    assert live.trader.positions() == {}
    closed = named("closed")
    assert len(closed) == 1 and "missed" in closed[0]["reason"]
    assert len(named("exit_caught_up")) == 1


def test_the_live_loop_leaves_it_when_the_strategy_is_on_that_side_again(setup, monkeypatch):
    s, live, candles = setup
    _hold(live, ENTRY_BAR)
    monkeypatch.setattr(dashboard, "strategy_side", lambda item: "long")
    live._recompute("binance", "TESTUSDT", "1h")
    _settle(live)
    assert "test:TESTUSDT" in live.trader.positions() and named("closed") == []


def test_a_position_from_another_entry_is_left_open(setup):
    s, live, candles = setup
    _hold(live, ENTRY_BAR - 1)
    live._recompute("binance", "TESTUSDT", "1h")
    _settle(live)
    assert "test:TESTUSDT" in live.trader.positions() and named("closed") == []


def test_a_close_already_being_retried_is_left_to_its_retry(setup):
    s, live, candles = setup
    _hold(live, ENTRY_BAR, pending_close={"reason": "exit signal", "attempts": 1, "next_try": time.time() + 99})
    live._recompute("binance", "TESTUSDT", "1h")
    _settle(live)
    assert "test:TESTUSDT" in live.trader.positions()


def test_a_connection_on_another_price_source_is_left_alone(setup, monkeypatch):
    s, live, candles = setup
    _hold(live, ENTRY_BAR)
    monkeypatch.setattr(dashboard, "source_for_conn", lambda s_, c, cfg: "another-source")
    live._recompute("binance", "TESTUSDT", "1h")
    _settle(live)
    assert "test:TESTUSDT" in live.trader.positions()


def test_one_catch_up_at_a_time_per_position(setup, monkeypatch):
    s, live, candles = setup
    _hold(live, ENTRY_BAR)
    gate, calls = threading.Event(), []

    def slow_close(self, key, why, expect=None):
        calls.append(key)
        gate.wait(5)
        return {}
    monkeypatch.setattr(trader.Trader, "_close", slow_close)
    live._recompute("binance", "TESTUSDT", "1h")
    live._recompute("binance", "TESTUSDT", "1h")
    gate.set()
    _settle(live)
    assert calls == ["test:TESTUSDT"]


def test_a_simulated_time_limit_is_left_to_the_live_time_limit(t):
    """The live engine's own time limit counts bars from the live position's open, also after a
    sleep, so a simulated time-limit exit is not caught up a second way: manage_exits closes it."""
    t.handle_signal(sig(), AUTO, RISK)
    key = "test:BTCUSDT"
    pos = t.positions()[key]
    tf_ms = 60_000
    start = (int(pos["opened_at"]) * 1000 // tf_ms) * tf_ms
    candles = [{"ts": start + i * tf_ms, "open": 60_000.0, "high": 60_100.0, "low": 59_900.0,
                "close": 60_000.0, "volume": 1.0} for i in range(6)]
    out = t.manage_exits("s1", "BTCUSDT", "test", candles, "1m", {"time_limit": 3})
    assert out and out[0]["event"] == "closed" and out[0]["reason"] == "time limit"
