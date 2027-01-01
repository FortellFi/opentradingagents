"""Loosening is the user's step on the dashboard page: a call that carries only the page token (an
agent's script that read it from the page) may stop and tighten, never loosen.

A program running as the same user can forge the header a browser sends, so this stops an agent
doing it by habit. It is not a full barrier.
"""
import contextlib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from dashboard import cli, dashboard, deployments, secrets, state, trader
from dashboard.adapters import fake

PAGE = {"Sec-Fetch-Site": "same-origin"}
ORIGIN = {"Origin": "http://127.0.0.1"}


@pytest.fixture
def desk(monkeypatch):
    """The dashboard's own server with one connection; call(path, body, headers) -> status, reply."""
    fake.reset(balance=900.0)
    secrets.save("demo", {"api_key": "k", "secret": "s"})   # the in-memory store of the tests
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True,
                                                   "baseline_equity": 1000.0}})
    live = dashboard.Live(state.load_config())
    monkeypatch.setattr(live, "sync_active", lambda: None)
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{handler.port}{path}", json.dumps(body).encode(),
                                     method="POST", headers={"X-Opentradingagents-Token": "tok", **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    call.live = live
    yield call
    srv.shutdown()


@pytest.fixture
def row(strategy_factory):
    """A strategy on paper, and one on demo set to ``approval`` when asked."""
    s = strategy_factory(name="sample-trend")
    deployments.send_to_paper(s.name, "ZEPHUSDT")

    def live(approval=None):
        if approval:
            deployments.go_live(s.name, "ZEPHUSDT", "demo", approval=approval, tags=deployments.DASHBOARD)
        return {"strategy": s.name, "symbol": "ZEPHUSDT", "connection": "demo"}
    return live


def _approval():
    return next((d["approval"] for d in deployments.load() if d["mode"] == "live"), None)


def _cli(*argv):
    out, code = io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code or 0
    return code, out.getvalue()


# ------------------------------------------------------------------------------- the kill switch

def test_the_cli_cannot_turn_trading_back_on(monkeypatch):
    for agent in ("", "grokbot", "dashboard", "you"):
        monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", agent)
        code, out = _cli("kill")
        assert code == 0 and "Resume trading in the dashboard" in out and "unkill" not in out
        code, _ = _cli("unkill")
        assert code != 0
        assert trader.Trader(state.load_config()).kill_on()
    assert ".kill(False" not in Path(cli.__file__).read_text()


@pytest.mark.parametrize("source", ["user", "claude", "cli", "grokbot", ""])
def test_only_the_dashboard_may_turn_trading_back_on(source):
    t = trader.Trader(state.load_config())
    t.kill(True, source=source)                          # anyone may stop
    n = len(trader.journal())
    with pytest.raises(trader.TradeError, match="Resume trading in the dashboard"):
        t.kill(False, source=source)
    assert t.kill_on() and len(trader.journal()) == n    # nothing written, nothing journalled
    t.kill(False, source="dashboard")
    assert not t.kill_on()


def test_the_web_kill_switch_stops_for_anyone_and_resumes_for_the_page(desk):
    assert desk("/api/kill", {"on": True})[0] == 200
    for body in ({"on": False}, {}):
        code, j = desk("/api/kill", body)
        assert code == 403 and "Resume trading" in j["error"]
        assert desk.live.trader.kill_on()
    for page in (PAGE, ORIGIN):
        assert desk("/api/kill", {"on": True}, page)[0] == 200
        assert desk("/api/kill", {"on": False}, page)[0] == 200
        assert not desk.live.trader.kill_on()


def test_nothing_connected_is_no_obstacle_to_resuming(desk):
    state.write_json(trader.CONNECTIONS, {})
    desk("/api/kill", {"on": True})
    assert desk("/api/kill", {"on": False}, PAGE)[0] == 200
    assert not desk.live.trader.kill_on()


# ------------------------------------------------------------------------------- the hard limits

@pytest.mark.parametrize("change", [
    {"max_risk_per_trade_usd": 500}, {"max_total_loss_usd": 5000}, {"max_open_risk_usd": None},
    {"max_daily_loss_usd": 1, "max_open_positions": 99}])
def test_a_looser_limit_needs_the_page(desk, change):
    state.set_limit("max_open_risk_usd", 50.0)
    before = state.load_config()["limits"]
    code, j = desk("/api/connections/limits", {"limits": change})
    assert code == 403 and "in the dashboard" in j["error"]
    assert state.load_config()["limits"] == before           # also the tighter one beside it
    assert desk("/api/connections/limits", {"limits": change}, PAGE)[0] == 200


def test_a_tighter_limit_does_not(desk):
    code, j = desk("/api/connections/limits", {"limits": {"max_risk_per_trade_usd": 5, "max_total_loss_usd": 400}})
    assert code == 200 and j["limits"]["max_total_loss_usd"] == 400


def test_clearing_a_reached_floor_needs_the_page(desk):
    code, j = desk("/api/connections/rebaseline", {"name": "demo"})
    assert code == 403 and "Re-measure" in j["error"]
    assert state.read_json(trader.CONNECTIONS, {})["demo"]["baseline_equity"] == 1000.0
    assert desk("/api/connections/rebaseline", {"name": "demo"}, PAGE)[0] == 200
    assert state.read_json(trader.CONNECTIONS, {})["demo"]["baseline_equity"] == 900.0


def test_connecting_needs_the_page(desk, monkeypatch):
    added = []
    monkeypatch.setattr(trader.Trader, "add_connection", lambda self, n, c, s, **k: added.append(n) or {"ok": True})
    body = {"name": "two", "kind": "ccxt", "exchange": "binanceusdm", "max_total_loss_usd": 9000}
    assert desk("/api/connections/add", body)[0] == 403
    assert not added and state.load_config()["limits"]["max_total_loss_usd"] == 1000.0
    assert desk("/api/connections/add", body, PAGE)[0] == 200 and added == ["two"]


# ------------------------------------------------------------------------------- the pass rules

def test_every_shipped_rule_has_a_direction():
    assert set(state.RULE_DIRECTION) == set(state.DEFAULT_CONFIG["rules"])


@pytest.mark.parametrize("path, wrap", [("/api/rules", lambda r: {"rules": r}),
                                        ("/api/profile", lambda r: {"answers": {"rules": r}})])
def test_a_looser_pass_rule_needs_the_page(desk, path, wrap):
    state.set_rule("deflated_sharpe_min", 0.9)
    before = state.load_config()["rules"]
    for change in ({"trades_min": 20}, {"sharpe_min": 0.5}, {"max_drawdown_pct": 40}, {"profit_factor_min": 1},
                   {"deflated_sharpe_min": 0.5}, {"max_drawdown_pct": "nan"}, {"sharpe_min": 2, "trades_min": 1}):
        code, j = desk(path, wrap(change))
        assert code == 403 and "in the dashboard" in j["error"], change
        assert state.load_config()["rules"] == before, change
    assert desk(path, wrap({"trades_min": 120, "max_drawdown_pct": 10}))[0] == 200     # stricter
    assert desk(path, wrap({"trades_min": 20}), PAGE)[0] == 200
    assert state.load_config()["rules"]["trades_min"] == 20


def test_a_looser_money_answer_on_the_profile_needs_the_page(desk):
    for answers in ({"max_total_loss_usd": 5000}, {"experience": "pro", "risk_per_trade_usd": 900}):
        assert desk("/api/profile", {"answers": answers})[0] == 403
    assert "experience" not in state.profile()                 # nothing is half-written
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0
    assert desk("/api/profile", {"answers": {"experience": "pro", "max_total_loss_usd": 400}})[0] == 200
    assert desk("/api/profile", {"answers": {"max_total_loss_usd": 5000}}, PAGE)[0] == 200


# ------------------------------------------------------------------------------- what trades

@pytest.mark.parametrize("now, mode, code", [
    (None, "ask", 403), (None, "auto", 403), ("ask", "auto", 403),
    ("auto", "ask", 200), ("auto", "off", 200), ("ask", "off", 200), ("ask", "ask", 200)])
def test_only_a_mode_that_trades_more_needs_the_page(desk, row, now, mode, code):
    body = {**row(now), "mode": mode}
    status, j = desk("/api/trade-settings", body)
    assert status == code, j
    assert _approval() == (mode if code == 200 else now)
    if code == 403:
        assert "--confirm-auto" in j["error"]
        assert desk("/api/trade-settings", body, PAGE)[0] == 200 and _approval() == mode


def test_a_row_its_rule_switched_off_is_not_switched_back_on_by_a_script(desk, row):
    body = row("auto")
    assert desk("/api/trade-settings", {**body, "mode": "off"})[0] == 200
    # no connection named: the one it had is meant, and it is off now
    assert desk("/api/trade-settings", {**body, "connection": None, "mode": "ask"})[0] == 403
    assert _approval() == "off"


def test_going_live_needs_the_page_and_paper_does_not(desk, row, monkeypatch):
    went = []
    monkeypatch.setattr(dashboard.paper, "check_ready", lambda *a, **k: {"track": {}})
    monkeypatch.setattr(deployments, "go_live", lambda *a, **k: went.append(a) or {"mode": "live"})
    body = {"strategy": row()["strategy"], "symbol": "ZEPHUSDT", "venue": "demo"}
    assert desk("/api/promote", {**body, "to": "paper"})[0] == 200
    code, j = desk("/api/promote", {**body, "to": "live", "anyway": True})
    assert code == 403 and "promote" in j["error"] and not went
    assert desk("/api/promote", {**body, "to": "live"}, PAGE)[0] == 200 and len(went) == 1


def test_approving_an_order_needs_the_page_and_skipping_does_not(desk, monkeypatch):
    seen = []
    monkeypatch.setattr(trader.Trader, "decide", lambda self, i, ok: seen.append((i, ok)) or {"ok": True})
    code, j = desk("/api/approvals/decide", {"id": "a1", "approve": True})
    assert code == 403 and "Approve" in j["error"] and not seen
    assert desk("/api/approvals/decide", {"id": "a1", "approve": False})[0] == 200
    assert desk("/api/approvals/decide", {"id": "a1", "approve": True}, PAGE)[0] == 200
    assert seen == [("a1", False), ("a1", True)]


# ------------------------------------------------------------- what a tightening call does besides

def _live_row():
    return next(d for d in deployments.load() if d["mode"] == "live")


def _counted_since(seconds_ago):
    rows = deployments.load()
    start = int(time.time()) - seconds_ago
    for d in rows:
        if d["mode"] == "live":
            d["switch_off_from"] = start
    state.write_json(deployments.FILE, rows)
    return start


def test_tightening_the_switch_off_rule_from_a_script_keeps_the_losses_counted(desk, row):
    """The page's own change counts from now. As on the CLI, nobody else's does: a rule one step
    tighter would wipe a losing streak."""
    row("auto")
    assert desk("/api/connections/limits", {"limits": {"switch_off_max_losing_streak": 5}}, PAGE)[0] == 200
    start = _counted_since(100)
    assert desk("/api/connections/limits", {"limits": {"switch_off_max_losing_streak": 4}})[0] == 200
    assert _live_row()["switch_off_from"] == start
    assert desk("/api/connections/limits", {"limits": {"switch_off_max_losing_streak": 3}}, PAGE)[0] == 200
    assert _live_row()["switch_off_from"] > start


@pytest.mark.parametrize("path, body", [
    ("/api/connections/limits", {"limits": {"max_total_loss_usd": 900}}),
    ("/api/profile", {"answers": {"max_total_loss_usd": 900}})])
def test_a_lower_floor_from_a_script_does_not_clear_a_reached_one(desk, path, body):
    """An account can have a floor of its own under the shared one. Lowering the shared one to a
    number still above it read as "raised" for that account."""
    latch = {"demo": {"floor": 300.0, "at": 1}}
    state.write_json(trader.FLOOR_LATCH, latch)
    assert desk(path, body)[0] == 200
    assert state.load_config()["limits"]["max_total_loss_usd"] == 900
    assert state.read_json(trader.FLOOR_LATCH, {}) == latch
    assert desk(path, body, PAGE)[0] == 200                     # the user, on the page: as before
    assert state.read_json(trader.FLOOR_LATCH, {}) == {}


@pytest.mark.parametrize("path", ["/api/discard", "/api/deactivate"])
def test_a_script_cannot_drop_a_row_its_rule_covers(desk, row, path):
    """Dropped and made again, it would come back without the rule and without the count so far."""
    body = row("auto")
    assert desk("/api/connections/limits", {"limits": {"switch_off_max_losing_streak": 3}})[0] == 200
    code, j = desk(path, body)
    assert code == 400 and "user's decision" in j["error"] and _live_row()
    assert desk(path, body, PAGE)[0] == 200 and not deployments.load()


def test_a_script_can_still_drop_a_row_without_a_rule(desk, row):
    assert desk("/api/discard", row("auto"))[0] == 200 and not deployments.load()


def test_removing_a_connection_needs_the_page(desk):
    """It forgets a reached floor and today's loss with it."""
    state.write_json(trader.FLOOR_LATCH, {"demo": {"floor": 300.0, "at": 1}})
    code, j = desk("/api/connections/remove", {"name": "demo"})
    assert code == 403 and "Connections" in j["error"]
    assert state.read_json(trader.FLOOR_LATCH, {}) and state.read_json(trader.CONNECTIONS, {})
    assert desk("/api/connections/remove", {"name": "demo"}, PAGE)[0] == 200
    assert not state.read_json(trader.CONNECTIONS, {})


def test_what_a_script_did_is_not_recorded_as_the_user(desk, row):
    body = row("auto")
    n = len(trader.journal())
    for path, b in (("/api/connections/limits", {"limits": {"max_risk_per_trade_usd": 5}}),
                    ("/api/trade-settings", {**body, "mode": "off"}), ("/api/stop-entries", {"on": True}),
                    ("/api/kill", {"on": True}), ("/api/discard", body)):
        assert desk(path, b)[0] == 200, path
    new = trader.journal(200)[:len(trader.journal(200)) - n]
    assert len(new) >= 4 and {e["source"] for e in new} == {"script"}, new
    assert [json.loads(x) for x in (state.home() / "journal.jsonl").read_text().splitlines()][-1]["source"] == "script"
    desk("/api/kill", {"on": False}, PAGE)
    assert trader.journal()[0]["source"] == "dashboard"


# ------------------------------------------------------------------------------- a new route

#: Every POST route, and whether a call without a browser's header is refused: "page" always,
#: "looser" only when it loosens, None never (it stops, tightens, reads, or moves no real money). A
#: call without the header never acts as the user: the engine refuses it what it refuses the CLI.
ROUTES = {
    "/api/activate": None, "/api/deactivate": None, "/api/connections/add": "page",
    "/api/connections/test": None, "/api/connections/rebaseline": "page", "/api/connections/remove": "page",
    "/api/connections/limits": "looser", "/api/sources": None, "/api/filings": None, "/api/rates": None,
    "/api/screen": None,                    # reads candles for a list of markets to test
    # reads of the outside sources a user switched on: they loosen nothing
    "/api/insiders": None, "/api/positioning": None, "/api/funds": None, "/api/mood": None,
    "/api/ccxt/install": None, "/api/promote": "looser", "/api/news-check/answer": "page",
    "/api/weights": "looser",
    "/api/news-sources": "looser",
    "/api/alerts/": "page",
    # price watches: no key, no address, no trading; a program on this computer may add one, and the
    # remote link is refused at every level (remote.POST_RIGHTS). Not a loosening.
    "/api/market-alerts/": None,
    "/api/version/switch": "page", "/api/stop": None, "/api/discard": None,
    "/api/profile": "looser", "/api/rules": "looser", "/api/trade-settings": "looser",
    "/api/accounts/start": "page", "/api/accounts/keep": "page", "/api/accounts/reopen": "page",
    "/api/accounts/label": None, "/api/approvals/decide": "looser", "/api/kill": "looser",
    "/api/practice": None, "/api/lessons": None, "/api/stop-entries": "looser",
    "/api/book-check": "looser", "/api/book-record": None,

    "/api/event-pause": "looser", "/api/event-calendar/refresh": None,
    "/api/size-rule": "looser",
    "/api/test-plan/setting": "page", "/api/test-plan/answer": "page",
    "/api/auto-ideas/read": "page",
    # Auto ideas goes no further than paper. Paper by itself and a looser bar are refused inside (403)
    "/api/auto-ideas/settings": None, "/api/auto-ideas/on": None, "/api/auto-ideas/pause": None, "/api/auto-ideas/run": None, "/api/auto-ideas/first-run": None,
    # a lesson is a note, and how much to make is a number to aim at: neither changes a limit, a mode or a permission
    "/api/auto-ideas/lesson": None, "/api/goal": None,
    # a preferred model grants no right and changes no permission, so it needs no page check
    "/api/agent-models": None,
    "/api/chat/send": "page", "/api/chat/clear": "page", "/api/chat/perm": "page", "/api/chat/decide": "page",
    # the remote link's own settings, which also need the passphrase (tests/test_remote.py)
    "/api/remote/lower": None, "/api/remote/end-sessions": None, "/api/remote/raise": "page",
    "/api/remote/unlock": "page", "/api/remote/passphrase": "page", "/api/remote/clear-passphrase": "page",

    "/api/late-signal": "looser", "/api/test-plan/setting": "page", "/api/test-plan/answer": "page",
    "/api/sceptic/setting": "looser", "/api/sceptic/answer": "page",
    "/api/late-entry": None,                # repeats a test with the entry late; no run, no try, no setting
    "/api/auto-ideas/second-build": None,   # compares two builds; no verdict, paper or trade
}


def test_every_post_route_says_whether_it_needs_the_page():
    """A new route has to be added to the list above, so whether it loosens is a choice, not a miss."""
    src = Path(dashboard.__file__).read_text()
    post = src[src.index("def do_POST"):src.index("def _events")]
    parts = re.split(r'\n            (?:el)?if (?=u\.path)', post)[1:]
    found = {}
    for p in parts:
        head, _, body = p.partition(":\n")
        for route in re.findall(r'"(/api/[^"]*)"', head):
            found[route] = "_not_the_page(" in body or "browser=True" in body
    assert found == {r: bool(need) for r, need in ROUTES.items()}
    assert src.count('"Sec-Fetch-Site"') == 1                  # one shared check, no copies
