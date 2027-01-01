"""Fee, slippage, the slippage of a stop, funding and a stop at the US open, each charged exactly once, in
every engine that simulates a trade. The dollars below are worked out by hand and no engine is asked for them.

The trade: 10,000 of equity, 1% risk, so 100 at risk. It fills at an open of 100 with 10 bps slippage, a long
at 100.1 and a short at 99.9, and its stop is 2 away: 50 shares. The fee is 10 bps a side. Funding is 0.01% of
the position each hour, paid by longs, earned by shorts. It is held from 10:00 to the 14:00 candle (UTC), which
holds the open of the US market (14:30), so it was open at 4 settlements: 4 x 0.0001 x 50 x 100 = 2.00.
"""
import json
import sys

import pytest

from dashboard import backtest, data, deployments, funding, nearby, paper, pooled, random_entry, sceptic
from dashboard import sessions, slippage, spec, state
from test_sessions import FLAT, H, OPEN_BAR, bars

ENTRY = 96          # the bar that fills; the exit bar is 4 later
RATE = 0.0001

# name: (the exit candle for a long, target, time limit)
CASES = {"stop": ((100, 100.5, 95.0, 96.0), None, False),
         "at_open": ((100, 100.5, 95.0, 96.0), None, False),
         "gap": ((96, 96.5, 95.0, 96.0), None, False),
         "target": ((100, 105.0, 99.5, 104.0), 104.0, False),
         "time": ((100, 101.5, 99.5, 101.0), None, True)}

# By hand, long at 100.1 (entry fee 5.005) and short at 99.9 (entry fee 4.995), stop slippage 30 bps:
#   at_open, long: the stop is 98.1, the open takes 0.25 R = 0.5 more, 97.6; 30 bps under that is 97.3072.
#     (97.3072 - 100.1) x 50 = -139.64; exit fee 4.86536; funding 2.00  ->  -151.51036
#   gap, long: opens at 96, beyond the stop. 95.712; -219.40; fee 4.7856; funding 1.50 + 0.48 (the settlement
#     at that open is on a price of 96)  ->  -231.1706. No cost of the open on top: the candle shows the jump.
#   time, long: closes at the close, 101 less 10 bps; +39.95; fee 5.04495; funding 2.00 + 0.505 at the end
HAND = {("long", "stop"): -126.610285, ("long", "at_open"): -151.51036, ("long", "gap"): -231.1706,
        ("long", "target"): 177.6002, ("long", "time"): 27.39505,
        ("short", "stop"): -123.390285, ("short", "at_open"): -148.49036, ("short", "gap"): -228.7906,
        ("short", "target"): 182.4002, ("short", "time"): 32.59505}
# The same trades with stops that slip like the other fills (10 bps), as paper charges them.
HAND_10 = {**HAND, ("long", "stop"): -116.810095, ("long", "at_open"): -141.76012, ("long", "gap"): -221.5802,
           ("short", "stop"): -113.190095, ("short", "at_open"): -138.24012, ("short", "gap"): -218.3802}
#: 50 shares from the open of 100 to the level that ended the trade, with no cost at all: 1.9 to the stop.
UNCHARGED = {"stop": -95, "at_open": -95, "gap": -200, "target": 200, "time": 50}
ALL = sorted(HAND)


def mirror(row):
    o, h, l, c = row
    return (200 - o, 200 - l, 200 - h, 200 - c)


def candles_for(side, case):
    row = CASES[case][0] if side == "long" else mirror(CASES[case][0])
    last = OPEN_BAR + (H if case == "stop" else 0)    # the plain stop is one hour after the open
    return bars([FLAT] * (ENTRY + 4) + [row] + [FLAT] * 6, last + 6 * H)


def settlements(c, rate=RATE):
    return [(t, rate) for t in range(c[0]["ts"], c[-1]["ts"] + H + 1, H)]


@pytest.fixture
def made(tmp_path, monkeypatch):
    """The strategy as files, its candles, and settled funding a reader gives without a network."""
    def make(side, case, rate=RATE):
        c = candles_for(side, case)
        _, target, limit = CASES[case]
        stop = 98.1 if side == "long" else 101.9
        target = target if side == "long" or target is None else 200 - target
        folder = tmp_path / "strategies" / "sample-trend"
        folder.mkdir(parents=True)
        (folder / "strategy.md").write_text(
            "---\nname: sample-trend\nmarkets: [NVDA]\ntimeframe: 1h\nlookback: 50\ndata: phoenix\n"
            "params:\n  pad: 5\n" + ("exits:\n  time_limit: 5\n" if limit else "")
            + "---\n\nA throwaway strategy for the tests.\n")
        (folder / "signal.py").write_text(
            "def generate(c, p, position):\n"
            f"    if c[-1]['ts'] == {c[ENTRY - 1]['ts']}:\n"
            f"        return {{'action': '{side}', 'stop': {stop}, 'target': {target}, 'reason': 'x'}}\n"
            "    return {'action': 'hold'}\n")
        monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
        monkeypatch.setattr(data, "load", lambda *a, **k: c)
        monkeypatch.setattr(funding, "READERS", {**funding.READERS, "phoenix": (
            lambda sym, a, b: [(t, r) for t, r in settlements(c, rate) if a < t <= b], 1, "Phoenix perp")})
        return spec.load_strategy(folder), c
    return make


def rule():
    return sessions.open_stop(state.load_config(), "phoenix", "NVDA", "1h")


COSTS = dict(fee_bps=10, slippage_bps=10, stop_slippage_bps=30)


@pytest.mark.parametrize("side,case", ALL)
def test_the_single_backtest(made, side, case):
    s, c = made(side, case)
    r = backtest.run(s, c, **COSTS, funding_events=settlements(c), open_stop=rule())
    (t,) = r["trades"]
    assert t["qty"] == pytest.approx(50) and t["pnl"] == pytest.approx(HAND[side, case], abs=1e-6)
    assert r["all"]["final_equity"] == pytest.approx(10_000 + HAND[side, case], abs=0.01)   # the account paid it


@pytest.mark.parametrize("side,case", ALL)
def test_the_pooled_backtest(made, side, case):
    s, c = made(side, case)
    ev = settlements(c)
    r = pooled.run_pooled(s, {"NVDA": c, "TSLA": c}, starting_equity=20_000, **COSTS,
                          funding_by_symbol={"NVDA": ev, "TSLA": ev},
                          open_stop_by_symbol={"NVDA": rule(), "TSLA": rule()})
    assert [t["pnl"] for t in r["trades"]] == pytest.approx([HAND[side, case]] * 2, abs=1e-6)
    one = backtest.run(s, c, **COSTS, funding_events=ev, open_stop=rule())["cost_usd"]
    assert {k: r["cost_usd"][k] for k in ("fee", "slippage", "funding", "open_stop")} == pytest.approx(
        {k: 2 * one[k] for k in ("fee", "slippage", "funding", "open_stop")}, abs=0.021)


@pytest.mark.parametrize("side,case", [k for k in ALL if k[1] != "target"])   # it models no target, and says so
def test_a_random_entry_on_the_same_bar(made, side, case):
    _, c = made(side, case)
    got = random_entry._simulate_trade(
        c, ENTRY, side, 2 / (100.1 if side == "long" else 99.9), 5, 10_000.0,
        {"risk_per_trade_pct": 1.0, "max_leverage": 100.0}, 0.001, 0.001,
        random_entry.HeldFunding(c, H, settlements(c)), 0.003, rule())
    assert got == pytest.approx(HAND[side, case], abs=1e-6)


@pytest.mark.parametrize("side,case", ALL)
def test_the_command_its_nearby_runs_and_the_sceptics_rerun(made, side, case, capsys, monkeypatch):
    s, c = made(side, case)
    asked = {}
    real = random_entry.baseline
    monkeypatch.setattr(random_entry, "baseline", lambda *a, **k: asked.update(k) or real(*a, **k))
    near = {}
    check = nearby.check
    monkeypatch.setattr(nearby, "check", lambda p, base, fn, rules, **k: near.update(fn({**p, "pad": 6})) or check(
        p, base, fn, rules, **k))
    monkeypatch.setattr(sys, "argv", ["opentradingagents", "backtest", "sample-trend", "--fee-bps", "10",
                                      "--slippage-bps", "10", "--stop-slippage-bps", "30", "--nearby", "--trades",
                                      "--random-entry", "5"])
    from dashboard import cli
    cli.main()
    out = json.loads(capsys.readouterr().out)
    assert out["trades"][0]["pnl"] == pytest.approx(HAND[side, case], abs=1e-6)
    assert near["net_pnl"] == out["all"]["net_pnl"] == round(HAND[side, case], 2)
    # the random entries were asked to pay what the run paid
    assert asked["fee_bps"] == asked["slippage_bps"] == 10 and asked["stop_slippage_bps"] == 30
    assert asked["open_stop"]["extra_r"] == 0.25 and dict(asked["funding_events"])[c[ENTRY]["ts"]] == RATE
    # what each cost took is on the result, and together they are the whole gap to a free trade
    u = out["costs"]["charged_usd"]
    assert u["open_stop"] == (25.0 if case == "at_open" else 0)
    assert u["total"] == pytest.approx(UNCHARGED[case] - HAND[side, case], abs=0.011)
    if case == "at_open":
        assert (u["fee"], u["slippage"], u["funding"]) == pytest.approx(
            (9.87, 19.64, 2.0) if side == "long" else (10.13, 20.36, -2.0), abs=0.006)
        assert "stops at the US market open $25.00" in " ".join(out["says"])
    # the sceptic check runs it again from the record alone
    run = state.read_runs("sample-trend")[-1]
    again, why = sceptic.make_rerun(s, run, state.load_config())
    assert why == "" and again({}, 1.0)["net_pnl"] == round(HAND[side, case], 2)


@pytest.mark.parametrize("side,case", ALL)
def test_a_paper_record(made, side, case):
    s, c = made(side, case)
    state.set_config_path("execution.fee_bps", 10)
    state.set_config_path("execution.slippage_bps", 10)
    deployments.send_to_paper(s.name, "NVDA")
    items = deployments.load()
    items[0]["since"] = c[ENTRY - 46]["ts"] // 1000
    deployments._save(items)
    t = paper.track(s.name, "NVDA", state.load_config(), candles=c, with_trades=True)
    assert [x["pnl"] for x in t["closed"]] == pytest.approx([HAND_10[side, case]], abs=1e-6)
    u = t["costs"]["charged_usd"]
    assert u["open_stop"] == t["costs"]["open_stop"]["usd"] == (25.0 if case == "at_open" else 0)
    assert u["funding"] == t["costs"]["funding"]["paid_usd"]
    # and the backtest at the same settings is that very trade
    r = backtest.run(s, c, fee_bps=10, slippage_bps=10, funding_events=settlements(c), open_stop=rule())
    assert r["trades"][0]["pnl"] == pytest.approx(HAND_10[side, case], abs=1e-6)


def test_funding_that_is_earned_by_the_long(made):
    s, c = made("long", "at_open")
    r = backtest.run(s, c, **COSTS, funding_events=settlements(c, -RATE), open_stop=rule())
    assert r["trades"][0]["pnl"] == pytest.approx(HAND["long", "at_open"] + 4.0, abs=1e-6)
    assert r["cost_usd"]["funding"] == -2.0


def test_a_flat_rate_is_the_same_everywhere_and_counts_a_hole(made):
    """8 bps per 8 h is 1 bp an hour on the entry price, 100.1 x 50. A trade closed inside a candle pays that
    whole candle: 5 hours, 2.5025. -139.64 - 5.005 - 4.86536 - 2.5025 = -152.01286."""
    s, c = made("long", "at_open")
    holed = c[:ENTRY + 1] + c[ENTRY + 3:]                # two of the hours it was held are missing
    for cs in (c, holed):
        r = backtest.run(s, cs, **COSTS, funding_bps=8.0, open_stop=rule())
        assert r["trades"][0]["pnl"] == pytest.approx(-152.01286, abs=1e-6)
        got = random_entry._simulate_trade(
            cs, ENTRY, "long", 2 / 100.1, 5, 10_000.0, {"risk_per_trade_pct": 1.0, "max_leverage": 100.0},
            0.001, 0.001, random_entry.HeldFunding(cs, H, None, 8.0), 0.003, rule())
        assert got == pytest.approx(-152.01286, abs=1e-6)
        r = backtest.run(s, cs, **COSTS, funding_events=settlements(c), open_stop=rule())
        assert r["trades"][0]["pnl"] == pytest.approx(HAND["long", "at_open"], abs=1e-6)
        got = random_entry._simulate_trade(
            cs, ENTRY, "long", 2 / 100.1, 5, 10_000.0, {"risk_per_trade_pct": 1.0, "max_leverage": 100.0},
            0.001, 0.001, random_entry.HeldFunding(cs, H, settlements(c)), 0.003, rule())
        assert got == pytest.approx(HAND["long", "at_open"], abs=1e-6)


def test_the_baseline_pays_a_typed_flat_rate(made):
    _, c = made("long", "time")
    t = [{"side": "long", "entry": 100.0, "stop": 98.0, "entry_ts": 0, "exit_ts": 5 * H, "pnl": 0.0, "qty": 50}]
    risk = {"risk_per_trade_pct": 1.0, "max_leverage": 100.0}
    free, paid = (random_entry.baseline(t, c, risk, "1h", runs=5, seed=1, funding_bps=b) for b in (0, 80.0))
    assert free["random"]["return_pct"]["median"] - paid["random"]["return_pct"]["median"] == pytest.approx(0.25, abs=0.06)
    assert paid["costs"]["funding"] == "a flat 80 bps per 8 h"


def _stops(hour_ms, n):
    out = []
    for i in range(n):
        out += [{"event": "opened", "connection": "a", "order_id": f"o{i}", "symbol": "NVDA", "side": "long",
                 "strategy": "s", "entry": 100.0, "expected_price": 100.0, "initial_stop": 98.0, "timeframe": "1h",
                 "at": hour_ms // 1000 - 7200},
                {"event": "closed", "connection": "a", "open_order_id": f"o{i}", "symbol": "NVDA", "side": "long",
                 "strategy": "s", "exit": 97.6, "reason": "stop-loss hit at the exchange", "at": hour_ms // 1000 + 1900}]
    return out


def test_a_measured_stop_slippage_leaves_out_what_the_open_cost_already_charges():
    """A stop that filled 0.4 (0.2 R) past its level in the hour of the US open is that cost, not the usual
    slippage. In the mean it would be charged again, and on every stop."""
    calm = _stops(OPEN_BAR + 3 * H, 3)
    m = slippage.measure(["a"], calm + [{**r, **{k: r[k] + "x" for k in ("order_id", "open_order_id") if k in r}}
                                        for r in _stops(OPEN_BAR, 5)], venue="phoenix")
    assert m["stop_exits"]["count"] == 3 and m["left_out_at_open"] == 5 and m["left_out"] == 0
    # a market with no hours of its own, or a venue nobody knows the hours of, leaves nothing out
    crypto = [{**r, "symbol": "ZEPH"} for r in _stops(OPEN_BAR, 5)]
    assert slippage.measure(["a"], crypto, venue="phoenix")["stop_exits"]["count"] == 5
    assert slippage.measure(["a"], _stops(OPEN_BAR, 5))["stop_exits"]["count"] == 5


def test_a_run_from_before_these_costs_is_run_again_without_them(made):
    s, c = made("long", "at_open")
    run = {"symbols": ["NVDA"], "data_source": "phoenix", "bars": len(c), "from_ts": c[0]["ts"], "to_ts": c[-1]["ts"],
           "costs": {"fee_bps": 10, "slippage_bps": 10, "funding_bps": 0.0}}
    again, _ = sceptic.make_rerun(s, run, state.load_config())
    old = backtest.run(s, c, fee_bps=10, slippage_bps=10)
    assert again({}, 1.0)["net_pnl"] == old["all"]["net_pnl"] and "open_stop" not in old["cost_usd"]


def test_the_recent_days_say_when_their_test_left_funding_out():
    from dashboard import recent
    run = {"symbols": ["NVDA"], "metrics": {"return_pct": 5.0, "trades": 40, "avg_r": 0.1}, "trades": [], "verdict": "pass"}
    old = recent._tested_for([{**run, "costs": {"fee_bps": 10, "slippage_bps": 10, "funding_bps": 0.0}}], "NVDA")
    new = recent._tested_for([{**run, "costs": {"fee_bps": 10, "model": 2, "funding_bps": 0.0}}], "NVDA")
    assert "made without funding" in recent._tested_says(old, 90) and "without funding" not in recent._tested_says(new, 90)


def test_a_switched_paper_record_starts_with_the_open_cost_as_set_now(made):
    from dashboard import versions
    s, _ = made("long", "at_open")
    deployments.send_to_paper(s.name, "NVDA")
    items = deployments.load()
    items[0].pop("open_stop_extra_r"), items[0].pop("costs_model")      # a record from before both costs
    deployments._save(items)
    p = s.path / "signal.py" if s.path.is_dir() else s.path.parent / "signal.py"
    p.write_text(p.read_text() + "\n# another version\n")
    versions.switch(s.name, "NVDA", mode="paper", confirmed=True)
    row = deployments.load()[0]
    assert row["open_stop_extra_r"] == 0.25 and row["costs_model"] == backtest.COSTS_MODEL
