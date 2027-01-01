"""The strategy's exit follows the position really held, not only its simulated trade.

The live loop asks a strategy what to do with the side its simulated history is on. When the
simulation was stopped out (its own prices touched the stop) and the real position is still open
(the venue's prices did not), the strategy was told "flat" from then on and its exit never came.
Now it is asked once per closed candle with the side really held, for a way out only. Fakes only."""
import threading
import time

import pytest

from dashboard import dashboard, deployments, locked_code, secrets, spec, state, trader
from dashboard.adapters import fake

from conftest import make_candles

H = 3_600_000
ENTRY_BAR, STOP_BAR, LAST_BAR = 380, 390, 399

#: Enters long on one bar with a stop at half the price; held long, it leaves once ``leaves`` is
#: reached. Flat, it does nothing: the exit only ever comes when it is told it is long.
BODY = (f"ts = candles[-1]['ts'] // {H}\n"
        f"    if position == 'flat' and ts == {ENTRY_BAR}:\n"
        f"        return {{'action': 'long', 'stop': candles[-1]['close'] * 0.5, 'reason': 'in'}}\n"
        f"    if position == 'long' and ts >= {{leaves}}:\n"
        f"        return {{'action': '{{out}}', 'stop': candles[-1]['close'] * 1.5, 'reason': 'out'}}\n"
        f"    return {{'action': 'hold'}}")


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


STARTED = []


@pytest.fixture(autouse=True)
def threads(monkeypatch):
    """Keep the live loop's own threads, so a test can wait for what they do. The page's state is
    not built: nothing here looks at it, and it starts threads of its own."""
    STARTED.clear()
    real = threading.Thread

    def make(*a, **k):
        STARTED.append(real(*a, **k))
        return STARTED[-1]
    monkeypatch.setattr(dashboard.threading, "Thread", make)
    monkeypatch.setattr(dashboard.Live, "push_state", lambda self: None)


def build(strategy_factory, leaves=LAST_BAR, out="flat", stopped=True, approval="auto", entries=(ENTRY_BAR,)):
    body = BODY.replace(f"ts == {ENTRY_BAR}", f"ts in {entries}")
    s = strategy_factory(name="s1", body=body.replace("{leaves}", str(leaves)).replace("{out}", out))
    fake.reset(balance=10_000, prices={"TESTUSDT": 100.0})
    deployments._save([
        {"strategy": "s1", "symbol": "TESTUSDT", "mode": "paper", "venue": None, "account": None, "since": 1},
        {"strategy": "s1", "symbol": "TESTUSDT", "mode": "live", "venue": "test", "approval": approval, "since": 1}])
    live = dashboard.Live(state.load_config())
    live.trader.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    candles = make_candles(n=LAST_BAR + 1)
    if stopped:   # the strategy's own price source spikes through the stop; the venue's did not
        candles[STOP_BAR] = {**candles[STOP_BAR], "low": 1.0}
    live.candles[("binance", "TESTUSDT", "1h")] = candles
    return s, live


def hold(live, side="long", entry_bar=ENTRY_BAR, opened_at=None, **extra):
    fake.BOOK["positions"]["TESTUSDT"] = {"side": side, "qty": 1.0, "entry": 100.0, "liquidation": None,
                                          "unrealized_pnl": 0.0}
    p = {"connection": "test", "strategy": "s1", "symbol": "TESTUSDT", "side": side, "qty": 1.0, "entry": 100.0,
         "stop": 50.0 if side == "long" else 150.0, "target": None, "order_id": "o1", "stop_order_id": "s1",
         "target_order_id": None, "signal": f"s1:TESTUSDT:{entry_bar * H}:enter_{side}", "timeframe": "1h",
         "opened_at": (entry_bar + 1) * 3600 + 5 if opened_at is None else opened_at, "expected_price": 100.0,
         **extra}
    state.write_json(trader.POSITIONS, {"test:TESTUSDT": p})


def recompute(live, times=1):
    for _ in range(times):
        live._recompute("binance", "TESTUSDT", "1h")
        for th in STARTED:
            th.join(10)
            assert not th.is_alive()


def held(live):
    return "test:TESTUSDT" in live.trader.positions()


def named(ev):
    return [e for e in trader.journal(1000) if e["event"] == ev]


def count_asks(monkeypatch, bar=LAST_BAR):
    """The sides the strategy is asked with on the last closed candle outside its history run."""
    asked, real = [], spec.Strategy.generate

    def generate(self, candles, position, params=None):
        if candles[-1]["ts"] == bar * H:
            asked.append(position)
        return real(self, candles, position, params)
    monkeypatch.setattr(spec.Strategy, "generate", generate)
    return asked


@pytest.mark.parametrize("approval", ["auto", "ask", "off"])
def test_the_exit_reaches_a_position_its_simulation_was_stopped_out_of(strategy_factory, approval):
    _, live = build(strategy_factory, approval=approval)
    hold(live)
    recompute(live)
    assert not held(live)
    assert [e["reason"] for e in named("closed")] == ["exit signal"] and named("opened") == []


def test_a_strategy_that_would_hold_keeps_it(strategy_factory):
    _, live = build(strategy_factory, leaves=10_000)
    hold(live)
    recompute(live)
    assert held(live) and named("closed") == []


def test_a_turn_to_the_other_side_only_closes(strategy_factory):
    """Asked as long it answers short. The simulation is flat and never took that, so nothing opens."""
    _, live = build(strategy_factory, out="short")
    hold(live)
    recompute(live)
    assert not held(live) and named("opened") == [] and fake.BOOK["positions"] == {}


def test_it_is_asked_once_per_candle_and_closed_once(strategy_factory, monkeypatch):
    _, live = build(strategy_factory, leaves=10_000)
    hold(live)
    asked = count_asks(monkeypatch)
    recompute(live, times=3)
    assert asked.count("long") == 1 and asked.count("flat") == 3


def test_no_more_questions_when_the_simulation_holds_the_same_side(strategy_factory, monkeypatch):
    _, live = build(strategy_factory, leaves=10_000, stopped=False)
    hold(live)
    asked = count_asks(monkeypatch)
    recompute(live)
    assert asked == ["long"], "the usual question already has the side really held"


def test_nothing_is_asked_without_a_position(strategy_factory, monkeypatch):
    _, live = build(strategy_factory)
    asked = count_asks(monkeypatch)
    recompute(live)
    assert asked == ["flat"] and named("opened") == []


@pytest.mark.parametrize("entry_bar, opened_at", [
    (LAST_BAR, 0),                                 # the candle that made the entry, whatever the clock says
    (LAST_BAR - 1, (LAST_BAR + 1) * 3600 + 60),    # opened late, after the last candle had closed
])
def test_a_candle_from_before_the_position_says_nothing(strategy_factory, entry_bar, opened_at):
    _, live = build(strategy_factory, leaves=0)
    hold(live, entry_bar=entry_bar, opened_at=opened_at)
    recompute(live)
    assert held(live) and named("closed") == []


@pytest.mark.parametrize("extra", [{"provisional": {"since": 1}}, {"timeframe": "4h"}, {"strategy": "s2"},
                                   {"pending_close": {"reason": "exit signal", "attempts": 1,
                                                      "next_try": time.time() + 99}}])
def test_a_position_it_may_not_decide_on_is_left_alone(strategy_factory, extra):
    _, live = build(strategy_factory)
    hold(live, **extra)
    recompute(live)
    assert held(live) and named("closed") == []


def test_a_fresh_entry_on_the_same_side_keeps_the_position(strategy_factory):
    """The simulation is flat and enters long again on this candle: the position is what the
    strategy wants today, so it is not asked and nothing closes."""
    _, live = build(strategy_factory, entries=(ENTRY_BAR, LAST_BAR))
    hold(live)
    recompute(live)
    assert held(live) and named("closed") == []


def test_a_failed_answer_is_said_once_and_asked_again(strategy_factory, monkeypatch):
    _, live = build(strategy_factory)
    hold(live)
    real, broken = spec.Strategy.generate, [True]

    def generate(self, candles, position, params=None):
        if broken[0] and position == "long" and candles[-1]["ts"] == LAST_BAR * H:
            raise locked_code.NoSignal("it did not answer in time")
        return real(self, candles, position, params)
    monkeypatch.setattr(spec.Strategy, "generate", generate)
    recompute(live, times=2)
    assert held(live) and len(named("failed")) == 1
    assert live.items["s1:TESTUSDT"]["state"] != "Error", "the card itself was worked out"
    broken[0] = False
    recompute(live)
    assert not held(live)


def test_the_page_item_is_as_before(strategy_factory):
    _, live = build(strategy_factory, leaves=10_000)
    recompute(live)
    before = set(live.items["s1:TESTUSDT"])
    hold(live)
    recompute(live)
    assert set(live.items["s1:TESTUSDT"]) == before


@pytest.mark.parametrize("breaks", ["_to_ask", "_held_exits"])
def test_a_fault_in_the_extra_question_never_holds_up_the_usual_exit(breaks, strategy_factory, monkeypatch):
    """The strategy's own exit signal still goes out when asking about the side really held fails."""
    from conftest import make_candles
    from dashboard import dashboard as dash, state
    body = ("n = int(candles[-1]['ts'] / 3600000)\n"
            "    if position == 'flat' and n == 250: return {'action': 'long', 'stop': 1.0}\n"
            "    return {'action': 'flat' if position == 'long' and n == 299 else 'hold'}")
    s = strategy_factory(name="sample-trend", body=body)
    live, sent = dash.Live(state.load_config()), []
    pos = {"strategy": s.name, "symbol": "TESTUSDT", "connection": "demo-exchange", "side": "long", "opened_at": 1, "order_id": "o1"}
    monkeypatch.setattr(live, "_run_signal", lambda s_, conn, mode, x: sent.append(x["action"]))
    monkeypatch.setattr(dash, "watched", lambda: [{"strategy": s.name, "symbol": "TESTUSDT",
                                                   "trades": [{"connection": "demo-exchange", "mode": "auto"}]}])
    monkeypatch.setattr(dash, "entry_sources", lambda *a: {"fake"})
    monkeypatch.setattr(dash, "source_for_conn", lambda *a: "fake")
    monkeypatch.setattr(dash.versions, "plan", lambda *a: {"card": {"strategy": s}, "conns": [
        {"strategy": s, "connection": "demo-exchange", "exits_only": False, "row": {}, "position": pos}]})
    monkeypatch.setattr(live.trader, "positions", lambda: {"demo-exchange:TESTUSDT": pos})

    def broken(*a, **k): raise RuntimeError("broken")
    monkeypatch.setattr(live, breaks, broken)
    live.candles[("fake", "TESTUSDT", "1h")] = make_candles(300)
    live._recompute("fake", "TESTUSDT", "1h")
    assert sent == ["flat"]
