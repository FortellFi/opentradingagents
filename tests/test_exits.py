"""Extra exits (dashboard/exits.py): one meaning in the backtest, paper and live trading."""
import json

import pytest

from dashboard import adapters, backtest, cli, exits, secrets, spec, state, trader
from dashboard.adapters import fake

H = 3_600_000
ENTRY_SIGNAL_BAR = 60       # the strategy says "long" at this bar's close...
ENTRY_BAR = ENTRY_SIGNAL_BAR + 1   # ...so the trade fills at the open of this one

# Long once, at bar 60's close, with a stop and a target far enough away that only what a
# test puts in the candles can reach them. Hold otherwise, so nothing but an exit ends it.
ONE_LONG = (
    f"if position == 'flat' and candles[-1]['ts'] == {ENTRY_SIGNAL_BAR} * {H}:\n"
    "        return {'action': 'long', 'stop': 50.0, 'target': 150.0}\n"
    "    return {'action': 'hold'}"
)


def flat_candles(n=120):
    return [{"ts": i * H, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": 1.0}
            for i in range(n)]


def front(block: str) -> str:
    return "exits:\n" + "".join(f"  {line}\n" for line in block.splitlines())


# ------------------------------------------------------------------ backtest

def test_off_by_default_nothing_changes(strategy_factory):
    s = strategy_factory(body=ONE_LONG)
    res = backtest.run(s, flat_candles())
    assert s.exits == {} and res["exits"] == {}
    assert [t["exit_reason"] for t in res["trades"]] == ["end"]


def test_time_limit_closes_at_the_close_of_the_nth_bar_held(strategy_factory):
    s = strategy_factory(body=ONE_LONG, extra_front=front("time_limit: 5"))
    candles = flat_candles()
    candles[ENTRY_BAR + 4]["close"] = 101.0   # the 5th bar held closes here
    res = backtest.run(s, candles)
    (t,) = [t for t in res["trades"] if t["exit_reason"] != "end"]
    assert t["exit_reason"] == "time_limit"
    assert t["entry_ts"] == candles[ENTRY_BAR]["ts"]
    assert t["exit_ts"] == candles[ENTRY_BAR + 4]["ts"]
    assert t["exit"] == 101.0                  # at that bar's close, not the next open
    assert res["exits"] == {"time_limit": 5}


def test_a_stop_inside_the_last_bar_wins_over_the_time_limit(strategy_factory):
    s = strategy_factory(body=ONE_LONG, extra_front=front("time_limit: 5"))
    candles = flat_candles()
    candles[ENTRY_BAR + 4]["low"] = 40.0       # the stop is touched in the bar the limit is due
    (t,) = backtest.run(s, candles)["trades"]
    assert t["exit_reason"] == "stop" and t["exit"] == 50.0


def test_a_target_inside_the_last_bar_wins_over_the_time_limit(strategy_factory):
    s = strategy_factory(body=ONE_LONG, extra_front=front("time_limit: 5"))
    candles = flat_candles()
    candles[ENTRY_BAR + 4]["high"] = 160.0
    (t,) = backtest.run(s, candles)["trades"]
    assert t["exit_reason"] == "target" and t["exit"] == 150.0


def test_time_limit_pays_the_runs_costs(strategy_factory):
    s = strategy_factory(body=ONE_LONG, extra_front=front("time_limit: 3"))
    (t,) = [t for t in backtest.run(s, flat_candles(), fee_bps=10, slippage_bps=5)["trades"]
            if t["exit_reason"] == "time_limit"]
    assert t["exit"] == pytest.approx(100.0 * (1 - 0.0005))
    assert t["pnl"] < 0


def test_a_duration_is_rounded_up_to_whole_bars():
    assert exits.time_limit_bars({"time_limit": "5h"}, "1h") == 5
    assert exits.time_limit_bars({"time_limit": "90m"}, "1h") == 2
    assert exits.time_limit_bars({"time_limit": "36h"}, "4h") == 9
    assert exits.time_limit_bars({"time_limit": "1h"}, "1d") == 1
    assert exits.time_limit_bars({"time_limit": 7}, "4h") == 7
    assert exits.time_limit_bars({}, "4h") is None
    # a value validate refuses is no limit at all in the engine, never a 1-bar one
    assert exits.time_limit_bars({"time_limit": -3}, "1h") is None
    assert exits.time_limit_bars({"time_limit": "0h"}, "1h") is None
    assert exits.time_limit_bars({"time_limit": "soon"}, "1h") is None


def test_rules_that_still_say_long_enter_again_after_the_limit(strategy_factory):
    always_long = "return {'action': 'long', 'stop': 50.0, 'target': 150.0}"
    s = strategy_factory(body=always_long, extra_front=front("time_limit: 10"))
    res = backtest.run(s, flat_candles())
    reasons = [t["exit_reason"] for t in res["trades"]]
    assert reasons.count("time_limit") >= 3 and reasons[-1] in ("end", "time_limit")


def test_config_default_applies_and_a_strategy_can_switch_it_off(strategy_factory):
    cfg = {"execution": {"exits": {"time_limit": 4}}}
    plain = strategy_factory(name="plain-one", body=ONE_LONG)
    assert exits.effective(plain, cfg) == {"time_limit": 4}
    (t, *_) = backtest.run(plain, flat_candles(), exits=exits.effective(plain, cfg))["trades"]
    assert t["exit_reason"] == "time_limit" and t["exit_ts"] == (ENTRY_BAR + 3) * H

    opted_out = strategy_factory(name="opted-out", body=ONE_LONG, extra_front=front("time_limit: null"))
    assert exits.effective(opted_out, cfg) == {}
    own = strategy_factory(name="own-limit", body=ONE_LONG, extra_front=front("time_limit: 8"))
    assert exits.effective(own, cfg) == {"time_limit": 8}


def test_the_live_card_and_paper_run_with_the_same_exits(strategy_factory):
    from dashboard import dashboard
    s = strategy_factory(body=ONE_LONG, extra_front=front("time_limit: 5"))
    cfg = state.load_config()
    item, _ = dashboard.evaluate(s, "TESTUSDT", flat_candles(), cfg, log=False)
    assert [t["exit_reason"] for t in item["trades"]] == ["time_limit"]
    assert item["open_trade"] is None


# ------------------------------------------------------------------ validation

@pytest.mark.parametrize("block, says", [
    ("time_limit: 0", "at least 1 bar"),
    ("time_limit: -3", "at least 1 bar"),
    ("time_limit: 2x", "duration"),
    ("time_limit: true", "number of bars"),
    ("time_limit: 1.5", "number of bars"),
    ("hold_for: 3", "unknown exits keys"),
])
def test_bad_exits_are_refused_with_a_reason(strategy_factory, block, says):
    with pytest.raises(spec.SpecError, match=says):
        strategy_factory(body=ONE_LONG, extra_front=front(block))


def test_exits_false_switches_every_default_off(strategy_factory):
    s = strategy_factory(body=ONE_LONG, extra_front="exits: false\n")
    assert exits.effective(s, {"execution": {"exits": {"time_limit": 3}}}) == {}


def test_validate_reports_a_bad_config_default(strategy_factory, strat_home, capsys):
    strategy_factory(body=ONE_LONG)
    (strat_home / "config.yaml").write_text(
        "limits:\n  max_total_loss_usd: 1000.0\nexecution:\n  exits:\n    time_limit: soon\n")
    with pytest.raises(SystemExit):
        cli.main(["validate"])
    rows = json.loads(capsys.readouterr().out)
    bad = next(r for r in rows if r["name"] == "config.yaml")
    assert not bad["ok"] and "execution.exits.time_limit" in bad["error"]


def test_validate_passes_a_good_config_default(strategy_factory, strat_home, capsys):
    strategy_factory(body=ONE_LONG, extra_front=front('time_limit: "2d"'))
    (strat_home / "config.yaml").write_text(
        "limits:\n  max_total_loss_usd: 1000.0\nexecution:\n  exits:\n    time_limit: 12\n")
    cli.main(["validate"])
    rows = json.loads(capsys.readouterr().out)
    assert all(r["ok"] for r in rows) and not any(r["name"] == "config.yaml" for r in rows)


def test_describe_says_it_in_plain_words():
    assert exits.describe({"time_limit": 48}, "1h") == [
        "closes after 48 bars (2 days) if neither stop nor target hit"]
    assert exits.describe({}, "1h") == []


# ------------------------------------------------------------------ live trading

@pytest.fixture
def live(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"label": "fake"})
    return tr


def _open_long(tr):
    import time as _t
    from dashboard import signals
    bar_ts = (int(_t.time()) - 30) * 1000
    sig = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", bar_ts, "long", 60_000.0, 59_400.0, 61_200.0, "t")
    ev = tr.handle_signal(sig, {"connection": "test", "mode": "auto"}, {"risk_per_trade_pct": 1.0})
    assert ev["event"] == "opened"
    return tr.positions()["test:BTCUSDT"]


def _bars_since_entry(pos, held, before=3):
    """Closed 1h bars: a few before the entry bar, then ``held`` bars from it."""
    entry_bar = (pos["opened_at"] * 1000 // H) * H
    return [{"ts": entry_bar + k * H, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}
            for k in range(-before, held)]


def test_live_time_limit_closes_through_the_normal_close_path(live):
    pos = _open_long(live)
    rules = {"time_limit": 3}
    assert live.manage_exits("s1", "BTCUSDT", "test", _bars_since_entry(pos, 2), "1h", rules) == []
    assert "test:BTCUSDT" in live.positions()
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", _bars_since_entry(pos, 3), "1h", rules)
    assert ev["event"] == "closed" and ev["reason"] == "time limit"
    assert live.positions() == {}
    assert ("close", "BTCUSDT", pos["qty"]) in fake.BOOK["orders"]
    assert trader.journal(1)[0]["reason"] == "time limit"


def test_live_time_limit_leaves_other_strategies_alone(live):
    pos = _open_long(live)
    assert live.manage_exits("someone-else", "BTCUSDT", "test", _bars_since_entry(pos, 9), "1h",
                             {"time_limit": 3}) == []
    assert live.manage_exits("s1", "BTCUSDT", "test", _bars_since_entry(pos, 9), "1h", {}) == []
    assert "test:BTCUSDT" in live.positions()


def test_live_time_limit_close_that_fails_keeps_the_position_and_retries(live, monkeypatch):
    pos = _open_long(live)
    real_close = fake.FakeAdapter.close

    def refuse(self, symbol):
        raise adapters.AdapterError("venue said no")

    monkeypatch.setattr(fake.FakeAdapter, "close", refuse)
    bars = _bars_since_entry(pos, 3)
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", bars, "1h", {"time_limit": 3})
    assert ev["event"] == "failed" and "test:BTCUSDT" in live.positions()
    monkeypatch.setattr(fake.FakeAdapter, "close", real_close)
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", bars, "1h", {"time_limit": 3})
    assert ev["event"] == "closed" and ev["reason"] == "time limit"


def test_bars_held_counts_like_the_backtest():
    candles = [{"ts": k * H} for k in range(10)]
    assert exits.bars_held(5 * H + 1234, candles, "1h") == 5       # opened inside bar 5: bars 5..9
    assert exits.bars_held(9 * H, candles, "1h") == 1
    assert exits.bars_held(-3 * H, candles, "1h") == 13             # older than the window


class _Now:
    """threading.Thread stand-in that runs the target at start(), so a test sees its effect."""

    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


def test_the_live_loop_checks_exits_only_where_the_strategy_holds_on_those_prices(
        strategy_factory, monkeypatch):
    from dashboard import dashboard
    s = strategy_factory(name="s1", body=ONE_LONG, extra_front=front("time_limit: 3"))
    state.write_json(trader.CONNECTIONS, {
        "ftl": {"kind": "fortell", "exchange": None, "testnet": False},
        "bnc": {"kind": "ccxt", "exchange": "binanceusdm", "testnet": True}})
    held = {"strategy": "s1", "symbol": "BTCUSDT", "side": "long", "opened_at": 0}
    state.write_json(trader.POSITIONS, {"ftl:BTCUSDT": {**held, "connection": "ftl"},
                                        "bnc:BTCUSDT": {**held, "connection": "bnc"}})
    live = dashboard.Live(state.load_config())
    seen = []
    monkeypatch.setattr(live.trader, "manage_exits",
                        lambda strat, sym, conn, cs, tf, rules: seen.append((conn, rules)) or [])
    monkeypatch.setattr(dashboard.threading, "Thread", _Now)
    entry = {"symbol": "BTCUSDT", "trades": [{"connection": "ftl", "mode": "off"},
                                             {"connection": "bnc", "mode": "auto"}]}
    live._manage_exits(s, entry, flat_candles(), "fortell")
    assert seen == [("ftl", {"time_limit": 3})]          # the binance-priced one is not touched


def test_exits_are_refused_on_a_universe_strategy(strategy_factory):
    with pytest.raises(spec.SpecError, match="single-symbol"):
        strategy_factory(body=ONE_LONG, extra_front="universe:\n  kind: basket\n  symbols: [A, B]\n"
                                                     + front("time_limit: 3"))
