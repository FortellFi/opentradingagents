"""The connect window sends keys only to what it shows as chosen.

A built-in venue picked first and then your own adapter under "More" used to send the adapter's keys
to that venue. The first half runs the real trading.js in node: real clicks through its own click,
input and submit handlers, in every order, and reads the request that leaves the page. The second
half posts mixed requests to the dashboard's own server: they are refused before a key is used.
"""
import contextlib
import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from dashboard import adapters, dashboard, secrets, state, trader

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the page's own module")

HARNESS = r"""
const _els = {}, on = {};
function _el(){ return {innerHTML: "", _h: undefined, textContent: "", value: "", hidden: false, focus(){}, scrollIntoView(){},
  setAttribute(){}, querySelector(){ return null; }, querySelectorAll(){ return []; }, contains(){ return false; },
  classList: {add(){}, remove(){}, toggle(){}, contains(){ return false; }}}; }
const document = {querySelector: s => (_els[s] || (_els[s] = _el())), querySelectorAll: () => [], getElementById: () => _el(),
  createElement: () => _el(), addEventListener: (k, fn) => { (on[k] = on[k] || []).push(fn); }, body: _el(), activeElement: null};
const navigator = {}, requestAnimationFrame = fn => fn && fn(), fetch = async () => ({ok: false});
__UTIL__
const S = {data: {trading: {connections: [], local_adapters: ["my-broker", "other-broker"], ccxt: {installed: true}}}, offset: 0};
const MON = [], L = {}, P = {}, active = () => [], byId = () => null, now = () => 0, ago = () => "now", human = s => String(s);
const fmtClock = () => "", fmtDT = () => "", fmtDay = () => "", fmtP = String, fmtUsd = String, fmtUsdS = String, p2 = String;
const idOf = (a, b) => a + ":" + b, itip = () => "", sideHTML = String, remoteCan = () => true, remoteWhy = () => "";
const alertOnce = () => {}, paintAway = () => {}, deactivate = () => {}, getJSON = async () => ({}), connect = () => {}, motionPing = () => {};
const render = () => {}, loadState = async () => {}, paint = () => paintConnectModal();
const SENT = []; let ANSWER = async () => ({exchange: "sample", balance: 1});
const post = async (path, body) => { if (path !== "/api/connections/add") return {}; SENT.push(body); return ANSWER(); };
__TRADING__
T.ex = {exchanges: __NATIVE__.concat([{id: "binanceusdm", name: "Binance", testnet: true}, {id: "hyperliquid", name: "Hyperliquid", testnet: true}])};
const wait = () => new Promise(r => setTimeout(r, 0));
const html = () => document.querySelector("#cxmodal").innerHTML, title = () => (/id="cx-t">([^<]*)</.exec(html()) || [])[1];
const fire = (k, target, more) => on[k].forEach(fn => fn({target, preventDefault(){}, ...more}));
function press(tr, data){
  const t = {dataset: {tr, ...data}, closest: s => s === "[data-tr]" ? t : null};
  fire("click", t);
  if (T.dialog && T.dialog.onOk){ const d = T.dialog; T.dialog = null; d.onOk(); }   // "real money?" answered with Continue
}
// a button counts only when the window offers it, and a field takes text only when it is on it
const act = {
  venue: v => press("connect-venue", {v: VENUES.find(x => x.k === v || x.kind === v).k}),
  adapter: v => { if (!html().includes(`data-tr="adapter" data-v="${v}"`)) throw new Error("no button for " + v); press("adapter", {v}); },
  close: () => press("form-close", {}),
  escape: () => fire("keydown", {dataset: {}}, {key: "Escape"}),
  type: (k, v) => { if (!html().includes(`data-ff="${k}"`)) throw new Error("no field " + k); fire("input", {type: "text", value: v, dataset: {ff: k}}); },
  tick: () => fire("input", {type: "checkbox", checked: true, dataset: {ff: "confirm"}}),
  submit: () => fire("submit", {closest: () => ({})}),
};
const keys = () => ["api_key", "secret", "password", "wallet_address", "private_key"].map(k => T.form[k]).filter(Boolean);
(async () => {
  const out = [];
  const run = async steps => { for (const [a, ...p] of steps){ act[a](...p); await wait(); out.push({step: [a, ...p].join(" "), title: title(), keys: keys()}); } };
  __RUN__
  console.log(JSON.stringify({sent: SENT, steps: out, open: !!T.formOpen, title: title(), keys: keys(), message: T.formMsg}));
})();
"""


def page(run):
    def module(name):
        src = re.sub(r"^import .*;$", "", (STATIC / name).read_text(), flags=re.M)
        return re.sub(r"^export ", "", src, flags=re.M)
    js = HARNESS.replace("__RUN__", run).replace("__NATIVE__", json.dumps(adapters.NATIVE_EXCHANGES)) \
        .replace("__UTIL__", module("util.js")).replace("__TRADING__", module("trading.js"))
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def clicks(*steps):
    return page(f"await run({json.dumps(steps)});")


#: built-in venues of the page: their kind, and the fields their window asks for
VENUES = {"fortell": ("fortell", ["api_key"]), "binance-demo": ("ccxt", ["api_key", "secret"]),
          "binance-live": ("ccxt", ["api_key", "secret"]), "hyperliquid-live": ("ccxt", ["wallet_address", "private_key"]),
          "tradexyz-live": ("ccxt", ["wallet_address", "private_key"]), "phoenix": ("phoenix", ["api_key", "secret", "password"]),
          "pacifica": ("pacifica", ["api_key", "secret"]), "imperial": ("imperial", ["api_key", "secret"]),
          "bullet": ("bullet", ["api_key", "secret"]), "jupiter-perps": ("jupiter_perps", ["api_key", "secret", "password"])}
OWN = [("type", "api_key", "OWN-key"), ("type", "secret", "OWN-secret"), ("type", "floor", "50"), ("submit",)]
ADDRESS = "0x" + "a" * 40


def typed(venue):
    return [("type", f, ADDRESS if f == "wallet_address" else f"VENUE-{f}") for f in VENUES[venue][1]]


def is_only_the_adapter(body, name="my-broker"):
    assert body["kind"] == "local" and body["adapter"] == name
    assert not {"exchange", "dex", "password", "wallet_address", "private_key"} & set(body)
    assert "VENUE" not in json.dumps(body) and ADDRESS not in json.dumps(body)
    assert adapters.mixed_up(body, body) is None


@needs_node
@pytest.mark.parametrize("venue", list(VENUES))
def test_a_venue_then_your_own_adapter_sends_the_adapter_only(venue):
    j = clicks(("venue", venue), *typed(venue), ("adapter", "my-broker"), *OWN)
    assert len(j["sent"]) == 1
    is_only_the_adapter(j["sent"][0])
    assert (j["sent"][0]["api_key"], j["sent"][0]["secret"]) == ("OWN-key", "OWN-secret")
    chosen = next(s for s in j["steps"] if s["step"].startswith("adapter"))
    assert chosen["title"] == "Connect my-broker" and chosen["keys"] == []   # what was typed for the venue is gone


@needs_node
@pytest.mark.parametrize("venue", list(VENUES))
def test_your_own_adapter_then_a_venue_sends_the_venue_only(venue):
    kind, fields = VENUES[venue]
    j = clicks(("venue", "binance-demo"), ("adapter", "my-broker"), *OWN[:2], ("close",), ("venue", venue), *typed(venue),
               ("type", "floor", "50"), ("tick",), ("submit",))
    assert next(s for s in reversed(j["steps"]) if s["step"] == f"venue {venue}")["keys"] == []
    assert len(j["sent"]) == 1
    body = j["sent"][0]
    assert body["kind"] == kind and body["exchange"] and "adapter" not in body and "OWN" not in json.dumps(body)
    assert all(body[f] for f in fields)
    assert adapters.mixed_up(body, body) is None


@needs_node
@pytest.mark.parametrize("first, then", [("phoenix", "pacifica"), ("binance-demo", "binance-live"), ("tradexyz-live", "hyperliquid-live")])
def test_another_venue_starts_with_empty_keys(first, then):
    """Also the same exchange's real account, and another market list of one exchange."""
    j = clicks(("venue", first), *typed(first), ("close",), ("venue", then), ("type", "floor", "50"), ("submit",))
    assert j["sent"] == [] and j["keys"] == []
    assert j["message"]["text"].startswith("Enter your")


@needs_node
def test_one_adapter_after_another_starts_with_empty_keys():
    j = clicks(("venue", "tradexyz-live"), ("adapter", "my-broker"), ("type", "api_key", "FIRST-key"), ("adapter", "other-broker"),
               *OWN[1:])
    is_only_the_adapter(j["sent"][0], "other-broker")
    assert j["sent"][0]["api_key"] == "" and "FIRST" not in json.dumps(j["sent"])


@needs_node
@pytest.mark.parametrize("close", ["close", "escape"])
def test_a_reopened_window_sends_what_it_shows(close):
    j = clicks(("venue", "phoenix"), *typed("phoenix"), ("adapter", "my-broker"), ("type", "api_key", "OWN-key"), (close,),
               ("venue", "phoenix"), ("adapter", "my-broker"), *OWN[1:])
    is_only_the_adapter(j["sent"][0])
    assert j["sent"][0]["api_key"] == ""   # typed before the window closed and the venue was picked again


@needs_node
def test_the_same_choice_keeps_what_was_typed():
    j = clicks(("venue", "phoenix"), ("adapter", "my-broker"), ("type", "api_key", "OWN-key"), ("adapter", "my-broker"))
    assert j["keys"] == ["OWN-key"]


@needs_node
def test_a_refused_adapter_stays_chosen_for_the_next_try():
    first = json.dumps([("venue", "phoenix"), ("adapter", "my-broker"), *OWN])
    j = page(f"""ANSWER = async () => {{ throw new Error("wrong key"); }};
      await run({first}); await run([["type", "api_key", "OWN-key-2"], ["submit"]]);""")
    assert len(j["sent"]) == 2 and j["title"] == "Connect my-broker"
    assert j["message"]["text"] == "Not connected. wrong key"
    for body in j["sent"]:
        is_only_the_adapter(body)
    assert j["sent"][1]["api_key"] == "OWN-key-2"


@needs_node
@pytest.mark.parametrize("works", [True, False])
def test_another_choice_while_the_first_is_tested_is_left_alone(works):
    first = json.dumps([("venue", "phoenix"), ("adapter", "my-broker"), *OWN])
    answer = "yes({exchange: 'mine'})" if works else "no(new Error('wrong key'))"
    j = page(f"""let done; ANSWER = () => new Promise((yes, no) => {{ done = () => {answer}; }});
      await run({first});
      await run([["close"], ["venue", "pacifica"], ["type", "api_key", "PACIFICA-key"]]);
      done(); await wait(); await wait();""")
    assert len(j["sent"]) == 1
    is_only_the_adapter(j["sent"][0])
    assert j["open"] and j["title"] == "Connect Pacifica" and j["keys"] == ["PACIFICA-key"]
    if not works:   # the failure names the connection it belongs to
        assert j["message"]["text"] == "my-broker is not connected. wrong key"


# ------------------------------------------------------------------------------- the server's own guard

KEYS = {"api_key": "SAMPLE-KEY-1", "secret": "SAMPLE-SECRET-1"}
WALLET = {"wallet_address": ADDRESS, "private_key": "SAMPLE-WALLET-KEY"}
MIXED = {
    "a built-in kind and an adapter": {"kind": "phoenix", "adapter": "mine"},
    "an adapter and no kind": {"adapter": "mine"},
    "an adapter through exchange support": {"kind": "ccxt", "exchange": "binanceusdm", "adapter": "mine"},
    "your own adapter and a venue": {"kind": "local", "adapter": "mine", "exchange": "phoenix"},
    "your own adapter and a market list": {"kind": "local", "adapter": "mine", "dex": "xyz"},
    "your own adapter without its name": {"kind": "local"},
    "two venues": {"kind": "phoenix", "exchange": "pacifica"},
    "a native venue and a ccxt exchange": {"kind": "fortell", "exchange": "binanceusdm"},
    "a native venue through exchange support": {"kind": "ccxt", "exchange": "phoenix"},
    "a native venue and no kind": {"exchange": "jupiter-perps"},
    "a market list for another exchange": {"kind": "ccxt", "exchange": "binanceusdm", "dex": "xyz"},
    "a wallet key for a native venue": {"kind": "phoenix", "exchange": "phoenix", **WALLET},
    "an exchange that is not a name": {"kind": "ccxt", "exchange": ["phoenix"]},
}


@pytest.fixture
def desk(monkeypatch):
    """The dashboard's own server; every adapter that would be built is written down, none is real."""
    built = []

    class Check:
        def __init__(self, conn, secret):
            built.append((dict(conn), dict(secret)))

        def check(self):
            return {"balance": 100.0, "currency": "USD"}
    monkeypatch.setattr(adapters, "build", Check)
    live = dashboard.Live(state.load_config())
    monkeypatch.setattr(live, "sync_active", lambda: None)
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def add(body):
        req = urllib.request.Request(f"http://127.0.0.1:{handler.port}/api/connections/add", json.dumps(body).encode(), method="POST",
                                     headers={"X-Opentradingagents-Token": "tok", "Sec-Fetch-Site": "same-origin"})
        try:
            with contextlib.closing(urllib.request.urlopen(req)) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    add.built = built
    yield add
    srv.shutdown()


@pytest.mark.parametrize("what", list(MIXED))
def test_a_mixed_request_is_refused_before_a_key_is_used(desk, what):
    floor = state.load_config()["limits"]["max_total_loss_usd"]
    code, j = desk({"name": "sample", **KEYS, **MIXED[what], "max_total_loss_usd": 77})
    assert code >= 400 and "mixes two connections" in j["error"] and "No key was used or saved" in j["error"]
    assert "SAMPLE-" not in j["error"]
    assert desk.built == []                                            # no adapter, so no venue heard of the key
    assert secrets.load("sample") is None
    assert state.read_json(trader.CONNECTIONS, {}) == {}
    assert state.load_config()["limits"]["max_total_loss_usd"] == floor


@pytest.mark.parametrize("kind", sorted({e["kind"] for e in adapters.NATIVE_EXCHANGES}))
def test_an_adapter_name_is_refused_with_every_built_in_kind(kind):
    assert "your own adapter 'mine'" in adapters.mixed_up({"kind": kind, "adapter": "mine"}, KEYS)


@pytest.mark.parametrize("body", [
    {"kind": "local", "adapter": "mine", **KEYS},
    {"kind": "ccxt", "exchange": "binanceusdm", "testnet": True, **KEYS},
    {"exchange": "binanceusdm", **KEYS},
    {"kind": "ccxt", "exchange": "hyperliquid", "dex": "xyz", **WALLET},
    {"kind": "fortell", **KEYS},                                       # a native venue may leave its exchange out
    *({"kind": e["kind"], "exchange": e["id"], **KEYS} for e in adapters.NATIVE_EXCHANGES)])
def test_a_request_of_one_piece_is_still_taken(desk, body):
    code, j = desk({"name": "sample", **body})
    assert code == 200, j
    assert len(desk.built) == 1 and desk.built[0][0]["kind"] == body.get("kind", "ccxt")
    assert "sample" in state.read_json(trader.CONNECTIONS, {})


def test_the_window_ends_above_the_phone_tab_bar():
    css = (ROOT / "dashboard" / "dashboard.html").read_text()
    phone = css[css.index("/* phone (<=760px): a fixed bottom tab bar"):]
    assert ".cxwrap:not([data-aw]){bottom:calc(57px + env(safe-area-inset-bottom,0))}" in phone
