"""The page half of the Stop-all feedback, run in node against the real trading.js.

The real module is inlined (imports stubbed, `export` dropped) so a renamed field or a lost guard
breaks the test, not just the live page. It exercises the states a user actually sees: the instant
spinner banner on click, a second click that cannot send twice, the live "N of M closed" count
fed by the engine's trade events, the dismissable summary, a failed close, the honest
not-confirmed state, and a stop that came from the CLI or another tab (server truth, no local
guess). The engine half (publishing one event per close) is in test_stop_feedback.py.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's own module")


def _trading_module() -> str:
    src = (STATIC / "trading.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)   # the harness stubs what the imports provide
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = r"""
// ---- a fake DOM: elements are created on demand and remember their innerHTML
const _els = {};
function _el(){ return {innerHTML: "", _h: undefined, textContent: "", value: "",
  scrollIntoView(){}, focus(){}, setAttribute(){}, getAttribute(){ return ""; },
  querySelector(){ return null; }, querySelectorAll(){ return []; }, classList: {add(){}, remove(){}, toggle(){}} }; }
const document = {
  querySelector: sel => (_els[sel] || (_els[sel] = _el())),
  querySelectorAll: () => [],
  getElementById: id => (_els["#" + id] || (_els["#" + id] = _el())),
  createElement: () => _el(),
  addEventListener(){}, body: _el() };
const navigator = {};
const requestAnimationFrame = fn => fn && fn();
const fetch = async () => ({ok: false});
// ---- the real util module (esc, isNum, cls, setHTML, $, DASH, friendlyError)
__UTIL__
// ---- stubs for what trading.js imports from the other page modules
const S = {data: null, offset: 0, lastMsg: 0};
const active = () => [];
const now = () => Date.now();
const ago = () => "now", fmtClock = () => "", fmtDT = () => "", fmtDay = () => "";
const fmtP = v => isNum(v) ? String(v) : "n/a";
const fmtUsd = (v, d) => isNum(v) ? "$" + Math.abs(v).toFixed(d == null ? 2 : d) : "n/a";
const fmtUsdS = v => isNum(v) ? (v >= 0 ? "+$" : "\u2212$") + Math.abs(v).toFixed(2) : "n/a";
const human = s => String(s || ""), idOf = (a, b) => a + ":" + b, byId = () => null;
const itip = () => "", p2 = n => String(n), sideHTML = s => String(s || "");
const remoteCan = need => !S.remote;   // state.js: this computer's own page may do everything
const alertOnce = () => {}, deactivate = () => {}, getJSON = async () => ({});
const L = {}, P = {}, connect = () => {};
let PAINTS = 0; const paint = () => { PAINTS++; paintBar(); }, render = () => {};   // real paint() ends in paintBar()
let LOAD_STATE = async () => {};            // a scenario can swap this to feed server truth
const loadState = (...a) => LOAD_STATE(...a);
let POST_CALLS = 0, POST_IMPL = async () => ({});
const post = (...a) => { POST_CALLS++; return POST_IMPL(...a); };
__TRADING__
const bar = () => document.querySelector("#bar").innerHTML;
const out = {};
const seed = (over) => { S.data = {trading: Object.assign(
  {kill_switch: false, positions: [], connections: [{name: "demo-exchange", kind: "local", testnet: true}],
   approvals: [], journal: []}, over || {})};
  T.stop = null; T.killBusy = false; POST_CALLS = 0; };
const POS = n => Array.from({length: n}, (_, i) => ({connection: "demo-exchange", strategy: "sample-trend",
  symbol: ["ZEPH", "NODE", "GLID", "VANE"][i], side: "long", qty: 1, entry: 100, stop: 90, target: 120, opened_at: 1}));

(async () => {
  // A) within 100 ms of the click: spinner banner, dialog gone, operation armed. post never resolves.
  seed({positions: POS(4)});
  POST_IMPL = () => new Promise(() => {});
  const p = setKill(true);                       // not awaited: we read the instant state
  out.afterClick = {bar: bar(), phase: T.stop && T.stop.phase, on: T.stop && T.stop.on,
    total: T.stop && T.stop.total, killBusy: T.killBusy};

  // B) a second click while it is in flight must not send a second request
  setKill(true); setKill(true);
  out.doubleClick = {postCalls: POST_CALLS};

  // C) live progress from the engine's trade events: "2 of 4 closed. Latest: NODE closed +$0.30"
  onTrade({event: "closed", connection: "demo-exchange", symbol: "ZEPH", pnl: 0.45});
  onTrade({event: "closed", connection: "demo-exchange", symbol: "NODE", pnl: 0.30});
  out.mid = {bar: bar(), seen: T.stop.seen.length};
  out.rowClosing = stopRowTag({connection: "demo-exchange", symbol: "GLID"});
  out.rowClosed = stopRowTag({connection: "demo-exchange", symbol: "ZEPH"});

  // D) the confirmed summary, from the server's own reply, kept until dismissed
  seed({positions: POS(4), kill_switch: true});
  LOAD_STATE = async () => { S.data.trading.positions = []; };   // the refresh after a clean stop
  POST_IMPL = async () => ({kill_switch: true, failed: [], closed:
    [{symbol: "ZEPH", pnl: 0.45}, {symbol: "NODE", pnl: 0.30}, {symbol: "GLID", pnl: 0.25}, {symbol: "VANE", pnl: 0.48}]});
  await setKill(true);
  out.done = {bar: bar(), phase: T.stop && T.stop.phase};
  // dismiss: the summary goes, the plain server banner takes over
  T.stop.dismissed = true; paintBar();
  out.doneDismissed = bar();

  // E) one close failed: danger style, names it, says the app keeps trying
  seed({positions: POS(4), kill_switch: true});
  POST_IMPL = async () => ({kill_switch: true,
    closed: [{symbol: "ZEPH", pnl: 0.45}, {symbol: "NODE", pnl: 0.30}, {symbol: "GLID", pnl: 0.25}],
    failed: [{symbol: "VANE", connection: "demo-exchange"}]});
  await setKill(true);
  out.failed = bar();

  // E2) a position held for the user's answer: not covered, never "keeps trying to close it"
  const HELD = {...POS(1)[0], account_ask: true};
  seed({positions: [HELD, ...POS(2).slice(1)]});
  confirmKill();
  out.heldConfirm = T.dialog.body; T.dialog = null;
  POST_IMPL = async () => ({kill_switch: true, closed: [{symbol: "NODE", pnl: 0.30}],
    failed: [{symbol: "ZEPH", connection: "demo-exchange", held: true}]});
  LOAD_STATE = async () => { S.data.trading.positions = [HELD]; };
  const heldStop = setKill(true);
  onTrade({event: "failed", action: "close", held: true, connection: "demo-exchange", symbol: "ZEPH"});
  out.heldSeen = T.stop.seen.length;
  await heldStop;
  out.heldDone = bar();
  out.heldRow = stopRowTag(HELD);
  T.stop = null; paintBar();
  out.heldReload = bar();
  LOAD_STATE = async () => {};

  // F) the request failed / timed out: never guess. Say "Not confirmed. Checking...", read the real
  //    state, then show it. Here the server comes back still stopping with 2 open.
  seed({positions: POS(2)});
  POST_IMPL = async () => { throw new Error("network lost"); };
  LOAD_STATE = async () => { S.data.trading.kill_switch = true; };   // the server's real state
  const checkingBefore = {};
  // capture the "checking" banner the moment the catch sets it, before loadState resolves
  LOAD_STATE = async () => { checkingBefore.bar = bar(); S.data.trading.kill_switch = true; };
  await setKill(true);
  out.checking = checkingBefore.bar;
  out.afterFailure = {bar: bar(), stop: T.stop};
  LOAD_STATE = async () => {};

  // G) a stop from the CLI or another tab, or a reload mid-stop: no local operation, so the banner
  //    is driven purely by server truth (kill switch + how many are still open)
  seed({positions: POS(2), kill_switch: true}); paintBar();
  out.anotherTabStillOpen = bar();
  seed({positions: [], kill_switch: true}); paintBar();
  out.anotherTabAllStopped = bar();

  // G2) the disk takes no writes: said first, above the stop, and gone once everything is saved
  seed({kill_switch: true, not_saved: {says: "The disk takes no writes (<No space>). Free some space."}}); paintBar();
  out.unsaved = bar();
  S.data.trading.not_saved = null; paintBar();
  out.savedAgain = bar();

  // H) resume shows its own working banner
  seed({kill_switch: true});
  T.stop = {on: false, phase: "working", total: 0, seen: [], result: null, dismissed: false};
  out.resume = stopBannerHTML();

  console.log(JSON.stringify(out)); process.exit(0);   // do not wait for the 12 s notice timers
})();
"""


def _run() -> dict:
    harness = (HARNESS
               .replace("__UTIL__", (STATIC / "util.js").read_text().replace("export ", ""))
               .replace("__TRADING__", _trading_module()))
    # on standard input: as an argument the page script is longer than Linux allows
    p = subprocess.run(["node", "--input-type=module", "-"], input=harness,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, f"node failed:\n{p.stderr}\n{p.stdout}"
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_instant_feedback_on_click():
    o = _run()["afterClick"]
    assert o["phase"] == "working" and o["on"] is True and o["total"] == 4 and o["killBusy"] is True
    assert "Stopping trading" in o["bar"] and "bt-spin" in o["bar"]
    # the role must announce it to a screen reader without stealing focus
    assert 'role="status"' in o["bar"] and 'aria-live="polite"' in o["bar"]


def test_a_second_click_cannot_send_it_twice():
    assert _run()["doubleClick"]["postCalls"] == 1


def test_live_progress_counts_each_close():
    o = _run()
    assert o["mid"]["seen"] == 2
    assert "2 of 4 closed" in o["mid"]["bar"] and "NODE closed" in o["mid"]["bar"]
    assert "Closing" in o["rowClosing"] and "bt-spin" in o["rowClosing"]
    assert ">closed<" in o["rowClosed"]


def test_the_summary_is_the_servers_tally_and_stays_until_dismissed():
    o = _run()
    assert o["done"]["phase"] == "done"
    assert "Trading stopped." in o["done"]["bar"] and "4 positions closed" in o["done"]["bar"]
    assert "+$1.48" in o["done"]["bar"] and 'data-tr="stop-x"' in o["done"]["bar"]
    # once dismissed the plain server banner takes over
    assert "All trading is stopped." in o["doneDismissed"] and 'data-tr="stop-x"' not in o["doneDismissed"]


def test_a_failed_close_is_named_in_danger_style():
    bar = _run()["failed"]
    assert "banner kill" in bar and "still open" in bar and "VANE" in bar
    assert "keeps trying" in bar and "3 positions closed" in bar


def test_a_held_position_is_said_to_be_not_covered():
    o = _run()
    assert "Close <b>1 open position</b>" in o["heldConfirm"], "the held one is not promised to be closed"
    for k in ("heldConfirm", "heldDone", "heldReload"):
        assert "Not covered:" in o[k] and "ZEPH on demo-exchange" in o[k], k
        assert "keeps trying" not in o[k], k
    assert o["heldSeen"] == 0 and o["heldRow"] == "", "not counted as one being closed"
    assert "1 position closed" in o["heldDone"] and "banner kill" in o["heldDone"]
    assert "All trading is stopped." in o["heldReload"] and 'data-tr="tradewin-open"' in o["heldReload"] and "Resume trading" in o["heldReload"]


def test_a_failed_request_shows_the_true_state_not_a_guess():
    o = _run()
    assert "Not confirmed. Checking" in o["checking"]
    # after reading the server: still stopping, 2 open, and no stale local operation left
    assert "Stopping. 2 positions are still open." in o["afterFailure"]["bar"]
    assert o["afterFailure"]["stop"] is None


def test_a_stop_from_another_tab_or_a_reload_reads_server_truth():
    o = _run()
    assert "Stopping. 2 positions are still open." in o["anotherTabStillOpen"]
    assert "All trading is stopped." in o["anotherTabAllStopped"]
    # no command turns trading back on, so every banner that says it is stopped has the button
    for k in ("anotherTabStillOpen", "anotherTabAllStopped", "failed", "doneDismissed"):
        assert 'data-tr="tradewin-open"' in o[k] and ">Resume trading<" in o[k], k


def test_a_disk_that_takes_no_writes_is_said_first():
    o = _run()
    assert o["unsaved"].index("Nothing can be saved.") < o["unsaved"].index("All trading is stopped.")
    assert 'role="alert"' in o["unsaved"] and "(&lt;No space&gt;)" in o["unsaved"]
    assert "Nothing can be saved" not in o["savedAgain"] and "All trading is stopped." in o["savedAgain"]


def test_resume_has_its_own_working_banner():
    assert "Resuming trading" in _run()["resume"] and "bt-spin" in _run()["resume"]
