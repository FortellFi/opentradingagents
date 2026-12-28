"""The strategy code check: each rule with a bad example that is caught and a good twin that
is not, the community strategies passing clean, and the guarantee that code which reaches
outside the calculation is never run.

Made-up names only (sample-trend, ZEPH): these are not anyone's real strategy.
"""
import ast
import json
import os
import re
import tempfile
import textwrap
import types
from pathlib import Path

import sys

import pytest

from dashboard import cli, codecheck, spec

H = "        "  # the indent a function body sits at inside signal.py


def build(tmp_path, monkeypatch, body, *, name="sample-trend", front="", params=None,
          lookback=60, universe=False, fn="generate"):
    """Write a throwaway strategy and load it. ``body`` is the whole signal.py source."""
    folder = tmp_path / "strategies" / name
    folder.mkdir(parents=True, exist_ok=True)
    pblock = ""
    if params:
        pblock = "params:\n" + "".join(f"  {k}: {v}\n" for k, v in params.items())
    ublock = "universe:\n  kind: basket\n  symbols: [ZEPH, AAA, BBB]\n" if universe else ""
    (folder / "strategy.md").write_text(
        f"---\nname: {name}\nmarkets: [ZEPH]\ntimeframe: 1h\nlookback: {lookback}\n"
        f"{pblock}{ublock}{front}---\n\nA made-up strategy for the tests.\n")
    (folder / "signal.py").write_text(textwrap.dedent(body))
    monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
    return spec.load_strategy(folder)


def errors(s):
    return codecheck.check(s)["errors"]


def warnings(s):
    return codecheck.check(s)["warnings"]


def joined(msgs):
    return " || ".join(msgs)


# a plain, correct single-symbol strategy: the "good twin" most tests compare against. Flat
# (no leading indent) so an import line can be prepended without breaking it.
GOOD = textwrap.dedent("""
    def generate(candles, params, position):
        closes = [c["close"] for c in candles]
        if len(closes) < 20:
            return {"action": "hold", "reason": "warming up"}
        fast = sum(closes[-5:]) / 5
        slow = sum(closes[-20:]) / 20
        price = closes[-1]
        if fast > slow and position != "long":
            return {"action": "long", "stop": price * 0.98, "target": price * 1.04, "reason": "up"}
        if fast < slow and position != "short":
            return {"action": "short", "stop": price * 1.02, "target": price * 0.96, "reason": "down"}
        return {"action": "hold", "reason": "no cross"}
""")


def test_the_good_twin_is_clean(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    out = codecheck.check(s)
    assert out["errors"] == []
    assert out["says"] == "ok" or out["says"].startswith("ok")


# ----------------------------------------------------- rule 1: reaching outside ------------

@pytest.mark.parametrize("line, needle", [
    ("import requests", "network"),
    ("import os", "environment"),
    ("import socket", "network"),
    ("from urllib import request", "network"),
    ("import subprocess", "processes"),
])
def test_network_file_process_imports_are_errors(tmp_path, monkeypatch, line, needle):
    s = build(tmp_path, monkeypatch, f"{line}\n" + GOOD)
    errs = errors(s)
    assert any(needle in e for e in errs), errs
    assert all(re.search(r"line \d+", e) for e in errs)


def test_importing_toolkit_internals_is_an_error_but_indicators_is_not(tmp_path, monkeypatch):
    bad = build(tmp_path, monkeypatch, "from dashboard import state\n" + GOOD, name="sample-trend")
    assert any("indicators and dashboard.library" in e for e in errors(bad))
    good = build(tmp_path, monkeypatch, "from dashboard.indicators import closes as _c\n" + GOOD,
                 name="sample-trend")
    assert errors(good) == []


@pytest.mark.parametrize("snippet, key", [
    ("eval('1 + 1')", "eval"),
    ("open('/tmp/x', 'w')", "open"),
    ("__import__('os')", "__import__"),
])
def test_dangerous_builtins_are_errors(tmp_path, monkeypatch, snippet, key):
    body = f"""
    def generate(candles, params, position):
        {snippet}
        return {{"action": "hold", "reason": "x"}}
    """
    s = build(tmp_path, monkeypatch, body)
    assert any(key in e for e in errors(s))


def test_dangerous_builtin_as_a_value_is_an_error(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        f = open
        return {"action": "hold", "reason": str(f)}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("open" in e for e in out["errors"])
    assert any("not run" in w for w in out["warnings"])  # fails closed: not executed


@pytest.mark.parametrize("stmt", [
    "from sys import modules",
    "import sys as s",
    "import numpy",            # unknown third-party import
])
def test_sneaky_imports_block_the_run(tmp_path, monkeypatch, stmt):
    out = codecheck.check(build(tmp_path, monkeypatch, f"{stmt}\n" + GOOD))
    assert any("not run" in w for w in out["warnings"]), out


def test_unknown_import_is_a_warning_not_an_error_but_blocks(tmp_path, monkeypatch):
    out = codecheck.check(build(tmp_path, monkeypatch, "import numpy\n" + GOOD))
    assert out["errors"] == []                                   # reported as a warning, not an error
    assert any("does not know" in w for w in out["warnings"])
    assert any("not run" in w for w in out["warnings"])          # but the gate still fails closed


def test_star_import_blocks_the_run(tmp_path, monkeypatch):
    out = codecheck.check(build(tmp_path, monkeypatch, "from math import *\n" + GOOD))
    assert any("star import" in w or "import *" in w for w in out["warnings"])
    assert any("not run" in w for w in out["warnings"])


def test_relative_import_blocks_the_run(tmp_path, monkeypatch):
    out = codecheck.check(build(tmp_path, monkeypatch, "from . import something\n" + GOOD))
    assert any("not run" in w for w in out["warnings"])


def test_private_and_module_attributes_block_the_run(tmp_path, monkeypatch):
    body = """
    import random
    def generate(candles, params, position):
        _ = random._os
        return {"action": "hold", "reason": "x"}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("not run" in w for w in out["warnings"])


def test_an_infinite_loop_fails_and_does_not_hang(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        while True:
            pass
        return {"action": "hold", "reason": "x"}
    """
    # the strategy has no static problem, so it IS run -- in a child with a time limit
    monkeypatch.setattr(codecheck, "BEHAVIOUR_TIMEOUT_S", 3)
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("did not finish" in e for e in out["errors"]), out


def test_dunder_climb_is_an_error(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        cls = ().__class__.__bases__
        return {"action": "hold", "reason": "x"}
    """
    assert any("__bases__" in e for e in errors(build(tmp_path, monkeypatch, body)))


def test_reading_the_wall_clock_is_an_error(tmp_path, monkeypatch):
    body = """
    import time
    def generate(candles, params, position):
        _ = time.time()
        return {"action": "hold", "reason": "x"}
    """
    s = build(tmp_path, monkeypatch, body)
    assert any("wall clock" in e for e in errors(s))
    # a strategy that only reads the candle timestamps is fine
    good = """
    def generate(candles, params, position):
        _ = candles[-1]["ts"]
        return {"action": "hold", "reason": "x"}
    """
    assert errors(build(tmp_path, monkeypatch, good)) == []


# ------------------------------------- rule 1 is never executed (side effect) --------------

def test_code_that_fails_check_one_is_never_run(tmp_path, monkeypatch):
    """A file that reaches outside AND would, when imported, create a marker and divide by zero.
    Neither effect may appear: the static gate fails closed and this code is never executed. A
    good twin with the same divide-by-zero IS run, proving the gate lets clean code through."""
    marker = tmp_path / "ran.marker"
    bad = f"""
    import requests
    open({str(marker)!r}, "w").close()
    def generate(candles, params, position):
        return {{"action": "hold", "reason": str(1.0 / candles[-1]["volume"])}}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, bad, name="sample-trend"))
    assert any("requests" in e for e in out["errors"])
    assert not marker.exists(), "signal.py was executed despite a reach-outside error"
    # the side effect (divide by zero) was NOT observed, because the code was not run
    assert not any("zero" in e for e in out["errors"])
    assert any("not run" in w for w in out["warnings"])

    good = """
    def generate(candles, params, position):
        return {"action": "hold", "reason": str(1.0 / candles[-1]["volume"])}
    """
    good_out = codecheck.check(build(tmp_path, monkeypatch, good, name="sample-trend"))
    assert any("zero" in e for e in good_out["errors"]), "a clean strategy should be run"


# ----------------------------------------------------- rule 2: future / not pure -----------

def test_randomness_makes_the_output_non_deterministic(tmp_path, monkeypatch):
    bad = """
    import random
    def generate(candles, params, position):
        return {"action": "hold", "reason": str(random.random())}
    """
    assert any("different decisions" in e for e in errors(build(tmp_path, monkeypatch, bad)))


def test_mutating_the_candles_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        candles[-1]["close"] = 0.0
        return {"action": "hold", "reason": "x"}
    """
    assert any("changes the candles" in e for e in errors(build(tmp_path, monkeypatch, bad)))


def test_mutating_the_params_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        params["seen"] = True
        return {"action": "hold", "reason": "x"}
    """
    assert any("changes the params" in e for e in errors(build(tmp_path, monkeypatch, bad)))


# ----------------------------------------------------- rule 3: entries / stops -------------

def test_entry_without_a_stop_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        if position == "flat":
            return {"action": "long", "stop": None, "reason": "x"}
        return {"action": "hold", "reason": "x"}
    """
    errs = errors(build(tmp_path, monkeypatch, bad))
    assert any("no stop" in e for e in errs)
    assert errors(build(tmp_path, monkeypatch, GOOD)) == []


def test_stop_on_the_wrong_side_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        price = candles[-1]["close"]
        if position == "flat":
            return {"action": "long", "stop": price + 5, "reason": "x"}
        return {"action": "hold", "reason": "x"}
    """
    assert any("stop" in e and "below the price" in e for e in errors(build(tmp_path, monkeypatch, bad)))


def test_non_finite_stop_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        if position == "flat":
            return {"action": "long", "stop": float("inf"), "reason": "x"}
        return {"action": "hold", "reason": "x"}
    """
    assert any("finite number" in e for e in errors(build(tmp_path, monkeypatch, bad)))


def test_unknown_action_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        return {"action": "buy", "reason": "x"}
    """
    assert any("validate cannot use" in e for e in errors(build(tmp_path, monkeypatch, bad)))


# ----------------------------------------------------- rule 4: crashes ---------------------

def test_divide_by_zero_on_zero_volume_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        x = 1.0 / candles[-1]["volume"]
        return {"action": "hold", "reason": str(x)}
    """
    assert any("zero" in e for e in errors(build(tmp_path, monkeypatch, bad)))


def test_crash_on_a_flat_market_is_an_error(tmp_path, monkeypatch):
    bad = """
    def generate(candles, params, position):
        hi = max(c["high"] for c in candles)
        lo = min(c["low"] for c in candles)
        pos_in_range = (candles[-1]["close"] - lo) / (hi - lo)
        return {"action": "hold", "reason": str(pos_in_range)}
    """
    errs = errors(build(tmp_path, monkeypatch, bad))
    assert any("flat" in e or "zero" in e for e in errs), errs


# ----------------------------------------------------- warnings ----------------------------

def test_bare_except_is_a_warning_not_an_error(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        try:
            x = candles[-1]["close"]
        except:
            x = 0
        return {"action": "hold", "reason": str(x)}
    """
    s = build(tmp_path, monkeypatch, body)
    assert errors(s) == []
    assert any("bare 'except:'" in w for w in warnings(s))


def test_module_level_state_is_a_warning(tmp_path, monkeypatch):
    body = """
    _history = []
    def generate(candles, params, position):
        _history.append(candles[-1]["close"])
        return {"action": "hold", "reason": "x"}
    """
    s = build(tmp_path, monkeypatch, body)
    assert any("module-level" in w for w in warnings(s))


def test_unused_and_undeclared_params_are_warnings(tmp_path, monkeypatch):
    unused = build(tmp_path, monkeypatch, GOOD, params={"foo": 5})
    assert any("never read" in w and re.search(r"line \d+", w) for w in warnings(unused))
    body = """
    def generate(candles, params, position):
        _ = params.get("bar", 1)
        return {"action": "hold", "reason": "x"}
    """
    undeclared = build(tmp_path, monkeypatch, body)
    assert any("does not declare it" in w for w in warnings(undeclared))


def test_lookback_shorter_than_a_fixed_window_is_a_warning(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        window = candles[-200:]
        return {"action": "hold", "reason": str(len(window))}
    """
    s = build(tmp_path, monkeypatch, body, lookback=60)
    assert any("lookback" in w and "200" in w for w in warnings(s))


def test_a_strategy_that_never_enters_is_not_warned_about(tmp_path, monkeypatch):
    # The "never enters on the synthetic markets" hint fired on about a quarter of real
    # strategies whose entry rules are specific but perfectly valid, so it was dropped: a
    # strategy that holds on the made-up markets is not flagged for it.
    body = """
    def generate(candles, params, position):
        return {"action": "hold", "reason": "never"}
    """
    s = build(tmp_path, monkeypatch, body)
    assert errors(s) == []
    assert not any("never enters" in w for w in warnings(s))


# ----------------------------------------------------- universe (ranking) strategies -------

def test_universe_strategy_is_supported(tmp_path, monkeypatch):
    good = """
    def generate_universe(candles, params, positions):
        out = {}
        for sym, bars in candles.items():
            out[sym] = 0.1 if bars[-1]["close"] > bars[0]["close"] else -0.1
        return out
    """
    s = build(tmp_path, monkeypatch, good, universe=True)
    assert s.is_universe and errors(s) == []
    bad = """
    def generate_universe(candles, params, positions):
        return {sym: 1.0 / (bars[-1]["volume"] - bars[-1]["volume"]) for sym, bars in candles.items()}
    """
    assert any("zero" in e or "crashes" in e for e in errors(build(tmp_path, monkeypatch, bad, universe=True)))


# ----------------------------------------------------- the real community strategies -------

def test_community_strategies_pass_without_errors():
    root = Path(__file__).resolve().parent.parent / "community" / "strategies"
    folders = [p for p in root.iterdir() if (p / "signal.py").exists()]
    assert folders, "expected community strategies to check"
    for folder in folders:
        out = codecheck.check(spec.load_strategy(folder))
        assert out["errors"] == [], f"{folder.name}: {joined(out['errors'])}"


# ----------------------------------------------------- the validate command ----------------

def test_validate_reports_checks_and_fails_on_an_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path / ".home"))
    (tmp_path / ".home").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".home" / "config.yaml").write_text("limits:\n  max_total_loss_usd: 1000.0\n")
    build(tmp_path, monkeypatch, "import requests\n" + GOOD, name="zeph-bad")
    with pytest.raises(SystemExit):
        cli.main(["validate", "zeph-bad"])
    rows = json.loads(capsys.readouterr().out)
    row = next(r for r in rows if r["name"] == "zeph-bad")
    assert row["ok"] is False
    assert "checks" in row and row["checks"]["errors"]
    assert any("requests" in e for e in row["checks"]["errors"])


def test_validate_passes_a_clean_strategy_with_checks(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path / ".home"))
    (tmp_path / ".home").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".home" / "config.yaml").write_text("limits:\n  max_total_loss_usd: 1000.0\n")
    build(tmp_path, monkeypatch, GOOD, name="zeph-good")
    cli.main(["validate", "zeph-good"])
    rows = json.loads(capsys.readouterr().out)
    row = next(r for r in rows if r["name"] == "zeph-good")
    assert row["ok"] is True and row["checks"]["says"].startswith("ok")


def test_every_message_has_a_line_number_and_a_fix(tmp_path, monkeypatch):
    bad = """
    import os
    def generate(candles, params, position):
        if position == "flat":
            return {"action": "long", "stop": None, "reason": "x"}
        return {"action": "hold", "reason": "x"}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, bad))
    for msg in out["errors"] + out["warnings"]:
        assert re.search(r"line \d+", msg), msg
        assert msg.rstrip().endswith("."), msg  # a how-to-fix sentence closes every message


# ----------------------------------------- hardening: the gate must fail closed ------------

@pytest.mark.parametrize("stmt, needle", [
    ("from dataclasses import sys", "module"),
    ("from random import _os", "private"),
    ("from math import does_not_exist", "does not exist"),
])
def test_names_imported_from_an_allowed_module_are_checked(tmp_path, monkeypatch, stmt, needle):
    out = codecheck.check(build(tmp_path, monkeypatch, f"{stmt}\n" + GOOD))
    assert any(needle in e for e in out["errors"]), out
    assert any("not run" in w for w in out["warnings"])


def test_a_module_reached_through_an_allowed_module_is_blocked(tmp_path, monkeypatch):
    body = """
    from dashboard import library
    def generate(candles, params, position):
        return {"action": "hold", "reason": str(library.state)}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("dashboard.state" in e for e in out["errors"]), out


def test_operator_attrgetter_and_dunder_string_block_the_run(tmp_path, monkeypatch):
    body = """
    import operator
    def generate(candles, params, position):
        operator.attrgetter("__subclasses__")(object)()
        return {"action": "hold", "reason": "x"}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("not run" in w for w in out["warnings"])
    assert out["says"].startswith("not fully checked")


def test_a_builtin_name_bound_in_the_function_is_the_variable_not_the_builtin(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        open = candles[-1]["open"]
        input = candles[-1]["low"]
        compile = candles[-1]["high"]
        exit = candles[-1]["close"]
        vars = candles[-1]["volume"]
        return {"action": "hold", "reason": str(open + input + compile + exit + vars)}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert out["errors"] == [], out


def test_a_builtin_declared_global_is_still_the_builtin(tmp_path, monkeypatch):
    body = """
    def generate(candles, params, position):
        global open
        f = open
        return {"action": "hold", "reason": str(f)}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("open" in e for e in out["errors"]), out


def test_params_handed_on_whole_silences_the_never_read_warning(tmp_path, monkeypatch):
    body = """
    def _helper(p):
        return p.get("a", 0) + p.get("b", 0)
    def generate(candles, params, position):
        return {"action": "hold", "reason": str(_helper(params))}
    """
    out = codecheck.check(build(tmp_path, monkeypatch, body, params={"a": 1, "b": 2}))
    assert not any("never read" in w for w in out["warnings"]), out


def test_a_ranking_strategy_is_given_at_least_its_lookback(tmp_path, monkeypatch):
    # The engine never calls generate_universe with fewer than max(lookback, 50) bars. A correct
    # strategy that needs its full lookback must NOT be failed by the check.
    body = """
    def generate_universe(candles, params, positions):
        out = {}
        for sym, bars in candles.items():
            if len(bars) < 120:
                raise AssertionError("given fewer than lookback bars")
            out[sym] = 0.1 if bars[-1]["close"] > bars[0]["close"] else -0.1
        return out
    """
    s = build(tmp_path, monkeypatch, body, universe=True, lookback=120)
    out = codecheck.check(s)
    assert out["errors"] == [], out


def test_says_is_not_ok_when_the_code_was_not_run(tmp_path, monkeypatch):
    out = codecheck.check(build(tmp_path, monkeypatch, "import numpy\n" + GOOD))
    assert out["errors"] == []
    assert out["says"].startswith("not fully checked"), out


def test_the_temp_folder_is_removed_even_on_timeout(tmp_path, monkeypatch):
    import glob as _glob
    before = set(_glob.glob(os.path.join(tempfile.gettempdir(), "opentradingagents-codecheck-*")))
    body = """
    def generate(candles, params, position):
        while True:
            pass
        return {"action": "hold", "reason": "x"}
    """
    monkeypatch.setattr(codecheck, "BEHAVIOUR_TIMEOUT_S", 2)
    out = codecheck.check(build(tmp_path, monkeypatch, body))
    assert any("did not finish" in e for e in out["errors"]), out
    after = set(_glob.glob(os.path.join(tempfile.gettempdir(), "opentradingagents-codecheck-*")))
    assert after <= before, f"left a temp folder behind: {after - before}"


@pytest.mark.parametrize("head, use", [
    ("import random\nr = random", "r._os.getcwd()"),
    ("import json\ndef h(m):\n    return m.codecs", "h(json).open"),
    ("import json", "[json][0].codecs"),
    ("import json", "json.decoder.scanner"),
])
def test_a_module_handed_on_under_another_name_is_not_run(tmp_path, monkeypatch, head, use):
    code = (f"{head}\ndef generate(candles, params, position):\n    x = {use}\n"
            "    raise RuntimeError('it ran')\n")
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert any("not run" in w for w in out["warnings"]), out
    assert not any("it ran" in m for m in out["errors"] + out["warnings"])


def test_plain_use_of_modules_and_submodules_still_runs(tmp_path, monkeypatch):
    code = ("import collections.abc\nimport math as m\nimport statistics\n"
            "def generate(candles, params, position):\n"
            "    c = [x['close'] for x in candles]\n"
            "    ok = isinstance(c, collections.abc.Sequence) and m.isfinite(statistics.fmean(c))\n"
            "    return {'action': 'hold', 'stop': None, 'target': None, 'reason': str(ok)}\n")
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert not out["errors"] and not any("not run" in w for w in out["warnings"]), out


@pytest.mark.parametrize("line", [
    "def h(open=open):\n    return open",
    "h = lambda open=open: open",
    "@open\ndef h(open):\n    return open",
    "def h(open) -> open:\n    return 1",
    "def h(__import__=__import__):\n    return __import__",
    "def h(__import__):\n    return __import__",
    "x = [open for open in [open]]",
    "def h():\n    open = 1\n    def g():\n        global open\n        return open\n    return g",
    "from operator import attrgetter as g",
    "from types import FunctionType",
    "from functools import singledispatch",
    "from string import Formatter as F",
    "x = '{0.__class__}'",
    "x = (i for i in [1]).gi_frame.f_builtins",
    "x = '{0.gi_frame.f_builtins}'",
    "try:\n    x = 1\nexcept AttributeError as e:\n    x = e.obj",
    "from functools import wraps",
    "class A:\n    obj: int = 0\ntry:\n    x = 1\nexcept AttributeError as e:\n    x = e.obj",
    pytest.param("match [1]:\n    case int(x):\n        pass",
                 marks=pytest.mark.skipif(sys.version_info < (3, 10), reason="match needs Python 3.10")),
    pytest.param("match [1]:\n    case object(__class__=x):\n        pass",
                 marks=pytest.mark.skipif(sys.version_info < (3, 10), reason="match needs Python 3.10")),
])
def test_ways_round_the_scan_are_not_run(tmp_path, monkeypatch, line):
    code = f"{line}\ndef generate(candles, params, position):\n    raise RuntimeError('it ran')\n"
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert any("not run" in w for w in out["warnings"]), out
    assert not any("it ran" in m for m in out["errors"] + out["warnings"])


@pytest.mark.parametrize("head", [b"# coding: utf-7\n", b"# a\r# coding: utf-7\r"])
def test_a_file_in_another_encoding_is_refused_not_run(tmp_path, monkeypatch, head):
    s = build(tmp_path, monkeypatch, GOOD)
    (s.path / "signal.py").write_bytes(head + (s.path / "signal.py").read_bytes())
    out = codecheck.check(s)
    assert "UTF-8" in out["errors"][0] and len(out["errors"]) == 1


def test_what_runs_is_what_was_scanned(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    raw = (s.path / "signal.py").read_bytes()
    (s.path / "signal.py").write_text("raise RuntimeError('changed after the scan')\n")
    errors, warnings, not_run = codecheck._run_behaviour_sandboxed(s, raw)
    assert not errors and not_run is None, (errors, warnings)


def test_a_check_that_could_not_run_is_not_called_ok(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    monkeypatch.setattr(codecheck, "_CHILD_DRIVER", "raise SystemExit(3)")
    assert codecheck.check(s)["says"].startswith("not fully checked")


def test_a_strategys_own_small_class_still_runs(tmp_path, monkeypatch):
    code = ("from collections import namedtuple\nfrom dataclasses import dataclass\n"
            "@dataclass\nclass Level:\n    price: float\n    hits: int = 0\n"
            "    def strong(self):\n        return self.hits > 2\n"
            "def generate(candles, params, position):\n"
            "    lv = Level(candles[-1]['close'])\n"
            "    note = '{:.2f}'.format(lv.price) + str(lv.strong()).lower()\n"
            "    return {'action': 'hold', 'stop': None, 'target': None, 'reason': note}\n")
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert not out["errors"] and not any("not run" in w for w in out["warnings"]), out


# ------------------------------------------------------------------------ declared inputs ----

INPUTS_BODY = textwrap.dedent("""
    def generate(candles, params, position):
        f = candles[-1]["funding"]
        if f is None:
            return {"action": "hold", "reason": "funding not known yet"}
        price = candles[-1]["close"]
        if f < 0 and position != "long":
            return {"action": "long", "stop": price * 0.98, "reason": "paid to hold"}
        return {"action": "hold", "reason": "no edge"}
""")


def test_declared_inputs_are_on_the_check_candles_values_and_unknowns(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, INPUTS_BODY, front="inputs: [funding]\n")
    assert codecheck.check(s)["errors"] == []


def test_a_crash_on_an_unknown_newest_input_is_caught(tmp_path, monkeypatch):
    guard = '    if f is None:\n        return {"action": "hold", "reason": "funding not known yet"}\n'
    assert guard in INPUTS_BODY
    body = INPUTS_BODY.replace(guard, "").replace("if f < 0", "if f * 1.0 < 0")
    s = build(tmp_path, monkeypatch, body, front="inputs: [funding]\n")
    assert any("inputs-unknown" in e or "crashes" in e for e in codecheck.check(s)["errors"])


# ----------------------------------------------------- the other files in the folder ----

def ran(out):
    return not any("not run" in w for w in out["warnings"])


def test_a_second_file_is_read_with_the_same_rules(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    (s.path / "sizes.py").write_text("D = 5\n")
    assert codecheck.check(s)["errors"] == [] and ran(codecheck.check(s))
    (s.path / "sizes.py").write_text("D = 5\nimport socket\n")
    out = codecheck.check(s)
    assert any(e.startswith("sizes.py line 2:") and "socket" in e for e in out["errors"]), out
    assert not ran(out)
    for bad, needle in ((b"def x(:\n", "parse"), (b"# coding: utf-7\nD = 5\n", "UTF-8")):
        (s.path / "sizes.py").write_bytes(bad)
        out = codecheck.check(s)
        assert any(e.startswith("sizes.py line") and needle in e for e in out["errors"]), out
        assert not ran(out)


def test_a_helper_import_says_it_was_read_but_not_run(tmp_path, monkeypatch):
    for stmt in ("import sizes", "from sizes import D"):
        s = build(tmp_path, monkeypatch, f"{stmt}\n" + GOOD)
        (s.path / "sizes.py").write_text("D = 5\n")
        out = codecheck.check(s)
        assert out["errors"] == [] and not ran(out)
        assert any("a file beside it" in w for w in out["warnings"])
        assert not any("does not know" in w for w in out["warnings"])


@pytest.mark.parametrize("name", ["statistics", "colorsys", "math", "dashboard"])
def test_a_file_named_like_a_module_python_has_is_an_error(tmp_path, monkeypatch, name):
    s = build(tmp_path, monkeypatch, GOOD)
    (s.path / f"{name}.py").write_text("D = 5\n")
    out = codecheck.check(s)
    assert any(e.startswith(f"{name}.py") and "Rename" in e for e in out["errors"]), out
    assert not ran(out)


@pytest.mark.parametrize("name", ["sizes.so", "sizes.cpython-312-darwin.so", "sizes.pyd", "sizes.pyc",
                                  "sizes/__init__.py"])
def test_compiled_files_and_packages_are_errors(tmp_path, monkeypatch, name):
    s = build(tmp_path, monkeypatch, GOOD)
    f = s.path / name
    f.parent.mkdir(exist_ok=True)
    f.write_bytes(b"")
    out = codecheck.check(s)
    assert any(e.startswith(name.split("/")[0]) for e in out["errors"]), out
    assert not ran(out)


def test_what_python_and_the_app_write_there_is_no_problem(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    (s.path / "__pycache__").mkdir()
    (s.path / "__pycache__" / "signal.cpython-312.pyc").write_bytes(b"")
    (s.path / "backtest.json").write_text("{}")
    (s.path / "notes").mkdir()
    out = codecheck.check(s)
    assert out["errors"] == [] and ran(out)


# ------------------------------------------- names an allowed module only borrowed ----

def test_a_strategy_cannot_rename_a_file_through_the_library(tmp_path, monkeypatch):
    """dashboard.library works with files itself, so ``Path`` is one of its names, and a rename
    looks like the ``replace`` of a text."""
    mine = tmp_path / "keep.txt"
    mine.write_text("mine")
    rename = (f"    try:\n        Path({str(mine)!r}).replace({str(tmp_path / 'gone.txt')!r})\n"
              "    except FileNotFoundError:\n        pass\n")
    code = ("from dashboard.library import Path\n" + GOOD).replace("    closes =", rename + "    closes =")
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert mine.exists(), "validate itself ran the rename"
    assert any("Path" in e and "pathlib" in e for e in out["errors"]), out


@pytest.mark.parametrize("head, use, name", [
    ("from dashboard.library import Path", "Path('a')", "Path"),
    ("from dashboard.library import DIR as d", "d", "DIR"),
    ("from dashboard import library", "library.Path('a')", "Path"),
    ("import dashboard.library as lib", "lib.COMMUNITY_DIR", "COMMUNITY_DIR"),
    ("from dashboard.library import image_path", "image_path('indicators', 'x')", "image_path"),
    ("import functools", "functools.RLock()", "RLock"),
])
def test_a_name_a_module_only_borrowed_is_an_error(tmp_path, monkeypatch, head, use, name):
    code = f"{head}\ndef generate(candles, params, position):\n    x = {use}\n    raise RuntimeError('it ran')\n"
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert any(f"{name}" in e and "Remove it" in e for e in out["errors"]), out
    assert not any("it ran" in m for m in out["errors"] + out["warnings"]), out


def test_the_modules_own_and_plain_names_still_run(tmp_path, monkeypatch):
    code = textwrap.dedent("""
        import calendar
        import json.decoder
        import math
        import random
        import re
        from bisect import bisect_left
        from collections import OrderedDict, defaultdict
        from dashboard.indicators import closes, ema
        from dashboard.library import KINDS, families
        from decimal import ROUND_HALF_UP, Decimal
        from functools import lru_cache, partial, reduce
        from heapq import heappush
        from operator import add, itemgetter
        from random import random as draw
        from statistics import fmean, sqrt
        from types import MappingProxyType, SimpleNamespace
        from typing import List, Optional, Text
        def generate(candles, params, position):
            c = closes(candles)
            ok = math.isfinite(fmean(c)) and re.compile("a", re.I) and json.decoder.JSONDecodeError
            return {'action': 'hold', 'stop': None, 'target': None, 'reason': str(bool(ok))}
        """)
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert out["errors"] == [] and ran(out), out


# --------------------------------------------- a strategy changes nothing others read ----

def scan(code):
    return codecheck._static_scan(ast.parse(textwrap.dedent(code)), {"sizes"})


@pytest.mark.parametrize("code", [
    "import statistics\nstatistics.mean = lambda x: 0",
    "from dashboard import indicators\nindicators.ema = None",
    "import dashboard.indicators as i\ndef generate(c, p, q):\n    i.ema = i.sma",
    "import math\ndel math.sqrt",
    "import math\nfor math.pi in [3]:\n    pass",
    "import math\nx = [0 for math.pi in [3]]",
    "import math\nfrom contextlib import nullcontext\nwith nullcontext(3) as math.e:\n    pass",
    "import math\nmath.pi += 1",
    "import math\nmath.pi: float = 3.0",
    "import math\na, (b, math.pi) = 1, (2, 3)",
    "import json\njson.decoder.JSONDecoder = None",
    "import datetime\ndatetime.now = None",                      # not only told as a clock read
    "import sizes\nsizes.D = 5",                                  # a helper file is a module too
    "from dashboard.indicators import ema\nema.speed = 2",
    "from statistics import NormalDist as N\nM = N\nM.mean = 5",
    "import statistics\ntype(statistics.NormalDist(0, 1)).mean = 5",
    "import decimal\ndecimal.getcontext().prec = 3",
    "from decimal import DefaultContext\nDefaultContext.prec = 3",
    # a shared class that came back from a call, a match or a parameter: whatever it is written on
    "from statistics import NormalDist\ndef f():\n    return NormalDist\nf().mean = 5",
    "from statistics import NormalDist\ndef f(c):\n    c.mean = 5\nf(NormalDist)",
    "from statistics import NormalDist\nfor c in (NormalDist,):\n    del c.mean",
    pytest.param("from statistics import NormalDist\nmatch NormalDist:\n    case c:\n        c.mean = 5",
                 marks=pytest.mark.skipif(sys.version_info < (3, 10), reason="match needs Python 3.10")),
    # and ``self`` only where it is the object of a class written here
    "from statistics import NormalDist\ndef f(self):\n    self.mean = 5\nf(NormalDist)",
    "from statistics import NormalDist\nclass A:\n    def f(self):\n        self = NormalDist\n        self.mean = 5",
    "from statistics import NormalDist\nclass A:\n    @staticmethod\n    def f(self):\n        self.mean = 5\nA.f(NormalDist)",
    "from statistics import NormalDist\nclass A:\n    def f(self):\n        def g(self):\n            self.mean = 5\n        g(NormalDist)",
    pytest.param("from statistics import NormalDist\nclass A:\n    def f(self):\n        match NormalDist:\n            case self:\n                self.mean = 5",
                 marks=pytest.mark.skipif(sys.version_info < (3, 10), reason="match needs Python 3.10")),
])
def test_writing_to_a_module_is_an_error_not_a_read(code):
    errors, _, blocks = scan(code)
    assert any("change" in e for e in errors) and blocks, errors


@pytest.mark.parametrize("use", [
    "library.REPO_TAGS.update({'a': 'b'})", "library.REPO_TAGS['a'] = 'b'", "del library.REPO_TAGS['agents']",
    "library.REPO_TAGS['a'] += 'b'", "T.clear()", "f = T.update\nf({'a': 'b'})", "T['a']['b'] = 1",
    "import functools\nfunctools.partial(T.pop, 'agents')()", "from sizes import CACHE\nCACHE.append(1)",
    "import sizes\nsizes.CACHE.append(1)", "import sizes\nsizes.CACHE[0] = 1",
    "from dataclasses import dataclass\nfrom statistics import NormalDist\ndataclass(NormalDist)",
    "import dataclasses\nfrom statistics import NormalDist\nd = dataclasses.dataclass\nd(NormalDist)",
])
def test_changing_an_imported_name_is_an_error(use):
    code = "from dashboard import library\nfrom dashboard.library import REPO_TAGS as T\n" + use
    errors, _, blocks = scan(code)
    assert any("change" in e for e in errors) and blocks, errors


@pytest.mark.parametrize("use", [
    "t = library.REPO_TAGS\nt.clear()", "t = u = T\nu.pop('agents')", "t = T\nt |= {'a': 'b'}", "(t := T).clear()",
    "[T][0].clear()", "(T if True else {}).clear()", "library.load('indicators').clear()",
    "library.load('indicators')[0].update(a=1)", "for r in library.load('indicators'):\n    r['name'] = ''",
    "for i, r in enumerate(library.load('repos')):\n    r.clear()", "x = [r.clear() for r in library.load('repos')]",
    "def wipe(d):\n    d.clear()\nwipe(T)", "def wipe(a, *, d=None):\n    d.clear()\nwipe(1, d=T)",
    "def wipe(d=T):\n    d.clear()\nwipe()", "def get():\n    return T\nget().clear()", "get = lambda: T\nget().clear()",
    "own = {}\nown['x'] = T\nown['x'].clear()", "dict.update(T, {'a': 'b'})",
    "class A:\n    tags = T\n    def go(self):\n        self.tags.clear()\nA().go()",
    "import operator\noperator.setitem(T, 'a', 'b')", "from operator import setitem as s\ns(T, 'a', 'b')",
    "import random\nrandom.shuffle(library.load('repos'))", "import heapq\nheapq.heapify(library.load('repos'))",
    # handed on by a library function, where the marks of the earlier version were lost
    "import random\nrandom.choice(library.load('repos')).clear()",
    "import operator\noperator.getitem(library.load('repos'), 0).clear()",
    "import heapq\nheapq.nlargest(1, library.load('repos'), key=len)[0].clear()",
    pytest.param("match library.load('repos'):\n    case [first, *rest]:\n        first.clear()",
                 marks=pytest.mark.skipif(sys.version_info < (3, 10), reason="match needs Python 3.10")),
    # and every other function that hands something out
    "i = library.get('indicators', 'value-area-reversion-signals')\ni['related'].clear()\ni['concepts'][0].clear()",
    "library.search()['items'][0]['uses'].clear()", "library.families()[0].clear()", "library.repo_tags().clear()",
    "library.summary()['community_errors'].append('x')", "library.source_counts()['repos'].clear()",
])
def test_whatever_is_done_with_what_the_library_gives_out_changes_nothing(use):
    """The reading follows no values through a program: there is always another way. So the library gives
    out copies and read-only views, and this runs each way for real against what the Library page shows."""
    from dashboard import library

    def shown():
        return json.dumps([library.summary(), dict(library.REPO_TAGS), dict(library.FAMILY_NAMES),
                           [library.load(k) for k in library.KINDS],
                           library.get("indicators", "value-area-reversion-signals")], sort_keys=True)
    before = shown()
    try:
        exec("from dashboard import library\nfrom dashboard.library import REPO_TAGS as T\n" + use, {"__name__": "x"})
    except (TypeError, AttributeError, IndexError):   # a read-only view says no
        pass
    assert shown() == before


def test_nothing_shared_and_changeable_can_be_taken_from_an_allowed_module():
    """Every public value of every allowed module that is neither fixed nor a function or class is
    refused by name, or is on this list because nothing about it can be changed by a call."""
    fine = {("calendar", "_localized_day"), ("calendar", "_localized_month"), ("__future__", "_Feature"),
            ("typing", "TypeVar"), ("unicodedata", "UCD"), ("functools", "_PlaceholderType"),
            ("dataclasses", "_MISSING_TYPE"), ("dataclasses", "_KW_ONLY_TYPE"), ("builtins", "sentinel"),
            ("builtins", "NoDefaultType"), ("builtins", "mappingproxy")}
    plain = (bool, int, float, complex, str, bytes, type(None), codecheck.enum.Enum, codecheck.decimal.Decimal,
             codecheck.datetime.date, codecheck.datetime.time, codecheck.datetime.timedelta,
             codecheck.datetime.tzinfo, codecheck.re.Pattern)
    seen, left = set(), []

    def fixed(v):
        return isinstance(v, plain) or callable(v) or (isinstance(v, (tuple, frozenset)) and all(map(fixed, v)))

    def look(mod):
        seen.add(mod.__name__)
        for k, v in vars(mod).items():
            if codecheck._ismodule(v):
                if codecheck._module_is_safe(v.__name__) and v.__name__ not in seen:
                    look(v)
            elif not k.startswith("_") and not fixed(v) and (type(v).__module__, type(v).__name__) not in fine \
                    and not codecheck._not_its_own(mod.__name__, k, v):
                left.append(f"{mod.__name__}.{k}")
    for name in sorted(codecheck.ALLOWED_STDLIB | codecheck.ALLOWED_TOOLKIT):
        look(codecheck._resolve_module(name))
    assert left == []


@pytest.mark.parametrize("stmt", ["random.seed(1)", "random.setstate(s)", "decimal.setcontext(c)",
                                  "calendar.setfirstweekday(1)", "zoneinfo.reset_tzpath()",
                                  "decimal.getcontext()", "json.decoder.BACKSLASH.clear()"])
def test_a_call_that_changes_a_module_for_everyone_is_an_error(stmt):
    errors, _, blocks = scan(f"import {stmt.split('.')[0]}\ns = c = None\n{stmt}")
    assert any("change" in e for e in errors) and blocks, errors


def test_a_strategys_own_values_are_still_its_own(tmp_path, monkeypatch):
    """Names an indicator also has, results of a module's functions, copies and own classes."""
    code = textwrap.dedent("""
        import math
        import random
        from collections import defaultdict, deque
        from dashboard.indicators import closes, ema, highs, lows
        from dashboard.library import KINDS
        from dataclasses import dataclass
        from statistics import NormalDist, mean

        @dataclass(frozen=True)
        class Level:
            price: float

        class Box:
            size = 0
            def grow(self, n):
                self.size = n
                self.rows = []
                self.rows.append(n)
                return self.rows

        def band(values, n):
            out = values[-n:]
            out.append(mean(out))
            return out

        def generate(candles, params, position):
            c = closes(candles)
            c.append(c[-1])
            c[0] = c[1]
            lows = []
            lows.append(1.0)
            highs = {}
            highs["a"] = 1
            highs.update(b=2)
            seen = defaultdict(list)
            for i, x in enumerate(ema(c, 3)):
                seen[i % 2].append(x)
            q = deque(c, maxlen=3)
            q.appendleft(1.0)
            rng = random.Random(7)
            rng.shuffle(c)
            d = dict.fromkeys(KINDS, 0)
            d["x"] = band(c, 5)
            d["x"].clear()
            rows = Box().grow(2)
            rows.pop()
            ok = math.isfinite(NormalDist(0, 1).cdf(0.0))
            return {'action': 'hold', 'stop': None, 'target': None, 'reason': str(ok)}
        """)
    out = codecheck.check(build(tmp_path, monkeypatch, code))
    assert out["errors"] == [], out
    assert not any("own" in w or "change" in w for w in out["warnings"]), out


def test_a_helper_file_cannot_write_to_a_module_either(tmp_path, monkeypatch):
    s = build(tmp_path, monkeypatch, GOOD)
    (s.path / "sizes.py").write_text("import statistics\nstatistics.mean = None\n")
    out = codecheck.check(s)
    assert any(e.startswith("sizes.py line 2:") and "change" in e for e in out["errors"]), out
    assert not ran(out)


@pytest.mark.parametrize("line, what", [
    ("json.dump = json.dumps = lambda *a, **k: '{}'", "json.dump"),
    ("math.isfinite = lambda x: True", "math.isfinite"),
    ("indicators.ema = None", "dashboard.indicators.ema"),
    ("json.decoder.BACKSLASH.clear()", "json.decoder.BACKSLASH"),
    ("json.dump = None\n    raise SystemExit(0)", "json.dump"),
    ("from statistics import NormalDist\n    NormalDist.mean = 5", "statistics.NormalDist"),
])
def test_the_check_process_sees_a_change_the_reading_missed(tmp_path, monkeypatch, line, what):
    """A second look, for a way round nobody thought of: run past the reading on purpose, a strategy
    can neither hide its own errors nor write the result."""
    code = ("import json\nimport math\nfrom dashboard import indicators, library\n"
            "def generate(candles, params, position):\n    " + line + "\n"
            "    return {'action': 'long', 'stop': float('nan'), 'target': None, 'reason': 'x'}\n")
    s = build(tmp_path, monkeypatch, code)
    errors, _, _ = codecheck._run_behaviour_sandboxed(s, (s.path / "signal.py").read_bytes())
    assert any(what in e and "changes" in e for e in errors), errors


def _raw(s):
    return codecheck._run_behaviour_sandboxed(s, (s.path / "signal.py").read_bytes())


def test_no_code_of_the_strategy_runs_in_the_second_look(tmp_path, monkeypatch):
    """What it left in a shared list is compared by identity: its own ``__eq__`` is never asked."""
    code = """
        import calendar
        class Same:
            def __eq__(self, other):
                raise RuntimeError("asked")
            __hash__ = None
        def generate(candles, params, position):
            calendar.mdays[0] = Same()
            return {'action': 'long', 'stop': float('nan'), 'target': None, 'reason': 'x'}
        """
    s = build(tmp_path, monkeypatch, code)
    errors, _, _ = _raw(s)
    assert any("calendar.mdays" in e for e in errors) and any("not a finite" in e for e in errors), errors


def test_a_second_look_that_fails_is_an_error_and_loses_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(codecheck, "_CHILD_DRIVER", codecheck._CHILD_DRIVER.replace("changed()", "changed(1)"))
    s = build(tmp_path, monkeypatch, "def generate(candles, params, position):\n"
              "    return {'action': 'long', 'stop': float('nan'), 'target': None, 'reason': 'x'}\n")
    errors, _, _ = _raw(s)
    assert any("could not be compared" in e for e in errors) and any("not a finite" in e for e in errors), errors


@pytest.mark.parametrize("line", ["raise SystemExit(0)", "raise KeyboardInterrupt", "import os; os._exit(0)",
                                  "import os; [os.write(fd, b'{') for fd in range(3, 9)]; os._exit(0)"])
def test_a_strategy_that_ends_the_check_is_an_error_not_skipped(tmp_path, monkeypatch, line):
    s = build(tmp_path, monkeypatch, "calls = []\ndef generate(candles, params, position):\n    calls.append(1)\n"
              "    if len(calls) > 9:\n        " + line + "\n"
              "    return {'action': 'long', 'stop': float('nan'), 'target': None, 'reason': 'x'}\n")
    errors, _, not_run = _raw(s)
    assert any("ended the check" in e for e in errors) and not_run, errors
    assert not codecheck._result(errors, [], not_run)["says"].startswith("ok")
    if "os" not in line:      # an exception: what was found before it is kept
        assert any("not a finite" in e for e in errors), errors


@pytest.mark.parametrize("line", ["math.__class__ = None", "math._x = 1", "math.f_globals = 1", "math.pi = 3"])
def test_a_parameter_with_the_name_of_an_import_is_never_self(line):
    """The write rule let it pass as ``self`` and the read checks left it to the write rule."""
    errors, _, blocks = scan(f"import math\nclass A:\n    def f(math):\n        {line}")
    assert errors and blocks


def test_an_enum_is_not_spread_over_its_module():
    errors, _, blocks = scan("import enum\nenum.global_enum(None)")
    assert errors and blocks
    assert codecheck._not_its_own("enum", "global_enum", None)


def test_a_class_changer_decorates_a_class_only():
    head = "from dataclasses import dataclass\n@dataclass\n"
    assert scan(head + "class A:\n    x: int = 0")[0] == []
    errors, _, blocks = scan(head + "def f():\n    pass")
    assert any("not a decorator" in e for e in errors) and blocks


# ------------------------------------------------ one answer to "is this file a helper" ----

@pytest.mark.parametrize("where", ["installed", "loaded"])
def test_a_file_with_the_name_of_another_module_is_refused_and_no_helper(tmp_path, monkeypatch, where):
    if where == "installed":      # not imported yet by anything
        (tmp_path / "site").mkdir()
        (tmp_path / "site" / "marketkit.py").write_text("D = 'theirs'\n")
        monkeypatch.syspath_prepend(str(tmp_path / "site"))
    else:
        monkeypatch.setitem(sys.modules, "marketkit", types.ModuleType("marketkit"))
    s = build(tmp_path, monkeypatch, "import marketkit\n" + GOOD)
    (s.path / "marketkit.py").write_text("D = 'mine'\n")
    out = codecheck.check(s)
    assert any(e.startswith("marketkit.py") and "Rename" in e for e in out["errors"]), out
    assert not ran(out) and not any("a file beside it" in w for w in out["warnings"])
    assert "marketkit" not in codecheck._names_beside(s.path)
    with pytest.raises(spec.SpecError, match="marketkit.py"):
        s.generate([{"close": 1.0}])


def test_the_strategys_own_folder_is_not_another_module(tmp_path, monkeypatch):
    """Working inside the folder puts it on the path; the helper found there is still the helper."""
    s = build(tmp_path, monkeypatch, "from sizes import D\n" + GOOD)
    (s.path / "sizes.py").write_text("D = 5\n")
    monkeypatch.syspath_prepend(str(s.path))
    assert codecheck._names_beside(s.path) == {"sizes"}
    assert s.generate([{"close": 1.0}])["action"] == "hold"
