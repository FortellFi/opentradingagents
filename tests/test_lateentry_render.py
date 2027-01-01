"""The "If you enter late" card rendered in node against the shape /api/late-entry serves
(late_entry.py ``check``/``saved`` rows + a job).

The row fields match the engine: a clear row carries ``on_time``/``late``/``left_pct`` and no useful
``why``; a row with no trades carries ``on_time=None`` and only a ``why``. The faults guarded here:

  * the numbers stand in fixed table columns whatever the length of the word;
  * the server ``says`` repeats the numbers and the word, so the row drops it and keeps only ``why``
    for "cannot tell"; ``live_says`` reads in the normal colour, not as a warning;
  * a row with no trades shows its word and reason, not three "n/a" cells;
  * a stale saved result is read again on a later paint.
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


def _row(key="candle", label="One candle late", verdict="keeps_most", word="Keeps most of it", **o):
    r = {"key": key, "label": label, "says": "SHOULD-NOT-SHOW: $0.18 against $0.21 on time.",
         "verdict": verdict, "word": word, "why": None, "enough": True, "trades": 120, "separate": 120,
         "on_time": 0.21, "late": 0.18, "left_pct": 86,
         "not_taken": 7, "not_taken_why": [["the price had run away", 5], ["the price was past the stop", 2]],
         "live": "enters", "live_says": "Live would take an entry this late.",
         "from_ts": 1, "to_ts": 2}
    r.update(o)
    return r


def _no_trades_row(**o):
    """A row with too few trades this late: on_time/late/left are None; only word and why to show."""
    r = _row(key="5m", label="5m late", verdict="cannot_tell", word="Cannot tell",
             trades=0, enough=False, on_time=None, late=None, left_pct=None,
             why="only 2 trades in the time 5-minute candles can cover", live="skips",
             live_says="Live would skip an entry this late: it takes no signal checked more than 5 minutes after its candle closed.")
    r.update(o)
    return r


def _late(**o):
    la = {"says": "Most of it survives a late entry.", "verdict": "keeps_most", "word": "Keeps most of it",
          "enough": True, "note": "This only measures. It changes no trade, no size and no setting.",
          "at": 1767150000, "strategy": "sample-trend", "symbols": ["BTCUSDT", "ETHUSDT"], "symbol": "BTCUSDT",
          "timeframe": "1h", "source": "demo-exchange", "from_ts": 1, "to_ts": 2, "run": 12, "fingerprint": "fp",
          "counted_as_try": False, "stale": False,
          "rows": [_row(),
                   _row(key="5m", label="5m late", verdict="half", word="Loses about half", left_pct=48,
                        live="skips", live_says="Live would skip an entry this late: the price had run away."),
                   _row(key="15m", label="15m late", verdict="gone", word="Gone: it depends on perfect timing",
                        left_pct=0, why=None)]}
    la.update(o)
    return la


def _data(result=None, running=False, error=None):
    job = {"running": running, "error": error, "started_at": 0, "ended_at": 0}
    return {"strategy": "sample-trend", "symbol": "BTCUSDT", "result": result, "job": job}


IT = {"name": "sample-trend", "late_entry_markets": ["BTCUSDT", "ETHUSDT"]}


HARNESS = """
const CALLS = {get: 0};
const el = {innerHTML: ""};
const document = {querySelector: () => null, getElementById: () => null, addEventListener: () => {}};
__UTIL__
const S = {view: "strategy"};
const paint = () => {};
const remoteCan = (need) => __CAN__;
let getJSON = async () => { CALLS.get++; return {}; };
let post = async () => ({});
const hereOnly = (html, to) => remoteCan("here") ? html : html.replace("<button", "<button disabled") + to + ": use the computer that runs the dashboard.";
const itip = text => text ? ('<button class="itip" data-tip="' + text + '"></button>') : "";
let setTimeout = () => 1, clearTimeout = () => {};
__LE__
__TAIL__
"""


def _run(tail, can="true"):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__LE__", _module("lateentry"))
          .replace("__CAN__", can).replace("__TAIL__", tail))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _card(data, can="true", it=None):
    return _run("LE.strategy = 'sample-trend'; LE.symbol = 'BTCUSDT'; LE.at = Date.now(); "
                f"LE.data = {json.dumps(data)}; "
                f"process.stdout.write(leCard({json.dumps(it or IT)}, 'BTCUSDT'));", can=can)


def test_rows_stand_in_fixed_table_columns():
    # fault 13: the same columns in every row so the numbers line up under Delay / On time / Late / Left whatever the word
    h = _card(_data(result=_late()))
    assert "le-tbl" in h
    for head in ("Delay", "On time", "Late", "Left"):
        assert f">{head}<" in h
    assert "One candle late" in h and "5m late" in h and "15m late" in h
    assert "$0.21" in h and "$0.18" in h and "86%" in h
    assert "Keeps most of it" in h and "Loses about half" in h and "Gone: it depends on perfect timing" in h


def test_the_repeating_says_is_dropped_and_live_says_is_not_a_warning():
    # fault 12: the row never prints the server `says`; live_says reads in the normal colour
    h = _card(_data(result=_late()))
    assert "SHOULD-NOT-SHOW" not in h
    assert "Live would skip an entry this late: the price had run away." in h
    assert "le-live warn" not in h                                   # live_says is a plain note, not a warning


def test_cannot_tell_keeps_its_why_but_a_clear_row_does_not():
    rows = _late(rows=[_row(verdict="cannot_tell", why="the results are too uneven to say how much is left"),
                       _row(key="5m", label="5m late", verdict="keeps_most", why="should not be printed on a clear row")])
    h = _card(_data(result=rows))
    assert "The results are too uneven to say how much is left." in h   # why shown for cannot tell
    assert "should not be printed on a clear row" not in h            # why dropped on a clear row


def test_a_row_with_no_trades_shows_word_and_why_not_three_n_a():
    h = _card(_data(result=_late(rows=[_no_trades_row()])))
    assert "Cannot tell" in h
    assert h.count("nly 2 trades in the time 5-minute candles can cover.") == 1      # said once, not beside the word and again below
    assert "n/a" not in h and "N/A" not in h                          # no "n/a" cells for a trade-less row


def test_check_it_button_when_never_run_check_again_when_there_is_a_result():
    fresh = _card(_data(result=None))
    assert "Not checked yet" in fresh and ">Check it<" in fresh
    done = _card(_data(result=_late()))
    assert ">Check again<" in done


def test_stale_result_asks_to_check_again():
    h = _card(_data(result=_late(stale=True)))
    assert "changed since" in h and ">Check again<" in h


def test_running_shows_it_is_checking_and_no_button():
    h = _card(_data(running=True))
    assert "Checking it" in h and "le-spin" in h
    assert "data-le-start" not in h


def test_job_error_is_shown_plainly():
    h = _card(_data(result=None, error="No prices for that market."))
    assert "No prices for that market." in h


def test_remote_link_cannot_start_the_check():
    h = _card(_data(result=_late()), can="false")
    assert "<button disabled" in h and "To run the check: use the computer that runs the dashboard." in h
    assert "86%" in h                                                # what was measured is still read


def test_market_choice_shows_when_there_are_several():
    h = _card(_data(result=_late()))
    assert 'data-le-mkt="BTCUSDT"' in h and 'data-le-mkt="ETHUSDT"' in h
    one = _card(_data(result=_late()), it={"name": "sample-trend", "late_entry_markets": ["BTCUSDT"]})
    assert "data-le-mkt" not in one


def test_a_stale_saved_result_is_read_again_on_a_later_paint():
    # fault 8: on a later paint, a saved result older than ten minutes is read again (not while a job runs)
    fresh = _run("LE.strategy = 'sample-trend'; LE.symbol = 'BTCUSDT'; LE.at = Date.now(); "
                 f"LE.data = {json.dumps(_data(result=_late()))}; "
                 f"leCard({json.dumps(IT)}, 'BTCUSDT'); process.stdout.write(String(CALLS.get));")
    assert fresh == "0"
    stale = _run("LE.strategy = 'sample-trend'; LE.symbol = 'BTCUSDT'; LE.at = Date.now() - 11*60*1000; "
                 f"LE.data = {json.dumps(_data(result=_late()))}; "
                 f"leCard({json.dumps(IT)}, 'BTCUSDT'); process.stdout.write(String(CALLS.get));")
    assert stale == "1"
