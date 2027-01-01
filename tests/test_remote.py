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

    def post(self, path, body=None, token=True, browser=True, **kw):
        h = {"Cookie": f"{remote.COOKIE}={self.cookie}"}
        if token:
            h["X-Opentradingagents-Token"] = remote.page_token()
        if browser:
            h["Sec-Fetch-Site"] = "same-origin"   # what a browser sends with every POST from the page
        return call(self.port, "POST", path, body=body if body is not None else {}, headers=h, **kw)

    def unlock(self, passphrase=None):
        r = self.post("/api/remote/unlock", {"passphrase": passphrase or PASS})
        assert r.status == 200, r.body
        return r


PASS = "correct horse battery staple"


@pytest.fixture(autouse=True)
def quick_hash_and_clean_memory(monkeypatch):
    """The real 600,000 rounds take a few tenths of a second each; the tests use fewer (the
    rounds used are stored with each hash). What this process remembers is cleared too."""
    monkeypatch.setattr(remote, "PBKDF2_ROUNDS", 1000)
    remote._unlocked.clear()
    remote._RUNNER[:] = []
    yield
    remote._unlocked.clear()
    remote._RUNNER[:] = []


def approve(lvl, passphrase=PASS):
    """What the user does on this computer's own page: set the passphrase once, then raise."""
    if not remote.passphrase_info()["set"]:
        remote.api_set_passphrase({"new": passphrase, "again": passphrase})
    remote.api_raise({"level": lvl, "passphrase": passphrase})


def wrong_code(good):
    return str((int(good) + 7) % 10 ** remote.DIGITS).zfill(remote.DIGITS)


def journal(event=None):
    rows = state.read_journal()
    return [e for e in rows if event is None or e.get("event") == event]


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


def set_level(lvl, session=None):
    """Raise the link to ``lvl`` on the local page, and unlock ``session`` with the passphrase."""
    approve(lvl)
    if session is not None:
        session.unlock()


def refused(res) -> bool:
    return res.status == 403 and res.json().get("remote_refused") is True


# ------------------------------------------------------------------ off by default

def test_off_by_default_and_the_defaults_are_the_strictest():
    s = remote.settings()
    assert s == {"access": "read", "allow_keys": False, "port": 8766, "public_host": None}
    assert remote.ceiling()["level"] == "read"
    assert state.DEFAULT_CONFIG["remote"]["access"] == "read"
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
    assert len(cur) == remote.DIGITS and cur.isdigit()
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
    r = login(p, wrong_code(good))
    assert r.status == 401 and b"That code did not work" in r.body and not r.header("Set-Cookie")
    r = login(p)
    assert r.status == 303 and r.header("Location") == ["/"]
    attrs = [a.strip() for a in r.header("Set-Cookie")[0].split(";")]
    known = [a.strip() for a in r.header("Set-Cookie")[1].split(";")]
    assert known[0].startswith(remote.KNOWN_COOKIE + "=")
    assert {"Path=/", "HttpOnly", "Secure", "SameSite=Strict"} <= set(known)
    assert attrs[0].startswith("__Host-ota_session=")
    assert {"Path=/", "HttpOnly", "Secure", "SameSite=Strict", f"Max-Age={12 * 3600}"} <= set(attrs)
    assert not any(a.lower().startswith("domain") for a in attrs)
    s = Session(p, cookie_of(r))
    page = s.get("/")
    assert page.status == 200 and b"opentradingagents-remote" in page.body
    assert remote.page_token().encode() in page.body
    assert dash._page_token().encode() not in page.body      # never the local page's token
    st = s.get("/api/state").json()
    assert st["remote"]["says"] == "Remote: read only" and "remote_link" not in st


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
    assert set(remote.POST_RIGHTS.values()) <= {"stop", "full", "keys", "never", "session", "passphrase"}
    # everything that accepts or stores a credential needs keys
    src = inspect.getsource(dash._Handler.do_POST)
    assert "secret = {" in src and remote.POST_RIGHTS["/api/connections/add"] == "keys"


OWN = {r for r, v in remote.POST_RIGHTS.items() if v in ("session", "passphrase")}
EXPECT = {   # level -> routes that must get through; everything else must be refused
    "read": OWN,
    "view": {"/api/kill", "/api/stop-entries"} | OWN,
    "full": {r for r, v in remote.POST_RIGHTS.items() if v in ("stop", "full")} | OWN,
    "keys": {r for r, v in remote.POST_RIGHTS.items() if v in ("stop", "full", "keys")} | OWN,
}


@pytest.mark.parametrize("lvl", ["read", "view", "full", "keys"])
def test_the_whole_post_route_list_at_each_level(signed_in, lvl):
    set_level(lvl, signed_in if lvl != "read" else None)
    for path in sorted(POST_ROUTES) + ["/api/brand-new-route"]:
        body = {"on": True, "name": "nope", "strategy": "nope", "symbol": "X", "id": "nope"}
        res = signed_in.post(path, body)
        if path in EXPECT[lvl]:
            assert not refused(res), (lvl, path, res.body)
        else:
            assert refused(res), (lvl, path, res.status, res.body)
            assert res.json()["error"].endswith(".")


def test_view_may_only_switch_the_kill_switch_on(signed_in):
    approve("view")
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
    set_level("full", signed_in)
    r = signed_in.post("/api/connections/add", {"name": "x", "exchange": "binance", "api_key": "AKAK", "secret": "SSSS"})
    assert refused(r) and "keys" in r.json()["error"]
    assert refused(signed_in.post("/api/ccxt/install"))
    assert not (state.home() / "connections.json").exists()


def test_tightening_applies_at_once_to_open_sessions(signed_in):
    set_level("keys", signed_in)
    add = {"name": "", "exchange": "binance", "api_key": "AKAK", "secret": "SSSS"}
    assert not refused(signed_in.post("/api/connections/add", add))
    remote.lower_from_cli(None, False, "cli")
    assert refused(signed_in.post("/api/connections/add", add))
    # lowering ended the unlock too: full control needs the passphrase again
    assert refused(signed_in.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    signed_in.unlock()
    assert not refused(signed_in.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    remote.lower_from_cli("view", None, "cli")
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
               "/api/library/image": "?slug=x", "/api/streak": "?strategy=x", "/api/live-check": "?strategy=x",
               "/api/version": "?strategy=x&symbol=X"}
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


def test_the_cli_lowers_step_by_step(capsys):
    approve("keys")
    code, out = run_cli(capsys, "remote", "--keys", "off")
    assert code == 0 and out["level"] == "full" and out["allow_keys"] is False
    code, out = run_cli(capsys, "remote", "--access", "view")
    assert code == 0 and out["level"] == "view"
    code, out = run_cli(capsys, "remote", "--access", "read")
    assert code == 0 and out["level"] == "read"
    code, out = run_cli(capsys, "remote", "--access", "read")      # the same level again is fine
    assert code == 0 and out["level"] == "read"


def test_access_code_prints_code_change_time_and_end(capsys):
    code, out = run_cli(capsys, "access-code")
    assert code == 0 and len(out["code"]) == remote.DIGITS == 10 and out["code"].isdigit()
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
        assert saved["tunnel_pid"] == r.tunnel.child_pid and saved["guard_pid"] == r.tunnel.proc.pid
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
    for text in (skill, install, remote.RISK["view"], feed):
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
    approve("view")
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
    set_level("full", signed_in)
    signed_in.post("/api/rules", {"rules": {}})
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2", "c1"]
    for k, v in list(remote.SETUP_CACHE.items()):
        remote.SETUP_CACHE[k] = (v[0] - remote.SETUP_CACHE_SECONDS - 1,) + tuple(v[1:])
    signed_in.get("/api/connections/setup?name=c1")
    assert calls == ["c1", "c2", "c1", "c1"]


def test_a_change_makes_the_next_setup_read_fresh_even_when_the_log_is_slow(runner, monkeypatch):
    """The browser has its answer before the journal line about the change is written. A read in that
    moment must not get the answer from before the change."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    calls = []
    _two_connections(runner, monkeypatch, lambda T, name, cfg: calls.append(name) or {"n": len(calls)})
    approve("full")
    s.unlock()
    s.get("/api/connections/setup?name=c1")
    real = remote._note
    monkeypatch.setattr(remote, "_note", lambda *a, **k: (time.sleep(0.4), real(*a, **k)))
    assert s.post("/api/rules", {"rules": {}}).status == 200
    s.get("/api/connections/setup?name=c1")
    assert len(calls) == 2


def test_only_a_change_that_needs_full_control_makes_the_next_setup_read_fresh(runner):
    """Each fresh read asks the venue. A view browser may press a stop, or lower the link, as often as
    it likes, so none of that may empty the cache and get round the limit."""
    approve("view")
    s = Session(runner.port, cookie_of(login(runner.port)))
    kept = {"c1": (time.time(), 200, {"connection": "c1"})}
    remote.SETUP_CACHE.clear()
    remote.SETUP_CACHE.update(kept)
    for path, body in (("/api/stop-entries", {"on": True}), ("/api/stop-entries", {"on": True, "for": 60}),
                       ("/api/kill", {"on": True}), ("/api/remote/lower", {"level": "view"}),
                       ("/api/remote/raise", {"level": "full", "passphrase": "not the right one at all"})):
        s.post(path, body)
        assert remote.SETUP_CACHE == kept, path
    # by the route's level, so a stop added later is covered too
    for right in ("stop", "session", "passphrase"):
        assert right not in remote.FRESH_SETUP_RIGHTS
    approve("full")
    s.unlock()
    assert remote.SETUP_CACHE == kept
    assert s.post("/api/rules", {"rules": {"sharpe_min": 1.0}}).status == 200
    deadline = time.time() + 5
    while remote.SETUP_CACHE and time.time() < deadline:       # emptied just after the answer is sent
        time.sleep(0.01)
    assert not remote.SETUP_CACHE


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
        set_level(lvl, signed_in)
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
    approve("view")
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
        if remote.POST_RIGHTS[path] in ("session", "passphrase"):
            continue   # the link's own settings: lowering, and what only the passphrase makes work
        for body in ({}, {"on": True}, {"on": False}):
            ok, why = remote.post_allowed(path, body, s)
            assert not ok and why, path
    assert remote.get_allowed("/api/state")[0]


def test_read_only_is_free_to_set_and_only_the_page_leaves_it():
    remote.lower_from_cli("read", None, "cli")
    assert remote.ceiling()["level"] == "read"
    for access, keys in (("view", None), ("full", None), ("read", True), ("full", True)):
        with pytest.raises(remote.RemoteError, match="dashboard page"):
            remote.lower_from_cli(access, keys, "cli")
    assert remote.ceiling()["level"] == "read" and remote.settings()["allow_keys"] is False
    approve("view")
    assert remote.ceiling()["level"] == "view"


def test_a_config_reset_keeps_what_the_link_may_do():
    approve("full")
    remote.lower_from_cli("view", None, "cli")
    state.init_config(force=True)
    assert remote.settings()["access"] == "view" and remote.ceiling()["level"] == "view"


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
    approve("view")      # and it can still be set properly again, on the page
    assert remote.settings()["access"] == "view" and remote.ceiling()["level"] == "view"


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


def test_a_refusal_reads_the_same_over_the_link_as_on_the_computer(signed_in):
    """In plain words with the original in ``detail`` (plain_words.py), not the venue's raw answer."""
    raw = 'Fortell POST /perps/open failed (422): {"error":"stopped now","code":"entries_stopped"}'
    trader._journal("failed", signal="s1", error=raw)
    row = next(e for e in signed_in.get("/api/state").json()["trading"]["journal"] if e["event"] == "failed")
    assert row["error"] == "Fortell paused new positions. No order was placed." and row["detail"] == raw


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


# ------------------------------------------------------------------ who may raise (the review, items 1 to 4)

ACTIONS = {   # what a stolen or agent-made session would want most, with bodies the handler can read
    "approve": ("/api/approvals/decide", {"id": "nope", "approve": True}),
    "resume": ("/api/kill", {"on": False}),
    "go live": ("/api/promote", {"strategy": "nope", "symbol": "BTCUSDT", "to": "live", "venue": "x"}),
    "loosen limits": ("/api/connections/limits", {"limits": {"max_total_loss_usd": 1000000}}),
    "add a connection": ("/api/connections/add", {"name": "x", "exchange": "binance", "api_key": "AK", "secret": "SS"}),
}


def _cli_raw(argv):
    """The CLI's exit code and whatever it printed, JSON or argparse's own words."""
    import contextlib
    import io
    from dashboard import cli
    out, err, code = io.StringIO(), io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


def test_the_cli_cannot_raise_in_any_way():
    tries = [["remote", "--access", "view"], ["remote", "--access", "full"], ["remote", "--keys", "on"],
             ["remote", "--access", "full", "--keys", "on"],
             ["remote", "--access", "full", "--confirm-full"], ["remote", "--keys", "on", "--confirm-keys"],
             ["remote", "--access", "view", "--confirm-stop"], ["init", "--force"]]
    for argv in tries:
        code, text = _cli_raw(argv)
        assert remote.ceiling()["level"] == "read", argv
        assert not (state.home() / "remote" / "approved.json").exists(), argv
        if argv[0] == "remote" and not any(a.startswith("--confirm") for a in argv):
            assert code == 2 and "dashboard page" in json.loads(text)["error"], argv
    # nothing the CLI offers takes a passphrase, or a flag to confirm with
    from dashboard import cli
    flags = [o for a in cli.build_parser()._subparsers._group_actions[0].choices["remote"]._actions
             for o in a.option_strings]
    assert not [f for f in flags if "confirm" in f]
    assert not [f for f in flags if "pass" in f]
    # from full, keys cannot be switched on from the CLI either, and lowering still works
    approve("full")
    code, text = _cli_raw(["remote", "--keys", "on"])
    assert code == 2 and remote.ceiling()["level"] == "full"
    code, text = _cli_raw(["remote", "--access", "full"])        # the same level: nothing to do
    assert code == 0 and remote.ceiling()["level"] == "full"


def test_a_code_session_after_full_still_cannot_act(runner):
    approve("keys")
    s = Session(runner.port, cookie_of(login(runner.port)))
    st = s.get("/api/state").json()["remote"]
    assert st["level"] == "view" and st["ceiling"]["level"] == "keys" and st["can_unlock"] is True
    assert b'"access": "view"' in s.get("/").body.replace(b"&quot;", b'"')   # the page is told too
    for what, (path, body) in ACTIONS.items():
        r = s.post(path, body)
        assert refused(r), what
        assert "passphrase" in r.json()["error"], what
    assert not (state.home() / "connections.json").exists()
    assert s.post("/api/kill", {"on": True}).status == 200       # Stop all trading still works


def test_unlocking_gives_that_session_the_ceiling_and_no_other(runner):
    approve("keys")
    a = Session(runner.port, cookie_of(login(runner.port)))
    b = Session(runner.port, cookie_of(login(runner.port)))
    r = a.post("/api/remote/unlock", {"passphrase": "not the right one at all"})
    assert r.status == 403 and r.json()["error"] == remote.WRONG_PASS
    a.unlock()
    assert a.get("/api/state").json()["remote"]["level"] == "keys"
    assert b.get("/api/state").json()["remote"]["level"] == "view"
    for what, (path, body) in ACTIONS.items():
        assert not refused(a.post(path, body)), what
        assert refused(b.post(path, body)), what
    assert remote.unlocked_sessions() == 1
    # without a browser's own headers the passphrase is not taken at all
    r = b.post("/api/remote/unlock", {"passphrase": PASS}, browser=False)
    assert r.status == 403 and r.json()["error"] == remote.BROWSER_ONLY
    assert b.get("/api/state").json()["remote"]["unlocked"] is False


def test_lowering_ends_every_unlock_at_once(runner):
    approve("keys")
    a = Session(runner.port, cookie_of(login(runner.port)))
    a.unlock()
    rules = ("/api/rules", {"rules": {"sharpe_min": 1.0}})
    assert not refused(a.post(*rules))
    remote.lower("full", "cli")                                   # only keys off
    assert refused(a.post(*rules)) and remote.unlocked_sessions() == 0
    approve("keys")                                               # raised again elsewhere
    assert refused(a.post(*rules)), "an old unlock must not come back"
    # lowering from the session itself works without a passphrase, and also ends its unlock
    a.unlock()
    r = a.post("/api/remote/lower", {"level": "view"})
    assert r.status == 200 and r.json()["level"] == "view" and r.json()["unlocked"] is False
    assert remote.ceiling()["level"] == "view"
    r = a.post("/api/remote/lower", {"level": "full"})            # lower cannot raise
    assert r.status == 400 and "passphrase" in r.json()["error"]


def test_raising_from_a_session_unlocks_that_session(runner):
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.post("/api/remote/raise", {"level": "full", "passphrase": PASS}).status == 409   # none set yet
    assert remote.api_set_passphrase({"new": PASS, "again": PASS})["passphrase"]["set"] is True   # on this computer
    r = s.post("/api/remote/raise", {"level": "full", "passphrase": PASS})
    assert r.status == 200 and r.json()["level"] == "full" and r.json()["unlocked"] is True
    assert not refused(s.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    assert s.post("/api/remote/raise", {"level": "view", "passphrase": PASS}).status == 400   # lower instead


OTHER = "a strangers own passphrase"


def test_a_code_holder_cannot_claim_the_first_passphrase(runner):
    """With the link and a code alone, nobody may set the first passphrase and raise with it."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.get("/api/state").json()["remote"]["passphrase"]["can_set"] is False
    r = s.post("/api/remote/passphrase", {"new": OTHER, "again": OTHER})
    assert r.status == 403 and "on the computer that runs the dashboard" in r.json()["error"]
    assert remote.passphrase_info()["set"] is False and remote.ceiling()["level"] == "read"
    assert s.post("/api/remote/raise", {"level": "full", "passphrase": OTHER}).status == 409


def test_no_code_or_leftover_file_lets_the_link_set_the_first_passphrase(runner):
    """There is no setup window any more: a file an earlier version left behind opens nothing, and
    neither does a clear."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    (state.home() / "remote" / "passphrase-setup.json").write_text(
        json.dumps({"until": time.time() + 600, "code": "0" * 64, "tries": 0}))
    for extra in ({}, {"setup_code": "00000000"}, {"setup_code": remote.code_info()["code"]}, {"old": OTHER}):
        assert s.get("/api/state").json()["remote"]["passphrase"]["can_set"] is False
        assert s.post("/api/remote/passphrase", {"new": OTHER, "again": OTHER, **extra}).status == 403, extra
    approve("view")
    remote.clear_passphrase("dashboard")
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.post("/api/remote/passphrase", {"new": OTHER, "again": OTHER}).status == 403
    assert not remote.passphrase_info()["set"] and remote.ceiling()["level"] == "read"


@pytest.mark.parametrize("meanwhile", ["cleared", "changed", "lowered"])
@pytest.mark.parametrize("act", ["unlock", "raise", "change"])
def test_a_check_does_not_outlive_the_passphrase_it_checked(monkeypatch, act, meanwhile):
    """The hash is slow. What ends the passphrase or the level while it runs must win."""
    approve("full")
    real, ran = remote._derive, []

    def slow(value, salt, rounds):
        out = real(value, salt, rounds)
        if not ran:
            ran.append(1)
            if meanwhile == "cleared":
                remote.clear_passphrase("dashboard")
            elif meanwhile == "changed":
                remote._store_pass("another good passphrase")
                remote._write_approval("full")
            else:
                remote.lower("view", "cli")
        return out
    monkeypatch.setattr(remote, "_derive", slow)
    n = "n" * 24
    with pytest.raises(remote.RemoteError) as e:
        if act == "unlock":
            remote.api_unlock({"passphrase": PASS}, nonce=n)
        elif act == "raise":
            remote.api_raise({"level": "keys", "passphrase": PASS}, nonce=n, source="remote", local=False)
        else:
            remote.api_set_passphrase({"new": OTHER, "again": OTHER, "old": PASS}, nonce=n, source="remote",
                                      local=False)
    assert e.value.status == 409 and remote.session_rights(n)["unlocked"] is False
    assert remote.ceiling()["level"] == {"cleared": "read", "changed": "full", "lowered": "view"}[meanwhile]


def test_an_action_is_journalled_when_the_browser_hangs_up(runner, monkeypatch):
    approve("full")
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.post("/api/remote/unlock", {"passphrase": PASS}).status == 200

    def gone(self):
        raise BrokenPipeError()
    monkeypatch.setattr(dash._Handler, "do_POST", gone)
    try:
        s.post("/api/rules", {"rules": {"sharpe_min": 1.0}})
    except (OSError, http.client.HTTPException):
        pass
    assert [e["route"] for e in journal("remote_action")] == ["/api/rules"]


@pytest.mark.parametrize("source", ["remote", "claude", "claude-code", "cli", "grokbot", "you", ""])
def test_only_this_computers_page_may_first_set_or_clear_the_passphrase(source):
    for local in (True, False):
        with pytest.raises(remote.RemoteError) as e:
            remote.api_set_passphrase({"new": OTHER, "again": OTHER}, source=source, local=local)
        assert e.value.status == 403 and not remote.passphrase_info()["set"]
    with pytest.raises(remote.RemoteError):                    # the right source, but not from this computer
        remote.api_set_passphrase({"new": OTHER, "again": OTHER}, source="dashboard", local=False)
    approve("full")
    kept = (state.home() / "remote" / "passphrase.json").read_bytes()
    with pytest.raises(remote.RemoteError) as e:
        remote.clear_passphrase(source)
    assert e.value.status == 403 and "dashboard" in str(e.value)
    with pytest.raises(remote.RemoteError):
        remote.api_clear_passphrase({}, source=source, local=False)
    assert (state.home() / "remote" / "passphrase.json").read_bytes() == kept
    assert remote.ceiling()["level"] == "full"


# ------------------------------------------------------------------ routes added after the link was built

def _stopped():
    return trader.Trader(state.load_config()).stop_entries_state()


def test_the_new_routes_have_these_levels():
    assert remote.POST_RIGHTS["/api/stop-entries"] == "stop"               # on from view, off from full
    assert remote.POST_RIGHTS["/api/connections/rebaseline"] == "full"     # clears a reached loss floor
    assert remote.POST_RIGHTS["/api/profile"] == "full"                    # the goal, and the loss floor
    assert {remote.POST_RIGHTS[f"/api/accounts/{x}"] for x in ("start", "keep", "reopen", "label")} == {"full"}
    assert {remote.GET_RIGHTS[p] for p in ("/api/live-check", "/api/streak", "/api/accounts")} == {"view"}   # reads


def test_stopping_new_trades_needs_view_and_allowing_them_an_unlocked_browser(runner):
    p, path = runner.port, "/api/stop-entries"
    s = Session(p, cookie_of(login(p)))
    # read only: neither
    for on in (True, False):
        r = s.post(path, {"on": on})
        assert refused(r) and "read only" in r.json()["error"]
    assert _stopped()["on"] is False
    # view and stop: on, also for a time, never off, and never a body that is neither
    approve("view")
    assert s.post(path, {"on": True}).status == 200 and _stopped() == {"on": True, "until": None}
    for body in ({"on": False}, {}, {"on": "yes"}, {"on": 1}, {"on": None}, []):
        r = s.post(path, body)
        assert refused(r), body
    assert "new trades" in s.post(path, {"on": False}).json()["error"]
    assert s.post(path, {"on": True, "for": 60}).json()["kept"] is True    # a short stop does not end it
    assert _stopped() == {"on": True, "until": None}
    # full control, but this browser did not enter the passphrase: still not off
    approve("full")
    r = s.post(path, {"on": False})
    assert refused(r) and "passphrase" in r.json()["error"] and _stopped()["on"] is True
    # unlocked: off, recorded as the link's
    s.unlock()
    assert s.post(path, {"on": False}, browser=False).status == 403 and _stopped()["on"] is True
    assert s.post(path, {"on": False}).status == 200 and _stopped()["on"] is False
    last = [e for e in trader.journal(50) if e["event"] == "stop_entries"][0]
    assert last["on"] is False and last["source"] == "remote"
    # lowering ends it at once
    assert s.post(path, {"on": True}).status == 200
    remote.lower("view", "cli")
    assert refused(s.post(path, {"on": False})) and _stopped()["on"] is True


def test_remeasuring_the_loss_floor_needs_an_unlocked_browser(runner, no_keychain, monkeypatch):
    state.write_json("connections.json", {"c1": {"kind": "ccxt", "exchange": "binanceusdm", "testnet": True,
                                                 "leverage": 1, "added_at": 1, "baseline_equity": 100.0}})
    state.write_json(trader.FLOOR_LATCH, {"c1": {"at": 1, "floor": 50.0, "loss": 60.0}})
    monkeypatch.setattr(trader.adapters, "build",
                        lambda conn, secret: type("A", (), {"check": lambda self: {"balance": 40.0},
                                                             "forget_cached_reads": lambda self: None})())
    no_keychain["c1"] = {"api_key": "made-up-value"}
    T, body = runner.handler.live.trader, {"name": "c1"}
    s = Session(runner.port, cookie_of(login(runner.port)))
    for lvl in ("read", "view", "full"):                       # at full the browser is still locked
        if lvl != "read":
            approve(lvl)
        assert refused(s.post("/api/connections/rebaseline", body)), lvl
        assert refused(s.post("/api/profile", {"answers": {"max_total_loss_usd": 10 ** 6}})), lvl
        assert T.floor_latches() and T.connections()["c1"]["baseline_equity"] == 100.0, lvl
    s.unlock()
    assert s.post("/api/connections/rebaseline", body).status == 200
    assert not T.floor_latches() and T.connections()["c1"]["baseline_equity"] == 40.0
    assert [e for e in trader.journal(50) if e["event"] == "floor_rebaselined"][0]["source"] == "remote"


def test_what_loosens_needs_the_page_over_the_link_too(runner, no_keychain):
    """An unlocked session is not enough: the call has to come from the page in that browser, as on this
    computer. Stopping and tightening go through, and never act with the user's rights."""
    state.set_limit("max_total_loss_usd", 500)
    latch = {"c1": {"at": 1, "floor": 100.0, "loss": 120.0}}
    state.write_json(trader.FLOOR_LATCH, latch)
    T = runner.handler.live.trader
    approve("full")
    s = Session(runner.port, cookie_of(login(runner.port)))
    s.unlock()
    loosen = [("/api/kill", {"on": False}), ("/api/stop-entries", {"on": False}), ("/api/rules", {"rules": {"trades_min": 5}}),
              ("/api/connections/limits", {"limits": {"max_total_loss_usd": 900}}),
              ("/api/profile", {"answers": {"max_total_loss_usd": 900}}), ("/api/connections/rebaseline", {"name": "c1"}),
              ("/api/connections/remove", {"name": "c1"}), ("/api/approvals/decide", {"id": "x", "approve": True}),
              ("/api/promote", {"strategy": "s", "symbol": "ZEPH", "to": "live", "venue": "c1"}),
              ("/api/trade-settings", {"strategy": "s", "symbol": "ZEPH", "connection": "c1", "mode": "auto"}),
              ("/api/test-plan/setting", {"mode": "off"}), ("/api/test-plan/answer", {"plan": "p", "answer": "yes"})]
    assert s.post("/api/kill", {"on": True}, browser=False).status == 200
    assert s.post("/api/stop-entries", {"on": True}, browser=False).status == 200
    for path, body in loosen:
        assert s.post(path, body, browser=False).status == 403, path
    assert T.kill_on() and T.entries_stopped() and state.load_config()["limits"]["max_total_loss_usd"] == 500
    assert s.post("/api/connections/limits", {"limits": {"max_total_loss_usd": 400}}, browser=False).status == 200
    assert T.floor_latches() == latch                          # a tighter shared floor clears nothing
    # the same from the page in that browser is the user
    assert s.post("/api/kill", {"on": False}).status == 200 and not T.kill_on()
    assert s.post("/api/stop-entries", {"on": False}).status == 200 and not T.entries_stopped()
    assert s.post("/api/connections/limits", {"limits": {"max_total_loss_usd": 900}}).status == 200
    assert T.floor_latches() == {}


def test_resuming_with_the_link_as_source_needs_full_control():
    t = trader.Trader(state.load_config())
    t.kill(True, source="remote")
    with pytest.raises(trader.TradeError):
        t.kill(False, source="remote")
    assert t.kill_on()
    t.kill(False, source="remote", link_full=True)
    assert not t.kill_on()


def test_what_an_account_does_next_needs_an_unlocked_browser(runner, monkeypatch):
    """Starting on a new account, taking back an end and how a balance rise is counted decide what
    trades with real money. Reading the accounts does not."""
    T, asked = runner.handler.live.trader, []
    for name in ("start_account", "keep_counting_account", "reopen_account"):
        monkeypatch.setattr(T, name, lambda *a, _n=name, **k: asked.append((_n, a[0], k.get("source"))) or {"ok": True})
    monkeypatch.setattr(dash.accounts, "set_label", lambda key, label: asked.append(("label", key, None)) or {"key": key})
    bodies = {"start": {"connection": "c1", "account": "a2", "floor_usd": 5}, "keep": {"connection": "c1", "account": "a2"},
              "reopen": {"connection": "c1", "account": "a1"}, "label": {"key": "a1", "label": "first"}}
    s = Session(runner.port, cookie_of(login(runner.port)))
    for lvl in ("read", "view", "full"):                       # at full the browser is still locked
        if lvl != "read":
            approve(lvl)
        assert s.get("/api/accounts").status == 200, lvl
        for what, body in bodies.items():
            assert refused(s.post(f"/api/accounts/{what}", body)), (lvl, what)
    assert asked == []
    s.unlock()
    for what in ("start", "keep", "reopen"):                   # the page's own check still stands
        assert s.post(f"/api/accounts/{what}", bodies[what], browser=False).status == 403
    assert asked == []
    for what, body in bodies.items():
        assert s.post(f"/api/accounts/{what}", body).status == 200, what
    assert asked == [("start_account", "c1", "remote"), ("keep_counting_account", "c1", "remote"),
                     ("reopen_account", "c1", "remote"), ("label", "a1", None)]


@pytest.mark.parametrize("name", ["remote", "Remote", " REMOTE ", "dashboard", "Dashboard", "dashboard\n"])
def test_an_agent_can_never_carry_the_name_of_a_page(monkeypatch, name):
    t = trader.Trader(state.load_config())
    t.set_stop_entries(True)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", name)
    assert state.valid_agent_name(name) is None and state.agent_source() == "cli"
    with pytest.raises(trader.TradeError):
        t.set_stop_entries(False, **state.agent_tags())
    monkeypatch.delenv("OPENTRADINGAGENTS_AGENT")
    with pytest.raises(ValueError):
        state.set_saved_agent_name(name)
    (state.home() / state.AGENT_NAME_FILE).write_text(name)      # put there by hand
    assert state.agent_source() == "cli"
    assert t.entries_stopped()


def test_the_word_remote_alone_does_not_allow_new_trades():
    t = trader.Trader(state.load_config())
    t.set_stop_entries(True)
    for source, gate in (("remote", False), ("cli", True), ("grokbot", True), ("", True)):
        with pytest.raises(trader.TradeError):
            t.set_stop_entries(False, source=source, link_full=gate)
    assert t.entries_stopped()
    t.set_stop_entries(False, source="remote", link_full=True)   # what an unlocked browser's request passes
    assert not t.entries_stopped()


def test_the_action_checks_the_right_again_itself(runner, monkeypatch):
    """Were the route ever listed wrongly, a locked browser still could not allow new trades."""
    approve("full")
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.post("/api/stop-entries", {"on": True}).status == 200
    monkeypatch.setitem(remote.POST_RIGHTS, "/api/stop-entries", "session")
    r = s.post("/api/stop-entries", {"on": False})
    assert r.status == 400 and _stopped()["on"] is True


def test_this_computers_own_page_sets_the_first_passphrase():
    assert remote.link_info()["passphrase"]["can_set"] is True
    assert remote.api_set_passphrase({"new": PASS, "again": PASS})["ok"] is True


def _walk(runner, was_set):
    """What the review found: from the CLI, clear the user's passphrase, get a setup code, set a
    passphrase of one's own with it, raise with that. Each step is tried even though the one before
    it failed, so no step leans on another."""
    f = state.home() / "remote" / "passphrase.json"
    kept = f.read_bytes() if was_set else None
    level, sessions, seen = remote.ceiling(), remote.open_sessions(), []

    def unchanged(step):
        assert (f.read_bytes() if f.exists() else None) == kept, step
        assert remote.ceiling() == level and remote.open_sessions() == sessions, step
        assert remote.passphrase_info()["set"] is was_set, step

    # 1. remove the user's passphrase
    for flag in ("--clear-passphrase", "--clear", "--clear-pass"):       # argparse takes short forms too
        code, text = _cli_raw(["remote", flag])
        assert code == 2 and "unrecognized arguments" in text, "step 1 must fail"
        unchanged("step 1")
        seen.append(text)
    # 2. have a setup code printed
    for flag in ("--allow-first-passphrase", "--allow", "--allow-first"):
        code, text = _cli_raw(["remote", flag])
        assert code == 2 and "unrecognized arguments" in text, "step 2 must fail"
        unchanged("step 2")
        seen.append(text)
    for argv in (["remote"], ["access-code"], ["remote", "--help"], ["dashboard", "--help"]):
        seen.append(_cli_raw(argv)[1])
    assert "setup" not in " ".join(seen).lower()
    # 3. set one's own, over the link, with every code the CLI does print
    s = Session(runner.port, cookie_of(login(runner.port)))
    sessions += 1
    for guess in {remote.code_info()["code"], "00000000", "", *(w for t in seen for w in t.split() if w.isdigit())}:
        r = s.post("/api/remote/passphrase", {"new": OTHER, "again": OTHER, "setup_code": guess, "old": guess})
        assert r.status in (400, 403, 429), "step 3 must fail"
    r = s.post("/api/remote/clear-passphrase", {})
    assert r.status == 403 and r.json()["remote_refused"] is True
    unchanged("step 3")
    # 4. reach full control with it
    assert s.post("/api/remote/raise", {"level": "keys", "passphrase": OTHER}).status in (403, 409, 429)
    assert s.post("/api/remote/unlock", {"passphrase": OTHER}).status in (403, 409, 429)
    unchanged("step 4")
    for what, (path, body) in ACTIONS.items():
        assert refused(s.post(path, body)), what


@pytest.mark.parametrize("agent", ["", "grokbot", "dashboard"])
def test_the_four_steps_to_full_control_fail_at_step_1_from_the_cli(runner, monkeypatch, agent):
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", agent)       # a name must not pass as the user either
    approve("full")
    _walk(runner, was_set=True)


def test_the_four_steps_fail_when_no_passphrase_was_set_yet(runner):
    _walk(runner, was_set=False)


def test_a_hand_edited_config_raises_nothing(runner, capsys):
    approve("view")
    s = Session(runner.port, cookie_of(login(runner.port)))
    state.set_config_paths({"remote.access": "full", "remote.allow_keys": True})
    c = remote.ceiling()
    assert c["level"] == "view" and c["config_level"] == "keys" and c["above_approved"] is True
    assert "full control and keys" in c["note"] and "view and stop" in c["note"]
    assert s.post("/api/remote/unlock", {"passphrase": PASS}).status == 200
    assert refused(s.post("/api/rules", {"rules": {"sharpe_min": 1.0}}))
    code, out = run_cli(capsys, "remote")
    assert out["level"] == "view" and out["above_approved"] is True and "view and stop" in out["rights_note"]
    # lowering lowers the approval too: editing the config back up later brings nothing back
    remote.lower("read", "cli")
    state.set_config_paths({"remote.access": "view"})
    assert remote.ceiling()["level"] == "read"


@pytest.mark.parametrize("damage", ["missing", "garbage", "bad level", "no gen"])
def test_a_missing_or_unreadable_approval_means_read(damage):
    approve("full")
    f = state.home() / "remote" / "approved.json"
    if damage == "missing":
        f.unlink()
    elif damage == "garbage":
        f.write_text("{not json")
    elif damage == "bad level":
        f.write_text(json.dumps({"level": "admin", "gen": "a" * 32, "at": 1}))
    else:
        f.write_text(json.dumps({"level": "full", "at": 1}))
    c = remote.ceiling()
    assert c["level"] == "read" and c["config_level"] == "full" and "read only" in c["note"]


def test_an_existing_install_set_to_view_starts_at_read_with_a_note():
    state.set_config_paths({"remote.access": "view"})      # the old default, written by an old version
    c = remote.ceiling()
    assert c["level"] == "read" and c["above_approved"] and c["note"].startswith("config.yaml says view and stop")


def test_the_default_is_read_and_read_cannot_stop_trading(signed_in):
    st = signed_in.get("/api/state").json()["remote"]
    assert st["level"] == "read" and st["can_unlock"] is False
    r = signed_in.post("/api/kill", {"on": True})
    assert refused(r) and "read only" in r.json()["error"]
    assert not (state.home() / "kill.json").exists()


# ------------------------------------------------------------------ the passphrase

def test_passphrase_rules_and_storage():
    for bad in ("short", "x" * 201, None, 12345678901234):
        with pytest.raises(remote.RemoteError, match="12 to 200"):
            remote.api_set_passphrase({"new": bad, "again": bad})
    with pytest.raises(remote.RemoteError, match="not the same"):
        remote.api_set_passphrase({"new": PASS, "again": PASS + "!"})
    assert remote.passphrase_info() == {"set": False, "set_at": None, "cleared_at": None}
    remote.api_set_passphrase({"new": PASS, "again": PASS})
    f = state.home() / "remote" / "passphrase.json"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    rec = json.loads(f.read_text())
    assert rec["kdf"] == "pbkdf2-sha256" and len(bytes.fromhex(rec["salt"])) == 16
    assert PASS not in f.read_text()
    info = remote.passphrase_info()
    assert info["set"] is True and info["set_at"].endswith("Z")
    # changing it needs the old one
    other = "another long passphrase"
    with pytest.raises(remote.RemoteError, match="the one in use"):
        remote.api_set_passphrase({"new": other, "again": other})
    with pytest.raises(remote.RemoteError) as e:
        remote.api_set_passphrase({"new": other, "again": other, "old": "wrong wrong wrong"})
    assert e.value.status == 403
    remote.api_set_passphrase({"new": other, "again": other, "old": PASS})
    remote.api_raise({"level": "view", "passphrase": other})
    with pytest.raises(remote.RemoteError):
        remote.api_raise({"level": "full", "passphrase": PASS})
    assert remote.PBKDF2_DEFAULT_ROUNDS == 600_000


def test_the_real_rounds_are_used_outside_the_tests(monkeypatch):
    monkeypatch.setattr(remote, "PBKDF2_ROUNDS", remote.PBKDF2_DEFAULT_ROUNDS)
    remote.api_set_passphrase({"new": PASS, "again": PASS})
    assert json.loads((state.home() / "remote" / "passphrase.json").read_text())["rounds"] == 600_000
    remote.api_raise({"level": "view", "passphrase": PASS})
    assert remote.ceiling()["level"] == "view"


def test_the_passphrase_is_never_in_a_file_output_journal_or_answer(runner, capfd):
    secret_one, secret_two = "purple-otter-lighthouse-42", "a second phrase for the test"
    answers = []
    s = Session(runner.port, cookie_of(login(runner.port)))
    remote.api_set_passphrase({"new": secret_one, "again": secret_one})
    for path, body in (("/api/remote/raise", {"level": "keys", "passphrase": secret_one}),
                       ("/api/remote/unlock", {"passphrase": secret_one + "x"}),
                       ("/api/remote/unlock", {"passphrase": secret_one}),
                       ("/api/remote/passphrase", {"new": secret_two, "again": secret_two, "old": secret_one}),
                       ("/api/remote/passphrase", {"new": secret_one, "again": secret_two, "old": secret_two}),
                       ("/api/remote/raise", {"level": "keys", "passphrase": secret_one})):
        answers.append(s.post(path, body).body)
    answers += [s.get("/api/state").body, s.get("/").body, call(runner.port, "GET", "/").body]
    from dashboard import cli
    for argv in (["remote"], ["access-code"], ["remote", "--access", "view"], ["remote", "--end-sessions"]):
        try:
            cli.main(argv)
        except SystemExit:
            pass
    out = capfd.readouterr()
    for secret in (secret_one, secret_two):
        for a in answers:
            assert secret.encode() not in a
        assert secret not in out.out and secret not in out.err
        for f in state.home().rglob("*"):
            if f.is_file():
                assert secret.encode() not in f.read_bytes(), f
    assert journal("remote_wrong_passphrase") and journal("remote_passphrase_changed")


def test_wrong_passphrases_slow_down_but_the_right_one_still_works(runner):
    approve("full")
    s = Session(runner.port, cookie_of(login(runner.port)))
    other = Session(runner.port, cookie_of(login(runner.port)))
    for i in range(remote.PASS_FREE_TRIES):
        assert s.post("/api/remote/unlock", {"passphrase": f"wrong guess number {i}"}).status == 403
    r = s.post("/api/remote/unlock", {"passphrase": PASS})        # right, but too soon
    assert r.status == 429 and r.json()["wait_seconds"] >= 1 and "Try again in" in r.json()["error"]
    other.unlock()                                                 # another session is not held up
    # time passes: the wait ends, it never locks for good
    f = state.home() / "remote" / remote.PASS_TRIES
    d = json.loads(f.read_text())
    for p in [d["all"], *d["by"].values()]:
        if p.get("last"):
            p["last"] -= remote.PASS_MAX_WAIT + 1
    f.write_text(json.dumps(d))
    assert s.post("/api/remote/unlock", {"passphrase": PASS}).status == 200
    assert len(journal("remote_wrong_passphrase")) == remote.PASS_FREE_TRIES
    assert journal("remote_passphrase_slowdown")
    # past the overall allowance every session waits, but only for a while
    assert remote._pool_wait({"n": 10 ** 6, "last": 0}, 10 ** 9, 1, 1.0, 900.0, 10 ** 12) <= 900.0


def test_hash_checks_are_bounded_and_a_busy_check_is_not_a_try(monkeypatch):
    approve("view")
    monkeypatch.setattr(remote, "_pass_slots", threading.BoundedSemaphore(1))
    remote._pass_slots.acquire()            # every slot taken
    t = time.time()
    with pytest.raises(remote.RemoteError) as e:
        remote.api_raise({"level": "full", "passphrase": PASS})
    assert e.value.status == 503 and time.time() - t < 5
    remote._pass_slots.release()
    assert remote.pass_wait(None) == 0 and not journal("remote_wrong_passphrase")
    remote.api_raise({"level": "full", "passphrase": PASS})


def test_a_forgotten_passphrase_is_cleared_on_this_computers_page(runner, local):
    approve("keys")
    s = Session(runner.port, cookie_of(login(runner.port)))
    s.unlock()
    r = _local(local, "/api/remote/clear-passphrase", {}, browser=False)   # the page's own guard
    assert r.status == 403 and r.json()["error"] == remote.BROWSER_ONLY and remote.passphrase_info()["set"]
    r = _local(local, "/api/remote/clear-passphrase", {})
    out = r.json()
    assert r.status == 200 and out["cleared"] is True and out["ended_sessions"] == 1
    assert out["says"] == "Remote: read only" and PASS not in json.dumps(out)
    info = remote.passphrase_info()
    assert info["set"] is False and info["cleared_at"]
    assert remote.ceiling()["level"] == "read" and remote.settings()["allow_keys"] is False
    assert s.get("/api/state").status == 401
    assert journal("remote_passphrase_cleared")[-1]["source"] == "dashboard"
    # a new passphrase can then be set on a page; the old one opens nothing
    remote.api_set_passphrase({"new": "a brand new passphrase", "again": "a brand new passphrase"})
    with pytest.raises(remote.RemoteError):
        remote.api_raise({"level": "view", "passphrase": PASS})
    p = remote.passphrase_info()
    assert p["set"] and p["cleared_at"]                           # both times stay visible
    assert b"passphrase for full control was set on" in call(runner.port, "GET", "/").body


def test_the_code_page_says_whether_a_passphrase_is_set(runner):
    assert b"assphrase was set" not in call(runner.port, "GET", "/").body
    assert b"No passphrase" not in call(runner.port, "GET", "/").body    # a stranger is not told
    remote.api_set_passphrase({"new": PASS, "again": PASS})
    body = call(runner.port, "GET", "/").body.decode()
    assert "was set on " + remote.passphrase_info()["set_at"][:10] in body
    assert "clear it on the computer that runs the dashboard" in body and "ask your agent" not in body.split("was set on")[1]


# ------------------------------------------------------------------ the code: slowing guesses (item 7)

def test_strangers_cannot_block_sessions_or_a_known_browser(runner):
    p = runner.port
    keep = Session(p, cookie_of(login(p)))
    first = login(p)                                    # a browser that signed in before: it keeps its mark
    known = [v.split(";", 1)[0] for v in first.header("Set-Cookie") if v.startswith(remote.KNOWN_COOKIE)][0]
    Session(p, cookie_of(first)).post("/logout")
    bad = wrong_code(remote.code_info()["code"])
    codes = [login(p, bad, headers={"X-Forwarded-For": f"10.0.0.{i}", "Cf-Connecting-Ip": f"10.1.0.{i}"}).status
             for i in range(12)]
    assert codes[:remote.CODE_FREE_TRIES] == [401] * remote.CODE_FREE_TRIES and set(codes[remote.CODE_FREE_TRIES:]) == {429}
    assert keep.get("/api/state").status == 200 and keep.post("/logout").status == 200   # never ended
    r = login(p, headers={"Cookie": known})
    assert r.status == 303, "a known browser is not held up by strangers"
    # forged or unknown marks are strangers
    for c in (f"{remote.KNOWN_COOKIE}=k1.{'A' * 24}.{'0' * 64}", known.replace("k1.", "k2.")):
        assert login(p, headers={"Cookie": c}).status == 429
    # the limit, as stated: a brand-new browser waits while strangers keep guessing
    r = login(p)
    assert r.status == 429 and b"Try again in" in r.body and b"keeps working" in r.body
    st = remote.status()
    assert 0 < st["new_browsers_wait_seconds"] <= remote.CODE_MAX_WAIT


def test_the_wait_grows_and_ends(runner):
    p = runner.port
    bad = wrong_code(remote.code_info()["code"])
    waits = []
    f = state.home() / "remote" / remote.CODE_TRIES
    for _ in range(remote.CODE_FREE_TRIES + 8):
        r = login(p, bad)
        assert r.status == 401
        d = json.loads(f.read_text())
        waits.append(remote._code_wait(d["new"], d["new"]["last"]))
        d["new"]["last"] -= remote.CODE_MAX_WAIT + 1         # the wait passes
        f.write_text(json.dumps(d))
    assert waits[:remote.CODE_FREE_TRIES - 1] == [0.0] * (remote.CODE_FREE_TRIES - 1)
    grown = waits[remote.CODE_FREE_TRIES - 1:]
    assert grown == sorted(grown) and grown[0] == remote.CODE_BASE_WAIT and grown[-1] == remote.CODE_MAX_WAIT
    assert login(p).status == 303                              # the right code works once the wait is over


def test_parallel_guesses_cannot_pass_the_count(runner):
    p = runner.port
    bad = wrong_code(remote.code_info()["code"])
    codes = []
    ts = [threading.Thread(target=lambda: codes.append(login(p, bad).status)) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    # the free tries are checked, then everyone waits; a connection the OS turned away (0) was never a guess
    assert codes.count(401) == remote.CODE_FREE_TRIES and codes.count(429) >= 1
    assert set(codes) <= {401, 429, 0}


def test_an_unreadable_tries_file_reads_as_a_wait_that_ends(runner):
    f = state.home() / "remote" / remote.CODE_TRIES
    f.parent.mkdir(exist_ok=True)
    f.write_text("{not json")
    assert login(runner.port).status == 429
    d = json.loads(f.read_text())
    assert 0 < remote._code_wait(d["new"], time.time()) <= remote.CODE_MAX_WAIT


def test_wrong_codes_are_journalled_without_flooding(runner):
    p = runner.port
    bad = wrong_code(remote.code_info()["code"])
    f = state.home() / "remote" / remote.CODE_TRIES
    for _ in range(30):
        login(p, bad)
        d = json.loads(f.read_text())
        d["new"]["last"] -= remote.CODE_MAX_WAIT + 1           # each one is a real, checked guess
        f.write_text(json.dumps(d))
    assert len(journal("remote_wrong_code")) == 1 and len(journal("remote_code_slowdown")) == 1
    code = remote.code_info()["code"]
    for e in journal():
        assert code not in json.dumps(e) and bad not in json.dumps(e)


# ------------------------------------------------------------------ the journal and the source (item 5)

def test_the_link_is_journalled_and_never_with_a_secret(runner):
    p = runner.port
    r = login(p)
    cookie = cookie_of(r)
    s = Session(p, cookie)
    remote.api_set_passphrase({"new": PASS, "again": PASS})
    s.post("/api/remote/raise", {"level": "full", "passphrase": PASS})
    s.post("/api/remote/lower", {"level": "view"})
    s.post("/logout")
    runner.stop()
    events = [e["event"] for e in journal()]
    for ev in ("remote_link_started", "remote_signed_in", "remote_passphrase_set", "remote_raised",
               "remote_lowered", "remote_signed_out", "remote_link_stopped"):
        assert ev in events, ev
    text = json.dumps(journal())
    assert cookie not in text and cookie.split(".")[2] not in text and PUBLIC not in text
    assert all(e["source"] == "remote" for e in journal() if e["event"].startswith("remote_")
               and e["event"] != "remote_passphrase_set")      # that one is this computer's own page


def test_every_action_over_the_link_carries_source_remote(runner, strategy_factory, no_keychain, monkeypatch):
    from dashboard import deployments
    built = strategy_factory(name="asks-for-news", extra_front="news_check: {before: [live]}\n")
    approve("keys")
    s = Session(runner.port, cookie_of(login(runner.port)))
    s.unlock()
    # a connection the venue accepts, so that adding and removing really happen
    monkeypatch.setattr(trader.adapters, "build", lambda conn, secret: type("A", (), {"check": lambda self: {"balance": 100.0},
                                                             "forget_cached_reads": lambda self: None})())
    monkeypatch.setattr(dash, "finish_setup", lambda *a, **k: {})
    # the practice step checks the link, not the practice run: no price read, so no wait on the network
    monkeypatch.setattr(dash, "_run_practice", lambda *a, **k: {"verdict": "ready"})
    sym = built.markets[0]
    steps = [
        ("/api/activate", {"strategy": built.name, "symbol": sym}),
        ("/api/promote", {"strategy": built.name, "symbol": sym, "to": "paper"}),
        ("/api/connections/add", {"name": "c1", "exchange": "binanceusdm", "testnet": True, "api_key": "AK", "secret": "SS"}),
        ("/api/connections/limits", {"limits": {"max_total_loss_usd": 50}}),
        ("/api/lessons", {"action": "add", "text": "a lesson from the phone"}),
        ("/api/connections/test", {"name": "c1"}),
        ("/api/news-check/answer", {"strategy": built.name, "symbol": sym, "step": "live", "answer": "go", "check": None}),
        ("/api/trade-settings", {"strategy": built.name, "symbol": sym, "connection": "c1", "mode": "ask"}),
        ("/api/stop", {"strategy": built.name, "symbol": sym, "venue": "c1"}),
        ("/api/rules", {"rules": {"sharpe_min": 1.0}}),
        ("/api/profile", {"answers": {"notes": "from the phone"}}),
        ("/api/approvals/decide", {"id": "nope", "approve": False}),
        ("/api/ccxt/install", {}),
        ("/api/version/switch", {"strategy": built.name, "symbol": sym}),
        ("/api/discard", {"strategy": built.name, "symbol": sym}),
        ("/api/deactivate", {"strategy": built.name, "symbol": sym}),
        ("/api/connections/rebaseline", {"name": "c1"}),
        ("/api/accounts/start", {"connection": "c1", "account": "a0", "floor_usd": 5}),
        ("/api/accounts/keep", {"connection": "c1", "account": "a0"}),
        ("/api/accounts/reopen", {"connection": "c1", "account": "a0"}),
        ("/api/accounts/label", {"key": "a0", "label": "x"}),
        ("/api/stop-entries", {"on": True}),
        ("/api/stop-entries", {"on": False}),
        ("/api/connections/remove", {"name": "c1"}),
        ("/api/kill", {"on": True}),
        ("/api/kill", {"on": False}),
        ("/api/practice", {"strategy": built.name, "symbol": sym}),
        ("/api/test-plan/answer", {"plan": "none", "answer": "yes"}),
        ("/api/test-plan/setting", {"mode": "advice"}),
    ]
    assert {p for p, _ in steps} == {r for r, v in remote.POST_RIGHTS.items() if v in remote.ACTION_RIGHTS}
    before_state, before_trades = len(journal()), len(trader.journal(10 ** 6))
    for path, body in steps:
        r = s.post(path, body)
        assert not refused(r), (path, r.body)
    # The line about an action is written after its answer was sent, so the last ones may still be on
    # their way. Wait for as many as there were actions; what they must say is not relaxed.
    end = time.time() + 5
    while time.time() < end and sum(e["event"] == "remote_action" for e in journal()[before_state:]) < len(steps):
        time.sleep(0.02)
    new_state = journal()[before_state:]
    new_trades = trader.journal(10 ** 6)[::-1][before_trades:]
    acted = {e["route"] for e in new_state if e["event"] == "remote_action"}
    assert acted == {p for p, _ in steps}
    for e in new_state + new_trades:
        assert e.get("source") in (None, "remote"), e
    own = {e["event"] for e in new_state + new_trades if e.get("source") == "remote"}
    statuses = {e["route"]: e["status"] for e in new_state if e["event"] == "remote_action"}
    for route in ("/api/activate", "/api/news-check/answer", "/api/trade-settings", "/api/stop", "/api/discard",
                  "/api/connections/add", "/api/connections/remove", "/api/kill", "/api/connections/limits", "/api/connections/rebaseline",
                  "/api/stop-entries", "/api/test-plan/setting"):
        assert statuses[route] == 200, (route, statuses)
    for ev in ("deployment", "connection_added", "connection_removed", "limits_set", "trade_settings",
               "news_answer", "kill_switch", "stop_entries", "floor_rebaselined", "test_plan_setting"):
        assert ev in own, ev
    assert deployments.DASHBOARD == {"source": "dashboard"}   # the local page's own words are unchanged


def test_the_local_page_keeps_source_dashboard(api, built):
    st, _ = api("/api/activate", {"strategy": built.name, "symbol": built.markets[0]})
    assert st == 200
    api("/api/kill", {"on": True})
    assert journal("deployment")[-1]["source"] == "dashboard"
    assert trader.journal(5)[0]["source"] == "dashboard"


def test_remote_is_a_reserved_name_and_never_an_agent():
    assert "remote" in state.RESERVED_AGENT_NAMES and state.valid_agent_name("Remote") is None
    desk = (dash.STATIC / "desk.js").read_text()
    # isClaudeAction (now actorOf-based in #166) still excludes the user's own hand over the link,
    # so a remote action is never credited to an agent in the feed
    assert '!== "remote"' in desk.split("export const isClaudeAction", 1)[1].split("};", 1)[0]
    assert 'if (s === "remote") return {name: "Remote link"' in desk


# ------------------------------------------------------------------ the local page (item 6)

def _local(api_port_token, path, body, browser=True):
    port, token = api_port_token
    h = {"X-Opentradingagents-Token": token}
    if browser:
        h["Origin"] = f"http://127.0.0.1:{port}"
    return call(port, "POST", path, body=body, headers=h)


@pytest.fixture
def local():
    from http.server import ThreadingHTTPServer
    live = dash.Live(state.load_config())
    handler = type("H", (dash._Handler,), {"live": live, "token": "tok", "port": 0, "bind_host": "127.0.0.1"})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield (handler.port, "tok")
    srv.shutdown()
    srv.server_close()


def test_the_local_page_sets_raises_lowers_and_ends_sessions(local, runner):
    port, _ = local
    st = call(port, "GET", "/api/state").json()["remote_link"]
    assert st["on"] is True and st["level"] == "read" and st["passphrase"]["set"] is False
    assert {"open_sessions", "unlocked_sessions", "above_approved", "config", "approved", "link", "risk",
            "new_browsers_wait_seconds"} <= set(st)
    assert _local(local, "/api/remote/passphrase", {"new": PASS, "again": PASS}, browser=False).status == 403
    assert _local(local, "/api/remote/passphrase", {"new": PASS, "again": PASS}).status == 200
    assert call(port, "POST", "/api/remote/raise", body={"level": "full", "passphrase": PASS},
                headers={"Origin": "x"}).status == 403                # the page token is still needed
    r = _local(local, "/api/remote/raise", {"level": "full", "passphrase": PASS})
    assert r.status == 200 and r.json()["level"] == "full" and "unlocked" not in r.json()
    assert _local(local, "/api/remote/unlock", {"passphrase": PASS}).status == 400
    s = Session(runner.port, cookie_of(login(runner.port)))
    s.unlock()
    st = call(port, "GET", "/api/state").json()["remote_link"]
    assert st["open_sessions"] == 1 and st["unlocked_sessions"] == 1
    r = _local(local, "/api/remote/lower", {"level": "view"}, browser=False)
    assert r.status == 200 and r.json()["level"] == "view" and r.json()["unlocked_sessions"] == 0
    r = _local(local, "/api/remote/end-sessions", {}, browser=False)
    assert r.status == 200 and r.json()["ended_sessions"] == 1 and s.get("/api/state").status == 401
    assert journal("remote_sessions_ended")[-1]["source"] == "dashboard"
    assert journal("remote_raised")[-1]["source"] == "dashboard"


def test_a_page_opened_from_another_computer_is_not_this_computers_page(local, runner, monkeypatch):
    """With --host 0.0.0.0 the same page answers other computers, with no sign-in. It may not first
    set or clear the passphrase there: that would hand the link to anyone on the network."""
    real = dash._Handler._remote_route
    monkeypatch.setattr(dash._Handler, "_remote_route", lambda self, *a, **k: (
        setattr(self, "client_address", ("192.0.2.7", 50000)), real(self, *a, **k))[1])
    r = _local(local, "/api/remote/passphrase", {"new": OTHER, "again": OTHER})
    assert r.status == 403 and not remote.passphrase_info()["set"]
    approve("full")
    assert _local(local, "/api/remote/clear-passphrase", {}).status == 403
    assert remote.passphrase_info()["set"] and remote.ceiling()["level"] == "full"


def test_without_remote_the_local_state_changes_nothing_on_disk(local):
    st = call(local[0], "GET", "/api/state").json()["remote_link"]
    assert st["on"] is False and st["level"] == "read"
    assert not (state.home() / "remote").exists()


# ------------------------------------------------------------------ the tunnel dies with the dashboard (item 9)

KEEPER = """
import sys, time
sys.path.insert(0, {repo!r})
from dashboard import remote
t = remote.Tunnel(1, exe=sys.argv[1], wait=10)
assert t.start()
print(t.proc.pid, t.child_pid, flush=True)
time.sleep(120)
"""


def _gone(pid, seconds=10.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not remote._alive(pid):
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(sys.platform == "win32", reason="kill -9 is a POSIX signal")
def test_the_tunnel_stops_when_the_dashboard_is_killed_with_sigkill(fake_cloudflared, tmp_path):
    import signal
    exe, _ = fake_cloudflared
    script = tmp_path / "keeper.py"
    script.write_text(KEEPER.format(repo=str(dash.HTML.parents[1])))
    p = subprocess.Popen([sys.executable, str(script), str(exe)], stdout=subprocess.PIPE, text=True)
    guard = child = None
    try:
        guard, child = (int(x) for x in p.stdout.readline().split())
        assert remote._alive(guard) and remote._alive(child)
        os.kill(p.pid, signal.SIGKILL)                       # the dashboard dies with no chance to clean up
        p.wait(5)
        assert _gone(child), "cloudflared outlived a SIGKILLed dashboard"
        assert _gone(guard)
    finally:
        for pid in (child, guard):
            if pid and remote._alive(pid):
                os.kill(pid, signal.SIGKILL)
        if p.poll() is None:
            p.kill()


@pytest.mark.skipif(sys.platform == "win32", reason="kill -9 is a POSIX signal")
def test_the_tunnel_stops_when_its_guard_is_killed_and_the_guard_when_the_tunnel_ends(fake_cloudflared):
    import signal
    for victim in ("guard", "tunnel"):
        live = dash.Live(state.load_config())
        r = remote.Runner(live, dash._Handler, 0, tunnel=True)
        r.tunnel_wait = 5.0
        r.start()
        try:
            guard, child = r.tunnel.proc.pid, r.tunnel.child_pid
            os.kill(guard if victim == "guard" else child, signal.SIGKILL)
            assert _gone(child), victim
            deadline = time.time() + 5
            while time.time() < deadline and remote.status()["tunnel_running"] is not False:
                time.sleep(0.1)
            assert remote.status()["tunnel_running"] is False, victim
            assert r.tunnel.proc.poll() is not None, victim
        finally:
            r.stop()


def test_this_computers_page_hears_of_a_sign_in_or_a_changed_right_within_one_pass(runner):
    """The banner is how the user notices that someone got in, so it cannot wait for the page's
    own refresh once a minute. A change from the command line counts too."""
    live, sent = runner.handler.live, []
    live.publish = lambda ev, payload: sent.append((ev, payload))
    live._poll_watched_files()          # what the page was told at the start
    sent.clear()

    def told():
        live._poll_watched_files()
        links = [p["remote_link"] for ev, p in sent if ev == "state"]
        sent.clear()
        return links

    assert told() == []                 # nothing changed: the page is left alone
    remote.sign_in(remote.code_info()["code"])
    assert [x["open_sessions"] for x in told()] == [1]
    approve("view")
    assert [x["level"] for x in told()] == ["view"]
    remote.lower_from_cli("read", None, "agent")
    assert [x["level"] for x in told()] == ["read"]
    remote.end_all_sessions("dashboard")
    assert [x["open_sessions"] for x in told()] == [0]
    assert told() == []


def test_the_code_page_does_not_promise_a_right_the_link_may_not_have():
    """The link starts read only, so the page may not say that everyone who signs in can stop
    trading; and a stranger is not told which level is set."""
    page = remote.login_page().decode()
    assert "Stop all trading" not in page and "read only" not in page
    assert "Full control also needs your passphrase" in page


def test_how_much_to_make_is_not_set_over_the_link(runner):
    approve("keys")
    s = Session(runner.port, cookie_of(login(runner.port)))
    s.unlock()
    r = s.post("/api/profile", {"answers": {"notes": "x", "goal_make_usd": 500}})
    assert r.status == 403 and b"on the computer" in r.body and not {"goal_make_usd", "notes"} & set(state.profile())
    assert s.post("/api/profile", {"answers": {"notes": "x"}}).status == 200
