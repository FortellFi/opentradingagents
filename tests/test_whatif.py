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


def _approval(sig, conn="acc1", at=100):
    return {"event": "approval_requested", "at": at, "signal": sig, "connection": conn,
            "strategy": sig.split(":")[0], "symbol": sig.split(":")[1], "order": {}}


def test_unanswered_approval_is_a_not_traded_signal():
    sig = "s:BTCUSDT:3600000:enter_long"
    rows = whatif.not_traded([_approval(sig)], [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert len(rows) == 1
    assert rows[0]["rule"] == "not_approved"
    assert "never answered" in rows[0]["reason_text"]


def test_approval_then_opened_is_not_counted():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_approval(sig, at=100),
           {"event": "opened", "at": 160, "signal": sig, "connection": "acc1",
            "strategy": "s", "symbol": "BTCUSDT", "side": "long"}]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert rows == []   # the approval was answered and the trade taken


def test_approval_then_skipped_counts_once():
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_approval(sig, at=100),
           {"event": "skipped", "at": 160, "signal": sig, "connection": "acc1",
            "strategy": "s", "symbol": "BTCUSDT", "reason": "you skipped this one"}]
    rows = whatif.not_traded(log, [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert len(rows) == 1 and rows[0]["rule"] == "not_approved"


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


@pytest.mark.parametrize("side", ["long", "short"])
def test_gap_past_the_target_fills_at_the_open(side):
    cs, stop, target, exit_ = _long_candles(), 98.0, 104.0, 107.0
    cs[6] = mk(6, 107, 108, 106, 107)   # opens beyond the target
    if side == "short":
        cs = [{**c, "open": 200 - c["open"], "high": 200 - c["low"], "low": 200 - c["high"],
               "close": 200 - c["close"]} for c in cs]
        stop, target, exit_ = 102.0, 96.0, 93.0
    o = whatif.simulate_outcome(side, 0, cs, stop, target, 0, 0)
    assert o["ended"] == "target" and o["exit"] == pytest.approx(exit_)
    assert o["r"] == pytest.approx(3.5)


@pytest.mark.parametrize("side,stop,target", [("long", 90.0, 99.0), ("long", 90.0, 100.0),
                                              ("short", 110.0, 101.0), ("short", 110.0, 100.0)])
def test_entry_that_opens_at_or_past_its_target_is_unclear(side, stop, target):
    # the backtest and live both take no trade here
    o = whatif.simulate_outcome(side, 0, _long_candles(), stop, target, 0, 0)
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


def test_no_history_when_candles_start_after_the_signal():
    # the oldest candle opens AFTER the signal bar: we have no prices that far back, so the
    # entry cannot be the true next bar. It must be "no_history", not a fabricated late entry.
    cs = [mk(i, 100, 101, 99, 100) for i in range(5, 12)]   # first candle ts = 5*TF
    o = whatif.simulate_outcome("long", 2 * TF, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "no_history" and o["r"] is None
    assert o["first_bar_ts"] == 5 * TF


def test_history_covering_the_signal_enters_next_bar():
    # history reaches back to (or before) the signal bar: the entry is the next bar, normally.
    cs = _long_candles()
    cs[5] = mk(5, 100, 105, 99.5, 104)
    o = whatif.simulate_outcome("long", 0, cs, 98.0, 104.0, 0, 0)
    assert o["ended"] == "target"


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


DAY = 86_400_000   # one day in ms, to give each row its own bar day


def test_rule_verdict_too_few_then_cost_you():
    rows = [_row("max_open_positions", "target", 1.0, bar=(i + 1) * DAY) for i in range(5)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "too few to tell"
    rows = [_row("max_open_positions", "target", 1.0, bar=(i + 1) * DAY) for i in range(25)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "cost you"   # 25 winners, 25 days: the rule cost you


def test_rule_verdict_helped_when_they_would_have_lost():
    rows = [_row("room_to_floor", "stop", -1.0, bar=(i + 1) * DAY) for i in range(25)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "helped"


def test_rule_verdict_too_few_days_even_with_many_trades():
    # 25 finished trades but all on one day: not enough days to trust a verdict.
    rows = [_row("max_open_positions", "target", 1.0, bar=DAY + i) for i in range(25)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "too few to tell"
    assert rep["by_rule"][0]["days"] == 1


def test_rule_verdict_mostly_one_day():
    # 24 tiny trades over 6 days, plus one huge day that carries the whole result.
    rows = [_row("max_open_positions", "target", 0.01, bar=(i % 6 + 1) * DAY) for i in range(24)]
    rows.append(_row("max_open_positions", "target", 50.0, bar=8 * DAY))
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["by_rule"][0]["verdict"] == "mostly one day"


def test_rule_verdict_mostly_a_few_trades():
    # the loss rests on three big losers: no single day dominates, but drop those three and
    # the sign flips. Each big day pairs a +12 and a -11 so no day's net is large.
    rows = [_row("max_open_positions", "stop", -1.0, bar=(i + 1) * DAY) for i in range(19)]
    for j in range(3):
        b = (100 + j) * DAY
        rows.append(_row("max_open_positions", "target", 12.0, bar=b))
        rows.append(_row("max_open_positions", "stop", -11.0, bar=b))
    rep = whatif.aggregate(rows, 2.0, "label")
    row = rep["by_rule"][0]
    assert row["verdict"] == "mostly a few trades"
    assert abs(row["best_day_share"]) <= 0.5   # it is not one day; it is a few trades


def test_order_failed_never_helped_or_cost():
    rows = [_row("order_failed", "target", 1.0, bar=(i + 1) * DAY) for i in range(25)]
    rows[0]["reason_text"] = "exchange rejected the order: insufficient margin"
    rep = whatif.aggregate(rows, 2.0, "label")
    r = rep["by_rule"][0]
    assert r["verdict"] == "orders failed"
    assert r["reasons"]   # the distinct failure reasons are listed so they can be named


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
    # what-if trade fits, with +0 (the current limit) it does not. Only a signal the max-open
    # rule itself stopped is replayed.
    # the real trade's window brackets the what-if entry (bar_ts 3_600_000 stays in "seconds"
    # under _to_seconds, so the trip must span that value to overlap).
    class Trip:
        opened_at, closed_at = 0, 10_000_000
    rows = [{"signal_id": "s:B:3600000:enter_long", "connection": "a", "strategy": "s",
             "symbol": "B", "side": "long", "bar_ts": 3600000, "at": 3600,
             "rule": "max_open_positions",
             "outcome": {"ended": "target", "r": 2.0, "exit_ts": 5 * TF}}]
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=[Trip()],
                           limits={"max_open_positions": 1}, extra_slots=(1,))
    slot_rows = rep["extra_slots"]["rows"]
    base = slot_rows[0]
    assert base["extra"] == 0 and base["baseline"] is True and base["taken"] == 0
    plus1 = [r for r in slot_rows if r["extra"] == 1][0]
    assert plus1["taken"] == 1 and plus1["net_r"] == pytest.approx(2.0)


def test_extra_slots_only_max_open_signals():
    # a signal refused for another rule is never counted among the extra-slot candidates.
    rows = [{"signal_id": "s:B:3600000:enter_long", "connection": "a", "strategy": "s",
             "symbol": "B", "side": "long", "bar_ts": 3600000, "at": 3600,
             "rule": "news_check",
             "outcome": {"ended": "target", "r": 2.0, "exit_ts": 5 * TF}}]
    rep = whatif.aggregate(rows, 2.0, "label", limits={"max_open_positions": 1},
                           extra_slots=(1,))
    assert rep["extra_slots"]["candidates"] == 0


def _slot_row(sym, at, bar_ts, exit_s, reason, r=1.0):
    return {"signal_id": f"s:{sym}:{bar_ts}:enter_long", "connection": "a", "strategy": "s", "symbol": sym,
            "side": "long", "bar_ts": bar_ts, "at": at, "rule": "max_open_positions", "reason_text": reason,
            "outcome": {"ended": "target", "r": r, "exit_ts": exit_s * 1000}}


def test_extra_slots_counts_what_was_open_when_the_signal_was_refused():
    # The candle opened four hours before the refusal, when the slot was still free. Judged at the
    # refusal the slot is taken, so the current limit takes nothing: that is what really happened.
    T0 = 1_800_000_000
    class Trip:
        opened_at, closed_at = T0 + 7200, T0 + 40_000
    rows = [_slot_row("B", T0 + 14_400, T0 * 1000, T0 + 30_000, "1 positions are already open (your max is 1)")]
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=[Trip()], limits={"max_open_positions": 1}, extra_slots=(1,))
    assert [x["taken"] for x in rep["extra_slots"]["rows"]] == [0, 1]


def test_extra_slots_uses_the_limit_in_force_then():
    # Refused when the limit was 1; the user has raised it to 3 since. The extra slot counts from 1.
    T0 = 1_800_000_000
    class Trip:
        opened_at, closed_at = T0, T0 + 40_000
    why = "1 positions are already open (your max is 1)"
    rows = [_slot_row("B", T0 + 100, T0 * 1000, T0 + 30_000, why), _slot_row("C", T0 + 200, T0 * 1000, T0 + 30_000, why)]
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=[Trip()], limits={"max_open_positions": 3}, extra_slots=(1, 2))
    assert [x["taken"] for x in rep["extra_slots"]["rows"]] == [0, 1, 2]
    assert rep["extra_slots"]["earlier_limits"] == [1]


def test_extra_slots_real_open_position_takes_a_slot():
    # a real position still open occupies the only slot at the current limit, so the baseline
    # takes nothing; raising the limit by one then lets the what-if trade in.
    rows = [{"signal_id": "s:B:3600000:enter_long", "connection": "a", "strategy": "s",
             "symbol": "B", "side": "long", "bar_ts": 3600000, "at": 3600,
             "rule": "max_open_positions",
             "outcome": {"ended": "target", "r": 2.0, "exit_ts": 5 * TF}}]
    rep = whatif.aggregate(rows, 2.0, "label",
                           real_open=[{"opened_at": 0, "planned_risk": 50.0}],
                           limits={"max_open_positions": 1}, extra_slots=(1,))
    base = rep["extra_slots"]["rows"][0]
    plus1 = [r for r in rep["extra_slots"]["rows"] if r["extra"] == 1][0]
    assert base["taken"] == 0   # the open position holds the one slot at the current limit
    assert plus1["taken"] == 1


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


# ----------------------------------------------------------------- honesty, revised

class _Trip:
    """A stand-in for review.Trip: only the fields _all_at_once / _extra_slots read."""
    def __init__(self, closed_at, pnl, planned_risk, opened_at=0):
        self.closed_at, self.pnl, self.planned_risk = closed_at, pnl, planned_risk
        self.opened_at = opened_at


def _fin(i, r, conn="a"):
    return {"signal_id": f"s:B:{i}:enter_long", "connection": conn, "strategy": "s",
            "symbol": "B", "side": "long", "bar_ts": i * TF, "at": i * 3600,
            "rule": "max_open_positions",
            "outcome": {"ended": "stop" if r < 0 else "target", "r": r, "exit_ts": (i + 1) * TF}}


def test_all_at_once_combines_with_real_trades():
    # two what-if losers (-1 R each) plus three real losers (-2 R each) -> combined drop 8 R.
    rows = [_fin(1, -1.0), _fin(2, -1.0)]
    trips = [_Trip(closed_at=3 * TF, pnl=-4.0, planned_risk=2.0),
             _Trip(closed_at=4 * TF, pnl=-4.0, planned_risk=2.0),
             _Trip(closed_at=5 * TF, pnl=-4.0, planned_risk=2.0)]
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=trips,
                           limits={"max_total_loss_usd": 1000.0})
    aao = rep["all_at_once"]
    assert aao["real_trades"] == 3
    assert aao["worst_drawdown_r"] == pytest.approx(8.0)   # not 2.0 from the what-if alone


def test_all_at_once_floor_breach_is_combined():
    rows = [_fin(1, -1.0), _fin(2, -1.0)]        # -2 R -> -4 USD
    trips = [_Trip(closed_at=3 * TF, pnl=-4.0, planned_risk=2.0)]   # -2 R -> -4 USD
    rep = whatif.aggregate(rows, 2.0, "label", real_trips=trips,
                           limits={"max_total_loss_usd": 6.0})
    assert rep["all_at_once"]["floor_known"] is True
    assert rep["all_at_once"]["floor_breached"] is True   # combined -8 USD past a -6 floor


def test_all_at_once_floor_unknown_when_no_floor():
    rows = [_fin(1, -1.0), _fin(2, -1.0)]
    rep = whatif.aggregate(rows, 2.0, "label", limits={})
    aao = rep["all_at_once"]
    assert aao["floor_known"] is False and aao["floor_breached"] is False
    # the plain-words line must not claim the floor held
    joined = " ".join(rep["says"])
    assert "cannot be said" in joined and "stayed inside" not in joined


def test_all_at_once_worst_case_open_at_stops():
    # one what-if trade still open, plus a real open position risking $50; floor $5.
    rows = [{"signal_id": "s:B:1:enter_long", "connection": "a", "strategy": "s", "symbol": "B",
             "side": "long", "bar_ts": TF, "at": 3600, "rule": "max_open_positions",
             "outcome": {"ended": "open", "r": 0.3, "exit_ts": 9 * TF}}]
    rep = whatif.aggregate(rows, 2.0, "label",
                           real_open=[{"opened_at": 0, "planned_risk": 50.0}],
                           limits={"max_total_loss_usd": 5.0})
    aao = rep["all_at_once"]
    assert aao["worst_case_stop_usd"] == pytest.approx(52.0)   # 1 what-if (2) + real open (50)
    assert aao["floor_breached"] is True


# ----------------------------------------------------------------- headline verdict

def test_headline_about_even_when_small_vs_swing():
    # the running result swings far up and back to about zero: honestly about even, not a win.
    rows = [_fin(1, 8.0), _fin(2, -7.8)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["headline"]["verdict"] == "about even"
    assert any("about even" in s for s in rep["says"])


def test_headline_gain_when_clear():
    rows = [_fin(i, 1.0) for i in range(1, 6)]
    rep = whatif.aggregate(rows, 2.0, "label")
    assert rep["headline"]["verdict"] == "gain"


def test_report_has_period(strat_home):
    sig = "s:BTCUSDT:3600000:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    rep = whatif.build(home=strat_home, now=5_000_000)
    assert rep["period"]["to"] == 5_000_000
    assert rep["period"]["from"] == 100   # the earliest refusal time


# ----------------------------------------------------------------- refresh throttling

def _refresh_fixture(strat_home):
    sig = "s:BTCUSDT:3600000:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    return sig


def test_refresh_does_nothing_when_all_final(strat_home):
    sig = _refresh_fixture(strat_home)
    whatif.write_cache(strat_home, {whatif._okey(sig, "acc1"):
                                    {"ended": "target", "r": 2.0, "final": True}})
    calls = []
    out = whatif.refresh(home=strat_home,
                         fetch=lambda *a: calls.append(a) or [])
    assert out["done"] is True and out["markets"] == 0 and calls == []


def test_refresh_no_history_not_retried_until_deeper(strat_home):
    sig = _refresh_fixture(strat_home)
    # candles that all start AFTER the signal bar (3_600_000 ms): no prices that far back.
    late = [mk(i, 100, 101, 99, 100) for i in range(10, 20)]
    out1 = whatif.refresh(home=strat_home, fetch=lambda *a: late, now=1_000)
    cached = whatif.read_cache(strat_home)[whatif._okey(sig, "acc1")]
    assert cached["ended"] == "no_history" and cached["final"] is False
    assert out1["computed"] == 1
    # a second round with the SAME shallow history must not recompute it
    out2 = whatif.refresh(home=strat_home, fetch=lambda *a: late, now=2_000)
    assert out2["computed"] == 0


def test_refresh_max_markets_caps_a_round(strat_home):
    log, sigs = [], []
    for sym in ("AAAUSDT", "BBBUSDT", "CCCUSDT"):
        s = f"s:{sym}:3600000:enter_long"
        log.append(_rej(s))
        sigs.append(_sig("s", sym, 3600000, 98.0, 104.0))
    _write(strat_home, "trades.jsonl", log)
    _write(strat_home, "signals.jsonl", sigs)
    cs = [mk(i, 100, 101, 99, 100) for i in range(10)]
    out = whatif.refresh(home=strat_home, fetch=lambda *a: cs, max_markets=1)
    assert out["markets_done"] == 1 and out["done"] is False and out["stopped"]


# ----------------------------------------------------------------- the worst case, moment by moment

T0 = 1_800_000_000   # a real clock time in seconds, on an hour


def _held(sym, start_h, end_h, r=1.0, conn="demo-exchange", ended="target"):
    """A what-if trade whose signal bar opens at hour ``start_h``: it enters one hour later."""
    bar = (T0 + start_h * 3600) * 1000
    return {"signal_id": f"sample-trend:{sym}:{bar}:enter_long", "connection": conn,
            "strategy": "sample-trend", "symbol": sym, "side": "long", "bar_ts": bar,
            "at": bar // 1000 + 3605, "timeframe": "1h", "rule": "max_open_positions",
            "outcome": {"ended": ended, "r": r, "exit_ts": (T0 + end_h * 3600) * 1000}}


def _real(start_h, end_h, pnl, risk, conn="demo-exchange"):
    t = _Trip(T0 + end_h * 3600, pnl, risk, opened_at=T0 + start_h * 3600)
    t.connection = conn
    return t


def test_worst_case_is_the_busiest_moment_not_the_end():
    # Three trades overlap and all close with a profit. Each risks $2 and the floor is $5: with
    # all three open, every stop being hit is 3 x $2 = $6, past the floor. Nothing is open at the end.
    rows = [_held("ZEPH", 0, 10), _held("NODE", 1, 11), _held("GLID", 2, 12)]
    rep = whatif.aggregate(rows, 2.0, "label", limits={"max_total_loss_usd": 5.0})
    a = rep["all_at_once"]
    assert a["open_now"] == 0 and a["max_concurrent"] == 3
    assert a["worst_case_low_usd"] == pytest.approx(-6.0)
    assert a["worst_case_open"] == 3 and a["worst_case_stop_usd"] == pytest.approx(6.0)
    assert a["floor_breached"] is True
    assert a["worst_case_at"] == a["floor_breached_at"] == T0 + 3 * 3600   # the third one enters
    text = " ".join(rep["says"])
    assert "would have breached your loss floor" in text and "stayed inside" not in text
    # one after the other they never risk more than $2 together
    rows = [_held("ZEPH", 0, 3), _held("NODE", 3, 6), _held("GLID", 6, 9)]
    rep = whatif.aggregate(rows, 2.0, "label", limits={"max_total_loss_usd": 5.0})
    a = rep["all_at_once"]
    assert a["max_concurrent"] == 1 and a["worst_case_low_usd"] == pytest.approx(-2.0)
    assert a["floor_breached"] is False and "stayed inside" in " ".join(rep["says"])


def test_worst_case_counts_real_results_and_real_open_risk_at_that_moment():
    # By hand: a real trade lost $3 before (hours 0 to 1). At hour 5 one what-if ($2) and a real
    # trade risking $4 are open together: -3 - 2 - 4 = -9. The real one then closes $1 up.
    trips = [_real(0, 1, -3.0, 3.0), _real(5, 6, 1.0, 4.0)]
    rep = whatif.aggregate([_held("ZEPH", 2, 10)], 2.0, "label", real_trips=trips,
                           limits={"max_total_loss_usd": 8.0})
    a = rep["all_at_once"]
    assert a["worst_case_low_usd"] == pytest.approx(-9.0) and a["worst_case_open"] == 2
    assert a["floor_breached"] is True and a["worst_case_at"] == T0 + 5 * 3600


def test_the_floor_is_judged_per_account():
    # The floor is one account's own. Two accounts with $4 at risk each are not one with $8, and a
    # $50 gain on one does not cover the other.
    rows = [_held("ZEPH", 0, 10, conn="demo-a"), _held("NODE", 0, 10, conn="demo-b")]
    rep = whatif.aggregate(rows, 4.0, "label", limits={"max_total_loss_usd": 6.0})
    assert rep["all_at_once"]["worst_case_low_usd"] == pytest.approx(-4.0)
    assert rep["all_at_once"]["floor_breached"] is False
    trips = [_real(-5, -4, 50.0, 4.0, conn="demo-a"), _real(-5, -4, -3.0, 4.0, conn="demo-b")]
    a = whatif.aggregate(rows, 4.0, "label", real_trips=trips,
                         limits={"max_total_loss_usd": 6.0})["all_at_once"]
    assert a["worst_case_low_usd"] == pytest.approx(-7.0) and a["floor_breached"] is True
    assert a["worst_case_connection"] == "demo-b"


def test_floor_reassurance_says_what_it_left_out():
    lost = _held("NODE", 0, 10)
    lost["outcome"] = {"ended": "unclear", "r": None, "exit_ts": None}
    rep = whatif.aggregate([_held("ZEPH", 0, 10), lost], 2.0, "label",
                           real_open=[{"opened_at": T0, "planned_risk": None}],
                           limits={"max_total_loss_usd": 50.0})
    assert rep["all_at_once"]["not_counted"] == 2
    assert "2 trades with no known price or risk are left out" in " ".join(rep["says"])


# ----------------------------------------------------------------- dollars: what real trades risk

def _took(sym, at, risk, pnl, conn="acc1", strat="s"):
    base = {"connection": conn, "symbol": sym, "strategy": strat, "side": "long", "qty": 1.0, "entry": 100.0}
    return [{**base, "event": "opened", "at": at, "stop": 100.0 - risk, "target": 110.0},
            {**base, "event": "closed", "at": at + 60, "exit": 100.0 + pnl, "pnl": pnl}]


def test_dollars_use_the_risk_real_trades_carried_not_the_cap(strat_home):
    # The cap is $10 a trade, the real trades risked $1, $2 and $6: the middle is $2, so a refused
    # signal that made 2 R would have made $4, not $20.
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig)] + _took("ZEPH", 200, 1.0, 1.0) + _took("NODE", 400, 2.0, -2.0) + _took("GLID", 600, 6.0, 3.0)
    outcomes = {whatif._okey(sig, "acc1"): {"ended": "target", "r": 2.0, "exit_ts": 7200000}}
    cfg = {"limits": {"max_risk_per_trade_usd": 10.0, "max_open_positions": 1, "max_total_loss_usd": 50.0}}
    sigs = [_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)]
    rep = whatif.build(home=strat_home, cfg=cfg, trade_log=log, signals=sigs, outcomes=outcomes)
    h = rep["headline"]
    assert h["risk_per_trade_usd"] == pytest.approx(2.0) and h["net_usd"] == pytest.approx(4.0)
    assert rep["by_rule"][0]["net_usd"] == rep["signals"][0]["usd"] == pytest.approx(4.0)
    assert "3 real trades" in h["risk_label"] and "$2.00" in rep["says"][0]


def test_no_real_trade_means_r_only(strat_home):
    # Nothing real to size them by: the cap is not a stand-in, so there are no dollars at all.
    sig = "s:BTCUSDT:3600000:enter_long"
    outcomes = {whatif._okey(sig, "acc1"): {"ended": "target", "r": 2.0, "exit_ts": 7200000}}
    cfg = {"limits": {"max_risk_per_trade_usd": 10.0, "max_open_positions": 1, "max_total_loss_usd": 50.0}}
    rep = whatif.build(home=strat_home, cfg=cfg, trade_log=[_rej(sig)], outcomes=outcomes,
                       signals=[_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    h = rep["headline"]
    assert h["net_r"] == pytest.approx(2.0)
    assert h["net_usd"] is None and h["risk_per_trade_usd"] is None and rep["signals"][0]["usd"] is None
    assert rep["by_rule"][0]["net_usd"] is None
    assert rep["all_at_once"]["floor_known"] is False
    text = " ".join(rep["says"])
    assert "$" not in text and "stayed inside" not in text and "cannot be said" in text


def test_a_strategy_filter_still_counts_the_rest_of_the_account(strat_home):
    # The floor and the slots belong to the account, so another strategy's open trade counts even when
    # the report is narrowed to one strategy: $2 what-if + $30 real open = $32, past a $20 floor.
    sig = "s:BTCUSDT:3600000:enter_long"
    log = [_rej(sig, reasons=["1 positions are already open (your max is 1)"])] + _took("ZEPH", 50, 2.0, 1.0) + _took("NODE", 60, 30.0, 0.0, strat="box-fade")[:1]
    outcomes = {whatif._okey(sig, "acc1"): {"ended": "target", "r": 2.0, "exit_ts": 7200000}}
    cfg = {"limits": {"max_risk_per_trade_usd": 10.0, "max_open_positions": 1, "max_total_loss_usd": 20.0}}
    rep = whatif.build(home=strat_home, cfg=cfg, trade_log=log, outcomes=outcomes, strategy="s",
                       signals=[_sig("s", "BTCUSDT", 3600000, 98.0, 104.0)])
    assert rep["all_at_once"]["floor_breached"] is True
    assert rep["extra_slots"]["rows"][0]["taken"] == 0   # the other strategy holds the one slot


# ----------------------------------------------------------------- accounts of different size

def _two_accounts(big_trades=2):
    """The review's case. "small" closed 5 real trades risking $1, "big" closed 2 risking $20 with
    $10 won in all. Three overlapping signals were refused on "big" and would all have won 1 R."""
    log = [e for i in range(5) for e in _took("ZEPH", T0 - 90_000 + 600 * i, 1.0, 0.5, conn="small")]
    log += [e for i in range(big_trades) for e in _took("NODE", T0 - 80_000 + 600 * i, 20.0, 5.0, conn="big")]
    sigs, outcomes = [], {}
    for k, sym in enumerate(("AAA", "BBB", "CCC")):
        bar = (T0 + k * 3600) * 1000
        sid = f"s:{sym}:{bar}:enter_long"
        log.append(_rej(sid, conn="big", at=T0 + (k + 1) * 3600 + 5))
        sigs.append(_sig("s", sym, bar, 98.0, 102.0))
        outcomes[whatif._okey(sid, "big")] = {"ended": "target", "r": 1.0, "exit_ts": (T0 + (10 + k) * 3600) * 1000}
    return dict(trade_log=log, signals=sigs, outcomes=outcomes,
                cfg={"limits": {"max_risk_per_trade_usd": 100.0, "max_open_positions": 1, "max_total_loss_usd": 50.0}})


def _also_refused_on(case, conn, r=1.0):
    """One more refused signal, on another account, that ran beside the three."""
    bar = T0 * 1000
    sid = f"s:DDD:{bar}:enter_long"
    case["trade_log"].append(_rej(sid, conn=conn, at=T0 + 3605))
    case["signals"].append(_sig("s", "DDD", bar, 98.0, 102.0))
    case["outcomes"][whatif._okey(sid, conn)] = {"ended": "target" if r > 0 else "stop", "r": r,
                                                 "exit_ts": (T0 + 5 * 3600) * 1000}
    return case


def test_each_account_is_sized_by_its_own_trades(strat_home):
    # By hand on "big": $10 already won, three open at $20 each: 10 - 60 = -$50, the floor itself.
    # One size over both accounts would be $1 a trade, $3 at the stops, and "stayed inside".
    case = _two_accounts()
    for rep in (whatif.build(home=strat_home, **case), whatif.build(home=strat_home, connection="big", **case)):
        a, text = rep["all_at_once"], " ".join(rep["says"])
        assert a["worst_case_stop_usd"] == pytest.approx(60.0) and a["worst_case_low_usd"] == pytest.approx(-50.0)
        assert a["floor_breached"] is True and a["worst_case_connection"] == "big"
        assert "would have breached your loss floor" in text and "stayed inside" not in text
        # 3 x 1 R at $20 everywhere a dollar is shown
        assert rep["headline"]["net_usd"] == pytest.approx(60.0) == rep["by_rule"][0]["net_usd"]
        assert [s["usd"] for s in rep["signals"]] == [20.0] * 3
        assert rep["headline"]["risk_by_account"] == [{"connection": "big", "name": "big", "risk_usd": 20.0, "trades": 2}]


def test_a_total_over_two_accounts_adds_each_at_its_own_size(strat_home):
    # Three won 1 R at $20 on "big", one lost 1 R at $1 on "small": 60 - 1 = $59, and 2 R in all.
    rep = whatif.build(home=strat_home, **_also_refused_on(_two_accounts(), "small", r=-1.0))
    h = rep["headline"]
    assert h["net_r"] == pytest.approx(2.0) and h["net_usd"] == pytest.approx(59.0)
    assert h["risk_per_trade_usd"] is None                      # there is no one size to name
    assert "each trade at what its own account usually risks" in rep["says"][0]
    assert {s["connection"]: s["usd"] for s in rep["signals"]} == {"big": 20.0, "small": -1.0}
    assert rep["all_at_once"]["floor_breached"] is True
    assert "breached your loss floor on big" in " ".join(rep["says"])
    # under the max of 3 then in force one of the "big" three finds no slot: 2 x 20 - 1; one more slot takes all
    assert [x["net_usd"] for x in rep["extra_slots"]["rows"][:2]] == [39.0, 59.0]


def test_an_account_without_a_real_trade_is_never_reassured(strat_home):
    # "big" has no real trade yet. Its three signals have no dollars, and its floor cannot be judged;
    # "small" is fine by itself, which must not read as "the floor held".
    case = _also_refused_on(_two_accounts(big_trades=0), "small")
    rep = whatif.build(home=strat_home, **case)
    a, h, text = rep["all_at_once"], rep["headline"], " ".join(rep["says"])
    assert a["accounts_not_judged"] == ["big"] and a["floor_known"] is False and a["floor_breached"] is False
    assert "stayed inside" not in text and "cannot be said for big" in text
    assert h["net_usd"] == pytest.approx(1.0) and h["no_size"] == {"trades": 3, "accounts": ["big"]}
    assert "3 of them on big have no dollars" in rep["says"][0]
    assert {s["connection"]: s["usd"] for s in rep["signals"]} == {"small": 1.0, "big": None}
    assert rep["by_rule"][0]["net_usd"] == pytest.approx(1.0) and rep["by_rule"][0]["no_size"] == 3
    assert a["worst_drawdown_usd"] is None                      # a drop with trades missing is no drop


def test_a_breach_is_reported_even_when_another_account_cannot_be_judged(strat_home):
    rep = whatif.build(home=strat_home, **_also_refused_on(_two_accounts(), "new-one"))
    a, text = rep["all_at_once"], " ".join(rep["says"])
    assert a["floor_breached"] is True and a["floor_known"] is True and a["accounts_not_judged"] == ["new-one"]
    assert "breached your loss floor on big" in text and "cannot be said for new-one" in text


def test_a_real_trade_with_no_planned_risk_leaves_the_count_when_it_closes():
    # Its stop sat at its entry: $0 at risk, but it is one open trade from hour 1 to hour 2. At hour 5
    # only the two what-if trades are open.
    rows = [_held("ZEPH", 0, 10), _held("NODE", 4, 11)]
    a = whatif.aggregate(rows, 2.0, "label", real_trips=[_real(1, 2, 0.0, 0.0)],
                         limits={"max_total_loss_usd": 50.0})["all_at_once"]
    assert a["worst_case_low_usd"] == pytest.approx(-4.0) and a["worst_case_open"] == 2


def test_one_side_refusals_have_their_own_group():
    why = "2 long positions are already open (your max on one side is 2)"
    assert whatif.reason_group(why) == "max_same_side"
    assert whatif.reason_group("2 positions are already open (your max is 2)") == "max_open_positions"
    row = _slot_row("B", T0 + 100, T0 * 1000, T0 + 30_000, why)
    row["rule"] = whatif.reason_group(why)
    rep = whatif.aggregate([row], 2.0, "label", limits={"max_open_positions": 3}, extra_slots=(1,))
    assert rep["by_rule"][0]["label"] == "Too many on one side"
    assert rep["extra_slots"]["candidates"] == 0      # one more slot would not have let it in


def test_an_unconfirmed_or_unprotected_position_is_open_risk_too():
    base = {"connection": "a", "symbol": "ZEPH", "entry": 100.0, "stop": 95.0, "qty": 2.0, "strategy": "s"}
    for ev in ("opened", "open_unknown", "open_unprotected"):
        held = whatif._open_positions([{**base, "event": ev, "at": 10}])
        assert len(held) == 1 and held[0]["planned_risk"] == pytest.approx(10.0)
        for end in ("closed", "open_not_filled"):
            assert whatif._open_positions([{**base, "event": ev, "at": 10}, {**base, "event": end, "at": 20}]) == []


# ----------------------------------------------------------------- an ended and a new account on one connection

def _acct(key, label, **kw):
    return {"key": key, "connection": "demo-exchange", "label": label, "state": "active", "legacy": False,
            "started_at": None, "first_seen": T0 - 200_000, "ended_at": None, "floor_usd": None, **kw}


def _lifecycle(home, floor_2=50.0, more_connections=()):
    """Account 1 ended at T0 and Account 2 began there, on the same connection."""
    conns = {"demo-exchange": {"current": "a2", "legacy": {"to": "a1", "from": None, "earlier": None, "positions": "a1"}}}
    conns.update({c: {"current": None} for c in more_connections})
    (home / "accounts.json").write_text(json.dumps({"version": 1, "salt": "x", "next": 3, "changes": [],
        "accounts": {"a1": _acct("a1", "Account 1", state="ended", ended_at=T0),
                     "a2": _acct("a2", "Account 2", started_at=T0, floor_usd=floor_2)}, "connections": conns}))


def _on(rows, account):
    return [{**e, "account": account} for e in rows]


def _changed_account(new_trades=2):
    """Account 1 risked $1 a trade and lost $30 on one of them; Account 2 closed ``new_trades`` risking
    $20, $5 won on each. One signal was refused on Account 1, then three that overlap on Account 2."""
    ce = "demo-exchange"
    # Account 1's rows are from before accounts were kept: they carry no account of their own
    log = [e for i in range(5) for e in _took("ZEPH", T0 - 90_000 + 600 * i, 1.0, -30.0 if i == 0 else 0.5, conn=ce)]
    log += _on([e for i in range(new_trades) for e in _took("NODE", T0 + 600 * i, 20.0, 5.0, conn=ce)], "a2")
    sigs, outcomes = [], {}
    for sym, hour, account in (("OLD", -20, None), ("AAA", 2, "a2"), ("BBB", 3, "a2"), ("CCC", 4, "a2")):
        bar = (T0 + hour * 3600) * 1000
        sid = f"s:{sym}:{bar}:enter_long"
        row = _rej(sid, conn=ce, at=T0 + (hour + 1) * 3600 + 5)
        log.append({**row, "account": account} if account else row)
        sigs.append(_sig("s", sym, bar, 98.0, 102.0))
        outcomes[whatif._okey(sid, ce)] = {"ended": "target", "r": 1.0, "exit_ts": (T0 + (hour + 10) * 3600) * 1000}
    return dict(trade_log=log, signals=sigs, outcomes=outcomes,
                cfg={"limits": {"max_risk_per_trade_usd": 100.0, "max_open_positions": 1, "max_total_loss_usd": 100.0}})


def test_an_ended_and_a_new_account_are_each_judged_by_their_own(strat_home):
    # Account 2 by hand: $10 won, three open at $20: -$50, its own floor (the shared one is $100).
    # Account 1's $30 loss and its $1 size are not Account 2's.
    _lifecycle(strat_home)
    case = _changed_account()
    rep = whatif.build(home=strat_home, **case)
    a, h = rep["all_at_once"], rep["headline"]
    assert a["accounts"] == 2 and a["accounts_breached"] == ["demo-exchange (Account 2)"]
    assert a["worst_case_low_usd"] == pytest.approx(-50.0) and a["floor_usd"] == pytest.approx(50.0)
    assert "breached your loss floor on demo-exchange (Account 2)" in " ".join(rep["says"])
    assert h["net_usd"] == pytest.approx(61.0)               # 1 x $1 on Account 1, 3 x $20 on Account 2
    assert {s["symbol"]: s["usd"] for s in rep["signals"]} == {"OLD": 1.0, "AAA": 20.0, "BBB": 20.0, "CCC": 20.0}


@pytest.mark.parametrize("view", ["current", "a2"])
def test_the_view_of_the_new_account_has_only_its_own(strat_home, view):
    _lifecycle(strat_home)
    rep = whatif.build(home=strat_home, account=view, **_changed_account())
    a = rep["all_at_once"]
    assert [s["symbol"] for s in rep["signals"]] == ["CCC", "BBB", "AAA"]     # not the one from before it began
    assert rep["headline"]["risk_per_trade_usd"] == pytest.approx(20.0) and a["real_trades"] == 2
    assert a["floor_breached"] is True and a["worst_case_low_usd"] == pytest.approx(-50.0)


def test_the_view_of_the_ended_account_keeps_the_shared_floor(strat_home):
    # By hand: -30 + 4 x 0.5 = -$28 before the signal, $1 more at its stop: -$29 of the shared $100.
    _lifecycle(strat_home)
    rep = whatif.build(home=strat_home, account="a1", **_changed_account())
    a = rep["all_at_once"]
    assert [s["symbol"] for s in rep["signals"]] == ["OLD"] and a["floor_usd"] == pytest.approx(100.0)
    assert a["worst_case_low_usd"] == pytest.approx(-29.0) and a["floor_known"] and not a["floor_breached"]


def test_a_looser_account_floor_does_not_loosen_the_shared_one(strat_home):
    _lifecycle(strat_home, floor_2=500.0)
    rep = whatif.build(home=strat_home, account="a2", **_changed_account())
    assert rep["all_at_once"]["floor_usd"] == pytest.approx(100.0)


def test_a_new_account_does_not_borrow_the_size_of_the_ended_one(strat_home):
    _lifecycle(strat_home)
    case = _changed_account(new_trades=0)
    rep = whatif.build(home=strat_home, account="current", **case)
    assert rep["headline"]["net_usd"] is None and rep["all_at_once"]["floor_known"] is False
    rep = whatif.build(home=strat_home, **case)
    text = " ".join(rep["says"])
    assert rep["all_at_once"]["accounts_not_judged"] == ["demo-exchange (Account 2)"]
    assert "stayed inside" not in text and "cannot be said for demo-exchange (Account 2)" in text
    assert rep["headline"]["net_usd"] == pytest.approx(1.0)


def test_one_account_without_a_floor_stops_the_reassurance(strat_home):
    # No shared floor: Account 2 has its own $500, Account 1 has none, so nothing can be said for both.
    _lifecycle(strat_home, floor_2=500.0)
    case = _changed_account()
    case["cfg"]["limits"]["max_total_loss_usd"] = None
    rep = whatif.build(home=strat_home, **case)
    a, text = rep["all_at_once"], " ".join(rep["says"])
    assert a["accounts_without_floor"] == ["demo-exchange (Account 1)"] and a["floor_known"] is False
    assert "stayed inside" not in text and "no loss floor is set for demo-exchange (Account 1)" in text


def _unnamed(sym, at):
    """An order that failed before its connection was written down."""
    sid = f"s:{sym}:{(at - 3600) * 1000}:enter_long"
    return sid, {"event": "failed", "at": at, "signal": sid, "strategy": "s", "symbol": sym, "error": "busy"}


def test_a_refusal_with_no_connection_goes_to_the_account_of_its_time(strat_home):
    _lifecycle(strat_home)
    case = _changed_account()
    for sym, at in (("EARLY", T0 - 7200), ("LATE", T0 + 7200)):
        sid, row = _unnamed(sym, at)
        case["trade_log"].append(row)
        case["signals"].append(_sig("s", sym, (at - 3600) * 1000, 98.0, 102.0))
        case["outcomes"][whatif._okey(sid, None)] = {"ended": "stop", "r": -1.0, "exit_ts": (at + 60) * 1000}
    # this one was opened after all, on the connection: it was traded
    sid, row = _unnamed("DONE", T0 + 9000)
    case["trade_log"] += [row, {"event": "opened", "at": T0 + 9060, "signal": sid, "connection": "demo-exchange",
                                "account": "a2", "symbol": "DONE", "strategy": "s"}]
    def shown(view):
        return {s["symbol"]: s["usd"] for s in whatif.build(home=strat_home, account=view, **case)["signals"]}
    assert shown("a1") == {"OLD": 1.0, "EARLY": -1.0}
    assert shown("current") == {"AAA": 20.0, "BBB": 20.0, "CCC": 20.0, "LATE": -20.0}
    assert len(shown(None)) == 6


def test_an_empty_view_does_not_speak_for_the_other_accounts(strat_home):
    _lifecycle(strat_home)
    case = _changed_account()
    case["trade_log"] = [e for e in case["trade_log"] if not (e["event"] == "rejected" and e.get("account"))]
    assert whatif.build(home=strat_home, account="current", **case)["says"] == [
        "Every signal was traded, or there are no signals yet, in this view."]


def test_a_refusal_with_no_connection_is_not_guessed_between_two(strat_home):
    _lifecycle(strat_home, more_connections=("demo-other",))
    case = _changed_account()
    case["trade_log"].append(_unnamed("LATE", T0 + 7200)[1])
    assert "LATE" not in [s["symbol"] for s in whatif.build(home=strat_home, account="a2", **case)["signals"]]
    row = [s for s in whatif.build(home=strat_home, **case)["signals"] if s["symbol"] == "LATE"][0]
    assert row["connection"] is None and row["usd"] is None


def test_an_open_trade_of_the_ended_account_does_not_hide_the_new_ones(strat_home):
    # The same strategy and market was refused on both accounts, and the first one is still running.
    rows = []
    for account, hour in (("a1", 0), ("a2", 3)):
        r = _held("ZEPH", hour, 20)
        rows.append({**r, "account": account})
    assert len(whatif.dedupe_state_floods(rows)) == 2


def test_each_account_is_judged_on_its_own_floor(strat_home):
    # One connection, two accounts one after the other, and the second one has a tighter floor of its
    # own ($3) than the shared one ($50): $4 at risk on it is past its floor. The first account's
    # $40 gain is another account's money.
    from dashboard import accounts
    data = accounts._empty()
    data["accounts"] = {"a1": {"key": "a1", "label": "Account 1", "connection": "demo-exchange", "state": "ended"},
                        "a2": {"key": "a2", "label": "Account 2", "connection": "demo-exchange", "state": "active", "floor_usd": 3.0}}
    data["connections"] = {"demo-exchange": {"current": "a2", "legacy": {"to": "a1", "earlier": "a1"}}}
    accounts._save(data)
    day = 86400
    old, new = f"s:ZEPH:{T0 * 1000}:enter_long", f"s:NODE:{(T0 + 9 * day) * 1000}:enter_long"
    log = ([{**_rej(old, conn="demo-exchange", at=T0 + 3700)}]
           + _took("GLID", T0 + day, 4.0, 40.0, conn="demo-exchange")
           + [{**_rej(new, conn="demo-exchange", at=T0 + 9 * day + 3700), "account": "a2"}]
           + [{**e, "account": "a2"} for e in _took("GLID", T0 + 20 * day, 4.0, 1.0, conn="demo-exchange")])
    sigs = [_sig("s", "ZEPH", T0 * 1000, 98.0, 104.0), _sig("s", "NODE", (T0 + 9 * day) * 1000, 98.0, 104.0)]
    outcomes = {whatif._okey(k, "demo-exchange"): {"ended": "target", "r": 1.0, "exit_ts": x}
                for k, x in ((old, (T0 + 7200) * 1000), (new, (T0 + 10 * day) * 1000))}
    cfg = {"limits": {"max_risk_per_trade_usd": 10.0, "max_open_positions": 1, "max_total_loss_usd": 50.0}}
    kw = dict(home=strat_home, cfg=cfg, trade_log=log, signals=sigs, outcomes=outcomes)
    a = whatif.build(account="current", **kw)["all_at_once"]
    assert a["accounts"] == 1 and a["floor_usd"] == 3.0
    assert a["worst_case_low_usd"] == pytest.approx(-4.0) and a["floor_breached"] is True
    a = whatif.build(account="all", **kw)["all_at_once"]
    assert a["accounts"] == 2 and a["floor_usd"] == 3.0 and a["floor_breached"] is True
    assert a["worst_case_connection"] == "demo-exchange (Account 2)"
