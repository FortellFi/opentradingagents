"""The one number rule (static/util.js: fmtNum / fmtNumFull / numCut / numHTML).

Run the real helpers in node so a change to the rule breaks the test, not just the live page.
Covers the edge values called out in the task: 0, negatives, a tiny price, the 0.1 and sub-1
band, values that round up across a boundary, a big grouped number, and null / NaN.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's number helpers")


def _run(values):
    src = (STATIC / "util.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    src = re.sub(r"^export ", "", src, flags=re.M)
    harness = src + "\nconst V = __V__;\n" + (
        "const out = V.map(v => ({fmt: fmtNum(v), full: fmtNumFull(v), cut: numCut(v), "
        "html: numHTML(v)}));\nconsole.log(JSON.stringify(out));\n")
    # NaN and null are not JSON; send a sentinel and rebuild in node
    js_values = "[" + ",".join("NaN" if v == "NaN" else "null" if v is None else repr(v) for v in values) + "]"
    harness = harness.replace("__V__", js_values)
    r = subprocess.run(["node", "-e", harness], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_number_rule_edges():
    values = [0, -5, 0.00001234, 0.1, 0.9996, 999.995, 1234567.891, None, "NaN"]
    out = _run(values)
    by = dict(zip(["zero", "neg", "tiny", "tenth", "near1", "roundup", "big", "null", "nan"], out))

    assert by["zero"]["fmt"] == "0" and by["zero"]["cut"] is False
    assert by["neg"]["fmt"] == "\u22125"                 # proper minus, no decimals needed
    # a tiny price keeps three significant figures, never 0.00, and offers the full value
    assert by["tiny"]["fmt"] == "0.0000123" and by["tiny"]["cut"] is True
    assert by["tiny"]["full"] == "0.00001234"
    # 0.1 up to 1 is three decimals, trailing zeros trimmed, nothing hidden
    assert by["tenth"]["fmt"] == "0.1" and by["tenth"]["cut"] is False
    # 0.9996 rounds up across the boundary; the hover keeps the true value
    assert by["near1"]["cut"] is True and by["near1"]["full"] == "0.9996"
    # 1 and above is two decimals with thousands separators; digits hidden -> hover
    assert by["big"]["fmt"] == "1,234,567.89" and by["big"]["cut"] is True
    assert by["big"]["full"] == "1,234,567.891"
    assert "," in by["roundup"]["full"] or by["roundup"]["cut"] is True
    # null and NaN are the shared dash, never "NaN" or "0"
    assert by["null"]["fmt"] == "n/a" and by["nan"]["fmt"] == "n/a"
    assert by["null"]["cut"] is False and by["nan"]["cut"] is False


def test_numhtml_hover_only_when_cut():
    out = _run([100.0, 0.27451765, 5])
    whole, shortened, small = out
    # a value the rule does not shorten carries no hover span
    assert whole["html"] == "100" and "title" not in whole["html"]
    assert small["html"] == "5"
    # a shortened value comes back in a span whose title is the full number
    assert 'class="numcut"' in shortened["html"] and 'title="0.27451765"' in shortened["html"]
    assert ">0.275<" in shortened["html"]
