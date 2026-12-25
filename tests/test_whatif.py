"""The What-if view (dashboard/whatif.py): how the signals NOT traded would have ended.

Synthetic journals and candles only; no data source, no engine, no venue. Covers the join
from a refused trade event to its signal, dedupe of retries and of state-strategy floods,
every outcome the simulator can return (target, stop, same-bar stop-and-target, gap,
time-limit, exit rule, still open, unclear/missing prices, trailing), costs, two accounts,
the honesty "all at once" floor crossing, the extra-slots replay, and the report a removed
strategy produces.
"""
import json

import pytest

from dashboard import whatif


TF = 3_600_000  # 1h in ms


def mk(i, o, h, l, c):
    return {"ts": i * TF, "open": o, "high": h, "low": l, "close": c, "volume": 1.0}


# ----------------------------------------------------------------- id parsing

def test_parse_signal_id_entry_and_exit():
    p = whatif.parse_signal_id("fast-ema-1m:BTCUSDT:3600000:enter_long")
    assert p == {"strategy": "fast-ema-1m", "symbol": "BTCUSDT", "bar_ts": 3600000,
                 "action": "enter_long", "side": "long"}
    assert whatif.parse_signal_id("s:BTCUSDT:0:exit") is None   # exits never count
    assert whatif.parse_signal_id("not an id") is None
    # a strategy name may itself be hyphenated with no colon; symbol/ts/action are the tail
    p2 = whatif.parse_signal_id("my-strat-v2:ETHUSDT:12345:enter_short")
    assert p2["strategy"] == "my-strat-v2" and p2["side"] == "short"


# ----------------------------------------------------------------- joining and dedupe

def _rej(sig, conn="acc1", reasons=None, at=100):
    return {"event": "rejected", "at": at, "signal": sig, "connection": conn,
            "strategy": sig.split(":")[0], "symbol": sig.split(":")[1],
            "reasons": reasons or ["3 positions are already open (your max is 3)"]}


def _sig(strat, sym, bar_ts, stop, target, price=100.0, action="long", tf="1h"):
    return {"strategy": strat, "symbol": sym, "timeframe": tf, "bar_ts": bar_ts,
            "price": price, "action": action, "stop": stop, "target": target,
            "reason": "test", "logged_at": bar_ts // 1000}


def test_join_rejected_to_signal():
    sig = "s:BTCUSDT:3600000:enter_long"
    rows = whatif.not_traded([_rej(sig)], [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert len(rows) == 1
    r = rows[0]
    assert r["strategy"] == "s" and r["symbol"] == "BTCUSDT" and r["side"] == "long"
    assert r["stop"] == 98.0 and r["target"] == 104.0 and r["has_signal"]
    assert r["rule"] == "max_open_positions"


def test_duplicate_refusals_collapse_to_one():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig, at=100), _rej(sig, at=160), _rej(sig, at=220)]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert len(rows) == 1


def test_retry_then_opened_is_not_counted():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig, at=100),
           {"event": "opened", "at": 160, "signal": sig, "connection": "acc1",
            "strategy": "s", "symbol": "BTCUSDT", "side": "long", "qty": 1.0,
            "entry": 100.0, "stop": 98.0, "target": 104.0}]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert rows == []   # it was refused, then taken on a retry: traded, not a what-if


def test_two_accounts_are_separate():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig, conn="acc1"), _rej(sig, conn="acc2")]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert len(rows) == 2
    assert {r["connection"] for r in rows} == {"acc1", "acc2"}


def test_opened_on_one_account_leaves_the_other():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig, conn="acc1"),
           {"event": "opened", "at": 160, "signal": sig, "connection": "acc2",
            "strategy": "s", "symbol": "BTCUSDT", "side": "long"}]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert [r["connection"] for r in rows] == ["acc1"]


def test_exit_signals_never_counted():
    rows = whatif.not_traded([_rej("s:BTCUSDT:0:exit")], [])
    assert rows == []


def test_failed_event_is_order_failed():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [{"event": "failed", "at": 100, "signal": sig, "connection": "acc1",
            "strategy": "s", "symbol": "BTCUSDT", "error": "the venue said no"}]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert rows[0]["rule"] == "order_failed"


# ----------------------------------------------------------------- outcomes

def _long_candles():
    # entry at bar index 1 open=100, stop 98 target 104
    return [mk(0, 100, 100, 100, 100)] + [mk(i, 100, 101, 99.5, 100) for i in range(1, 30)]


def test_outcome_target():
    cs = _long_candles()
    cs[5] = mk(5, 100, 105, 99.5, 104)   # reaches target first
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "target"
    assert o["r"] == pytest.approx(2.0)   # (104-100)/(100-98)


def test_outcome_stop():
    cs = _long_candles()
    cs[4] = mk(4, 100, 100.5, 97.0, 98.5)   # low pierces the stop
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "stop"
    assert o["r"] == pytest.approx(-1.0)


def test_same_bar_stop_and_target_stop_wins():
    cs = _long_candles()
    cs[3] = mk(3, 100, 106, 97.0, 100)   # both the target and the stop are inside this bar
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "stop"   # the stop is assumed to fill first


def test_gap_through_stop_fills_at_open():
    cs = _long_candles()
    cs[6] = mk(6, 95, 95.5, 94, 95)   # opens below the stop: a gap
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "stop_gap"
    assert o["exit"] == pytest.approx(95.0)   # filled at the open, not at the stop


def test_entry_gaps_past_stop_is_unclear():
    # the entry bar itself opens below the stop: the backtest would take no trade
    cs = [mk(0, 100, 100, 100, 100), mk(1, 97, 97.5, 96, 97)] + [mk(i, 97, 98, 96, 97) for i in range(2, 10)]
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "unclear" and o["r"] is None


def test_missing_prices_is_unclear():
    assert whatif.simulate_outcome("long", 0, [], 98.0, 104.0, 0, 0)["ended"] == "unclear"
    # the next bar has not formed yet
    o = whatif.simulate_outcome("long", 10, [mk(0, 100, 101, 99, 100)], 98.0, 104.0, 0, 0)
    assert o["ended"] == "open"


def test_outcome_still_open():
    cs = _long_candles()   # never reaches stop or target
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "open"


def test_time_limit():
    cs = _long_candles()
    o = whatif.simulate_outcome("long", 0, cs, 90.0, 120.0, 0, 0,
                                rules={"time_limit": 2}, timeframe="1h")
    assert o["ended"] == "time_limit" and o["bars_held"] == 2


def test_exit_rule_closes_at_next_open():
    cs = _long_candles()

    def exit_fn(window, pos):
        # ask to leave once four bars have formed
        return "flat" if len(window) >= 4 else "hold"

    o = whatif.simulate_outcome("long", 0, cs, 90.0, 120.0, 0, 0, timeframe="1h", exit_signal=exit_fn)
    assert o["ended"] == "exit_rule"


def test_trailing_stop():
    cs = [mk(0, 100, 100, 100, 100), mk(1, 100, 101, 99.5, 100)]
    # rise to 110 (best close), activation 1R=+2, then fall back
    cs += [mk(2, 100, 104, 100, 104), mk(3, 104, 110, 103, 110), mk(4, 110, 110, 101, 101)]
    cs += [mk(i, 101, 102, 100, 101) for i in range(5, 10)]
    o = whatif.simulate_outcome("long", 0, cs, 98.0, None, 0, 0,
                                rules={"trailing_stop": {"activation_r": 1.0, "distance_r": 0.5}},
                                timeframe="1h")
    assert o["ended"] == "trailing_stop"


def test_costs_lower_the_result():
    cs = _long_candles()
    cs[5] = mk(5, 100, 105, 99.5, 104)
    free = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)["r"]
    costed = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 50, 20)["r"]
    assert costed < free


def test_short_target():
    cs = [mk(0, 100, 100, 100, 100)] + [mk(i, 100, 100.5, 99, 100) for i in range(1, 6)]
    cs[3] = mk(3, 100, 100.5, 95, 96)   # falls to the target for a short
    o = whatif.simulate_outcome("short", 0, cs, 102.0, 96.0, 0, 0)
    assert o["ended"] == "target" and o["r"] == pytest.approx(2.0)


# ----------------------------------------------------------------- state floods

def test_state_flood_later_signals_dropped_while_open():
    # three entry signals on the same strategy and market, one bar apart; the first opens a
    # what-if trade that stays open for several bars, so the next two are dropped.
    rows = []
    for bar in (3600000, 7200000, 10800000):
        rows.append({"signal_id": f"s:BTCUSDT:{bar}:enter_long", "connection": "acc1",
                     "strategy": "s", "symbol": "BTCUSDT", "side": "long", "bar_ts": bar,
                     "at": bar // 1000, "rule": "max_open_positions",
                     "outcome": {"ended": "target", "r": 2.0, "exit_ts": 20 * TF}})
    kept = whatif.dedupe_state_floods(rows)
    assert len(kept) == 1 and kept[0]["bar_ts"] == 3600000


def test_state_flood_counts_again_after_close():
    rows = [
        {"signal_id": "s:BTCUSDT:3600000:enter_long", "connection": "acc1", "strategy": "s",
         "symbol": "BTCUSDT", "side": "long", "bar_ts": 3600000, "at": 3600,
         "rule": "max_open_positions", "outcome": {"ended": "stop", "r": -1.0, "exit_ts": 2 * TF}},
        {"signal_id": "s:BTCUSDT:10800000:enter_long", "connection": "acc1", "strategy": "s",
         "symbol": "BTCUSDT", "side": "long", "bar_ts": 10800000, "at": 10800,
         "rule": "max_open_positions", "outcome": {"ended": "target", "r": 2.0, "exit_ts": 20 * TF}},
    ]
    kept = whatif.dedupe_state_floods(rows)
    assert len(kept) == 2   # the second fires after the first has closed


# ----------------------------------------------------------------- aggregate / verdict

def _row(rule, ended, r, bar=3600000, strat="s", sym="BTCUSDT", conn="acc1"):
    return {"signal_id": f"{strat}:{sym}:{bar}:enter_long", "connection": conn, "strategy": strat,
            "symbol": sym, "side": "long", "bar_ts": bar, "at": bar // 1000, "rule": rule,
            "reason_text": rule, "entry_ref": 100.0, "stop": 98.0, "target": 104.0,
            "strategy_present": True, "outcome": {"ended": ended, "r": r, "exit_ts": bar + TF}}


def test_aggregate_headline_and_dollars():
    rows = [_row("max_open_positions", "target", 2.0), _row("max_open_positions", "stop", -1.0),
            _row("max_open_positions", "open", 0.5)]
    rep = whatif.aggregate(rows, 2.0, "label")
    h = rep["headline"]
    assert h["wins"] == 1 and h["losses"] == 1 and h["open"] == 1
    assert h["net_r"] == pytest.approx(1.0) and h["net_usd"] == pytest.approx(2.0)


def test_rule_verdict_too_few_then_cost_you():
    rows = [_row("max_open_positions", "target", 1.0) for _ in range(5)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "too few to tell"
    rows = [_row("max_open_positions", "target", 1.0) for _ in range(25)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "cost you"   # 25 winners the rule blocked


def test_rule_verdict_helped_when_they_would_have_lost():
    rows = [_row("room_to_floor", "stop", -1.0) for _ in range(25)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "helped"


def test_removed_strategy_marked_estimated():
    rows = [_row("max_open_positions", "stop", -1.0)]
    rows[0]["strategy_present"] = False
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["signals"][0]["estimated"] is True


# ----------------------------------------------------------------- honesty

def test_all_at_once_floor_crossing():
    # ten losing trades of -1R each, closing in time order; risk $2 each, floor $10 -> crossed
    rows = []
    for i in range(10):
        rows.append({"signal_id": f"s:B:{i}:enter_long", "connection": "a", "strategy": "s",
                     "symbol": "B", "side": "long", "bar_ts": i * TF, "at": i * 3600,
                     "rule": "r", "outcome": {"ended": "stop", "r": -1.0, "exit_ts": (i + 1) * TF}})
    rep = whatif.aggregate(rows, 2.0, "label", limits={"max_total_loss_usd": 10.0})
    aao = rep["all_at_once"]
    assert aao["trades"] == 10
    assert aao["floor_breached"] is True
    assert aao["worst_drawdown_r"] == pytest.approx(10.0)


def test_all_at_once_max_concurrent():
    # three trades that all overlap -> peak 3 open at once
    rows = []
    for i in range(3):
        rows.append({"signal_id": f"s:B:{i}:enter_long", "connection": "a", "strategy": "s",
                     "symbol": f"M{i}", "side": "long", "bar_ts": 1 * TF, "at": 3600,
                     "rule": "r", "outcome": {"ended": "target", "r": 1.0, "exit_ts": 50 * TF}})
    rep = whatif.aggregate(rows, 2.0, "label", limits={"max_total_loss_usd": 1000.0})
    assert rep["all_at_once"]["max_concurrent"] == 3


def test_extra_slots_replay():
    # one real trade occupies a slot across the whole window; max_open = 1, so with +1 the
    # what-if trade fits, with +0 it would not.
    class Trip:
        opened_at, closed_at = 0, 100 * 3600
    rows = [{"signal_id": "s:B:3600000:enter_long", "connection": "a", "strategy": "s",
             "symbol": "B", "side": "long", "bar_ts": 3600000, "at": 3600, "rule": "r",
             "outcome": {"ended": "target", "r": 2.0, "exit_ts": 5 * TF}}]
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=[Trip()],
                           limits={"max_open_positions": 1}, extra_slots=(1,))
    row = rep["extra_slots"]["rows"][0]
    assert row["extra"] == 1 and row["taken"] == 1 and row["net_r"] == pytest.approx(2.0)


# ----------------------------------------------------------------- build end to end

def _write(home, name, rows):
    with open(home / name, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def test_build_empty_says_everything_traded(strat_home):
    rep = whatif.build(home=strat_home)
    assert rep["headline"]["signals"] == 0
    assert any("Every signal was traded" in s for s in rep["says"])


def test_build_counts_catching_up_without_cache(strat_home):
    sig = "s:BTCUSDT:3600000:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    rep = whatif.build(home=strat_home)
    assert rep["headline"]["signals"] == 1
    assert rep["headline"]["catching_up"] == 1   # no outcome cached yet
    assert any("catching up" in s for s in rep["says"])


def test_build_uses_injected_outcomes(strat_home):
    sig = "s:BTCUSDT:3600000:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    outcomes = {whatif._okey(sig, "acc1"): {"ended": "target", "r": 2.0, "exit_ts": 7200000,
                                            "strategy_present": True}}
    rep = whatif.build(home=strat_home, outcomes=outcomes)
    assert rep["headline"]["wins"] == 1 and rep["headline"]["net_r"] == pytest.approx(2.0)


def test_build_rule_filter(strat_home):
    log = [_rej("s:BTCUSDT:3600000:enter_long", reasons=["3 positions are already open (your max is 3)"]),
           _rej("s:ETHUSDT:3600000:enter_long", reasons=["this trade would be $5.00, under the minimum of $10.00"])]
    sigs = [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0), _sig("s", "ETHUSDT", 3600000, 98.0, 104.0)]
    _write(strat_home, "trades.jsonl", log)
    _write(strat_home, "signals.jsonl", sigs)
    rep = whatif.build(home=strat_home, rule="below_min_size")
    assert rep["headline"]["signals"] == 1
    assert rep["signals"][0]["symbol"] == "ETHUSDT"


# ----------------------------------------------------------------- the HTTP endpoint

def test_endpoint_returns_report(api, strat_home):
    sig = "s:BTCUSDT:3600000:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    code, body = api("/api/whatif")
    assert code == 200
    assert body["headline"]["signals"] == 1
    assert "says" in body and body["disclaimer"]


def test_endpoint_rule_filter(api, strat_home):
    _write(strat_home, "trades.jsonl",
           [_rej("s:BTCUSDT:3600000:enter_long"),
            _rej("s:ETHUSDT:3600000:enter_long", reasons=["under the minimum of $10.00"])])
    _write(strat_home, "signals.jsonl",
           [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0), _sig("s", "ETHUSDT", 3600000, 98.0, 104.0)])
    code, body = api("/api/whatif?rule=below_min_size")
    assert code == 200 and body["headline"]["signals"] == 1
