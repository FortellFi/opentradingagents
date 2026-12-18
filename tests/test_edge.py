"""Exact-number tests for the report-only edge checks in dashboard/edge.py.

Each metric is checked on a hand-computed synthetic input; the bootstrap is checked for
determinism under its fixed seed rather than for a hand value (2000 reshuffles).
"""
from dashboard import backtest, edge


def _trade(pnl, entry=100.0, qty=1.0):
    return {"pnl": pnl, "entry": entry, "qty": qty, "entry_ts": 0, "exit_ts": 1,
            "side": "long", "r": 0.0, "exit_reason": "signal"}


# ---------------------------------------------------------------- break-even win rate

def test_break_even_no_costs():
    # notional 100 each: returns +0.10, +0.10, -0.05, -0.05
    trades = [_trade(10), _trade(10), _trade(-5), _trade(-5)]
    be = edge.break_even(trades, fee_bps=0, slippage_bps=0)
    assert be["avg_win"] == 0.1
    assert be["avg_loss"] == 0.05
    assert be["round_trip_cost"] == 0.0
    # p_be = (L + c) / (W + L) = 0.05 / 0.15
    assert be["win_rate_needed"] == 0.3333
    assert be["win_rate_actual"] == 0.5
    assert be["margin"] == 0.1667


def test_break_even_with_costs_moves_w_and_l_but_not_the_ratio():
    trades = [_trade(10), _trade(10), _trade(-5), _trade(-5)]
    be = edge.break_even(trades, fee_bps=10, slippage_bps=0)  # c = 2*10/10000 = 0.002
    assert be["round_trip_cost"] == 0.002
    assert be["avg_win"] == 0.102     # net win 0.10 plus the cost it paid
    assert be["avg_loss"] == 0.048    # net loss magnitude 0.05 less the cost
    # (0.048 + 0.002) / (0.102 + 0.048) = 0.05 / 0.15
    assert be["win_rate_needed"] == 0.3333


def test_break_even_all_losses_needs_everything():
    be = edge.break_even([_trade(-5), _trade(-5)], fee_bps=0, slippage_bps=0)
    assert be["win_rate_needed"] == 1.0
    assert be["win_rate_actual"] == 0.0


def test_break_even_none_without_trades():
    assert edge.break_even([], fee_bps=0, slippage_bps=0) is None


# ---------------------------------------------------------------- buy-and-hold baseline

def _candle(ts, o, c):
    return {"ts": ts, "open": o, "high": max(o, c) + 1, "low": min(o, c) - 1,
            "close": c, "volume": 1.0}


def test_buy_and_hold_fixture_series():
    candles = [_candle(0, 100, 110), _candle(1, 110, 120), _candle(2, 120, 90)]
    bh = edge.buy_and_hold(candles, fee_bps=0, slippage_bps=0, start=10_000.0,
                           strategy_return_pct=5.0, strategy_max_drawdown_pct=2.0)
    # qty 100: marked 11000, 12000, then sold for 9000. Down 10%, worst drop 25%.
    assert bh["return_pct"] == -10.0
    assert bh["max_drawdown_pct"] == 25.0
    assert bh["edge_pct"] == 15.0   # raw gap: 5.0 strategy minus -10.0 baseline


def test_buy_and_hold_risk_adjusted():
    candles = [_candle(0, 100, 110), _candle(1, 110, 120), _candle(2, 120, 90)]
    bh = edge.buy_and_hold(candles, fee_bps=0, slippage_bps=0, start=10_000.0,
                           strategy_return_pct=5.0, strategy_max_drawdown_pct=2.0)
    # return per unit of worst drop: strategy 5/2 = 2.5, baseline -10/25 = -0.4
    assert bh["return_per_drawdown"] == 2.5
    assert bh["baseline_return_per_drawdown"] == -0.4
    # baseline rescaled to the strategy's 2% drop: -10 * 2/25 = -0.8
    assert bh["baseline_scaled_return_pct"] == -0.8
    assert bh["risk_adjusted_edge_pct"] == 5.8   # 5.0 minus -0.8


def test_buy_and_hold_none_with_one_bar():
    assert edge.buy_and_hold([_candle(0, 100, 110)], 0, 0, 10_000.0, 0.0, 0.0) is None


# ---------------------------------------------------------------- bad-luck range

def test_bad_luck_is_deterministic_under_the_seed():
    trades = [_trade(p) for p in (12, -5, 8, -6, 20, -4, -7, 15)]
    a = edge.bad_luck(trades, start=10_000.0, runs=500)
    b = edge.bad_luck(trades, start=10_000.0, runs=500)
    assert a == b
    assert a["runs"] == 500 and a["seed"] == edge.BOOTSTRAP_SEED
    # a different seed should give a different range (overwhelmingly likely)
    c = edge.bad_luck(trades, start=10_000.0, runs=500, seed=edge.BOOTSTRAP_SEED + 1)
    assert c != a


def test_bad_luck_ranges_are_ordered_and_bounded():
    trades = [_trade(p) for p in (12, -5, 8, -6, 20, -4, -7, 15)]
    bl = edge.bad_luck(trades, start=10_000.0, runs=500)
    # the 1-in-20 worst drop is at least the typical one; the 1-in-20 worst return is at most
    # the typical one
    assert bl["worst_max_drawdown_pct"] >= bl["median_max_drawdown_pct"]
    assert bl["worst_return_pct"] <= bl["median_return_pct"]
    assert 0.0 <= bl["share_losing"] <= 1.0


def test_bad_luck_none_with_one_trade():
    assert edge.bad_luck([_trade(10)], start=10_000.0) is None


# ---------------------------------------------------------------- wired into the backtest

def test_backtest_result_carries_the_edge_checks(strategy_factory, candles):
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', "
            "'stop': p * 0.9} if position == 'flat' else {'action': 'hold'}")
    s = strategy_factory(body=body)
    res = backtest.run(s, candles, fee_bps=10, slippage_bps=5)
    assert "break_even" in res and "buy_and_hold" in res and "bad_luck" in res
    # the baseline carries its own out-of-sample slice
    if res["buy_and_hold"] is not None:
        assert "out_of_sample" in res["buy_and_hold"]
