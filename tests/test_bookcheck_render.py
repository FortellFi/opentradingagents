"""The order book check card on Your profile, rendered in node over what the server itself says
(``book_check.status``), so a renamed field breaks the test and not only the page. No network, no DOM."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import book_check

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    src = 'var assetMark = () => "";\n' + src  # stub the asset-mark import the harness drops
    return re.sub(r"^export ", "", src, flags=re.M)


def _state(*names):
    """Lines of state.js as they are, so what these tests see over the link is what the page does."""
    src = _module("state").splitlines()
    return "\n".join(next(x for x in src if x.startswith(f"const {n} = ")) for n in names)


def _fix(mode="off", **over):
    if mode != "off":
        book_check.set_rule({"mode": mode}, source="dashboard", page=True)
    return {"book_check": book_check.status(), "history": [], "refused_recently": [], "checked_recently": [],
            "usual_order_usd": None, "venues": [{"name": "demo-exchange", "has_book": True, "source": "phoenix"},
                                                {"name": "Account 2", "has_book": False, "source": None}], **over}


HARNESS = """
const el = {innerHTML: ""};
const document = {querySelector: () => el, addEventListener: () => {}, activeElement: null};
__UTIL__
const S = {remote: __REMOTE__, data: {trading: {limits: {max_notional_usd: 5000, max_risk_per_trade_usd: 100}}}};
__STATE__
const fmtUsd = (n, d = 2) => (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US", {maximumFractionDigits: d});
const itip = t => `<i>${esc(t)}</i>`, askConfirm = () => {}, getJSON = async () => ({}), post = async () => ({});
__BC__
BC.data = __FIX__;
if (BC.data) bcResetEdit();
__DO__
process.stdout.write(typeof out === "undefined" ? bcCard() : JSON.stringify(out));
"""


def _run(fix, do="", remote=None):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__BC__", _module("bookcheck"))
          .replace("__FIX__", json.dumps(fix)).replace("__DO__", do)
          .replace("__REMOTE__", json.dumps(remote)).replace("__STATE__", _state("remoteCan", "hereOnly")))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_off_by_default_with_three_modes_and_nothing_else_to_set(strat_home):
    out = _run(_fix())
    assert 'data-bcmode="off" aria-pressed="true"' in out
    assert "<b>Watch</b>" in out and "<b>Block</b>" in out and "No entry checked yet." in out
    assert "Change the limits" not in out and re.search(r"data-bcsave disabled", out)


def test_loading_and_error_states(strat_home):
    assert "Loading" in _run(None)
    out = _run(None, 'BC.err = "server answered 500";')
    assert "server answered 500" in out and "Try again" in out


def test_dollar_example_from_the_users_own_order_and_risk(strat_home):
    out = _run(_fix("block"))
    # 20 bps of a $5,000 order is $10, and so is 10% of $100 of risk
    assert "On a $5,000 order risking $100, Block refuses a fill that would cost over about $10." in out
    out = _run(_fix("block", usual_order_usd=35))
    assert "On a $35 order" in out and "$0.07" in out          # their usual order, not the largest allowed


def test_the_venues_line_names_the_users_own_connections(strat_home):
    out = _run(_fix())
    assert "<b>demo-exchange</b> has an order book; <b>Account 2</b> has none" in out
    assert "Connect a venue" in _run(_fix(venues=[]))
    assert "&lt;img" in _run(_fix(venues=[{"name": "<img src=x>", "has_book": True}]))


def test_the_limits_open_on_demand_and_only_block_asks_about_an_unread_book(strat_home):
    shut = _run(_fix("block"))
    assert "Change the limits" in shut and "bps of the order" not in shut.split("Change the limits")[1]
    out = _run(_fix("block"), "BC.showLimits = true;")
    assert 'data-bcf="max_cost_share_of_risk" value="10"' in out and "0.5% of the middle" in out
    assert "If the book cannot be read" in out and 'data-bcunread="refuse" aria-pressed="true"' in out
    assert "If the book cannot be read" not in _run(_fix("watch"), "BC.showLimits = true;")


def test_what_is_typed_is_sent_as_the_server_wants_it(strat_home):
    fix = _fix("block")
    out = json.loads(_run(fix, "const same = bcDirty(BC.data.book_check, BC.edit), sent = bcValues(BC.edit);"
                               "BC.edit.max_cost_share_of_risk = '7'; BC.edit.max_cost_usd = ' 0.50 ';"
                               "const out = {same, sent, typed: bcValues(BC.edit), change: bcChange(BC.data.book_check, BC.edit)};"))
    assert out["same"] is False                                 # untouched, nothing to save
    assert all(out["sent"][k] == fix["book_check"][k] for k in book_check.DEFAULT)
    assert out["typed"]["max_cost_share_of_risk"] == 0.07 and out["typed"]["max_cost_usd"] == 0.5
    assert out["change"] == {"max_cost_share_of_risk": 0.07, "max_cost_usd": 0.5}   # only what was changed
    book_check.set_rule(out["change"], source="dashboard", page=True)   # and the server takes it


@pytest.mark.parametrize("change", [
    {"mode": "watch"}, {"mode": "off"}, {"unreadable": "allow"}, {"max_cost_bps": 21}, {"max_cost_usd": 2},
    {"max_cost_usd": None}, {"spread_multiple": 4}, {"depth_band_bps": 100}, {"min_depth_multiple": 2},
    {"max_cost_bps": 19}, {"max_cost_usd": 0.5}, {"min_depth_multiple": 4}, {"depth_band_bps": 25}, {"timeout_s": 3}])
def test_the_page_asks_first_exactly_when_the_server_calls_it_looser(strat_home, change):
    book_check.set_rule({"mode": "block", "max_cost_usd": 1.0}, source="dashboard", page=True)
    fix = _fix("block")
    old = book_check.load()["rule"]
    looser = book_check.loosening_reason(old, book_check.validate({**old, **change})) is not None
    typed = {k: "" if v is None else v if isinstance(v, str) else str(v) for k, v in change.items()}
    out = json.loads(_run(fix, f"Object.assign(BC.edit, {json.dumps(typed)}); const out = bcLooser(BC.data.book_check, BC.edit);"))
    assert out is looser


def test_the_table_says_what_happened_and_never_calls_an_unread_book_fine(strat_home):
    row = lambda at, market, **bc: {"at": at, "symbol": market, "book_check": {"market": market, **bc}}
    checked = [row(100 + i, "NODE", expected_cost_usd=0.40, real_cost_usd=0.42, would="pass") for i in range(6)]
    checked += [row(300, "GLID", unreadable="the book read timed out after 2 s", would="pass"),
                row(301, "LUMA", expected_cost_usd=2.0, real_cost_usd=2.1, would="refuse")]
    out = _run(_fix("block", refused_recently=[row(302, "ZEPH", expected_cost_usd=3.0)], checked_recently=checked))
    rows = {m: re.search(rf"<tr>\s*<td><b>{m}</b>.*?</tr>", out, re.S).group(0) for m in ("ZEPH", "LUMA", "GLID", "NODE")}
    assert ">refused<" in rows["ZEPH"] and "not sent" in rows["ZEPH"]
    assert ">would refuse<" in rows["LUMA"] and ">fine<" in rows["NODE"]
    assert ">not checked<" in rows["GLID"] and "not read" in rows["GLID"] and "fine" not in rows["GLID"]
    assert "Over 7 fills, the middle real cost was $0.42 against $0.4 expected." in out
