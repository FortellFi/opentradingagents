"""Edge cases of the backtester's fill rules, each against a hand-built series."""
from types import SimpleNamespace

import pytest

from dashboard import backtest, trader

H = 3_600_000
FLAT = (100, 100.5, 99.5, 100)
SIDES = ("long", "short")


def bars(rows, t0=1_700_000_000_000, step=H):
    return [{"ts": t0 + i * step, "open": o, "high": h, "low": l, "close": c, "volume": 1}
            for i, (o, h, l, c) in enumerate(rows)]


def mirror(rows):
    """The same series upside down around 100, so a short sees what a long saw."""
    return [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in rows]


def for_side(side, rows):
    return bars(rows if side == "long" else mirror(rows))


def at(side, price):
    """A price given for a long, mirrored for a short."""
    return price if side == "long" or price is None else 200 - price


class Script:
    """Plays a fixed plan, {bar ts: signal}; holds otherwise."""

    def __init__(self, plan, lev=100.0, pct=1.0):
        self.plan, self.name, self.version, self.params = plan, "sample-trend", "0", {}
        self.timeframe, self.lookback, self.is_universe = "1h", 50, False
        self.exits = None
        self.risk = {"risk_per_trade_pct": pct, "max_leverage": lev, "allow_short": True}

    def generate(self, w, position="flat", params=None):
        return self.plan.get(w[-1]["ts"]) or {"action": "hold", "stop": None, "target": None, "reason": ""}


def enter(side, ts, stop, target=None):
    return {ts: {"action": side, "stop": at(side, stop), "target": at(side, target), "reason": ""}}


# ---------------------------------------------------------------- a gap past the target

@pytest.mark.parametrize("side", SIDES)
def test_a_gap_past_the_target_fills_at_the_open(side):
    """Venues hold a target as a trigger order, which fires on the first price beyond it: on
    a gap that is the open (110), not the target (102), a price that never traded."""
    c = for_side(side, [FLAT] * 61 + [(110, 111, 109, 110)] + [(110, 110.5, 109.5, 110)] * 5)
    s = Script(enter(side, c[59]["ts"], 95.0, target=102.0))
    t = backtest.run(s, c, oos_fraction=0.0)["trades"][0]
    assert (t["exit_reason"], t["exit"], t["exit_ts"]) == ("target", at(side, 110.0), c[61]["ts"])
    assert t["r"] == pytest.approx(2.0)


@pytest.mark.parametrize("side", SIDES)
def test_a_gap_short_of_the_target_still_fills_at_the_target(side):
    c = for_side(side, [FLAT] * 61 + [(101, 103, 100.8, 102.5)] + [FLAT] * 5)
    s = Script(enter(side, c[59]["ts"], 95.0, target=102.0))
    t = backtest.run(s, c, oos_fraction=0.0)["trades"][0]
    assert t["exit_reason"] == "target" and t["exit"] == at(side, 102.0)


@pytest.mark.parametrize("side", SIDES)
def test_a_gap_past_the_target_pays_slippage_and_no_funding_for_the_bar_it_left_at_its_open(side):
    c = for_side(side, [FLAT] * 61 + [(110, 111, 109, 110)] + [(110, 110.5, 109.5, 110)] * 5)
    s = Script(enter(side, c[59]["ts"], 95.0, target=102.0))
    t = backtest.run(s, c, oos_fraction=0.0, slippage_bps=10, funding_bps=8)["trades"][0]
    d = 1 if side == "long" else -1
    assert t["exit"] == pytest.approx(at(side, 110.0) * (1 - d * 0.001))
    assert t["funding_usd"] == pytest.approx(d * t["qty"] * t["entry"] * 8 / 10_000 / 8)   # one bar held


# ---------------------------------------------------------------- a target behind the entry

@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("target", [95.0, 100.0])
def test_a_target_already_reached_at_the_entry_is_skipped(side, target):
    """Such a trade used to "fill" at its target, a price the bar never traded (low 99.5, target
    95), or close in the bar it opened in. Live refuses it, and so does the backtest."""
    c = for_side(side, [FLAT] * 65)
    r = backtest.run(Script(enter(side, c[55]["ts"], 90.0, target=target)), c, oos_fraction=0.0)
    assert r["trades"] == [] and r["skipped_entries"] == 1


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("target", [95.0, 99.99, 100.0, 100.05, 100.2, 105.0, None])
def test_the_backtest_skips_exactly_the_targets_live_refuses(side, target):
    """Live compares the target with the price it reads before it sends the order, not with the
    fill after slippage. With 10 bps of slippage the fill is 100.1: a target at 100.05 is still
    ahead of the price, so live enters, and the small loss that follows must be in the result."""
    c = for_side(side, [FLAT] * 65)
    r = backtest.run(Script(enter(side, c[55]["ts"], 90.0, target=target)), c, oos_fraction=0.0,
                     slippage_bps=10)
    live = trader.Trader._setup_invalid(
        SimpleNamespace(cfg={"execution": {}}),
        {"action": f"enter_{side}", "ref_price": 100.0, "stop": at(side, 90.0), "target": at(side, target)}, 100.0)
    assert r["skipped_entries"] == (1 if live else 0)
    assert len(r["trades"]) == (0 if live else 1)
    if target == 100.05:
        assert r["trades"][0]["exit_reason"] == "target" and r["trades"][0]["pnl"] < 0


def test_a_flip_whose_target_is_behind_closes_the_old_trade_and_opens_nothing():
    c = bars([FLAT] * 65)
    s = Script({**enter("long", c[52]["ts"], 90.0),
                c[55]["ts"]: {"action": "short", "stop": 110.0, "target": 105.0, "reason": ""}})
    r = backtest.run(s, c, oos_fraction=0.0)
    assert [(t["side"], t["exit_reason"]) for t in r["trades"]] == [("long", "signal")]
    assert r["skipped_entries"] == 1


# ---------------------------------------------------------------- the first traded bar counts

@pytest.mark.parametrize("side", SIDES)
def test_the_first_traded_bar_counts_in_drawdown_and_sharpe(side):
    """Filled at the open of the first traded bar from the signal before it, the trade loses
    20% on that bar. That drop is the run's drawdown, and its return is in the Sharpe."""
    c = for_side(side, [FLAT] * 60 + [(100, 100.5, 80, 80)] + [(80, 80.5, 79.5, 80)] * 10)
    s = Script(enter(side, c[59]["ts"], 50.0), lev=1, pct=100)
    r = backtest.run(s, c, oos_fraction=0.0, trade_from_ts=c[60]["ts"])
    assert r["all"]["return_pct"] == -20.0
    assert r["all"]["max_drawdown_pct"] == 20.0
    assert r["all"]["sharpe"] is not None and r["all"]["sharpe"] < 0
    assert r["deflated_sharpe"] is not None and r["deflated_sharpe"] < 0.5
    assert r["bars"] == 11 and len(r["equity_curve"]) == 11   # the extra point is measured, never listed


def test_without_warm_up_the_metrics_are_unchanged():
    c = bars([FLAT] * 60 + [(100, 100.5, 80, 80)] + [(80, 80.5, 79.5, 80)] * 10)
    s = Script(enter("long", c[59]["ts"], 50.0), lev=1, pct=100)
    a = backtest.run(s, c, oos_fraction=0.0)
    b = backtest.run(s, c, oos_fraction=0.0, trade_from_ts=c[0]["ts"])
    assert a["all"] == b["all"] and a["all"]["max_drawdown_pct"] == 20.0


# ---------------------------------------------------------------- funding is paid for time, not bars

@pytest.mark.parametrize("side", SIDES)
def test_funding_is_charged_for_the_hours_held_across_a_hole_in_the_data(side):
    """Five hours are missing after bar 55. The position was held through them, so it pays (a
    short earns) for them: funding is a rate per 8 hours, not per bar printed."""
    c = bars([FLAT] * 70)
    for k in range(56, len(c)):
        c[k]["ts"] += 5 * H
    t = backtest.run(Script(enter(side, c[54]["ts"], 50.0)), c, oos_fraction=0.0, funding_bps=10)["trades"][0]
    hours = (c[-1]["ts"] + H - t["entry_ts"]) / H          # entry open to the last bar's close
    assert hours == 20
    d = 1 if side == "long" else -1
    assert t["funding_usd"] == pytest.approx(d * t["qty"] * t["entry"] * 10 / 10_000 * hours / 8)


def test_funding_on_a_regular_series_is_one_bar_per_bar():
    c = bars([FLAT] * 70)
    t = backtest.run(Script(enter("long", c[54]["ts"], 50.0)), c, oos_fraction=0.0, funding_bps=10)["trades"][0]
    bars_held = len(c) - 55
    assert t["funding_usd"] == pytest.approx(t["qty"] * t["entry"] * 10 / 10_000 * bars_held / 8)
