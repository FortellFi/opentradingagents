"""The What-if view rendered in node against the shape /api/whatif serves (static/whatif.js).

Runs the page's own ``whatifSection`` render function with the real ``esc`` from util.js, so a
renamed field or a missing escape breaks the test, not just the live page. The payload carries
a strategy, symbol and reason full of HTML metacharacters, and the test asserts they come back
escaped (no raw ``<script>`` survives) while the headline numbers still render.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")


def _module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = """
const document = {querySelector: () => null, addEventListener: () => {}};
__UTIL__
// the formatters the What-if view asks state.js for; faithful enough for a render test
const fmtUsd = (v, d = 2) => "$" + Number(v).toFixed(d);
const fmtUsdS = (v, d = 2) => (v >= 0 ? "+$" : "-$") + Math.abs(Number(v)).toFixed(d);
const render = () => {};
const getJSON = async () => ({});
const DV = {gv: "all", heroMode: "whatif"};
__WHATIF__
const out = whatifSection(__PAYLOAD__, {rule: null, q: "", loading: false, err: null});
console.log(JSON.stringify({html: out}));
"""

EVIL = "<script>alert('x')</script>\" onload=\"y"

PAYLOAD = {
    "headline": {"signals": 3, "wins": 1, "losses": 1, "open": 1, "unclear": 0, "finished": 2,
                 "net_r": 1.5, "net_usd": 3.0, "open_r": 0.2, "risk_per_trade_usd": 2.0,
                 "risk_label": "your current risk per trade", "catching_up": 0},
    "by_rule": [{"rule": "max_open_positions", "label": EVIL, "count": 3, "wins": 1, "losses": 1,
                 "open": 1, "unclear": 0, "finished": 2, "net_r": 1.5, "net_usd": 3.0,
                 "verdict": "too few to tell"}],
    "signals": [{"at": 1700000000, "strategy": EVIL, "symbol": EVIL, "side": "long",
                 "connection": "acc1", "entry": 100.0, "stop": 98.0, "target": 104.0,
                 "rule": "max_open_positions", "reason": EVIL, "ended": "target", "r": 2.0,
                 "usd": 4.0, "estimated": True}],
    "curve": [[1700000000, 1.0], [1700003600, 2.0]],
    "real_curve": [[1700000000, 0.5]],
    "all_at_once": {"trades": 2, "max_concurrent": 2, "worst_drawdown_r": 1.0,
                    "worst_drawdown_usd": 2.0, "floor_usd": 10.0, "floor_breached": False,
                    "floor_breached_at": None},
    "extra_slots": {"max_open_positions": 3,
                    "rows": [{"extra": 1, "limit": 4, "taken": 2, "net_r": 1.5, "net_usd": 3.0}]},
    "min_finished": 20,
    "says": ["3 signals were not traded. They would have made +1.5 R."],
    "disclaimer": "An estimate from past prices, not advice.",
}


def _run(payload):
    src = (HARNESS
           .replace("__UTIL__", _module("util"))
           .replace("__WHATIF__", _module("whatif"))
           .replace("__PAYLOAD__", json.dumps(payload)))
    p = subprocess.run(["node", "--input-type=module", "-e", src], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["html"]


def test_renders_headline_and_rule_and_list():
    html = _run(PAYLOAD)
    assert "What if" in html
    assert "+1.5 R" in html                      # the headline result
    assert "too few to tell" in html             # the rule verdict
    assert "hit target" in html                  # the outcome word
    assert "estimate" in html                    # the removed/changed-strategy mark
    assert "If you had taken every one" in html  # the honesty block
    assert "+1 slot" in html                     # the extra-slots replay


def test_escapes_everything_put_in_html():
    html = _run(PAYLOAD)
    assert "<script>" not in html                # the evil strategy/symbol/reason is escaped
    assert "&lt;script&gt;" in html
    assert " onload=\"y" not in html             # the attribute-break attempt is neutralised


def test_empty_state():
    payload = {"headline": {"signals": 0, "catching_up": 0}, "says": []}
    html = _run(payload)
    assert "Every signal was traded" in html


def test_catching_up_state():
    payload = {"headline": {"signals": 0, "catching_up": 4}, "says": []}
    html = _run(payload)
    assert "catching up" in html
