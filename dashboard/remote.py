"""Remote access: see the dashboard from another device, behind a rotating access code.

Off unless ``opentradingagents dashboard --remote`` is run. Then a SECOND listener starts on its
own loopback port (default 8766), served by the same process. The normal listener on 8765 is
not changed. A tunnel (cloudflared, or any HTTPS tunnel, or a private network such as
Tailscale) points at 8766, never at 8765.

Every request on the remote port needs a session, whatever its Host or client address. Tunnel
traffic arrives from loopback and a tunnel can rewrite Host, so "looks local" never skips the
code. Without a session only the code page and 401 answers are served: no dashboard HTML,
script, API data or page token.

What a signed-in session may do is read from the config on EVERY request, so tightening it
applies at once to sessions already open:

- ``remote.access: view`` (the default): see everything, and switch the kill switch ON.
  Every other action is refused.
- ``remote.access: full``: everything the local page can do, except entering keys.
- ``remote.allow_keys: true`` (only together with ``full``): also connect an exchange with
  its keys through the link.

Rights are an allowlist on the server (``POST_RIGHTS`` / ``GET_RIGHTS``). A route that is not
listed there is refused at every level, so a route added to the dashboard later stays shut on
the remote link until someone decides what it is.

The code: 8 digits, HMAC-SHA256 over a 10-minute window with a random secret kept in an
owner-only file. The current and the previous window are accepted. It is never written to a
log, a URL, an error or the journal; ``opentradingagents access-code`` prints it.
"""
import gzip
import hashlib
import hmac
import html
import json
import os
import re
import secrets as pysecrets
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer
from typing import Dict, List, Optional, Tuple

from . import state

DEFAULT_PORT = 8766
WINDOW_SECONDS = 600            # the code changes every 10 minutes
DIGITS = 8
SESSION_SECONDS = 12 * 3600     # a signed-in browser stays signed in for 12 hours
MAX_FAILS = 5                   # wrong codes allowed ...
FAIL_WINDOW = 600               # ... within 10 minutes, counted for everyone at once
LOCK_SECONDS = 900              # then code entry pauses for 15 minutes
MAX_SESSIONS = 20               # the oldest session is ended past this many
COOKIE = "__Host-ota_session"
LOGIN_BODY_MAX = 512            # bytes a request without a session may send
BODY_MAX = 256 * 1024           # bytes a signed-in request may send
TIMEOUT_SECONDS = 20            # a socket that sends nothing for this long is closed
MAX_CONNECTIONS = 64            # open connections at once on the remote port
POLL_SNAPSHOT_SECONDS = 2.0     # remote pages poll; one snapshot serves them all this long

ACCESS_LEVELS = ("view", "full")

# ------------------------------------------------------------------ route rights
#
# "view": any signed-in session.   "stop": view may only switch the kill switch ON.
# "full": needs remote.access full.   "keys": needs full AND remote.allow_keys.
# "never": refused on the remote link at every level.
# Anything not listed: refused at every level (fail closed).

POST_RIGHTS: Dict[str, str] = {
    "/api/kill": "stop",
    "/api/activate": "full",
    "/api/deactivate": "full",
    "/api/connections/test": "full",
    "/api/connections/remove": "full",
    "/api/connections/limits": "full",
    "/api/promote": "full",
    "/api/stop": "full",
    "/api/discard": "full",
    "/api/profile": "full",
    "/api/rules": "full",
    "/api/trade-settings": "full",
    "/api/approvals/decide": "full",
    # takes and stores an exchange key
    "/api/connections/add": "keys",
    # installs exchange support, which is only ever needed to enter keys for a CCXT venue
    "/api/ccxt/install": "keys",
}

GET_RIGHTS: Dict[str, str] = {
    "/": "view",
    "/index.html": "view",
    "/manifest.webmanifest": "view",
    "/static/": "view",            # prefix: the page's own scripts, styles and logos
    "/icon.svg": "view",
    "/api/state": "view",
    "/api/deployments": "view",
    "/api/library": "view",
    "/api/library/item": "view",
    "/api/library/families": "view",
    "/api/library/image": "view",
    "/api/profile": "view",
    "/api/desk/scorecards": "view",
    "/api/paper": "view",
    "/api/paper/detail": "view",
    "/api/review/latest": "view",
    "/api/strategy": "view",
    "/api/stages": "view",
    "/api/runs": "view",
    "/api/exchanges": "view",
    "/api/connections/setup": "view",   # a balance read for the Finish setup card, never an order
    # The event stream: tunnels such as Cloudflare quick tunnels hold it back, and each one
    # keeps a thread open. Remote pages poll /api/state instead.
    "/api/events": "never",
}

SAYS = {"view": "Remote: view and stop", "full": "Remote: full control",
        "keys": "Remote: full control and keys"}

REFUSED_VIEW = ("The remote link is set to view and stop: you can see everything and press "
                "Stop all trading, nothing else. To do more from here, ask your agent to switch "
                "the remote link to full control.")
REFUSED_RESUME = ("The remote link can stop trading but not resume it. Resume on the computer "
                  "that runs the dashboard, or ask your agent to switch the remote link to full control.")
REFUSED_KEYS = ("Exchange keys cannot be entered through the remote link. Type them into the "
                "dashboard on the computer that runs it. Ask your agent for the safe ways to do that.")
REFUSED_UNKNOWN = "This action is not available through the remote link."
REFUSED_STREAM = "The live stream is off on the remote link. The page checks for news every few seconds instead."


class RemoteError(ValueError):
    """A plain refusal the CLI prints as its error."""


# ------------------------------------------------------------------ files

_lock = threading.RLock()


def folder():
    """Owner-only folder for the remote secrets and state, inside the app home."""
    d = state.home() / "remote"
    d.mkdir(mode=0o700, exist_ok=True)
    try:
        if d.stat().st_mode & 0o077:
            os.chmod(str(d), 0o700)
    except OSError:
        pass
    return d


def _write_private(path, text: str) -> None:
    tmp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(str(tmp), str(path))


def _secret(name: str) -> bytes:
    """A random 32-byte secret kept in an owner-only file, made on first use."""
    p = folder() / name
    with _lock:
        try:
            raw = p.read_text().strip()
            if re.fullmatch(r"[0-9a-f]{64}", raw):
                if p.stat().st_mode & 0o077:
                    os.chmod(str(p), 0o600)
                return bytes.fromhex(raw)
        except FileNotFoundError:
            pass
        value = pysecrets.token_bytes(32)
        _write_private(p, value.hex())
        return value


def page_token() -> str:
    """The remote page's own action token, separate from the local page's, so a remote
    session never learns a token that works on the local listener."""
    return _secret("page-token").hex()


def _read(name: str, default):
    p = folder() / name
    try:
        return json.loads(p.read_text())
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ settings

def settings(cfg: Optional[Dict] = None) -> Dict:
    """The rights in force now. Anything unexpected in the file reads as the strictest."""
    cfg = cfg if cfg is not None else state.load_config()
    r = cfg.get("remote") or {}
    if not isinstance(r, dict):
        r = {}
    access = r.get("access") if r.get("access") in ACCESS_LEVELS else "view"
    keys = access == "full" and r.get("allow_keys") is True
    try:
        port = int(r.get("port") or DEFAULT_PORT)
    except (TypeError, ValueError):
        port = DEFAULT_PORT
    host = r.get("public_host") if isinstance(r.get("public_host"), str) else None
    return {"access": access, "allow_keys": keys, "port": port, "public_host": host or None}


def level(s: Dict) -> str:
    return "keys" if s["allow_keys"] else s["access"]


def says(s: Dict) -> str:
    return SAYS[level(s)]


CONFIRM_FULL = ("Full control lets anyone with the link and a current code do everything this "
                "dashboard can do: place and approve orders, send strategies to real money, change "
                "limits and resume trading. Confirm with the user in the chat, then re-run with --confirm-full.")
CONFIRM_KEYS = ("Keys over the link lets anyone with the link and a current code type exchange keys "
                "into the page. The keys pass through the tunnel company's servers on the way, and "
                "are stored on this computer. Confirm with the user in the chat, then re-run with --confirm-keys.")


def set_rights(access: Optional[str] = None, allow_keys: Optional[bool] = None,
               confirm_full: bool = False, confirm_keys: bool = False) -> Dict:
    """Change what a remote session may do. Loosening needs its confirm flag; tightening never
    does. Going back to view also switches keys off, so a later switch to full never brings
    keys back on by itself."""
    cur = settings()
    if access is not None and access not in ACCESS_LEVELS:
        raise RemoteError(f"access must be one of {', '.join(ACCESS_LEVELS)}")
    new_access = access or cur["access"]
    new_keys = cur["allow_keys"] if allow_keys is None else bool(allow_keys)
    if new_access == "view":
        if allow_keys:
            raise RemoteError("Keys over the link need full control first. Ask the user about "
                              "full control, then set --access full --confirm-full with --keys on.")
        new_keys = False
    if new_access == "full" and cur["access"] != "full" and not confirm_full:
        raise RemoteError(CONFIRM_FULL)
    if new_keys and not cur["allow_keys"] and not confirm_keys:
        raise RemoteError(CONFIRM_KEYS)
    state.set_config_path("remote.access", new_access)
    state.set_config_path("remote.allow_keys", new_keys)
    return settings()


# ------------------------------------------------------------------ the code

def code_for(window: int, secret: Optional[bytes] = None) -> str:
    secret = secret if secret is not None else _secret("code-secret")
    mac = hmac.new(secret, struct.pack(">Q", window), hashlib.sha256).digest()
    off = mac[-1] & 0x0F
    n = struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF
    return str(n % 10 ** DIGITS).zfill(DIGITS)


def check_code(entered: str, now: Optional[float] = None) -> bool:
    """True for the current or the previous window's code. Both are always compared, in
    constant time, so the answer takes the same time whichever one matched."""
    now = time.time() if now is None else now
    clean = re.sub(r"[\s-]", "", entered or "")[:32]
    w = int(now // WINDOW_SECONDS)
    secret = _secret("code-secret")
    ok = False
    for win in (w, w - 1):
        ok |= hmac.compare_digest(clean.encode(), code_for(win, secret).encode())
    return ok and len(clean) == DIGITS


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def code_info(now: Optional[float] = None) -> Dict:
    now = time.time() if now is None else now
    w = int(now // WINDOW_SECONDS)
    changes = (w + 1) * WINDOW_SECONDS
    return {"code": code_for(w), "changes_at": _iso(changes),
            "changes_in_seconds": int(changes - now),
            "works_until": _iso(changes + WINDOW_SECONDS)}


# ------------------------------------------------------------------ wrong-code lockout

def lock_state(now: Optional[float] = None) -> Dict:
    """Wrong codes so far and any pause. One count for every visitor: a tunnel can give one
    visitor a new address on each request. A file that cannot be read reads as locked."""
    now = time.time() if now is None else now
    d = _read("lockout.json", {"fails": [], "locked_until": 0})
    if not isinstance(d, dict) or not isinstance(d.get("fails"), list):
        d = {"fails": [], "locked_until": now + LOCK_SECONDS}
        _write_private(folder() / "lockout.json", json.dumps(d))
    fails = [f for f in d["fails"] if isinstance(f, (int, float)) and now - f < FAIL_WINDOW]
    until = d.get("locked_until") if isinstance(d.get("locked_until"), (int, float)) else now + LOCK_SECONDS
    return {"fails": fails, "locked_until": until if until > now else 0}


def record_fail(now: Optional[float] = None) -> Dict:
    now = time.time() if now is None else now
    with _lock:
        s = lock_state(now)
        fails = s["fails"] + [now]
        until = s["locked_until"]
        if len(fails) >= MAX_FAILS:
            until, fails = now + LOCK_SECONDS, []
        _write_private(folder() / "lockout.json", json.dumps({"fails": fails, "locked_until": until}))
        return {"tries_left": MAX_FAILS - len(fails) if not until else 0, "locked_until": until}


def clear_fails() -> None:
    with _lock:
        _write_private(folder() / "lockout.json", json.dumps({"fails": [], "locked_until": 0}))


# ------------------------------------------------------------------ sessions

def _sessions() -> Dict[str, int]:
    d = _read("sessions.json", {})
    if not isinstance(d, dict):
        return {}   # unreadable: nobody is signed in
    return {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, int)}


def _sign(exp: int, nonce: str) -> str:
    return hmac.new(_secret("cookie-key"), f"v1.{exp}.{nonce}".encode(), hashlib.sha256).hexdigest()


def new_session(now: Optional[float] = None) -> str:
    """Start a session and return its cookie value: expiry and nonce, signed."""
    now = int(time.time() if now is None else now)
    exp = now + SESSION_SECONDS
    nonce = pysecrets.token_urlsafe(18)
    with _lock:
        live = {k: v for k, v in _sessions().items() if v > now}
        live[nonce] = exp
        if len(live) > MAX_SESSIONS:
            live = dict(sorted(live.items(), key=lambda kv: kv[1])[-MAX_SESSIONS:])
        _write_private(folder() / "sessions.json", json.dumps(live))
    return f"v1.{exp}.{nonce}.{_sign(exp, nonce)}"


_COOKIE_RE = re.compile(r"v1\.(\d{1,12})\.([A-Za-z0-9_-]{16,64})\.([0-9a-f]{64})")


def session_nonce(value: str, now: Optional[float] = None) -> Optional[str]:
    """The nonce of a valid, unexpired, still-registered session, else None."""
    now = time.time() if now is None else now
    m = _COOKIE_RE.fullmatch(value or "")
    if not m:
        return None
    exp, nonce, sig = int(m.group(1)), m.group(2), m.group(3)
    if not hmac.compare_digest(sig, _sign(exp, nonce)):
        return None
    if not (now < exp <= now + SESSION_SECONDS + 60):
        return None
    return nonce if _sessions().get(nonce) == exp else None


def end_session(nonce: str) -> None:
    with _lock:
        live = _sessions()
        live.pop(nonce, None)
        _write_private(folder() / "sessions.json", json.dumps(live))


def end_all_sessions() -> int:
    with _lock:
        n = len([v for v in _sessions().values() if v > time.time()])
        _write_private(folder() / "sessions.json", "{}")
    return n


def open_sessions() -> int:
    now = time.time()
    return len([v for v in _sessions().values() if v > now])


# ------------------------------------------------------------------ status (no secrets)

def write_status(**fields) -> None:
    _write_private(folder() / "status.json", json.dumps({**fields, "pid": os.getpid()}))


def clear_status() -> None:
    try:
        d = _read("status.json", {}) or {}
        if d.get("pid") == os.getpid():
            (folder() / "status.json").unlink()
    except OSError:
        pass


def status() -> Dict:
    """Whether remote access is running now, its link and its rights. Never the code."""
    s = settings()
    d = _read("status.json", {}) or {}
    running = False
    pid = d.get("pid")
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, 0)
            running = True
        except (OSError, ProcessLookupError):
            running = False
    lk = lock_state()
    return {"running": running, "link": d.get("link") if running else None,
            "listener": d.get("listener") if running else None,
            "access": s["access"], "allow_keys": s["allow_keys"], "says": says(s),
            "open_sessions": open_sessions(),
            "code_entry_paused_until": _iso(lk["locked_until"]) if lk["locked_until"] else None}


# ------------------------------------------------------------------ rights check

def post_allowed(path: str, body: Dict, s: Dict) -> Tuple[bool, str]:
    right = POST_RIGHTS.get(path)
    lvl = level(s)
    if right is None or right == "never":
        return False, REFUSED_UNKNOWN
    if right == "stop":
        if lvl != "view" or (isinstance(body, dict) and body.get("on") is True):
            return True, ""
        return False, REFUSED_RESUME
    if lvl == "view":
        return False, REFUSED_VIEW
    if right == "full":
        return True, ""
    if right == "keys":
        return (True, "") if lvl == "keys" else (False, REFUSED_KEYS)
    return False, REFUSED_UNKNOWN


def get_allowed(path: str) -> Tuple[bool, str]:
    right = GET_RIGHTS.get(path)
    if right is None and path.startswith("/static/"):
        right = GET_RIGHTS["/static/"]
    if right == "view":
        return True, ""
    if path == "/api/events":
        return False, REFUSED_STREAM
    return False, REFUSED_UNKNOWN


# ------------------------------------------------------------------ the code page

def login_page(message: str = "", tone: str = "") -> bytes:
    note = f'<p class="msg {tone}" role="alert">{html.escape(message)}</p>' if message else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Open Trading Agents</title>
<style>
:root{{color-scheme:dark}}
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;
background:#0b0b0c;color:#ececee;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
.card{{width:100%;max-width:380px;background:#141416;border:1px solid #26262a;border-radius:14px;padding:28px}}
h1{{font-size:18px;font-weight:600;margin:0 0 6px;letter-spacing:-.01em}}
.brand{{font-size:12px;color:#8b8b93;margin:0 0 18px;text-transform:uppercase;letter-spacing:.06em}}
p{{margin:0 0 14px;color:#b4b4bb}}
label{{display:block;font-size:13px;color:#8b8b93;margin:0 0 6px}}
input{{width:100%;font:600 22px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.18em;
padding:12px 14px;border-radius:10px;border:1px solid #33333a;background:#0b0b0c;color:#ececee;text-align:center}}
input:focus{{outline:2px solid #5b8cff;outline-offset:1px;border-color:transparent}}
button{{width:100%;margin-top:14px;font:600 15px/1 inherit;padding:13px;border-radius:10px;border:0;
background:#5b8cff;color:#fff;cursor:pointer}}
.msg{{border-radius:10px;padding:10px 12px;font-size:13.5px;background:#1c1c20;color:#ececee}}
.msg.bad{{background:#2a1517;color:#ffb4b4}}
.msg.wait{{background:#2a2312;color:#ffd98a}}
.foot{{font-size:12.5px;color:#8b8b93;margin:16px 0 0}}
</style></head><body>
<main class="card">
<p class="brand">Open Trading Agents</p>
<h1>Enter your access code</h1>
<p>This dashboard is private. Ask your agent for the current code. It has 8 digits and changes every 10 minutes.</p>
{note}
<form method="post" action="/login" autocomplete="off">
<label for="code">Access code</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="12"
 pattern="[0-9 \\-]*" required autofocus aria-describedby="foot">
<button type="submit">Open the dashboard</button>
</form>
<p class="foot" id="foot">Once you are in, this browser stays signed in for 12 hours.</p>
</main></body></html>""".encode()


LOGIN_CSP = ("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
             "frame-ancestors 'none'; base-uri 'none'")


# ------------------------------------------------------------------ the listener

def make_handler(base, live, port: int, public_host: Optional[str]):
    """The remote handler: the dashboard's own handler behind the session gate."""

    class RemoteHandler(base):
        timeout = TIMEOUT_SECONDS
        remote = True
        _snap = [0.0, None]
        _snap_lock = threading.Lock()

        # ---- framing: refuse anything a proxy and this server could read differently
        def _frame_ok(self, method: str) -> bool:
            # one handler object serves every request on a kept-alive connection: reset
            self._body, self._want, self._csp_sent = b"", 0, False
            if self.headers.get_all("Transfer-Encoding"):
                return self._refuse(400, "chunked bodies are not accepted here")
            lens = self.headers.get_all("Content-Length") or []
            if len(lens) > 1:
                return self._refuse(400, "one Content-Length only")
            n = 0
            if lens:
                if not re.fullmatch(r"\d{1,9}", lens[0].strip()):
                    return self._refuse(400, "bad Content-Length")
                n = int(lens[0].strip())
            if method == "GET":
                return True if n == 0 else self._refuse(400, "a GET has no body")
            self._want = n
            return True

        def _read_body(self, cap: int) -> bool:
            n = getattr(self, "_want", 0)
            if n > cap:
                return self._refuse(413, "request too large")
            data = self.rfile.read(n) if n else b""
            if len(data) != n:
                self.close_connection = True
                return False
            self._body = data
            return True

        def _body_bytes(self) -> bytes:
            return self._body

        def _refuse(self, code: int, msg: str) -> bool:
            self.close_connection = True
            self._json(code, {"error": msg})
            return False

        # ---- who is asking
        def _host_ok(self) -> bool:
            hosts = self.headers.get_all("Host") or []
            if len(hosts) != 1:
                return False
            host = hosts[0].strip().lower()
            ok = {f"127.0.0.1:{self.port}", f"localhost:{self.port}", f"[::1]:{self.port}"}
            ph = (type(self).public_host or "").lower()
            if ph:
                ok |= {ph} if ":" in ph else {ph, ph + ":443"}
            return host in ok

        def _origins(self) -> set:
            out = {f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}", f"http://[::1]:{self.port}"}
            ph = (type(self).public_host or "").lower()
            if ph:
                out |= {f"https://{ph}"} | ({f"https://{ph}:443"} if ":" not in ph else set())
            return out

        def _origin_ok(self) -> bool:
            origin = self.headers.get_all("Origin") or []
            if len(origin) > 1:
                return False
            if origin and origin[0].strip().lower() not in self._origins():
                return False
            return (self.headers.get("Sec-Fetch-Site") or "same-origin") in ("same-origin", "none")

        def _cookie_values(self) -> List[str]:
            out = []
            for header in self.headers.get_all("Cookie") or []:
                for part in header.split(";"):
                    k, _, v = part.strip().partition("=")
                    if k == COOKIE:
                        out.append(v.strip())
            return out

        def _session(self) -> Optional[str]:
            for v in self._cookie_values()[:4]:
                n = session_nonce(v)
                if n:
                    return n
            return None

        # ---- responses
        def end_headers(self):
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            # not no-referrer: under that policy a browser sends "Origin: null" on a form post,
            # and the login's Origin check would refuse the real page
            self.send_header("Referrer-Policy", "same-origin")
            if not getattr(self, "_csp_sent", False):
                self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            super().end_headers()

        def _send(self, code: int, body: bytes, ctype: str, extra: Optional[List[Tuple[str, str]]] = None) -> None:
            gz = len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "")
            if gz:
                body = gzip.compress(body, 5)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            for k, v in extra or []:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _bytes(self, code: int, body: bytes, ctype: str) -> None:
            self._send(code, body, ctype)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, default=str).encode(), "application/json")

        def _login_page(self, code: int, message: str = "", tone: str = "", extra=None) -> None:
            self._csp_sent = True
            self._send(code, login_page(message, tone), "text/html; charset=utf-8",
                       [("Content-Security-Policy", LOGIN_CSP)] + list(extra or []))

        def _page_html(self) -> bytes:
            s = settings()
            meta = html.escape(json.dumps({"access": s["access"], "allow_keys": s["allow_keys"], "says": says(s)}))
            return super()._page_html().replace(
                b"</head>", f'<meta name="opentradingagents-remote" content="{meta}">\n</head>'.encode(), 1)

        def _remote_info(self) -> Dict:
            s = settings()
            return {"access": s["access"], "allow_keys": s["allow_keys"], "says": says(s),
                    "poll_seconds": 4}

        # ---- GET
        def do_GET(self):
            if not self._frame_ok("GET"):
                return
            if not self._host_ok():
                return self._refuse(403, "forbidden")
            path = urllib.parse.urlparse(self.path).path
            if self._session() is None:
                if path == "/":
                    if (self.headers.get("Sec-Fetch-Site") or "") == "cross-site":
                        # Opened from a link in another site or app: a strict cookie is not
                        # sent on that first visit. Reload once from this page itself, which
                        # does send it, so a signed-in browser is not asked for a new code.
                        self._csp_sent = True
                        return self._send(200, b'<!DOCTYPE html><meta http-equiv="refresh" content="0">',
                                          "text/html; charset=utf-8",
                                          [("Content-Security-Policy", LOGIN_CSP)])
                    return self._login_page(200)
                return self._json(401, {"error": "sign in first"})
            ok, why = get_allowed(path)
            if not ok:
                return self._json(403, {"error": why, "remote_refused": True})
            if path == "/api/state":
                cls = type(self)
                with cls._snap_lock:
                    if cls._snap[1] is None or time.time() - cls._snap[0] > POLL_SNAPSHOT_SECONDS:
                        cls._snap[:] = [time.time(), self.live.snapshot()]
                    snap = cls._snap[1]
                return self._json(200, {**snap, "remote": self._remote_info()})
            return super().do_GET()

        # ---- POST
        def do_POST(self):
            if not self._frame_ok("POST"):
                return
            if not self._host_ok() or not self._origin_ok():
                return self._refuse(403, "forbidden")
            path = urllib.parse.urlparse(self.path).path
            nonce = self._session()
            if not self._read_body(BODY_MAX if nonce else LOGIN_BODY_MAX):
                return
            if path == "/login":
                return self._login()
            if nonce is None:
                return self._json(401, {"error": "sign in first"})
            if path == "/logout":
                if not self._token_ok():
                    return self._refuse(403, "this page is out of date. Reload it and try again")
                end_session(nonce)
                return self._send(200, b'{"ok": true}', "application/json",
                                  [("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict")])
            if not self._token_ok():
                return self._refuse(403, "this page is out of date. Reload the dashboard page and try again")
            try:
                body = json.loads(self._body or b"{}")
            except ValueError:
                return self._json(400, {"error": "the request was not readable"})
            ok, why = post_allowed(path, body, settings())
            if not ok:
                return self._json(403, {"error": why, "remote_refused": True})
            type(self)._snap[:] = [0.0, None]
            super().do_POST()
            type(self)._snap[:] = [0.0, None]

        def _login(self):
            # One code check at a time, for everyone: parallel guesses cannot slip past the count.
            with _lock:
                return self._login_locked()

        def _login_locked(self):
            now = time.time()
            lk = lock_state(now)["locked_until"]
            if lk:
                mins = max(1, int((lk - now + 59) // 60))
                return self._login_page(429, f"Too many wrong codes. Code entry is paused for {mins} more "
                                             f"minute{'s' if mins != 1 else ''}. Anyone already signed in keeps working.",
                                        "wait")
            try:
                form = urllib.parse.parse_qs(self._body.decode("utf-8", "replace"), max_num_fields=4)
            except ValueError:
                form = {}
            entered = (form.get("code") or [""])[0]
            if check_code(entered, now):
                clear_fails()
                cookie = new_session(now)
                self._csp_sent = True
                return self._send(303, b"", "text/plain", [
                    ("Location", "/"),
                    ("Set-Cookie", f"{COOKIE}={cookie}; Path=/; Max-Age={SESSION_SECONDS}; "
                                   f"HttpOnly; Secure; SameSite=Strict")])
            r = record_fail(now)
            if r["locked_until"]:
                return self._login_page(429, "Too many wrong codes. Code entry is paused for 15 minutes. "
                                             "Anyone already signed in keeps working.", "wait")
            left = r["tries_left"]
            return self._login_page(401, f"That code did not work. {left} more tr{'ies' if left != 1 else 'y'} "
                                         f"before code entry pauses for 15 minutes.", "bad")

    RemoteHandler.live = live
    RemoteHandler.token = page_token()
    RemoteHandler.port = port
    RemoteHandler.bind_host = "127.0.0.1"
    RemoteHandler.public_host = public_host
    return RemoteHandler


class RemoteServer(ThreadingHTTPServer):
    """At most MAX_CONNECTIONS open at once; past that a new one is closed straight away."""
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, addr, handler):
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(addr, handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        import sys
        if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, TimeoutError)):
            super().handle_error(request, client_address)


# ------------------------------------------------------------------ the tunnel

MISSING_TUNNEL = ("cloudflared is not installed, so no public link was made: install it from "
                  "https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/ "
                  "and start again, or point any other HTTPS tunnel or a private network such as "
                  "Tailscale at {listener} and start again with --public-host <its host name>.")

_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


class Tunnel:
    """A cloudflared quick tunnel this process started, and only that one. Nothing is ever
    downloaded: an installed cloudflared is used, or none."""

    def __init__(self, port: int, exe: Optional[str] = None, wait: float = 25.0):
        self.port, self.wait = port, wait
        self.exe = exe or shutil.which("cloudflared")
        self.proc: Optional[subprocess.Popen] = None
        self.url: Optional[str] = None
        self.protocol: Optional[str] = None

    def start(self) -> Optional[str]:
        if not self.exe:
            return None
        for protocol in (None, "http2"):
            url = self._try(protocol)
            if url:
                self.url, self.protocol = url, protocol or "default"
                return url
        return None

    def _try(self, protocol: Optional[str]) -> Optional[str]:
        cmd = [self.exe, "tunnel", "--no-autoupdate"]
        if protocol:
            cmd += ["--protocol", protocol]
        cmd += ["--url", f"http://127.0.0.1:{self.port}"]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.PIPE, text=True, bufsize=1)
        found: Dict[str, object] = {"url": None, "up": False}
        ready = threading.Event()

        def read(proc=self.proc):
            for line in proc.stderr:   # keep draining for as long as it runs; never printed
                m = _URL_RE.search(line)
                if m and not found["url"]:
                    found["url"] = m.group(0)
                if "Registered tunnel connection" in line:
                    found["up"] = True
                if found["url"] and found["up"]:
                    ready.set()
            ready.set()

        threading.Thread(target=read, daemon=True).start()
        ready.wait(self.wait)
        if found["url"] and found["up"] and self.proc.poll() is None:
            return str(found["url"])
        self.stop()
        return None

    def stop(self) -> None:
        p, self.proc = self.proc, None
        if p is None or p.poll() is not None:
            return
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(5)


def clean_public_host(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    v = value.strip().lower()
    v = re.sub(r"^https?://", "", v).rstrip("/")
    if not re.fullmatch(r"[a-z0-9.-]+(:\d{1,5})?|\[[0-9a-f:]+\](:\d{1,5})?", v):
        raise RemoteError("--public-host takes a host name such as mybox.example.ts.net, without a path")
    return v


class Runner:
    """The remote listener and its tunnel, for the life of one dashboard process."""

    def __init__(self, live, base_handler, port: int, public_host: Optional[str] = None,
                 tunnel: bool = True):
        self.port = port
        self.listener = f"http://127.0.0.1:{port}"
        self.handler = make_handler(base_handler, live, port, clean_public_host(public_host))
        self.server = RemoteServer(("127.0.0.1", port), self.handler)
        self.handler.port = self.server.server_address[1]
        self.port = self.handler.port
        self.listener = f"http://127.0.0.1:{self.port}"
        self.tunnel: Optional[Tunnel] = None
        self.want_tunnel = tunnel and not public_host
        self.tunnel_wait = 25.0   # seconds to wait for each cloudflared attempt to connect
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> Dict:
        self.thread.start()
        out: Dict = {"listener": self.listener}
        link = None
        if self.handler.public_host:
            link = f"https://{self.handler.public_host}"
            out["tunnel"] = "yours"
        elif self.want_tunnel:
            self.tunnel = Tunnel(self.port, wait=self.tunnel_wait)
            if not self.tunnel.exe:
                out["tunnel"] = "none"
                out["note"] = MISSING_TUNNEL.format(listener=self.listener)
            else:
                url = self.tunnel.start()
                if url:
                    self.handler.public_host = urllib.parse.urlparse(url).hostname
                    link = url
                    out["tunnel"] = "cloudflared"
                    out["tunnel_protocol"] = self.tunnel.protocol
                else:
                    out["tunnel"] = "none"
                    out["note"] = ("cloudflared did not connect, with its default protocol or with http2, "
                                   "so no public link was made. Check this computer can reach the internet, "
                                   f"or point another HTTPS tunnel at {self.listener} and use --public-host.")
        else:
            out["tunnel"] = "none"
        s = settings()
        out.update({"link": link, "access": s["access"], "allow_keys": s["allow_keys"], "says": says(s),
                    "get_code": "opentradingagents access-code"})
        write_status(listener=self.listener, link=link, started_at=int(time.time()))
        return out

    def stop(self) -> None:
        if self.tunnel:
            self.tunnel.stop()
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:  # noqa: BLE001 - stopping must never raise on the way out
            pass
        clear_status()
