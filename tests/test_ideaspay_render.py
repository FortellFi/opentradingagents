"""The "Which ideas pay off" page rendered in node against the shape /api/ideas serves. No network,
no DOM: the page's own ipPaint runs over a fixture. Proves the by-kind / by-class / by-timeframe
tables show tried, passed and the likely range, that a group is called out only when the API says it
stands out, that the conclusion and luck note show, and that the empty state renders."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _grp(group, tried, passed, lo, hi, stands=None):
    return {"group": group, "tried": tried, "passed": passed, "near_misses": 0, "missed": {},
            "strategies": [], "lessons": [], "pass_share": passed / tried if tried else 0,
            "range": {"low": lo, "high": hi}, "missed_most": None, "stands_out": stands}


REPORT = {
    "ok": True, "tried": 12, "passed": 5, "overall_share": 0.42, "rules": {}, "main_rule": "...",
    "compared_with_latest": {"passed_by_main_run": 5, "passed_by_latest_run": 4,
                             "says": "5 pass by the main run of each market; by the latest costed run instead, 4."},
    "how": "...", "left_out": {"runs": {}, "strategies": {}, "runs_total": 0},
    "groups": {
        "family": [_grp("trend", 6, 4, 0.4, 0.8, "above"), _grp("mean_reversion", 4, 1, 0.1, 0.5),
                   _grp("breakout", 2, 0, 0.05, 0.4, "below")],
        "asset_class": [_grp("crypto", 7, 3, 0.2, 0.6), _grp("stocks", 5, 2, 0.15, 0.6)],
        "timeframe": [_grp("1h", 6, 3, 0.2, 0.7), _grp("1d", 6, 2, 0.1, 0.5)],
    },
    "strategies": [], "labels": {},
    "after": {"passed": 5, "on_paper": ["a"], "paper": [], "live": [], "enough_at": 20,
              "says": "5 passed; 1 of them went to paper; none has 20 paper trades yet, too few to judge."},
    "lessons": "...", "conclusion": "5 of 12 strategies pass today's rules. These leave the overall 42%: trend (above).",
    "luck": "Choosing where to look does not make a passing result less likely to be luck.",
    "says": "...",
}

NEXT = {"ok": True, "seed": 42, "suggestions": [
    {"family": "mean_reversion", "asset_class": "crypto", "timeframe": "4h", "explore": False,
     "record": "mean reversion: 1 of 4 passed", "pair_record": "crypto 4h: never tried",
     "reason": "mean reversion on crypto 4h. 1 of 4 passed; crypto 4h never tried; each drawn by chance."}],
    "says": "mean reversion on crypto 4h."}

HARNESS = """
const el = {innerHTML: "", _h: null};
const document = {querySelector: () => el, addEventListener: () => {}};
__UTIL__
const info = (t, l) => t ? `<button class="itip" aria-label="${esc(l)}" data-tip="${esc(t)}"></button>` : "";
const getJSON = async () => ({});
__IP__
IP.data = __FIX__; IP.loading = false;
IP.next = __NEXT__;
ipPaint();
process.stdout.write(el.innerHTML);
"""


def _run(report, nxt="null"):
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__IP__", _module("ideaspay"))
          .replace("__FIX__", json.dumps(report)).replace("__NEXT__", nxt))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_headline_and_tables():
    out = _run(REPORT)
    assert "Which ideas pay off" in out
    assert "By kind" in out and "By asset class" in out and "By timeframe" in out
    assert ">Mean reversion</td>" in out and ">Stocks</td>" in out
    assert "<th>Asset class</th>" in out and "<th>Timeframe</th>" in out
    assert "(42%)" in out and out.count("strategies pass today") == 1     # one share, said once
    assert "Likely range" in out
    assert "5" in out and "12" in out                     # passed of tried
    assert "Choosing where to look" in out                # the luck note


def test_only_api_flagged_groups_are_called_out():
    out = _run(REPORT)
    # trend is flagged "above", breakout "below"; the others carry no stand-out flag
    assert "stands out" in out                            # trend
    assert "below the rest" in out                        # breakout
    assert out.count("ip-stand") == 2                     # exactly the two the API flagged


def test_what_to_test_next_shows_the_suggestion():
    out = _run(REPORT, json.dumps({**NEXT["suggestions"][0], "says": NEXT["says"]}))
    assert "What to test next" in out
    assert "mean reversion on crypto 4h" in out.lower()
    assert "Draw another" in out
    assert "data-ipask" in out                            # copy for your agent


def test_empty_state_when_nothing_on_record():
    out = _run({"ok": True, "tried": 0, "passed": 0,
                "conclusion": "No strategy has a run with costs charged yet. Backtest one with costs first."})
    assert "No strategy has a run with costs charged yet" in out
    assert "By kind" not in out                           # no tables with nothing to compare


def test_the_page_has_a_way_back_and_is_read_again_each_time_it_is_opened():
    js = f"""
const inner = {{innerHTML: "", _h: null}}, page = {{innerHTML: "", _h: null}};
const document = {{querySelector: s => s === "#v-ideaspay" ? page : s === "#ideaspay" ? inner : null, addEventListener: () => {{}}}};
{_module("util")}
const info = () => "", asked = [], wait = () => new Promise(r => setTimeout(r, 1));
let fail = false;
const getJSON = async u => {{ asked.push(u); if (fail) throw new Error("no answer"); return u === "/api/ideas" ? {json.dumps(REPORT)} : {json.dumps(NEXT)}; }};
{_module("ideaspay")}
const out = {{}};
paintPayoff(true); out.first = inner.innerHTML; await wait(); out.shown = inner.innerHTML; out.page = page.innerHTML;
paintPayoff(false); await wait(); out.poll = [...asked];
paintPayoff(true); out.kept = inner.innerHTML === out.shown; await wait(); out.again = asked.length;
fail = true; paintPayoff(true); await wait(); out.err = inner.innerHTML; const n = asked.length;
paintPayoff(false); await wait(); out.calm = asked.length === n;
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert 'href="#desk"' in o["page"] and "Back to the Desk" in o["page"]
    assert "Reading your runs" in o["first"] and "By timeframe" in o["shown"] and "Mean reversion on crypto 4h" in o["shown"]
    assert o["poll"] == ["/api/ideas", "/api/ideas/next?n=1"]            # a repaint asks nothing
    assert o["kept"] and o["again"] == 3                                 # opened again: the report is read anew
    assert "no answer" in o["err"] and o["calm"]


def test_the_page_is_wired_and_keeps_the_desk_marked():
    app, state, page = ((STATIC / n).read_text() for n in ("app.js", "state.js", "../dashboard.html"))
    assert 'parts[0] === "ideaspay"' in app and 'S.view === "ideaspay" ? "#ideaspay"' in app
    assert 'S.view === "ideaspay" ? "desk"' in state and 'paintPayoff(opened)' in state
    assert '<main class="shell" id="v-ideaspay" hidden' in page
