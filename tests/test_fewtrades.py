"""The why-so-few-trades funnel (dashboard/fewtrades.py) and its wiring into the CLI and the
detail page.

The funnel is report only: it never changes a verdict, records no extra run, and leaves the
run byte-for-byte identical without the flag. Every count must add up to the candle count, and
the entry-signal split must add up to the number of entry signals. The hold location is found
by the strategy's own reason when it has one, by a one-place note when the code decides in one
place, otherwise by a trace scoped to the strategy folder that is restored even on an
exception. The page card is checked in node, including hostile code text.
"""
import json
import shutil
import subprocess
import sys

import pytest

from conftest import make_candles
from dashboard import backtest, cli, data, fewtrades, spec, state

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"


# ------------------------------------------------------------------ strategy helpers

def _strat(tmp_path, monkeypatch, name, body, risk=None, params=None, lookback=50, files=None):
    """Write a throwaway strategy folder and load it. ``body`` is the whole signal.py."""
    folder = tmp_path / "strategies" / name
    folder.mkdir(parents=True, exist_ok=True)
    risk = risk or {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
    risk_yaml = "\n".join(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}"
                          for k, v in risk.items())
    params = params or {}
    params_yaml = ("params:\n" + "\n".join(f"  {k}: {v}" for k, v in params.items())
                   if params else "params: {}")
    (folder / "strategy.md").write_text(
        f"---\nname: {name}\nmode: algo\nmarkets: [TESTUSDT]\ntimeframe: 1h\n"
        f"lookback: {lookback}\n{params_yaml}\nrisk:\n{risk_yaml}\n---\n\nA throwaway strategy.\n")
    (folder / "signal.py").write_text(body)
    for fn, text in (files or {}).items():
        (folder / fn).write_text(text)
    monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
    return spec.load_strategy(folder)


# A strategy that decides a hold at two distinct code lines, with no reason text.
CODE_BODY = (
    "def generate(candles, params, position):\n"
    "    closes = [c['close'] for c in candles]\n"
    "    fast = sum(closes[-10:]) / 10\n"
    "    slow = sum(closes[-30:]) / 30\n"
    "    hi = max(c['high'] for c in candles[-14:])\n"
    "    lo = min(c['low'] for c in candles[-14:])\n"
    "    if (hi - lo) / closes[-1] * 100 < params.get('min_range', 0.0):\n"
    "        return {'action': 'hold'}\n"
    "    if fast <= slow:\n"
    "        return {'action': 'hold'}\n"
    "    return {'action': 'long', 'stop': closes[-1] - (hi - lo), 'target': closes[-1] + (hi - lo)}\n")

# The same, but every hold carries a reason the loader keeps.
REASON_BODY = (
    "def generate(candles, params, position):\n"
    "    closes = [c['close'] for c in candles]\n"
    "    fast = sum(closes[-10:]) / 10\n"
    "    slow = sum(closes[-30:]) / 30\n"
    "    hi = max(c['high'] for c in candles[-14:])\n"
    "    lo = min(c['low'] for c in candles[-14:])\n"
    "    if (hi - lo) / closes[-1] * 100 < params.get('min_range', 99.0):\n"
    "        return {'action': 'hold', 'reason': 'range too quiet'}\n"
    "    if fast <= slow:\n"
    "        return {'action': 'hold', 'reason': 'not in an uptrend'}\n"
    "    return {'action': 'long', 'stop': closes[-1] - (hi - lo), 'target': closes[-1] + (hi - lo)}\n")

# A one-line ternary return: the strategy decides in one place.
ONEPLACE_BODY = (
    "def generate(candles, params, position):\n"
    "    closes = [c['close'] for c in candles]\n"
    "    fast = sum(closes[-10:]) / 10\n"
    "    slow = sum(closes[-30:]) / 30\n"
    "    return {'action': 'long', 'stop': closes[-1] * 0.98} if fast > slow else {'action': 'hold'}\n")

# A code-grouping strategy that calls a helper in another file (which also returns): the trace
# must attribute the hold to generate's own return line, not the helper's.
HELPER_SIGNAL = (
    "import os, sys\n"
    "sys.path.insert(0, os.path.dirname(__file__))\n"
    "from helpers import band\n"
    "def generate(candles, params, position):\n"
    "    closes = [c['close'] for c in candles]\n"
    "    fast = sum(closes[-10:]) / 10\n"
    "    slow = sum(closes[-30:]) / 30\n"
    "    hi, lo = band(candles)\n"
    "    if fast <= slow:\n"
    "        return {'action': 'hold'}\n"
    "    return {'action': 'long', 'stop': closes[-1] - (hi - lo)}\n")
HELPER_FILE = (
    "def band(candles):\n"
    "    return (max(c['high'] for c in candles[-14:]), min(c['low'] for c in candles[-14:]))\n")


def _analyze(s, candles, params=None, slippage_bps=0.0):
    res = backtest.run(s, candles, params=params, wf_blocks=0, slippage_bps=slippage_bps)
    wf = fewtrades.analyze(s, candles, res["trades"], res["skipped_entries"],
                           params=params, slippage_bps=slippage_bps)
    return res, wf


FLAT_BODY = CODE_BODY.replace("    if fast <= slow:\n        return {'action': 'hold'}",
                              "    if fast <= slow:\n        return {'action': 'flat'}")
END_BODY = (
    "def generate(candles, params, position):\n"
    "    closes = [c['close'] for c in candles]\n"
    "    if closes[-1] == max(closes[-30:]):\n"
    "        return {'action': 'long', 'stop': closes[-1] * 0.98}\n"
    "    return {'action': 'hold'}\n")


def test_flat_while_holding_nothing_is_a_hold_not_a_refused_entry(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "flat-strat", FLAT_BODY)
    s2 = _strat(tmp_path, monkeypatch, "hold-strat", CODE_BODY)
    candles = make_candles(600)
    res, wf = _analyze(s, candles)
    assert wf["refused"]["no_stop"] == 0 and wf["entry_signals"] >= wf["became_trade"] > 0
    assert wf["flat_hold"] > 0 and all(wf["checks"].values())
    assert any("fast <= slow" in (p["condition"] or "") for p in wf["hold_places"])


def test_reasons_that_differ_only_in_a_number_are_one_place(tmp_path, monkeypatch):
    body = REASON_BODY.replace("'reason': 'not in an uptrend'", "'reason': f'gap {fast - slow:.4f} is not above 0'")
    _, wf = _analyze(_strat(tmp_path, monkeypatch, "num-strat", body), make_candles(600), params={"min_range": 0.0})
    assert [p["reason"] for p in wf["hold_places"]] == ["gap # is not above #"]


def test_a_hold_at_the_end_says_that_no_entry_rule_matched(tmp_path, monkeypatch):
    _, wf = _analyze(_strat(tmp_path, monkeypatch, "end-strat", END_BODY), make_candles(600))
    assert wf["hold_places"][0]["where"] == "no entry rule matched"
    assert "no entry rule matched" in wf["says"] and "{'action'" not in wf["says"]


# ------------------------------------------------------------------ the counts add up

@pytest.mark.parametrize("body", [CODE_BODY, REASON_BODY, ONEPLACE_BODY])
def test_the_counts_add_up_on_several_shapes(tmp_path, monkeypatch, body):
    s = _strat(tmp_path, monkeypatch, "shape", body)
    cs = make_candles(500)
    res, wf = _analyze(s, cs)
    assert wf["checks"]["candles_sum_ok"] and wf["checks"]["entry_sum_ok"]
    assert wf["not_asked"] + wf["in_trade"] + wf["flat_hold"] + wf["entry_signals"] == wf["candles"]
    assert (wf["became_trade"] + wf["refused_total"] + wf["short_not_allowed"]
            == wf["entry_signals"])
    assert wf["candles"] == len(cs)
    # the hold shares never add up to more than one, and the funnel is honest about trades
    assert wf["became_trade"] == len([t for t in res["trades"]
                                      if t["entry_ts"] in {c["ts"] for c in cs}])


def test_refused_count_matches_skipped_entries_when_there_are_no_flips(tmp_path, monkeypatch):
    # every bar signals a long with a stop above price: the open always gaps through it, so every
    # entry is refused and the engine's skipped_entries equals our stop_gap count exactly.
    body = ("def generate(candles, params, position):\n"
            "    return {'action': 'long', 'stop': candles[-1]['close'] * 1.5}\n")
    s = _strat(tmp_path, monkeypatch, "gap", body)
    cs = make_candles(300)
    res, wf = _analyze(s, cs)
    assert wf["became_trade"] == 0
    assert wf["refused"]["stop_gap"] == wf["entry_signals"] > 0
    assert wf["refused_total"] == res["skipped_entries"]
    assert wf["refused_flips"] == 0


@pytest.mark.parametrize("side,stop,target", [("long", 0.5, 0.9), ("short", 1.5, 1.1)])
def test_a_target_already_reached_is_its_own_refusal_reason(tmp_path, monkeypatch, side, stop, target):
    body = ("def generate(candles, params, position):\n"
            "    c = candles[-1]['close']\n"
            f"    return {{'action': '{side}', 'stop': c * {stop}, 'target': c * {target}}}\n")
    s = _strat(tmp_path, monkeypatch, "attarget", body)
    res, wf = _analyze(s, make_candles(300), slippage_bps=10)
    assert wf["refused"]["at_target"] == wf["entry_signals"] == res["skipped_entries"] > 0
    assert wf["refused"]["size_zero"] == 0 and all(wf["checks"].values())
    assert "because the price opened at or past the target" in wf["says"]


def test_no_stop_is_its_own_refusal_reason(tmp_path, monkeypatch):
    body = ("def generate(candles, params, position):\n"
            "    return {'action': 'long', 'stop': None}\n")
    s = _strat(tmp_path, monkeypatch, "nostop", body)
    cs = make_candles(300)
    res, wf = _analyze(s, cs)
    assert wf["refused"]["no_stop"] == wf["entry_signals"] > 0
    assert wf["refused"]["stop_gap"] == 0 and wf["refused"]["size_zero"] == 0


def test_short_not_allowed_is_counted_and_is_not_a_skip(tmp_path, monkeypatch):
    body = ("def generate(candles, params, position):\n"
            "    return {'action': 'short', 'stop': candles[-1]['close'] * 1.02}\n")
    s = _strat(tmp_path, monkeypatch, "shortonly", body,
               risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": False})
    cs = make_candles(300)
    res, wf = _analyze(s, cs)
    assert wf["short_not_allowed"] == wf["entry_signals"] > 0
    assert wf["became_trade"] == 0 and wf["refused_total"] == 0
    assert res["skipped_entries"] == 0                 # a blocked short never reaches open_


# ------------------------------------------------------------------ identical results

def test_signals_and_results_are_identical_with_and_without_the_check(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "same", CODE_BODY)
    cs = make_candles(500)
    before = backtest.run(s, cs, wf_blocks=0)
    fewtrades.analyze(s, cs, before["trades"], before["skipped_entries"])
    after = backtest.run(s, cs, wf_blocks=0)
    assert before["all"] == after["all"]
    assert before["trades"] == after["trades"]
    assert before["skipped_entries"] == after["skipped_entries"]


# ------------------------------------------------------------------ the trace

def test_an_existing_trace_function_is_restored(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "trace", CODE_BODY)   # no reasons: the trace must run
    cs = make_candles(400)
    res = backtest.run(s, cs, wf_blocks=0)
    sentinel = lambda *a: sentinel                          # noqa: E731
    sys.settrace(sentinel)
    try:
        wf = fewtrades.analyze(s, cs, res["trades"], res["skipped_entries"])
        assert wf["holds_by"] == "code"                     # the trace path really ran
        assert sys.gettrace() is sentinel
    finally:
        sys.settrace(None)


def test_the_trace_is_restored_even_when_generate_raises(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "boom", CODE_BODY)
    cs = make_candles(400)
    res = backtest.run(s, cs, wf_blocks=0)
    # let pass 1 finish, then raise inside the traced pass 2 (which re-runs only the hold bars)
    real = s.generate
    calls = {"n": 0}
    asked = fewtrades.analyze(s, cs, res["trades"], res["skipped_entries"])
    flat_bars = asked["flat_hold"] + asked["entry_signals"] + asked["in_trade"]

    def boom(window, position="flat", params=None):
        calls["n"] += 1
        if calls["n"] > flat_bars + 1:                      # into pass 2, trace installed
            raise RuntimeError("boom in a strategy file")
        return real(window, position, params)
    monkeypatch.setattr(s, "generate", boom)
    sentinel = lambda *a: sentinel                          # noqa: E731
    sys.settrace(sentinel)
    try:
        with pytest.raises(RuntimeError):
            fewtrades.analyze(s, cs, res["trades"], res["skipped_entries"])
        assert sys.gettrace() is sentinel
    finally:
        sys.settrace(None)


# ------------------------------------------------------------------ where the hold was decided

def test_reason_grouping_is_preferred_when_every_hold_has_a_reason(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "reasoned", REASON_BODY)
    _, wf = _analyze(s, make_candles(500))
    assert wf["holds_by"] == "reason"
    reasons = {p["reason"] for p in wf["hold_places"]}
    assert reasons and reasons <= {"range too quiet", "not in an uptrend"}
    assert sum(p["count"] for p in wf["hold_places"]) == wf["flat_hold"]


def test_code_grouping_names_the_condition_when_there_is_no_reason(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "coded", CODE_BODY)
    _, wf = _analyze(s, make_candles(500))
    assert wf["holds_by"] == "code"
    conds = {p.get("condition") for p in wf["hold_places"]}
    assert "if fast <= slow" in conds
    assert sum(p["count"] for p in wf["hold_places"]) == wf["flat_hold"]


def test_a_one_place_strategy_is_reported_honestly(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "oneplace", ONEPLACE_BODY)
    _, wf = _analyze(s, make_candles(500))
    assert wf["holds_by"] == "one_place"
    assert len(wf["hold_places"]) == 1
    assert "one place" in wf["hold_places"][0]["note"]
    assert "one place" in wf["says"]


def test_a_helper_in_another_file_does_not_confuse_the_trace(tmp_path, monkeypatch):
    s = _strat(tmp_path, monkeypatch, "withhelper", HELPER_SIGNAL,
               files={"helpers.py": HELPER_FILE})
    _, wf = _analyze(s, make_candles(500))
    assert wf["holds_by"] == "code"
    # the only hold return is generate's own; its source is the hold line, never the helper's
    for p in wf["hold_places"]:
        assert p["condition"] == "if fast <= slow"
        assert "hold" in (p["source"] or "")


# ------------------------------------------------------------------ CLI wiring

def _csv(tmp_path, name="d.csv", n=400):
    p = tmp_path / name
    data.write_csv(p, make_candles(n))
    return f"csv:{p}"


def _cli(capsys, *argv):
    cli.main(list(argv))
    return json.loads(capsys.readouterr().out)


def test_without_the_flag_there_is_no_why_few_and_output_is_unchanged(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "cli", CODE_BODY)
    src = _csv(tmp_path)
    a = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record")
    assert "why_few" not in a
    cli.main(["backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record"])
    first = capsys.readouterr().out
    cli.main(["backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record"])
    assert first == capsys.readouterr().out


def test_the_flag_adds_why_few_without_changing_the_verdict_or_metrics(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "cli", CODE_BODY)
    src = _csv(tmp_path)
    plain = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record")
    withf = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src,
                 "--no-record", "--why-few")
    assert "why_few" in withf
    assert withf["verdict"] == plain["verdict"] and withf["all"] == plain["all"]
    assert withf["why_few"]["says"] in withf["says"]
    assert withf["why_few"]["checks"]["candles_sum_ok"]


def test_why_few_is_recorded_only_with_the_flag(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "cli", CODE_BODY)
    src = _csv(tmp_path)
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src)
    assert "why_few" not in state.read_runs(s.name)[0]
    _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--why-few")
    runs = state.read_runs(s.name)
    assert len(runs) == 2                               # one run per backtest, no extra run
    assert runs[1].get("why_few") is not None


def test_missing_the_trade_count_names_the_flag_when_it_was_not_used(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "fewtr", CODE_BODY)
    src = _csv(tmp_path)
    monkeypatch.setattr(state, "load_config", _config_with_rules({"trades_min": 100000}))
    res = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src, "--no-record")
    assert "trades_min" in res["missed"]
    assert any("--why-few" in line for line in res["says"])


def test_holdout_counts_only_the_main_part(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "hold", CODE_BODY)
    src = _csv(tmp_path, n=400)
    res = _cli(capsys, "backtest", s.name, "--symbol", "TESTUSDT", "--data", src,
               "--no-record", "--why-few", "--holdout", "25")
    assert res["why_few"]["candles"] == 400 - int(400 * 0.25)     # the held-back tail is excluded
    assert res["why_few"]["checks"]["candles_sum_ok"]


def test_a_ranking_run_refuses_with_a_clear_sentence(tmp_path, monkeypatch, capsys):
    body = ("def generate_universe(candles, params, positions):\n"
            "    return {s: 1.0 for s in candles}\n")
    folder = tmp_path / "strategies" / "ranker"
    folder.mkdir(parents=True)
    folder.joinpath("strategy.md").write_text(
        "---\nname: ranker\nmode: algo\nmarkets: [AAA, BBB]\ntimeframe: 1h\nlookback: 50\n"
        "params: {}\nrisk:\n  risk_per_trade_pct: 1.0\n  max_leverage: 1.0\n  allow_short: true\n"
        "universe:\n  kind: basket\n  symbols: [AAA, BBB]\n---\n\nA ranker.\n")
    folder.joinpath("signal.py").write_text(body)
    monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
    aaa = tmp_path / "AAA.csv"; data.write_csv(aaa, make_candles(300))
    bbb = tmp_path / "BBB.csv"; data.write_csv(bbb, make_candles(300))
    res = _cli(capsys, "backtest", "ranker", "--symbols", "AAA,BBB",
               "--data", f"csv:{tmp_path}/{{symbol}}.csv", "--no-record", "--why-few")
    assert res["why_few"]["available"] is False
    assert "single-market" in res["why_few"]["says"]


def test_a_pooled_run_sums_over_markets(tmp_path, monkeypatch, capsys):
    s = _strat(tmp_path, monkeypatch, "pooleds", CODE_BODY)
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"{sym}.csv", make_candles(400))
    res = _cli(capsys, "backtest", s.name, "--symbols", "AAA,BBB",
               "--data", f"csv:{tmp_path}/{{symbol}}.csv", "--no-record", "--why-few")
    wf = res["why_few"]
    assert wf["holds_by"] == "pooled" and wf["markets"] == 2
    assert wf["checks"]["candles_sum_ok"]
    assert set(wf["per_symbol"]) == {"AAA", "BBB"}
    assert wf["candles"] == sum(v["candles"] for v in wf["per_symbol"].values())


def _config_with_rules(rules):
    base = state.load_config()
    merged = dict(base)
    merged["rules"] = {**base["rules"], **rules}
    return lambda: merged


# ------------------------------------------------------------------ the page card (node)

pytestmark_node = pytest.mark.skipif(not shutil.which("node"),
                                     reason="node renders the page card")


def _render_card(wf):
    import re
    import tempfile
    import pathlib
    util = re.sub(r"^export ", "", (STATIC / "util.js").read_text(), flags=re.M)
    util = re.sub(r"^import .*;$", "", util, flags=re.M)
    card = re.sub(r"^export ", "", (STATIC / "fewtrades.js").read_text(), flags=re.M)
    card = re.sub(r"^import .*;$", "", card, flags=re.M)
    harness = (util + "\n" + card + "\n"
               + "console.log(JSON.stringify(whyFewCard(" + json.dumps(wf) + ")));\n")
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "card.js").write_text(harness)
    r = subprocess.run(["node", str(d / "card.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytestmark_node
def test_card_renders_nothing_for_a_run_without_the_block():
    assert _render_card(None) == ""


@pytestmark_node
def test_card_shows_the_funnel_numbers_and_bars():
    wf = {"candles": 1500, "flat_asked": 758, "entry_signals": 75, "became_trade": 60,
          "flat_hold": 683, "holds_by": "code",
          "hold_places": [{"where": "line 9", "condition": "if fast <= slow",
                           "source": "return {'action': 'hold'}", "count": 683, "share": 1.0}],
          "says": "Of 1500 candles ..."}
    html = _render_card(wf)
    assert "Why so few trades?" in html
    assert "1,500" in html and "Entry signals" in html and "became trades" in html
    assert "fwbar" in html and "if fast &lt;= slow" in html


@pytestmark_node
def test_card_names_entries_refused_because_the_target_was_reached():
    wf = {"candles": 300, "flat_asked": 250, "entry_signals": 5, "became_trade": 2, "flat_hold": 245,
          "refused": {"no_stop": 0, "stop_gap": 1, "at_target": 2, "size_zero": 0}}
    html = _render_card(wf)
    assert "2 opened at or past the target" in html and "1 opened past the stop" in html
    del wf["refused"]["at_target"]   # a run saved before this was counted
    assert "target" not in _render_card(wf)


@pytestmark_node
def test_card_escapes_hostile_code_text():
    wf = {"candles": 100, "flat_asked": 50, "entry_signals": 0, "became_trade": 0,
          "flat_hold": 50, "holds_by": "reason",
          "hold_places": [{"reason": "<img src=x onerror=alert(1)>", "count": 50, "share": 1.0}],
          "says": "<script>alert(2)</script>"}
    html = _render_card(wf)
    assert "<img src=x" not in html and "<script>alert" not in html
    assert "&lt;img src=x" in html


@pytestmark_node
def test_card_shows_the_one_place_note():
    wf = {"candles": 100, "flat_asked": 60, "entry_signals": 5, "became_trade": 5,
          "flat_hold": 55, "holds_by": "one_place",
          "hold_places": [{"where": "one place", "note": "decides in one place", "count": 55}],
          "says": "..."}
    html = _render_card(wf)
    assert "decides in one place" in html


@pytestmark_node
def test_card_for_a_refused_run_shows_only_the_sentence():
    wf = {"available": False, "says": "The why-few-trades funnel is for a single-market rule."}
    html = _render_card(wf)
    assert "single-market" in html and "fwfunnel" not in html
