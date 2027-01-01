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
// the one shared info button (info.js), imported from state.js by whatif.js
const info = (text, label) => text ? `<button type="button" class="itip" aria-label="${esc(label || "More information")}" aria-expanded="false" data-tip="${esc(text)}"></button>` : "";
const itip = info;
const render = () => {};
const getJSON = async () => ({});
const DV = {gv: "all", heroMode: "whatif"};
const S = {view: "whatif", data: {}};
const acctScope = () => "current", acctBar = () => "<i>Account menu</i>", gvBar = () => "";
// desk-v3 venue-scope helpers the What if page reads: the scoped connections, or null for all
const gvScopeConnNames = () => (DV.gv && DV.gv !== "all" ? [DV.gv] : null);
const venueScopeNames = () => (DV.gv && DV.gv !== "all" ? [DV.gv] : null);
__WHATIF__
const out = whatifSection(__PAYLOAD__, {rule: null, q: "", loading: false, err: null});
console.log(JSON.stringify({html: out}));
"""

EVIL = "<script>alert('x')</script>\" onload=\"y"

PAYLOAD = {
    "headline": {"signals": 3, "wins": 1, "losses": 1, "open": 1, "unclear": 0, "finished": 2,
                 "net_r": 1.5, "net_usd": 3.0, "open_r": 0.2, "risk_per_trade_usd": 2.0,
                 "risk_label": "the middle planned risk of your 7 real trades", "catching_up": 0, "verdict": "gain"},
    "period": {"from": 1700000000, "to": 1700600000},
    "by_rule": [{"rule": "max_open_positions", "label": EVIL, "count": 3, "wins": 1, "losses": 1,
                 "open": 1, "unclear": 0, "finished": 2, "net_r": 1.5, "net_usd": 3.0,
                 "verdict": "too few to tell", "days": 2, "best_day_share": 0.6,
                 "best_strategy_share": 1.0, "net_without_best3_r": 0.0}],
    "signals": [{"at": 1700000000, "strategy": EVIL, "symbol": EVIL, "side": "long",
                 "connection": "acc1", "entry": 100.0, "stop": 98.0, "target": 104.0,
                 "rule": "max_open_positions", "reason": EVIL, "ended": "target", "r": 2.0,
                 "usd": 4.0, "estimated": True},
                {"at": 1700000000, "strategy": "s2", "symbol": "ETHUSDT", "side": "short",
                 "connection": "acc1", "entry": 50.0, "stop": 51.0, "target": 48.0,
                 "rule": "max_open_positions", "reason": "unclear", "ended": "unclear", "r": None,
                 "usd": None, "estimated": False}],
    "curve": [[1700000000, 1.0], [1700003600, 2.0]],
    "real_curve": [[1700000000, 0.5]],
    "all_at_once": {"trades": 2, "real_trades": 1, "max_concurrent": 2, "worst_drawdown_r": 1.0,
                    "worst_drawdown_usd": 2.0, "open_now": 1, "real_open": 0,
                    "worst_case_stop_usd": 2.0, "worst_case_low_usd": -3.0, "floor_usd": 10.0,
                    "floor_known": True, "floor_breached": False, "floor_breached_at": None},
    "extra_slots": {"max_open_positions": 3, "candidates": 3,
                    "rows": [{"extra": 0, "limit": 3, "taken": 0, "baseline": True,
                              "net_r": 0.0, "net_usd": 0.0},
                             {"extra": 1, "limit": 4, "taken": 2, "net_r": 1.5, "net_usd": 3.0}]},
    "min_finished": 20, "min_days": 5,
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


def test_shows_period_and_list_filters():
    html = _run(PAYLOAD)
    assert "since" in html                        # the headline period
    assert "data-wifstrat" in html                # strategy filter
    assert "data-wifmkt" in html                  # market filter
    assert 'type="date"' in html                  # date filter
    assert "1 R = what one trade risked" in html  # the R hover


def test_headline_explanation_is_behind_an_info_button():
    """Item 2: the six numbers stay; the long sentence and the "R is ..." explanation move behind a
    small info button next to the title, so the headline card is just title, numbers and (on the desk)
    the switch."""
    html = _run(PAYLOAD)
    assert 'class="wi-ttl">What if you had taken them</span><button type="button" class="itip"' in html  # the one shared info button by the title
    assert "What these numbers mean" in html                   # the info button's label
    assert "R is the result divided by what each trade risked" in html  # the explanation text (in the button's data-tip)
    assert 'class="wi-say"' not in html and 'class="wi-risk"' not in html  # no longer shown as body text


def test_page_has_no_real_paper_whatif_switch():
    """Item 2: the Real | Paper | What if switch is removed from the What if PAGE (approved for this page
    only). whatifPage no longer builds a hm-tog switch or the wi-swrow row."""
    src = (STATIC / "whatif.js").read_text()
    page = src[src.index("export function whatifPage"):src.index("export function paintWhatif")]
    assert "hm-tog" not in page and "wi-swrow" not in page and "wiPageToggle" not in page
    assert "function wiPageToggle" not in src                   # the page switch builder is gone


def test_baseline_slot_and_loss_drawdown():
    html = _run(PAYLOAD)
    assert "Your current max" in html             # the extra-slots baseline row
    assert "-1 R" in html                         # the worst drop shown as a loss, not +1 R


def test_unclear_row_has_no_r_value():
    html = _run(PAYLOAD)
    # the unclear signal's result cell is left blank, not filled with "0 R"
    assert "ETHUSDT" in html
    assert '<span class="wi-c-res flat" title="1 R = what one trade risked"></span>' in html


def test_floor_unknown_is_honest():
    payload = dict(PAYLOAD)
    payload["all_at_once"] = {"trades": 2, "real_trades": 0, "max_concurrent": 1,
                              "worst_drawdown_r": 1.0, "worst_drawdown_usd": 2.0, "open_now": 0,
                              "real_open": 0, "worst_case_stop_usd": 0.0, "floor_usd": None,
                              "floor_known": False, "floor_breached": False}
    html = _run(payload)
    assert "no loss floor set" in html
    assert "stayed inside your loss floor" not in html


def test_list_uses_app_datetime_and_short_market():
    html = _run(PAYLOAD)
    assert "14 Nov, 22:13" in html          # app date-and-time, not an ISO string
    assert ">ETH</span>" in html            # market without the USDT suffix in the row


def test_chart_axes_are_html_not_stretched_svg_text():
    html = _run(PAYLOAD)
    assert "wi-plot" in html and "wi-yax" in html   # axis values live in HTML around the plot
    assert "<text" not in html                      # no stretched SVG text
    assert 'vector-effect="non-scaling-stroke"' in html


def test_floor_line_shows_dollars_against_the_floor():
    html = _run(PAYLOAD)
    assert "wi-floornum" in html and " of " in html   # e.g. "-$3 of $10"


def test_a_gain_is_never_shown_as_used_from_the_loss_floor():
    """Taking every signal never went under the start: no dollar gain beside "of $10"."""
    for low in (6.44, 0.0):
        payload = dict(PAYLOAD)
        payload["all_at_once"] = {**PAYLOAD["all_at_once"], "worst_case_low_usd": low}
        html = _run(payload)
        assert "never below your start, limit $10" in html
        assert "$6.44" not in html and " of $10" not in html


def test_a_late_answer_for_another_account_is_never_shown():
    """The Account menu is switched while the first answer is on its way: only the last one counts."""
    js = HARNESS[:HARNESS.index("const out = ")]
    js = js.replace("const S = ", "let S = ").replace('const acctScope = () => "current"', 'let view = "a1"; const acctScope = () => view')
    js = js.replace("const getJSON = async () => ({});", "const waits = []; const getJSON = u => new Promise(r => waits.push([u, r]));")
    js = js.replace("__UTIL__", _module("util")).replace("__WHATIF__", _module("whatif")) + """
const one = ensureWhatif(); ensureWhatif(); const n = waits.length;
view = "a2"; const two = ensureWhatif();
waits[1][1]({headline: {signals: 2}}); await two;
waits[0][1]({headline: {signals: 1}}); await one;
const shown = WI.data.headline.signals;
S = {view: "desk", data: {}};
const chip = whatifChip(WI.data);
console.log(JSON.stringify({n, urls: waits.map(w => w[0]), shown, chip}));
"""
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["n"] == 1 and out["shown"] == 2 and out["chip"] == ""
    assert [u.split("account=")[1] for u in out["urls"]] == ["a1", "a2", "current"]


def test_an_account_without_a_floor_is_named():
    payload = dict(PAYLOAD)
    payload["all_at_once"] = dict(PAYLOAD["all_at_once"], accounts=2, floor_known=False, floor_usd=50.0,
                                  accounts_without_floor=["demo-exchange (Account 1)"])
    html = _run(payload)
    assert "no loss floor set for demo-exchange (Account 1)" in html and "inside your loss floor" not in html


def test_worst_moment_is_shown_with_what_was_open():
    payload = dict(PAYLOAD)
    payload["all_at_once"] = dict(PAYLOAD["all_at_once"], worst_case_open=3, worst_case_stop_usd=6.0,
                                  worst_case_low_usd=-6.0, floor_usd=5.0, floor_breached=True,
                                  accounts=2, worst_case_connection=EVIL, accounts_breached=[EVIL],
                                  accounts_not_judged=["new-" + EVIL], not_counted=1)
    html = _run(payload)
    assert "At the worst moment" in html and "3 open, $6 at their stops" in html
    assert "would breach your loss floor on &lt;script&gt;" in html and "<script>" not in html
    assert "not judged: new-&lt;script&gt;" in html
    assert "1 trade with no known price or risk is not in the worst case" in html


def test_no_dollars_without_a_real_trade():
    payload = dict(PAYLOAD)
    payload["headline"] = dict(PAYLOAD["headline"], net_usd=None, risk_per_trade_usd=None,
                               risk_label="no real trade yet shows what a trade risks")
    payload["all_at_once"] = dict(PAYLOAD["all_at_once"], floor_known=False)
    html = _run(payload)
    assert "In dollars" not in html and "Dollars use" not in html
    assert "No dollars: no real trade yet shows what a trade risks." in html
    assert "+1.5 R" in html and "cannot be judged: no real trade to size it by" in html


def test_each_account_shows_its_own_size():
    payload = dict(PAYLOAD)
    payload["headline"] = dict(PAYLOAD["headline"], net_r=1.0, net_usd=-19.0, risk_per_trade_usd=None,
                               risk_label="the middle planned risk of each account's own real trades",
                               risk_by_account=[{"connection": "small", "risk_usd": 1.0, "trades": 5},
                                                {"connection": "big", "risk_usd": 20.0, "trades": 2},
                                                {"connection": EVIL, "risk_usd": None, "trades": 0}])
    payload["all_at_once"] = dict(PAYLOAD["all_at_once"], accounts=3, floor_known=False,
                                  accounts_not_judged=[EVIL])
    html = _run(payload)
    assert "real trades: small $1.00, big $20.00." in html and "No dollars for &lt;script&gt;" in html
    assert '<span class="v down">-$19.00' in html      # its own sign, not the sign of the R result
    assert "cannot be judged for &lt;script&gt;" in html and "inside your loss floor" not in html
    assert "<script>" not in html and "At the worst moment" not in html


def test_about_even_headline_renders():
    payload = dict(PAYLOAD)
    payload["headline"] = dict(PAYLOAD["headline"], verdict="about even", net_r=0.2)
    html = _run(payload)
    assert "+0.2 R" in html   # still shows the small result, just toned as even


def test_empty_state():
    payload = {"headline": {"signals": 0, "catching_up": 0}, "says": []}
    html = _run(payload)
    assert "Every signal was traded" in html


def test_an_empty_view_of_one_account_speaks_of_that_account_only():
    html = _run({"headline": {"signals": 0, "catching_up": 0}, "says": [], "filters": {"account_scope": "current"}})
    assert "on the account in view" in html and "Nothing was left on the table" not in html


def test_catching_up_state():
    payload = {"headline": {"signals": 0, "catching_up": 4}, "says": []}
    html = _run(payload)
    assert "catching up" in html


def test_the_chart_svg_has_a_size_so_it_stays_in_its_card():
    """Pinned on four sides only, an SVG with a viewBox keeps its own shape and spilled over the card
    below."""
    import re
    from pathlib import Path
    css = (Path(__file__).parents[1] / "dashboard" / "dashboard.html").read_text()
    rule = re.search(r"\n\.wi-svg\{([^}]*)\}", css).group(1)
    assert re.search(r"(^|;)width:", rule) and re.search(r"(^|;)height:", rule), rule


# Parked Auto ideas appear at the end of the view (GET /api/whatif parked_ideas). The engine fills
# a title/name even without code; a row with trades shows its R, one without shows that it is waiting.
_PARKED = {"says": "1 parked idea would have made +1.30 R in 7 trades after costs.",
           "note": "Followed on new prices only, one account's costs, no limits.",
           "rows": [{"id": "p1", "name": "squeeze-break on NODE", "markets": ["NODE-PERP"],
                     "change": "Needs 2 years of history.", "state": "parked", "trades": 7, "r": 1.3, "open": 0},
                    {"id": "p2", "name": "gap-fill on GLID", "markets": ["GLID"],
                     "change": "Smallest order above your size.", "state": "parked", "trades": None, "r": None, "open": 1}]}


def test_parked_ideas_show_below_the_view():
    html = _run({**PAYLOAD, "parked_ideas": _PARKED})
    assert "Parked ideas" in html
    assert "squeeze-break on NODE" in html
    assert "+1.30 R" in html.replace("+1.3 R", "+1.30 R") or "1.3" in html  # the parked result
    assert "running" in html                      # the one still open with no finished trade
    assert "Comes back when: Needs 2 years of history." in html


def test_parked_ideas_show_even_when_nothing_was_left():
    # no signals left on the table, but parked ideas must still be listed below the empty note
    empty = {"headline": {"signals": 0}, "parked_ideas": _PARKED}
    html = _run(empty)
    assert "Nothing was left" in html             # the empty headline
    assert "squeeze-break on NODE" in html        # the parked list is still there


def test_no_parked_panel_without_the_field():
    html = _run(PAYLOAD)                           # today's server serves no parked_ideas
    assert "Parked ideas" not in html


def test_every_page_script_imports_the_helpers_it_uses():
    """These tests put the scripts into one scope, so a missing import only shows in a browser: parked ideas once broke
    the whole What if page there."""
    folder = Path(__file__).resolve().parents[1] / "dashboard" / "static"
    helpers = [n for n in re.findall(r"export (?:function|const) (\w+)", (folder / "util.js").read_text()) if len(n) > 2]
    missing = []
    for f in sorted(folder.glob("*.js")):
        text = f.read_text()
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        named = " ".join(re.findall(r"import\s*\{([^}]*)\}", text))
        for n in helpers:
            there = re.search(rf"\b{n}\b", named) or re.search(rf"\b(?:function|const|let|var)\s+{n}\b", text) or re.search(rf"[(,]\s*{n}\s*[,)]", code)
            if not there and re.search(rf"(?<![\w$.\"'`]){n}\(", code):
                missing.append(f"{f.name}: {n}")
    assert not missing, missing
