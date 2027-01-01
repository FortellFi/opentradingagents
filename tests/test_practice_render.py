"""The Practice run dialog, rendered in node against the real payloads the server builds.

Like test_desk_render, this feeds the page's own render function (prunDialogHTML) the exact
object /api/practice returns -- computed here by calling practice.run -- and fails if the
dialog throws or stops showing what it is for. The payload is built with a fake adapter and
in-memory candles, so nothing is sent and no venue is touched.
"""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the dialog's render function")


def _module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    src = 'var assetMark = () => "";\n' + src  # stub the asset-mark import the harness drops
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = """
const document = {querySelector: () => null, getElementById: () => null, addEventListener: () => {}, activeElement: null};
__UTIL__
const post = async () => ({});
const fmtP = n => (typeof n === "number" ? "$" + n.toLocaleString("en-US", {maximumFractionDigits: 2}) : "n/a");
const fmtUsd = (n, d) => (typeof n === "number" ? "$" + n.toLocaleString("en-US", {maximumFractionDigits: d == null ? 2 : d}) : "n/a");
const fmtUsdS = n => (typeof n === "number" ? (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US", {maximumFractionDigits: 2}) : "n/a");
const canGoLive = (ready, live) => !!ready && !live;   // the real one, kept in step with detail.js
__PRACTICE__
const out = {};
for (const scene of __SCENES__) {
  try { out[scene.name] = prunDialogHTML(scene.st); }
  catch (e){ out[scene.name] = "THREW: " + e.message; }
}
console.log(JSON.stringify(out));
"""


def _candles(n=400, start=90_000.0, tf_ms=3_600_000):
    import time as _t
    base = (int(_t.time() * 1000) // tf_ms - n) * tf_ms
    out, p = [], start
    for i in range(n):
        o = p
        c = o + 200 * math.sin(i / 15.0) + 40
        out.append({"ts": base + i * tf_ms, "open": o, "high": max(o, c) + 5, "low": min(o, c) - 5,
                    "close": c, "volume": 1.0})
        p = c
    return out


def _payload(strategy_factory, verdict, monkeypatch):
    """Build a real practice payload for a scene. verdict is 'ready', 'refused' (too small),
    'short', or 'nosignal'."""
    from dashboard import practice, state, trader
    from dashboard.adapters import fake
    body = ("return {'action': 'long', 'stop': candles[-1]['close'] * 0.98, "
            "'target': candles[-1]['close'] * 1.03}")
    allow_short = True
    if verdict == "short":
        body = "return {'action': 'short', 'stop': candles[-1]['close'] * 1.02}"
        allow_short = False
    if verdict == "nosignal":
        body = "return {'action': 'hold'}"
    strategy_factory(name="sample-trend", lookback=50, body=body,
                     risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": allow_short})
    state.set_limit("max_total_loss_usd", 1000.0)
    if verdict == "refused":
        state.set_limit("max_risk_per_trade_usd", 0.05)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    fake.BOOK["markets"] = {"SAMPLEUSDT": {"base": "SAMPLE", "quote": "USDT", "kind": "perp",
                                           "min_notional": 10.0, "lot": 0.001, "tick": 0.01}}
    monkeypatch.setattr(practice, "_paper_readiness", lambda *a, **k: {
        "ready": verdict == "ready", "says": "Not yet - needs 7 more days.",
        "days": 21 if verdict == "ready" else 9, "days_need": 21,
        "trades": 14 if verdict == "ready" else 6, "trades_need": 10})
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return practice.run("sample-trend", "SAMPLEUSDT", "demo-exchange", state.load_config(), tr, candles=candles)


def _render(scenes) -> dict:
    src = (HARNESS.replace("__UTIL__", _module("util"))
                  .replace("__PRACTICE__", _module("practice"))
                  .replace("__SCENES__", json.dumps(scenes)))
    out = Path(_render.tmp) / "prun.js"
    out.write_text(src)
    r = subprocess.run(["node", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, f"the dialog render crashed:\n{r.stderr}"
    return json.loads(r.stdout)


@pytest.fixture(autouse=True)
def _tmp(tmp_path):
    _render.tmp = tmp_path


def _scene(name, data, strategy="sample-trend", symbol="SAMPLEUSDT", phase="result"):
    return {"name": name, "st": {"phase": phase, "data": data, "strategy": strategy, "symbol": symbol, "err": ""}}


def test_the_ready_dialog_shows_order_strip_and_passing_checks(strategy_factory, strat_home, monkeypatch):
    data = _payload(strategy_factory, "ready", monkeypatch)
    assert data["verdict"] == "ready"
    html = _render([_scene("ready", data)])["ready"]
    assert not html.startswith("THREW:"), html
    # the "nothing is sent" badge, and the order it would place
    assert "Nothing is sent" in html
    assert "The order it would place now" in html and ("Buy" in html)
    assert "If the stop is hit" in html
    # the three-step strip, with Practice run as the current step
    assert "prun-strip" in html
    for step in ("Paper", "Practice run", "Go live"):
        assert f">{step}</div>" in html
    assert "prun-step cur" in html and "Would the next order go through?" in html
    assert "takes seconds, nothing is sent" in html
    # passing checks are folded into one line that opens on a ready result
    assert 'class="ck-row pass"' in html and "Account answers" in html
    assert "checks passed" in html and "<details class=\"prun-passes\" open>" in html
    # keys are merged into the account row, not a separate one
    assert "keys work for reading" in html and "Keys reach the account" not in html
    # the one-line answer leads, green, with only the signal line under it; no closing paragraph
    assert '<div class="prun-bnr ok">' in html and "This trade would go through" in html
    assert "prun-bnr-sig" in html
    assert "Not tested" in html
    # ready AND paper finished -> Go live is offered as the main button (mirrors the page)
    assert 'class="dbtn primary" data-golive=' in html and "data-prgolive" in html


def test_go_live_is_hidden_when_paper_is_not_finished(strategy_factory, strat_home, monkeypatch):
    """The dialog's Go live mirrors the page's: offered only when paper is ready. With paper
    unfinished the page's button is disabled, so the dialog shows only Close and Run again."""
    data = _payload(strategy_factory, "ready", monkeypatch)
    data["paper"] = {**data["paper"], "ready": False}   # paper not finished
    html = _render([_scene("rnf", data)])["rnf"]
    assert not html.startswith("THREW:"), html
    assert "data-prgolive" not in html and "Run again" in html


def test_the_refused_dialog_leads_with_the_failed_check_and_a_fix(strategy_factory, strat_home, monkeypatch):
    data = _payload(strategy_factory, "refused", monkeypatch)
    assert data["verdict"] == "would be refused"
    html = _render([_scene("refused", data)])["refused"]
    assert not html.startswith("THREW:"), html
    assert '<div class="prun-bnr warn">' in html and "This trade would be refused" in html
    assert 'class="ck-row block"' in html            # the failed check, in the warning colour
    # the failed check comes before the folded passing ones
    assert html.index('ck-row block') < html.index('ck-row pass')
    # a too-small order shows the size it WANTED, not a bare 0, under an honest title
    assert "The order it would try" in html and "The order it would place now" not in html
    assert "Buy 0 " not in html and "about $0.00" not in html
    assert "Costs in and out" in html              # the round trip, not one side
    # refused -> Run again, not Go live, and the passes fold stays closed
    assert "Run again" in html and "data-prgolive" not in html
    assert "<details class=\"prun-passes\" open>" not in html


def test_the_short_dialog_says_the_strategy_is_long_only(strategy_factory, strat_home, monkeypatch):
    data = _payload(strategy_factory, "short", monkeypatch)
    assert data["verdict"] == "would be refused" and data["order"] is None
    html = _render([_scene("short", data)])["short"]
    assert not html.startswith("THREW:"), html
    assert "only buys" in html and "allow_short" not in html
    assert "The order it would place now" not in html   # no order block when nothing would be placed


def test_the_no_signal_dialog_says_so_and_still_shows_account_checks(strategy_factory, strat_home, monkeypatch):
    data = _payload(strategy_factory, "nosignal", monkeypatch)
    assert data["verdict"] == "could not check"
    html = _render([_scene("nosignal", data)])["nosignal"]
    assert not html.startswith("THREW:"), html
    # the grey one-line answer leads; the "checks below" wording is gone with the closing paragraph
    assert '<div class="prun-bnr muted">' in html and "No signal yet, so there is no order to check" in html
    assert "checks below" not in html
    assert "Account answers" in html
    assert "The order it would place now" not in html


def test_loading_and_error_states_render(strategy_factory, strat_home):
    out = _render([
        {"name": "loading", "st": {"phase": "loading", "data": None, "strategy": "s", "symbol": "X", "err": ""}},
        {"name": "error", "st": {"phase": "error", "data": None, "strategy": "s", "symbol": "X",
                                 "err": "the venue timed out"}},
    ])
    assert "Checking your account" in out["loading"]
    assert "Could not run the practice check" in out["error"] and "the venue timed out" in out["error"]
    assert "Nothing was sent" in out["error"]


def test_the_strategy_name_is_escaped_not_run(strategy_factory, strat_home, monkeypatch):
    """A strategy name reaches the dialog as text; a planted tag must render escaped, on a
    surface that sits over the one page where trading is switched on."""
    data = _payload(strategy_factory, "ready", monkeypatch)
    html = _render([_scene("x", data, strategy="<img src=x onerror=alert(1)>")])["x"]
    assert "<img src=x onerror=alert(1)>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
