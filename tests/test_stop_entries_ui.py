"""The "Stop new trades" surface: a calmer, secondary control beside the red kill switch, an amber
strip while on, a blocked approval, and the same page token/host protection as /api/kill.

Static assertions on the page source guard the wiring (the render tests in test_desk_render.py prove
the modules still execute); the route test proves the endpoint is reachable and flips the state.
"""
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

from dashboard import dashboard, state, trader

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"


def test_the_two_controls_are_distinct_and_calm():
    tr = (STATIC / "trading.js").read_text()
    # both controls are cards in the Trading window: the calm amber "Stop new trades" says what it
    # keeps, the red "Stop all trading" says what it closes
    assert 'twCard("hold", pause, "Stop new trades"' in tr
    assert "Nothing new opens. Open positions keep their stops and exits." in tr
    assert 'twCard("stop", stopIco, "Stop all trading"' in tr
    assert "Closes every position this app opened" in tr
    assert "${cNew}${cAll}" in tr                      # the calmer one comes first
    css = PAGE.read_text()
    # the strip and the Stop-new-trades card are amber (warn), never the red kill colour (down)
    assert ".banner.hold{background:var(--warn-bg)}" in css
    assert ".tw-cico.hold{color:var(--warn);background:var(--warn-bg)}" in css
    assert ".tw-cico.stop{color:var(--down)" in css


def test_the_amber_strip_is_one_plain_sentence():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function stopEntriesStripHTML"):tr.index("export function confirmStopEntries")]
    assert 'class="banner hold"' in body               # amber, not the red kill banner
    assert "New trades are stopped." in body and "running" in body
    assert "seEndsText(se.until)" in body               # "Ends tomorrow 05:34" etc., local time
    # the one-sentence strip does not repeat the stops/targets line (that lives in the dialog)
    assert "keep their stops" not in body
    assert 'data-tr="allow-entries"' in body           # the resume control, which asks to confirm
    # the strip shows on the Desk and Positions pages, not forced onto every page
    assert 'S.view === "desk"' in tr and 'S.view === "positions"' in tr


def test_the_end_time_on_screen_is_local_with_the_day_named():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("function seEndsText"):tr.index("export function stopEntriesStripHTML")]
    assert "tomorrow" in body and "fmtClock(ms)" in body   # local clock, day named when not today


def test_when_on_a_filled_button_stays_on_every_page():
    tr = (STATIC / "trading.js").read_text()
    # the one top-bar control turns filled amber while new trades are stopped, on every page, and
    # opens the Trading window, which offers to allow them again
    assert 'const tKey = kill ? "stopped" : se.on ? "hold" : "on";' in tr
    assert 'k === "hold" ? "New trades are stopped"' in tr      # its name and hover say the state
    assert 'data-tr="win-allow"' in tr
    # the phone More menu mirrors it instead of always offering "Stop new trades"
    assert "moreSe.lastChild.nodeValue = tradeStateWord(tKey);" in tr
    assert 'moreSe.classList.toggle("on", kill || se.on);' in tr
    css = PAGE.read_text()
    assert ".tradectl.hold{color:var(--warn);border-color:var(--warn);background:var(--warn-bg)}" in css
    # the control is never hidden, a phone included
    assert not re.search(r"\.tradectl[^{}]*\{[^}]*display:\s*none", css)


def test_the_grammar_agrees_with_the_count():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function confirmStopEntries"):tr.index("export function confirmAllowEntries")]
    assert "1 open position</b> keeps its stop, target and exits" in body
    assert "open positions</b> keep their stops, targets and exits" in body


def test_the_dialog_offers_the_durations():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function confirmStopEntries"):tr.index("export function confirmAllowEntries")]
    assert "Until I switch it back on" in body
    for secs in ("3600", "28800", "86400"):            # 1h, 8h, 24h
        assert secs in body
    assert "keep" in body and "stops, targets and exits" in body   # one line on what stays running


def test_resume_asks_to_confirm():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function confirmAllowEntries"):tr.index("export async function setStopEntries")]
    assert "askConfirm" in body and "Allow new trades" in body


def test_a_blocked_approval_cannot_be_approved():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function approvalHTML"):tr.index("export function paintBar")]
    assert "stopEntries().on" in body
    assert "New trades are stopped, so this cannot be approved" in body
    assert "busy || held" in body                      # the Approve button is disabled while stopped


def test_the_phone_top_bar_does_not_overflow():
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))
    # the top bar holds one small icon button for both controls, so there is nothing to move away
    assert ".tradectl{display:inline-flex;align-items:center;justify-content:center;width:32px;height:30px" in css
    assert "topstop" not in css and "topstop" not in (STATIC / "trading.js").read_text()
    # and both are also reachable from the More menu, which opens the same window
    assert 'class="more-stopentries" data-tr="tradewin-open"' in PAGE.read_text()


def test_the_route_is_protected_and_flips_the_state():
    live = dashboard.Live(state.load_config())
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "tok123", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{handler.port}"

    def post(path, body=b'{"on": true}', token=None, **headers):
        req = urllib.request.Request(base + path, data=body, method="POST", headers=headers)
        if token:
            req.add_header("X-Opentradingagents-Token", token)
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    assert post("/api/stop-entries") == 403                      # no token: same guard as /api/kill
    assert post("/api/stop-entries", token="tok123") == 200
    assert live.trader.entries_stopped() is True
    # allowing new trades is the user's step on the page: a script that only read the page token is
    # refused and the stop stays on; the page's own request (a browser names its origin) goes through
    assert post("/api/stop-entries", body=b'{"on": false}', token="tok123") == 403
    assert live.trader.stop_entries_state() == {"on": True, "until": None}
    for page in ({"Origin": base}, {"Sec-Fetch-Site": "same-origin"}):
        assert post("/api/stop-entries", token="tok123", **page) == 200         # stopping works both ways
        assert live.trader.entries_stopped() is True
        assert post("/api/stop-entries", body=b'{"on": false}', token="tok123", **page) == 200
        assert live.trader.entries_stopped() is False

    # bad input never loosens the switch: a missing/absent "on", or a "for" that is not a finite
    # number in range, is a 400 and changes nothing.
    live.trader.set_stop_entries(True)                           # stopped, open-ended
    for bad in (b'{}', b'{"on": "yes"}', b'{"on": true, "for": "abc"}',
                b'{"on": true, "for": -5}', b'{"on": true, "for": 1e999}'):
        assert post("/api/stop-entries", body=bad, token="tok123") == 400
        assert live.trader.entries_stopped() is True             # still stopped, untouched

    # a shorter duration on top of the open-ended stop keeps it stopped (never shortens)
    assert post("/api/stop-entries", body=b'{"on": true, "for": 60}', token="tok123") == 200
    assert live.trader.entries_stopped() is True
    assert live.trader.stop_entries_state()["until"] is None     # the later (open-ended) end is kept
    srv.shutdown()


def test_a_price_that_did_not_move_is_not_called_against_you():
    tr = (STATIC / "trading.js").read_text()
    body = tr[tr.index("export function driftHTML"):tr.index("export function approvalHTML")]
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    js = ("const isNum = v => typeof v === 'number' && isFinite(v);" + body.replace("export ", "") +
          "console.log(JSON.stringify([0, -0.001, 0.4, null].map(d => driftHTML({drift_pct: d, favourable: false}))))")
    zero, tiny, moved, unknown = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True,
                                                           check=True).stdout)
    assert "has not moved" in zero and "against" not in zero and zero == tiny
    assert "+0.40%" in moved and "against you" in moved and unknown == ""
