"""Deflated Sharpe Ratio: the pure math, and how the backtester reports it.

The worked numbers checked here come from the standard normal distribution and from
Bailey and Lopez de Prado, "The Deflated Sharpe Ratio" (2014); each assertion names the
constant it leans on.
"""
import math

import pytest

from dashboard import backtest, deflated


# ----------------------------------------------------------------- normal CDF and inverse

def test_norm_cdf_known_points():
    # Standard normal table values.
    assert deflated.norm_cdf(0.0) == pytest.approx(0.5, abs=1e-12)
    assert deflated.norm_cdf(1.959963985) == pytest.approx(0.975, abs=1e-6)
    assert deflated.norm_cdf(-1.959963985) == pytest.approx(0.025, abs=1e-6)


def test_norm_ppf_known_points_and_roundtrip():
    # Phi^-1(0.975) = 1.959964, Phi^-1(0.95) = 1.644854 (standard normal quantiles).
    assert deflated.norm_ppf(0.975) == pytest.approx(1.959963985, abs=1e-5)
    assert deflated.norm_ppf(0.95) == pytest.approx(1.6448536270, abs=1e-5)
    for p in (0.01, 0.2, 0.5, 0.8, 0.999):
        assert deflated.norm_cdf(deflated.norm_ppf(p)) == pytest.approx(p, abs=1e-9)


# ----------------------------------------------------------------- expected maximum Sharpe

def test_expected_max_sharpe_two_trials():
    """For N=2 and unit variance the expected max Sharpe is
    gamma * Phi^-1(1 - 1/(2e)), since Phi^-1(1 - 1/2) = 0.

    1/(2e) = 0.18394, so Phi^-1(0.81606) = 0.9004 (because Phi(0.90) = 0.8159), and with the
    Euler-Mascheroni constant gamma = 0.5772156649 this is 0.5772 * 0.9004 = 0.5197.
    """
    assert deflated.expected_max_sharpe(2, 1.0) == pytest.approx(0.5197, abs=2e-3)


def test_expected_max_sharpe_grows_with_trials():
    vals = [deflated.expected_max_sharpe(n, 1.0) for n in (2, 10, 100, 1000)]
    assert vals == sorted(vals)
    assert deflated.expected_max_sharpe(1, 1.0) == 0.0  # nothing to correct for one trial


# ----------------------------------------------------------------- PSR / DSR

def test_dsr_reduces_to_normal_cdf_worked_value():
    """With skewness 0 and kurtosis 1 the higher-moment term (g4 - 1)/4 * SR^2 vanishes, so
    the DSR against a single trial is exactly Phi(SR * sqrt(T - 1)).

    Choosing SR = 1.644854 per bar and T = 101 gives SR * sqrt(100) = 1.644854, and
    Phi(1.644854) = 0.95 (the one-sided 95% point of the standard normal).
    """
    dsr = deflated.deflated_sharpe_ratio(
        sharpe=0.16448536270, n_obs=101, skew=0.0, kurtosis=1.0, n_trials=1, variance=1.0)
    assert dsr == pytest.approx(0.95, abs=1e-6)


def test_trials_one_is_psr_against_zero():
    """One trial means no selection to deflate, so the DSR equals the PSR against zero."""
    sr, n_obs, skew, kurt = 0.08, 300, -0.2, 3.5
    dsr = deflated.deflated_sharpe_ratio(sr, n_obs, skew, kurt, n_trials=1, variance=0.4)
    psr = deflated.probabilistic_sharpe_ratio(sr, 0.0, n_obs, skew, kurt)
    assert dsr == pytest.approx(psr, abs=1e-12)


def test_more_trials_lowers_the_dsr():
    sr, n_obs, skew, kurt = 0.1, 500, 0.0, 3.0
    one = deflated.deflated_sharpe_ratio(sr, n_obs, skew, kurt, n_trials=1, variance=0.3)
    many = deflated.deflated_sharpe_ratio(sr, n_obs, skew, kurt, n_trials=18, variance=0.3)
    assert many < one


def test_from_returns_fallback_variance_named():
    returns = [0.01, -0.005, 0.012, 0.003, -0.008, 0.006, 0.0, 0.009, -0.002, 0.004]
    out = deflated.from_returns(returns, n_trials=5)
    assert out["variance_source"].startswith("fallback")
    assert out["variance"] == pytest.approx(1.0 / (len(returns) - 1))
    assert 0.0 <= out["deflated_sharpe"] <= 1.0


# ----------------------------------------------------------------- backtester wiring

_TRADING_BODY = ("p = candles[-1]['close']\n    "
                 "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', "
                 "'stop': p * 0.9}")

# Keys backtest.run returned before this PR. Features that landed on main while this branch
# was open add their own (the report-only edge checks from #80, funding from #94); they are
# listed here so this test stays about what THIS PR adds, not about everything that exists.
_OLD_KEYS = {"strategy", "version", "params", "timeframe", "bars", "warmup_bars", "from_ts",
             "to_ts", "costs", "exits", "skipped_entries", "all", "out_of_sample", "trades",
             "equity_curve",
             "break_even", "buy_and_hold", "bad_luck", "funding_usd", "walk_forward"}


def test_defaults_add_only_new_keys(strategy_factory, candles):
    s = strategy_factory(body=_TRADING_BODY)
    res = backtest.run(s, candles)
    # bars_per_year: the rate the Sharpe was annualised with, read from the bar times;
    # cost_usd: what fee, slippage and funding each took, in dollars (funding.py)
    assert set(res) - _OLD_KEYS == {"deflated_sharpe", "trials", "deflated", "bars_per_year", "cost_usd"}
    assert res["trials"] == 1
    assert 0.0 <= res["deflated_sharpe"] <= 1.0
    assert res["all"]["deflated_sharpe"] == res["deflated_sharpe"]
    assert "holdout" not in res


def test_holdout_zero_matches_no_holdout(strategy_factory, candles):
    s = strategy_factory(body=_TRADING_BODY)
    a = backtest.run(s, candles)
    b = backtest.run(s, candles, holdout_fraction=0.0)
    assert a["all"] == b["all"] and a["deflated_sharpe"] == b["deflated_sharpe"]


def test_holdout_carve_has_no_overlap_or_lookahead(strategy_factory, candles):
    s = strategy_factory(body=_TRADING_BODY)
    n = len(candles)
    cut = n - int(n * 0.2)
    res = backtest.run(s, candles, holdout_fraction=20.0 / 100.0)
    # the carved tail starts exactly at the cut and strictly after the main run ends
    assert res["holdout"]["from_ts"] == candles[cut]["ts"]
    assert res["to_ts"] < res["holdout"]["from_ts"]
    assert res["bars"] == cut
    assert res["holdout"]["bars"] == n - cut
    # the main run is identical to a plain run on the pre-holdout bars: it never saw the tail
    plain = backtest.run(s, candles[:cut])
    assert res["all"] == plain["all"]


def test_deflated_rule_is_opt_in():
    rules = {"sharpe_min": 1.0, "max_drawdown_pct": 15.0, "trades_min": 0,
             "profit_factor_min": 1.2, "deflated_sharpe_min": None}
    metrics = {"sharpe": 2.0, "max_drawdown_pct": 1.0, "trades": 100,
               "profit_factor": 2.0, "deflated_sharpe": 0.4}
    # unset: a low deflated Sharpe never fails the run
    assert backtest.verdict(metrics, rules)["verdict"] == "pass"
    # set: it now gates
    v = backtest.verdict(metrics, {**rules, "deflated_sharpe_min": 0.9})
    assert v["verdict"] == "fail" and "deflated_sharpe_min" in v["missed"]


def test_holdout_tail_trades_only_in_the_tail(strategy_factory, candles):
    """The carved tail, run on its own, enters no trade before the holdout starts."""
    s = strategy_factory(body=_TRADING_BODY)
    n = len(candles)
    cut = n - int(n * 0.2)
    tail = backtest.run(s, candles, oos_fraction=0.0, trade_from_ts=candles[cut]["ts"])
    assert tail["trades"], "expected some trades in the tail for this to be meaningful"
    assert all(t["entry_ts"] >= candles[cut]["ts"] for t in tail["trades"])
