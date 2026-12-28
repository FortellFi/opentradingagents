"""Live vs backtest (dashboard/live_check.py).

Every expected number here is worked out by hand from a tiny strategy on a hand-made candle
series, not copied from the code's output. The strategy enters one long at the close of bar
60 (so the backtest fills it at bar 61's open, price 100) and exits at the close of bar 65
(filled at bar 66's open, price 110), with a stop at 90 that is never touched. With no fees
and no slippage that trade is entry 100, exit 110, 1R exactly.
"""
import json

import pytest

from dashboard import backtest, live_check, review, state

TF = 3_600_000
SIGNAL_BAR = 60 * TF          # 216000000: the bar whose close makes the signal
EXIT_SIG_BAR = 65 * TF        # 234000000
ENTRY_BAR = 61 * TF           # where the backtest fills the entry

BODY = (
    "ts = candles[-1]['ts']\n    "
    "if position == 'flat' and ts == 216000000:\n        "
    "return {'action': 'long', 'stop': 90.0, 'target': None}\n    "
    "if position == 'long' and ts == 234000000:\n        "
    "return {'action': 'flat', 'stop': None, 'target': None}\n    "
    "return {'action': 'hold'}"
)


def _candles():
    opens = []
    for i in range(120):
        if i <= 61:
            opens.append(100.0)
        elif i <= 66:
            opens.append(100.0 + (i - 61) * 2.0)   # 62->102 ... 66->110
        else:
            opens.append(110.0)
    out = []
    for i in range(120):
        o = opens[i]
        c = opens[i + 1] if i + 1 < len(opens) else o
        out.append({"ts": i * TF, "open": o, "high": max(o, c) + 0.5,
                    "low": min(o, c) - 0.5, "close": c, "volume": 1.0})
    return out


@pytest.fixture
def strat(strategy_factory):
    return strategy_factory(name="sample-trend", body=BODY, lookback=50)


@pytest.fixture
def bt_result(strat):
    r = backtest.run(strat, _candles(), fee_bps=0, slippage_bps=0, oos_fraction=0.0, exits={})
    # The hand-made trade the whole suite is pinned to.
    done = [t for t in r["trades"] if t["exit_reason"] != "end"]
    assert len(done) == 1
    t = done[0]
    assert t["side"] == "long"
    assert t["entry_ts"] == ENTRY_BAR
    assert round(t["entry"], 2) == 100.0 and round(t["exit"], 2) == 110.0
    assert round(t["r"], 3) == 1.0
    return r


def _opened(**kw):
    base = {"event": "opened", "connection": "demo-exchange", "strategy": "sample-trend",
            "symbol": "TESTUSDT", "side": "long", "qty": 1.0, "entry": 100.10,
            "expected_price": 100.0, "stop": 90.0, "initial_stop": 90.0,
            "signal": f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long",
            "opened_at": ENTRY_BAR // 1000, "timeframe": "1h", "at": ENTRY_BAR // 1000}
    base.update(kw)
    return base


def _closed(**kw):
    base = {"event": "closed", "connection": "demo-exchange", "strategy": "sample-trend",
            "symbol": "TESTUSDT", "side": "long", "qty": 1.0, "entry": 100.10, "exit": 110.0,
            "pnl": 9.60, "fee": 0.30, "close_reason": "app", "reason": "exit signal",
            "timeframe": "1h", "at": 66 * TF // 1000}
    base.update(kw)
    return base


COSTS = {"fee_bps": 0.0, "slippage_bps": 5.0, "assumed": True, "venue": None}


def _compare(trips, bt, **kw):
    kw.setdefault("since", 0)
    return live_check.compare_pair(
        trips, bt, _candles(), costs=COSTS, strategy="sample-trend", symbol="TESTUSDT",
        connection="demo-exchange", timeframe="1h", **kw)


# --------------------------------------------------------------- pure helpers

def test_parse_signal():
    assert live_check.parse_signal(f"s:TESTUSDT:{SIGNAL_BAR}:enter_long") == (SIGNAL_BAR, "long")
    assert live_check.parse_signal("s:X:123:enter_short") == (123, "short")
    assert live_check.parse_signal("s:X:123:exit") is None
    assert live_check.parse_signal("garbage") is None
    assert live_check.parse_signal(None) is None


def test_worse_bps_signs_long_and_short():
    # Long: a higher fill than the reference is worse for the buyer -> positive.
    assert live_check.worse_bps(100.10, 100.0, "long") == 10.0
    assert live_check.worse_bps(99.90, 100.0, "long") == -10.0
    # Short: a LOWER sell than the reference is worse for the seller -> positive.
    assert live_check.worse_bps(99.0, 100.0, "short") == 100.0
    assert live_check.worse_bps(101.0, 100.0, "short") == -100.0
    assert live_check.worse_bps(100.0, None, "long") is None


def test_live_r_uses_initial_stop_distance():
    # risk = |100.10 - 90| * 1 = 10.10; pnl 9.60 -> 0.9505 -> 0.95
    assert live_check.live_r(100.10, 90.0, 1.0, 9.60) == 0.95
    assert live_check.live_r(100.0, None, 1.0, 9.6) is None    # no stop, no R
    assert live_check.live_r(100.0, 90.0, 1.0, None) is None   # unknown fill, no R


def test_bt_signal_bar_is_the_candle_before_the_fill():
    candles = _candles()
    ts = [c["ts"] for c in candles]
    idx = {t: i for i, t in enumerate(ts)}
    assert live_check.bt_signal_bar(ENTRY_BAR, idx, ts) == SIGNAL_BAR
    assert live_check.bt_signal_bar(ts[0], idx, ts) is None   # first candle has no prior bar


def test_slippage_summary_small_sample_shows_but_does_not_judge():
    s = live_check.slippage_summary([10.0, 12.0, 8.0], assumed_bps=5.0)
    assert s["count"] == 3 and s["enough"] is False
    assert s["differs"] is None
    assert "too few" in s["says"].lower()


def test_slippage_summary_states_difference_only_beyond_noise():
    tight = live_check.slippage_summary([20.0] * 12, assumed_bps=5.0)
    assert tight["enough"] and tight["differs"] is True and tight["above_assumed"] is True
    wide = live_check.slippage_summary([5.0] * 12, assumed_bps=5.0)
    assert wide["differs"] is False


# --------------------------------------------------------------- matched trade

def test_perfect_live_copy_gap_is_slippage_and_fees(bt_result):
    trips = review.build_trips([_opened(), _closed()])
    out = _compare(trips, bt_result)
    assert out["counts"]["matched"] == 1
    assert out["counts"]["misses"] == 0 and out["counts"]["live_only"] == 0
    m = out["matched"][0]
    assert m["signal_bar_ts"] == SIGNAL_BAR and m["side"] == "long"
    # entry 100.10 vs both expected 100 and backtest entry 100 -> +10 bps, worse for the buyer
    assert m["live"]["measured_slip_bps"] == 10.0
    assert m["entry_diff_bps"] == 10.0
    assert m["backtest"]["r"] == 1.0
    assert m["live"]["r"] == 0.95
    assert m["r_gap"] == -0.05      # the whole gap is the 0.10 slippage and the 0.30 fee
    # live "app" (reason "exit signal") and the backtest "signal" are the same exit
    assert m["exit_match"] is True
    assert out["r_gap"]["avg"] == -0.05
    assert out["slippage"]["mean_bps"] == 10.0 and out["slippage"]["assumed_bps"] == 5.0


def test_late_fill_still_matches_by_signal_bar(bt_result):
    # An approval filled many bars after the signal keeps the SAME signal id, so it matches.
    op = _opened(opened_at=90 * TF // 1000, at=90 * TF // 1000)
    out = _compare(review.build_trips([op, _closed(at=95 * TF // 1000)]), bt_result)
    assert out["counts"]["matched"] == 1 and out["counts"]["misses"] == 0


def test_short_side_matches_and_signs(strategy_factory):
    # A short entry at bar 60, exit at bar 65, on a falling series: entry ~100, exit ~90.
    body = (
        "ts = candles[-1]['ts']\n    "
        "if position == 'flat' and ts == 216000000:\n        "
        "return {'action': 'short', 'stop': 110.0, 'target': None}\n    "
        "if position == 'short' and ts == 234000000:\n        "
        "return {'action': 'flat', 'stop': None, 'target': None}\n    "
        "return {'action': 'hold'}"
    )
    s = strategy_factory(name="sample-short", body=body, lookback=50)
    opens = [100.0 if i <= 61 else max(90.0, 100.0 - (i - 61) * 2.0) if i <= 66 else 90.0
             for i in range(120)]
    candles = [{"ts": i * TF, "open": opens[i], "close": opens[min(i + 1, 119)],
                "high": max(opens[i], opens[min(i + 1, 119)]) + 0.5,
                "low": min(opens[i], opens[min(i + 1, 119)]) - 0.5, "volume": 1.0}
               for i in range(120)]
    bt = backtest.run(s, candles, fee_bps=0, slippage_bps=0, oos_fraction=0.0, exits={})
    done = [t for t in bt["trades"] if t["exit_reason"] != "end"]
    assert len(done) == 1 and done[0]["side"] == "short"
    op = _opened(strategy="sample-short", side="short", entry=99.90, expected_price=100.0,
                 stop=110.0, initial_stop=110.0,
                 signal=f"sample-short:TESTUSDT:{SIGNAL_BAR}:enter_short")
    cl = _closed(strategy="sample-short", side="short", entry=99.90, exit=90.0, pnl=9.6)
    out = live_check.compare_pair(review.build_trips([op, cl]), bt, candles, costs=COSTS,
                                  strategy="sample-short", symbol="TESTUSDT",
                                  connection="demo-exchange", timeframe="1h", since=0)
    assert out["counts"]["matched"] == 1
    # Sold at 99.90 against an expected 100.0: a lower sell is worse -> positive bps.
    assert out["matched"][0]["live"]["measured_slip_bps"] == 10.0


def test_different_exit_is_shown(bt_result):
    cl = _closed(close_reason="stop_loss", reason="stop-loss hit at the exchange")
    out = _compare(review.build_trips([_opened(), cl]), bt_result)
    m = out["matched"][0]
    assert m["backtest"]["exit_reason"] == "signal"
    assert m["live"]["exit_reason"] == "stop_loss"
    assert m["exit_match"] is False      # a stop-loss live is not the backtest's signal exit


def test_exit_family_shares_vocabulary():
    assert live_check.exit_family("app") == live_check.exit_family("signal") == "signal"
    assert live_check.exit_family("stop_loss") == live_check.exit_family("stop_gap") == "stop"
    assert live_check.exit_family("take_profit") == live_check.exit_family("target") == "target"


# --------------------------------------------------------------- the groups

def test_missed_trade_with_recorded_reason(bt_result):
    sid = f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long"
    reason_for = live_check._reason_index(
        [{"event": "skipped", "signal": sid, "reason": "you skipped it", "at": ENTRY_BAR // 1000}])
    out = _compare([], bt_result, reason_for=reason_for)
    assert out["counts"]["matched"] == 0 and out["counts"]["misses"] == 1
    assert out["misses"][0]["reason"] == "you skipped it"
    assert out["misses"][0]["signal_bar_ts"] == SIGNAL_BAR


def test_missed_trade_without_reason(bt_result):
    out = _compare([], bt_result, reason_for=lambda sid: None)
    assert out["counts"]["misses"] == 1
    assert out["misses"][0]["reason"] == "no record of why"


def test_extra_live_trade_has_no_backtest(bt_result):
    # A live trade on a signal bar the backtest never traded: live only, not a match or a miss.
    op = _opened(signal=f"sample-trend:TESTUSDT:{20 * TF}:enter_long")
    cl = _closed()
    out = _compare(review.build_trips([op, cl]), bt_result)
    assert out["counts"]["live_only"] == 1
    # the real backtest trade at bar 60 is now a miss (live did not take THAT one)
    assert out["counts"]["misses"] == 1


def test_before_live_is_not_a_miss(bt_result):
    # The live deployment started after the signal bar: the backtest trade is pre-live, not a miss.
    out = _compare([], bt_result, since=(70 * TF) // 1000)
    assert out["counts"]["misses"] == 0 and out["counts"]["before_live"] == 1


def test_while_off_is_not_a_miss(bt_result):
    # The connection was switched off across the signal bar: not a miss.
    off = [((59 * TF) // 1000, (70 * TF) // 1000)]
    out = _compare([], bt_result, since=0, off_intervals=off)
    assert out["counts"]["misses"] == 0 and out["counts"]["while_off"] == 1


def test_open_position_without_signal_is_listed_not_averaged(bt_result):
    opens = [{"symbol": "TESTUSDT", "side": "long", "entry": 100.0, "qty": 1.0,
              "opened_at": ENTRY_BAR // 1000, "connection": "demo-exchange"}]
    out = _compare([], bt_result, open_positions=opens)
    assert out["counts"]["open"] == 1
    assert out["r_gap"]["count"] == 0      # never averaged in
    assert "no signal id" in out["open_positions"][0]["says"]
    assert "still open" in out["says"]


def test_old_rows_without_opened_at_or_initial_stop(bt_result):
    # An opened row from before opened_at / initial_stop existed: pairing falls back to `at`
    # and to `stop`, and R still computes from the stop it carried.
    op = {"event": "opened", "connection": "demo-exchange", "strategy": "sample-trend",
          "symbol": "TESTUSDT", "side": "long", "qty": 1.0, "entry": 100.10,
          "expected_price": 100.0, "stop": 90.0,
          "signal": f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long", "at": ENTRY_BAR // 1000}
    trips = review.build_trips([op, _closed()])
    assert trips[0].initial_stop == 90.0 and trips[0].opened_at == ENTRY_BAR // 1000
    out = _compare(trips, bt_result)
    assert out["matched"][0]["live"]["r"] == 0.95


# --------------------------------------------------------------- orchestration

def _write_conn_and_dep():
    from dashboard import trader
    state.write_json(trader.CONNECTIONS, {"demo-exchange": {"kind": "local", "adapter": "fake"},
                                          "demo-two": {"kind": "local", "adapter": "fake"}})
    state.write_json("deployments.json", [
        {"strategy": "sample-trend", "symbol": "TESTUSDT", "mode": "paper", "venue": None,
         "account": None, "since": 0},
        {"strategy": "sample-trend", "symbol": "TESTUSDT", "mode": "live", "venue": "demo-exchange",
         "account": None, "approval": "ask", "since": 0},
        {"strategy": "sample-trend", "symbol": "TESTUSDT", "mode": "live", "venue": "demo-two",
         "account": None, "approval": "ask", "since": 0},
    ])


def test_report_end_to_end_single_pair(strat):
    _write_conn_and_dep()
    cfg = state.load_config()
    log = [_opened(), _closed()]
    out = live_check.report(cfg, "sample-trend", "TESTUSDT", "demo-exchange",
                            candles_for=lambda a, b, c: _candles(), trade_log=log,
                            deploy_log=[], positions={})
    assert len(out["pairs"]) == 1
    p = out["pairs"][0]
    assert p["connection"] == "demo-exchange"
    assert p["counts"]["matched"] == 1
    assert p["says"] and "taken live" in p["says"]


def test_report_two_connections_are_separate_pairs(strat):
    _write_conn_and_dep()
    cfg = state.load_config()
    log = [_opened(), _closed(),
           _opened(connection="demo-two"), _closed(connection="demo-two")]
    out = live_check.report(cfg, "sample-trend", candles_for=lambda a, b, c: _candles(),
                            trade_log=log, deploy_log=[], positions={})
    conns = sorted(p["connection"] for p in out["pairs"])
    assert conns == ["demo-exchange", "demo-two"]
    assert all(p["counts"]["matched"] == 1 for p in out["pairs"])


def test_report_missing_strategy_folder_is_reported(strat):
    _write_conn_and_dep()
    cfg = state.load_config()
    log = [_opened(strategy="gone-strategy", signal=f"gone-strategy:TESTUSDT:{SIGNAL_BAR}:enter_long"),
           _closed(strategy="gone-strategy")]
    out = live_check.report(cfg, "gone-strategy", candles_for=lambda a, b, c: _candles(),
                            trade_log=log, deploy_log=[], positions={})
    assert len(out["pairs"]) == 1 and "error" in out["pairs"][0]
    assert "no longer exists" in out["pairs"][0]["error"]


def test_report_summary_over_all_pairs_when_no_strategy(strat):
    _write_conn_and_dep()
    cfg = state.load_config()
    out = live_check.report(cfg, candles_for=lambda a, b, c: _candles(),
                            trade_log=[_opened(), _closed()], deploy_log=[], positions={})
    assert out["pairs"] and out["says"]


# ----------------------------------------------- item 1: open position uses its own signal

def test_open_position_matches_a_backtest_closed_trade(bt_result):
    # The live position is still open on the SAME signal bar the backtest closed. It must not
    # read as a missed backtest trade, and it is never averaged in.
    opens = [{"symbol": "TESTUSDT", "side": "long", "entry": 100.0, "qty": 1.0,
              "opened_at": ENTRY_BAR // 1000, "connection": "demo-exchange",
              "signal": f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long"}]
    out = _compare([], bt_result, open_positions=opens)
    assert out["counts"]["open"] == 1 and out["counts"]["misses"] == 0
    assert "already closed it" in out["open_positions"][0]["says"]
    assert out["r_gap"]["count"] == 0


# ----------------------------------------------- item 2: backtest still holds a matched trade

def test_matched_but_backtest_still_holds(bt_result):
    # A live round trip on bar 60 that the sim has NOT closed (exit_reason "end"): matched and
    # flagged, but left out of the R averages.
    bt = {"trades": [{"side": "long", "entry": 100.0, "exit": None, "qty": 1.0, "stop": 90.0,
                      "pnl": 0.0, "r": None, "exit_reason": "end", "entry_ts": ENTRY_BAR,
                      "exit_ts": None}]}
    out = _compare(review.build_trips([_opened(), _closed()]), bt)
    assert out["counts"]["matched"] == 1 and out["counts"]["matched_open"] == 1
    assert out["counts"]["misses"] == 0
    m = out["matched"][0]
    assert m["backtest_open"] is True and m["r_gap"] is None
    assert out["r_gap"]["count"] == 0      # the open sim trade is not in the R gap


# ----------------------------------------------- item 3: live before the candles on hand

def test_live_trade_before_prices_on_hand(bt_result):
    # Candles start at bar 50; a live trade signalled at bar 20 cannot be checked.
    late_candles = _candles()[50:]
    op = _opened(signal=f"sample-trend:TESTUSDT:{20 * TF}:enter_long")
    out = live_check.compare_pair(review.build_trips([op, _closed()]), bt_result, late_candles,
                                  costs=COSTS, strategy="sample-trend", symbol="TESTUSDT",
                                  connection="demo-exchange", timeframe="1h", since=0)
    assert out["counts"]["before_prices"] == 1
    assert out["counts"]["live_only"] == 0 and out["counts"]["matched"] == 0
    assert out["not_misses"]["before_prices"][0]["signal_bar_ts"] == 20 * TF


# ----------------------------------------------- item 4: window at earlier of since / 1st trade

def test_window_begins_at_first_trade_when_since_is_newer(strat):
    _write_conn_and_dep()
    # Move the live deployment's since far after the one live trade (a restart).
    state.write_json("deployments.json", [
        {"strategy": "sample-trend", "symbol": "TESTUSDT", "mode": "live", "venue": "demo-exchange",
         "account": None, "approval": "ask", "since": (95 * TF) // 1000}])
    cfg = state.load_config()
    out = live_check.report(cfg, "sample-trend", "TESTUSDT", "demo-exchange",
                            candles_for=lambda a, b, c: _candles(),
                            trade_log=[_opened(), _closed()], deploy_log=[], positions={})
    p = out["pairs"][0]
    assert p["window_note"] and "restart" in p["window_note"]
    assert p["counts"]["matched"] == 1 and p["counts"]["before_live"] == 0


# ----------------------------------------------- item 5: off read from trade_settings rows

def test_off_intervals_read_trade_settings_rows():
    log = [{"event": "trade_settings", "strategy": "sample-trend", "symbol": "TESTUSDT",
            "connection": "demo-exchange", "mode": "off", "at": (59 * TF) // 1000},
           {"event": "trade_settings", "strategy": "sample-trend", "symbol": "TESTUSDT",
            "connection": "demo-exchange", "mode": "ask", "at": (70 * TF) // 1000}]
    off = live_check._off_intervals([], log, "sample-trend", "TESTUSDT", "demo-exchange")
    assert off == [((59 * TF) // 1000, (70 * TF) // 1000)]


def test_while_off_from_trade_settings_is_not_a_miss(bt_result):
    log = [{"event": "trade_settings", "strategy": "sample-trend", "symbol": "TESTUSDT",
            "connection": "demo-exchange", "mode": "off", "at": (59 * TF) // 1000},
           {"event": "trade_settings", "strategy": "sample-trend", "symbol": "TESTUSDT",
            "connection": "demo-exchange", "mode": "ask", "at": (70 * TF) // 1000}]
    off = live_check._off_intervals([], log, "sample-trend", "TESTUSDT", "demo-exchange")
    out = _compare([], bt_result, since=0, off_intervals=off)
    assert out["counts"]["misses"] == 0 and out["counts"]["while_off"] == 1


# ----------------------------------------------- item 6: reasons list, failed error, kill

def test_rejected_reasons_list_is_read(bt_result):
    sid = f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long"
    reason_for = live_check._reason_index(
        [{"event": "rejected", "signal": sid, "reasons": ["over the daily loss cap"],
          "at": ENTRY_BAR // 1000}])
    out = _compare([], bt_result, reason_for=reason_for)
    assert "over the daily loss cap" in out["misses"][0]["reason"]


def test_failed_error_is_shown_without_raw_json():
    msg = live_check._plain_error('X POST /orders failed (422): {"error":"price too far from mark"}')
    assert msg == "price too far from mark"
    assert "{" not in msg and "422" not in msg


def test_kill_switch_window_marks_misses(bt_result):
    kill = [((59 * TF) // 1000, (70 * TF) // 1000)]
    out = _compare([], bt_result, since=0, kill_intervals=kill)
    assert out["counts"]["misses"] == 1
    assert "kill switch" in out["misses"][0]["reason"]


# ----------------------------------------------- item 7: provisional opens pair in build_trips

def test_provisional_open_pairs_with_its_close():
    sid = f"sample-trend:TESTUSDT:{SIGNAL_BAR}:enter_long"
    log = [_opened(event="open_unknown"), _closed(pnl=None)]
    trips = review.build_trips(log)
    assert len(trips) == 1 and trips[0].signal == sid
    assert trips[0].initial_stop == 90.0


# ----------------------------------------------- item 8: live entered one or two bars late

def test_live_entered_one_candle_late_is_near_not_miss_and_extra(bt_result):
    # Live's signal bar is one candle AFTER the backtest's same-side trade: paired, not split.
    op = _opened(signal=f"sample-trend:TESTUSDT:{61 * TF}:enter_long")
    out = _compare(review.build_trips([op, _closed()]), bt_result)
    assert out["counts"]["near"] == 1
    assert out["counts"]["misses"] == 0 and out["counts"]["live_only"] == 0
    assert "later than" in out["near_late"][0]["says"]
    assert out["near_late"][0]["gap_bars"] == 1


# ----------------------------------------------- item 9: cross-venue entry gap not judged

def test_cross_venue_prices_are_not_judged(bt_result):
    out = _compare(review.build_trips([_opened(), _closed()]), bt_result, prices_from_venue=False)
    assert out["matched"][0]["cross_venue"] is True
    assert "cross-venue" in out["says"]


# ----------------------------------------------- item 10: a live target the replay did not have

def test_live_target_exit_is_noted(bt_result):
    cl = _closed(close_reason="take_profit", reason="target hit")
    out = _compare(review.build_trips([_opened(), cl]), bt_result)
    assert out["matched"][0]["exit_note"] == "live ended on a target the replay did not model"


# ----------------------------------------------- item 11: R gap against what luck explains

def test_r_gap_says_uses_luck_interval_and_one_threshold():
    base = {"strategy": "sample-trend", "symbol": "TESTUSDT", "connection": "demo-exchange",
            "prices_from_venue": True}
    def says(avg, within, enough, count):
        r = dict(base, counts={"matched": count, "matched_open": 0, "live_only": 0, "near": 0,
                               "misses": 0, "open": 0, "before_prices": 0},
                 r_gap={"count": count, "avg": avg, "within_luck": within, "enough": enough})
        return live_check.pair_says(r)
    assert "within what luck explains" in says(-0.30, True, True, 12)
    assert "beyond what luck explains" in says(-0.30, False, True, 12)
    # Below the threshold: no luck claim at all, just "too few to judge".
    small = says(-0.30, None, False, 4)
    assert "too few to judge" in small and "luck" not in small
    assert "matched the backtest result" in says(0.0, True, True, 12)


def test_r_two_decimals_and_zero_shown():
    assert live_check._r2(0.0) == "0.00R"
    assert live_check._r2(0.3) == "0.30R"


def test_miss_summary_folds_reasons():
    misses = [{"reason": "over the daily loss cap"}, {"reason": "over the daily loss cap"}]
    assert "missed" in live_check._miss_summary(misses)
    assert live_check._miss_summary([{"reason": "no record of why"}]).startswith("1 backtest trade missed")


# ======================= second round =======================

# --- small sample makes no luck claim (text, colour and JSON) ---
def test_small_sample_makes_no_luck_claim(bt_result):
    out = _compare(review.build_trips([_opened(), _closed()]), bt_result)   # one matched trade
    assert out["r_gap"]["count"] == 1
    assert out["r_gap"]["within_luck"] is None and out["r_gap"]["enough"] is False
    assert "too few to judge" in out["says"] and "luck" not in out["says"]


# --- overall block over all pairs ---
def test_overall_block_totals(strat):
    _write_conn_and_dep()
    cfg = state.load_config()
    log = [_opened(), _closed(), _opened(connection="demo-two"), _closed(connection="demo-two")]
    out = live_check.report(cfg, candles_for=lambda a, b, c: _candles(), trade_log=log,
                            deploy_log=[], signal_log=[], positions={})
    o = out["overall"]
    assert o["pairs"] == 2 and o["taken"] == 2 and o["total"] == 2 and o["both"] == 2
    assert isinstance(o["mean_live_r"], float) and isinstance(o["mean_backtest_r"], float)
    assert o["within_luck"] is None   # only two trades, too few
    assert "taken live" in o["says"] and out["says"] == o["says"]


# --- tolerant error parser, no brace ever leaks ---
def test_plain_error_tolerates_cut_off_json():
    raw = ('X POST /orders failed (422): {"error":"New orders are stopped now. You can still '
           'close.","code":"entries_stopped","retry":false.')
    msg = live_check._plain_error(raw)
    assert msg == "New orders are stopped now. You can still close."
    assert "{" not in msg and "}" not in msg
    assert live_check._plain_error('{"code":"x",') == "the venue refused the order"


# --- buckets never leak a raw reason, and separate venue from your own limits ---
def test_buckets_categorise_and_never_leak():
    b = live_check._miss_bucket
    assert b("rate-limited this key", "failed") == "the venue's rate limit"
    assert b("The price moved. Try again", "failed") == "the venue refused the order"
    # the desk's own refusals, in the words trader.py really writes
    for own in ("6 positions are already open (your max is 6)",
                "open trades could lose $1.92 at their stops and this one $0.68 more; only $2.95 is left",
                "you lost $3.10 today, over your daily loss cap"):
        assert b(own, "rejected") == "stopped by your limits"
    assert b("ZEPHUSDT already has a position from sample-fade", "rejected") == "the market already had a position"
    assert b("this trade would be $7.01, under demo-exchange's minimum of $7.13", "rejected") == "the trade was too small"
    assert b("the daily loss pause was in force when the signal arrived", "skipped") == "stopped by your limits"
    assert b("no fill within the allowed slippage after 2 attempts", "skipped") == "the order did not fill"
    assert b("you skipped it", "skipped") == "skipped before the order"
    # a raw sentence is never returned as its own bucket name
    assert live_check._miss_bucket("some odd venue text 123") == "another reason"


# --- signals.jsonl answers "no record of why" where it can ---
def test_signal_log_distinguishes_saw_no_signal(bt_result):
    sig = live_check._signal_seen_index(
        [{"strategy": "sample-trend", "symbol": "TESTUSDT", "bar_ts": 10 * TF, "action": "exit"},
         {"strategy": "sample-trend", "symbol": "TESTUSDT", "bar_ts": 100 * TF, "action": "exit"}],
        "sample-trend", "TESTUSDT")
    assert sig(SIGNAL_BAR, "long") is False     # covered window, but no enter signal there
    assert sig(5 * TF, "long") is None          # before the log's first bar
    out = _compare([], bt_result, reason_for=lambda s: None, saw_signal=sig)
    assert out["misses"][0]["reason"] == "live saw no signal there"


def test_signal_log_keeps_no_record_when_signal_was_there(bt_result):
    sig = live_check._signal_seen_index(
        [{"strategy": "sample-trend", "symbol": "TESTUSDT", "bar_ts": SIGNAL_BAR, "action": "enter_long"}],
        "sample-trend", "TESTUSDT")
    assert sig(SIGNAL_BAR, "long") is True
    out = _compare([], bt_result, reason_for=lambda s: None, saw_signal=sig)
    assert out["misses"][0]["reason"] == "no record of why"


# --- cross-venue decided from the trades' connection, not the current entry ---
def test_prices_from_venue_rule():
    assert live_check._prices_from_venue("csv:/tmp/x.csv", "demo-exchange") is True
    assert live_check._prices_from_venue("binance", "demo-exchange") is False
    assert live_check._prices_from_venue("demo-exchange", "demo-exchange") is True
    assert live_check._prices_from_venue(None, "demo-exchange") is True


# --- nothing to compare says why ---
def test_nothing_to_compare_explains_why(bt_result):
    late = _candles()[50:]
    op = _opened(signal=f"sample-trend:TESTUSDT:{20 * TF}:enter_long")
    out = live_check.compare_pair(review.build_trips([op, _closed()]), {"trades": []}, late,
                                  costs=COSTS, strategy="sample-trend", symbol="TESTUSDT",
                                  connection="demo-exchange", timeframe="1h", since=0)
    assert out["counts"]["before_prices"] == 1 and out["counts"]["matched"] == 0
    assert "older than the prices on hand" in out["says"]


# ======================= fees: the same ones on both sides =======================
# By hand, 10 bps a side: in at 100 costs $0.10, out at 110 costs $0.11. The backtest makes
# 10 - 0.21 = $9.79 on a $10 risk = 0.979R. A live copy of that trade must read 0.979R too.

FEES = {"fee_bps": 10.0, "slippage_bps": 0.0, "assumed": False, "venue": "demo-exchange"}


def _fee_pair(strat, closed, opened=None, n=1, costs=FEES):
    bt = backtest.run(strat, _candles(), fee_bps=10, slippage_bps=0, oos_fraction=0.0, exits={})
    log = [_opened(entry=100.0, **(opened or {})), _closed(entry=100.0, exit=110.0, **closed)]
    return live_check.compare_pair(review.build_trips(log) * n, bt, _candles(), costs=costs, strategy="sample-trend",
                                   symbol="TESTUSDT", connection="demo-exchange", timeframe="1h", since=0)


def test_an_engine_computed_close_pays_the_entry_fee_like_the_backtest(strat):
    # The engine took the exit fee off only: 110 - 100 - 0.11 = 9.89.
    m = _fee_pair(strat, dict(pnl=9.89, fee=0.11, pnl_fees="exit"))["matched"][0]
    assert m["backtest"]["r"] == 0.979
    assert m["live"]["r"] == 0.979 and m["r_gap"] == 0.0
    assert m["live"]["pnl"] == 9.89 and m["live"]["fees_off"] == 0.1   # the money stays as recorded


def test_a_close_with_no_fee_known_pays_both(strat):
    # The app's own close: the venue answered with a price and no fee, so none is in the $10.
    m = _fee_pair(strat, dict(pnl=10.0, fee=0.0, pnl_fees="none"))["matched"][0]
    assert m["live"]["r"] == 0.979 and m["live"]["fees_off"] == 0.21
    # an older row says the same when it marks its exit price as an estimate: no fee was ever read
    m = _fee_pair(strat, dict(pnl=10.0, fee=0.0, estimated=True))["matched"][0]
    assert m["live"]["r"] == 0.979


def test_a_result_the_venue_reported_is_left_alone(strat):
    m = _fee_pair(strat, dict(pnl=9.79, fee=0.21, pnl_fees="all"))["matched"][0]
    assert m["live"]["r"] == 0.979 and m["live"]["fees_off"] == 0.0


def test_a_recorded_entry_fee_wins_over_the_configured_rate(strat):
    # $0.30 really paid on the way in: 9.89 - 0.30 = 9.59 -> 0.959R, 0.02R behind the backtest.
    m = _fee_pair(strat, dict(pnl=9.89, fee=0.11, pnl_fees="exit"), opened=dict(entry_fee=0.30))["matched"][0]
    assert m["live"]["r"] == 0.959 and m["r_gap"] == -0.02


def test_an_older_close_that_does_not_say_is_said_not_guessed(strat):
    # Nothing on the row tells whose result it is. It is shown as recorded and the doubt is stated:
    # 0.989R as recorded, 0.979R if the entry fee is missing.
    out = _fee_pair(strat, dict(pnl=9.89, fee=0.11))
    m, rg = out["matched"][0], out["r_gap"]
    assert m["live"]["r"] == 0.989 and m["live"]["fees_off"] is None and m["live"]["r_if_fees_missing"] == 0.979
    assert rg["fees_unknown"] == 1 and rg["avg"] == 0.01 and rg["avg_if_fees_missing"] == 0.0
    assert "1 of these does not record whether all fees are in its result" in out["says"]


def test_no_match_is_claimed_when_the_missing_fee_would_change_the_answer(strat):
    # Twelve closes at $9.79 with an exit fee and no word on the entry fee: dead level with the
    # backtest as recorded, 0.01R behind every single time if the entry fee is missing.
    out = _fee_pair(strat, dict(pnl=9.79, fee=0.11), n=12)
    rg = out["r_gap"]
    assert rg["count"] == 12 and rg["avg"] == 0.0 and rg["avg_if_fees_missing"] == -0.01
    assert rg["within_luck"] is None and rg["fees_decide"] is True
    assert "Live matched" not in out["says"] and "cannot be judged" in out["says"]
    # the same twelve, known to be the venue's own result, do match
    out = _fee_pair(strat, dict(pnl=9.79, fee=0.21, pnl_fees="all"), n=12)
    assert out["r_gap"]["within_luck"] is True and out["r_gap"]["fees_decide"] is False
    assert "Live matched the backtest result" in out["says"]


def test_overall_carries_the_same_doubt(strat):
    p = _fee_pair(strat, dict(pnl=9.79, fee=0.11), n=12)
    o = live_check._overall([p])
    assert o["fees_unknown"] == 12 and o["within_luck"] is None and o["fees_decide"] is True
    assert "no difference beyond luck" not in o["says"] and "do not record whether all fees" in o["says"]


def test_the_replay_runs_the_version_that_trades(strat):
    """A live row runs its locked copy. An edit to the files since must not become the backtest
    that live is judged against."""
    from dashboard import versions
    _write_conn_and_dep()
    rows = state.read_json("deployments.json", [])
    fp = versions.save(strat)
    state.write_json("deployments.json", [{**r, "fingerprint": fp} for r in rows])
    sig = strat.path / "signal.py"
    sig.write_text(sig.read_text().replace("216000000", "324000000"))   # now it enters 30 bars later
    out = live_check.report(state.load_config(), "sample-trend", "TESTUSDT", "demo-exchange",
                            candles_for=lambda a, b, c: _candles(), trade_log=[_opened(), _closed()],
                            deploy_log=[], positions={})
    assert out["pairs"][0]["counts"]["matched"] == 1 and out["pairs"][0]["counts"]["live_only"] == 0
