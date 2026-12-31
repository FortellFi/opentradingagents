"""Which kinds of ideas pay off (dashboard/ideas.py): each strategy once, judged by today's rules
from runs with costs charged, labelled visibly, shares pulled toward the overall share, and a
seedable suggestion that starts nothing. Made-up runs only."""
import json

import pytest

from dashboard import cli, ideas, mainrun, remote, state

COSTS = {"fee_bps": 4.0, "slippage_bps": 2.0}
GOOD = {"sharpe": 1.6, "max_drawdown_pct": 8.0, "trades": 120, "profit_factor": 1.5}
BAD_SHARPE = {"sharpe": 0.4, "max_drawdown_pct": 8.0, "trades": 120, "profit_factor": 1.5}
BAD_TWO = {"sharpe": 0.2, "max_drawdown_pct": 30.0, "trades": 120, "profit_factor": 0.9}
OOS = {"return_pct": 3.0}


def run(name, n, metrics, symbol="BTCUSDT", tf="4h", costs=COSTS, verdict="fail"):
    return {"strategy": name, "n": n, "metrics": metrics, "symbols": [symbol], "timeframe": tf,
            "costs": costs, "out_of_sample": OOS, "verdict": verdict}


def rep(runs, fronts, **kw):
    cfg = state.load_config()
    return ideas.report(runs=runs, cfg=cfg, fronts=fronts, deployments=kw.get("deployments", []),
                        journal_rows=kw.get("journal_rows", []), lesson_items=kw.get("lessons", []),
                        paper_reader=kw.get("paper_reader"))


FRONTS = {"sample-trend": {"tags": ["idea", "trend", "long-only"]},
          "sample-pullback": {"tags": ["idea", "trend", "pullback"]},
          "sample-fade": {"family": "mean reversion", "tags": ["trend"]},
          "sample-odd": {"tags": ["idea", "long-short"]},
          "sample-typo": {"family": "astrology", "tags": ["breakout"]}}


DAY = 86_400_000


def dated(r, days, end=1_000 * DAY):
    return {**r, "from_ts": end - days * DAY, "to_ts": end}


def test_each_strategy_counts_once_by_its_main_run_not_its_latest():
    runs = [dated(run("sample-trend", 1, GOOD, costs={"fee_bps": 3.5, "slippage_bps": 2.0}), 400),
            dated(run("sample-trend", 2, BAD_SHARPE, costs={"fee_bps": 10.0, "slippage_bps": 5.0}), 400),  # harsher
            dated(run("sample-trend", 3, BAD_SHARPE, costs={"fee_bps": 3.5, "slippage_bps": 2.0}), 60),    # short check
            run("sample-trend", 4, GOOD, costs={"fee_bps": 0, "slippage_bps": 0}),                         # costless
            run("sample-fade", 5, GOOD)]
    r = rep(runs, FRONTS)
    assert r["tried"] == 2 and r["passed"] == 2
    row = next(x for x in r["strategies"] if x["strategy"] == "sample-trend")
    assert row["run"] == 1 and row["passed"] is True and row["latest_run_passed"] is False
    assert "main run on BTCUSDT 4h" in row["why"] and "400 days" in row["why"]
    assert r["left_out"]["runs"] == {"no costs charged": 1, "a harsher cost check on the same market": 1,
                                     "a shorter or older run on the same market": 1}
    assert r["compared_with_latest"] == {"passed_by_main_run": 2, "passed_by_latest_run": 1,
                                         "says": r["compared_with_latest"]["says"]}
    assert "gives 1" in r["compared_with_latest"]["says"]


def test_costs_recorded_as_the_venues_win_over_typed_ones():
    venue = {"fee_bps": 5.0, "slippage_bps": 3.0, "from": {"fee_bps": "demo-exchange, --venue",
                                                            "slippage_bps": "your measured fills"}}
    typed = {"fee_bps": 1.0, "slippage_bps": 1.0, "from": {"fee_bps": "--fee-bps", "slippage_bps": "--slippage-bps"}}
    r = rep([run("sample-trend", 1, BAD_SHARPE, costs=venue), run("sample-trend", 2, GOOD, costs=typed)], FRONTS)
    row = r["strategies"][0]
    assert row["run"] == 1 and row["passed"] is False and "the venue's or measured costs" in row["why"]
    assert r["left_out"]["runs"] == {"a harsher cost check on the same market": 1}


def test_only_declared_markets_count_and_any_passing_one_passes():
    fronts = {"sample-trend": {"tags": ["trend"], "markets": ["BTCUSDT", "ETHUSDT"]}}
    runs = [run("sample-trend", 1, BAD_SHARPE, symbol="BTCUSDT"), run("sample-trend", 2, GOOD, symbol="ETHUSDT"),
            run("sample-trend", 3, GOOD, symbol="DOGEUSDT")]
    r = rep(runs, fronts)
    row = r["strategies"][0]
    assert row["passed"] and row["markets_tried"] == 2 and row["markets_passed"] == 1
    assert row["run"] == 2 and "passed on 1 of 2 markets" in row["why"]
    assert r["left_out"]["runs"] == {"a market the strategy does not declare": 1}
    assert {m["market"] for m in row["markets"]} == {"BTCUSDT 4h", "ETHUSDT 4h"}


def test_a_strategy_with_no_costed_run_is_left_out_and_counted():
    r = rep([run("sample-odd", 1, GOOD, costs={})], FRONTS)
    assert r["tried"] == 0 and r["left_out"]["strategies"] == {"no run with costs charged": 1}
    assert "Backtest one with costs first" in r["conclusion"]


def test_todays_rules_judge_every_run_not_the_saved_verdict():
    r = rep([run("sample-trend", 1, BAD_SHARPE, verdict="pass")], FRONTS)
    row = r["strategies"][0]
    assert row["saved_verdict"] == "pass" and row["passed"] is False and row["missed"] == ["sharpe_min"]
    state.set_rule("sharpe_min", 0.3)
    assert rep([run("sample-trend", 1, BAD_SHARPE)], FRONTS)["passed"] == 1


def test_labels_are_visible_and_never_silent():
    assert ideas.label(FRONTS["sample-trend"]) == {"family": "trend", "from": "tags", "how": "tag trend -> trend"}
    lab = ideas.label(FRONTS["sample-pullback"])
    assert lab["family"] == "pullback" and "also matched trend (trend)" in lab["how"]
    assert ideas.label(FRONTS["sample-fade"])["family"] == "mean_reversion"
    assert ideas.label(FRONTS["sample-fade"])["from"] == "family"
    odd = ideas.label(FRONTS["sample-odd"])
    assert odd["family"] == "other" and "no tag names a kind" in odd["how"]
    typo = ideas.label(FRONTS["sample-typo"])
    assert typo["family"] == "breakout" and "astrology is not one of the known families" in typo["how"]
    assert ideas.label(None)["family"] == "other" and "not found" in ideas.label(None)["how"]
    assert "idea" not in ideas.TAG_FAMILY and "long-only" not in ideas.TAG_FAMILY


def test_groups_by_family_asset_class_and_timeframe_with_near_misses():
    runs = [run("sample-trend", 1, BAD_SHARPE, tf="1d"), run("sample-pullback", 2, BAD_TWO, symbol="SPY"),
            run("sample-fade", 3, GOOD), run("sample-typo", 4, BAD_SHARPE, symbol="GOLD", tf="1h")]
    r = rep(runs, FRONTS)
    fam = {g["group"]: g for g in r["groups"]["family"]}
    assert fam["trend"]["near_misses"] == 1 and fam["trend"]["missed_most"] == "sharpe_min"
    assert fam["pullback"]["near_misses"] == 0
    assert {g["group"] for g in r["groups"]["asset_class"]} == {"crypto", "etf", "commodity"}
    assert {g["group"] for g in r["groups"]["timeframe"]} == {"1d", "4h", "1h"}


def test_one_of_two_does_not_read_as_half():
    runs = [run(f"sample-{i}", i, BAD_SHARPE) for i in range(40)]
    runs += [run("sample-a", 100, GOOD), run("sample-b", 101, GOOD), run("sample-c", 102, BAD_SHARPE)]
    fronts = {f"sample-{i}": {"tags": ["trend"]} for i in range(40)}
    fronts.update({"sample-a": {"tags": ["volume"]}, "sample-b": {"tags": ["seasonality"]},
                   "sample-c": {"tags": ["volume"]}})
    r = rep(runs, fronts)
    vol = next(g for g in r["groups"]["family"] if g["group"] == "volume")
    assert vol["tried"] == 2 and vol["passed"] == 1
    assert r["overall_share"] < vol["pass_share"] < 0.5
    assert vol["range"]["low"] < vol["pass_share"] < vol["range"]["high"]
    assert "too few to tell the kinds apart" in r["conclusion"]


def _many(passes_a, tried_a, passes_b, tried_b, extra_groups=0):
    runs, fronts = [], {}
    for i in range(tried_a):
        runs.append(run(f"sample-a{i}", i, GOOD if i < passes_a else BAD_SHARPE))
        fronts[f"sample-a{i}"] = {"tags": ["breakout"]}
    for i in range(tried_b):
        runs.append(run(f"sample-b{i}", 1000 + i, GOOD if i < passes_b else BAD_SHARPE, tf=f"tf{i % (extra_groups + 1)}"
                        if extra_groups else "4h"))
        fronts[f"sample-b{i}"] = {"tags": ["seasonality"]}
    return rep(runs, fronts)


def test_with_few_passes_no_group_is_named():
    r = _many(6, 20, 0, 160)
    assert r["passed"] == 6
    assert all(g["stands_out"] is None for k in r["groups"] for g in r["groups"][k])
    assert "no group is named as standing out" in r["conclusion"] and "(above)" not in r["says"]


def test_with_enough_passes_a_clear_difference_stands_out():
    r = _many(18, 30, 2, 120)
    fam = {g["group"]: g for g in r["groups"]["family"]}
    assert fam["breakout"]["stands_out"] == "above" and "breakout (above)" in r["conclusion"]
    assert "Allowing for the" in r["conclusion"]


def test_more_groups_compared_need_a_clearer_difference():
    narrow = shrunk_band(groups=1)
    wide = shrunk_band(groups=30)
    assert wide[0] < narrow[0] and wide[1] > narrow[1]


def shrunk_band(groups):
    sh = ideas.shrunk(5, 20, 0.1, groups)
    return sh["wide_low"], sh["wide_high"]


def test_after_the_backtest_paper_and_live_are_reported_only_when_enough():
    runs = [run("sample-trend", 1, GOOD)]
    deps = [{"strategy": "sample-trend", "symbol": "BTCUSDT", "mode": "paper"}]
    r = rep(runs, FRONTS, deployments=deps)
    assert r["after"]["on_paper"] == ["sample-trend"] and "add --paper" in r["after"]["says"]
    r = rep(runs, FRONTS, deployments=deps, paper_reader=lambda s, sym: {"trades": 5, "return_pct": 2.0})
    assert "too few to judge" in r["after"]["says"]
    r = rep(runs, FRONTS, deployments=deps, paper_reader=lambda s, sym: {"trades": 25, "return_pct": 2.0})
    assert "1 of 1 with 20+ paper trades made money" in r["after"]["says"]


def test_lessons_are_linked_by_id_not_copied():
    les = [{"id": "costs-eat-1m", "text": "a made-up note", "strategy": "sample-trend"}]
    r = rep([run("sample-trend", 1, GOOD)], FRONTS, lessons=les)
    g = r["groups"]["family"][0]
    assert g["lessons"] == ["costs-eat-1m"] and "a made-up note" not in json.dumps(r)


# ---------------------------------------------------------------- next

def _record():
    runs = [run(f"sample-t{i}", i, BAD_SHARPE) for i in range(12)]
    runs += [run("sample-v", 50, GOOD, tf="1h"), run("sample-m", 51, BAD_SHARPE, symbol="GOLD", tf="1d")]
    fronts = {f"sample-t{i}": {"tags": ["trend"]} for i in range(12)}
    fronts.update({"sample-v": {"tags": ["volume"]}, "sample-m": {"tags": ["momentum"]}})
    return rep(runs, fronts)


def test_next_is_seedable_and_never_an_exact_repeat():
    r = _record()
    a, b = ideas.suggest(r, seed=11, n=3), ideas.suggest(r, seed=11, n=3)
    assert a == b and len(a["suggestions"]) == 3
    seen = {(x["family"], x["asset_class"], x["timeframe"]) for x in r["strategies"]}
    picks = [(s["family"], s["asset_class"], s["timeframe"]) for s in a["suggestions"]]
    assert len(set(picks)) == 3 and not set(picks) & seen
    assert all(s["family"] != "other" and s["reason"] for s in a["suggestions"])
    assert "starts nothing" in a["says"] and "luck" in a["says"]


def test_next_draws_only_sensible_asset_class_and_timeframe_pairs():
    runs = [run("sample-t1", 1, GOOD, symbol="BTCUSDT", tf="4h"), run("sample-t2", 2, BAD_SHARPE, symbol="SPY", tf="1d")]
    r = rep(runs, {"sample-t1": {"tags": ["trend"]}, "sample-t2": {"tags": ["trend"]}})
    ok = {("crypto", "2h"), ("crypto", "4h"), ("crypto", "6h"), ("etf", "12h"), ("etf", "1d"), ("etf", "3d")}
    assert set(ideas.sensible_pairs(r["strategies"])) == ok
    for seed in range(60):
        for sgt in ideas.suggest(r, seed=seed, n=3)["suggestions"]:
            assert (sgt["asset_class"], sgt["timeframe"]) in ok
            assert sgt["pair_record"].startswith(f"{sgt['asset_class']} {sgt['timeframe']}: ")
            assert sgt["record"].startswith(ideas.word(sgt["family"]))


def test_next_leaves_a_chance_for_little_tried_kinds():
    r = _record()
    fams = {ideas.suggest(r, seed=s)["suggestions"][0]["family"] for s in range(200)}
    assert {"seasonality", "funding_positioning", "trend"} <= fams   # never tried, and the most tried


def test_next_excludes_a_family_and_needs_records():
    r = _record()
    assert all(ideas.suggest(r, seed=s, exclude=["volume"])["suggestions"][0]["family"] != "volume"
               for s in range(30))
    empty = ideas.suggest(rep([], FRONTS), seed=1)
    assert empty["ok"] is False and not empty["suggestions"]


def test_next_changes_nothing_on_disk(strat_home):
    before = {p.name: p.read_bytes() for p in strat_home.iterdir() if p.is_file()}
    ideas.suggest(_record(), seed=3, n=2)
    after = {p.name: p.read_bytes() for p in strat_home.iterdir() if p.is_file()}
    assert before == after


# ---------------------------------------------------------------- CLI and routes

def test_cli_report_and_next(strat_home, capsys):
    (strat_home / state.RUNS).write_text(json.dumps(run("sample-trend", 1, GOOD)) + "\n")
    cli.main(["ideas"])
    out = json.loads(capsys.readouterr().out)
    assert out["tried"] == 1 and out["strategies"] is None and "--full" in out["hint"]
    cli.main(["ideas", "--full"])
    assert json.loads(capsys.readouterr().out)["strategies"][0]["family"] == "other"   # no strategy.md here
    cli.main(["ideas", "next", "--seed", "5"])
    assert json.loads(capsys.readouterr().out)["seed"] == 5


def test_cli_next_with_nothing_on_record_names_the_next_step(strat_home, capsys):
    cli.main(["ideas", "next", "--seed", "1"])
    out = json.loads(capsys.readouterr().out)
    assert "backtest" in out["error"]


def test_routes_are_read_only_gets(api, strat_home):
    (strat_home / state.RUNS).write_text(json.dumps(run("sample-trend", 1, GOOD)) + "\n")
    code, r = api("/api/ideas")
    assert code == 200 and r["tried"] == 1
    code, r = api("/api/ideas/next?seed=4&n=2")
    assert code == 200 and r["seed"] == 4 and len(r["suggestions"]) == 2
    code, r = api("/api/ideas/next?seed=x")
    assert code == 400
    for path in ("/api/ideas", "/api/ideas/next"):
        assert remote.GET_RIGHTS[path] == "view" and path not in remote.POST_RIGHTS


def test_an_old_harsher_run_without_a_cost_source_never_beats_the_usual_one():
    def run(n, fee, slip, src, ret):
        return {"strategy": "sample-trend", "n": n, "symbols": ["ZEPH"], "timeframe": "4h", "bars": 5000,
                "from_ts": 0, "to_ts": 86_400_000 * 800, "metrics": {"trades": 100, "return_pct": ret},
                "costs": {"fee_bps": fee, "slippage_bps": slip, **({"from": src} if src else {})}}
    old = run(1, 10.0, 5.0, None, 15.0)
    usual = run(2, 3.5, 2.0, {"fee_bps": "--fee-bps", "slippage_bps": "--slippage-bps"}, 42.0)
    main, _ = ideas.main_runs([old, usual], ["ZEPH"])
    assert [m["run"]["n"] for m in main] == [2]
    venue = run(3, 3.5, 3.9, {"fee_bps": "demo-exchange, --venue"}, 40.0)
    assert ideas.main_runs([old, usual, venue], ["ZEPH"])[0][0]["run"]["n"] == 3


def test_the_run_that_counts_is_chosen_in_one_place():
    """``mainrun`` decides; this report only adds why the other runs were left out."""
    cost = {"fee_bps": 4.0, "slippage_bps": 2.0}
    plain, open_cost = dated(run("sample-trend", 1, GOOD), 400), dated(run("sample-trend", 2, BAD_SHARPE, costs={**cost, "open_stop": {"extra_r": 0.25}}), 400)
    runs = [plain, open_cost, run("sample-trend", 3, GOOD, costs={}), {**run("sample-trend", 4, GOOD), "metrics": None}]
    mains, left = ideas.main_runs(runs, ["BTCUSDT"])
    assert mains == mainrun.main_runs(runs, ["BTCUSDT"]) and [m["run"]["n"] for m in mains] == [2]   # equal costs: the truer one
    assert left == {"a shorter or older run on the same market": 1, "no costs charged": 1, "no results recorded": 1}
    assert ideas.MAIN_RULE.startswith(mainrun.MAIN_RULE) and not hasattr(ideas, "per_side_bps")
