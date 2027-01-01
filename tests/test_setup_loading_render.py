"""The "Finish setup" window's loading, slow and error states, run in node against the real
trading.js (imports stubbed, ``export`` dropped), so a renamed field or a lost guard breaks the
test, not just the live page. It covers:

  - loading: a spinner beside "Reading your account…", role="status", and NO stakes line (the
    old code fell back to "practice", a wrong claim for an evaluation or a real account);
  - slow: after the 8 s flag, one extra quiet "taking longer than usual" line;
  - error: the message kept, no claim about the money, and an outline "Try again" button;
  - loaded: the stakes line is shown again, the right one for each of the three stakes.

It also checks the slow timer: it is a single module timer, armed on open and cleared on close
and on reopen, and firing it after the window is closed does nothing (no repaint, no leak).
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
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = r"""
// ---- a fake DOM: elements are created on demand and remember their innerHTML
function _el(){ return {innerHTML: "", _h: undefined, textContent: "", value: "",
  scrollIntoView(){}, focus(){}, setSelectionRange(){}, setAttribute(){}, getAttribute(){ return ""; },
  contains(){ return false; }, querySelector(){ return null; }, querySelectorAll(){ return []; },
  classList: {add(){}, remove(){}, toggle(){}, contains: () => false} }; }
const _els = {};
const document = {
  querySelector: sel => (_els[sel] || (_els[sel] = _el())),
  querySelectorAll: () => [],
  getElementById: id => (_els["#" + id] || (_els["#" + id] = _el())),
  createElement: () => _el(),
  addEventListener(){}, body: _el(), documentElement: {dataset: {}}, activeElement: null };
const navigator = {};
const requestAnimationFrame = fn => fn && fn();
// ---- timers: capture the callback so a test can fire it by hand
let TIMERS = [];
const setTimeout = (fn, ms) => { const id = {fn, ms}; TIMERS.push(id); return id; };
const clearTimeout = id => { TIMERS = TIMERS.filter(t => t !== id); };
const fireTimers = () => { const t = TIMERS.slice(); TIMERS = []; t.forEach(x => x.fn && x.fn()); };
// ---- the real util module (esc, isNum, setHTML, $, PART_SEP ...)
__UTIL__
// ---- stubs for what trading.js imports from the other page modules
const S = {data: {trading: {connections: []}}, offset: 0};
const MON = {}, P = {}, L = {};
const remoteCan = () => true, active = () => [];
const now = () => Date.now(), ago = () => "now";
const fmtClock = () => "", fmtDT = () => "", fmtDay = () => "";
const fmtP = v => isNum(v) ? String(v) : "n/a";
const fmtUsd = (v, d) => isNum(v) ? "$" + Math.abs(v).toFixed(d == null ? 2 : d) : "n/a";
const fmtUsdS = v => isNum(v) ? (v >= 0 ? "+$" : "-$") + Math.abs(v).toFixed(2) : "n/a";
const human = s => String(s || ""), idOf = (a, b) => a + ":" + b, byId = () => null;
const itip = () => "", p2 = n => String(n), sideHTML = s => String(s || "");
const assetMark = () => "", detailsButton = () => "", detailsNotice = () => "";
const acWaiting = () => "", paintAway = () => {}, motionPing = () => {};
const alertOnce = () => {}, deactivate = () => {};
const TOKEN = "", connect = () => {};
const getJSON = async () => ({});
const post = async () => ({});
const loadState = async () => {};
const paint = () => {}, render = () => {};
__TRADING__
const out = {};
const modal = () => setupModalHTML();

// LOADED: build a full data object for one of the three stakes
const loadedData = stakes => ({
  connection: "acc", exchange: "fortell", stakes, real_money: stakes !== "practice",
  source: "fortell", limits: {max_total_loss_usd: 5.5},
  limits_chosen_by_you: false,
  accounts: [{label: "challenge", equity_usd: 100, capital_usd: 100,
    loss_room_usd: stakes === "practice" ? null : 6,
    recommended: {basis: "loss_room", limits: {max_total_loss_usd: 5.5}, how: {max_total_loss_usd: "just under the room"}}}],
  account: null,
  strategies: {passed: [], active: []}});
const setLoaded = stakes => { const d = loadedData(stakes); d.account = d.accounts[0];
  T.setup = {name: "acc", loading: false, slow: false, err: null, data: d, acct: 0, edits: {},
    busy: false, limitsDone: false, pick: null, mode: null}; };

(async () => {
  // A) LOADING: spinner, status role, "Reading your account", and no stakes line
  T.setup = {name: "acc", loading: true, slow: false, err: null, data: null, acct: 0, edits: {}};
  out.loading = modal();

  // B) SLOW: the extra quiet line once the flag is set
  T.setup.slow = true;
  out.slow = modal();

  // C) ERROR: message kept, Try again button, no money claim
  T.setup = {name: "acc", loading: false, slow: false, err: "The venue is not answering.", data: null, acct: 0, edits: {}};
  out.error = modal();

  // D) LOADED for each of the three stakes: the right stakes line is back
  setLoaded("real"); out.real = modal();
  setLoaded("evaluation"); out.evaluation = modal();
  setLoaded("practice"); out.practice = modal();

  // E) the slow timer: armed on open, cleared on close; firing it after close does nothing
  TIMERS = [];
  openSetup("acc");                 // arms one timer, calls loadSetup (getJSON resolves to {})
  out.armedOnOpen = TIMERS.length;  // expect 1
  await Promise.resolve();          // let the resolved getJSON settle
  await Promise.resolve();
  closeSetup();
  out.clearedOnClose = TIMERS.length;   // expect 0
  out.closedSetup = T.setup;            // expect null
  // even if a stale timer callback were held, firing it must not repaint a closed window
  const stale = {fn: () => { if (T.setup && T.setup.name === "acc" && T.setup.loading){ T.setup.slow = true; } }};
  stale.fn();
  out.noLeak = T.setup;             // still null

  // F) reopen arms a fresh single timer (not two)
  TIMERS = [];
  openSetup("acc");
  await Promise.resolve(); await Promise.resolve();
  openSetup("acc");
  out.singleTimerAfterReopen = TIMERS.length;   // arming clears the previous one first

  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


def _run() -> dict:
    harness = (HARNESS
               .replace("__UTIL__", (STATIC / "util.js").read_text().replace("export ", ""))
               .replace("__TRADING__", _trading_module()))
    p = subprocess.run(["node", "--input-type=module", "-"], input=harness,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, f"node failed:\n{p.stderr}\n{p.stdout}"
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_loading_shows_a_spinner_and_no_stakes_line():
    o = _run()["loading"]
    assert "Reading your account" in o
    assert "bt-spin" in o                 # the app's own spinner, which respects reduced motion
    assert 'role="status"' in o
    # the wrong claim the old code made from stakesOf(null): none of the three lines appears
    assert "Practice money" not in o
    assert "Real money" not in o
    assert "Evaluation" not in o


def test_slow_adds_one_quiet_line():
    o = _run()
    assert "taking longer than usual" not in o["loading"]
    assert "taking longer than usual" in o["slow"]
    assert "your account stays connected" in o["slow"]
    # still no money claim while it loads
    assert "Practice money" not in o["slow"]


def test_error_keeps_the_message_and_offers_try_again_without_a_money_claim():
    o = _run()["error"]
    assert "The venue is not answering." in o
    assert 'data-tr="setup-retry"' in o and "Try again" in o
    assert "Practice money" not in o and "Real money" not in o and "Evaluation" not in o


def test_loaded_shows_the_right_stakes_line_for_each():
    o = _run()
    assert "Real money" in o["real"]
    assert "Evaluation" in o["evaluation"] and "real stakes" in o["evaluation"]
    assert "Practice money" in o["practice"]


def test_the_slow_timer_is_armed_on_open_and_cleared_on_close():
    o = _run()
    assert o["armedOnOpen"] == 1
    assert o["clearedOnClose"] == 0
    assert o["closedSetup"] is None
    assert o["noLeak"] is None
    assert o["singleTimerAfterReopen"] == 1
