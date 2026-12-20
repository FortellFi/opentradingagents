"""Offline tests for the uncertainty maths in dashboard/stats.py.

No data source, no engine: just the pure functions and the exact numbers they must produce,
so a change to the formula is caught here rather than on a page.
"""
import math

import pytest

from dashboard import stats


# --------------------------------------------------------------- Wilson interval

def test_wilson_matches_the_worked_example():
    """15 wins in 32 trades is the brief's own example: 47% with a 30 to 64% range."""
    lo, hi = stats.wilson_interval(15, 32)
    assert lo == pytest.approx(0.3086912990168234)
    assert hi == pytest.approx(0.6355076206742618)
    assert stats.win_rate_phrase(15, 32) == "47% (range 30 to 64% after 32 trades)"


def test_wilson_no_trades_has_no_interval():
    assert stats.wilson_interval(0, 0) is None
    assert stats.win_rate_phrase(0, 0) is None


def test_wilson_zero_wins_pins_the_floor_at_zero():
    """No win at all: the lower bound is exactly 0, the interval one-sided up. The textbook
    normal interval would go negative here; Wilson does not."""
    lo, hi = stats.wilson_interval(0, 10)
    assert lo == 0.0
    assert hi == pytest.approx(0.2775401687666166)


def test_wilson_all_wins_pins_the_ceiling_at_one():
    lo, hi = stats.wilson_interval(10, 10)
    assert lo == pytest.approx(0.7224598312333834)
    assert hi == 1.0


def test_wilson_is_symmetric_about_a_half():
    lo, hi = stats.wilson_interval(5, 10)
    assert lo + hi == pytest.approx(1.0)


def test_phrase_widens_the_range_outward():
    """The printed bounds floor the low and ceil the high, so they never claim a tighter
    range than the interval found. Raw interval here is 23.66% to 76.34%, printed 23 to 77."""
    assert stats.win_rate_phrase(5, 10) == "50% (range 23 to 77% after 10 trades)"
    assert stats.win_rate_phrase(1, 1) == "100% (range 20 to 100% after 1 trade)"


# --------------------------------------------------------------- mean of the P&L

def test_mean_interval_needs_two_points():
    assert stats.mean_interval([]) is None
    assert stats.mean_interval([4.2]) is None


def test_mean_interval_normal_approximation():
    lo, hi = stats.mean_interval([1.0, -1.0, 2.0, -0.5])
    assert lo == pytest.approx(-0.974354784085095)
    assert hi == pytest.approx(1.724354784085095)


def test_distinguishable_from_zero():
    # straddles zero -> not distinguishable
    assert stats.distinguishable_from_zero([1.0, -1.0, 2.0, -0.5]) is False
    # all clearly positive -> distinguishable
    assert stats.distinguishable_from_zero([5.0, 6.0, 7.0, 8.0]) is True
    # too few to say
    assert stats.distinguishable_from_zero([3.0]) is None


# --------------------------------------------------------------- vs the backtest

def test_binomial_range_around_the_backtest_rate():
    lo, hi = stats.binomial_range(0.55, 32)
    assert lo == pytest.approx(0.37762722082648903)
    assert hi == pytest.approx(0.7223727791735111)
    assert stats.binomial_range(0.5, 0) is None


def test_inside_the_backtest_range_is_not_called_worse():
    """15/32 = 47% against a 55% backtest: inside the luck range for 32 trades, so 'within',
    not 'worse'. This is the whole point: a gap that small over 32 trades is not evidence."""
    c = stats.compare_to_backtest(15, 32, 0.55)
    assert c["verdict"] == "within"
    assert c["inside"] is True


def test_below_the_range_is_worse_beyond_luck():
    c = stats.compare_to_backtest(10, 32, 0.55)   # observed 31.25%, below the 37.76% floor
    assert c["verdict"] == "worse"
    assert c["inside"] is False


def test_above_the_range_is_better():
    c = stats.compare_to_backtest(28, 32, 0.55)   # observed 87.5%, above the 72.24% ceiling
    assert c["verdict"] == "better"


def test_compare_needs_trades_and_a_backtest_rate():
    assert stats.compare_to_backtest(0, 0, 0.55) is None
    assert stats.compare_to_backtest(15, 32, None) is None


# --------------------------------------------------------------- trades needed

def test_trades_needed_formula():
    """n ~= (1.64 + 0.84)^2 * p(1-p) / d^2, rounded up. For p=0.55, d=0.10 that is
    6.1504 * 0.2475 / 0.01 = 152.22 -> 153."""
    assert stats.trades_needed(0.55, 0.10) == 153
    # a wider gap is cheaper to detect
    assert stats.trades_needed(0.55, 0.20) == 39
    assert stats.trades_needed(0.55, 0.20) == math.ceil((1.64 + 0.84) ** 2 * 0.55 * 0.45 / 0.04)


def test_trades_needed_undefined_for_no_gap():
    assert stats.trades_needed(0.5, 0.0) is None
    assert stats.trades_needed(0.5, -0.1) is None


# --------------------------------------------------------------- the bundle

def test_trade_uncertainty_bundle():
    out = stats.trade_uncertainty([{"pnl": 1.0}, {"pnl": -2.0}, {"pnl": 3.0}])
    assert out["wins"] == 2
    assert out["win_rate_says"] == "67% (range 20 to 94% after 3 trades)"
    assert out["avg_pnl"] == pytest.approx(0.6667, abs=1e-4)
    assert out["avg_pnl_distinct"] is False


def test_backtest_metrics_carry_the_uncertainty():
    """Wiring check: the engine's own trade metrics must now carry the range beside the point
    estimate, so every backtest, paper track and out-of-sample block shows it. This fails if
    _trade_metrics is not wired to stats.trade_uncertainty."""
    from dashboard import backtest
    trades = [{"pnl": 1.0, "r": 0.5}, {"pnl": -2.0, "r": -1.0}, {"pnl": 3.0, "r": 1.5}]
    m = backtest._trade_metrics(trades, 10000.0)
    assert m["wins"] == 2
    assert m["win_rate_says"] == "67% (range 20 to 94% after 3 trades)"
    assert m["win_rate_ci"] is not None
    assert m["avg_pnl_distinct"] is False


def test_trade_uncertainty_empty():
    out = stats.trade_uncertainty([])
    assert out["wins"] == 0
    assert out["win_rate_says"] is None
    assert out["avg_pnl"] is None
    assert out["avg_pnl_ci"] is None
    assert out["avg_pnl_distinct"] is None
