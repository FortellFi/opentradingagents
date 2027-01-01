"""The chat keeps to the desk's own rules: every chat write is page only, its read needs the page
token, the small chat field in the state read is cheap, and a chat action never switches trading on
past the kill switch, stopped entries, an account hold or a version lock."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from dashboard import accounts, chat, chat_actions as ca, deployments, state, trader
from dashboard import dashboard as dash

CHAT_WRITES = ("/api/chat/send", "/api/chat/clear", "/api/chat/perm", "/api/chat/decide")


@pytest.fixture
def server():
    live = dash.Live(state.load_config())

    class H(dash._Handler):
        token = "tok"
        port = 0

    H.live = live
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    H.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{H.port}"

    def call(path, body=None, token="tok", headers=None):
        req = urllib.request.Request(base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        if token is not None:
            req.add_header("X-Opentradingagents-Token", token)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    call.base = base
    yield call
    srv.shutdown()


def test_the_chat_read_needs_the_page_token(server):
    assert server("/api/chat", token=None)[0] == 403
    assert server("/api/chat", token="wrong")[0] == 403
    assert server("/api/chat")[0] == 200


@pytest.mark.parametrize("path", CHAT_WRITES)
def test_a_program_with_the_token_but_no_browser_headers_cannot_write_in_the_chat(server, path):
    code, body = server(path, {"text": "hi", "id": "x", "choice": "allow_once", "kind": "start_paper",
                               "mode": "always"})
    assert code == 403 and "dashboard page" in body["error"]
    assert chat.history()["messages"] == []


def test_a_present_but_foreign_origin_still_fails_the_chats_own_rule(server):
    # the other page only steps pass on any Origin header; the chat wants this very host
    code, body = server("/api/chat/send", {"text": "hi"}, headers={"Origin": "http://evil.example"})
    assert code == 403
    code, _ = server("/api/chat/send", {"text": "hi"}, headers={"Origin": server.base})
    assert code == 200


def test_the_state_read_carries_a_cached_chat_dot(server, monkeypatch):
    calls = []
    real = chat.dot
    monkeypatch.setattr(chat, "dot", lambda *a, **k: calls.append(1) or real(*a, **k))
    dash._chat_dot_cache[:] = [None, None, None]
    first = dash._chat_dot()
    for _ in range(5):
        assert dash._chat_dot() == first
    assert len(calls) == 1   # unchanged files within the same couple of seconds: read once
    chat.send_user("a new message")
    assert dash._chat_dot()["waiting"] == 1 and len(calls) == 2   # a changed file is read again


def test_a_broken_chat_never_fails_the_state_read(monkeypatch):
    dash._chat_dot_cache[:] = [None, None, None]

    def boom(*a, **k):
        raise RuntimeError("broken")

    monkeypatch.setattr(chat, "dot", boom)
    assert dash._chat_dot() is None


# ---------------------------------------------------------------- holds, kill switch, locks

FIELDS = {"strategy": "ma-x", "symbol": "BTCUSDT"}
TARGET = {"connection": "live", "real": True}


@pytest.fixture
def no_engine(monkeypatch):
    """Record whether the engine was reached at all."""
    reached = []
    monkeypatch.setattr(dash, "set_trade_settings", lambda *a, **k: reached.append("settings") or {})
    monkeypatch.setattr(deployments, "go_live", lambda *a, **k: reached.append("go_live") or {})
    from dashboard import paper
    monkeypatch.setattr(paper, "check_ready", lambda *a, **k: {"ready": True, "track": {"fingerprint": "f"}})
    monkeypatch.setattr(accounts, "entry_block", lambda c, *a, **k: None)
    return reached


@pytest.mark.parametrize("kind", ["turn_on_ask", "turn_on_auto", "take_live"])
def test_the_kill_switch_refuses_switching_trading_on_from_the_chat(no_engine, kind):
    state.write_json("kill.json", {"on": True})
    with pytest.raises(ca.Refused, match="Stop all trading is on"):
        ca.execute(kind, FIELDS, TARGET, {"source": "x"})
    assert no_engine == []


@pytest.mark.parametrize("kind", ["turn_on_ask", "turn_on_auto", "take_live"])
def test_stopped_entries_refuse_switching_trading_on_from_the_chat(no_engine, kind):
    state.write_json(trader.STOP_ENTRIES, {"on": True})
    with pytest.raises(ca.Refused, match="new trades are stopped"):
        ca.execute(kind, FIELDS, TARGET, {"source": "x"})
    assert no_engine == []


@pytest.mark.parametrize("kind", ["turn_on_ask", "turn_on_auto", "take_live"])
def test_an_account_hold_refuses_switching_trading_on_from_the_chat(no_engine, monkeypatch, kind):
    monkeypatch.setattr(accounts, "entry_block", lambda c, *a, **k: "Account 1 on live has ended")
    with pytest.raises(ca.Refused, match="has ended"):
        ca.execute(kind, FIELDS, TARGET, {"source": "x"})
    assert no_engine == []


def test_an_unreadable_trading_state_refuses(no_engine, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk")

    monkeypatch.setattr(accounts, "entry_block", boom)
    with pytest.raises(ca.Refused, match="could not be read"):
        ca.execute("turn_on_ask", FIELDS, TARGET, {"source": "x"})
    assert no_engine == []


def test_switching_trading_off_is_never_blocked_by_a_hold_or_the_kill_switch(no_engine, monkeypatch):
    state.write_json("kill.json", {"on": True})
    monkeypatch.setattr(accounts, "entry_block", lambda c, *a, **k: "held")
    ca.execute("trading_off", FIELDS, TARGET, {"source": "x"}, approved={"run": "r"})
    assert no_engine == ["settings"]


def test_take_live_passes_the_checked_version_to_the_lock(monkeypatch):
    from dashboard import paper
    seen = {}
    monkeypatch.setattr(accounts, "entry_block", lambda c, *a, **k: None)
    monkeypatch.setattr(paper, "check_ready",
                        lambda *a, **k: seen.update(venue=k.get("venue")) or {"track": {"fingerprint": "v7"}})
    monkeypatch.setattr(deployments, "go_live", lambda *a, **k: seen.update(checked=k.get("checked")) or {})
    ca.execute("take_live", FIELDS, TARGET, {"source": "x"}, approved={"run": "r", "version": "v7"})
    assert seen == {"venue": "live", "checked": "v7"}


def test_the_sceptic_check_holds_a_start_from_the_chat_too(strategy_factory):
    from dashboard import sceptic
    s = strategy_factory(name="sample-trend")
    sceptic.set_rule({"mode": "required", "before": ["paper", "live"]}, source="dashboard", page=True)
    f = {"strategy": s.name, "symbol": s.markets[0]}
    shown = {**ca.bound_to("start_paper", f, {}, deployments.load(), state.load_config()), "run": "r"}
    with pytest.raises(sceptic.Hold):
        ca.execute("start_paper", f, {}, {"source": "dashboard"}, approved=shown)
    assert deployments.load() == []
