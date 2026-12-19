"""Funding as a backtest cost. Flat candles, so price pnl is zero and funding is the only
thing that moves a trade's pnl. No network."""
import pytest

from dashboard import backtest

HOUR = 3_600_000


def flat(n=120, tf_ms=HOUR):
    return [{"ts": i * tf_ms, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0,
             "volume": 1.0} for i in range(n)]


def round_trip(strategy_factory, side, hold_hours, start_bar=60):
    """Signal at bar `start_bar` (fills at the next open), flat `hold_hours` bars later."""
    stop = "90.0" if side == "long" else "110.0"
    body = (f"t = candles[-1]['ts']\n    "
            f"if t == {start_bar * HOUR}: return {{'action': '{side}', 'stop': {stop}}}\n    "
            f"if t == {(start_bar + hold_hours) * HOUR}: return {{'action': 'flat'}}\n    "
            f"return {{'action': 'hold'}}")
    return strategy_factory(body=body)


def test_long_holding_eight_hours_pays_ten_bps_of_notional(strategy_factory):
    s = round_trip(strategy_factory, "long", 8)
    res = backtest.run(s, flat(), funding_bps=10)
    (t,) = res["trades"]
    notional = t["qty"] * t["entry"]
    assert t["funding_usd"] == pytest.approx(notional * 0.001)
    assert t["pnl"] == pytest.approx(-notional * 0.001)
    assert res["funding_usd"] == pytest.approx(t["funding_usd"], abs=0.01)
    assert res["costs"]["funding_bps"] == 10


def test_short_receives_funding(strategy_factory):
    s = round_trip(strategy_factory, "short", 8)
    (t,) = backtest.run(s, flat(), funding_bps=10)["trades"]
    notional = t["qty"] * t["entry"]
    assert t["funding_usd"] == pytest.approx(-notional * 0.001)
    assert t["pnl"] == pytest.approx(notional * 0.001)


def test_negative_rate_mirrors(strategy_factory):
    s = round_trip(strategy_factory, "long", 8)
    (t,) = backtest.run(s, flat(), funding_bps=-10)["trades"]
    assert t["pnl"] > 0


def test_zero_default_changes_nothing(strategy_factory):
    s = round_trip(strategy_factory, "long", 8)
    plain = backtest.run(s, flat())
    zero = backtest.run(s, flat(), funding_bps=0)
    assert plain["trades"] == zero["trades"]
    assert plain["all"] == zero["all"]
    assert plain["funding_usd"] == 0
    assert plain["trades"][0]["funding_usd"] == 0


def test_pro_rated_over_many_bars(strategy_factory):
    # 24 one-hour bars is three 8h periods: 30 bps of notional
    s = round_trip(strategy_factory, "long", 24)
    (t,) = backtest.run(s, flat(), funding_bps=10)["trades"]
    assert t["funding_usd"] == pytest.approx(t["qty"] * t["entry"] * 0.003)


def test_bar_duration_scales_the_charge(strategy_factory):
    # a 4h bar is half an 8h period: 2 bars held at 10 bps is 10 bps; the equity falls the same
    s = strategy_factory(body=(
        f"t = candles[-1]['ts']\n    "
        f"if t == {60 * 4 * HOUR}: return {{'action': 'long', 'stop': 90.0}}\n    "
        f"if t == {62 * 4 * HOUR}: return {{'action': 'flat'}}\n    return {{'action': 'hold'}}"
    ).replace("timeframe: 1h", "timeframe: 4h"))
    s.timeframe = "4h"
    res = backtest.run(s, flat(tf_ms=4 * HOUR), funding_bps=10)
    (t,) = res["trades"]
    assert t["funding_usd"] == pytest.approx(t["qty"] * t["entry"] * 0.001)
    assert res["all"]["final_equity"] == pytest.approx(10_000 - t["funding_usd"], abs=0.01)


def test_intrabar_stop_pays_the_bar_it_closed_in(strategy_factory):
    s = round_trip(strategy_factory, "long", 40)
    bars = flat()
    bars[64].update(low=80.0)   # stop at 90 hit during bar 64; entry fills at bar 61's open
    (t,) = backtest.run(s, bars, funding_bps=10)["trades"]
    assert t["exit_reason"] == "stop"
    assert t["funding_usd"] == pytest.approx(t["qty"] * t["entry"] * 0.001 * 4 / 8)


def test_note_only_when_funding_matters():
    base = {"all": {"return_pct": 10.0}}
    assert backtest.funding_note({**base, "funding_usd": 0.0}) is None
    assert backtest.funding_note({**base, "funding_usd": 50.0}) is None      # 0.5% of a 10% return
    assert "cost" in backtest.funding_note({**base, "funding_usd": 200.0})
    assert "added" in backtest.funding_note({**base, "funding_usd": -200.0})
