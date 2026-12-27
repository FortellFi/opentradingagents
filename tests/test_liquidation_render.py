"""The liquidation line in the approval box and the tag on a position, rendered in node from
the real functions in trading.js and desk-v3.js, fed what the engine really writes."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import liquidation as L

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the render functions")


def _fn(file: str, name: str) -> str:
    """One top-level function's source, from its `function name(` line to the closing brace at
    the start of a line."""
    src = (STATIC / file).read_text()
    m = re.search(rf"^(?:export )?function {name}\(.*?^}}$", src, flags=re.M | re.S)
    assert m, f"{name} not found in {file}"
    return re.sub(r"^export ", "", m.group(0))


STUBS = """
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const isNum = x => typeof x === "number" && isFinite(x);
const fmtP = x => isNum(x) ? String(Math.round(x * 100) / 100) : "n/a";
"""


def _run(code: str):
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _approval(checks):
    code = STUBS + _fn("trading.js", "liqApprovalHTML") + \
        f"\nconsole.log(JSON.stringify({json.dumps(checks)}.map(liqApprovalHTML)));"
    return _run(code)


def _tags(positions):
    code = STUBS + _fn("desk-v3.js", "liqPosTag") + \
        f"\nconsole.log(JSON.stringify({json.dumps(positions)}.map(liqPosTag)));"
    return _run(code)


def test_approval_line_only_when_useful():
    before = L.check(60_000, 56_400, "long", 20, "isolated")          # refused at the price now
    unknown = L.check(60_000, 59_400, "long", 20, "isolated")         # not checked above 1x
    ok_1x = L.check(60_000, 57_000, "long", 1, "isolated")            # known fine: nothing shown
    cross = L.check(60_000, 59_400, "long", 5, "cross")
    short_1x = L.check(60_000, 63_000, "short", 1, "isolated")        # unknown, but 1x: not shown
    a, b, c, d, e = _approval([before, unknown, ok_1x, cross, short_1x])
    assert "Liquidation <b class=\"down\">before the stop</b> · at most 5% away · stop 6% away · max 13x · would be refused" in a
    assert "Liquidation: 57000 or closer" in a
    assert "would be refused" not in b and "would be refused" not in d
    assert "Liquidation <b>not checked</b> · at most 5% away · stop 1% away" in b and "max" not in b.split("title")[0]
    assert "Not refused, not called safe" in b and "Why: the venue does not give its maintenance margin" in b
    assert c == "" and e == ""
    assert "not checked" in d and "whole account" in d
    for html in (a, b, d):
        assert "\u2014" not in html


def test_position_tag_only_for_the_venue_figure():
    unknown = L.check(60_000, 59_400, "long", 20, "isolated")
    kept = {k: unknown[k] for k in ("state", "basis", "liquidation", "leverage", "margin_mode", "buffer_pct",
                                    "stop_distance_pct", "liquidation_distance_pct", "max_leverage", "show",
                                    "says", "why")}
    venue_before = {**L.compare_live(60_000, 59_400, "long", 59_500), "at": 1}
    venue_ok = {**L.compare_live(60_000, 59_400, "long", 57_000), "at": 1}
    a, b, c, d = _tags([{"liquidation_check": kept},
                        {"liquidation_check": kept, "liq_compared": venue_before},
                        {"liquidation_check": kept, "liq_compared": venue_ok},
                        {}])
    assert a == ""   # "not checked" is not a tag on a position
    assert 'class="pp-side lqd"' in b and ">liq before stop<" in b and "Nothing is closed for you" in b
    assert c == "" and d == ""
