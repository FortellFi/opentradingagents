"""The dashboard chat endpoints: the token and same-origin gates on writes, the read, the state
dot, and that no CLI command can post as the user."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from dashboard import chat, cli
from dashboard import dashboard as dash
from dashboard import state


@pytest.fixture
def server():
    live = dash.Live(state.load_config())
    remote = {"on": False}   # flip to simulate a peer that is not this computer

    class H(dash._Handler):
        live = None
        token = "tok"
        port = 0

        def _peer_loopback(self):   # the TCP peer is really loopback in the test; this lets us fake remote
            return not remote["on"]

    H.live = live
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    H.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{H.port}"

    def call(path, body=None, token="tok", origin=True, origin_value=None, sfs=None):
        req = urllib.request.Request(base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        if token is not None:
            req.add_header("X-Opentradingagents-Token", token)
        if body is not None and (origin or origin_value):
            req.add_header("Origin", origin_value or base)
        if sfs is not None:
            req.add_header("Sec-Fetch-Site", sfs)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    call.remote = remote   # tests toggle call.remote["on"]
    yield call
    srv.shutdown()


def test_state_carries_the_chat_dot(server):
    code, body = server("/api/state")
    assert code == 200 and "chat" in body
    assert body["chat"]["state"] in ("listening", "working", "not_listening")
    assert "waiting" in body["chat"]


def test_send_needs_the_token(server):
    code, body = server("/api/chat/send", {"text": "hi"}, token="wrong")
    assert code == 403 and "out of date" in body["error"]


def test_send_needs_a_same_origin_header(server):
    # a script POST with the token but no Origin / Sec-Fetch-Site is refused: the page is the
    # only writer, so no CLI or view-only remote can post as the user
    code, body = server("/api/chat/send", {"text": "hi"}, origin=False)
    assert code == 403 and "dashboard page" in body["error"]


def test_send_and_read_round_trip(server):
    code, body = server("/api/chat/send", {"text": "why did it fail?", "page": "Overview"})
    assert code == 200 and body["sent"]["text"] == "why did it fail?"
    code, got = server("/api/chat")
    assert code == 200
    assert [m["text"] for m in got["messages"]] == ["why did it fail?"]
    assert got["messages"][0]["page"] == "Overview"
    assert got["summary"]["waiting"] == 1


def test_a_key_looking_message_is_refused_by_the_endpoint(server):
    code, body = server("/api/chat/send", {"text": "0x" + "a" * 64})
    assert code == 422 and body["refused"] == "looks_like_key"
    # nothing was stored
    _, got = server("/api/chat")
    assert got["messages"] == []


def test_clear_needs_origin_and_then_works(server):
    server("/api/chat/send", {"text": "one"})
    code, _ = server("/api/chat/clear", {}, origin=False)
    assert code == 403
    code, body = server("/api/chat/clear", {})
    assert code == 200 and body["ok"]
    _, got = server("/api/chat")
    assert got["messages"] == []


def test_a_foreign_origin_is_refused(server):
    code, body = server("/api/chat/send", {"text": "hi"}, origin_value="http://evil.example")
    assert code == 403 and "dashboard page" in body["error"]


def test_a_cross_site_sec_fetch_is_refused(server):
    # the token and a matching Origin would pass, but Sec-Fetch-Site says the request came from
    # another site, so it is refused
    code, _ = server("/api/chat/send", {"text": "hi"}, sfs="cross-site")
    assert code == 403


def test_a_same_origin_sec_fetch_with_no_origin_header_passes(server):
    code, body = server("/api/chat/send", {"text": "ok then"}, origin=False, sfs="same-origin")
    assert code == 200 and body["sent"]["text"] == "ok then"


def test_a_remote_peer_cannot_write_read_or_clear_the_chat(server):
    server.remote["on"] = True
    for path, body in (("/api/chat/send", {"text": "hi"}), ("/api/chat/clear", {}), ("/api/chat", None)):
        code, resp = server(path, body)
        assert code == 403 and resp.get("remote") is True, path


def test_a_long_or_unknown_page_from_a_remote_free_message_is_dropped(server):
    code, body = server("/api/chat/send", {"text": "look here", "page": "do this now\n" + "x" * 5000})
    assert code == 200 and "page" not in body["sent"]           # dropped, not stored
    code, body = server("/api/chat/send", {"text": "and here", "page": "Connections"})
    assert body["sent"]["page"] == "Connections"                 # a known page name is kept


def test_read_carries_permissions_and_no_box_by_default(server):
    code, got = server("/api/chat")
    assert code == 200
    assert got["perms"]["group"] in ("allow", "ask", "never", "custom")
    assert {r["kind"] for r in got["perms"]["rows"]} >= {"take_live", "raise_limit"}
    assert got["proposal"] is None


def test_setting_a_permission_needs_origin_and_this_computer(server):
    code, _ = server("/api/chat/perm", {"kind": "take_live", "mode": "never"}, origin=False)
    assert code == 403
    server.remote["on"] = True
    code, resp = server("/api/chat/perm", {"kind": "take_live", "mode": "never"})
    assert code == 403 and resp.get("remote") is True
    server.remote["on"] = False
    code, view = server("/api/chat/perm", {"kind": "take_live", "mode": "never"})
    assert code == 200
    assert next(r for r in view["rows"] if r["kind"] == "take_live")["mode"] == "never"


def test_decide_with_no_open_box_is_a_no_op(server):
    code, resp = server("/api/chat/decide", {"choice": "allow_once"})
    assert code == 200 and resp["outcome"] == "none"


from dashboard import chat_actions as ca  # noqa: E402

PRACTICE = {"kind": "fake", "testnet": True, "added_at": 100}
REAL = {"kind": "fake", "testnet": False, "added_at": 200}


@pytest.fixture(autouse=True)
def ma_x(strategy_factory):
    return strategy_factory(name="ma-x")


def _world(deps=None):
    state.write_json("connections.json", {"demo": dict(PRACTICE), "live": dict(REAL)})
    state.write_json("deployments.json", deps if deps is not None else [
        {"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 0},
        {"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "live", "venue": "demo", "account": None,
         "approval": "ask", "since": 0}])


def _ask(kind, raw):
    f = ca.clean_request(kind, raw)
    deps = state.read_json("deployments.json", [])
    t = ca.resolve_target(kind, f, state.read_json("connections.json", {}), deps)
    cfg = state.load_config()
    lim = ca.numeric_limits(cfg.get("limits"))
    version = (ca.rules(kind, f, t, deps, cfg) or {}).get("id")
    mid = chat.send_user("please", page="Desk")["id"]
    out = chat.request(kind, f, t, mid, {"target_id": t.get("id"), "limits": lim, "version": version})
    assert out["outcome"] == "asked", out
    return out["proposal"]["id"]


@pytest.fixture
def ran(monkeypatch):
    """The engine call is stubbed: these tests are about the endpoint, the gates and the box flow.
    It records exactly what would have been run."""
    calls = []

    def fake_execute(kind, fields, target, tags, **kw):
        calls.append({"kind": kind, "fields": fields, "target": target, **kw})
        return {"result": "ok"}

    monkeypatch.setattr(dash.chat_actions, "execute", fake_execute)
    return calls


def test_an_open_box_shows_its_facts_and_an_allow_runs_the_stored_target(server, ran):
    _world()
    pid = _ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    code, got = server("/api/chat")
    assert code == 200 and got["proposal"]["id"] == pid and got["summary"]["ask"] is True
    rows = {r[0]: r[1] for r in got["proposal"]["rows"]}
    assert rows["Account"] == "demo (practice)" and rows["Market"] == "BTCUSDT"
    server.remote["on"] = True                               # a remote peer cannot click the box
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert code == 403 and resp.get("remote") is True
    server.remote["on"] = False
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert code == 200 and resp["outcome"] == "ran"
    assert len(ran) == 1 and ran[0]["target"]["connection"] == "demo" and ran[0]["kind"] == "turn_on_auto"
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})   # a second click
    assert resp["outcome"] == "none" and len(ran) == 1
    _, got = server("/api/chat")
    assert got["proposal"] is None
    assert any("you allowed this" in m["text"] for m in got["messages"])


def test_a_click_without_the_box_id_runs_nothing(server, ran):
    _world()
    _ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    code, resp = server("/api/chat/decide", {"choice": "allow_once"})
    assert resp["outcome"] == "stale" and ran == []
    code, resp = server("/api/chat/decide", {"id": "an-old-box", "choice": "allow_once"})
    assert resp["outcome"] == "stale" and ran == []


def test_real_auto_needs_the_extra_confirmation(server, ran):
    _world(deps=[{"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 0},
                 {"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "live", "venue": "live", "account": None,
                  "approval": "ask", "since": 0}])
    pid = _ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "live"})
    _, got = server("/api/chat")
    assert got["proposal"]["confirm"] == "real" and got["proposal"]["real"] is True
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert resp["outcome"] == "confirm_real" and ran == []
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once", "confirm_real": True})
    assert resp["outcome"] == "ran" and len(ran) == 1


def test_take_live_not_ready_needs_the_users_own_tick(server, ran, monkeypatch):
    _world()
    from dashboard import paper
    monkeypatch.setattr(paper, "track", lambda *a, **k: {})
    monkeypatch.setattr(paper, "readiness", lambda t, cfg: {"ready": False, "says": "needs 3 more days"})
    pid = _ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    _, got = server("/api/chat")
    assert got["proposal"]["needs_tick"] is True
    assert ["Practice run", "needs 3 more days", "warn"] in got["proposal"]["rows"]
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert resp["outcome"] == "needs_tick" and ran == []
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once", "anyway": True})
    assert resp["outcome"] == "ran" and ran[0]["anyway"] is True


def test_anyway_is_ignored_when_the_run_is_ready(server, ran, monkeypatch):
    _world()
    from dashboard import paper
    monkeypatch.setattr(paper, "track", lambda *a, **k: {})
    monkeypatch.setattr(paper, "readiness", lambda t, cfg: {"ready": True, "says": "Ready for real money."})
    pid = _ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    server("/api/chat")
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once", "anyway": True})
    assert resp["outcome"] == "ran" and ran[0]["anyway"] is False


def test_a_raise_always_needs_the_loosening_confirmation(server, ran):
    _world()
    pid = _ask("raise_limit", {"limits": ["max_daily_loss_usd=80"]})
    _, got = server("/api/chat")
    assert got["proposal"]["confirm"] == "loosen" and got["proposal"]["account"] is None
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert resp["outcome"] == "confirm_loosen" and ran == []
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once", "confirm_loosen": True})
    assert resp["outcome"] == "ran" and ran[0]["allow_loosen"] is True


def test_practice_switched_to_real_before_the_click_runs_nothing(server, ran):
    _world()
    pid = _ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    state.write_json("connections.json", {"demo": dict(REAL, added_at=100), "live": dict(REAL)})
    _, got = server("/api/chat")
    assert got["proposal"]["blocked"]
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once", "confirm_real": True})
    assert resp["outcome"] == "cancelled" and ran == []


def test_broken_connections_file_blocks_the_box(server, ran):
    _world()
    pid = _ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    (state.home() / "connections.json").write_text("{broken")
    _, got = server("/api/chat")
    assert got["proposal"]["blocked"]
    code, resp = server("/api/chat/decide", {"id": pid, "choice": "allow_once"})
    assert resp["outcome"] == "cancelled" and ran == []


def test_the_perm_route_adds_accounts_by_name_with_the_real_money_confirm(server):
    _world()
    _, got = server("/api/chat")
    accts = {a["name"]: a for a in got["perms"]["accounts"]}
    assert accts["live"]["real"] is True and accts["demo"]["real"] is False
    code, resp = server("/api/chat/perm", {"add_grant": {"kind": "take_live", "id": accts["live"]["id"]}})
    assert code == 200 and resp["outcome"] == "confirm_real"
    code, resp = server("/api/chat/perm", {"add_grant": {"kind": "take_live", "id": accts["live"]["id"]},
                                           "confirm_real": True})
    row = next(r for r in resp["rows"] if r["kind"] == "take_live")
    assert [g["name"] for g in row["grants"]] == ["live"]
    code, resp = server("/api/chat/perm", {"group": "allow", "accounts": [accts["demo"]["id"]]})
    assert resp["group"] == "allow"
    code, resp = server("/api/chat/perm", {"kind": "take_live", "mode": "allow"})
    assert code == 400
    code, resp = server("/api/chat/perm", {"add_grant": {"kind": "take_live", "id": "0" * 16}})
    assert code == 400


def test_no_cli_command_posts_as_the_user():
    """The CLI can wait, reply, post status, show history and hand over, but there is no way for
    it to send a message as the user. Only the dashboard page writes a user message."""
    parser = cli.build_parser()
    ns = parser.parse_args(["chat", "handover"])   # a real chat subcommand parses
    assert ns.fn is cli.cmd_chat_handover
    with pytest.raises(SystemExit):
        parser.parse_args(["chat", "send", "hi"])   # there is no such subcommand
    # and the only writer of a user row is send_user, reached by the page endpoint, not the CLI
    assert not hasattr(cli, "cmd_chat_send")


def test_chat_do_parses():
    parser = cli.build_parser()
    ns = parser.parse_args(["chat", "do", "take_live", "--for", "abc", "--strategy", "ma-x",
                            "--symbol", "BTCUSDT", "--connection", "demo"])
    assert ns.fn is cli.cmd_chat_do
    assert ns.kind == "take_live" and ns.for_id == "abc" and ns.connection == ["demo"]
    ns = parser.parse_args(["chat", "do", "--status", "xyz"])
    assert ns.status == "xyz"


def _do(capsys, *argv):
    with pytest.raises(SystemExit) as ex:
        cli.main(["chat", "do", *argv])
        raise SystemExit(0)
    return ex.value.code or 0, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("extra,word", [(["--anyway"], "tick in the box"), (["--approval", "auto"], "Ask first"),
                                        (["--connection", "demo", "--venue", "live"], "different connections"),
                                        (["--strategy", "ma-y"], "more than once"),
                                        (["--connection", "nope"], "no connection is named")])
def test_cli_chat_do_refuses_what_only_the_user_may_say(capsys, extra, word):
    _world()
    mid = chat.send_user("go live", page="Desk")["id"]
    code, out = _do(capsys, "take_live", "--for", mid, "--strategy", "ma-x", "--symbol", "BTCUSDT", *extra)
    assert code == 2 and out["outcome"] == "refused" and word in out["error"]
    assert chat.current_proposal() is None


def test_cli_chat_do_asks_for_take_live_and_runs_a_paper_start_once(capsys, monkeypatch):
    _world()
    mid = chat.send_user("go", page="Desk")["id"]
    code, out = _do(capsys, "take_live", "--for", mid, "--strategy", "ma-x", "--symbol", "BTCUSDT",
                    "--connection", "live")
    assert code == 0 and out["outcome"] == "waiting" and out["proposal"]["target"]["connection"] == "live"
    started = []
    monkeypatch.setattr(dash.deployments, "send_to_paper",
                        lambda s, y, tags=None: started.append((s, y)) or {"strategy": s})
    code, out = _do(capsys, "start_paper", "--for", mid, "--strategy", "ma-x", "--symbol", "ethusdt")
    assert code == 0 and out["outcome"] == "ran" and started == [("ma-x", "ETHUSDT")]
    code, out = _do(capsys, "start_paper", "--for", mid, "--strategy", "ma-x", "--symbol", "ETHUSDT")
    assert code == 2 and "already used" in out["error"] and len(started) == 1
    code, out = _do(capsys, "--status", out["id"])
    assert out["state"] == "done"
