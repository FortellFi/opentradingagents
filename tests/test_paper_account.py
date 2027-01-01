"""The paper account: several strategies on one paper account under a rule set."""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dashboard import backtest, data, paper_account as pa, state

H = 3_600_000
DAY = 86_400_000
T0 = 20_000 * DAY          # a UTC midnight
REPO = Path(__file__).resolve().parents[1]

BASE = dict(name="t", start_balance=1000, profit_target_pct=50, max_loss={"pct": 5, "kind": "static"},
            daily_loss=None, leverage={"classes": {"crypto": 10}}, fee_bps=0, slippage_bps=0,
            funding=False, unprefixed_class="crypto")


def rules(**kw):
    return pa.validate_rules({**BASE, **kw})


def flat(n, price=100.0, t0=T0, tf=H):
    return [{"ts": t0 + i * tf, "open": price, "high": price, "low": price, "close": price, "volume": 1.0}
            for i in range(n)]


def put(b, i, **kw):
    b[i].update(kw)


def settings(**kw):
    return {"risk_pct": 9.0, "max_positions": 6, "default_target_r": None, "warmup_bars": 600, **kw}


@pytest.fixture
def once(strategy_factory):
    """A strategy that enters once, at the bar whose close is at ``go`` (ts of that bar)."""
    n = {"i": 0}

    def make(go, stop, target=None, side="long", risk=None, go2=None):
        n["i"] += 1
        extra = (f"GO = {go}\nGO2 = {go2}\nSTOP = {stop}\nTGT = {target!r}\nSIDE = {side!r}\n"
                 "def _sig(candles, position):\n"
                 "    if position == 'flat' and candles[-1]['ts'] in (GO, GO2):\n"
                 "        return {'action': SIDE, 'stop': STOP, 'target': TGT}\n"
                 "    return {'action': 'hold'}\n")
        return strategy_factory(name=f"once-{n['i']}", body="return _sig(candles, position)", extra=extra,
                                risk=risk or {"risk_per_trade_pct": 1.0, "max_leverage": 5.0, "allow_short": True})
    return make


def leg(s, b, symbol="AAA", cap=10.0, funding_rows=None, exits=None):
    return pa.Leg(s, symbol, b, exits or {}, cap, "test", funding_rows)


# ----------------------------------------------------------------- rules maths

def test_static_max_loss_a_touch_ends_the_account(once):
    b = flat(80)
    put(b, 56, low=50.0)                     # 1 unit long from 100: equity 950, the 5% floor
    s = once(go=b[54]["ts"], stop=10.0)
    r = pa.simulate([leg(s, b)], rules(), settings(), b[52]["ts"])
    assert (r["status"], r["reason"]) == ("failed", "max_loss")
    assert r["end_ts"] == b[56]["ts"] + H
    b[56]["low"] = 50.01
    r = pa.simulate([leg(once(go=b[54]["ts"], stop=10.0), b)], rules(), settings(), b[52]["ts"])
    assert r["status"] == "running" and r["lowest_equity"] == 950.01


def test_trailing_max_loss_follows_the_high_and_stops_at_the_start(once):
    b = flat(80)
    put(b, 56, high=150.0, close=150.0)
    put(b, 57, open=150.0, high=150.0, low=90.0, close=100.0)   # 990: over 5% under the 1050 high
    s = once(go=b[54]["ts"], stop=10.0)
    r = pa.simulate([leg(s, b)], rules(max_loss={"pct": 5, "kind": "trailing"}), settings(), b[52]["ts"])
    assert (r["status"], r["reason"]) == ("failed", "max_loss")
    r = pa.simulate([leg(s, b)], rules(), settings(), b[52]["ts"])
    assert r["status"] == "running"                               # static: 950 is far away
    b = flat(80)
    put(b, 56, high=120.0, close=120.0)
    put(b, 57, open=120.0, high=200.0, low=120.0, close=200.0)    # 1100: the trail stops at 1000
    put(b, 58, open=200.0, high=200.0, low=100.5, close=101.0)
    for i in range(59, 80):
        put(b, i, open=101.0, high=101.0, low=101.0, close=101.0)
    s = once(go=b[54]["ts"], stop=10.0)
    tr = rules(max_loss={"pct": 5, "kind": "trailing"}, profit_target_pct=50)
    assert pa.simulate([leg(s, b)], tr, settings(), b[52]["ts"])["status"] == "running"
    b[58]["low"] = 100.0
    assert pa.simulate([leg(s, b)], tr, settings(), b[52]["ts"])["reason"] == "max_loss"


def test_daily_loss_is_a_share_of_the_day_start_and_a_touch_counts(once):
    b = flat(100)
    put(b, 60, low=60.0)                     # 960 on the same day: 4% of 1000
    s = once(go=b[54]["ts"], stop=10.0)
    r = pa.simulate([leg(s, b)], rules(daily_loss={"pct": 4}), settings(), b[52]["ts"])
    assert (r["status"], r["reason"]) == ("failed", "daily_loss")
    b[60]["low"] = 60.5
    assert pa.simulate([leg(s, b)], rules(daily_loss={"pct": 4}), settings(), b[52]["ts"])["status"] == "running"


def test_daily_loss_resets_at_its_time_from_the_balance_or_the_equity(once):
    b = flat(100)
    for i in range(60, 72):                  # up to 1030 by the end of the day (open profit)
        put(b, i, open=130.0 if i > 60 else 100.0, high=130.0, low=130.0 if i > 60 else 100.0, close=130.0)
    put(b, 72, open=130.0, high=130.0, low=88.0, close=100.0)   # next day 00:00: equity 988
    s = once(go=b[54]["ts"], stop=10.0)
    run = lambda **dl: pa.simulate([leg(s, b)], rules(daily_loss={"pct": 4, **dl}), settings(), b[52]["ts"])  # noqa: E731
    assert run(base="day_start_balance")["status"] == "running"        # 1000 x 0.96 = 960
    got = run(base="day_start_equity")                                  # 1030 x 0.96 = 988.8
    assert (got["status"], got["reason"]) == ("failed", "daily_loss")
    assert run(base="day_start_equity", reset_utc="01:00")["status"] == "running"   # not reset yet


def test_floor_maths():
    r = rules(daily_loss={"pct": 4})
    f = pa._floors(r, 1000.0, 1000.0, day_bal=900.0, day_eq=950.0)
    assert f == {"max_loss": 950.0, "daily_loss": pytest.approx(864.0)}
    r = rules(daily_loss={"pct": 4, "base": "day_start_equity"}, max_loss={"pct": 10, "kind": "trailing"})
    f = pa._floors(r, 1000.0, 1050.0, day_bal=900.0, day_eq=950.0)
    assert f == {"max_loss": pytest.approx(950.0), "daily_loss": pytest.approx(912.0)}
    assert pa._floors(r, 1000.0, 2000.0, 1, 1)["max_loss"] == 1000.0     # stops at the start


def test_closed_balance_rule_ignores_open_losses(once):
    b = flat(80)
    put(b, 56, low=20.0, close=95.0)
    s = once(go=b[54]["ts"], stop=10.0)
    assert pa.simulate([leg(s, b)], rules(on_equity=False), settings(), b[52]["ts"])["status"] == "running"
    assert pa.simulate([leg(s, b)], rules(), settings(), b[52]["ts"])["status"] == "failed"


# ----------------------------------------------------------------- leverage and shared margin

def three(once, b):
    return [once(go=b[54]["ts"], stop=90.0) for _ in range(3)]


def test_shared_margin_shrinks_then_skips_and_says_which(once):
    b = flat(80)
    ss = three(once, b)
    legs = [leg(s, b, sym, cap=2.0) for s, sym in zip(ss, ("AAA", "BBB", "CCC"))]
    r = pa.simulate(legs, rules(), settings(risk_pct=15.0), b[52]["ts"])   # 1500 notional, 750 margin each
    assert r["max_open"] == 2
    assert r["limited"][legs[1].label] == {"shrunk: shared margin": 1}
    assert r["limited"][legs[2].label] == {"skipped: shared margin": 1}
    assert r["skipped"] == {"shared margin": 1}
    assert [p["qty"] for p in r["open_positions"]] == [pytest.approx(15.0), pytest.approx(5.0)]


def test_a_market_override_is_its_own_cap(once):
    b = flat(80)
    ss = three(once, b)
    rr = rules(leverage={"classes": {"crypto": 2}, "markets": {"AAA": 10}}, min_order_usd=300)
    caps = [pa.leverage_cap(x, rr)[0] for x in ("AAA", "BBB", "CCC")]
    assert caps == [10.0, 2.0, 2.0]
    legs = [leg(s, b, sym, cap=c) for s, sym, c in zip(ss, ("AAA", "BBB", "CCC"), caps)]
    r = pa.simulate(legs, rr, settings(risk_pct=15.0), b[52]["ts"])   # 150 + 750 used, 100 room
    assert r["max_open"] == 2 and r["skipped"] == {"shared margin": 1}  # 200 would fit, under the 300 minimum
    r = pa.simulate(legs, {**rr, "min_order_usd": 0.0}, settings(risk_pct=15.0), b[52]["ts"])
    assert [round(p["qty"] * 100) for p in r["open_positions"]] == [1500, 1500, 200]


def test_max_open_positions(once):
    b = flat(80)
    ss = three(once, b)
    legs = [leg(s, b, sym) for s, sym in zip(ss, ("AAA", "BBB", "CCC"))]
    r = pa.simulate(legs, rules(), settings(risk_pct=1.0, max_positions=2), b[52]["ts"])
    assert r["max_open"] == 2 and r["skipped"] == {"max open positions": 1}


def test_leverage_classes_from_the_market_name():
    r = rules(leverage={"classes": {"crypto": 3, "equity": 5}, "markets": {"ETH": 9}})
    assert pa.leverage_cap("JTOUSDT", r) == (3.0, "class crypto")
    assert pa.leverage_cap("eth", r) == (9.0, "market ETH")
    assert pa.leverage_cap("xyz:AAPL", r) == (5.0, "class equity")
    assert pa.leverage_cap("xyz:BTC", {**r, "leverage": {"classes": {"crypto": 3, "equity": 5}}})[0] == 3.0


# ----------------------------------------------------------------- the worse case inside one bar

def test_stop_and_target_in_one_bar_take_the_stop(once):
    b = flat(80)
    put(b, 56, high=115.0, low=85.0)
    s = once(go=b[54]["ts"], stop=90.0, target=110.0)
    r = pa.simulate([leg(s, b)], rules(), settings(risk_pct=1.0), b[52]["ts"])
    assert [t["exit_reason"] for t in r["trade_list"]] == ["stop"]
    assert r["final_equity"] == 990.0


def test_a_limit_and_a_target_in_one_bar_take_the_limit(once):
    b = flat(80)
    put(b, 56, high=130.0, low=40.0)
    s = once(go=b[54]["ts"], stop=10.0, target=120.0)
    r = pa.simulate([leg(s, b)], rules(profit_target_pct=2), settings(), b[52]["ts"])
    assert (r["status"], r["reason"]) == ("failed", "max_loss")


def test_the_profit_target_counts_at_closes_not_at_a_bar_high(once):
    b = flat(80)
    put(b, 56, high=150.0, close=101.0)
    put(b, 57, open=101.0, high=120.0, low=101.0, close=120.0)
    s = once(go=b[54]["ts"], stop=10.0)
    r = pa.simulate([leg(s, b)], rules(profit_target_pct=2), settings(), b[52]["ts"])
    assert (r["status"], r["end_ts"]) == ("passed", b[57]["ts"] + H)


# ----------------------------------------------------------------- costs

def test_fee_slippage_and_funding_are_charged(once):
    b = flat(80)
    put(b, 60, high=111.0)
    s = once(go=b[54]["ts"], stop=90.0, target=110.0)
    rows = [(b[0]["ts"] + h * H + 60_000, 8.0) for h in range(80)]        # 1 bp an hour, longs pay
    r = pa.simulate([leg(s, b, funding_rows=rows)], rules(fee_bps=10, slippage_bps=5, funding=True),
                    settings(risk_pct=1.0), b[52]["ts"])
    t = r["trade_list"][0]
    fill_in, fill_out = 100 * 1.0005, 110 * 0.9995
    qty = 10 / (fill_in - 90)
    funding = 6 * qty * fill_in * 0.0001                                   # bars 55 to 60
    fees = (fill_in + fill_out) * qty * 0.001
    assert t["funding"] == pytest.approx(funding, abs=1e-4)
    assert t["fees"] == pytest.approx(fees, abs=1e-4)
    assert t["pnl"] == pytest.approx((fill_out - fill_in) * qty - fees - funding, abs=1e-3)
    assert r["final_equity"] == pytest.approx(1000 + t["pnl"], abs=0.01)


def test_with_costs_swaps_the_fee_only():
    r = rules(fee_bps=8)
    assert pa.with_costs(r, fee_bps=4)["fee_bps"] == 4
    assert pa.with_costs(r, fee_bps=4)["slippage_bps"] == r["slippage_bps"]
    assert pa.validate_rules({**BASE, "slippage_bps": "venue", "price_source": "hyperliquid"})["slippage_bps"] == \
        data.venue_costs("hyperliquid")["slippage_bps"]


WAVE = ("up = candles[-1]['close'] > candles[-6]['close']; c = candles[-1]['close']\n"
        "    if position == 'flat' and up: return {'action': 'long', 'stop': c * 0.97, 'target': c * 1.05}\n"
        "    if position == 'flat' and not up: return {'action': 'short', 'stop': c * 1.03, 'target': c * 0.95}\n"
        "    if position == 'long' and not up: return {'action': 'flat'}\n"
        "    if position == 'short' and up: return {'action': 'flat'}\n"
        "    return {'action': 'hold'}")


@pytest.mark.parametrize("exits, reasons", [
    ({}, {"signal", "target"}),
    ({"time_limit": 6}, {"time_limit"}),
    ({"trailing_stop": {"activation_r": 0.3, "distance_r": 0.2}}, {"trailing_stop"}),
])
def test_one_strategy_trades_exactly_as_the_backtest_does(strategy_factory, exits, reasons):
    """Same signals, fills, stops, targets, exits and costs as backtest.run, trade by trade, so the
    account adds rules and is not a second opinion on the strategy."""
    from conftest import make_candles
    c = make_candles(n=600)
    for i in range(37, 600, 61):       # some gaps and some wild bars, for stops and stop gaps
        c[i].update(low=c[i]["low"] * 0.96, high=c[i]["high"] * 1.04)
        c[i + 5].update(open=c[i + 5]["open"] * 0.95, low=c[i + 5]["low"] * 0.94)
    s = strategy_factory(name="wave", lookback=50, body=WAVE)
    bt = backtest.run(s, c, fee_bps=8, slippage_bps=3, oos_fraction=0.0, exits=exits, wf_blocks=0)
    loose = rules(max_loss={"pct": 99}, profit_target_pct=10_000, fee_bps=8, slippage_bps=3)
    r = pa.simulate([leg(s, c, exits=exits)], loose, settings(risk_pct=0.5, warmup_bars=0), c[0]["ts"])
    want = [(t["side"], t["entry_ts"], t["exit_ts"], t["exit_reason"], round(t["r"], 4)) for t in bt["trades"]
            if t["exit_reason"] != "end"]
    got = [(t["side"], t["entry_ts"], t["exit_ts"], t["exit_reason"], round(t["r"], 4)) for t in r["trade_list"]]
    assert len(want) > 10 and got == want
    assert reasons <= {x[3] for x in got} and {"stop", "stop_gap", "trailing_stop"} & {x[3] for x in got}


def test_a_signal_for_the_side_held_moves_nothing(strategy_factory):
    """As in the live engine. (The backtest moves the stop and target to the new signal's.)"""
    b = flat(80)
    s = strategy_factory(name="again", body=f"n = (candles[-1]['ts'] - {b[54]['ts']}) // {H}\n"
                         "    return {'action': 'long', 'stop': 80.0 + n} if n >= 0 else {'action': 'hold'}")
    p = pa.simulate([leg(s, b)], rules(), settings(risk_pct=1.0), b[52]["ts"])
    assert [(x["since"], x["stop"]) for x in p["open_positions"]] == [(b[55]["ts"], 80.0)] and p["trades"] == 0


def test_a_target_in_r_is_only_for_signals_without_one():
    assert pa.resolve_target("long", 100.0, 90.0, 105.0, 3) == 105.0
    assert pa.resolve_target("long", 100.0, 90.0, None, 3) == 130.0
    assert pa.resolve_target("short", 100.0, 110.0, None, 2) == 80.0
    assert pa.resolve_target("long", 100.0, 90.0, None, None) is None


# ----------------------------------------------------------------- warm-up

def test_a_trade_from_before_the_start_is_carried_not_booked(once):
    b = flat(100)
    put(b, 60, low=89.0)                      # the carried trade stops out after the start
    s = once(go=b[50]["ts"], stop=90.0, go2=b[70]["ts"])
    r = pa.simulate([leg(s, b)], rules(), settings(risk_pct=1.0), b[55]["ts"])
    assert r["trades"] == 0 and [p["since"] for p in r["open_positions"]] == [b[71]["ts"]]


# ----------------------------------------------------------------- replay

def test_replay_counts_add_up_and_carry_a_no_edge_figure(strategy_factory):
    from conftest import make_candles
    c = make_candles(n=900)
    s = strategy_factory(name="wave2", lookback=50, body=(
        "up = candles[-1]['close'] > candles[-6]['close']\n"
        "    if position == 'flat': return {'action': 'long' if up else 'short', "
        "'stop': candles[-1]['close'] * (0.98 if up else 1.02)}\n"
        "    return {'action': 'hold'}"))
    rep = pa.run_replays([leg(s, c)], [rules(profit_target_pct=5)], [0.5, 1.0], [8, 4],
                         settings(default_target_r=3.0), every_days=3, split_ts=c[500]["ts"], paths=200)
    assert len(rep["results"]) == 4 and rep["paper_only"]
    for res in rep["results"]:
        assert sum(res["counts"].values()) == res["starts"] > 5
        assert res["split"]["before"]["starts"] + res["split"]["after"]["starts"] == res["starts"]
        assert "pass_no_edge" in res["no_edge"]
    assert {(x["fee_bps"], x["risk_pct"]) for x in rep["results"]} == {(8, 0.5), (8, 1.0), (4, 0.5), (4, 1.0)}
    assert len(pa.table(rep)) == 5


# ----------------------------------------------------------------- forward: saved, pinned, replayed the same

def _cache(source, symbol, b):
    data.write_csv(pa._cache_dir() / f"{source}-{pa.market_key(symbol)}-1h.csv", b)


def test_forward_account_is_deterministic_survives_a_restart_and_keeps_its_version(once):
    b = flat(120)
    put(b, 60, high=111.0)
    s = once(go=b[54]["ts"], stop=90.0, target=110.0, go2=b[80]["ts"])
    _cache("testsrc", "AAA", b)
    rr = rules(price_source="testsrc")
    acc = pa.start_account([f"{s.name}:AAA"], rr, settings(risk_pct=1.0), now_ms=b[52]["ts"] - 1, name="f1")
    assert acc["start_ts"] == b[52]["ts"] and acc["legs"][0]["fingerprint"]
    one = pa.account_status("f1", refresh=False, now_ms=b[90]["ts"])
    two = pa.account_status("f1", refresh=False, now_ms=b[90]["ts"])
    assert json.dumps(one, sort_keys=True) == json.dumps(two, sort_keys=True)
    assert one["trades"] == 1 and one["open_positions"] and one["paper_only"]
    (Path(s.path) / "signal.py").write_text("def generate(candles, params, position):\n    return {'action': 'hold'}\n")
    three = pa.account_status("f1", refresh=False, now_ms=b[90]["ts"])
    assert json.dumps(three, sort_keys=True) == json.dumps(one, sort_keys=True)     # the pinned copy plays
    early = pa.account_status("f1", refresh=False, now_ms=b[58]["ts"])           # bars closed by then only
    assert early["trades"] == 0 and early["open_positions"]
    pa.stop_account("f1", now_ms=b[70]["ts"])
    later = pa.account_status("f1", refresh=False, now_ms=b[110]["ts"])
    assert later["trades"] == 1 and not later["open_positions"] and later["as_of"] == b[70]["ts"]
    assert later["says"].startswith("Stopped after")
    v = pa.view()
    assert [a["id"] for a in v["accounts"]] == ["f1"] and v["paper_only"]


def test_an_account_keeps_the_exits_it_started_with(once):
    """The config's default exits are saved with the account, so a later change of the config does
    not rewrite what it already did."""
    b = flat(120)
    s = once(go=b[54]["ts"], stop=90.0)
    _cache("testsrc", "AAA", b)
    pa.start_account([f"{s.name}:AAA"], rules(price_source="testsrc"),
                     settings(risk_pct=1.0, exits={"time_limit": 5}), now_ms=b[52]["ts"] - 1, name="kept")
    (state.home() / "config.yaml").write_text("execution:\n  exits:\n    time_limit: 30\n")
    got = pa.account_status("kept", refresh=False, now_ms=b[90]["ts"])
    assert [(t["exit_reason"], t["exit_ts"]) for t in got["trade_list"]] == [("time_limit", b[59]["ts"])]


@pytest.mark.parametrize("name", ["../up", "a b", "x.status", ""])
def test_a_name_that_is_not_a_plain_file_name_is_refused(once, name):
    s = once(go=T0, stop=90.0)
    if name:
        with pytest.raises(ValueError, match="cannot be a name"):
            pa.start_account([f"{s.name}:AAA"], rules(), settings(), name=name)
        with pytest.raises(ValueError, match="cannot be a name"):
            pa.save_replay(name, {})
    else:
        assert len(pa.start_account([f"{s.name}:AAA"], rules(), settings(), name=name)["id"]) == 8


def test_a_start_that_could_never_be_played_is_refused(once):
    s = once(go=T0, stop=90.0)
    with pytest.raises(ValueError, match="give each market once"):
        pa.start_account([f"{s.name}:AAA", f"{s.name}:AAAUSDT"], rules(), settings())
    with pytest.raises(ValueError, match="at least one strategy"):
        pa.start_account([], rules(), settings())
    assert pa.list_accounts() == []
    with pytest.raises(ValueError, match="no paper account 'nope'"):
        pa.read_account("nope")


def test_one_damaged_file_does_not_hide_the_others(once):
    s = once(go=T0, stop=90.0)
    pa.start_account([f"{s.name}:AAA"], rules(), settings(), name="good")
    (pa._accounts_dir() / "bad.json").write_text("{")
    (pa._replays_dir() / "bad.json").write_text("[")
    v = pa.view()
    assert v["waiting"] == ["good"] and v["damaged"] == ["bad"] and v["accounts"] == [] and v["replays"] == []
    with pytest.raises(ValueError, match="damaged"):
        pa.read_account("bad")


def test_legs_parse_and_refuse_one_market_twice(once):
    assert pa.parse_leg("sample-trend:ETH") == ("sample-trend", "ETH", None)
    assert pa.parse_leg("k:xyz:GOLD@abc") == ("k", "xyz:GOLD", "abc")
    with pytest.raises(ValueError):
        pa.parse_leg("nosymbol")
    b = flat(80)
    s = once(go=b[54]["ts"], stop=90.0)
    _cache("testsrc", "AAA", b)
    fp = pa.pin_for(s.name, "AAA")
    with pytest.raises(ValueError, match="give each market once"):
        pa.build_legs([{"strategy": s.name, "symbol": "AAA", "fingerprint": fp},
                       {"strategy": s.name, "symbol": "AAAUSDT", "fingerprint": fp}],
                      rules(price_source="testsrc"), refresh=False)


def test_rule_sets_are_checked():
    for bad in ({"max_loss": {"pct": 5, "kind": "sideways"}}, {"fee_bps": -1}, {"daily_loss": {"pct": 0}},
                {"leverage": {"classes": {"meme": 3}}}, {"surprise": 1}, {"daily_loss": {"pct": 4, "reset_utc": "25:00"}},
                {"leverage": {"classes": {}}}, {"leverage": {"classes": {"crypto": 2}, "markets": 3}}, {"max_loss": None}):
        with pytest.raises(pa.RulesError):
            pa.validate_rules({**BASE, **bad})


# ----------------------------------------------------------------- paper only

BANNED = {"trader", "adapters", "live_accounts", "deployments", "switchoff", "practice", "secrets"}


def test_the_engine_has_no_path_to_an_adapter_or_an_order():
    tree = ast.parse((REPO / "dashboard" / "paper_account.py").read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names |= {a.name for a in node.names} | {(node.module or "").split(".")[-1]}
        elif isinstance(node, ast.Import):
            names |= {a.name.split(".")[-1] for a in node.names}
    assert not names & BANNED, names & BANNED
    code = (REPO / "dashboard" / "paper_account.py").read_text()
    assert not re.search(r"\b(place|create|send)_order\b|\.order\(|go_live|send_to_paper", code)


def test_playing_an_account_never_loads_the_trader(tmp_path):
    folder = tmp_path / "strategies" / "flip"
    folder.mkdir(parents=True)
    (folder / "strategy.md").write_text("---\nname: flip\ntimeframe: 1h\nlookback: 50\nmarkets: [AAAUSDT]\n---\n\nx\n")
    (folder / "signal.py").write_text(
        "def generate(candles, params, position):\n"
        "    c = candles[-1]['close']\n"
        "    return {'action': 'long', 'stop': c * 0.99} if position == 'flat' else {'action': 'flat'}\n")
    prog = (
        "import sys, math\n"
        "from dashboard import paper_account as pa, spec\n"
        "b=[{'ts':i*3600000,'open':100+math.sin(i/7),'high':101+math.sin(i/7),'low':99+math.sin(i/7),"
        "'close':100+math.sin((i+1)/7),'volume':1.0} for i in range(400)]\n"
        "s=spec.load_strategy(%r)\n"
        "r=pa.validate_rules(dict(name='t',start_balance=1000,profit_target_pct=10,max_loss={'pct':5},"
        "leverage={'classes':{'crypto':2}},fee_bps=1,slippage_bps=1,funding=False,unprefixed_class='crypto'))\n"
        "rep=pa.run_replays([pa.Leg(s,'AAA',b,{},2.0,'t')],[r],[0.5],[None],{'max_positions':6},every_days=1,paths=50)\n"
        "assert rep['results'][0]['distinct_trades'] > 0\n"
        "pa.view()\n"
        "print(sorted(m for m in sys.modules if m.split('.')[-1] in %r and m.startswith('dashboard')))\n"
        % (str(folder), BANNED))
    out = subprocess.run([sys.executable, "-c", prog], cwd=str(REPO), capture_output=True, text=True,
                         env={**os.environ, "OPENTRADINGAGENTS_HOME": str(tmp_path)}, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_the_cli_replay_runs_without_a_trader(once, monkeypatch, capsys):
    from dashboard import cli, trader
    monkeypatch.setattr(trader, "Trader", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no trader")))
    b = flat(400)
    for i in range(60, 400, 40):
        put(b, i, high=111.0)
    s = once(go=b[54]["ts"], stop=90.0, target=110.0)
    _cache("testsrc", "AAA", b)
    f = pa._cache_dir().parent.parent / "r.yaml"
    f.write_text(json.dumps({**BASE, "price_source": "testsrc"}))
    cli.main(["paper-account", "replay", "--rules", str(f), "--strategies", f"{s.name}:AAA", "--offline",
              "--every", "1", "--save", "t1"])
    out = json.loads(capsys.readouterr().out)
    assert out["paper_only"] and out["results"][0]["starts"] > 5 and out["table"]
    assert "flatters" in out["says"] and "not independent" in out["says"] and "by luck" in out["says"]
    # a result was seen, so it counts as a try of this strategy
    from dashboard import testplan
    assert [x["strategy"] for x in testplan.trace()["unsaved"]] == [s.name]
    assert [r["rules"] for r in pa.view()["replays"][0]["results"]] == ["t"]


def test_the_page_endpoint_reads_files_only(api):
    code, body = api("/api/paper-account")
    assert code == 200 and body == {"paper_only": True, "accounts": [], "waiting": [], "damaged": [], "replays": [],
                                    "refreshed_at": None, "groups": []}


# ----------------------------------------------------------------- rule set files

def test_the_example_ships_and_the_users_own_folder_comes_first():
    r = pa.load_rules("example-evaluation")
    assert r["start_balance"] == 1000 and r["sources"]["all"] == "made up for this example"
    mine = pa.RULE_DIRS[0]()
    mine.mkdir(parents=True)
    text = (REPO / "dashboard" / "paper_rules" / "example-evaluation.yaml").read_text()
    (mine / "example-evaluation.yaml").write_text(text.replace("start_balance: 1000", "start_balance: 2000"))
    (mine / "other.yaml").write_text(text.replace("name: example-evaluation\n", ""))
    (mine / "broken.yaml").write_text("start_balance: [1\n")
    (mine / "half.yaml").write_text("start_balance: 100\n")
    rows = {x["name"]: x for x in pa.rule_sets()}
    assert rows["example-evaluation"]["rules"]["start_balance"] == 2000 and rows["other"]["rules"]["name"] == "other"
    assert "error" in rows["broken"] and "profit_target_pct" in rows["half"]["error"]
    with pytest.raises(pa.RulesError, match="half.yaml"):
        pa.load_rules("half")
    with pytest.raises(pa.RulesError, match="Known: broken, example-evaluation, half, other"):
        pa.load_rules("nope")


def test_the_example_reads_the_same_without_pyyaml():
    from dashboard import miniyaml
    text = (REPO / "dashboard" / "paper_rules" / "example-evaluation.yaml").read_text()
    assert miniyaml.safe_load(text) == pytest.importorskip("yaml").safe_load(text)
    full = text.replace("# target_on", "target_on").replace("# best_day_pct", "best_day_pct")
    r = pa.validate_rules(miniyaml.safe_load(full))
    assert r["target_on"] == "balance" and r["best_day_pct"] == 30


def test_the_shipped_files_name_the_example_only():
    assert [p.name for p in (REPO / "dashboard" / "paper_rules").iterdir()] == ["example-evaluation.yaml"]
    assert "paper_rules/*.yaml" in (REPO / "pyproject.toml").read_text()


# ----------------------------------------------------------------- prices and funding

def test_only_hyperliquid_gets_its_short_market_names():
    assert pa.price_symbol("hyperliquid", "JTOUSDT") == "JTO"
    assert pa.price_symbol("binance", "JTOUSDT") == "JTOUSDT"
    got = []
    pa.candles("binance", "JTOUSDT", "1h", now_ms=T0 + 80 * H, fetch=lambda src, sym, tf, n: got.append(sym) or flat(80))
    assert got == ["JTOUSDT"]


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(pa, "REQUEST_GAP_S", 0)
    monkeypatch.setattr(pa, "FUNDING_GAP_S", 0)


def test_funding_that_breaks_off_leaves_no_hole(quick, monkeypatch):
    """Older pages are read forward from the new start. When that breaks off half way, the gap
    between what came and what was held must be asked for again."""
    monkeypatch.setattr(pa, "FUNDING_PAGE_HOURS", 10)
    asked = []

    def fetch(sym, a, b, timeout):
        asked.append((a // H, b // H))
        if len(asked) == 4:
            raise ValueError("no answer")
        return [(x * H, 1.0) for x in range(a // H + 1, b // H + 1)]
    pa.funding("testsrc", "AAA", 100 * H, 120 * H, fetch=fetch)
    with pytest.raises(ValueError):
        pa.funding("testsrc", "AAA", 60 * H, 120 * H, fetch=fetch)
    rows = pa.funding("testsrc", "AAA", 60 * H, 120 * H, fetch=fetch)
    assert [t // H for t, _ in rows] == list(range(61, 121))


def test_each_settlement_pays_its_own_period():
    def rows(every, n):
        return [(k * every * H, 8.0) for k in range(1, n + 1)]
    assert pa.settled_shares(rows(1, 10)) == [8.0 / 8 / 10_000] * 10
    assert pa.settled_shares([(h * H, 8.0) for h in (1, 2, 3, 6, 7, 8, 9)]) == [8.0 / 8 / 10_000] * 7
    assert pa.settled_shares(rows(8, 5)) == pytest.approx([8.0 / 10_000] * 5)
    assert pa.settled_shares(rows(4, 5)) == pytest.approx([4.0 / 10_000] * 5)
    assert pa.settled_shares([]) == []


def test_what_is_left_out_is_said(once, strategy_factory):
    b = flat(80)
    _cache("testsrc", "AAA", b)
    s = once(go=T0, stop=90.0)
    spec_ = [{"strategy": s.name, "symbol": "AAA", "fingerprint": pa.pin_for(s.name, "AAA")}]
    rr = rules(price_source="testsrc", funding=True)
    assert "no funding history" in pa.build_legs(spec_, rr, refresh=False)[1][0]
    s = strategy_factory(name="reader", body="return {'action': 'hold'}", extra_front="inputs: [funding, open_interest]\n")
    spec_ = [{"strategy": "reader", "symbol": "AAA", "fingerprint": pa.pin_for("reader", "AAA")}]
    notes = " ".join(pa.build_legs(spec_, rules(price_source="testsrc"), refresh=False)[1])   # funding: false
    assert "reads funding and there is none here" in notes and "reads open interest" in notes


# ----------------------------------------------------------------- kept fresh by the dashboard

class Played:
    """Stands in for account_status: notes what was played, and says what it is told to."""

    def __init__(self, monkeypatch):
        self.calls, self.fault = [], None
        monkeypatch.setattr(pa, "account_status", self)

    def __call__(self, acc_id, now_ms=None):
        self.calls.append(acc_id)
        if self.fault:
            raise ValueError(self.fault)


@pytest.fixture
def saved(once, monkeypatch):
    s = once(go=T0, stop=90.0)
    for name in ("run", "over", "stopped"):
        pa.start_account([f"{s.name}:AAA"], rules(), settings(), now_ms=T0, name=name)
    pa._write(pa._accounts_dir() / "over.status.json", {"id": "over", "status": "passed"})
    pa.stop_account("stopped")
    return Played(monkeypatch)


def test_the_refresher_plays_an_account_when_its_bar_has_closed(saved):
    r, now = pa.Refresher(), T0 + 2 * 60_000
    assert r.once(now)["refreshed"] == ["run"]             # not the stopped one, not the one that is over
    assert r.once(now + 30 * 60_000)["refreshed"] == []    # the same bar
    assert r.once(T0 + H + 1000)["refreshed"] == []        # closed a second ago: the source may not have it
    assert r.once(T0 + H + 60_000)["refreshed"] == ["run"]


def test_the_refresher_backs_off_after_a_rate_limit(saved):
    r, saved.fault = pa.Refresher(), "testsrc has rate-limited us until later"
    r.once(T0)
    saved.fault = None
    assert r.once(T0 + r.BACKOFF_S * 1000 - 1)["refreshed"] == [] and len(saved.calls) == 1
    assert r.once(T0 + r.BACKOFF_S * 1000)["refreshed"] == ["run"]


def test_the_refresher_waits_after_another_fault_and_runs_one_pass_at_a_time(saved):
    r, saved.fault = pa.Refresher(), "no candles"
    r.once(T0)
    r.once(T0 + 120_000)
    assert len(saved.calls) == 1                           # not every two minutes
    saved.fault = None
    assert r.once(T0 + r.RETRY_S * 1000)["refreshed"] == ["run"]
    with r.lock:
        assert r.once(T0 + 2 * H + 60_000) == {"busy": True, "refreshed": []}


def test_the_refresher_makes_no_folder_when_the_feature_is_not_used():
    assert pa.Refresher().once(T0) == {"refreshed": []}
    assert not (state.home() / pa.DIR).exists()


# ---------------------------------------------------------------- fees per class, target on closed trades, best day

def test_optional_rules_stay_out_when_not_set():
    r = pa.validate_rules(rules())
    assert not set(pa.OPTIONAL) & set(r)
    assert not set(pa.OPTIONAL) & set(pa.validate_rules(rules(target_on="equity", fees=None)))


@pytest.mark.parametrize("bad", [{"fees": 3}, {"fees": {"classes": {"bonds": 1}}}, {"fees": {"markets": {"BTC": -1}}},
                                 {"target_on": "luck"}, {"best_day_pct": 0}, {"best_day_pct": 120}])
def test_optional_rules_are_checked(bad):
    with pytest.raises(pa.RulesError):
        pa.validate_rules(rules(**bad))


def test_fee_is_the_markets_own_then_its_classes_then_the_general_one():
    r = pa.validate_rules(rules(fee_bps=6, unprefixed_class="crypto",
                                fees={"classes": {"index": 2}, "markets": {"ETHUSDT": 1}}))
    assert pa.fee_for("ETH", r) == 1
    assert pa.fee_for("xyz:GOLD", pa.validate_rules(rules(fee_bps=6, fees={"classes": {"commodity": 2}}))) == 2
    assert pa.fee_for("BTC", r) == 6
    assert pa.fee_for("ETH", pa.with_costs(r, fee_bps=5)) == 5


def test_best_day_share():
    assert pa.best_day_share({}) is None
    assert pa.best_day_share({1: -5.0}) is None
    assert pa.best_day_share({1: 10_000, 2: -2_000, 3: 6_000}) == 62.5


def test_one_big_day_holds_the_pass_until_another_day_shares_it(once):
    b = flat(130)
    put(b, 56, high=140.0)                                   # day one: +40 at the target
    s = once(go=b[54]["ts"], stop=10.0, target=140.0)
    r = rules(profit_target_pct=3, best_day_pct=50)
    got = pa.simulate([leg(s, b)], r, settings(), b[52]["ts"])
    assert got["status"] == "running" and got["best_day"]["share_pct"] == 100.0 and got["best_day"]["held_bars"] > 0
    assert pa.simulate([leg(s, b)], rules(profit_target_pct=3), settings(), b[52]["ts"])["status"] == "passed"
    put(b, 90, high=140.0)                                   # day two: another +40, so 50% each
    s = once(go=b[54]["ts"], stop=10.0, target=140.0, go2=b[88]["ts"])
    got = pa.simulate([leg(s, b)], r, settings(), b[52]["ts"])
    assert got["status"] == "passed" and got["best_day"]["share_pct"] == 50.0
    assert got["end_ts"] == b[90]["ts"] + H


def test_target_on_closed_balance_counts_the_cost_of_closing(once):
    b = flat(80)
    for i in range(56, 80):
        put(b, i, open=150.0, high=150.0, low=150.0, close=150.0)
    s = once(go=b[54]["ts"], stop=10.0)
    r = dict(fee_bps=100, profit_target_pct=4.85)            # equity 1049, 1047.5 once closed
    assert pa.simulate([leg(s, b)], rules(**r), settings(), b[52]["ts"])["status"] == "passed"
    assert pa.simulate([leg(s, b)], rules(target_on="balance", **r), settings(), b[52]["ts"])["status"] == "running"


def test_each_leg_pays_its_own_fee(once):
    b = flat(80)
    r = rules(fee_bps=100, fees={"markets": {"BBB": 0}})
    s = once(go=b[54]["ts"], stop=10.0)
    assert pa.simulate([leg(s, b)], r, settings(), b[52]["ts"])["fees_usd"] == 1.0
    assert pa.simulate([leg(s, b, symbol="BBB")], r, settings(), b[52]["ts"])["fees_usd"] == 0.0


def test_replays_give_each_rule_set_its_own_caps(once):
    b = flat(200)
    a = rules(name="a", leverage={"classes": {"crypto": 2}})
    c = rules(name="c", leverage={"classes": {"crypto": 9}})
    rep = pa.run_replays([leg(once(go=b[54]["ts"], stop=10.0), b)], [a, c], [1.0], [None], settings(), every_days=1)
    assert [list(r["caps"].values())[0]["cap"] for r in rep["results"]] == [2, 9]


def test_a_strategy_that_reads_funding_gets_it_on_the_account(strategy_factory):
    b = flat(80)
    body = ("if position == 'flat' and candles[-1].get('funding') == 5.0:\n"
            "        return {'action': 'long', 'stop': 10.0, 'target': None}\n"
            "    return {'action': 'hold'}")
    s = strategy_factory(name="reads-funding", body=body)
    s.inputs = ["funding"]
    rows = [(c["ts"] + 60_000, 5.0 if i == 55 else 0.0) for i, c in enumerate(b)]
    r = pa.simulate([leg(s, b, funding_rows=rows)], rules(), settings(), b[52]["ts"])
    assert [p["since"] for p in r["open_positions"]] == [b[56]["ts"]]      # known in bar 55, opened at the next
    assert pa.simulate([leg(s, b)], rules(), settings(), b[52]["ts"])["open_positions"] == []


def test_an_answer_without_its_funding_is_not_kept(strategy_factory):
    from dashboard import paper_group as pg
    s = strategy_factory(name="reads-funding-too", body="return {'action': 'hold'}")
    s.inputs, s.lookback = ["funding"], 10
    b = flat(80)
    l = pg.KeptLeg(s, "AAA", b, {}, 10.0, "test", [(c["ts"] + 60_000, 1.0) for c in b[:70]])
    l.signal(60, "flat")
    l.signal(75, "flat")
    assert list(l.kept) == [(b[60]["ts"], "flat")]
