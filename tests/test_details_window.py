"""The human-friendly Details window (static/details.js: buildWindow).

No raw JSON on show. The window is structured into What happened / What it means / What you can
do, plus small labelled facts (venue, what we asked for in words, the answer code). The original
venue text is never printed; it is kept only behind the Copy button (data-detailraw). Run in node
with a tiny document stub so buildWindow (which builds a DOM node) executes.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helper")

RAW = ('Fortell GET /perps/positions failed (422): {"error":"This wallet has no active Perps '
       'evaluation.","code":"no_challenge","ledgers":{"challenge":{"active":false}}}')


def _run(detail, title, say):
    util = re.sub(r"^export ", "", re.sub(r"^import .*;$", "", (STATIC / "util.js").read_text(), flags=re.M), flags=re.M)
    det = re.sub(r"^export ", "", re.sub(r"^import .*;$", "", (STATIC / "details.js").read_text(), flags=re.M), flags=re.M)
    stub = ("const document={createElement:()=>({dataset:{},setAttribute(){},"
            "set innerHTML(h){this._h=h;},get innerHTML(){return this._h;}}),"
            "addEventListener(){}};\n")
    call = f"const el=buildWindow({json.dumps(detail)},{json.dumps(title)},{json.dumps(say)});console.log(JSON.stringify({{html:el.innerHTML,raw:el.dataset.detailraw}}));"
    harness = stub + util + "\n" + det + "\n" + call
    p = subprocess.run(["node", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_structured_no_raw_json_on_show():
    out = _run(RAW, "Account 1 ended", "Fortell said: This wallet has no active Perps evaluation")
    html = out["html"]
    assert "What happened" in html and "What it means" in html and "What you can do" in html
    # the plain sentence is the headline; the raw JSON body is never printed
    assert "This wallet has no active Perps evaluation" in html
    assert "ledgers" not in html and '{"error"' not in html and "no_challenge" not in html.split("Answer code")[0]
    # the facts: venue, what we asked for in words, the answer code (status + code)
    assert "Fortell" in html and "Read your positions" in html and "422" in html
    # the original text is kept only for the Copy button
    assert out["raw"] == RAW and "Copy technical text" in html


def test_unknown_error_gets_honest_general_text():
    out = _run("some opaque adapter failure with no shape", "Details", "")
    html = out["html"]
    assert "What happened" in html and "What it means" in html
    assert "no plain summary" in html.lower() or "keeps happening" in html.lower()
