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

- ``remote.access: read``: see everything, change nothing.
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
import http.client
import json
import os
import re
import secrets as pysecrets
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.parse
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from typing import Dict, Iterator, List, Optional, Tuple

try:
    import fcntl   # a lock across processes: the dashboard and the CLI both write sessions.json
except ImportError:  # Windows: one writer at a time is not enforced, the key change below still is
    fcntl = None  # type: ignore

from . import secrets as keystore, state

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
RESERVED_FOR_SESSIONS = 16      # of those, kept for signed-in browsers: visitors without one get the rest
HEADER_DEADLINE = 15.0          # seconds to send a whole request (headers and, without a session, body)
RESERVE_HEADER_DEADLINE = 3.0   # the same on a reserved slot, which only a signed-in request may keep
SIGNED_BODY_DEADLINE = 60.0     # seconds a signed-in request has for its body
SETUP_CACHE_SECONDS = 30.0      # the Finish setup card reads a balance from the venue: once per 30 s
POLL_SNAPSHOT_SECONDS = 2.0     # remote pages poll; one snapshot serves them all this long

ACCESS_LEVELS = ("read", "view", "full")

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
    "/api/news-check/answer": "full",   # the user's own yes: it can start paper and open the live step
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
    "/api/news-checks": "view",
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

SAYS = {"read": "Remote: read only", "view": "Remote: view and stop", "full": "Remote: full control",
        "keys": "Remote: full control and keys"}

REFUSED_VIEW = ("The remote link is set to view and stop: you can see everything and press "
                "Stop all trading, nothing else. To do more from here, ask your agent to switch "
                "the remote link to full control.")
REFUSED_READ = ("The remote link is read only: you can see everything and change nothing. To stop trading, "
                "use the computer that runs the dashboard, or tell your agent to stop everything.")
REFUSED_RESUME = ("The remote link can stop trading but not resume it. Resume on the computer "
                  "that runs the dashboard, or ask your agent to switch the remote link to full control.")
REFUSED_KEYS = ("Exchange keys cannot be entered through the remote link. Type them into the "
                "dashboard on the computer that runs it. Ask your agent for the safe ways to do that.")
REFUSED_UNKNOWN = "This action is not available through the remote link."
REFUSED_CODE = ("A local adapter is code, so it is added on the computer that runs the dashboard, "
                "never through the remote link.")
CODE_KINDS = ("local", "fake")   # connection kinds that run code from a file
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
    r = cfg.get("remote")
    if not isinstance(r, dict):   # `remote: read`, or an emptied block: never read it as the default
        r = {"access": "read"}
    access = r.get("access", "view")
    access = access if access in ACCESS_LEVELS else "read"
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
                "limits and resume trading. Even view lets them press Stop all trading, which closes "
                "every open position at once. Confirm with the user in the chat, then re-run with --confirm-full.")
CONFIRM_VIEW = ("View lets anyone with the link and a current code press Stop all trading, which closes every "
                "open position at once. Confirm with the user in the chat, then re-run with --confirm-stop.")
CONFIRM_KEYS = ("Keys over the link lets anyone with the link and a current code type exchange keys "
                "into the page. The keys pass through the tunnel company's servers on the way, and "
                "are stored on this computer. Confirm with the user in the chat, then re-run with --confirm-keys.")


def set_rights(access: Optional[str] = None, allow_keys: Optional[bool] = None,
               confirm_full: bool = False, confirm_keys: bool = False,
               confirm_stop: bool = False) -> Dict:
    """Change what a remote session may do. Loosening needs its confirm flag; tightening never
    does. Going back to view also switches keys off, so a later switch to full never brings
    keys back on by itself."""
    cur = settings()
    if access is not None and access not in ACCESS_LEVELS:
        raise RemoteError(f"access must be one of {', '.join(ACCESS_LEVELS)}")
    new_access = access or cur["access"]
    new_keys = cur["allow_keys"] if allow_keys is None else bool(allow_keys)
    if new_access == "view" and cur["access"] == "read" and not confirm_stop:
        raise RemoteError(CONFIRM_VIEW)
    if new_access != "full":
        if allow_keys:
            raise RemoteError("Keys over the link need full control first. Ask the user about "
                              "full control, then set --access full --confirm-full with --keys on.")
        new_keys = False
    if new_access == "full" and cur["access"] != "full" and not confirm_full:
        raise RemoteError(CONFIRM_FULL)
    if new_keys and not cur["allow_keys"] and not confirm_keys:
        raise RemoteError(CONFIRM_KEYS)
    # both in one write, so no reader ever sees a new level with the old answer about keys
    state.set_config_paths({"remote.access": new_access, "remote.allow_keys": new_keys})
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

@contextmanager
def _sessions_lock() -> Iterator[None]:
    with _lock:
        if fcntl is None:
            yield
            return
        fd = os.open(str(folder() / "sessions.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _sessions() -> Dict[str, int]:
    d = _read("sessions.json", {})
    if not isinstance(d, dict):
        return {}   # unreadable: nobody is signed in
    return {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, int)}


def _sign(exp: int, nonce: str) -> str:
    return hmac.new(_secret("cookie-key"), f"v1.{exp}.{nonce}".encode(), hashlib.sha256).hexdigest()


def new_session(now: Optional[float] = None) -> str:
    """Start a session and return its cookie value: expiry and nonce, signed."""
    with _sessions_lock():
        return _add_session(now)


def sign_in(entered: str, now: Optional[float] = None) -> Optional[str]:
    """The cookie for a right code, None for a wrong one. The check and the new session are one
    step under the lock, so signing everyone out in between cannot let an old code through."""
    with _sessions_lock():
        return _add_session(now) if check_code(entered, now) else None


def _add_session(now: Optional[float]) -> str:
    now = int(time.time() if now is None else now)
    exp = now + SESSION_SECONDS
    nonce = pysecrets.token_urlsafe(18)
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
    with _sessions_lock():
        live = _sessions()
        live.pop(nonce, None)
        _write_private(folder() / "sessions.json", json.dumps(live))


def end_all_sessions() -> int:
    """Sign out every browser. The signing key is replaced too, so every cookie made before
    this is dead even if a racing write brings an old list of sessions back. So is the secret
    behind the codes: a code handed out before this cannot sign anyone back in."""
    with _sessions_lock():
        n = len([v for v in _sessions().values() if v > time.time()])
        _write_private(folder() / "cookie-key", pysecrets.token_bytes(32).hex())
        _write_private(folder() / "code-secret", pysecrets.token_bytes(32).hex())
        _write_private(folder() / "sessions.json", "{}")
    return n


def open_sessions() -> int:
    now = time.time()
    return len([v for v in _sessions().values() if v > now])


# ------------------------------------------------------------------ status (no secrets)

def write_status(**fields) -> None:
    _write_private(folder() / "status.json", json.dumps({**fields, "pid": os.getpid()}))


def update_status(**fields) -> None:
    """Change fields of this process's own status file; another process's file is left alone."""
    with _lock:
        d = _read("status.json", {}) or {}
        if d.get("pid") == os.getpid():
            _write_private(folder() / "status.json", json.dumps({**d, **fields}))


def clear_status() -> None:
    try:
        d = _read("status.json", {}) or {}
        if d.get("pid") == os.getpid():
            (folder() / "status.json").unlink()
    except OSError:
        pass


TUNNEL_DIED = ("The tunnel stopped, so the old link no longer works: start remote access again "
               "with `opentradingagents dashboard --remote` for a new link.")


BUSY = "busy, try again in a moment"
NOT_ANSWERING = ("Remote access is running but did not answer just now, so treat the link as open. "
                 "Check again in a moment.")


def _listener_answers(listener) -> Optional[bool]:
    """True when the remote listener itself answers on this computer: a request without a session
    gets its own 401, or its own 503 when every visitor slot is taken. False when nothing listens
    there or something else answers: a process ID alone proves nothing after a restart. None when
    it took the connection but gave no answer, which must never be reported as "not running"."""
    m = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})", listener or "")
    if not m:
        return False
    port = int(m.group(1))
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        c.request("GET", "/api/state", headers={"Host": f"127.0.0.1:{port}"})
        r = c.getresponse()
        body = r.read(200)
        return (r.status == 401 and b"sign in first" in body) or (r.status == 503 and BUSY.encode() in body)
    except ConnectionRefusedError:
        return False
    except (OSError, http.client.HTTPException):
        return None
    finally:
        c.close()


def status() -> Dict:
    """Whether remote access is running now, its link and its rights. Never the code."""
    s = settings()
    d = _read("status.json", {}) or {}
    running = False
    pid = d.get("pid")
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, 0)
            answered = _listener_answers(d.get("listener"))
            running = answered is not False
        except (OSError, ProcessLookupError):
            running = False
    ours = d.get("tunnel") == "cloudflared"
    tunnel_running = (d.get("tunnel_running") is True) if (running and ours) else None
    link = d.get("link") if running and tunnel_running is not False else None
    lk = lock_state()
    out = {"running": running, "link": link,
           "listener": d.get("listener") if running else None,
           "tunnel_running": tunnel_running,
           "access": s["access"], "allow_keys": s["allow_keys"], "says": says(s),
           "open_sessions": open_sessions(),
           "code_entry_paused_until": _iso(lk["locked_until"]) if lk["locked_until"] else None}
    if tunnel_running is False:
        out["note"] = TUNNEL_DIED
    elif running and answered is None:
        out["note"] = NOT_ANSWERING
    return out


# ------------------------------------------------------------------ rights check

def post_allowed(path: str, body: Dict, s: Dict) -> Tuple[bool, str]:
    right = POST_RIGHTS.get(path)
    lvl = level(s)
    if path == "/api/connections/add" and isinstance(body, dict) and \
            str(body.get("kind") or "").strip().lower() in CODE_KINDS:
        return False, REFUSED_CODE
    if right is None or right == "never":
        return False, REFUSED_UNKNOWN
    if lvl == "read":
        return False, REFUSED_READ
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


class KeyValues:
    """Every key value this process has seen stored, only to take them out of what the link sends.

    Read again when a connection or a key changes, and once a minute. A value once seen is hidden
    for as long as the dashboard runs: a key that was replaced can still be in an old log line. A
    store that cannot be read right now (a locked keychain) is tried again soon, and what was
    known stays hidden meanwhile."""

    def __init__(self, read=None):
        self._read = read or keystore.load
        self._lock = threading.Lock()
        self._seen: Dict[str, None] = {}
        self._for, self._next = None, 0.0

    def values(self, names) -> List[str]:
        want = (tuple(sorted(names)), keystore.changes)
        with self._lock:
            if want != self._for or time.time() >= self._next:
                whole = True
                for n in want[0]:
                    try:
                        stored = self._read(n)
                    except Exception:  # noqa: BLE001 - unreadable now: keep what is known, try again
                        stored = None
                    whole = whole and bool(stored)
                    self._seen.update(dict.fromkeys(str(v) for v in (stored or {}).values()))
                self._for, self._next = want, time.time() + (60 if whole else 5)
            return list(self._seen)


def hide_in(obj, values: List[str]):
    """``obj`` with every key value taken out of its text. Field names are left alone."""
    if isinstance(obj, str):
        return keystore.redact(obj, values)
    if isinstance(obj, dict):
        return {k: hide_in(v, values) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [hide_in(v, values) for v in obj]
    return obj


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

SETUP_CACHE: Dict[str, Tuple[float, int, Dict]] = {}
SETUP_LOCKS: Dict[str, threading.Lock] = {}
_setup_lock = threading.Lock()


def make_handler(base, live, port: int, public_host: Optional[str]):
    """The remote handler: the dashboard's own handler behind the session gate."""

    class RemoteHandler(base):
        timeout = TIMEOUT_SECONDS
        remote = True
        _snap = [0.0, None]
        _snap_lock = threading.Lock()
        _keys = KeyValues()

        # ---- slots and deadlines: a slow visitor never blocks a signed-in Stop all trading
        def setup(self):
            super().setup()
            self._signed, self._timer = False, None
            self._holds_anon = self.server.anon_slot()

        def finish(self):
            try:
                super().finish()
            finally:
                self._disarm()
                self._release_anon()

        def _release_anon(self):
            if getattr(self, "_holds_anon", False):
                self._holds_anon = False
                self.server.release_anon()

        def handle_one_request(self):
            # The read timeout is per read; this is for the whole request, however it trickles in.
            self._arm(HEADER_DEADLINE if (self._holds_anon or self._signed) else RESERVE_HEADER_DEADLINE)
            try:
                super().handle_one_request()
            finally:
                self._disarm()

        def _arm(self, seconds: float) -> None:
            self._disarm()
            t = threading.Timer(seconds, self._cut)
            t.daemon = True
            t.start()
            self._timer = t

        def _disarm(self) -> None:
            t, self._timer = getattr(self, "_timer", None), None
            if t is not None:
                t.cancel()

        def _cut(self) -> None:
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        def _gate(self, nonce: Optional[str]) -> bool:
            """A signed-in request frees its visitor slot; on a reserved slot, a request without a
            session is turned away at once."""
            if nonce:
                self._signed = True
                self._release_anon()
                return True
            if self._holds_anon:
                return True
            if self._signed:
                # a kept-alive connection that was signed in now asks without a session (a link
                # opened from another site sends no strict cookie): it needs a visitor slot again
                self._signed = False
                self._holds_anon = self.server.anon_slot()
                if self._holds_anon:
                    return True
            return self._refuse(503, BUSY)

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

        def _hidden(self) -> List[str]:
            return type(self)._keys.values(self.live.trader.connections())

        def _json(self, code: int, obj) -> None:
            # Every answer over the link, whatever wrote it: a venue can repeat the key it refused,
            # and that text can reach the page through a journal line as well as an error.
            hide = self._hidden()
            if hide:
                obj = hide_in(obj, hide)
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
            self._disarm()   # a GET has no body: the whole request is in
            if not self._host_ok():
                return self._refuse(403, "forbidden")
            u = urllib.parse.urlparse(self.path)
            path = u.path
            nonce = self._session()
            if not self._gate(nonce):
                return
            if nonce is None:
                if path == "/":
                    again = "r" in urllib.parse.parse_qs(u.query, keep_blank_values=True)
                    if (self.headers.get("Sec-Fetch-Site") or "") == "cross-site" and not again:
                        # Opened from a link in another site or app: a strict cookie is not
                        # sent on that first visit. Reload once from this page itself, which
                        # does send it, so a signed-in browser is not asked for a new code.
                        # Once only: the reload asks for /?r=1, which always shows the code page.
                        self._csp_sent = True
                        return self._send(200, b'<!DOCTYPE html><meta http-equiv="refresh" content="0;url=/?r=1">',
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
            if path == "/api/connections/setup":
                return self._setup(urllib.parse.parse_qs(u.query).get("name", [""])[0])
            return super().do_GET()

        def _setup(self, name: str):
            """The Finish setup card, at most once per 30 seconds per connection: each read asks
            the venue for a balance, and a view session must not be able to spend its rate limit."""
            from . import dashboard as d
            if name not in self.live.trader.connections():
                return self._json(400, {"error": "no connection with that name"})   # never cached
            with _setup_lock:
                one = SETUP_LOCKS.setdefault(name, threading.Lock())
            with one:   # requests at the same moment share one read of the venue
                with _setup_lock:
                    hit = SETUP_CACHE.get(name)
                if hit and time.time() - hit[0] < SETUP_CACHE_SECONDS:
                    return self._json(hit[1], hit[2])
                try:
                    code, obj = 200, d.finish_setup(self.live.trader, name, self.live.cfg)
                except Exception as e:  # noqa: BLE001
                    code, obj = 400, {"error": d.secrets.redact(str(e), d._stored_values(name))}
                with _setup_lock:
                    SETUP_CACHE[name] = (time.time(), code, obj)
            return self._json(code, obj)

        # ---- POST
        def do_POST(self):
            if not self._frame_ok("POST"):
                return
            if not self._host_ok() or not self._origin_ok():
                return self._refuse(403, "forbidden")
            path = urllib.parse.urlparse(self.path).path
            nonce = self._session()
            if not self._gate(nonce):
                return
            if nonce:
                self._arm(SIGNED_BODY_DEADLINE)
            if not self._read_body(BODY_MAX if nonce else LOGIN_BODY_MAX):
                return
            self._disarm()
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
            if path != "/api/kill":   # view may press Stop as often as it likes: that must not reset the limit
                with _setup_lock:
                    SETUP_CACHE.clear()   # something changed: the next setup read is fresh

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
            cookie = sign_in(entered, now)
            if cookie:
                clear_fails()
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
        # visitors without a session may hold only part of the slots; the rest stay free for
        # signed-in browsers, and a reserved slot is let go at once unless its request is signed in
        self._anon = threading.BoundedSemaphore(max(1, MAX_CONNECTIONS - RESERVED_FOR_SESSIONS))
        super().__init__(addr, handler)

    def anon_slot(self) -> bool:
        return self._anon.acquire(blocking=False)

    def release_anon(self) -> None:
        self._anon.release()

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

MISSING_TUNNEL = ("cloudflared was not found, so no public link was made: if a copy is already on this computer, "
                  "start again with --cloudflared <its full path>, or install it from "
                  "https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/ "
                  "and start again, or point any other HTTPS tunnel or a private network such as "
                  "Tailscale at {listener} and start again with --public-host <its host name>.")

_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")

# Where installers put programs. A shell an agent starts often has a shorter PATH than these.
# Download folders are left out on purpose: a program found there is only run when named.
INSTALL_DIRS = ("/usr/local/bin", "/usr/bin", "/opt/homebrew/bin", "/home/linuxbrew/.linuxbrew/bin",
                "/snap/bin", "~/.local/bin", "~/bin")


def find_cloudflared(path: Optional[str] = None) -> Optional[str]:
    """The cloudflared to run: the one named, else the one on PATH, else one in a usual install
    folder. A named one that cannot be run is an error, never swapped for another."""
    if path:
        full = os.path.abspath(os.path.expanduser(path))
        if not (os.path.isfile(full) and os.access(full, os.X_OK)):
            raise RemoteError(f"--cloudflared {path}: no program that can be run is there")
        return full
    found = shutil.which("cloudflared")
    if found:
        return found
    for folder_ in INSTALL_DIRS:
        full = os.path.join(os.path.expanduser(folder_), "cloudflared")
        if os.path.isfile(full) and os.access(full, os.X_OK):
            return full
    return None


class Tunnel:
    """A cloudflared quick tunnel this process started, and only that one. Nothing is ever
    downloaded: an installed cloudflared is used, or none."""

    def __init__(self, port: int, exe: Optional[str] = None, wait: float = 25.0):
        self.port, self.wait = port, wait
        self.exe = find_cloudflared(exe)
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
                 tunnel: bool = True, cloudflared: Optional[str] = None):
        self.port = port
        self.cloudflared = cloudflared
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
        self._stopping = False
        with _setup_lock:
            SETUP_CACHE.clear()

    def start(self) -> Dict:
        self.thread.start()
        out: Dict = {"listener": self.listener}
        link = None
        if self.handler.public_host:
            link = f"https://{self.handler.public_host}"
            out["tunnel"] = "yours"
        elif self.want_tunnel:
            self.tunnel = Tunnel(self.port, exe=self.cloudflared, wait=self.tunnel_wait)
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
        # What the link may do is left out: it can change while this runs, and this line stays in a log.
        out.update({"link": link, "get_code": "opentradingagents access-code",
                    "get_rights": "opentradingagents remote"})
        proc = self.tunnel.proc if (self.tunnel and out.get("tunnel") == "cloudflared") else None
        write_status(listener=self.listener, link=link, started_at=int(time.time()),
                     tunnel=out["tunnel"], tunnel_pid=proc.pid if proc else None,
                     tunnel_running=True if proc else None)
        if proc is not None:
            threading.Thread(target=self._watch_tunnel, args=(proc,), daemon=True).start()
        return out

    def _watch_tunnel(self, proc) -> None:
        """This process holds the tunnel, so it notices the exit itself and says so in the status
        file. It is not started again on its own: a new tunnel is a new link to hand over."""
        proc.wait()
        if not self._stopping:
            update_status(tunnel_running=False, link=None)

    def stop(self) -> None:
        self._stopping = True
        if self.tunnel:
            self.tunnel.stop()
        try:
            if self.thread.is_alive():
                self.server.shutdown()
            self.server.server_close()
        except Exception:  # noqa: BLE001 - stopping must never raise on the way out
            pass
        clear_status()
