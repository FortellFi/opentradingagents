"""The Screener page rendered in node against the shape /api/screen serves, so a renamed field
breaks the test, not just the live page. No network, no DOM: the page's own paintScreen runs over a
fixture. Also proves market symbols and reasons (data, not markup) are escaped exactly once."""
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
    src = 'var assetMark = () => "";\n' + src  # stub the asset-mark import the harness drops
    return re.sub(r"^export ", "", src, flags=re.M)


MEASURES = {
    "dollar_volume": {"words": "average daily dollar volume (20 d)", "unit": "USD"},
    "volume_vs_order": {"words": "a day's trading in your orders", "unit": "times your order"},
    "typical_move_pct": {"words": "typical daily move (median, 60 d)", "unit": "%"},
    "cost_share": {"words": "round-trip cost as a share of the typical move", "unit": "fraction"},
    "history_days": {"words": "days of daily history", "unit": "days"},
}

LAST = {
    "as_of": 1766800000, "origin": "the demo-exchange market list", "candles": "demo-exchange",
    "asset_classes": [], "preset": "liquid-and-cheap",
    "preset_says": "Your order is at most 2% of a normal day's trading.",
    "rules": [{"measure": "volume_vs_order", "op": ">=", "value": 50, "text": "volume_vs_order>=50"}],
    "measures": MEASURES, "venue": "demo-exchange", "costs_assumed": False,
    "costs_says": "Costs are demo-exchange's.", "round_trip_cost_pct": 0.1,
    "order_usd": 1000.0, "order_from": "a stated default of $1,000; give --order-usd for your usual size",
    "order_screened": "alphabetical", "why_few": None, "running_compared": [],
    "listed": 6, "screened": 6, "left_out_by_max": 0, "too_little_data": 1, "invalid_symbols": 0,
    "in_count": 3, "out_count": 3, "requests": 6, "stopped": None,
    "warnings": ["This suggests markets to TEST a strategy on. It is not a list of what to buy.",
                 "Survivorship: the list is today's markets."],
    "rows": [
        {"symbol": "ZEPH", "asset_class": "crypto", "in": True, "too_little_data": False,
         "measures": {"dollar_volume": 5000000, "volume_vs_order": 5000, "typical_move_pct": 2.5,
                      "cost_share": 0.1, "history_days": 400},
         "closes": [100.0, 101.2, 99.8, 102.5, 104.1, 103.0, 105.4],
         "reasons": ["in: a day's trading in your orders is 5,000.0x (needs at least 50.0x)"]},
        {"symbol": "NODE", "asset_class": "crypto", "in": True, "too_little_data": False,
         "measures": {"dollar_volume": 900000, "volume_vs_order": 900, "typical_move_pct": 1.8,
                      "cost_share": 0.2, "history_days": 150},
         "reasons": ["in: a day's trading in your orders is 900.0x (needs at least 50.0x)"],
         "warning": "Only 150 days of history, under a year: a backtest on it sees fewer kinds of market than a year would."},
        {"symbol": "NODE; rm x", "asset_class": "crypto", "in": True, "too_little_data": False,
         "measures": {"dollar_volume": 900000, "volume_vs_order": 900, "typical_move_pct": 1.8,
                      "cost_share": 0.2, "history_days": 150},
         "reasons": ["in: a day's trading in your orders is 900.0x (needs at least 50.0x)"]},
        {"symbol": "GLID", "asset_class": "crypto", "in": False, "too_little_data": True,
         "measures": {"history_days": 12},
         "reasons": ["out: only 12 daily candles, needs at least 60"]},
        {"symbol": "LUMA<b>x</b>", "asset_class": "stocks", "in": False, "too_little_data": False,
         "measures": {"dollar_volume": 2000, "volume_vs_order": 2, "typical_move_pct": 0.5,
                      "cost_share": 0.9, "history_days": 300},
         "reasons": ["out: a day's trading in your orders is 2.0x (needs at least 50.0x)"]},
        {"symbol": "ORBT", "asset_class": "stocks", "in": False, "too_little_data": False,
         "measures": {"dollar_volume": 10000, "volume_vs_order": 10, "typical_move_pct": 0.9,
                      "cost_share": 0.7, "history_days": 260},
         "reasons": ["out: a day's trading in your orders is 10.0x (needs at least 50.0x)"]},
    ],
}

GET = {
    "last": LAST, "job": {"running": False},
    "presets": {"liquid-and-cheap": {"says": "Your order is at most 2% of a normal day's trading.",
                                     "rules": ["volume_vs_order>=50", "cost_share<=0.25", "history_days>=120"]}},
    "measures": MEASURES, "classes": ["stocks", "etfs", "crypto", "commodities", "fx"],
    "warnings": LAST["warnings"], "says": "2 of 5 screened markets meet the rules.",
}

HARNESS = """
const el = {innerHTML: "", _h: null};
const document = {querySelector: () => el, addEventListener: () => {}};
__UTIL__
const itip = text => text ? `<button type="button" class="itip" aria-label="More information" data-tip="${esc(text)}"></button>` : "";
const fmtUsd = (v, d) => "$" + Math.round(v).toLocaleString("en-US");
const ago = () => "2 hours ago";
const S = {view: "screen"};
const getJSON = async () => ({});
const post = async () => ({});
__SCREEN__
SC.data = __FIX__; SC.loading = false; SC.sources = ["demo-exchange", "phoenix"];
paintScreen(true);
process.stdout.write(el.innerHTML);
"""


def _run(layout="cards"):
    screen = _module("screen")
    if layout == "table":
        # render the table view instead of the default cards, to prove the switch keeps the table
        screen = screen.replace('layout: "cards",', 'layout: "table",', 1)
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__SCREEN__", screen)
          .replace("__FIX__", json.dumps(GET)))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_renders_form_and_results():
    out = _run()
    assert "Find markets" in out                          # the run control is present on this computer
    assert "What do you want to trade?" in out            # the one question up top
    assert "More options" in out                          # every other control folds under here
    assert "Markets that pass" in out
    assert "ZEPH" in out and "NODE" in out               # the two markets that pass
    assert "Easy to trade" in out                         # the at-a-glance facts on a card
    assert "Cheap to trade" in out and "for $1,000" in out                  # the cost fact names the trade size once
    assert "Test ZEPH" in out                             # a per-market hand-off button
    assert 'data-scview="table"' in out                   # the table view is still offered as a switch
    assert "Left out" in out                              # the markets that did not pass
    assert "Copy for your agent" in out                   # the batch hand-off action
    assert "markets to test, not to buy" in out.lower()  # always visible
    assert "A list to test, not to buy." in out          # the one quiet caution line
    assert "pass</span>" in out                          # the summary reads "N pass", not "N in"
    assert "Easy to trade and cheap" in out              # preset shown by its readable name
    assert ">liquid-and-cheap<" not in out               # the internal key is never shown as visible text
    assert 'class="dbtn primary sc-go"' in out            # Find markets is the clear main action


def test_card_price_line_and_singular_class():
    out = _run()
    assert "<polyline" in out and "last 7 days" in out    # the small price line, from the stored closes
    assert 'class="sc-rcls">Crypto' in out                # the class reads as one singular word on a card
    assert 'class="sc-rcls">crypto' not in out            # never the raw plural key on a card


def test_the_window_carries_the_support_numbers():
    out = _window("ZEPH")
    assert "your usual trade" in out and "days to test on" in out   # support numbers in the window


def _js(tail, fix=None):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__SCREEN__", _module("screen"))
          .replace("__FIX__", json.dumps(fix or GET))
          .replace("process.stdout.write(el.innerHTML);", tail))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _window(sym):
    return _js(f"const R = scRes(); process.stdout.write(scWindow(scRowOf({json.dumps(sym)}), R));")


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_the_window_says_measure_this_market_rule_and_met():
    out = _window("ZEPH")
    t = _text(out)
    assert "Easy to trade 5,000 times your usual trade $5M changes hands a day needs 50 or more Met" in t
    assert "Daily move about 2.50% no rule" in t                        # a number no rule asks about
    assert "a day's trading in your orders is 5,000x (needs at least 50x)" in out.replace("&#39;", "'")   # the exact rule, in the hover
    assert 'role="dialog"' in out and 'data-scw="close"' in out and "Test ZEPH" in out and "Passes" in t
    assert "<polyline" in out


def test_the_window_of_a_market_left_out_and_one_with_too_little_data():
    t = _text(_window("ORBT"))
    assert "Left out" in t and "Too thin: only $10,000 a day." in t and "needs 50 or more Not met" in t
    t = _text(_window("GLID"))
    assert "Too little data" in t and "Enough history 12 days of prices needs 60 or more Not met" in t
    assert "&lt;b&gt;x" in _window("LUMA<b>x</b>") and "<b>x</b>" not in _window("LUMA<b>x</b>")


def _state(**kw):
    fix = json.loads(json.dumps(GET))
    fix.update(kw)
    return _js("scTake(SC.data); paintScreen(true); process.stdout.write(el.innerHTML);", fix)


PART = {"status": "running", "done": 34, "total": 80, "symbol": "NODE", "phase": "markets", "reads_left": 46, "left_s": 185,
        "result": {**LAST, "rows": LAST["rows"][:1], "in_count": 1, "screened": 1}}


def test_a_run_shows_a_count_the_time_left_a_bar_and_stop():
    out = _state(job={"running": True, "done": 34, "total": 80, "now": "NODE"}, part=PART)
    t = _text(out)
    assert "34 of 80" in t and "about 3 min left" in t and "Reading NODE." in t
    assert 'role="progressbar"' in out and 'aria-valuenow="34"' in out and "width:43%" in out and "data-scstop" in out
    assert "so far" in t and "more can still come in between" in t and "Test ZEPH" in t and "Test NODE" not in t
    early = _text(_state(job={"running": True}, part={**PART, "left_s": None}))
    assert "working out how long" in early
    assert "data-scstop" not in _state(job={"running": False}, part={**PART, "elsewhere": True})   # the command line runs it
    assert "Stopping after NODE" in _state(job={"running": True, "stopping": True, "now": "NODE"}, part=PART)


def test_a_run_cut_off_says_so_and_the_last_full_result_is_one_click_away():
    out = _state(part={**PART, "status": "stopped", "stopped_by": "restart"})
    assert "The last run was stopped by a restart, 34 of 80 done." in out and 'data-scfull="1"' in out
    assert "sc-spin" not in out and "data-scstop" not in out and "Test NODE" not in out
    assert "You stopped the last run after 34 of 80 markets." in _state(part={**PART, "status": "stopped", "stopped_by": "you"})
    out = _state(part={**PART, "status": "failed", "error": "no <answer>", "result": None})
    assert "failed after 34 of 80 markets: no &lt;answer&gt;." in out and "Test NODE" in out    # the full one stays


def test_markets_not_reached_are_named_with_a_way_on():
    fix = {**LAST, "left_out_by_max": 44, "listed": 124, "wanted": 80, "screened": 80}
    out = _state(last=fix)
    assert "44 markets were not looked at" in out and "first 80 of 124 by name" in out and "Look at the other 44" in out
    assert "Look at the other" not in _state(last={**fix, "screened": 150, "listed": 194})


def test_the_plan_line_and_the_trade_size_read_well():
    say = lambda p: _js(f"process.stdout.write(scPlanLine({json.dumps(p)}));")                    # noqa: E731
    base = {"known": True, "markets": 80, "later": 44, "to_read": 80, "keeps": True, "about_s": [160, 320]}
    assert say(base) == "80 markets: about 3 to 5 min the first time, seconds after that. 44 more can follow after that."
    assert say({**base, "to_read": 0, "later": 0}) == "80 markets, all kept from an earlier run: this takes a few seconds."
    assert say({**base, "to_read": 20, "later": 0, "about_s": [80, 80]}) == "80 markets, 60 of them kept from an earlier run: about 1 min."
    assert "a few minutes the first time" in say(None)
    out = _run()
    assert "for a trade of your usual size (<b>$1,000</b>)" in out and "a your" not in _state(last=None)
    assert "For a trade of your usual size" in _state(last=None) or "for a trade of your usual size" in _state(last=None)


def test_left_out_reason_is_plain_and_matches_the_failure():
    out = _run()
    assert "Too thin: only $10,000 a day" in out          # ORBT fails the volume rule, said plainly
    assert "Too new: 12 days of prices, needs 60" in out  # GLID has too little data
    assert "needs at least 50.0x" not in out              # the raw rule text never shows on the face


def test_table_view_keeps_the_columns():
    out = _run(layout="table")
    assert "Daily volume" in out and "Cost vs move" in out and "× your trade" in out
    assert "10.0%" in out                                # cost share shown as a percent (0.1 -> 10.0%)
    assert "ZEPH" in out and "Markets that pass" in out


def test_reasons_and_symbols_escaped_once():
    out = _run()
    assert "<b>x</b>" not in out                          # a symbol is data, not markup
    assert "LUMA&lt;b&gt;x&lt;/b&gt;" in out


def test_short_history_warning_shown():
    out = _run()
    assert "short history" in out                         # NODE carries a short-history flag


def test_copy_action_drops_a_crafted_market_name():
    """A crafted name that reached a passing row (from an outside list) is kept out of the copy text
    and the shell command, and the page says how many were left out."""
    out = _run()
    # the crafted name may render in the results table as escaped data, but never in the copy
    # payloads or the shell command: those carry only clean symbols.
    payloads = re.findall(r'data-sccopy="([^"]*)"', out) + re.findall(r"<code>([^<]*)</code>", out)
    assert payloads                                       # a copy action and a command are present
    for p in payloads:
        assert "rm x" not in p and ";" not in p
    assert any("--symbols ZEPH,NODE --data demo-exchange" in p for p in payloads)
    assert "left out of the copy" in out                  # the drop is stated


def test_copy_omits_the_price_source_when_source_is_unknown():
    import copy as _c
    fix = _c.deepcopy(GET)
    fix["last"]["candles"] = "evil source; rm x"
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__SCREEN__", _module("screen"))
          .replace("__FIX__", json.dumps(fix)))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    payloads = re.findall(r'data-sccopy="([^"]*)"', r.stdout) + re.findall(r"<code>([^<]*)</code>", r.stdout)
    for p in payloads:
        assert "evil source" not in p and "--data" not in p   # an unknown source is never in the command


def test_the_copied_backtest_command_is_one_the_command_line_takes():
    """The page used to copy --candles, which backtest refuses; its flag is --data."""
    import html
    import shlex
    from dashboard import cli
    cmd = html.unescape(re.search(r"<code>([^<]*)</code>", _run()).group(1))
    args = cli.build_parser().parse_args(shlex.split(cmd)[1:])
    assert args.symbols == "ZEPH,NODE" and args.data == "demo-exchange"


def test_left_out_by_a_trend_rule_says_which_side_it_is_on():
    """The preset for markets below their average said "Below" about a market that is above it."""
    row = {"symbol": "ORBT", "asset_class": "stocks", "in": False, "too_little_data": False, "reasons": [],
           "measures": {"history_days": 300, "trend_vs_200d_pct": 12.5}}
    last = {**LAST, "rows": [row], "in_count": 0,
            "rules": [{"measure": "trend_vs_200d_pct", "op": "<=", "value": 0, "text": "trend_vs_200d_pct<=0"}]}
    out = _js("process.stdout.write(el.innerHTML);", {**GET, "last": last})
    assert "12.5% above its 200-day average" in out and "Below its 200-day average<" not in out


def test_when_nothing_passes_the_rule_is_named_in_words_not_by_its_key():
    last = {**LAST, "rows": LAST["rows"][-1:], "in_count": 0,
            "why_few": {"removed_most": {"rule": "cost_share<=0.25", "markets": 1}, "closest_misses": []}}
    out = _js("process.stdout.write(el.innerHTML);", {**GET, "last": last})
    assert "cost vs typical move, at most 25%" in out and "cost_share&lt;=" not in out
