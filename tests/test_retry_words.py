"""A refused or failed order says "will retry" only when it really is going to be tried again, and
the Now panel says it in plain words with the written reason behind Details."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

JS = r"""
import {readFileSync} from "node:fs";
const dir = process.argv[1];
const util = await import("file://" + dir + "/util.js");
const {esc, isNum, friendlyError, orderWords, stillRetrying} = util;
function lift(file, name){
  const src = readFileSync(dir + "/" + file, "utf8");
  const m = src.match(new RegExp("(export )?function " + name + "\\("));
  let depth = 0;
  for (let j = src.indexOf("{", m.index); j < src.length; j++){
    if (src[j] === "{") depth++;
    else if (src[j] === "}" && !--depth) return src.slice(m.index, j + 1).replace(/^export /, "");
  }
}
const fault = "the venue is busy (503)";
const failed = {event: "failed", signal: "s1", connection: "demo-exchange", next_step: "retry", error: fault};
const later = step => ({event: "entry_retry", step, signal: "s1", connection: "demo-exchange", reason: fault});
const asked = {event: "approval_requested", signal: "s1", connection: "demo-exchange"};

// the approval card's line
const faultWords = raw => friendlyError(raw).replace(/, (will retry|waiting)$/, "");
const detailsButton = d => d ? `<button class="detbtn" data-detailsopen="${esc(d)}">Details</button>` : "";
const whySpan = new Function("esc", "friendlyError", "faultWords", "detailsButton",
  lift("trading.js", "whySpan") + "; return whySpan;")(esc, friendlyError, faultWords, detailsButton);

// the Now panel: its reason line and its row
const S = {data: {trading: {journal: [failed]}}};
const [shortReason, railRowHTML] = new Function("S", "esc", "isNum", "orderWords", "detailsButton", "fmtFeedTime",
  lift("feed.js", "shortReason") + lift("feed.js", "rawReason") + lift("feed.js", "railRowHTML")
  + "; return [shortReason, railRowHTML];")(S, esc, isNum, orderWords, detailsButton, () => "14:00");

console.log(JSON.stringify({
  retrying: orderWords(failed, [failed, later("scheduled")]),
  scheduled: stillRetrying(later("scheduled"), [failed, later("scheduled")]),
  asked: orderWords(failed, [failed, later("scheduled"), asked]),
  gaveUp: orderWords(failed, [failed, later("gave_up")]),
  notRetried: orderWords({...failed, next_step: "ask"}, []),
  unmarked: orderWords({event: "failed", error: fault}, []),
  approval: whySpan([fault + ". Tried 3 times"], fault + ". Tried 3 times", true),
  line: shortReason(failed),
  row: railRowHTML({kind: "needs", key: "k", title: "ZEPH could not be placed", line: shortReason(failed),
                    goto: "activity", action: "Details", ev: failed}),
}));
"""


def test_will_retry_only_when_it_will_and_the_now_panel_speaks_plainly():
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", JS, str(STATIC)],
                                    capture_output=True, text=True, check=True).stdout)
    assert out["retrying"] == "Exchange server fault, will retry" and out["scheduled"]
    for key in ("asked", "gaveUp", "notRetried", "unmarked"):
        assert out[key] == "Exchange server fault", key
    shown = re.sub(r'data-[a-z]+="[^"]*"', "", out["approval"])   # the text on screen, not what Details holds
    assert "Exchange server fault" in shown and "will retry" not in shown
    assert 'data-detailsopen="the venue is busy (503). Tried 3 times"' in out["approval"]
    assert out["line"] == "Exchange server fault, will retry"
    assert "503" not in re.sub(r'data-[a-z]+="[^"]*"', "", out["row"])
    assert 'data-detailsopen="the venue is busy (503)"' in out["row"]   # the written reason, behind Details
    assert 'data-goto="activity"' in out["row"]                         # the row still opens Activity


def test_the_approval_card_asks_for_the_words_without_the_retry():
    src = (STATIC / "trading.js").read_text()
    assert "whySpan([a.asked_because], a.asked_because, true)" in src


def test_a_trade_dot_sits_where_the_line_goes_on_from():
    src = (STATIC / "desk-v3.js").read_text()
    fn = re.search(r"function valueAt\(pts, t\)\{.*?\n\}", src, re.S).group(0)
    js = fn + """
    const pts = [{at: 9, eq: 100}, {at: 10, eq: 98}, {at: 10, eq: 101}, {at: 20, eq: 103}];
    console.log(JSON.stringify([valueAt(pts, 10), valueAt(pts, 15), valueAt(pts, 9), valueAt(pts, 20), valueAt(pts, 25)]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out == [101, 102, 100, 103, 103]
