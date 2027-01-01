"""The "After the entry" card and the overview table, rendered in node against the shape
/api/after-entry serves (after_entry.py ``build``/``judge``/``_at``).

``live`` and ``paper`` are always objects, also with zero trades; entries carry no ``kind`` of their
own. The faults guarded here:

  * a side with zero trades says "No live/paper trades yet" with no word and no rows;
  * both the Live and the Paper entry lists are shown, each under its name (an empty live list no
    longer hides the paper list);
  * the card shows the judge ``why`` as its one line, not the server ``says`` that repeats the
    numbers and the word;
  * the overview word column is headed "What it says" and reads at the left;
  * the catch-up timer starts once, not again on every paint;
  * a stale answer is read again on a later paint.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = re.sub(r"^import .*;$", "", (STATIC / f"{name}.js").read_text(), flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _when(move, any_moment, trades=17, **o):
    w = {"trades": trades, "move": move, "any_moment": any_moment, "better": move - any_moment,
         "low": -0.2, "high": 0.34, "our_way": 9}
    w.update(o)
    return w


def _group(verdict="both_work", word="Entry and exit do their work", **o):
    g = {"says": "Live: it works, the move beats any moment.", "verdict": verdict, "word": word,
         "why": "the move beats any moment", "enough": False, "separate": 12, "trades": 20, "measured": 17,
         "waiting": 2, "left_out": {"no_stop": 1, "no_prices": 0, "prices_differ": 0},
         "candle": _when(0.12, 0.05), "day": _when(0.21, 0.08),
         "best": 0.81, "worst": -0.62, "closed": 15, "result": -0.11, "after_costs": -0.17}
    g.update(o)
    return g


def _empty_group(**o):
    """A side the engine still sends when nothing has traded: an object with trades 0."""
    g = {"says": "", "verdict": "cannot_tell", "word": "", "why": "", "enough": False, "separate": 0,
         "trades": 0, "measured": 0, "waiting": 0, "left_out": {"no_stop": 0, "no_prices": 0, "prices_differ": 0},
         "candle": None, "day": None, "best": None, "worst": None, "closed": 0, "result": None,
         "after_costs": None, "strategies": [], "entries": []}
    g.update(o)
    return g


def _entry(**o):
    e = {"strategy": "sample-trend", "symbol": "BTCUSDT", "side": "long", "at": 1767150000000, "status": "ok",
         "candle": {"move": 0.4, "any": 0.02}, "day": {"move": 0.12, "any": 0.01},
         "best": 0.5, "worst": -0.2, "result": 0.09}
    e.update(o)
    return e


def _data(**o):
    d = {"at": 1767150000, "account": "current", "says": "Live: it works. Paper: cannot tell yet.",
         "catching_up": 0, "note": "This only measures. It changes no trade, no size and no setting.",
         "live": {**_group(), "strategies": [{**_group(), "strategy": "sample-trend", "symbols": ["BTCUSDT"]}],
                  "entries": [_entry(), _entry(symbol="ETHUSDT", side="short")]},
         "paper": {**_group(verdict="cannot_tell", word="Cannot tell yet", enough=False, separate=4, trades=6),
                   "strategies": [{**_group(verdict="cannot_tell", word="Cannot tell yet"), "strategy": "box-fade", "symbols": ["ETHUSDT"]}],
                   "entries": [_entry(strategy="box-fade", symbol="SOLUSDT", side="long")]}}
    d.update(o)
    return d


HARNESS = """
const CALLS = {get: 0, timer: 0};
const el = {innerHTML: ""};
const document = {querySelector: () => null, getElementById: () => null, addEventListener: () => {}};
__UTIL__
const S = {view: "strategy"};
const paint = () => {}, render = () => {};
let getJSON = async () => { CALLS.get++; return {}; };
const itip = text => text ? ('<button class="itip" data-tip="' + text + '"></button>') : "";
let setTimeout = (fn) => { CALLS.timer++; return CALLS.timer; };
let clearTimeout = () => {};
__AE__
__TAIL__
"""


def _run(tail):
    js = HARNESS.replace("__UTIL__", _module("util")).replace("__AE__", _module("afterentry")).replace("__TAIL__", tail)
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _card(data, name="sample-trend"):
    return _run(f"AE.key = {json.dumps(name)}; AE.at = Date.now(); AE.data = {json.dumps(data)}; "
                f"process.stdout.write(aeCard({{name: {json.dumps(name)}}}));")


def _overview(data):
    return _run(f"AEO.data = {json.dumps(data)}; AEO.at = Date.now(); process.stdout.write(aeOverviewCard());")


def test_live_and_paper_side_by_side_with_word_and_rows():
    h = _card(_data())
    assert "After the entry" in h
    assert h.count("ae-side") >= 2
    assert "Entry and exit do their work" in h and "Cannot tell yet" in h
    assert "One candle later" in h and "One day later" in h
    assert "any moment $0.05" in h
    assert "$0.12" in h and "$0.21" in h


def test_card_shows_the_judge_why_not_the_repeating_says():
    # fault 12: the one line is the judge `why`; the server `says` is left off the card
    h = _card(_data(live={**_group(why="the move beats any moment <ok>"),
                          "strategies": [], "entries": []}))
    assert "The move beats any moment" in h
    assert "Live: it works, the move beats any moment." not in h       # the `says` line is gone
    assert "&lt;ok&gt;" in h and "<ok>" not in h                       # the why is escaped


def test_a_side_with_no_trades_says_so_with_no_word():
    # fault 7: trades 0 is a plain line, not a verdict
    h = _card(_data(live={**_empty_group()}, paper={**_empty_group()}))
    assert "No live trades yet" in h and "No paper trades yet" in h
    assert "Nothing" not in h                                         # the old "Nothing ... yet" wording is gone
    assert "THREW" not in h


def test_both_entry_lists_are_shown_each_under_its_name():
    # fault 5: an empty live list must not hide the paper list
    d = _data()
    d["live"]["entries"] = []                                         # live has no entries this time
    h = _card(d)
    assert "ae-entries" in h and "Show the 1 newest entries" in h
    assert ">Paper<" in h and "SOLUSDT" in h                          # the paper entry still shows
    # and when both have entries, both sections appear, labelled
    both = _card(_data())
    assert ">Live<" in both and ">Paper<" in both
    assert "Show the 3 newest entries" in both


def test_entries_escape_nothing_untrusted():
    h = _card(_data())
    assert "BTCUSDT" in h and "ETHUSDT" in h and "SOLUSDT" in h


def test_still_reading_prices_line_when_catching_up():
    h = _card(_data(catching_up=2))
    assert "Some prices are still being read" in h
    off = _card(_data(catching_up=0))
    assert "Some prices are still being read" not in off


def test_catch_up_timer_starts_only_once_across_repaints():
    # fault 1: a timer restarted on each paint never comes due
    out = _run("AE.key = 'sample-trend'; AE.at = Date.now(); "
               f"AE.data = {json.dumps(_data(catching_up=2))}; "
               "aeCard({name: 'sample-trend'}); aeCard({name: 'sample-trend'}); aeCard({name: 'sample-trend'}); "
               "process.stdout.write(String(CALLS.timer));")
    assert out == "1"


def test_card_reads_again_when_the_answer_is_stale():
    # fault 8
    fresh = _run("AE.key = 'sample-trend'; AE.at = Date.now(); "
                 f"AE.data = {json.dumps(_data())}; aeCard({{name: 'sample-trend'}}); "
                 "process.stdout.write(String(CALLS.get));")
    assert fresh == "0"
    stale = _run("AE.key = 'sample-trend'; AE.at = Date.now() - 11*60*1000; "
                 f"AE.data = {json.dumps(_data())}; aeCard({{name: 'sample-trend'}}); "
                 "process.stdout.write(String(CALLS.get));")
    assert stale == "1"


def test_overview_keeps_live_and_paper_apart_and_heads_the_word_column():
    h = _overview(_data())
    assert "After the entry" in h
    assert h.count("ae-ovtab") == 2
    assert "sample-trend" in h and "box-fade" in h
    assert "for each $1 risked" in h
    assert "#strategy/sample-trend" in h
    # fault 15: the word column is headed "What it says" and reads left, not "Word" at the right
    assert "What it says" in h and ">Word<" not in h
    assert "ae-ovwordh" in h


def test_overview_is_empty_when_nothing_is_measured():
    h = _overview({"live": {"strategies": []}, "paper": {"strategies": []}, "catching_up": 0})
    assert h.strip() == ""


def test_nothing_is_never_minus_nothing():
    h = _card(_data(live={**_group(candle={"trades": 9, "move": -0.001, "any_moment": -0.004, "better": 0.003, "low": None, "high": None, "our_way": 4}),
                          "strategies": [], "entries": []}))
    assert "$0.00" in h and "-$0.00" not in h
