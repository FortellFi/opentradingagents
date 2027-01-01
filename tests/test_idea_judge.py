"""The judge of Auto ideas: what a test keeps apart, what the numbers mean and what ends an idea."""
import io
import json
import math
import random
import sys

import pytest

from dashboard import data, idea_judge as J, spec, state

H4, DAY = 4 * 3_600_000, 86_400_000
NOW = 1_780_000_000
CUT = J.sealed_from(NOW)
GOAL = {"make_usd": 200.0, "left_to_make": 200.0, "lose_usd": 100.0, "left_to_lose": 100.0, "risk_usd": 8.0, "max_open": 3}


def trades(n, avg, sd=1.1, symbols=("AAA", "BBB", "CCC", "DDD"), seed=1, cost=0.08, days=600, start=None, hold=2):
    """``n`` trades with exactly this average after costs, spread over ``days`` before the sealed part."""
    rng = random.Random(seed)
    rs = [rng.gauss(0, sd) for _ in range(n)]
    off = avg - sum(rs) / n
    first = CUT - days * DAY if start is None else start
    out = []
    for i, r in enumerate(rs):
        at = first + i * days * DAY // n
        out.append({"symbol": symbols[i % len(symbols)], "side": rng.choice(("long", "short")), "entry_ts": at,
                    "exit_ts": at + hold * DAY, "r": r + off, "gross_r": r + off + cost, "cost_r": cost, "stop_pct": 3.0})
    return out


def result_of(ts, neff=4.0, sealed=False, days=600, **more):
    syms = sorted({t["symbol"] for t in ts}) or ["AAA"]
    first = CUT if sealed else CUT - days * DAY
    return {"trades": ts, "n_eff": {"markets": len(syms), "n_eff": min(neff, len(syms))}, "sealed": sealed, "sealed_from": CUT,
            "from_ts": first, "to_ts": first + days * DAY, "markets": {s: {"bars": 1000} for s in syms}, "skipped": [], **more}


def verdict(ts, goal=GOAL, running=None, **kw):
    return J.judge(result_of(ts, **kw), goal, running, paths=200)


# ------------------------------------------------------------ what ends an idea

def test_a_good_idea_is_a_candidate_with_everything_the_page_needs():
    v = verdict(trades(400, 0.2))
    assert (v["state"], v["cause"]) == ("candidate", None) and all(m["ok"] for m in v["measures"])
    assert set(v) >= {"state", "cause", "measures", "info", "avg_r", "avg_r_low", "cost_r", "gross_r", "drop_r", "drop_usd",
                      "trades", "independent_trades", "markets", "separate_markets", "goal", "luck"}
    assert set(v["goal"]) >= {"no_edge", "now", "with_idea", "months", "says"} and set(v["luck"]) == {"one_in", "says"}
    assert v["avg_r"] == 0.2 and v["gross_r"] == pytest.approx(0.28) and 0 < v["avg_r_low"] < 0.2
    assert v["drop_usd"] == pytest.approx(v["drop_r"] * 8, abs=0.05)
    assert v["goal"]["now"] is None and v["goal"]["with_idea"] > v["goal"]["no_edge"] and v["goal"]["months"] > 0
    assert 0 < v["goal"]["expected_r"] < 0.2
    json.dumps(v)


def test_the_cause_comes_from_before_and_after_costs():
    assert verdict(trades(400, -0.10, cost=0.05))["cause"] == "no_edge"      # nothing before costs either
    assert verdict(trades(400, -0.02, cost=0.10))["cause"] == "costs"        # costs took it
    v = verdict(trades(400, 0.004))
    assert v["cause"] == "no_edge" and v["avg_r_low"] < 0                      # too small to tell from luck
    assert verdict(trades(400, -0.10, cost=0.05))["goal"] is None


def test_no_edge_is_not_filed_as_too_few_trades():
    few = J.MIN_SEPARATE - 5
    assert verdict(trades(few, -0.3, cost=0.05))["cause"] == "no_edge"
    assert verdict(trades(few, 0.5))["cause"] == "too_few_trades"
    assert verdict(trades(4, -0.3, cost=0.05))["cause"] == "too_few_trades"   # four trades cannot say why
    v = verdict([])
    assert (v["state"], v["cause"], v["trades"], v["avg_r_low"]) == ("dropped", "too_few_trades", 0, None)
    json.dumps(v)


def test_trades_count_by_really_separate_markets():
    ts = trades(J.MIN_SEPARATE * 2, 0.5)
    assert verdict(ts, neff=4.0)["independent_trades"] == J.MIN_SEPARATE * 2
    v = verdict(ts, neff=1.2)
    assert v["independent_trades"] == round(J.MIN_SEPARATE * 2 * 1.2 / 4) and v["cause"] == "too_few_trades"


def test_a_result_that_lives_from_one_market_fails():
    good, bad = trades(120, 1.2, symbols=("AAA",)), trades(300, -0.02, symbols=("BBB", "CCC", "DDD"), seed=2)
    v = verdict(sorted(good + bad, key=lambda t: t["entry_ts"]))
    assert v["avg_r"] > 0.2 and v["cause"] == "one_market"
    assert verdict(trades(400, 0.3, symbols=("AAA",)))["cause"] == "one_market"      # one market can never show it


def test_trades_of_one_week_are_not_many_proofs():
    """The same results at the same time in every market are one result; spread out they are many."""
    one = trades(60, 0.1, symbols=("AAA",), days=600)
    many = [{**t, "symbol": s} for t in one for s in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF")]
    assert J.spread(many) == pytest.approx(J.spread(one), rel=0.02)
    assert J.spread(trades(360, 0.1)) < 0.6 * J.spread(many)


# ------------------------------------------------------------ the drop

def test_drop_in_r_and_dollars_against_the_room_now_and_in_all():
    ts = trades(400, 0.2)
    v = verdict(ts, goal={**GOAL, "left_to_lose": 64.0})
    says = v["info"][0]
    assert f"{J.usd(v['drop_usd'])} at $8 a trade" in says and "$64 now" in says and "$100 in all" in says
    if v["drop_usd"] > 64:
        assert v["fits_at_usd"] * v["drop_r"] <= 64.0 and "would have ended the account" in says


def test_the_room_of_the_first_day_decides_and_todays_is_said():
    goal = {"risk_usd": 7.0, "lose_usd": 50.0, "left_to_lose": 8.0, "make_usd": None, "left_to_make": None, "max_open": 6}
    tested = {"trades": [], "markets": {}}

    def said(g):
        out = {"info": [], "drop_usd": 21.0, "drop_r": 3.0, "avg_r": 0.2, "markets": {}, "separate_markets": 1, "trades": 0}
        J._facts(out, tested, g)
        return out
    from dashboard.goals import from_the_start
    near = said(goal)
    assert near["fits_at_usd"] == 2.66 and "can lose $8 now" in near["info"][0]
    first = said(from_the_start(goal))
    assert "fits_at_usd" not in first and "can lose $50 from its start, and has $8 of it left today" in first["info"][0]


def test_too_large_a_size_is_a_drop_too_big():
    v = verdict(trades(400, 0.12), goal={**GOAL, "risk_usd": 50.0, "left_to_make": 1000.0, "make_usd": 1000.0})
    assert v["cause"] == "drop_too_big" and v["measures"][-2]["key"] == "drop" and v["measures"][-2]["got"] > 0.5


def test_drop_of_counts_closed_results_in_time():
    rows = [{"exit_ts": i, "r": r} for i, r in ((3, -2.0), (1, 1.0), (2, -1.0), (4, 5.0), (5, -1.0))]
    assert J.drop_of(rows) == 3.0 and J.drop_of([]) == 0.0
    assert J.drop_of([{"exit_ts": 1, "r": 2.0}, {"exit_ts": 1, "r": -2.0}]) == 0.0      # the same moment is one step


def test_played_keeps_the_open_trade_limit_and_one_trade_per_market():
    t = [{"symbol": s, "entry_ts": a, "exit_ts": b, "r": 0} for s, a, b in
         (("AAAUSDT", 0, 10), ("AAA", 1, 5), ("BBB", 2, 9), ("CCC", 3, 9), ("DDD", 9, 12))]
    assert [x["symbol"] for x in J.played(t, 2)] == ["AAAUSDT", "BBB", "DDD"]
    assert [x["symbol"] for x in J.played(t, None)] == ["AAAUSDT", "BBB", "CCC", "DDD"]
    both = [{"symbol": "NEW", "entry_ts": 0, "exit_ts": 5, "r": 0, "new": True}, {"symbol": "OLD", "entry_ts": 0, "exit_ts": 5, "r": 0}]
    assert [x["symbol"] for x in J.played(both, 1)] == ["OLD"]      # what runs comes first


# ------------------------------------------------------------ the goal

def test_no_edge_reaches_the_goal_as_a_fair_game_does():
    """+25R before -12.5R with an average of zero: 1 of 3."""
    got = J.play(trades(800, 0.0, hold=0), ((CUT - 600 * DAY) // DAY, CUT // DAY), {**GOAL, "max_open": None}, [], 0.05, paths=1500)
    assert got["no_edge"]["chance"] == pytest.approx(1 / 3, abs=0.05)


def test_overlap_in_time_counts():
    """An idea that repeats what runs, at the same moments, helps less than one that is on its own."""
    run = [{**t, "strategy": "sample-trend"} for t in trades(300, 0.12, symbols=("RRR", "SSS", "TTT"), seed=7)]
    same = [{**t, "symbol": "X" + t["symbol"]} for t in run]
    apart = trades(300, 0.12, symbols=("XRRR", "XSSS", "XTTT"), seed=8)
    goal = {**GOAL, "max_open": None, "left_to_make": 320.0}
    a, b = (verdict(ts, goal=goal, running=run)["goal"] for ts in (same, apart))
    assert a["now"] == b["now"] and a["with_idea"] < b["with_idea"]


def test_a_full_account_leaves_no_place_for_the_idea():
    first = CUT - 600 * DAY
    run = [{"strategy": "s", "symbol": f"R{i}", "entry_ts": first - DAY + i, "exit_ts": CUT, "r": 0.1, "side": "long"} for i in range(3)]
    run += [{"strategy": "s", "symbol": "R9", "entry_ts": first, "exit_ts": first + 1, "r": 0.1, "side": "long"}]
    got = J.play(trades(200, 0.3), (first // DAY, CUT // DAY), GOAL, J.history(run), 0.05, paths=20)
    assert got["taken"] == 0


def test_what_runs_with_too_few_shared_days_is_said():
    run = [{**t, "strategy": "s"} for t in trades(60, 0.1, symbols=("RRR",), days=60, start=CUT + 10 * DAY)]
    v = verdict(trades(400, 0.2), running=run)
    assert v["goal"]["now"] is not None and "too few days" in v["goal"]["says"]


def test_an_idea_that_makes_the_goal_no_likelier_does_not_fit(monkeypatch):
    end = {"chance": 0.5, "lost": 0.3, "months": 6.0}
    monkeypatch.setattr(J, "play", lambda *a, **k: {"mode": "reach", "no_edge": end, "now": end, "with_idea": end, "shared_days": True, "taken": 1})
    run = [{**t, "strategy": "s"} for t in trades(60, 0.1)]
    assert verdict(trades(400, 0.2), running=run)["cause"] == "does_not_fit"
    monkeypatch.setattr(J, "play", lambda *a, **k: {"mode": "reach", "no_edge": end, "now": end, "with_idea": {**end, "months": 4.0},
                                                    "shared_days": True, "taken": 1})
    assert verdict(trades(400, 0.2), running=run)["state"] == "candidate"      # as likely, but sooner


def test_without_an_amount_growth_against_the_drop_decides():
    v = verdict(trades(400, 0.2), goal={**GOAL, "make_usd": None, "left_to_make": None, "left_to_lose": 320.0})
    assert v["goal"]["mode"] == "grow" and v["state"] == "candidate" and v["goal"]["year"]["with_idea"]["ratio"] > 0
    bare = verdict(trades(400, 0.2), goal={"left_to_make": None, "left_to_lose": None, "risk_usd": None, "max_open": None})
    assert bare["state"] == "candidate" and bare["drop_usd"] is None and "$1 a trade" in bare["goal"]["says"]
    assert "drop" not in [m["key"] for m in bare["measures"]]


def test_an_account_with_no_room_left_takes_nothing():
    v = verdict(trades(400, 0.2), goal={**GOAL, "left_to_lose": 0})
    assert v["cause"] == "does_not_fit" and v["goal"] is None


def test_the_same_input_gives_the_same_verdict():
    assert verdict(trades(300, 0.1)) == verdict(trades(300, 0.1))


def test_careful_pulls_more_when_less_is_known():
    assert 0 < J.careful(0.2, 0.2) < J.careful(0.2, 0.05) < 0.2 and J.careful(0.2, math.inf) == 0.0


def test_history_reads_seconds_and_leaves_out_what_is_not_finished():
    rows = [{"entry_ts": 1_700_000_000, "exit_ts": 1_700_086_400, "r": 1}, {"entry_ts": None, "exit_ts": 5, "r": 1},
            {"entry_ts": 1_700_000_000, "exit_ts": 1_700_086_400, "r": None},
            {"entry_ts": 1_700_000_000_000, "exit_ts": 1_700_086_400_000, "r": 1, "exit_reason": "end"}]
    assert [t["entry_ts"] for t in J.history(rows)] == [1_700_000_000_000] and J.history(None) == []


# ------------------------------------------------------------ the sealed part

def test_sealed_from_is_the_newest_183_days():
    assert CUT % DAY == 0 and NOW * 1000 - CUT == pytest.approx(183 * DAY, abs=DAY)


def test_the_sealed_verdicts():
    n = J.MIN_SEALED * 10
    kw = {"sealed": True, "days": 183}
    held = verdict(trades(n, 0.4, start=CUT, days=180), **kw)
    assert (held["state"], held["sealed"], held["cause"]) == ("candidate", "held", None)
    failed = verdict(trades(n, -0.3, start=CUT, days=180), **kw)
    assert (failed["state"], failed["sealed"], failed["cause"]) == ("dropped", "failed", "sealed_failed")
    few = verdict(trades(J.MIN_SEALED - 2, -0.3, start=CUT, days=180), **kw)
    assert (few["state"], few["sealed"], few["cause"]) == ("candidate", "too_few", None)
    assert "no pass and no fail" in few["info"][0]


def candles(n=1600, start=None, seed=3, price=100.0):
    rng, out = random.Random(seed), []
    start = CUT - 1000 * H4 if start is None else start
    for i in range(n):
        o, price = price, price * math.exp(rng.gauss(0, 0.012))
        out.append({"ts": start + i * H4, "open": o, "high": max(o, price) * 1.004, "low": min(o, price) * 0.996, "close": price, "volume": 1.0})
    return out


SIGNAL = '''
def generate(candles, params, position):
    c = candles[-1]
    n = int(c["ts"] // 14400000)
    if position == "flat" and n % 12 == 0:
        d = 1 if n % 24 else -1
        return {"action": "long" if d > 0 else "short", "stop": c["close"] * (1 - 0.02 * d), "target": c["close"] * (1 + 0.03 * d)}
    return {"action": "hold"}
'''


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path))
    prices = {s: candles(seed=i) for i, s in enumerate(("AAAUSDT", "BBBUSDT", "CCCUSDT"))}
    asked = []

    def load(source, sym, tf, bars, closed_only=True):
        asked.append(sym)
        if sym not in prices:
            raise ValueError(f"{sym} is not known")
        return prices[sym][-bars:]
    monkeypatch.setattr(data, "load", load)
    monkeypatch.setattr(J, "sealed_from", lambda now=None: CUT)
    write("box-fade")
    return {"path": tmp_path, "prices": prices, "asked": asked}


def write(name, code=SIGNAL):
    d = spec.user_dir() / name
    d.mkdir(parents=True)
    (d / "strategy.md").write_text(f"---\nname: {name}\nversion: 0.1.0\nauthor: tester\ntimeframe: 4h\nmarkets: [AAAUSDT]\nlookback: 60\n"
                                   "risk: {risk_per_trade_pct: 1.0, max_leverage: 1.0, allow_short: true}\n---\n\nSample idea.\n")
    (d / "signal.py").write_text(code)


ALL = ["AAAUSDT", "BBBUSDT", "CCCUSDT"]


def test_the_first_test_never_sees_a_sealed_candle(home):
    seen = J.test("box-fade", ALL, "binance", "4h", 1600, GOAL, [])
    assert seen["trades"] and max(t["exit_ts"] for t in seen["trades"]) < CUT
    assert all(m["to_ts"] <= CUT for m in seen["markets"].values()) and seen["sealed_from"] == CUT
    for cs in home["prices"].values():          # whatever happens after the line changes nothing before it
        for c in cs:
            if c["ts"] >= CUT:
                c.update(open=1.0, high=9e9, low=0.1, close=2.0)
    assert J.test("box-fade", ALL, "binance", "4h", 1600, GOAL, [])["trades"] == seen["trades"]


def test_the_sealed_test_needs_its_opening_and_trades_only_the_sealed_part(home):
    with pytest.raises(ValueError, match="opened first"):
        J.test("box-fade", ALL, "binance", "4h", 1600, GOAL, [], sealed=True)
    J.open_sealed("box-fade", "p1")
    got = J.test("box-fade", ALL, "binance", "4h", 1600, GOAL, [], sealed=True)
    assert got["trades"] and min(t["entry_ts"] for t in got["trades"]) >= CUT and got["from_ts"] == CUT
    assert J.judge(got, GOAL)["sealed"] in ("held", "failed", "too_few")


@pytest.mark.parametrize("stop_bps", [None, 30.0])
def test_costs_are_taken_back_out_of_every_trade_exactly(home, stop_bps):
    """Before costs less costs is after costs, and before costs is what the same trade makes in a run that is free."""
    s, cs = spec.get("box-fade"), home["prices"]["AAAUSDT"]
    charged = {"fee_bps": 9.0, "slippage_bps": 4.0, "stop_slippage_bps": stop_bps}
    from dashboard import backtest
    before = [c for c in cs if c["ts"] + H4 <= CUT]
    raw = backtest.run(s, before, fee_bps=9.0, slippage_bps=4.0, funding_bps=2.0, stop_slippage_bps=stop_bps, wf_blocks=0)["trades"]
    free = {t["entry_ts"]: t for t in backtest.run(s, before, wf_blocks=0)["trades"]}
    rows = [J._finished(t, charged) for t in raw]
    same = [(x, t, free[t["entry_ts"]]) for x, t in zip(rows, raw) if t["exit_ts"] == free.get(t["entry_ts"], {}).get("exit_ts")]
    assert any(t["exit_reason"] in backtest.STOP_REASONS for _, t, _ in same)
    assert len(same) > 20 and all(x["cost_r"] > 0 for x in rows)
    for x, t, f in same:
        assert x["gross_r"] * abs(t["pnl"] / t["r"]) / t["qty"] == pytest.approx(f["pnl"] / f["qty"], rel=1e-3, abs=1e-3)
        assert x["gross_r"] - x["cost_r"] == pytest.approx(x["r"], abs=3e-5)


def test_the_account_named_by_the_goal_pays_its_own_costs(home):
    a = J.test("box-fade", ALL, "binance", "4h", 1600, {**GOAL, "connection": None})
    state.write_json("connections.json", {"demo-exchange": {"kind": "fortell"}})
    b = J.test("box-fade", ALL, "binance", "4h", 1600, {**GOAL, "connection": "demo-exchange"})
    assert b["markets"]["AAAUSDT"]["costs"]["venue"] == "fortell"
    assert J.judge(b, GOAL)["cost_r"] < J.judge(a, GOAL)["cost_r"]


def test_a_market_without_prices_is_left_out_and_said(home):
    got = J.test("box-fade", [*ALL, "NOPE"], "binance", "4h", 1600, GOAL)
    assert set(got["markets"]) == set(ALL) and got["skipped"][0]["symbol"] == "NOPE"
    assert any("NOPE" in line for line in J.judge(got, GOAL)["info"])
    with pytest.raises(ValueError):
        J.test("box-fade", ["NOPE", "NADA"], "binance", "4h", 1600, GOAL)
    with pytest.raises(ValueError, match="4h"):
        J.test("box-fade", ALL, "binance", "1d", 1600, GOAL)


def test_one_opening_for_each_code_under_any_name(home):
    row = J.open_sealed("box-fade", "p1")
    assert (row["n"], row["plan"], row["strategy"]) == (1, "p1", "box-fade")
    with pytest.raises(J.AlreadyOpened, match="box-fade"):
        J.open_sealed("box-fade", "p2")
    write("gap-go")
    with pytest.raises(J.AlreadyOpened):
        J.open_sealed("gap-go", "p3")
    write("atr-breakout", SIGNAL.replace("% 12", "% 15"))
    assert J.open_sealed("atr-breakout", None)["n"] == 2 and len(J.openings()) == 2


def test_a_broken_record_of_openings_opens_nothing(home):
    J.open_sealed("box-fade", "p1")
    with open(home["path"] / J.FILE, "a") as f:
        f.write('{"code": ')
    write("atr-breakout", SIGNAL.replace("% 12", "% 15"))
    with pytest.raises(ValueError, match="cannot be read"):
        J.open_sealed("atr-breakout", "p2")


def test_the_child_answers_in_json_also_when_it_fails(home, monkeypatch, capsys):
    ask = {"name": "box-fade", "markets": ALL, "source": "binance", "timeframe": "4h", "bars": 1600, "goal": GOAL}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(ask)))
    J.child()
    assert json.loads(capsys.readouterr().out)["trades"]
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({**ask, "name": "nope"})))
    J.child()
    assert "unknown strategy" in json.loads(capsys.readouterr().out)["error"]


def test_what_runs_comes_from_the_newest_saved_backtest(home, monkeypatch):
    from dashboard import deployments
    monkeypatch.setattr(deployments, "summary", lambda: [
        {"strategy": "box-fade", "symbol": "AAAUSDT", "trading_on": ["demo-exchange"]},
        {"strategy": "gap-go", "symbol": "BBBUSDT", "trading_on": ["other"]}])
    t = {"side": "long", "entry_ts": 1_700_000_000_000, "exit_ts": 1_700_086_400_000, "exit_reason": "stop"}
    state.record_run("box-fade", symbols=["AAAUSDT"], trades=[{**t, "r": -1.0}])
    state.record_run("box-fade", symbols=["AAAUSDT"], trades=[{**t, "r": 2.0}])
    state.record_run("box-fade", symbols=["ZZZ"], trades=[{**t, "r": 9.0}])
    got = J.running_on("demo-exchange")
    assert [x["r"] for x in got] == [2.0] and got[0]["strategy"] == "box-fade" and J.history(got)
    assert J.running_on(None) == []


def test_growing_without_any_drop_is_the_best_there_is_and_not_a_misfit():
    """Rules that never lost: nothing to divide by, so the ratio was 0 and the idea "did not fit"."""
    trades = [{"symbol": f"M{i % 3}", "side": "long", "entry_ts": i * J.DAY_MS, "exit_ts": (i + 1) * J.DAY_MS, "r": 1.0, "gross_r": 1.1, "cost_r": 0.1,
               "stop_pct": 3.0} for i in range(200)]
    tested = {"trades": trades, "n_eff": {"markets": 3, "n_eff": 3.0}, "from_ts": 0, "to_ts": 201 * J.DAY_MS, "sealed": False,
              "markets": {f"M{i}": {} for i in range(3)}}
    v = J.judge(tested, {"risk_usd": 5.0, "left_to_lose": 100.0, "lose_usd": 100.0}, None, 50)
    assert (v["state"], v["cause"]) == ("candidate", None), v["measures"]
    goal = next(m for m in v["measures"] if m["key"] == "goal")
    assert goal["got"] is None and goal["shown"] == "no drop at all" and v["luck"]["one_in"] > 1000
    assert J._worth({"ratio": None, "gain_usd": 5.0}) > J._worth({"ratio": 9.0, "gain_usd": 50.0})
