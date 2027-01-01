"""Remote access: see the dashboard from another device, behind a rotating access code.

Off unless ``opentradingagents dashboard --remote`` is run. Then a SECOND listener starts on its
own loopback port (default 8766), served by the same process. The normal listener on 8765 is
not changed. A tunnel (cloudflared, or any HTTPS tunnel, or a private network such as
Tailscale) points at 8766, never at 8765.

Every request on the remote port needs a session, whatever its Host or client address. Tunnel
traffic arrives from loopback and a tunnel can rewrite Host, so "looks local" never skips the
code. Without a session only the code page and 401 answers are served: no dashboard HTML,
script, API data or page token.

What the link may do (its ceiling) is ``read < view < full``, and keys on top of full:

- ``read`` (the default): see everything, change nothing.
- ``view``: see everything, and switch the kill switch or the stop on new trades ON. Every other
  action is refused.
- ``full``: everything the local page can do, except entering keys.
- ``keys``: also connect an exchange with its keys through the link.

The ceiling is the lower of two records, read again on EVERY request: ``remote.access`` and
``remote.allow_keys`` in config.yaml, and what a dashboard page last approved (``approved.json``,
written only when a page raises the level with the user's passphrase). So a hand edit of
config.yaml above what was approved changes nothing. The command line may only lower.

Power is per session. The agent can read the code and sign in like anyone, so a session that
signed in with a code gets at most view (and never more than the ceiling). Full control and keys
apply only in a session where the passphrase was entered: it is unlocked for as long as that
session lasts, and every unlock ends at once when the ceiling is lowered. The passphrase is first
set, and cleared when forgotten, only on this computer's own page. It is stored only as a salted
PBKDF2 hash, and no command sets, clears, shows or takes it.

Rights are an allowlist on the server (``POST_RIGHTS`` / ``GET_RIGHTS``). A route that is not
listed there is refused at every level, so a route added to the dashboard later stays shut on
the remote link until someone decides what it is.

The code: 10 digits, HMAC-SHA256 over a 10-minute window with a random secret kept in an
owner-only file. The current and the previous window are accepted. It is never written to a
log, a URL, an error or the journal; ``opentradingagents access-code`` prints it.

What this cannot do: a program running as the same user on this computer can always read and edit
these files or the code, and can call this computer's own page the way a browser does. The aim is
that no command raises an agent's own access, and that the user can see it if it happens (the
journal, and when the passphrase was set).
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
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from typing import Dict, Iterator, List, Optional, Tuple

try:
    import fcntl   # a lock across processes: the dashboard and the CLI both write these files
except ImportError:  # Windows: one writer at a time is not enforced, the key change below still is
    fcntl = None  # type: ignore

from . import busy, secrets as keystore, state

DEFAULT_PORT = 8766
WINDOW_SECONDS = 600            # the code changes every 10 minutes
DIGITS = 10
SESSION_SECONDS = 12 * 3600     # a signed-in browser stays signed in for 12 hours
MAX_SESSIONS = 20               # the oldest session is ended past this many
COOKIE = "__Host-ota_session"
KNOWN_COOKIE = "__Host-ota_known"   # "this browser signed in before": it grants no right at all
KNOWN_SECONDS = 90 * 24 * 3600
MAX_KNOWN = 32                  # browsers remembered; the oldest is forgotten past this many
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

# Guessing the code. At most 2 codes work at any moment (this window's and the one before), out
# of 10**10. Every browser that never signed in here shares ONE pool of tries, whatever address
# it claims (all tunnel traffic comes from loopback, and headers such as Cf-Connecting-Ip can be
# forged by anything on this computer). That pool gets 5 free tries, then each wrong code doubles
# the wait before the next one (2 s, 4 s, ...) up to 60 s. So it can check at most about
# 5 + 86400 / 60 = 1445 codes a day, and the chance that one is right is at most
# 1445 * 2 / 10**10, about 3 in 10 million a day (about 1 in 10,000 over a year of nonstop
# guessing). With 8 digits the same pool would give about 1 in 35,000 a day, 1 in 100 a year,
# which is why the code has 10. A browser that signed in before has a pool of its own with the
# same numbers, so strangers never hold it up; at most MAX_KNOWN are kept, so even if every one
# were stolen the total stays near 1 in 100,000 a day. Signed-in sessions never enter a code.
# The limit, stated plainly: a browser that never signed in shares the strangers' pool, so while
# someone keeps guessing it may wait up to 60 s between tries and can lose each try to them.
# A known browser, a session already open, or a new link (start the tunnel again) gets around it.
CODE_FREE_TRIES = 5
CODE_BASE_WAIT = 2.0
CODE_MAX_WAIT = 60.0
CODE_FORGET_SECONDS = 3600      # a pool with no wrong code for an hour starts again
CODE_LOG_EVERY = 600            # wrong codes are journalled at most once per 10 minutes per pool

# The passphrase. Hashing is slow on purpose, so only a few checks run at once and the server
# never stalls; wrong tries slow down per session (and on this computer's own page) and
# overall, and never lock anyone out for good.
PASS_MIN, PASS_MAX = 12, 200
PBKDF2_DEFAULT_ROUNDS = 600_000  # not scrypt: macOS system Python 3.9 may not have it
PBKDF2_ROUNDS = PBKDF2_DEFAULT_ROUNDS
PASS_CHECKS_AT_ONCE = 2
PASS_FREE_TRIES, PASS_BASE_WAIT, PASS_MAX_WAIT, PASS_FORGET = 3, 2.0, 300.0, 3600
ALL_FREE_TRIES, ALL_BASE_WAIT, ALL_MAX_WAIT, ALL_FORGET = 10, 5.0, 900.0, 6 * 3600

ACCESS_LEVELS = ("read", "view", "full")
LEVELS = ("read", "view", "full", "keys")
RANK = {lvl: i for i, lvl in enumerate(LEVELS)}

# ------------------------------------------------------------------ route rights
#
# "view": any signed-in session.   "stop": view may only switch the kill switch, or the stop on new
# trades, ON; switching either off is "full".
# "full": needs a full ceiling AND an unlocked session.   "keys": the same with keys on.
# "session": any signed-in session (lowering, which is always allowed).
# "passphrase": any signed-in session may ask, but only the right passphrase makes it work.
# "never": refused on the remote link at every level.
# Anything not listed: refused at every level (fail closed).

POST_RIGHTS: Dict[str, str] = {
    "/api/sceptic/answer": "never",
    "/api/sceptic/setting": "never",
    "/api/agent-models": "never",   # which model your agent uses is the user's own choice, not the link's
    "/api/auto-ideas/on": "never",       # starts or stops the idea loop: the user's own, on this computer's page
    "/api/auto-ideas/pause": "never",    # pauses or resumes it: the user's own
    "/api/auto-ideas/run": "never",      # starts one run now: the user's own
    "/api/auto-ideas/first-run": "never",  # starts or stops the first five ideas: the user's own
    "/api/auto-ideas/second-build": "never",    # asks the user's agent once more, on their AI plan: the user's own
    "/api/auto-ideas/settings": "never", # sets the schedule, bars and paper switch: the user's own
    "/api/auto-ideas/lesson": "never",  # edits, mutes or deletes a lesson of the app: the user's own
    "/api/goal": "never",               # how much to make on an account: the user's own
    "/api/auto-ideas/read": "never",     # marks a locked code as read: saying so is the user's own, on the page

    "/api/screen": "never",
    "/api/late-entry": "never",    # a test repeated with the entry late: long work on this computer, and it may read prices
    "/api/news-sources": "never",
    "/api/event-calendar/refresh": "never",
    "/api/event-pause": "never",
    "/api/book-check": "never",
    "/api/book-record": "never",
    "/api/late-signal": "never",
    "/api/kill": "stop",
    "/api/stop-entries": "stop",   # on only lowers risk; off lets new positions open, like resuming
    "/api/connections/rebaseline": "full",   # clears a reached loss floor, so trading can go on
    # which account trades, and where its loss is counted from. Not "never": an unlocked browser can
    # already send a strategy to real money, and the venue is read again before anything changes
    "/api/accounts/start": "full",
    "/api/accounts/keep": "full",
    "/api/accounts/reopen": "full",
    "/api/accounts/label": "full",   # only a name, but a stored change
    "/api/practice": "full",       # reads the account with its keys, sends nothing
    "/api/activate": "full",
    "/api/deactivate": "full",
    "/api/connections/test": "full",
    "/api/connections/remove": "full",
    "/api/connections/limits": "full",
    "/api/lessons": "full",
    "/api/promote": "full",
    "/api/stop": "full",
    "/api/discard": "full",
    "/api/profile": "full",
    "/api/rules": "full",
    "/api/trade-settings": "full",
    "/api/approvals/decide": "full",
    "/api/version/switch": "full",      # makes a running strategy use its edited files
    "/api/news-check/answer": "full",   # the user's own yes: it can start paper and open the live step
    "/api/test-plan/setting": "full",   # asking for less than before loosens it
    "/api/test-plan/answer": "full",    # the user's own yes to a test added after a result
    # takes and stores an exchange key
    "/api/connections/add": "keys",
    # installs exchange support, which is only ever needed to enter keys for a CCXT venue
    "/api/ccxt/install": "keys",
    # the remote link's own settings
    "/api/remote/lower": "session",
    "/api/remote/passphrase": "passphrase",
    "/api/remote/unlock": "passphrase",
    "/api/remote/raise": "passphrase",
    "/api/alerts/": "never",      # where alerts go, and their secrets: this computer's own page only
    "/api/remote/end-sessions": "never",   # on this computer's own page, and the CLI
    "/api/remote/clear-passphrase": "never",   # on this computer's own page only
    # the Data page: its sources' switches and the contact SEC EDGAR asks for, and the filings and
    # rates reads they make outside: on this computer's own page (and the CLI) for now
    "/api/sources": "never",
    "/api/filings": "never",
    "/api/rates": "never",
    # tell me when (price watches): adding reads a public price, so like the Data page it is this
    # computer's own page and the CLI only; a viewer may read the list of watches but not change it.
    "/api/market-alerts/": "never",
    # the chat: it steers an agent that runs commands on this computer, and its boxes can use money.
    # Never over the link, whatever the level, and it cannot be read there either
    "/api/chat/send": "never",
    "/api/chat/clear": "never",
    "/api/chat/perm": "never",
    "/api/chat/decide": "never",
    "/api/size-rule": "never",    # the size of a new trade: set on this computer's own page
    "/api/insiders": "never",      # these four read outside too, or build from what they read
    "/api/positioning": "never",
    "/api/funds": "never",
    "/api/mood": "never",
    "/api/weights": "never",      # the size of a new trade: set on this computer's own page
}

#: The routes that act on trading or settings: each one passed over the link is journalled.
ACTION_RIGHTS = ("stop", "full", "keys")
#: After these the Finish setup card is read again from the venue. Not after a stop or a change to the
#: link itself: a view browser may do those as often as it likes, and each fresh read costs a request.
FRESH_SETUP_RIGHTS = ("full", "keys")

GET_RIGHTS: Dict[str, str] = {
    "/api/activity": "view",   # read-only: the whole activity record, paged (the Activity page)
    "/api/agent-models": "view",   # read-only: the preferred models and what each kind last used
    "/api/model-list": "view",     # read-only: the picker's list (a public directory, cached on disk)
    "/api/log-check": "view",
    "/api/ideas": "view",          # which kinds of ideas pass: local files only
    "/api/ideas/next": "view",     # a suggestion only: it starts nothing
    "/api/auto-ideas": "view",       # read-only: the settings, the run going on and the last ideas; local files, no params
    "/api/auto-ideas/list": "view",  # read-only: a page of past ideas; before/limit are whole numbers only, no fetch or write
    "/api/auto-ideas/code": "view",  # read-only: the stored text of one locked version, found by name+hash; nothing runs, no network
    "/api/auto-ideas/learned": "view",  # read-only: the lessons, the parked ideas and three measures; stored files, no params
    "/api/auto-ideas/blocks": "view",   # read-only: finds building blocks by a word; q/kind/limit are checked, bundled files only
    "/api/goal": "view",                # read-only: the goal of one account, from what is stored; no venue call
    "/api/auto-ideas/second-build": "view",   # read-only: how alike two builds are, and the second code as text; local files only
    "/api/auto-ideas/how": "view",   # read-only: a static help constant
    "/api/sceptic": "view",
    "/api/sceptic/detail": "view",
    "/api/screen": "view",
    "/api/news-sources": "view",
    "/api/event-calendar": "view",
    "/api/event-pause": "view",
    "/api/book-check": "view",
    "/api/book-record": "view",
    "/api/late-signal": "view",
    "/api/market-alerts": "view",  # the price watches: names and state only, no address, no key
    "/api/market-alerts/price": "never",  # a live read; off over the link so a viewer cannot drive reads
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
    "/api/paper-account": "view",  # paper accounts and groups, from their saved files only
    "/api/accounts": "view",       # short local keys and labels, never the venue's own account id
    "/api/live-check": "view",     # a report: live trades beside the same backtest
    "/api/after-entry": "view",    # a report: where the price went after each entry, from local files
    "/api/late-entry": "view",     # the last check of a late entry, from local files
    "/api/whatif": "view",         # a report: how refused signals would have ended, from local files
    "/api/whatif-size": "view",    # a report: pool sizes and loss-limit chance at two risk sizes, local only
    "/api/test-plan": "view",      # the setting, local files only
    "/api/size-rule": "view",     # the setting, and each account's last read loss: no venue call
    "/api/funds": "view",         # what is built here, never a request outside
    "/api/mood": "view",          # what is stored here, never a request outside
    "/api/weights": "view",       # the setting and each strategy's weight, local files only
    "/api/streak": "view",         # a report: how long a losing streak is normal
    "/api/news-checks": "view",
    "/api/lessons": "view",
    "/api/version": "view",        # what an edit to a running strategy changed
    "/api/alerts": "view",         # names and state; an address is masked to its last 4
    "/api/review/latest": "view",
    "/api/strategy": "view",
    "/api/stages": "view",
    "/api/runs": "view",
    "/api/exchanges": "view",
    "/api/connections/setup": "view",   # a balance read for the Finish setup card, never an order
    # The event stream: tunnels such as Cloudflare quick tunnels hold it back, and each one
    # keeps a thread open. Remote pages poll /api/state instead.
    "/api/events": "never",
    "/api/chat": "never",          # the conversation is private to this computer
}

SAYS = {"read": "Remote: read only", "view": "Remote: view and stop", "full": "Remote: full control",
        "keys": "Remote: full control and keys"}
WORDS = {"read": "read only", "view": "view and stop", "full": "full control",
         "keys": "full control and keys"}

#: What each level lets someone with the link do, for the page that raises it.
RISK = {
    "read": "Anyone signed in can see your strategies, positions, balances and history. Nothing can be changed.",
    "view": ("Anyone signed in can also press Stop all trading, which closes every open position at once "
             "and skips orders waiting for your approval, or Stop new trades, which opens nothing new."),
    "full": ("A browser where your passphrase was entered can do everything this dashboard can: place and "
             "approve orders, send strategies to real money, change limits and resume trading."),
    "keys": ("Exchange keys typed into the remote page pass through the tunnel company's servers, which can "
             "technically read them, and are stored on this computer."),
}

REFUSED_READ = ("The remote link is read only: you can see everything and change nothing. To allow more, "
                "raise it on this page with your passphrase.")
REFUSED_VIEW = ("The remote link is set to view and stop: you can see everything and press Stop all trading "
                "or Stop new trades, nothing else. To allow more, raise it on this page with your passphrase.")
REFUSED_LOCKED = ("This browser can see everything and press Stop all trading or Stop new trades until you "
                  "enter your passphrase on this page. Then it can do what the link allows.")
REFUSED_RESUME = ("The remote link can stop trading but not resume it. Resume on the computer that runs the "
                  "dashboard, or raise the link to full control on this page with your passphrase.")
REFUSED_LOCKED_RESUME = ("This browser can stop trading but not resume it until you enter your passphrase "
                         "on this page.")
REFUSED_ALLOW = ("The remote link can stop new trades but not allow them again. Allow new trades on the computer that "
                 "runs the dashboard, or raise the link to full control on this page with your passphrase.")
REFUSED_LOCKED_ALLOW = ("This browser can stop new trades but not allow them again until you enter your passphrase "
                        "on this page.")
REFUSED_KEYS = ("Exchange keys cannot be entered through the remote link. Type them into the "
                "dashboard on the computer that runs it. Ask your agent for the safe ways to do that.")
REFUSED_UNKNOWN = "This action is not available through the remote link."
REFUSED_CODE = ("A local adapter is code, so it is added on the computer that runs the dashboard, "
                "never through the remote link.")
REFUSED_CHAT = "The chat works only on the computer that runs the dashboard."
CODE_KINDS = ("local", "fake")   # connection kinds that run code from a file
REFUSED_STREAM = "The live stream is off on the remote link. The page checks for news every few seconds instead."

RAISE_ON_PAGE = ("The command line can only lower what the remote link may do; to raise it, the user opens "
                 "the dashboard page, signs in and enters their own passphrase there.")
ABOVE_APPROVED = ("config.yaml says {cfg}, but only {ok} was approved on the dashboard page, so {ok} is in "
                  "force. To allow more, raise it on the page with your passphrase.")
BROWSER_ONLY = "The passphrase is the user's own: it is entered on the dashboard page, in a browser."


class RemoteError(ValueError):
    """A plain refusal: the CLI prints it as its error, a page gets it with ``status``."""

    def __init__(self, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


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


def _path(name: str):
    """A file in the remote folder, without making the folder: reading must change nothing on
    disk, so a dashboard that never ran with --remote leaves no trace."""
    return state.home() / "remote" / name


def _read(name: str, default):
    p = _path(name)
    try:
        return json.loads(p.read_text())
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        return None


@contextmanager
def _file_lock(name: str) -> Iterator[None]:
    """One writer at a time, in this process and across processes (the dashboard and the CLI)."""
    with _lock:
        if fcntl is None:
            yield
            return
        fd = os.open(str(folder() / name), os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _label(nonce: Optional[str]) -> str:
    """A short name for a session in the journal. Not the cookie, and nothing that rebuilds it."""
    return hashlib.sha256(nonce.encode()).hexdigest()[:8] if nonce else "local"


def _note(event: str, source: str = "remote", **fields) -> None:
    """One journal line about the link. Never the code, a cookie, the passphrase or the link."""
    try:
        state.journal(f"remote_{event}", source=source, **fields)
    except OSError:
        pass


# ------------------------------------------------------------------ levels

def _lvl(access: str, keys: bool) -> str:
    return "keys" if access == "full" and keys else access


def _split(lvl: str) -> Tuple[str, bool]:
    return ("full", True) if lvl == "keys" else (lvl, False)


def _lowest(*lvls: str) -> str:
    return min(lvls, key=lambda x: RANK[x])


def settings(cfg: Optional[Dict] = None) -> Dict:
    """What config.yaml says. Anything unexpected in the file reads as the strictest. This is only
    half of the ceiling: see ``ceiling``."""
    cfg = cfg if cfg is not None else state.load_config()
    r = cfg.get("remote")
    if not isinstance(r, dict):   # `remote: read`, or an emptied block: never read it as the default
        r = {"access": "read"}
    access = r.get("access", "read")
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


# ------------------------------------------------------------------ what was approved

APPROVED = "approved.json"


def _approval() -> Dict:
    """What a dashboard page last approved, with the unlock generation. A missing or unreadable
    file means read, and no unlock is valid against it."""
    d = _read(APPROVED, None)
    if (isinstance(d, dict) and d.get("level") in LEVELS and isinstance(d.get("gen"), str)
            and re.fullmatch(r"[0-9a-f]{16,64}", d["gen"])):
        at = d.get("at") if isinstance(d.get("at"), (int, float)) else None
        return {"level": d["level"], "at": at, "gen": d["gen"]}
    return {"level": "read", "at": None, "gen": None}


def _write_approval(lvl: str, gen: Optional[str] = None) -> str:
    gen = gen or pysecrets.token_hex(16)
    _write_private(folder() / APPROVED, json.dumps({"level": lvl, "at": int(time.time()), "gen": gen}))
    return gen


def _rights(cfg: Optional[Dict] = None) -> Tuple[Dict, Optional[str]]:
    s = settings(cfg)
    conf = level(s)
    appr = _approval()
    eff = _lowest(conf, appr["level"])
    a, k = _split(eff)
    out = {"access": a, "allow_keys": k, "level": eff, "says": SAYS[eff],
           "config_level": conf, "approved_level": appr["level"],
           "approved_at": _iso(appr["at"]) if appr["at"] else None,
           "above_approved": RANK[conf] > RANK[appr["level"]]}
    if out["above_approved"]:
        out["note"] = ABOVE_APPROVED.format(cfg=WORDS[conf], ok=WORDS[appr["level"]])
    return out, appr["gen"]


def ceiling(cfg: Optional[Dict] = None) -> Dict:
    """The most the link may do now: the lower of config.yaml and what a page approved, worked
    out again on every call so a hand edit of config.yaml can never raise it."""
    return _rights(cfg)[0]


# ------------------------------------------------------------------ unlocked sessions
#
# Kept in this process only, never in a file: a file can be edited, this cannot. Each unlock
# holds the approval generation it was made under; lowering writes a new one, so every unlock
# ends at once, also in a process that did not do the lowering.

_unlocked: Dict[str, str] = {}
_unlock_lock = threading.Lock()


def _unlock(nonce: Optional[str], gen: Optional[str]) -> None:
    """``gen`` is the approval the passphrase was checked under, never one read afterwards."""
    if nonce and gen:
        with _unlock_lock:
            _unlocked[nonce] = gen
    _counts_changed()


def _forget_unlock(nonce: Optional[str] = None) -> None:
    with _unlock_lock:
        if nonce is None:
            _unlocked.clear()
        else:
            _unlocked.pop(nonce, None)
    _counts_changed()


def unlocked_sessions() -> int:
    gen, now = _approval()["gen"], time.time()
    live = _sessions()
    with _unlock_lock:
        return len([n for n, g in _unlocked.items() if gen and g == gen and live.get(n, 0) > now])


def _counts_changed() -> None:
    update_status(unlocked_sessions=unlocked_sessions(), unlocked_gen=_approval()["gen"])


def session_rights(nonce: Optional[str], cfg: Optional[Dict] = None) -> Dict:
    """What one remote session may do now: the ceiling if it was unlocked with the passphrase
    under the approval in force, else at most view."""
    c, gen = _rights(cfg)
    with _unlock_lock:
        unlocked = bool(nonce) and gen is not None and _unlocked.get(nonce) == gen
    lvl = c["level"] if unlocked else _lowest(c["level"], "view")
    a, k = _split(lvl)
    return {"access": a, "allow_keys": k, "level": lvl, "says": SAYS[lvl], "unlocked": unlocked,
            "can_unlock": RANK[c["level"]] > RANK["view"] and not unlocked,
            "ceiling": {kk: c[kk] for kk in ("access", "allow_keys", "level", "says")},
            **({"note": c["note"]} if c.get("note") else {})}


# ------------------------------------------------------------------ the code

def code_for(window: int, secret: Optional[bytes] = None) -> str:
    secret = secret if secret is not None else _secret("code-secret")
    mac = hmac.new(secret, struct.pack(">Q", window), hashlib.sha256).digest()
    off = mac[-1] & 0x0F
    n = struct.unpack(">Q", mac[off:off + 8])[0] & 0x7FFFFFFFFFFFFFFF   # 63 bits: no bias worth naming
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


def code_info(now: Optional[float] = None) -> Dict:
    now = time.time() if now is None else now
    w = int(now // WINDOW_SECONDS)
    changes = (w + 1) * WINDOW_SECONDS
    return {"code": code_for(w), "changes_at": _iso(changes),
            "changes_in_seconds": int(changes - now),
            "works_until": _iso(changes + WINDOW_SECONDS)}


# ------------------------------------------------------------------ tries: growing waits

def _pool_wait(p: Dict, now: float, free: int, base: float, cap: float, forget: float) -> float:
    """Seconds before the next try from this pool may be checked. Never forever."""
    n = p.get("n", 0) if isinstance(p.get("n"), int) else 0
    last = p.get("last", 0) if isinstance(p.get("last"), (int, float)) else 0
    if now - last > forget or n < free:
        return 0.0
    return max(0.0, last + min(cap, base * 2 ** min(n - free, 30)) - now)   # 2**30: past any cap, no overflow


def _pool_fail(p: Dict, now: float, forget: float) -> Dict:
    n = p.get("n", 0) if isinstance(p.get("n"), int) else 0
    last = p.get("last", 0) if isinstance(p.get("last"), (int, float)) else 0
    if now - last > forget:
        n = 0
    return {**p, "n": n + 1, "last": now}


CODE_TRIES = "code-tries.json"
KNOWN = "known.json"


def _code_wait(p: Dict, now: float) -> float:
    return _pool_wait(p, now, CODE_FREE_TRIES, CODE_BASE_WAIT, CODE_MAX_WAIT, CODE_FORGET_SECONDS)


def _new_pool() -> Dict:
    d = _read(CODE_TRIES, {})
    if not isinstance(d, dict) or not isinstance(d.get("new", {}), dict):
        # unreadable: read as one long wait from now, never as no limit, and never forever
        p = {"n": CODE_FREE_TRIES + 5, "last": time.time()}
        with _lock:
            _write_private(folder() / CODE_TRIES, json.dumps({"new": p}))
        return p
    return d.get("new", {})


def _known_all() -> Dict[str, Dict]:
    d = _read(KNOWN, {})
    if not isinstance(d, dict):
        return {}   # unreadable: no browser is known, so all of them share the strangers' pool
    now = time.time()
    return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get("at"), (int, float))
            and now - v["at"] < KNOWN_SECONDS}


def _known_sign(kid: str) -> str:
    return hmac.new(_secret("known-key"), f"k1.{kid}".encode(), hashlib.sha256).hexdigest()


_KNOWN_RE = re.compile(r"k1\.([A-Za-z0-9_-]{16,64})\.([0-9a-f]{64})")


def known_browser(values: List[str]) -> Optional[str]:
    """The id of a browser that signed in here before, from its signed cookie, else None. Being
    known grants nothing but a pool of code tries of its own."""
    known = _known_all()
    for v in values[:4]:
        m = _KNOWN_RE.fullmatch(v or "")
        if m and hmac.compare_digest(m.group(2), _known_sign(m.group(1))) and m.group(1) in known:
            return m.group(1)
    return None


def _remember_browser(now: float) -> str:
    kid = pysecrets.token_urlsafe(18)
    known = _known_all()
    known[kid] = {"at": int(now)}
    if len(known) > MAX_KNOWN:
        known = dict(sorted(known.items(), key=lambda kv: kv[1]["at"])[-MAX_KNOWN:])
    _write_private(folder() / KNOWN, json.dumps(known))
    return f"k1.{kid}.{_known_sign(kid)}"


def code_wait(kid: Optional[str], now: Optional[float] = None) -> float:
    now = time.time() if now is None else now
    if kid:
        return _code_wait(_known_all().get(kid, {}), now)
    return _code_wait(_new_pool(), now)


def code_failed(kid: Optional[str], now: Optional[float] = None) -> float:
    """Count a wrong code against its pool, journal it at most once per CODE_LOG_EVERY per pool,
    and return the wait before that pool's next try."""
    now = time.time() if now is None else now
    with _lock:
        if kid:
            known = _known_all()
            p = _pool_fail(known.get(kid, {"at": int(now)}), now, CODE_FORGET_SECONDS)
        else:
            p = _pool_fail(_new_pool(), now, CODE_FORGET_SECONDS)
        p["since"] = p.get("since", 0) + 1 if isinstance(p.get("since", 0), int) else 1
        who = "known" if kid else "new"
        if now - (p.get("logged") or 0) >= CODE_LOG_EVERY:
            _note("wrong_code", browser=who, tries=p["since"])
            p["logged"], p["since"] = now, 0
        wait = _code_wait(p, now)
        if p["n"] == CODE_FREE_TRIES:   # the moment this pool starts to wait: once, not per try
            _note("code_slowdown", browser=who, wait_seconds=int(round(wait)))
        if kid:
            known[kid] = p
            _write_private(folder() / KNOWN, json.dumps(known))
        else:
            _write_private(folder() / CODE_TRIES, json.dumps({"new": p}))
        return wait


def _code_ok(kid: Optional[str]) -> None:
    """A right code resets a known browser's own pool. The strangers' pool only forgets with time."""
    if kid:
        with _lock:
            known = _known_all()
            if kid in known:
                known[kid] = {"at": known[kid]["at"]}
                _write_private(folder() / KNOWN, json.dumps(known))


# ------------------------------------------------------------------ sessions

def _sessions_lock():
    return _file_lock("sessions.lock")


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
    _forget_unlock(nonce)


def end_all_sessions(source: Optional[str] = None) -> int:
    """Sign out every browser. The signing key is replaced too, so every cookie made before
    this is dead even if a racing write brings an old list of sessions back. So is the secret
    behind the codes: a code handed out before this cannot sign anyone back in."""
    with _sessions_lock():
        n = len([v for v in _sessions().values() if v > time.time()])
        _write_private(folder() / "cookie-key", pysecrets.token_bytes(32).hex())
        _write_private(folder() / "code-secret", pysecrets.token_bytes(32).hex())
        _write_private(folder() / "sessions.json", "{}")
    _forget_unlock()
    if source:
        _note("sessions_ended", source=source, count=n)
    return n


def open_sessions() -> int:
    now = time.time()
    return len([v for v in _sessions().values() if v > now])


# ------------------------------------------------------------------ the passphrase

PASSPHRASE = "passphrase.json"
PASS_TRIES = "passphrase-tries.json"
_pass_slots = threading.BoundedSemaphore(PASS_CHECKS_AT_ONCE)
_pass_lock = threading.Lock()

BUSY_PASS = "The passphrase check is busy. Try again in a moment."
WRONG_PASS = "That passphrase is not right."
NO_PASS = "No passphrase is set yet. Set one first, on the page of the computer that runs the dashboard."
PASS_SHAPE = f"A passphrase has {PASS_MIN} to {PASS_MAX} characters."
PASS_DIFFER = "The two passphrases you typed are not the same."
PASS_OLD = "To change the passphrase, enter the one in use now."
ONLY_HERE = "Only the user clears the passphrase, on the page of the computer that runs the dashboard."
FIRST_NOT_HERE = ("The first passphrase is set on the computer that runs the dashboard, on its own page: never over "
                  "the remote link, and by no command.")

# The first passphrase has no older one to check against, and clearing a forgotten one asks for
# none. Either would hand the link to whoever asked first: someone with the link and a code, or an
# agent. So both belong to this computer's own page, whose actions carry this source. No command
# reaches them, and the link refuses them at every level.
USER_SOURCE = "dashboard"


def _pass_here(local: bool) -> Dict:
    """``passphrase_info`` with whether THIS page may set or change it."""
    p = passphrase_info()
    return {**p, "can_set": bool(local or p["set"])}


def _pass_record() -> Optional[Dict]:
    """The stored hash, None when none is set. A file that cannot be read counts as set, and
    matches nothing: the user clears it on this computer's own page."""
    d = _read(PASSPHRASE, None)
    if d is None and not _path(PASSPHRASE).exists():
        return None
    if not isinstance(d, dict):
        return {"broken": True}
    if "hash" not in d:
        return None if "cleared_at" in d else {"broken": True}
    ok = (isinstance(d.get("salt"), str) and isinstance(d.get("hash"), str)
          and isinstance(d.get("rounds"), int) and 1000 <= d["rounds"] <= 10_000_000)
    return d if ok else {"broken": True, **{k: d[k] for k in ("set_at",) if k in d}}


def passphrase_info() -> Dict:
    """Whether a passphrase is set and when: times only, never anything about the passphrase."""
    d = _read(PASSPHRASE, None)
    d = d if isinstance(d, dict) else {}
    rec = _pass_record()
    at = d.get("set_at") if isinstance(d.get("set_at"), (int, float)) else None
    cl = d.get("cleared_at") if isinstance(d.get("cleared_at"), (int, float)) else None
    return {"set": rec is not None, "set_at": _iso(at) if (rec and at) else None,
            "cleared_at": _iso(cl) if cl else None,
            **({"unreadable": True} if rec and rec.get("broken") else {})}


def _clean_pass(value) -> str:
    if not isinstance(value, str):
        raise RemoteError(PASS_SHAPE)
    value = unicodedata.normalize("NFC", value)
    if not PASS_MIN <= len(value) <= PASS_MAX:
        raise RemoteError(PASS_SHAPE)
    return value


def _derive(value: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, rounds)


def _pass_key(nonce: Optional[str]) -> str:
    return "s:" + _label(nonce) if nonce else "local"


def _pass_tries() -> Dict:
    d = _read(PASS_TRIES, {})
    if not isinstance(d, dict):
        # unreadable: one wait from now for everyone, never no limit and never forever
        d = {"all": {"n": ALL_FREE_TRIES + 3, "last": time.time()}, "by": {}}
        _write_private(folder() / PASS_TRIES, json.dumps(d))
    by = d.get("by") if isinstance(d.get("by"), dict) else {}
    return {"all": d.get("all") if isinstance(d.get("all"), dict) else {},
            "by": {k: v for k, v in by.items() if isinstance(k, str) and isinstance(v, dict)}}


def pass_wait(nonce: Optional[str], now: Optional[float] = None) -> float:
    now = time.time() if now is None else now
    t = _pass_tries()
    mine = t["by"].get(_pass_key(nonce), {})
    return max(_pool_wait(mine if isinstance(mine, dict) else {}, now, PASS_FREE_TRIES, PASS_BASE_WAIT,
                          PASS_MAX_WAIT, PASS_FORGET),
               _pool_wait(t["all"], now, ALL_FREE_TRIES, ALL_BASE_WAIT, ALL_MAX_WAIT, ALL_FORGET))


CHANGED = "The passphrase or the level changed while this was being checked. Try again."


def _pass_state() -> Tuple:
    """The passphrase record and the approval in force. A check of the passphrase holds only for
    the state it was made against: see ``_still``."""
    rec = _pass_record() or {}
    return rec.get("salt"), rec.get("hash"), _approval()["gen"]


def _still(checked: Tuple) -> None:
    """Under ``rights.lock``: refuse when the passphrase was changed or cleared, or the level
    lowered, while the slow hash ran. Otherwise an old passphrase could act after its end."""
    if checked != _pass_state():
        raise RemoteError(CHANGED, 409)


def _check_pass(value, nonce: Optional[str], source: str) -> Tuple:
    """Raise unless ``value`` is the passphrase; return the state it was checked against, for
    ``_still``. Each try is counted BEFORE the slow hash, so tries at the same moment cannot slip
    past the count; a right one takes its own count back."""
    checked = _pass_state()
    rec = _pass_record()
    if rec is None:
        raise RemoteError(NO_PASS, 409)
    key = _pass_key(nonce)
    with _pass_lock:
        now = time.time()
        wait = pass_wait(nonce, now)
        if wait > 0:
            secs = int(wait + 0.999)
            raise RemoteError(f"Too many wrong passphrases. Try again in {secs} seconds.", 429,
                              wait_seconds=secs)
        t = _pass_tries()
        t["all"] = _pool_fail(t["all"], now, ALL_FORGET)
        t["by"][key] = _pool_fail(t["by"].get(key) or {}, now, PASS_FORGET)
        if len(t["by"]) > 64:
            t["by"] = dict(sorted(t["by"].items(), key=lambda kv: kv[1].get("last", 0))[-64:])
        _write_private(folder() / PASS_TRIES, json.dumps(t))
    ok = False
    if not rec.get("broken"):
        if not _pass_slots.acquire(timeout=3):
            _give_back(key, reset=False)   # never checked: it was not a try
            raise RemoteError(BUSY_PASS, 503)
        try:
            try:
                value = _clean_pass(value)
                want = bytes.fromhex(rec["hash"])
                got = _derive(value, bytes.fromhex(rec["salt"]), rec["rounds"])
                ok = hmac.compare_digest(got, want)
            except (RemoteError, ValueError):
                ok = False
        finally:
            _pass_slots.release()
    if ok:
        _give_back(key, reset=True)
        return checked
    n = (_pass_tries()["by"].get(key) or {}).get("n", 0)
    _note("wrong_passphrase", source=source, session=_label(nonce), tries=n)
    if n == PASS_FREE_TRIES:
        _note("passphrase_slowdown", source=source, session=_label(nonce))
    raise RemoteError(WRONG_PASS, 403)


def _give_back(key: str, reset: bool) -> None:
    """Take back the one try counted before the hash: a right passphrase, or one never checked.
    A right one also clears its own session's count; tries by others stay counted."""
    with _pass_lock:
        t = _pass_tries()
        a = t["all"]
        if isinstance(a.get("n"), int) and a["n"] > 0:
            a["n"] -= 1
        mine = t["by"].get(key) or {}
        if reset:
            t["by"][key] = {}
        elif isinstance(mine.get("n"), int) and mine["n"] > 0:
            mine["n"] -= 1
        _write_private(folder() / PASS_TRIES, json.dumps(t))


def _store_pass(value: str) -> None:
    salt = pysecrets.token_bytes(16)
    rec = {"v": 1, "kdf": "pbkdf2-sha256", "rounds": PBKDF2_ROUNDS, "salt": salt.hex(),
           "hash": _derive(value, salt, PBKDF2_ROUNDS).hex(), "set_at": int(time.time())}
    old = _read(PASSPHRASE, None)
    if isinstance(old, dict) and isinstance(old.get("cleared_at"), (int, float)):
        rec["cleared_at"] = old["cleared_at"]
    _write_private(folder() / PASSPHRASE, json.dumps(rec))


def clear_passphrase(source: str) -> Dict:
    """For a forgotten passphrase, on this computer's own page only: the passphrase is removed, the
    ceiling drops to read with keys off, every session ends, and the journal says so."""
    if source != USER_SOURCE:
        raise RemoteError(ONLY_HERE, 403)
    with _file_lock("rights.lock"):
        had = _pass_record() is not None
        _write_private(folder() / PASSPHRASE, json.dumps({"cleared_at": int(time.time())}))
        _write_private(folder() / PASS_TRIES, "{}")
        _write_approval("read")
        state.set_config_paths({"remote.access": "read", "remote.allow_keys": False})
    ended = end_all_sessions()
    _note("passphrase_cleared", source=source, had_one=had, ended_sessions=ended)
    return {"cleared": had, "ended_sessions": ended, **ceiling()}


# ------------------------------------------------------------------ raising and lowering

def _target(body: Dict) -> str:
    lvl = body.get("level") if isinstance(body, dict) else None
    if lvl not in LEVELS:
        raise RemoteError(f"level must be one of {', '.join(LEVELS)}")
    return lvl


def _info(nonce: Optional[str], local: bool) -> Dict:
    return link_info() if local else session_info(nonce)


HIGHER_ON_PAGE = "That is higher than what is in force now: raise it with your passphrase instead."


def lower(lvl: str, source: str, refusal: str = RAISE_ON_PAGE) -> Dict:
    """Lower the ceiling to ``lvl``. Always allowed; never raises. The approval goes down with
    it, so editing config.yaml back up later does not bring the old level back, and every
    unlocked session is locked again at once."""
    with _file_lock("rights.lock"):
        c = ceiling()
        if RANK[lvl] > RANK[c["level"]]:
            raise RemoteError(refusal)
        appr = _approval()["level"]
        _write_approval(_lowest(appr, lvl))          # first: a crash here leaves the lower one in force
        a, k = _split(lvl)
        state.set_config_paths({"remote.access": a, "remote.allow_keys": k})
    _forget_unlock()
    if lvl != c["level"] or appr != _lowest(appr, lvl):
        _note("lowered", source=source, **{"from": c["level"], "to": lvl})
    return ceiling()


def api_lower(body: Dict, nonce: Optional[str] = None, source: str = "dashboard", local: bool = True) -> Dict:
    lower(_target(body), source, HIGHER_ON_PAGE)
    return {"ok": True, **_info(nonce, local)}


def api_raise(body: Dict, nonce: Optional[str] = None, source: str = "dashboard", local: bool = True) -> Dict:
    """Raise the ceiling with the passphrase. Raising from a remote session unlocks that session."""
    lvl = _target(body)
    c = ceiling()
    if RANK[lvl] < RANK[c["level"]]:
        raise RemoteError("That is lower than what is in force now: lower it instead, which needs no passphrase.")
    checked = _check_pass(body.get("passphrase"), nonce, source)
    with _file_lock("rights.lock"):
        _still(checked)
        a, k = _split(lvl)
        state.set_config_paths({"remote.access": a, "remote.allow_keys": k})   # first: alone it raises nothing
        gen = _write_approval(lvl, _approval()["gen"])
    if nonce:
        _unlock(nonce, gen)
    _note("raised", source=source, session=_label(nonce), **{"from": c["level"], "to": lvl})
    return {"ok": True, **_info(nonce, local)}


def api_unlock(body: Dict, nonce: Optional[str] = None, source: str = "remote", local: bool = False) -> Dict:
    if local or not nonce:
        raise RemoteError("There is nothing to unlock on this computer's own page: it can already do everything.")
    checked = _check_pass(body.get("passphrase") if isinstance(body, dict) else None, nonce, source)
    with _file_lock("rights.lock"):
        _still(checked)
        _unlock(nonce, checked[2])
    _note("unlocked", source=source, session=_label(nonce))
    return {"ok": True, **_info(nonce, local)}


def api_set_passphrase(body: Dict, nonce: Optional[str] = None, source: str = "dashboard",
                       local: bool = True) -> Dict:
    """Set the passphrase (typed twice), or change it with the old one. Changing it locks every
    other unlocked session; the one that changed it is unlocked. The first one is set only on this
    computer's own page."""
    body = body if isinstance(body, dict) else {}
    here = local and source == USER_SOURCE
    if not here and _pass_record() is None:
        raise RemoteError(FIRST_NOT_HERE, 403)
    new, again = body.get("new"), body.get("again")
    new = _clean_pass(new)
    if not isinstance(again, str) or not hmac.compare_digest(
            new.encode("utf-8"), unicodedata.normalize("NFC", again).encode("utf-8")):
        raise RemoteError(PASS_DIFFER)
    had = _pass_record() is not None
    if had:
        if not isinstance(body.get("old"), str) or not body.get("old"):
            raise RemoteError(PASS_OLD)
        checked = _check_pass(body["old"], nonce, source)
    with _file_lock("rights.lock"):
        if had:
            _still(checked)
        if not had and _pass_record() is not None:
            raise RemoteError("A passphrase was set a moment ago. Reload the page.", 409)
        _store_pass(new)
        if had:
            _write_approval(_approval()["level"])   # a new generation: other unlocks end
        gen = _approval()["gen"]
    _forget_unlock()
    if nonce:
        _unlock(nonce, gen)
    _note("passphrase_changed" if had else "passphrase_set", source=source, session=_label(nonce))
    return {"ok": True, **_info(nonce, local)}


def api_clear_passphrase(body: Dict, nonce: Optional[str] = None, source: str = "dashboard",
                         local: bool = True) -> Dict:
    if not local:
        raise RemoteError(ONLY_HERE, 403)
    out = clear_passphrase(source)
    return {"ok": True, "cleared": out["cleared"], "ended_sessions": out["ended_sessions"], **_info(nonce, local)}


def api_end_sessions(body: Dict, nonce: Optional[str] = None, source: str = "dashboard",
                     local: bool = True) -> Dict:
    n = end_all_sessions(source)
    return {"ok": True, "ended_sessions": n, **_info(nonce, local)}


def lower_from_cli(access: Optional[str], keys: Optional[bool], source: str) -> Dict:
    """``remote --access`` / ``--keys`` on the command line: lowering only."""
    if access is not None and access not in ACCESS_LEVELS:
        raise RemoteError(f"access must be one of {', '.join(ACCESS_LEVELS)}")
    c = ceiling()
    if keys is True and not c["allow_keys"]:
        raise RemoteError(RAISE_ON_PAGE)
    a = access or c["access"]
    k = c["allow_keys"] if keys is None else bool(keys)
    want = _lvl(a, k and a == "full")
    if RANK[want] > RANK[c["level"]]:
        raise RemoteError(RAISE_ON_PAGE)
    return lower(want, source)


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


def _rights_view() -> Dict:
    """The ceiling and its two halves, the passphrase times and the code-entry wait: what both the
    command line and the local page show. Never the code, a cookie or the passphrase."""
    c = ceiling()
    out = {"access": c["access"], "allow_keys": c["allow_keys"], "level": c["level"], "says": c["says"],
           "new_sign_in_gets": SAYS[_lowest(c["level"], "view")],
           "config": dict(zip(("access", "allow_keys"), _split(c["config_level"]))),
           "approved": {"level": c["approved_level"], "at": c["approved_at"]},
           "above_approved": c["above_approved"],
           "open_sessions": open_sessions(),
           "passphrase": _pass_here(True),
           "new_browsers_wait_seconds": int(code_wait(None) + 0.999)}
    if c.get("note"):
        out["rights_note"] = c["note"]
    return out


def status() -> Dict:
    """Whether remote access is running now, its link and its rights. Never the code."""
    d = _read("status.json", {}) or {}
    running, answered = False, None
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
    out = {"running": running, "link": link,
           "listener": d.get("listener") if running else None,
           "tunnel_running": tunnel_running, **_rights_view()}
    # unlocked sessions live in the dashboard's memory; its count holds only under the same approval
    n = d.get("unlocked_sessions") if running and d.get("unlocked_gen") == _approval()["gen"] else 0
    out["unlocked_sessions"] = min(n if isinstance(n, int) else 0, out["open_sessions"])
    if tunnel_running is False:
        out["note"] = TUNNEL_DIED
    elif running and answered is None:
        out["note"] = NOT_ANSWERING
    return out


_RUNNER: List["Runner"] = []   # the remote link this process runs, if any


def link_info() -> Dict:
    """For this computer's own page (its banner): is the link on, what may it do, who is signed in."""
    r = _RUNNER[0] if _RUNNER else None
    tunnel = (r.tunnel.proc is not None and r.tunnel.proc.poll() is None) if (r and r.tunnel) else None
    return {"on": r is not None, "link": (r.link if r else None) if tunnel is not False else None,
            "tunnel_running": tunnel if (r and r.tunnel) else None,
            **_rights_view(), "unlocked_sessions": unlocked_sessions(), "risk": RISK}


def session_info(nonce: Optional[str]) -> Dict:
    """For the remote page: what this session may do now, and what the link allows."""
    return {**session_rights(nonce), "passphrase": _pass_here(False), "risk": RISK, "poll_seconds": 4}


# ------------------------------------------------------------------ rights check

def post_allowed(path: str, body: Dict, s: Dict, ceiling_level: Optional[str] = None) -> Tuple[bool, str]:
    """``s`` is what the session may do now; ``ceiling_level`` what the link allows, so a refusal
    can say whether the passphrase would help."""
    right = POST_RIGHTS.get(path)
    lvl = level(s)
    locked = ceiling_level is not None and RANK[ceiling_level] > RANK[lvl]
    if path == "/api/connections/add" and isinstance(body, dict) and \
            str(body.get("kind") or "").strip().lower() in CODE_KINDS:
        return False, REFUSED_CODE
    if right is None or right == "never":
        return False, REFUSED_CHAT if path.startswith("/api/chat/") else REFUSED_UNKNOWN
    if right in ("session", "passphrase"):
        return True, ""
    if lvl == "read":
        return False, REFUSED_READ
    if right == "stop":
        if lvl != "view" or (isinstance(body, dict) and body.get("on") is True):
            return True, ""
        if path == "/api/stop-entries":
            return False, REFUSED_LOCKED_ALLOW if locked else REFUSED_ALLOW
        return False, REFUSED_LOCKED_RESUME if locked else REFUSED_RESUME
    if lvl == "view":
        return False, REFUSED_LOCKED if locked else REFUSED_VIEW
    if right == "full":
        return True, ""
    if right == "keys":
        return (True, "") if lvl == "keys" else (False, REFUSED_LOCKED if locked else REFUSED_KEYS)
    return False, REFUSED_UNKNOWN


def get_allowed(path: str) -> Tuple[bool, str]:
    right = GET_RIGHTS.get(path)
    if right is None and path.startswith("/static/"):
        right = GET_RIGHTS["/static/"]
    if right == "view":
        return True, ""
    if path == "/api/events":
        return False, REFUSED_STREAM
    if path == "/api/chat":
        return False, REFUSED_CHAT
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

def _pass_line() -> str:
    """When the passphrase was set, on the code page too: a user who never set one can see that
    somebody did. Only the time, never anything about the passphrase itself."""
    p = passphrase_info()
    if p["set"] and p["set_at"]:
        when = p["set_at"].replace("T", " ").replace("Z", " UTC")
        return (f"A passphrase for full control was set on {when}. If you did not set it, clear it on the "
                f"computer that runs the dashboard: Manage, then Clear passphrase.")
    if p["set"]:
        return "A passphrase for full control is set."
    return ""   # a stranger with the link is not told that none is set


def login_page(message: str = "", tone: str = "") -> bytes:
    note = f'<p class="msg {tone}" role="alert">{html.escape(message)}</p>' if message else ""
    pass_line = _pass_line()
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
code{{font:12px ui-monospace,SFMono-Regular,Menlo,monospace}}
</style></head><body>
<main class="card">
<p class="brand">Open Trading Agents</p>
<h1>Enter your access code</h1>
<p>This dashboard is private. Ask your agent for the current code. It has 10 digits and changes every 10 minutes.</p>
{note}
<form method="post" action="/login" autocomplete="off">
<label for="code">Access code</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="16"
 pattern="[0-9 \\-]*" required autofocus aria-describedby="foot">
<button type="submit">Open the dashboard</button>
</form>
<p class="foot" id="foot">Once you are in, this browser stays signed in for 12 hours. What it can do
depends on how the link is set. Full control also needs your passphrase in that browser.</p>
<p class="foot">{pass_line}</p>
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
        source = "remote"    # every action over the link is journalled as the link's, not the local page's
        _snap = (0.0, "", 0.0)     # served until, the state as text without its last brace, when it was begun
        _posted = 0.0          # when the last action over the link ended: nothing older is shown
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

        def _cookie_values(self, name: str = COOKIE) -> List[str]:
            out = []
            for header in self.headers.get_all("Cookie") or []:
                for part in header.split(";"):
                    k, _, v = part.strip().partition("=")
                    if k == name:
                        out.append(v.strip())
            return out

        def _session(self) -> Optional[str]:
            for v in self._cookie_values()[:4]:
                n = session_nonce(v)
                if n:
                    return n
            return None

        def send_response(self, code, message=None):
            self._status = code   # what each action over the link answered, for the journal
            super().send_response(code, message)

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
            self._text(code, self._hide_text(obj).encode())

        def _hide_text(self, obj) -> str:
            hide = self._hidden()
            from . import plain_words   # the same words as on this computer, and the same look for a key
            return json.dumps(plain_words.payload(hide_in(obj, hide) if hide else obj), default=str)

        def _login_page(self, code: int, message: str = "", tone: str = "", extra=None) -> None:
            self._csp_sent = True
            self._send(code, login_page(message, tone), "text/html; charset=utf-8",
                       [("Content-Security-Policy", LOGIN_CSP)] + list(extra or []))

        def _page_html(self) -> bytes:
            r = session_rights(getattr(self, "_nonce", None))
            meta = html.escape(json.dumps({"access": r["access"], "allow_keys": r["allow_keys"], "says": r["says"]}))
            return super()._page_html().replace(
                b"</head>", f'<meta name="opentradingagents-remote" content="{meta}">\n</head>'.encode(), 1)

        def _link_full(self) -> bool:
            return session_rights(getattr(self, "_nonce", None))["access"] == "full"

        def _remote_info(self) -> Dict:
            return session_info(getattr(self, "_nonce", None))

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
            self._nonce = nonce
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
                try:
                    with busy.gate(self.live).inside():
                        text = self._state_part()
                except busy.Busy:
                    return self._json(503, busy.told())
                return self._text(200, f'{text}, "remote": {self._hide_text(self._remote_info())}}}'.encode())
            if path == "/api/connections/setup":
                return self._setup(urllib.parse.parse_qs(u.query).get("name", [""])[0])
            return super().do_GET()

        def _state_part(self) -> str:
            """The state for the link, open at its end for the session's own part: one for all for
            POLL_SNAPSHOT_SECONDS, but never one from before the last action over the link."""
            cls = type(self)
            until, text, begun = cls._snap
            if time.time() <= until and begun > cls._posted:
                return text
            begun = time.time()
            snap, old = self.live.state_for_page()
            # not the local page's banner, nor the chat's state: it is private to this computer
            text = snap.text(("link", hash(tuple(self._hidden()))), lambda: {
                k: v for k, v in snap.items() if k not in ("remote_link", "chat")}, self._hide_text)[:-1]
            if old:
                return f'{text}, "behind_s": {old}'
            cls._snap = (time.time() + POLL_SNAPSHOT_SECONDS, text, begun)
            return text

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
                    code, obj = 400, d.certs.fields(e, d._stored_values(name), key=True)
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
            self._nonce = nonce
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
                _note("signed_out", session=_label(nonce))
                return self._send(200, b'{"ok": true}', "application/json",
                                  [("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict")])
            if not self._token_ok():
                return self._refuse(403, "this page is out of date. Reload the dashboard page and try again")
            try:
                body = json.loads(self._body or b"{}")
            except ValueError:
                return self._json(400, {"error": "the request was not readable"})
            r = session_rights(nonce)
            ok, why = post_allowed(path, body, r, r["ceiling"]["level"])
            if not ok:
                return self._json(403, {"error": why, "remote_refused": True})
            type(self)._posted = time.time()
            # Before as well as after: the browser has the answer, and may ask again, before the lines
            # below are done (the journal line about the action is written first)
            fresh = POST_RIGHTS.get(path) in FRESH_SETUP_RIGHTS
            if fresh:
                with _setup_lock:
                    SETUP_CACHE.clear()
            self._status = 0
            try:
                super().do_POST()
            finally:
                # also when the browser hung up or the route failed: the action may have been done
                type(self)._posted = time.time()
                if POST_RIGHTS.get(path) in ACTION_RIGHTS:
                    # Every action over the link, whatever the route writes itself. Never its body.
                    _note("action", route=path, status=self._status, session=_label(nonce))
            if fresh:
                with _setup_lock:
                    SETUP_CACHE.clear()   # something changed: the next setup read is fresh

        def _login(self):
            # One code check at a time, for everyone: parallel guesses cannot slip past the count.
            with _lock:
                return self._login_locked()

        def _login_locked(self):
            now = time.time()
            kid = known_browser(self._cookie_values(KNOWN_COOKIE))
            wait = code_wait(kid, now)
            if wait > 0:
                secs = int(wait + 0.999)
                who = "this browser" if kid else "browsers that have not signed in here before"
                return self._login_page(429, f"Too many wrong codes from {who}. Try again in {secs} "
                                             f"second{'s' if secs != 1 else ''}. Anyone already signed in "
                                             f"keeps working.", "wait")
            try:
                form = urllib.parse.parse_qs(self._body.decode("utf-8", "replace"), max_num_fields=4)
            except ValueError:
                form = {}
            entered = (form.get("code") or [""])[0]
            cookie = sign_in(entered, now)
            if cookie:
                extra = [("Location", "/"),
                         ("Set-Cookie", f"{COOKIE}={cookie}; Path=/; Max-Age={SESSION_SECONDS}; "
                                        f"HttpOnly; Secure; SameSite=Strict")]
                if kid:
                    _code_ok(kid)
                else:
                    extra.append(("Set-Cookie", f"{KNOWN_COOKIE}={_remember_browser(now)}; Path=/; "
                                                f"Max-Age={KNOWN_SECONDS}; HttpOnly; Secure; SameSite=Strict"))
                _note("signed_in", session=_label(cookie.split(".")[2]), browser="known" if kid else "new")
                self._csp_sent = True
                return self._send(303, b"", "text/plain", extra)
            wait = code_failed(kid, now)
            more = (f" Wait {int(wait + 0.999)} seconds before the next try." if wait > 0 else "")
            return self._login_page(401, f"That code did not work.{more}", "bad")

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


# The tunnel's guard: a tiny process between the dashboard and cloudflared. It holds the read end
# of a pipe whose write end only the dashboard holds, so when the dashboard ends in any way, kill -9
# included, the pipe closes and the guard stops cloudflared. If cloudflared ends, the guard ends,
# and the dashboard sees it. If the guard itself is killed, the dashboard (still running) stops
# cloudflared by its process ID; on Linux cloudflared also gets SIGTERM from the kernel when its
# parent dies. On Windows the pipe works the same way; there is no kernel signal.
GUARD = r"""
import os, signal, subprocess, sys, threading, time
kw = {}
if sys.platform.startswith("linux"):
    def _with_parent():
        try:
            import ctypes
            ctypes.CDLL(None).prctl(1, signal.SIGTERM)   # PR_SET_PDEATHSIG: end with this guard
        except Exception:
            pass
    kw["preexec_fn"] = _with_parent
p = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, **kw)
sys.stdout.write(str(p.pid) + "\n")
sys.stdout.flush()
done = threading.Event()
for name in ("SIGTERM", "SIGINT", "SIGHUP"):
    if hasattr(signal, name):
        signal.signal(getattr(signal, name), lambda *_: done.set())
def pipe():
    try:
        while os.read(0, 64):
            pass
    except OSError:
        pass
    done.set()
threading.Thread(target=pipe, daemon=True).start()
while not done.wait(0.2):
    if p.poll() is not None:
        os._exit(0)
if p.poll() is None:
    p.terminate()
    for _ in range(50):
        if p.poll() is not None:
            break
        time.sleep(0.1)
    else:
        p.kill()
        p.wait()
os._exit(0)
"""


def _alive(pid: Optional[int]) -> bool:
    """POSIX only: on Windows ``os.kill(pid, 0)`` would end the process instead of asking."""
    if not pid or os.name == "nt":
        return False
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


class Tunnel:
    """A cloudflared quick tunnel this process started, and only that one, behind its guard.
    Nothing is ever downloaded: an installed cloudflared is used, or none."""

    def __init__(self, port: int, exe: Optional[str] = None, wait: float = 25.0):
        self.port, self.wait = port, wait
        self.exe = find_cloudflared(exe)
        self.proc: Optional[subprocess.Popen] = None   # the guard
        self.child_pid: Optional[int] = None           # cloudflared itself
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
        # stdin is the pipe the guard watches; nothing is ever written to it. Our end is not passed
        # to any other program (Python opens it close-on-exec), so only this process holds it.
        self.proc = subprocess.Popen([sys.executable, "-I", "-c", GUARD] + cmd, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        line = self.proc.stdout.readline().strip()
        self.child_pid = int(line) if line.isdigit() else None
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

    def orphan_check(self, guard: Optional[subprocess.Popen] = None) -> None:
        """After the guard ended: if it was killed, cloudflared may still run without it. End it."""
        g = guard or self.proc
        if g is None or g.returncode is None or g.returncode == 0 or not self.child_pid:
            return
        if os.name == "nt" or _alive(self.child_pid):
            try:
                os.kill(self.child_pid, signal.SIGTERM)
            except OSError:
                pass

    def stop(self) -> None:
        p, self.proc = self.proc, None
        if p is None:
            return
        if p.poll() is None:
            try:
                p.stdin.close()   # the guard sees the pipe close and stops cloudflared
            except OSError:
                pass
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(5)
        self.orphan_check(p)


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
        self.link: Optional[str] = None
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
        self.link = link
        write_status(listener=self.listener, link=link, started_at=int(time.time()),
                     tunnel=out["tunnel"], tunnel_pid=self.tunnel.child_pid if proc else None,
                     guard_pid=proc.pid if proc else None,
                     tunnel_running=True if proc else None)
        if proc is not None:
            threading.Thread(target=self._watch_tunnel, args=(proc,), daemon=True).start()
        if self not in _RUNNER:
            _RUNNER[:] = [self]
        _counts_changed()
        _note("link_started", tunnel=out["tunnel"], level=ceiling()["level"])   # never the link itself
        return out

    def _watch_tunnel(self, proc) -> None:
        """This process holds the tunnel, so it notices the exit itself and says so in the status
        file. It is not started again on its own: a new tunnel is a new link to hand over."""
        proc.wait()
        if self.tunnel is not None:
            self.tunnel.orphan_check(proc)   # the guard was killed: cloudflared must not outlive it
        if not self._stopping:
            self.link = None
            update_status(tunnel_running=False, link=None)
            _note("tunnel_stopped")

    def stop(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        if self.tunnel:
            self.tunnel.stop()
        if self in _RUNNER:
            _RUNNER[:] = []
            _note("link_stopped")
        try:
            if self.thread.is_alive():
                self.server.shutdown()
            self.server.server_close()
        except Exception:  # noqa: BLE001 - stopping must never raise on the way out
            pass
        clear_status()
