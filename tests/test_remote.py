"""Remote access, tested over real HTTP against the remote listener on a random port.

The remote listener can place orders and store keys once signed in, so every rule here is a
request a stranger could send through a tunnel: no session, a spoofed Host, a forged cookie,
a smuggled body, a route nobody classified."""
import ast
import http.client
import inspect
import json
import os
import socket
import stat
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from dashboard import dashboard as dash
from dashboard import remote, state, trader

PUBLIC = "box.example.test"


# ------------------------------------------------------------------ helpers

def _is_upath(node) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "path"
            and isinstance(node.value, ast.Name) and node.value.id == "u")


def handler_routes(fn):
    """Every path the dashboard's own handler answers, read from its source, so a route added
    later shows up here without anyone remembering to list it."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and _is_upath(node.left):
            for c in node.comparators:
                if isinstance(c, ast.Constant) and isinstance(c.value, str):
                    out.add(c.value)
                elif isinstance(c, (ast.Tuple, ast.List, ast.Set)):
                    out |= {e.value for e in c.elts if isinstance(e, ast.Constant)}
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "startswith" and _is_upath(node.func.value)):
            out.add(node.args[0].value)
    return out


GET_ROUTES = handler_routes(dash._Handler.do_GET)
POST_ROUTES = handler_routes(dash._Handler.do_POST)


def _concrete(path):
    return "/static/app.js" if path == "/static/" else path


class Res:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        return json.loads(self.body or b"{}")

    def header(self, name):
        return [v for k, v in self.headers if k.lower() == name.lower()]


def call(port, method, path, body=None, headers=None, host=None):
    h = {"Host": host if host is not None else f"127.0.0.1:{port}"}
    h.update(headers or {})
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return Res(r.status, r.getheaders(), r.read())
    except (http.client.RemoteDisconnected, ConnectionResetError):
        return Res(0, [], b"")
    finally:
        c.close()


def raw(port, data: bytes, wait=3.0) -> bytes:
    s = socket.create_connection(("127.0.0.1", port), timeout=wait)
    try:
        s.sendall(data)
        out = b""
        while True:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                break
            except ConnectionResetError:   # closed on us: that is the answer
                break
            if not chunk:
                break
            out += chunk
        return out
    finally:
        s.close()


def login(port, code=None, host=None, headers=None):
    code = code if code is not None else remote.code_info()["code"]
    return call(port, "POST", "/login", body=f"code={code}".encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}, host=host)


def cookie_of(res) -> str:
    for v in res.header("Set-Cookie"):
        if v.startswith(remote.COOKIE + "="):
            return v.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError("no session cookie set")


class Session:
    def __init__(self, port, cookie):
        self.port, self.cookie = port, cookie

    def get(self, path, **kw):
        return call(self.port, "GET", path, headers={"Cookie": f"{remote.COOKIE}={self.cookie}"}, **kw)

    def post(self, path, body=None, token=True, **kw):
        h = {"Cookie": f"{remote.COOKIE}={self.cookie}"}
        if token:
            h["X-Opentradingagents-Token"] = remote.page_token()
        return call(self.port, "POST", path, body=body if body is not None else {}, headers=h, **kw)


@pytest.fixture
def runner():
    live = dash.Live(state.load_config())
    live.install_ccxt = lambda: None   # never run a real install from a test
    r = remote.Runner(live, dash._Handler, 0, public_host=PUBLIC, tunnel=False)
    r.start()
    yield r
    r.stop()


@pytest.fixture
def signed_in(runner):
    res = login(runner.port)
    assert res.status == 303, res.body
    return Session(runner.port, cookie_of(res))


def set_level(lvl):
    if lvl == "view":
        remote.set_rights("view")
    elif lvl == "full":
        remote.set_rights("full", False, confirm_full=True)
    else:
        remote.set_rights("full", True, confirm_full=True, confirm_keys=True)


def refused(res) -> bool:
    return res.status == 403 and res.json().get("remote_refused") is True


# ------------------------------------------------------------------ off by default

def test_off_by_default_and_the_defaults_are_the_strictest():
    s = remote.settings()
    assert s == {"access": "view", "allow_keys": False, "port": 8766, "public_host": None}
    from dashboard import cli
    a = cli.build_parser().parse_args(["dashboard"])
    assert a.remote is False and a.port == 8765


def test_unexpected_values_in_the_config_read_as_the_strictest():
    state.set_config_path("remote.access", "admin")
    state.set_config_path("remote.allow_keys", "yes")
    assert remote.settings()["access"] == "read" and remote.settings()["allow_keys"] is False
    state.set_config_path("remote.access", "view")
    state.set_config_path("remote.allow_keys", True)    # keys without full is never on
    assert remote.settings()["allow_keys"] is False


# ------------------------------------------------------------------ nothing before the code

def test_every_route_without_a_session_is_the_code_page_or_401(runner):
    p = runner.port
    for path in sorted(GET_ROUTES) + ["/api/not-a-route", "/static/state.js", "/favicon.ico"]:
        res = call(p, "GET", _concrete(path))
        if path == "/":
            assert res.status == 200 and b"Enter your access code" in res.body
        else:
            assert res.status == 401 and res.json() == {"error": "sign in first"}, path
    for path in sorted(POST_ROUTES) + ["/logout", "/api/not-a-route"]:
        res = call(p, "POST", path, body={"on": True},
                   headers={"X-Opentradingagents-Token": remote.page_token()})
        assert res.status == 401, path


def test_the_code_page_carries_nothing_of_the_dashboard(runner):
    res = call(runner.port, "GET", "/")
    body = res.body.decode()
    assert "opentradingagents-token" not in body and "/static/" not in body and "<script" not in body
    assert remote.page_token() not in body and dash._page_token() not in body
    csp = res.header("Content-Security-Policy")[0]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert res.header("X-Frame-Options") == ["DENY"]


def test_a_host_spoofed_to_loopback_still_needs_a_code(runner):
    """A tunnel delivers from 127.0.0.1 and may rewrite Host: looking local opens nothing."""
    p = runner.port
    for host in (f"127.0.0.1:{p}", f"localhost:{p}", f"[::1]:{p}", PUBLIC):
        assert call(p, "GET", "/api/state", host=host).status == 401
        r = call(p, "GET", "/", host=host)
        assert r.status == 200 and b"opentradingagents-token" not in r.body
        assert call(p, "POST", "/api/kill", body={"on": False}, host=host,
                    headers={"X-Forwarded-For": "127.0.0.1"}).status == 401


def test_only_the_named_public_host_and_loopback_are_answered(runner):
    p = runner.port
    for host in ("evil.example.com", f"evil.example.com:{p}", "127.0.0.1:8765", f"{PUBLIC}.evil.com",
                 f"127.0.0.1:{p}@evil", ""):
        assert call(p, "GET", "/", host=host).status in (400, 403), host
    # two Host headers: refused, whichever one a proxy would read
    out = raw(p, f"GET / HTTP/1.1\r\nHost: {PUBLIC}\r\nHost: evil.example.com\r\n\r\n".encode())
    assert out.startswith(b"HTTP/1.1 403")


def test_the_local_listener_is_not_changed(api):
    """The 8765 handler still has no code, no cookie and its own token."""
    assert api("/api/state")[0] == 200
    assert not hasattr(dash._Handler, "_session")


# ------------------------------------------------------------------ the code

def test_code_windows_current_and_previous_only(monkeypatch):
    secret = b"k" * 32
    monkeypatch.setattr(remote, "_secret", lambda name: secret)
    t = 1_000_000 * remote.WINDOW_SECONDS + 5
    w = int(t // remote.WINDOW_SECONDS)
    cur, prev, old, nxt = (remote.code_for(x, secret) for x in (w, w - 1, w - 2, w + 1))
    assert len(cur) == 8 and cur.isdigit()
    assert remote.check_code(cur, t) and remote.check_code(prev, t)
    assert not remote.check_code(old, t) and not remote.check_code(nxt, t)
    assert remote.check_code(cur[:4] + " " + cur[4:], t)       # spaces are forgiven
    for bad in ("", cur[:7], cur + "0", "abcdefgh", cur[:7] + "x"):
        assert not remote.check_code(bad, t)
    info = remote.code_info(t)
    assert info["changes_in_seconds"] == remote.WINDOW_SECONDS - 5
    assert info["works_until"] == remote._iso((w + 2) * remote.WINDOW_SECONDS)


def test_both_windows_are_compared_every_time(monkeypatch):
    seen = []
    real = remote.hmac.compare_digest
    monkeypatch.setattr(remote.hmac, "compare_digest", lambda a, b: seen.append(1) or real(a, b))
    remote.check_code(remote.code_info()["code"])
    assert len(seen) == 2


def test_secrets_are_owner_only_files():
    remote.code_info()
    remote.new_session()
    d = state.home() / "remote"
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
    for name in ("code-secret", "cookie-key", "sessions.json"):
        assert stat.S_IMODE((d / name).stat().st_mode) == 0o600, name


# ------------------------------------------------------------------ signing in

def test_a_wrong_code_is_refused_and_the_right_one_signs_in(runner):
    p = runner.port
    good = remote.code_info()["code"]
    bad = str((int(good) + 1) % 10 ** 8).zfill(8)
    r = login(p, bad)
    assert r.status == 401 and b"That code did not work" in r.body and not r.header("Set-Cookie")
    r = login(p)
    assert r.status == 303 and r.header("Location") == ["/"]
    attrs = [a.strip() for a in r.header("Set-Cookie")[0].split(";")]
    assert attrs[0].startswith("__Host-ota_session=")
    assert {"Path=/", "HttpOnly", "Secure", "SameSite=Strict", f"Max-Age={12 * 3600}"} <= set(attrs)
    assert not any(a.lower().startswith("domain") for a in attrs)
    s = Session(p, cookie_of(r))
    page = s.get("/")
    assert page.status == 200 and b"opentradingagents-remote" in page.body
    assert remote.page_token().encode() in page.body
    assert dash._page_token().encode() not in page.body      # never the local page's token
    st = s.get("/api/state").json()
    assert st["remote"]["says"] == "Remote: view and stop"


def test_the_login_checks_origin_where_a_browser_sends_one(runner):
    p = runner.port
    assert login(p, headers={"Origin": "https://evil.example.com"}).status == 403
    assert login(p, headers={"Origin": "null"}).status == 403
    assert login(p, headers={"Sec-Fetch-Site": "cross-site"}).status == 403
    assert login(p, headers={"Origin": f"https://{PUBLIC}"}, host=PUBLIC).status == 303
    assert login(p, headers={"Origin": f"http://127.0.0.1:{p}"}).status == 303


def test_a_link_opened_from_another_app_reloads_once_to_send_the_cookie(signed_in):
    r = call(signed_in.port, "GET", "/", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status == 200 and b'http-equiv="refresh"' in r.body and b"token" not in r.body


def test_logout_and_ending_every_session(runner):
    p = runner.port
    a, b = (Session(p, cookie_of(login(p))) for _ in range(2))
    assert a.post("/logout", token=False).status == 403          # the page token is needed
    r = a.post("/logout")
    assert r.status == 200 and "Max-Age=0" in r.header("Set-Cookie")[0]
    assert a.get("/api/state").status == 401 and b.get("/api/state").status == 200
    assert remote.end_all_sessions() == 1
    assert b.get("/api/state").status == 401


# ------------------------------------------------------------------ cookies

def test_forged_expired_and_tampered_cookies_are_refused(signed_in):
    p, good = signed_in.port, signed_in.cookie
    assert Session(p, good).get("/api/state").status == 200
    _, exp, nonce, sig = good.split(".")
    now = int(time.time())
    past = now - 10
    far = now + 30 * 24 * 3600
    other_key = __import__("hmac").new(b"x" * 32, f"v1.{exp}.{nonce}".encode(), "sha256").hexdigest()
    bad = [
        "", "v1", good + "0", good[:-1] + ("0" if good[-1] != "0" else "1"),
        f"v1.{int(exp) + 3600}.{nonce}.{sig}",                       # longer life, same signature
        f"v1.{past}.{nonce}.{remote._sign(past, nonce)}",            # expired, correctly signed
        f"v1.{far}.{nonce}.{remote._sign(far, nonce)}",              # far future, correctly signed
        f"v1.{exp}.{'A' * 24}.{remote._sign(int(exp), 'A' * 24)}",   # signed, never issued
        f"v1.{exp}.{nonce}.{other_key}",                             # another key
        f"v2.{exp}.{nonce}.{sig}",
    ]
    for c in bad:
        assert Session(p, c).get("/api/state").status == 401, c
        assert Session(p, c).post("/api/kill", {"on": True}).status == 401, c


# ------------------------------------------------------------------ rights

def test_every_route_is_classified():
    """A route the dashboard answers and nobody classified would be refused on the remote
    link at every level. This fails until it is given a right on purpose."""
    missing_post = sorted(POST_ROUTES - set(remote.POST_RIGHTS))
    missing_get = sorted(GET_ROUTES - set(remote.GET_RIGHTS))
    assert not missing_post, f"classify these POST routes in remote.POST_RIGHTS: {missing_post}"
    assert not missing_get, f"classify these GET routes in remote.GET_RIGHTS: {missing_get}"
    assert not set(remote.POST_RIGHTS) - POST_ROUTES, "a classified POST route no longer exists"
    assert set(remote.POST_RIGHTS.values()) <= {"stop", "full", "keys", "never"}
    # everything that accepts or stores a credential needs keys
    src = inspect.getsource(dash._Handler.do_POST)
    assert "secret = {" in src and remote.POST_RIGHTS["/api/connections/add"] == "keys"


EXPECT = {   # level -> routes that must get through; everything else must be refused
    "view": {"/api/kill"},
    "full": {r for r, v in remote.POST_RIGHTS.items() if v in ("stop", "full")},
    "keys": {r for r, v in remote.POST_RIGHTS.items() if v in ("stop", "full", "keys")},
}


@pytest.mark.parametrize("lvl", ["view", "full", "keys"])
def test_the_whole_post_route_list_at_each_level(signed_in, lvl):
    set_level(lvl)
    for path in sorted(POST_ROUTES) + ["/api/brand-new-route"]:
        body = {"on": True, "name": "nope", "strategy": "nope", "symbol": "X", "id": "nope"}
        res = signed_in.post(path, body)
        if path in EXPECT[lvl]:
            assert not refused(res), (lvl, path, res.body)
        else:
            assert refused(res), (lvl, path, res.status, res.body)
            assert res.json()["error"].endswith(".")


def test_view_may_only_switch_the_kill_switch_on(signed_in):
    kill = state.home() / "kill.json"
    for body in ({"on": False}, {}, {"on": "true"}, {"on": 1}, {"on": None}):
        r = signed_in.post("/api/kill", body)
        assert refused(r) and "not resume" in r.json()["error"], body
        assert not kill.exists()
    # a body that says on twice is read the same way by the check and by the handler
    r = signed_in.post("/api/kill", b'{"on": true, "on": false}')
    assert refused(r)
    r = signed_in.post("/api/kill", {"on": True})
    assert r.status == 200 and json.loads(kill.read_text())["on"] is True


def test_full_without_keys_refuses_every_credential_route(signed_in):
    set_level("full")
    r = signed_in.post("/api/connections/add", {"name": "x", "exchange": "binance", "api_key": "AKAK", "secret": "SSSS"})
    assert refused(r) and "keys" in r.json()["error"]
    assert refused(signed_in.post("/api/ccxt/install"))
    assert not (state.home() / "connections.json").exists()


def test_tightening_applies_at_once_to_open_sessions(signed_in):
    set_level("keys")
    add = {"name": "", "exchange": "binance", "api_key": "AKAK", "secret": "SSSS"}
    assert not refused(signed_in.post("/api/connections/add", add))
    remote.set_rights(allow_keys=False)
    assert refused(signed_in.post("/api/connections/add", add))
    assert not refused(signed_in.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    remote.set_rights("view")
    assert refused(signed_in.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    assert signed_in.get("/api/state").json()["remote"]["access"] == "view"
    assert remote.settings()["allow_keys"] is False       # view also switched keys off


def test_get_routes_change_nothing_and_leak_no_secret(signed_in, no_keychain):
    """Every GET a view session may make, with a stored key in place: none changes a file
    in the app home, and no answer contains the key."""
    from dashboard import secrets as sec
    state.write_json("connections.json", {"c1": {"kind": "ccxt", "exchange": "binance", "testnet": True,
                                                 "leverage": 1, "added_at": 1}})
    sec.save("c1", {"api_key": "KEYKEYKEY123", "secret": "SECRETSECRET456"})

    def snapshot():
        out = {}
        for f in state.home().rglob("*"):
            if f.is_file() and "remote" not in f.parts and "cache" not in str(f):
                out[str(f)] = f.read_bytes()
        return out

    before = snapshot()
    queries = {"/api/library/item": "?slug=x", "/api/paper/detail": "?strategy=x&symbol=X",
               "/api/strategy": "?name=x", "/api/connections/setup": "?name=c1",
               "/api/library/image": "?slug=x"}
    for path in sorted(GET_ROUTES):
        if path == "/api/library/image":
            continue   # fetches a picture from the web on first view; covered by its own tests
        r = signed_in.get(_concrete(path) + queries.get(path, ""))
        assert b"KEYKEYKEY123" not in r.body and b"SECRETSECRET456" not in r.body, path
        if path == "/api/events":
            assert refused(r)
    after = snapshot()
    changed = [k for k in after if before.get(k) != after[k] and not k.endswith(".lock")]
    assert not changed, changed


# ------------------------------------------------------------------ lockout

def test_five_wrong_codes_lock_code_entry_for_everyone_and_survive_a_restart(runner):
    p = runner.port
    keep = Session(p, cookie_of(login(p)))
    good = remote.code_info()["code"]
    bad = str((int(good) + 7) % 10 ** 8).zfill(8)
    for i in range(4):
        r = login(p, bad, headers={"X-Forwarded-For": f"10.0.0.{i}"})
        assert r.status == 401 and f"{4 - i} more" in r.body.decode()
    assert login(p, bad).status == 429
    r = login(p)                        # even the right code, while paused
    assert r.status == 429 and not r.header("Set-Cookie") and b"paused" in r.body
    assert keep.get("/api/state").status == 200      # an open session keeps working
    # a restart keeps the pause: a new listener on the same home
    runner.stop()
    live = dash.Live(state.load_config())
    r2 = remote.Runner(live, dash._Handler, 0, public_host=PUBLIC, tunnel=False)
    r2.start()
    try:
        assert login(r2.port).status == 429
        assert remote.status()["code_entry_paused_until"]
        d = json.loads((state.home() / "remote" / "lockout.json").read_text())
        d["locked_until"] = time.time() - 1          # fifteen minutes later
        (state.home() / "remote" / "lockout.json").write_text(json.dumps(d))
        assert login(r2.port).status == 303
    finally:
        r2.stop()


def test_an_unreadable_lockout_file_reads_as_locked(runner):
    (state.home() / "remote").mkdir(exist_ok=True)
    (state.home() / "remote" / "lockout.json").write_text("{not json")
    assert login(runner.port).status == 429


def test_parallel_guesses_cannot_pass_the_count(runner):
    import threading
    p = runner.port
    good = remote.code_info()["code"]
    bad = str((int(good) + 3) % 10 ** 8).zfill(8)
    codes = []
    ts = [threading.Thread(target=lambda: codes.append(login(p, bad).status)) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    # four guesses are checked, then everyone is paused; a connection the OS turned away (0)
    # was never a guess at all
    assert codes.count(401) == 4 and codes.count(429) >= 1
    assert set(codes) <= {401, 429, 0}


# ------------------------------------------------------------------ framing and size

def test_request_smuggling_basics(runner, signed_in):
    p = runner.port
    h = f"Host: 127.0.0.1:{p}\r\n"
    for req in (
        f"POST /login HTTP/1.1\r\n{h}Content-Length: 4\r\nContent-Length: 30\r\n\r\ncode",
        f"POST /login HTTP/1.1\r\n{h}Content-Length: abc\r\n\r\n",
        f"POST /login HTTP/1.1\r\n{h}Content-Length: -1\r\n\r\n",
        f"POST /login HTTP/1.1\r\n{h}Transfer-Encoding: chunked\r\n\r\n4\r\ncode\r\n0\r\n\r\n",
        f"GET /api/state HTTP/1.1\r\n{h}Content-Length: 40\r\n\r\nGET /api/state HTTP/1.1\r\n{h}\r\n",
    ):
        out = raw(p, req.encode())
        assert out.startswith(b"HTTP/1.1 400"), (req, out[:60])
        assert out.count(b"HTTP/1.1 ") == 1, "a second request was read from the body"
    # too large without a session: refused before it is read
    out = raw(p, f"POST /login HTTP/1.1\r\n{h}Content-Length: 100000\r\n\r\n".encode() + b"c" * 1000)
    assert out.startswith(b"HTTP/1.1 413")
    # too large with a session
    big = b'{"x": "' + b"a" * (remote.BODY_MAX + 10) + b'"}'
    r = signed_in.post("/api/rules", big)
    assert r.status in (0, 413)


def test_a_silent_connection_is_closed(runner):
    runner.handler.timeout = 1
    s = socket.create_connection(("127.0.0.1", runner.port), timeout=5)
    try:
        s.sendall(b"GET / HTTP/1.1\r\n")    # and then nothing
        t = time.time()
        assert s.recv(100) == b"" and time.time() - t < 4
    finally:
        s.close()


def test_connections_are_capped(monkeypatch):
    monkeypatch.setattr(remote, "MAX_CONNECTIONS", 2)
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, tunnel=False)
    r.handler.timeout = 3
    r.start()
    held = [socket.create_connection(("127.0.0.1", r.port)) for _ in range(2)]
    try:
        time.sleep(0.2)
        assert raw(r.port, f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{r.port}\r\n\r\n".encode(), 2) == b""
    finally:
        [s.close() for s in held]
        r.stop()


# ------------------------------------------------------------------ never in logs

def test_the_code_is_never_in_output_files_or_the_journal(runner, capfd):
    p = runner.port
    info = remote.code_info()
    code = info["code"]
    s = Session(p, cookie_of(login(p)))
    login(p, "00000000")
    s.post("/api/kill", {"on": True})
    s.post("/api/rules", {"rules": {}})
    status_text = (state.home() / "remote" / "status.json").read_text()
    assert code not in status_text and "code" not in json.loads(status_text)
    for f in state.home().rglob("*"):
        if f.is_file() and f.name != "code-secret":
            assert code.encode() not in f.read_bytes(), f
    captured = capfd.readouterr()
    assert code not in captured.out and code not in captured.err


def test_the_start_line_has_the_link_and_never_the_code(no_keychain):
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, public_host=PUBLIC, tunnel=False)
    try:
        line = r.start()
    finally:
        r.stop()
    assert line["link"] == f"https://{PUBLIC}" and line["get_code"] == "opentradingagents access-code"
    assert remote.code_info()["code"] not in json.dumps(line)
    # what the link may do can change while it runs, so a line kept in a log must not state it
    assert not {"says", "access", "allow_keys"} & set(line)
    assert line["get_rights"] == "opentradingagents remote"


def test_cloudflared_is_found_off_path_and_a_named_one_is_never_swapped(tmp_path, monkeypatch):
    def program(folder):
        folder.mkdir()
        exe = folder / "cloudflared"
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
        return exe

    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setattr(remote, "INSTALL_DIRS", (str(tmp_path / "usual"),))
    assert remote.find_cloudflared() is None
    usual, own = program(tmp_path / "usual"), program(tmp_path / "own")
    assert remote.find_cloudflared() == str(usual)
    assert remote.find_cloudflared(str(own)) == str(own)
    own.chmod(0o644)
    for bad in (own, tmp_path, tmp_path / "gone"):
        with pytest.raises(remote.RemoteError):
            remote.find_cloudflared(str(bad))
    path = program(tmp_path / "onpath")
    monkeypatch.setenv("PATH", str(path.parent))
    assert remote.find_cloudflared() == str(path)


# ------------------------------------------------------------------ the CLI

def run_cli(capsys, *argv):
    from dashboard import cli
    code = 0
    try:
        cli.main(list(argv))
    except SystemExit as e:
        code = e.code
    return code, json.loads(capsys.readouterr().out)


def test_loosening_needs_its_confirm_flag_and_tightening_never(capsys):
    code, out = run_cli(capsys, "remote", "--access", "full")
    assert code == 2 and "--confirm-full" in out["error"] and remote.settings()["access"] == "view"
    code, out = run_cli(capsys, "remote", "--keys", "on")
    assert code == 2 and "full control first" in out["error"]
    code, out = run_cli(capsys, "remote", "--access", "full", "--confirm-full")
    assert code == 0 and out["access"] == "full"
    code, out = run_cli(capsys, "remote", "--keys", "on")
    assert code == 2 and "--confirm-keys" in out["error"] and remote.settings()["allow_keys"] is False
    code, out = run_cli(capsys, "remote", "--keys", "on", "--confirm-keys")
    assert code == 0 and out["allow_keys"] is True and out["says"] == "Remote: full control and keys"
    code, out = run_cli(capsys, "remote", "--keys", "off")
    assert code == 0 and out["allow_keys"] is False
    code, out = run_cli(capsys, "remote", "--access", "view")
    assert code == 0 and out["access"] == "view"
    # back to full: keys stay off until asked again
    run_cli(capsys, "remote", "--access", "full", "--confirm-full")
    assert remote.settings()["allow_keys"] is False


def test_access_code_prints_code_change_time_and_end(capsys):
    code, out = run_cli(capsys, "access-code")
    assert code == 0 and len(out["code"]) == 8 and out["code"].isdigit()
    assert out["changes_at"].endswith("Z") and out["works_until"] > out["changes_at"]
    assert "not running" in out["note"]


def test_end_sessions_from_the_cli(capsys):
    remote.new_session()
    code, out = run_cli(capsys, "remote", "--end-sessions")
    assert code == 0 and out["ended_sessions"] == 1 and remote.open_sessions() == 0


def test_the_remote_port_must_differ(capsys):
    code, out = run_cli(capsys, "dashboard", "--remote", "--port", "8861", "--remote-port", "8861")
    assert code == 2 and "--remote-port" in out["error"]


# ------------------------------------------------------------------ the tunnel (a fake cloudflared)

FAKE = """#!{py}
import os, sys, time
open(os.environ["FAKE_CF_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
mode = os.environ.get("FAKE_CF_MODE", "ok")
url = "https://quiet-river-1234.trycloudflare.com"
sys.stderr.write("INF Requesting new quick Tunnel on trycloudflare.com...\\n")
sys.stderr.write("INF |  " + url + "  |\\n"); sys.stderr.flush()
if mode == "ok" or (mode == "quicfail" and "--protocol" in sys.argv):
    sys.stderr.write("INF Registered tunnel connection connIndex=0\\n")
else:
    sys.stderr.write("ERR Failed to dial a quic connection error=timeout\\n")
sys.stderr.flush()
while True:
    time.sleep(1)
"""


@pytest.fixture
def fake_cloudflared(tmp_path, monkeypatch):
    d = tmp_path / "bin"
    d.mkdir()
    exe = d / "cloudflared"
    exe.write_text(FAKE.format(py=sys.executable))
    exe.chmod(0o755)
    log = tmp_path / "cf.log"
    monkeypatch.setenv("FAKE_CF_LOG", str(log))
    monkeypatch.setenv("PATH", str(d))
    return exe, log


def test_the_tunnel_falls_back_to_http2_and_stops_on_exit(fake_cloudflared, monkeypatch):
    exe, log = fake_cloudflared
    monkeypatch.setenv("FAKE_CF_MODE", "quicfail")
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, tunnel=True)
    r.tunnel_wait = 2.0
    out = r.start()
    try:
        assert out["link"] == "https://quiet-river-1234.trycloudflare.com"
        assert out["tunnel"] == "cloudflared" and out["tunnel_protocol"] == "http2"
        runs = log.read_text().splitlines()
        assert len(runs) == 2 and "--protocol" not in runs[0] and "--protocol http2" in runs[1]
        assert all("--no-autoupdate" in x and f"--url http://127.0.0.1:{r.port}" in x for x in runs)
        assert r.handler.public_host == "quiet-river-1234.trycloudflare.com"
        assert call(r.port, "GET", "/", host="quiet-river-1234.trycloudflare.com").status == 200
        proc = r.tunnel.proc
        assert proc.poll() is None
    finally:
        r.stop()
    assert proc.poll() is not None
    assert not (state.home() / "remote" / "status.json").exists()


def test_only_a_tunnel_we_started_is_ever_stopped(fake_cloudflared, monkeypatch):
    exe, _ = fake_cloudflared
    other = subprocess.Popen([str(exe)], stderr=subprocess.DEVNULL)   # someone else's
    try:
        t = remote.Tunnel(1, exe=str(exe), wait=2.0)
        assert t.start()
        t.stop()
        t.stop()   # twice is harmless
        assert other.poll() is None
    finally:
        other.kill()
        other.wait()


def test_without_cloudflared_one_plain_sentence_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, tunnel=True)
    try:
        out = r.start()
    finally:
        r.stop()
    assert out["tunnel"] == "none" and out["link"] is None
    note = out["note"]
    assert note.count(". ") == 0 and "--public-host" in note and "Tailscale" in note
    assert r.listener in note


def test_no_test_can_start_a_real_tunnel():
    with pytest.raises(AssertionError, match="real"):
        remote.Tunnel(1, exe="/bin/sh", wait=0.1).start()


def test_public_host_is_cleaned_and_checked():
    assert remote.clean_public_host("https://Box.Example.TS.net/") == "box.example.ts.net"
    for bad in ("box/evil", "a b", "box?x=1"):
        with pytest.raises(remote.RemoteError):
            remote.clean_public_host(bad)


# ------------------------------------------------------------------ the page

def test_remote_pages_poll_with_a_steady_status_and_say_their_mode():
    static = dash.STATIC
    live = (static / "live.js").read_text()
    assert "if (S.remote) return poll();" in live and "_misses >= 3" in live
    assert 'location.replace("/")' in live           # a session that ended goes to the code page
    feed = (static / "feed.js").read_text()
    assert "export function paintRemote()" in feed and "paintRemote();" in feed
    page = dash.HTML.read_text()
    assert 'id="remote" hidden' in page and 'data-remote="logout"' in page
    trading = (static / "trading.js").read_text()
    assert 'remoteCan("keys")' in trading and 'remoteCan("full")' in trading
    # the replaced sentence must still exist, or the remote page would invite keys again
    assert "<b>Your keys stay on this computer.</b>" in trading
    for text in remote.SAYS.values():
        assert "\u2014" not in text


# ------------------------------------------------------------------ review fixes

def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_status_is_running_only_when_the_listener_answers():
    """A process ID alone is not proof: after a restart a low PID is reused. Here the PID is
    alive (this test's own) but nothing listens, and then something else listens."""
    port = _free_port()
    remote.write_status(listener=f"http://127.0.0.1:{port}", link="https://old.example.test",
                        started_at=1, tunnel="cloudflared", tunnel_running=True)
    st = remote.status()
    assert st["running"] is False and st["link"] is None
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    class Other(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", port), Other)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert remote.status()["running"] is False    # it answers, but not as the remote listener
    finally:
        srv.shutdown()
        srv.server_close()


def test_status_is_running_with_a_real_listener(runner):
    st = remote.status()
    assert st["running"] is True and st["link"] == f"https://{PUBLIC}"
    assert st["tunnel_running"] is None            # the user's own tunnel: not ours to watch


def test_a_dead_tunnel_is_noticed_and_reported(fake_cloudflared):
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, tunnel=True)
    r.tunnel_wait = 2.0
    r.start()
    try:
        st = remote.status()
        assert st["running"] and st["tunnel_running"] is True and st["link"]
        saved = json.loads((state.home() / "remote" / "status.json").read_text())
        assert saved["tunnel_pid"] == r.tunnel.proc.pid
        r.tunnel.proc.terminate()                  # the tunnel dies, the dashboard lives
        deadline = time.time() + 5
        while time.time() < deadline and remote.status()["tunnel_running"] is not False:
            time.sleep(0.1)
        st = remote.status()
        assert st["running"] is True and st["tunnel_running"] is False and st["link"] is None
        assert "start" in st["note"] and st["note"].count(". ") == 0
    finally:
        r.stop()


def test_the_cross_site_reload_happens_once_and_never_loops(runner):
    p = runner.port
    first = call(p, "GET", "/", headers={"Sec-Fetch-Site": "cross-site"})
    assert first.status == 200 and b"url=/?r=1" in first.body
    again = call(p, "GET", "/?r=1", headers={"Sec-Fetch-Site": "cross-site"})
    assert again.status == 200 and b"Enter your access code" in again.body


def test_ending_every_session_survives_a_racing_login_write():
    """A login in the dashboard process can write sessions.json from a copy it read just before
    the CLI emptied it. The old cookies must stay dead whatever the file says."""
    old = remote.new_session()
    nonce = old.split(".")[2]
    stale = json.loads((state.home() / "remote" / "sessions.json").read_text())
    assert remote.session_nonce(old) == nonce
    remote.end_all_sessions()
    (state.home() / "remote" / "sessions.json").write_text(json.dumps(stale))   # the racing write
    assert remote.session_nonce(old) is None
    fresh = remote.new_session()
    assert remote.session_nonce(fresh)


def test_the_view_risk_note_says_stop_closes_every_position():
    root = dash.HTML.parents[1]
    skill = (root / "skills" / "opentradingagents-remote" / "SKILL.md").read_text()
    install = (root / "INSTALL.md").read_text()
    feed = (dash.STATIC / "feed.js").read_text()
    for text in (skill, install, remote.CONFIRM_FULL, feed):
        assert "closes every open position" in text


def test_the_local_page_answers_while_the_tunnel_is_still_trying(monkeypatch):
    import threading
    started, release = threading.Event(), threading.Event()
    servers = []

    class Recording(dash.ThreadingHTTPServer):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            servers.append(self)

    def slow_start(self):
        started.set()
        release.wait(10)
        return {"listener": self.listener, "link": None}

    monkeypatch.setattr(dash, "ThreadingHTTPServer", Recording)
    monkeypatch.setattr(dash.Live, "start", lambda self: None)
    monkeypatch.setattr(remote.Runner, "start", slow_start)
    port, rport = _free_port(), _free_port()
    t = threading.Thread(target=dash.serve, args=(state.load_config(), "127.0.0.1", port, False,
                                                  {"port": rport, "tunnel": True}), daemon=True)
    t.start()
    try:
        assert started.wait(10)
        r = call(port, "GET", "/api/profile")
        assert r.status == 200, "the local dashboard must answer while the tunnel is tried"
    finally:
        release.set()
        time.sleep(0.2)
        for s in servers:
            s.shutdown()
        t.join(10)


def test_a_private_network_must_forward_https():
    root = dash.HTML.parents[1]
    for text in ((root / "INSTALL.md").read_text(),
                 (root / "skills" / "opentradingagents-remote" / "SKILL.md").read_text()):
        assert "tailscale serve --bg 8766" in text and "plain http" in text.lower()


def _two_connections(runner, monkeypatch, read):
    monkeypatch.setattr(runner.handler.live.trader, "connections", lambda: {"c1": {}, "c2": {}})
    monkeypatch.setattr(dash, "finish_setup", read)


def test_the_setup_read_is_cached_on_the_remote_listener(runner, signed_in, monkeypatch):
    calls = []
    _two_connections(runner, monkeypatch, lambda T, name, cfg: calls.append(name) or {"connection": name})
    for _ in range(3):
        assert signed_in.get("/api/connections/setup?name=c1").json() == {"connection": "c1"}
    assert calls == ["c1"]
    signed_in.get("/api/connections/setup?name=c2")
    assert calls == ["c1", "c2"]
    # a view session may press Stop as often as it likes: that must not reset the limit
    assert signed_in.post("/api/kill", {"on": True}).status == 200
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2"]
    # made-up names never reach the venue and never push a real answer out
    for i in range(40):
        assert signed_in.get(f"/api/connections/setup?name=none{i}").status == 400
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2"] and set(remote.SETUP_CACHE) == {"c1", "c2"}
    # a change that went through makes the next read fresh, and so does time
    set_level("full")
    signed_in.post("/api/rules", {"rules": {}})
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2", "c1"]
    for k, v in list(remote.SETUP_CACHE.items()):
        remote.SETUP_CACHE[k] = (v[0] - remote.SETUP_CACHE_SECONDS - 1,) + tuple(v[1:])
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2", "c1", "c1"]


def test_setup_reads_at_the_same_moment_ask_the_venue_once(runner, signed_in, monkeypatch):
    calls = []

    def slow(T, name, cfg):
        calls.append(name)
        time.sleep(0.3)
        return {"connection": name}

    _two_connections(runner, monkeypatch, slow)
    ts = [threading.Thread(target=signed_in.get, args=("/api/connections/setup?name=c1",)) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert calls == ["c1"]


def _one_answer(reply):
    """A listener that takes connections and sends ``reply`` (None: takes them and says nothing)."""
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        held = []
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            if reply is None:
                held.append(c)
                continue
            c.recv(2000)
            c.sendall(reply)
            c.close()

    threading.Thread(target=serve, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.getsockname()[1]}"


def test_a_busy_or_silent_listener_is_never_reported_as_not_running():
    body = json.dumps({"error": remote.BUSY}).encode()
    busy = b"HTTP/1.1 503 x\r\nContent-Length: %d\r\n\r\n" % len(body) + body
    for reply, noted in ((busy, False), (None, True)):
        srv, url = _one_answer(reply)
        try:
            remote.write_status(listener=url, link="https://x.example.com", tunnel="yours")
            st = remote.status()
            assert st["running"] is True and st["link"] == "https://x.example.com"
            assert (st.get("note") == remote.NOT_ANSWERING) is noted
        finally:
            srv.close()


def test_connections_add_refuses_code_adapters_at_every_level(signed_in):
    for lvl in ("view", "full", "keys"):
        set_level(lvl)
        for kind in ("local", "fake", "LOCAL", " local "):
            r = signed_in.post("/api/connections/add", {"name": "x", "kind": kind, "adapter": "mine"})
            assert refused(r), (lvl, kind)
            assert "computer that runs the dashboard" in r.json()["error"]


def _slow(port, n):
    socks = []
    for _ in range(n):
        s = socket.create_connection(("127.0.0.1", port))
        s.sendall(b"GET / HTTP/1.1\r\n")
        socks.append(s)
    return socks


def test_a_slow_sender_is_cut_off_at_an_absolute_deadline(runner, monkeypatch):
    monkeypatch.setattr(remote, "HEADER_DEADLINE", 1.5)
    s = socket.create_connection(("127.0.0.1", runner.port), timeout=10)
    t = time.time()
    try:
        s.sendall(b"GET / HTTP/1.1\r\n")
        closed = False
        while time.time() - t < 6:
            try:
                s.sendall(b"X-a: b\r\n")      # one header line at a time, each within the read timeout
            except OSError:
                closed = True
                break
            time.sleep(0.3)
        assert closed and time.time() - t < 4
    finally:
        s.close()


def test_slow_visitors_never_block_a_signed_in_stop(monkeypatch):
    monkeypatch.setattr(remote, "MAX_CONNECTIONS", 6)
    monkeypatch.setattr(remote, "RESERVED_FOR_SESSIONS", 3)
    monkeypatch.setattr(remote, "RESERVE_HEADER_DEADLINE", 1.0)
    live = dash.Live(state.load_config())
    r = remote.Runner(live, dash._Handler, 0, tunnel=False)
    r.start()
    held = []
    try:
        cookie = cookie_of(login(r.port))
        held = _slow(r.port, 6)                     # every slot, by visitors who never finish
        time.sleep(1.5)                             # the reserve deadline passes for the late ones
        res = Session(r.port, cookie).post("/api/kill", {"on": True})
        assert res.status == 200, res.status
    finally:
        for s in held:
            s.close()
        r.stop()


def test_a_kept_alive_signed_in_connection_can_still_ask_without_a_session(signed_in):
    """A browser reuses its connection for a link opened from another site, which carries no
    strict cookie. That request is a visitor's, not a refusal."""
    c = http.client.HTTPConnection("127.0.0.1", signed_in.port, timeout=10)
    h = {"Host": f"127.0.0.1:{signed_in.port}"}
    try:
        c.request("GET", "/api/state", headers={**h, "Cookie": f"{remote.COOKIE}={signed_in.cookie}"})
        r = c.getresponse()
        r.read()
        assert r.status == 200
        c.request("GET", "/", headers={**h, "Sec-Fetch-Site": "cross-site"})
        r = c.getresponse()
        assert r.status == 200 and b"url=/?r=1" in r.read()
    finally:
        c.close()


# ------------------------------------------------------------------ read only

def test_read_only_refuses_every_action_the_stop_button_included():
    s = {"access": "read", "allow_keys": False}
    assert remote.says(s) == "Remote: read only"
    for path in remote.POST_RIGHTS:
        for body in ({}, {"on": True}, {"on": False}):
            ok, why = remote.post_allowed(path, body, s)
            assert not ok and why, path
    assert remote.get_allowed("/api/state")[0]


def test_read_only_is_free_to_set_and_needs_a_yes_to_leave():
    remote.set_rights("read")
    assert remote.settings()["access"] == "read"
    with pytest.raises(remote.RemoteError, match="closes every"):
        remote.set_rights("view")
    with pytest.raises(remote.RemoteError):
        remote.set_rights("full")
    with pytest.raises(remote.RemoteError):
        remote.set_rights("read", allow_keys=True)
    assert remote.settings()["access"] == "read" and remote.settings()["allow_keys"] is False
    remote.set_rights("view", confirm_stop=True)
    assert remote.settings()["access"] == "view"


def test_a_config_reset_keeps_what_the_link_may_do():
    remote.set_rights("read")
    state.init_config(force=True)
    assert remote.settings()["access"] == "read"      # the shipped default, view, would be looser


# ------------------------------------------------------------------ signing out, and key text

def test_signing_everyone_out_also_ends_the_codes_already_given_out():
    code = remote.code_info()["code"]
    assert remote.check_code(code)
    remote.end_all_sessions()
    assert not remote.check_code(code)
    assert remote.check_code(remote.code_info()["code"])


def test_a_venue_error_on_the_page_never_repeats_a_stored_key(no_keychain):
    from dashboard.live_accounts import LiveAccountReader
    no_keychain["ex"] = {"api_key": "AKIA-very-secret-1"}

    class T:
        def connections(self): return {"ex": {}}
        def adapter(self, name): raise RuntimeError("bad key AKIA-very-secret-1")
    r = LiveAccountReader(T())
    r.refresh_due()
    err = r.public_snapshot()["ex"]["error"]
    assert "AKIA" not in err and "[hidden]" in err


def test_two_writers_of_the_config_never_undo_each_other():
    """A limit tightened while another setting is being saved must not come back loose."""
    import threading
    keys = [f"k{i}" for i in range(8)]

    def write(k):
        for n in range(10):
            state.set_config_path(f"review.{k}", n)
    ts = [threading.Thread(target=write, args=(k,)) for k in keys]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert {k: state.load_config()["review"].get(k) for k in keys} == {k: 9 for k in keys}


@pytest.mark.parametrize("raw", ["read", [], "full", True])
def test_a_remote_setting_that_is_not_a_block_reads_as_read_only(raw):
    state.set_config_path("remote", raw)
    assert remote.settings()["access"] == "read" and remote.settings()["allow_keys"] is False
    remote.set_rights("view", confirm_stop=True)      # and it can still be set properly again
    assert remote.settings()["access"] == "view"


def test_nothing_sent_over_the_link_ever_holds_a_stored_key(runner, signed_in, no_keychain):
    """Whatever wrote it: here a journal line, which no error handler ever sees."""
    key = "AKIA-very-secret-2"
    no_keychain["ex"] = {"api_key": key}
    state.write_json(trader.CONNECTIONS, {"ex": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    state.journal("failed", source="cli", strategy="s", symbol="BTCUSDT", error=f"bad key {key}")
    assert remote.hide_in({"a": [f"x {key}"], "n": 1}, [key]) == {"a": ["x [hidden]"], "n": 1}
    res = signed_in.get("/api/state")
    assert res.status == 200 and key not in str(res.body)
    assert "[hidden]" in str(res.body)


def test_a_reset_keeps_an_emptied_remote_block_read_only():
    state.set_config_path("remote", None)
    assert remote.settings()["access"] == "read"
    state.init_config(force=True)
    assert remote.settings()["access"] == "read"


def test_signing_everyone_out_while_a_code_is_being_entered(monkeypatch):
    """The code is right when checked, then everyone is signed out: no session may be left over."""
    code, check, done = remote.code_info()["code"], remote.check_code, threading.Event()

    def slow(entered, now=None):
        ok = check(entered, now)
        threading.Thread(target=lambda: (remote.end_all_sessions(), done.set()), daemon=True).start()
        time.sleep(0.2)      # without the lock the sign-out runs here, between check and session
        return ok
    monkeypatch.setattr(remote, "check_code", slow)
    cookie = remote.sign_in(code)
    assert cookie and done.wait(5)
    assert remote.session_nonce(cookie) is None and remote._sessions() == {}


def test_a_replaced_key_and_one_that_cannot_be_read_now_stay_hidden(monkeypatch):
    from dashboard import secrets as store
    keys, reads = {"ex": {"api_key": "AKIA-first-key"}}, []

    def read(name):
        reads.append(name)
        if keys["ex"] is None:
            raise RuntimeError("locked")
        return keys["ex"]
    kv = remote.KeyValues(read)
    assert kv.values(["ex"]) == ["AKIA-first-key"] and kv.values(["ex"]) and len(reads) == 1
    keys["ex"] = {"api_key": "AKIA-second-key"}
    monkeypatch.setattr(store, "changes", store.changes + 1)       # what save() and delete() do
    assert kv.values(["ex"]) == ["AKIA-first-key", "AKIA-second-key"]
    keys["ex"] = None
    monkeypatch.setattr(store, "changes", store.changes + 1)
    assert len(kv.values(["ex"])) == 2 and kv._next - time.time() < 10   # and it tries again soon


@pytest.mark.real_secrets
def test_storing_and_removing_a_key_are_both_noticed(monkeypatch):
    from dashboard import secrets as store
    monkeypatch.setattr(store.platform, "system", lambda: "Linux")
    n = store.changes
    store.save("ex", {"api_key": "k"})
    store.delete("ex")
    assert store.changes == n + 2
