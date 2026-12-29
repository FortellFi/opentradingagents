"""Trade size while losing on the page (static/sizerule.js), run in node on the shape /api/size-rule
serves: the example comes from the user's own limits, Bigger needs its tick, text is escaped."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import size_rule

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")

HARNESS = """
const document = {addEventListener: () => {}, getElementById: () => null, querySelector: () => null};
__UTIL__
const itip = t => `<i data-tip="${esc(t)}"></i>`;
const fmtUsd = v => "$" + Number(v).toFixed(2);
const hereOnly = h => h;
const S = {data: {trading: {limits: __LIMITS__}}};
let POSTED = null;
const getJSON = async () => { if (__FAIL__) throw new Error("<b>server</b> down"); return __DATA__; };
const post = async (u, b) => { POSTED = {u, b}; return __DATA__; };
__SIZE__
const loading = sizeRuleHTML();
await szLoad();
if (__EDIT__){ SZ.edit = __EDIT__; SZ.confirm = __CONFIRM__; }
const html = sizeRuleHTML();
const dirty = szDirty();
if (__SAVE__) await szSave();
console.log(JSON.stringify({loading, html, dirty, posted: POSTED}));
"""


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def show(rule=None, now=None, edit=None, confirm=False, save=False, fail=False, limits=None, **status):
    loaded = None if rule is None else {"rule": size_rule.validate(rule), "is_default": False, "set_by": "dashboard"}
    data = {"size_while_losing": {**size_rule.status(loaded), **status}, "now": now or {}}
    js = HARNESS
    for k, v in {"UTIL": _module("util"), "SIZE": _module("sizerule"), "DATA": json.dumps(data),
                 "LIMITS": json.dumps({"max_risk_per_trade_usd": 10, "max_total_loss_usd": 100} if limits is None else limits),
                 "EDIT": json.dumps(edit), "CONFIRM": json.dumps(confirm), "SAVE": json.dumps(save),
                 "FAIL": json.dumps(fail)}.items():
        js = js.replace(f"__{k}__", v)
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


BIGGER = {"mode": "bigger", "steps": [{"from_pct": "50", "size_pct": "150"}]}


def save_off(html):
    return bool(re.search(r"data-szsave[^>]*disabled", html))


def test_it_shows_off_and_the_three_choices():
    out = show()
    html = out["html"]
    assert "Loading" in out["loading"]
    assert re.search(r'data-szmode="same" aria-pressed="true"', html) and "off by default" in html
    assert "Smaller" in html and "Bigger" in html and save_off(html) and not out["dirty"]
    assert "pf-num" not in html   # no numbers to fill in while off


def test_the_example_is_from_the_users_own_limits():
    html = show({"mode": "smaller"})["html"]
    assert "A $10.00 risk becomes $5.00 once $50.00 is lost." in html
    html = show({"mode": "smaller"}, limits={})["html"]
    assert "Once 50% of the loss limit is used, a trade risks 50% of the usual amount." in html


def test_bigger_warns_and_cannot_be_saved_without_the_tick():
    html = show(edit=BIGGER)["html"]
    assert "loss limit faster" in html and "data-szconfirm" in html and save_off(html)
    assert "Never above your $10.00 maximum" in html
    out = show(edit=BIGGER, save=True)
    assert out["posted"] is None
    out = show(edit=BIGGER, confirm=True, save=True)
    assert not save_off(out["html"])
    assert out["posted"] == {"u": "/api/size-rule", "b": {"mode": "bigger", "confirm_bigger": True,
                                                         "steps": [{"from_pct": 50, "size_pct": 150}]}}


def test_a_stale_tick_is_never_sent_with_another_choice():
    out = show(edit={"mode": "smaller", "steps": [{"from_pct": "50", "size_pct": "50"}]}, confirm=True, save=True)
    assert out["posted"]["b"] == {"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 50}]}


def test_every_step_is_shown_and_kept():
    rule = {"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 50}, {"from_pct": 75, "size_pct": 25}]}
    out = show(rule)
    assert out["html"].count('class="pf-num"') == 4 and "Remove" in out["html"] and "Add a step" in out["html"]
    assert out["dirty"] is False


def test_where_each_account_stands_escaped():
    html = show({"mode": "smaller"}, now={
        "<img src=x>": {"used_pct": 60, "size_pct": 50, "says": '"><script>x</script>'},
        "Account 2": {"used_pct": None, "size_pct": 50, "says": "cannot be read"}})["html"]
    assert "<img" not in html and "<script" not in html
    assert "60% of the limit used" in html and "loss not read" in html and "risks 50% of the usual amount" in html


def test_bigger_beside_strategy_weights_says_what_holds_it():
    row = {"used_pct": 60, "size_pct": 150, "says": "x"}
    html = show({"mode": "bigger"}, now={"Account 2": {**row, "held_by_weight": True}})["html"]
    assert "risks 150% of the usual amount, never over its strategy weight" in html
    assert "strategy weight" not in show({"mode": "bigger"}, now={"Account 2": row})["html"]


@pytest.mark.parametrize("can", [True, False])
def test_over_the_remote_link_every_control_is_off(can):
    """The painted card, through the page's own hereOnly: the server refuses this change over the link."""
    from test_bookcheck_render import _state
    from test_here_only import SAYS, controls, off
    js = (HARNESS.replace("const hereOnly = h => h;", f"const remoteCan = () => {json.dumps(can)};\n{_state('hereOnly')}")
          .replace("getElementById: () => null", "getElementById: () => SLOT, activeElement: null")
          .replace("let POSTED = null;", "let POSTED = null; const SLOT = {innerHTML: '', contains: () => false};")
          .replace("console.log(JSON.stringify({loading, html,", "paintSizeRule();\nconsole.log(JSON.stringify({loading, html: SLOT.innerHTML,"))
    for k, v in {"UTIL": _module("util"), "SIZE": _module("sizerule"), "LIMITS": "{}", "EDIT": "null", "CONFIRM": "false",
                 "SAVE": "false", "FAIL": "false", "DATA": json.dumps({"now": {}, "size_while_losing": size_rule.status(
                     {"rule": size_rule.validate({"mode": "smaller"}), "is_default": False})})}.items():
        js = js.replace(f"__{k}__", v)
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)["html"]
    assert 'data-szmode="smaller" aria-pressed="true"' in html      # still readable
    if can:
        assert SAYS not in html and [c for c in controls(html) if " disabled" in c] == [c for c in controls(html) if "data-szsave" in c]
    else:
        off(html)


def test_a_damaged_file_and_a_failed_read_are_said():
    out = show({"mode": "smaller"}, problem="size_rule.json <b>cannot</b> be read")
    assert 'role="alert"' in out["html"] and "<b>cannot</b>" not in out["html"]
    assert not save_off(out["html"])   # saving the same choice again mends it
    html = show(fail=True)["html"]
    assert "This could not be read" in html and "<b>server</b>" not in html


def test_page_text_has_no_dash_dot_or_bullet_decoration():
    src = _module("sizerule")
    code = "\n".join(line for line in src.splitlines() if not line.strip().startswith(("/*", "*", " *", "//")))
    assert not re.search("[\u2014\u2013\u00b7\u2022]", code)
