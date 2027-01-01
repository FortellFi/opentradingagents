"""Strategy weights on the page (static/weights.js), run in node on the shape /api/weights serves:
each live strategy has its row, above 100% needs its tick, text is escaped."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import weights

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")

HARNESS = """
const document = {addEventListener: () => {}, getElementById: () => null, querySelector: () => null};
__UTIL__
const itip = t => `<i data-tip="${esc(t)}"></i>`;
const hereOnly = h => h;
const fmtUsdS = v => (v < 0 ? "-$" : "+$") + Math.abs(v).toFixed(2);
const S = {data: {trading: {limits: __LIMITS__}}};
let POSTED = null;
const getJSON = async () => { if (__FAIL__) throw new Error("<b>server</b> down"); return __DATA__; };
const post = async (u, b) => { POSTED = {u, b}; return __DATA__; };
__WEIGHTS__
const loading = weightsHTML();
await wgLoad();
if (__EDIT__){ WG.edit = __EDIT__; WG.confirm = __CONFIRM__; }
const html = weightsHTML();
if (__SAVE__ && wgReady()) await wgSend(wgBody(), "Saved.");
console.log(JSON.stringify({loading, html, posted: POSTED}));
"""

ROW = {"strategy": "sample-trend", "symbol": "ZEPHUSDT", "connection": "demo-exchange", "trades": 32,
       "average_r": -0.2, "weight_pct": 80.0, "target_pct": 70.0, "cap_pct": None, "held_by": None, "fallback": False,
       "needs": "It moves when its average, after shrinking, is below -0.13R.", "says": "x", "problem": None}


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    src = 'var assetMark = () => "";\n' + src  # stub the asset-mark import the harness drops
    return re.sub(r"^export ", "", src, flags=re.M)


def show(on=False, rows=(), edit=None, confirm=False, save=False, fail=False, limits=None, max_pct=100, **status):
    st = weights.status({"setting": weights.validate({"on": on, "max_pct": max_pct}), "is_default": not on,
                         "set_by": "dashboard" if on else None, "set_at": None, "problem": None})
    data = {"weights": {**st, **status}, "rows": list(rows), "says": ""}
    js = HARNESS
    for k, v in {"UTIL": _module("util"), "WEIGHTS": _module("weights"), "DATA": json.dumps(data),
                 "LIMITS": json.dumps({"max_risk_per_trade_usd": 10} if limits is None else limits),
                 "EDIT": json.dumps(edit), "CONFIRM": json.dumps(confirm), "SAVE": json.dumps(save),
                 "FAIL": json.dumps(fail)}.items():
        js = js.replace(f"__{k}__", v)
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


ABOVE = {"on": True, "floor_pct": "50", "max_pct": "150"}


def save_off(html):
    return bool(re.search(r"data-wgsave[^>]*disabled", html))


def test_it_shows_off_with_nothing_to_fill_in():
    out = show()
    assert "Loading" in out["loading"] and "off by default" in out["html"]
    assert re.search(r'data-wgon="0" aria-pressed="true"', out["html"]) and save_off(out["html"])
    assert "pf-num" not in out["html"] and "not an edge" in out["html"]


def test_each_live_strategy_has_its_trades_average_weight_and_what_it_needs():
    html = show(on=True, rows=[ROW])["html"]
    assert "sample-trend" in html and "32 trades" in html and "80%, heading to 70%" in html
    assert "-$2.00" in html and "-0.20R" in html      # -0.2R at the user's $10 a trade
    assert "It moves when" in html and "Never above" in html and "Remove" not in html
    html = show(on=True, rows=[{**ROW, "cap_pct": 60.0, "held_by": "your cap", "weight_pct": 60.0}])["html"]
    assert "60%, at your cap" in html and "Remove" in html
    assert "-0.20R" in show(on=True, rows=[ROW], limits={})["html"]
    assert "heading" not in show(on=True, rows=[{**ROW, "target_pct": 76.0}])["html"]   # under 5 points: it stays


def test_on_with_no_live_strategy_says_so():
    assert "No live strategy yet" in show(on=True)["html"]


def test_above_100_cannot_be_saved_without_the_tick():
    out = show(on=True, edit=ABOVE, save=True)
    assert save_off(out["html"]) and out["posted"] is None and "data-wgconfirm" in out["html"]
    out = show(on=True, edit=ABOVE, confirm=True, save=True)
    assert out["posted"] == {"u": "/api/weights", "b": {"on": True, "floor_pct": 50, "max_pct": 150, "confirm_above": True}}


def test_the_tick_is_never_sent_for_a_choice_that_needs_none():
    out = show(edit={**ABOVE, "max_pct": "100"}, confirm=True, save=True)
    assert out["posted"]["b"] == {"on": True, "floor_pct": 50, "max_pct": 100}
    out = show(on=True, edit={**ABOVE, "on": False}, confirm=True, save=True)
    assert out["posted"]["b"] == {"on": False}


def test_everything_from_outside_is_escaped():
    evil = "<img src=x onerror=1>"
    html = show(on=True, rows=[{**ROW, "strategy": evil, "symbol": evil, "connection": evil, "needs": evil,
                                "weight_pct": evil, "trades": evil}])["html"]
    assert "<img" not in html


def test_what_cannot_be_read_is_said():
    html = show(on=True, rows=[{**ROW, "fallback": True, "says": "A line cannot be read: 80%."}],
                problem="weights.json cannot be read")["html"]
    assert html.count('role="alert"') == 2 and "A line cannot be read" in html and not save_off(html)
    html = show(fail=True)["html"]
    assert "This could not be read" in html and "<b>server</b>" not in html


def test_page_text_has_no_dash_dot_or_bullet_decoration():
    code = "\n".join(line for line in _module("weights").splitlines() if not line.strip().startswith(("/*", "*", "//")))
    assert not re.search("[\u2014\u2013\u00b7\u2022]", code)
