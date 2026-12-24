"""The nearby-settings robustness check (dashboard/nearby.py) and its wiring into the CLI and
the detail page.

The check must never change a verdict, never record its neighbour runs, never count them as
tried variants, and never name a "best" setting. Without the flag the output and the saved
run are exactly as before. The neighbour rules are checked on hand values; the labels at their
exact boundaries; the page card in node, including a hostile parameter name.
"""
import json
import shutil
import subprocess
import textwrap

import pytest

from conftest import make_candles
from dashboard import backtest, cli, data, nearby, spec, state

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"


# ------------------------------------------------------------------ neighbour rules

def _vals(params):
    to_try, not_checked = nearby.neighbours(params)
    return [(n["param"], n["pct"], n["value"]) for n in to_try], not_checked


def _values(params):
    return [n["value"] for n in nearby.neighbours(params)[0]]


def test_integer_nudges_stay_integers_rounded_normally():
    to_try, _ = nearby.neighbours({"k": 10})
    assert [n["value"] for n in to_try] == [8, 9, 11, 12]        # sorted low to high by value
    assert all(isinstance(n["value"], int) for n in to_try)
    # the saved change is the REAL change, as a whole percent
    assert {n["value"]: n["change_pct"] for n in to_try} == {8: -20, 9: -10, 11: 10, 12: 20}


def test_small_integers_move_at_least_one_and_merge_colliding_steps():
    # round(value*(1+step)), minimum move of one, duplicates merge, never below 1
    assert _values({"k": 2}) == [1, 3]           # +-10% round to 2, pushed to 1 and 3; +-20% merge in
    assert _values({"k": 5}) == [4, 6]           # +-10% round to the same 4 and 6 as +-20%
    assert _values({"k": 10}) == [8, 9, 11, 12]
    assert _values({"k": 1}) == [2]              # down clamps to 1 (dropped); both up steps merge to 2
    for k in (1, 2, 3, 5, 10):
        assert all(v >= 1 for v in _values({"k": k}))
    # the real change is honest even when the nominal step was bigger: 2 -> 1 is -50%, not -20%
    chg = {n["value"]: n["change_pct"] for n in nearby.neighbours({"k": 2})[0]}
    assert chg == {1: -50, 3: 50}


def test_float_nudges_keep_precision_and_sign():
    to_try = nearby.neighbours({"x": 2.5})[0]
    assert [n["value"] for n in to_try] == [2.0, 2.25, 2.75, 3.0]
    assert all(isinstance(n["value"], float) for n in to_try)
    assert {n["value"]: n["change_pct"] for n in to_try} == {2.0: -20, 2.25: -10, 2.75: 10, 3.0: 20}


def test_negative_values_keep_their_sign():
    vals = _values({"x": -5})
    assert all(v < 0 for v in vals)
    assert set(vals) == {-4, -6}                 # magnitude varied, sign kept, collisions merged


def test_zero_has_no_scale_and_is_listed_not_checked():
    to_try, not_checked = _vals({"z": 0})
    assert to_try == []
    assert not_checked and not_checked[0]["param"] == "z" and "0" in not_checked[0]["reason"]


def test_non_finite_is_listed_not_checked():
    _, not_checked = _vals({"bad": float("inf")})
    assert not_checked and not_checked[0]["param"] == "bad"


def test_bools_strings_none_and_lists_are_skipped_silently():
    to_try, not_checked = _vals({"flag": True, "name": "x", "nothing": None, "lst": [1, 2]})
    assert to_try == [] and not_checked == []


def test_duplicates_and_the_original_are_dropped():
    # a value where two nudges would round to the same integer still yields distinct neighbours
    vals = [v for _, _, v in _vals({"k": 5})[0]]
    assert len(vals) == len(set(vals))
    assert 5 not in vals


# ------------------------------------------------------------------ labels at the boundaries

def test_label_boundaries_are_exact():
    assert nearby._label(8, 10) == "steady"       # 0.80 exactly
    assert nearby._label(79, 100) == "mixed"      # just under 0.80
    assert nearby._label(5, 10) == "mixed"        # 0.50 exactly
    assert nearby._label(49, 100) == "fragile"    # just under 0.50
    assert nearby._label(0, 4) == "fragile"
    assert nearby._label(0, 0) is None


# ------------------------------------------------------------------ check() behaviour

def _rules():
    return {"sharpe_min": 1.0, "max_drawdown_pct": 50.0, "trades_min": 1, "profit_factor_min": 1.0}


def _metrics(ret, sharpe, trades=50, pf=1.5, dd=5.0):
    return {"return_pct": ret, "sharpe": sharpe, "trades": trades, "profit_factor": pf,
            "max_drawdown_pct": dd}


def test_check_counts_held_and_labels_steady():
    base = _metrics(12.0, 1.2)

    def run_fn(p):               # every neighbour of k=10 (8,9,11,12) still makes money
        return _metrics(10.0, 1.0)
    r = nearby.check({"k": 10}, base, run_fn, _rules())
    assert r["has_edge"] and r["label"] == "steady"
    assert r["base_passes"] is True            # base clears the (loose) rules here
    assert r["counts"] == {"held": 4, "ran": 4, "could_not_run": 0, "no_effect": 0, "held_pass": 4}
    assert r["weakest_param"] is None
    assert "4 of 4" in r["says"] and "not proof" in r["says"]


def test_held_pass_is_only_counted_when_the_base_itself_passes():
    # base makes money with steadiness (so it has an edge to test) but fails a pass rule:
    # trades_min 80 with only 50 trades. The "also clear your pass rules" count must be withheld.
    strict = {"sharpe_min": 1.0, "max_drawdown_pct": 50.0, "trades_min": 80, "profit_factor_min": 1.0}
    base = _metrics(12.0, 1.2, trades=50)
    r = nearby.check({"k": 10}, base, lambda p: _metrics(10.0, 1.0, trades=50), strict)
    assert r["has_edge"] and r["base_passes"] is False
    assert r["counts"]["held_pass"] is None
    assert "pass rules" not in r["says"]


def test_check_fragile_names_the_weakest_parameter():
    base = _metrics(12.0, 2.0)

    def run_fn(p):
        # k holds (money, steadiness kept); m collapses (loses money)
        if "k" in p and p["k"] != 10:
            return _metrics(5.0, 1.5)
        return _metrics(-3.0, 0.1)
    r = nearby.check({"k": 10, "m": 100}, base, run_fn, _rules())
    assert r["label"] in ("mixed", "fragile")
    assert r["weakest_param"] == "m"


def test_a_neighbour_that_raises_is_kept_as_could_not_run_and_does_not_abort():
    base = _metrics(12.0, 1.2)
    calls = []

    def run_fn(p):
        calls.append(p["k"])
        if p["k"] == 8:
            raise RuntimeError("signal blew up on this value")
        return _metrics(10.0, 1.0)
    r = nearby.check({"k": 10}, base, run_fn, _rules())
    assert r["counts"]["ran"] == 3 and r["counts"]["could_not_run"] == 1
    assert len(calls) == 4            # it did not abort; every neighbour was attempted
    cells = r["rows"][0]["cells"]
    bad = [c for c in cells if not c["ran"]][0]
    assert "blew up" in bad["reason"]


def test_losing_base_has_no_edge_to_test():
    for base in (_metrics(-1.0, 1.2), _metrics(5.0, 0.0), _metrics(5.0, None)):
        r = nearby.check({"k": 10}, base, lambda p: _metrics(9.0, 1.0), _rules())
        assert r["has_edge"] is False and r["label"] is None
        assert "no edge" in r["says"]


def test_no_numeric_parameters_says_so():
    r = nearby.check({"flag": True, "name": "x"}, _metrics(12.0, 1.2),
                     lambda p: _metrics(9.0, 1.0), _rules())
    assert r["has_edge"] and r["label"] is None and "no numeric" in r["says"]


def test_check_does_not_mutate_the_callers_params():
    base = _metrics(12.0, 1.2)
    original = {"k": 10, "x": 2.5}
    snapshot = json.loads(json.dumps(original))
    nearby.check(original, base, lambda p: _metrics(9.0, 1.0), _rules())
    assert original == snapshot


def test_cap_drops_twenty_percent_steps_first_then_caps_whole_parameters():
    base = _metrics(12.0, 1.2)
    params = {f"p{i}": 100 for i in range(10)}        # 10 params * 4 = 40 neighbours
    r = nearby.check(params, base, lambda p: _metrics(9.0, 1.0), _rules(), max_runs=20)
    # 20% steps dropped first → 20 ten-percent neighbours remain, which fits exactly
    assert any("20%" in n for n in r["notes"])
    assert all(abs(c["pct"]) == 10 for row in r["rows"] for c in row["cells"])
    assert r["counts"]["ran"] == 20


def test_cap_names_parameters_it_could_not_check():
    base = _metrics(12.0, 1.2)
    params = {f"p{i}": 100 for i in range(10)}
    r = nearby.check(params, base, lambda p: _metrics(9.0, 1.0), _rules(), max_runs=6)
    capped = [x["param"] for x in r["not_checked"]]
    assert capped, "capped parameters must be named, never truncated silently"
    assert r["counts"]["ran"] <= 6


# ------------------------------------------------------------------ the cliff rule

def _changed(p, base_val=100):
    """The one parameter a neighbour moved, and its new value."""
    for k, v in p.items():
        if v != base_val:
            return k, v
    return None, None


def test_a_cliff_in_one_setting_downgrades_steady_to_mixed_and_names_it():
    # 90% of the moving steps hold, so the overall share alone would read steady. But one
    # setting (chan) breaks on half its own steps, so the result is mixed and chan is named.
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if k == "chan" and v in (80, 120):     # its two 20% moves lose money
            return _metrics(-2.0, 0.1)
        return _metrics(10.0, 1.0)
    r = nearby.check({"a": 100, "b": 100, "c": 100, "d": 100, "chan": 100}, base, run_fn, _rules())
    assert r["counts"]["held"] == 18 and r["counts"]["ran"] == 20
    assert r["label"] == "mixed"               # not steady, despite 0.9 overall
    assert r["breaking_params"] == ["chan"]
    assert r["weakest_params"] == []           # the sentence already names chan, so no "Weakest:"
    assert "small changes to chan break it" in r["says"]
    assert "Weakest" not in r["says"]


def test_a_setting_failing_exactly_half_of_its_own_steps_breaks():
    # x: two steps raise, and one of the two that ran fails -> 1 of 2 is half -> breaks.
    # y: two of four moving steps fail -> 2 of 4 is half -> breaks. hold: all four hold.
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if k == "x" and v in (80, 120):
            raise RuntimeError("x could not run here")
        if k == "x" and v == 90:
            return _metrics(-1.0, 0.1)
        if k == "y" and v in (80, 90):
            return _metrics(-1.0, 0.1)
        return _metrics(10.0, 1.0)
    r = nearby.check({"x": 100, "y": 100, "hold": 100}, base, run_fn, _rules())
    assert r["counts"]["could_not_run"] == 2
    assert set(r["breaking_params"]) == {"x", "y"}   # 1-of-2 and 2-of-4 both count as half


def test_one_of_four_failing_is_not_a_cliff_and_stays_steady():
    # a single setting failing only one of its four steps is not a cliff, and the overall share
    # is well above 80%, so the result is still steady.
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if k == "chan" and v == 80:
            return _metrics(-1.0, 0.1)
        return _metrics(10.0, 1.0)
    r = nearby.check({"a": 100, "b": 100, "c": 100, "d": 100, "chan": 100}, base, run_fn, _rules())
    assert r["label"] == "steady"
    assert r["breaking_params"] == []
    assert r["weakest_params"] == ["chan"]           # weakest still adds something here


def test_ties_for_weakest_name_all_of_them_up_to_three():
    # four settings tie at the lowest hold-share; the sentence names three of them, not one.
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if v in (80, 90):                # every setting fails its two lower moves: 2 of 4 each
            return _metrics(-1.0, 0.1)
        return _metrics(10.0, 1.0)
    r = nearby.check({"a": 100, "b": 100, "c": 100, "d": 100}, base, run_fn, _rules())
    assert r["label"] == "mixed"                      # 0.5 overall, so not a steady-cliff case
    assert r["weakest_params"] == ["a", "b", "c"]     # all tied, capped at three, sorted
    assert "Weakest: a, b and c." in r["says"]


# ------------------------------------------------------------------ no-effect steps

def test_a_no_effect_step_is_excluded_from_held_and_ran_and_counted_separately():
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if v == 80:
            return _metrics(12.0, 1.2)   # exactly the base: no effect
        return _metrics(10.0, 1.0)
    r = nearby.check({"k": 100}, base, run_fn, _rules())
    assert r["counts"]["no_effect"] == 1
    assert r["counts"]["ran"] == 3 and r["counts"]["held"] == 3
    assert r["counts"]["held_pass"] == 3             # the no-effect step is left out of this too
    same = [c for row in r["rows"] for c in row["cells"] if c.get("same")]
    assert len(same) == 1 and "held" not in same[0]


def test_a_setting_whose_every_step_does_nothing_is_called_out():
    base = _metrics(12.0, 1.2)

    def run_fn(p):
        k, v = _changed(p)
        if k == "trend_period":
            return _metrics(12.0, 1.2)   # every move reproduces the base exactly
        return _metrics(10.0, 1.0)
    r = nearby.check({"k": 100, "trend_period": 100}, base, run_fn, _rules())
    assert r["no_effect_params"] == ["trend_period"]
    assert r["counts"]["ran"] == 4 and r["counts"]["no_effect"] == 4
    assert r["label"] == "steady"
    assert "trend_period made no difference" in r["says"]


def test_all_no_effect_means_no_label_and_says_so():
    base = _metrics(12.0, 1.2)
    r = nearby.check({"k": 100}, base, lambda p: _metrics(12.0, 1.2), _rules())
    assert r["label"] is None
    assert r["counts"]["ran"] == 0 and r["counts"]["no_effect"] == 4
    assert "made no difference" in r["says"]
    assert " of " not in r["says"]                   # no "X of Y" count when nothing moved


# ------------------------------------------------------------------ CLI wiring

@pytest.fixture
def param_strategy(tmp_path, monkeypatch):
    """A momentum strategy whose lookback is a numeric parameter, so neighbours change the
    result. Written with a real `params:` block (the shared factory hardcodes an empty one)."""
    def make(name="np-strat", markets=("TESTUSDT",), params="{lk: 10}", universe=False):
        folder = tmp_path / "strategies" / name
        folder.mkdir(parents=True)
        front = (f"---\nname: {name}\nmarkets: [{', '.join(markets)}]\ntimeframe: 1h\n"
                 f"lookback: 40\nparams: {params}\n")
        if universe:
            front += "universe:\n  kind: basket\n  symbols: [AAA, BBB]\n"
        front += "---\n\nA throwaway strategy with a numeric parameter.\n"
        (folder / "strategy.md").write_text(front)
        if universe:
            body = (
                "def generate_universe(candles, params, positions):\n"
                "    lk = int(params['lk'])\n"
                "    out = {}\n"
                "    for sym, cs in candles.items():\n"
                "        out[sym] = 1.0 if len(cs) > lk and cs[-1]['close'] > cs[-1 - lk]['close'] else 0.0\n"
                "    return out\n")
        else:
            body = (
                "def generate(candles, params, position):\n"
                "    lk = int(params['lk'])\n"
                "    if len(candles) <= lk:\n"
                "        return {'action': 'hold'}\n"
                "    c = candles[-1]['close']; p = candles[-1 - lk]['close']\n"
                "    if c > p and position != 'long':\n"
                "        return {'action': 'long', 'stop': c * 0.97, 'target': c * 1.05}\n"
                "    if c < p and position == 'long':\n"
                "        return {'action': 'flat'}\n"
                "    return {'action': 'hold'}\n")
        (folder / "signal.py").write_text(body)
        monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
        return spec.load_strategy(folder)
    return make


def _csv(tmp_path, name="d.csv", n=400):
    p = tmp_path / name
    data.write_csv(p, make_candles(n))
    return f"csv:{p}"


def _cli(capsys, *argv):
    cli.main(list(argv))
    return json.loads(capsys.readouterr().out)


def test_without_the_flag_there_is_no_nearby_and_the_output_is_unchanged(param_strategy, tmp_path, capsys):
    s = param_strategy()
    src = _csv(tmp_path)
    a = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record")
    assert "nearby" not in a
    # byte-for-byte: the same run twice without the flag prints identically
    cli.main(["backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record"])
    first = capsys.readouterr().out
    cli.main(["backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record"])
    second = capsys.readouterr().out
    assert first == second


def test_the_flag_adds_nearby_without_changing_the_verdict_or_the_metrics(param_strategy, tmp_path, capsys):
    s = param_strategy()
    src = _csv(tmp_path)
    plain = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record")
    withn = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record", "--nearby")
    assert "nearby" in withn
    assert withn["verdict"] == plain["verdict"]
    assert withn["all"] == plain["all"]            # the main run is untouched
    assert withn["nearby"]["says"] in withn["says"]


def test_neighbours_are_not_recorded_and_do_not_count_as_variants(param_strategy, tmp_path, capsys):
    s = param_strategy()
    src = _csv(tmp_path)
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--nearby")
    runs = state.read_runs(s.name)
    assert len(runs) == 1                           # one backtest, not one-per-neighbour
    # the recorded run carries the nearby result, and the variant count is exactly 1
    assert runs[0].get("nearby") is not None
    res = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record", "--nearby")
    assert res["variants"]["on_market_tried"] == 1


def test_a_run_saved_without_the_flag_has_no_nearby_field(param_strategy, tmp_path, capsys):
    s = param_strategy()
    src = _csv(tmp_path)
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src)
    assert "nearby" not in state.read_runs(s.name)[0]


def test_holdout_neighbours_never_see_the_held_back_tail(param_strategy, tmp_path, capsys, monkeypatch):
    s = param_strategy()
    src = _csv(tmp_path, n=400)
    boundary = {"ts": None}
    real_run = backtest.run

    seen = []

    def spy(strategy, candles, params=None, **kw):
        base = dict(strategy.params)
        if params:
            base.update(params)
        is_neighbour = base.get("lk") != strategy.params.get("lk")
        if is_neighbour:
            seen.append(candles[-1]["ts"])
        return real_run(strategy, candles, params=params, **kw)
    monkeypatch.setattr(backtest, "run", spy)
    res = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src,
               "--holdout", "20", "--no-record", "--nearby", "--no-walk-forward")
    assert "nearby" in res and seen, "neighbours must have run"
    n = 400
    cut = n - int(n * 0.20)
    all_candles = data.load(src, "TESTUSDT", "1h", 3000)
    tail_first_ts = all_candles[cut]["ts"]
    assert all(ts < tail_first_ts for ts in seen), "a neighbour saw the held-back tail"


def test_pooled_run_gets_a_nearby_result(param_strategy, tmp_path, capsys):
    s = param_strategy(markets=("AAA", "BBB"))
    p = tmp_path / "pool_{symbol}.csv"
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"pool_{sym}.csv", make_candles(400))
    res = _cli(capsys, "backtest", s.name, "--symbols", "AAA,BBB",
               "--data", f"csv:{p}", "--no-record", "--nearby")
    assert "nearby" in res and res["nearby"]["base"]["return_pct"] == res["all"]["return_pct"]


def test_ranking_run_gets_a_nearby_result(param_strategy, tmp_path, capsys):
    s = param_strategy(name="np-rank", markets=("AAA", "BBB"), universe=True)
    p = tmp_path / "rk_{symbol}.csv"
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"rk_{sym}.csv", make_candles(400))
    res = _cli(capsys, "backtest", s.name, "--symbols", "AAA,BBB",
               "--data", f"csv:{p}", "--no-record", "--nearby")
    assert "nearby" in res


def test_nearby_is_saved_and_read_back(param_strategy, tmp_path, capsys):
    s = param_strategy()
    src = _csv(tmp_path)
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--nearby")
    saved = state.read_runs(s.name)[0]["nearby"]
    assert "rows" in saved and "label" in saved and "says" in saved


def _base_repro(monkeypatch, capsys, argv):
    """Run the CLI with --nearby and capture the run_fn it built, calling it with the base
    params. Returns (reproduced_metrics, base_metrics) so a test can assert they are identical:
    a neighbour at the base settings must reproduce exactly the run the verdict was passed on."""
    real_check = nearby.check
    cap = {}

    def spy(params, base_metrics, run_fn, rules, max_runs=60):
        cap["base"] = base_metrics
        cap["repro"] = run_fn(dict(params))        # the neighbour engine at the base params
        return real_check(params, base_metrics, run_fn, rules, max_runs=max_runs)
    monkeypatch.setattr(nearby, "check", spy)
    cli.main(list(argv))
    capsys.readouterr()
    return cap["repro"], cap["base"]


def test_a_neighbour_at_the_base_params_reproduces_the_base_metrics_single(param_strategy, tmp_path, capsys, monkeypatch):
    s = param_strategy()
    src = _csv(tmp_path)
    repro, base = _base_repro(monkeypatch, capsys, [
        "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--funding-bps", "10",
        "--no-record", "--nearby"])
    assert repro == base


def test_a_neighbour_at_the_base_params_reproduces_the_base_metrics_holdout_with_funding(param_strategy, tmp_path, capsys, monkeypatch):
    # The exacting case: with --holdout and funding, the main in-sample run does NOT charge
    # funding (an existing backtest bug), so the neighbours must not either, or they would be a
    # different test. This proves they match.
    s = param_strategy()
    src = _csv(tmp_path, n=400)
    repro, base = _base_repro(monkeypatch, capsys, [
        "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--funding-bps", "10",
        "--holdout", "20", "--no-record", "--nearby"])
    assert repro == base


def test_a_neighbour_at_the_base_params_reproduces_the_base_metrics_pooled(param_strategy, tmp_path, capsys, monkeypatch):
    s = param_strategy(markets=("AAA", "BBB"))
    p = tmp_path / "pool_{symbol}.csv"
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"pool_{sym}.csv", make_candles(400))
    repro, base = _base_repro(monkeypatch, capsys, [
        "backtest", s.name, "--symbols", "AAA,BBB", "--data", f"csv:{p}", "--funding-bps", "10",
        "--no-record", "--nearby"])
    assert repro == base


def test_a_neighbour_at_the_base_params_reproduces_the_base_metrics_ranking(param_strategy, tmp_path, capsys, monkeypatch):
    s = param_strategy(name="np-rank2", markets=("AAA", "BBB"), universe=True)
    p = tmp_path / "rk2_{symbol}.csv"
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"rk2_{sym}.csv", make_candles(400))
    repro, base = _base_repro(monkeypatch, capsys, [
        "backtest", s.name, "--symbols", "AAA,BBB", "--data", f"csv:{p}", "--funding-bps", "10",
        "--no-record", "--nearby"])
    assert repro == base


# ------------------------------------------------------------------ the page card (node)

pytestmark_node = pytest.mark.skipif(not shutil.which("node"),
                                     reason="node renders the page card")


def _render_card(nb):
    import re
    util = re.sub(r"^export ", "", (STATIC / "util.js").read_text(), flags=re.M)
    util = re.sub(r"^import .*;$", "", util, flags=re.M)
    card = re.sub(r"^export ", "", (STATIC / "nearby.js").read_text(), flags=re.M)
    card = re.sub(r"^import .*;$", "", card, flags=re.M)
    harness = (
        "const document = {querySelector: () => null};\n"
        + util + "\n" + card + "\n"
        + "console.log(JSON.stringify(nearbyCard(" + json.dumps(nb) + ")));\n")
    import tempfile
    import pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    f = d / "card.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytestmark_node
def test_old_run_without_nearby_renders_nothing():
    assert _render_card(None) == ""


@pytestmark_node
def test_card_shows_the_label_with_a_count_and_coloured_cells():
    nb = {"has_edge": True, "label": "steady",
          "counts": {"held": 4, "ran": 4, "could_not_run": 0, "held_pass": 3},
          "base": {"return_pct": 12.0, "sharpe": 1.2, "trades": 50},
          "weakest_param": None, "not_checked": [], "notes": [],
          "rows": [{"param": "lk", "value": 10, "cells": [
              {"pct": -10, "value": 9, "ran": True, "held": True, "return_pct": 8.0,
               "max_drawdown_pct": 5.0, "sharpe": 1.1, "profit_factor": 1.4, "trades": 48},
              {"pct": 10, "value": 11, "ran": True, "held": False, "return_pct": -2.0,
               "max_drawdown_pct": 9.0, "sharpe": 0.3, "profit_factor": 0.9, "trades": 44}]}],
          "says": "4 of 4 nearby settings still make money. It uses the same past data."}
    html = _render_card(nb)
    assert "Do nearby settings work too?" in html
    assert "Steady, 4 of 4" in html
    assert "nbcell held" in html and "nbcell miss" in html     # colour by class
    assert "✓" in html and "✗" in html                          # and a mark, not colour alone
    assert "lk" in html


@pytestmark_node
def test_card_shows_a_no_effect_cell_as_neutral_with_an_equals_mark():
    nb = {"has_edge": True, "label": "steady",
          "counts": {"held": 1, "ran": 1, "could_not_run": 0, "no_effect": 1, "held_pass": 1},
          "base": {"return_pct": 12.0, "sharpe": 1.2, "trades": 50},
          "weakest_param": None, "not_checked": [], "notes": [],
          "rows": [{"param": "lk", "value": 10, "cells": [
              {"pct": -10, "change_pct": -10, "value": 9, "ran": True, "same": True},
              {"pct": 10, "value": 11, "ran": True, "same": False, "held": True, "return_pct": 8.0,
               "max_drawdown_pct": 5.0, "sharpe": 1.1, "profit_factor": 1.4, "trades": 48},
              {"pct": 20, "value": 12, "ran": True, "same": False, "held": False, "return_pct": -2.0,
               "max_drawdown_pct": 9.0, "sharpe": 0.3, "profit_factor": 0.9, "trades": 44}]}],
          "says": "1 of 1 nearby settings hold. It uses the same past data."}
    html = _render_card(nb)
    assert "nbcell same" in html and "=" in html
    assert "no effect, same result as the base run" in html
    assert "nbcell held" in html and "nbcell miss" in html   # held and failed cells still show


@pytestmark_node
def test_card_escapes_a_hostile_parameter_name():
    nb = {"has_edge": True, "label": "fragile",
          "counts": {"held": 0, "ran": 1, "could_not_run": 0, "held_pass": 0},
          "base": {"return_pct": 12.0, "sharpe": 1.2, "trades": 50},
          "weakest_param": "<img src=x onerror=alert(1)>", "not_checked": [], "notes": [],
          "rows": [{"param": "<img src=x onerror=alert(1)>", "value": 10, "cells": [
              {"pct": -10, "value": 9, "ran": True, "held": False, "return_pct": -1.0,
               "max_drawdown_pct": 9.0, "sharpe": 0.1, "profit_factor": 0.8, "trades": 40}]}],
          "says": "weak"}
    html = _render_card(nb)
    assert "<img src=x" not in html
    assert "&lt;img src=x" in html


@pytestmark_node
def test_card_escapes_a_hostile_could_not_run_reason():
    # the reason comes from a user's signal.py raising; it must be safe in the data-tip attribute
    # (and the tip is shown as text by showTip, not HTML).
    nb = {"has_edge": True, "label": "fragile", "base_passes": False,
          "counts": {"held": 0, "ran": 0, "could_not_run": 1, "held_pass": None},
          "base": {"return_pct": 12.0, "sharpe": 1.2, "trades": 50},
          "weakest_param": None, "not_checked": [], "notes": [],
          "rows": [{"param": "lk", "value": 10, "cells": [
              {"pct": -10, "change_pct": -10, "value": 9, "ran": False,
               "reason": '<img src=x onerror=alert(1)> "quote"'}]}],
          "says": "weak"}
    html = _render_card(nb)
    # the dangerous tag and the raw quote are neutralised in the attribute; the plain text that
    # remains is harmless (and showTip renders the tip as textContent, not HTML)
    assert "<img src=x" not in html
    assert "&lt;img src=x" in html
    assert '" onerror' not in html          # the reason's quote cannot break out of the attribute


@pytestmark_node
def test_pass_rules_line_is_hidden_when_the_base_failed():
    base_failed = {"has_edge": True, "label": "mixed", "base_passes": False,
                   "counts": {"held": 2, "ran": 3, "could_not_run": 0, "held_pass": None},
                   "base": {"return_pct": 12.0, "sharpe": 1.2, "trades": 50},
                   "weakest_param": "lk", "not_checked": [], "notes": [],
                   "rows": [{"param": "lk", "value": 10, "cells": [
                       {"pct": -10, "change_pct": -10, "value": 9, "ran": True, "held": True,
                        "return_pct": 8.0, "max_drawdown_pct": 5.0, "sharpe": 1.1,
                        "profit_factor": 1.4, "trades": 48}]}],
                   "says": "2 of 3 settings hold."}
    assert "pass rules" not in _render_card(base_failed)
    base_passed = {**base_failed, "base_passes": True,
                   "counts": {**base_failed["counts"], "held_pass": 2}}
    assert "also clear your pass rules" in _render_card(base_passed)


# ------------------------------------------------------------------ nothing from nearby leaks to a share

def test_a_shared_report_carries_nothing_from_nearby(param_strategy, tmp_path, capsys):
    from dashboard import share
    s = param_strategy()
    src = _csv(tmp_path)
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--nearby")
    run = state.read_runs(s.name)[0]
    assert run.get("nearby") is not None                   # the run itself has it
    built = share.build(s.name, state.load_config())
    blob = json.dumps(built)                                # report, title, fields, url
    assert "nearby" not in blob.lower()                     # the whole shared payload
    assert "nearby" not in json.dumps(built["fields"])      # and the gathered fields in particular
    # the nearby rows carry parameter names, which are private; none of its label words leak
    assert "Do nearby settings" not in built["report"]
    assert "settings still make money" not in built["report"]
