"""The shared Details helper (dashboard/static/details.js), rendered in node with the real esc.

Item 6: error/reason are shown as a short plain sentence; the original venue text lives behind a
"Details" button that appears ONLY when a sibling `detail` field exists. Every value is escaped.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helper")


def _module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _run(expr: str) -> str:
    # details.js registers DOM listeners behind `typeof document !== "undefined"`, which is false in
    # this bare node run, so only the pure render helpers execute.
    harness = f'{_module("util")}\n{_module("details")}\nconsole.log(JSON.stringify({expr}));'
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_details_button_only_when_a_detail_exists():
    assert _run('detailsButton("")') == ""
    assert _run("detailsButton(null)") == ""
    html = _run('detailsButton("raw venue dump {json}", "Why the venue refused")')
    assert 'class="detbtn"' in html and "data-detailsopen=" in html
    assert "Why the venue refused" in html and ">Details<" in html


def test_details_notice_is_one_short_line_with_the_detail_behind_the_button():
    html = _run('detailsNotice("Could not check positions: rate-limited", "GET /perps/positions 422 {...}", {tone: "down", title: "Could not check positions"})')
    assert 'class="detnote down"' in html
    assert "Could not check positions: rate-limited" in html          # the short sentence, as given
    assert "data-detailsopen=" in html and "GET /perps/positions 422" in html  # the raw is on the button
    # no detail: the notice shows the short line and no Details button
    plain = _run('detailsNotice("live account not read yet", null, {})')
    assert "live account not read yet" in plain and "detbtn" not in plain


def test_details_button_carries_facts_even_without_raw_detail():
    """The row's figures (stop, target, size …) ride on the Details button as an escaped JSON list,
    so a row can open a Details window of facts alone, with no raw venue text."""
    html = _run('detailsButton("", "Details", "SOL long opened", [["Entry", "$140.20"], ["Stop", "$136.00"]])')
    assert 'class="detbtn"' in html and ">Details<" in html          # a button, though detail is empty
    assert "data-detailsfacts=" in html
    assert "Entry" in html and "$140.20" in html and "Stop" in html  # the figures travel with it
    assert "data-detailssay=" in html                                # the short sentence travels too
    # a malformed facts list (not pairs) is ignored, so no button when there is neither detail nor a fact
    assert _run('detailsButton("", "Details", "", [["only-one"], 7])') == ""


def test_details_facts_are_escaped_on_the_button():
    evil = '"><img src=x onerror=1>'
    html = _run(f'detailsButton("", "Details", "", [[{json.dumps(evil)}, {json.dumps(evil)}]])')
    assert "<img" not in html and "&lt;img" in html                  # the facts are escaped in the attribute


def test_details_escapes_hostile_text():
    evil = "<img src=x onerror=1>\" onload=\"y"
    html = _run(f'detailsNotice({json.dumps(evil)}, {json.dumps(evil)}, {{}})')
    assert "<img" not in html and "&lt;img" in html
    assert ' onload="y' not in html
