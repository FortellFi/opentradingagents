"""Alerts that reach the user when they are away from this computer. Optional, off by default.

The dashboard already shows notices in an open browser tab. This sends the few that matter to a
service the user already uses (a webhook: plain JSON, Slack, Discord, a Telegram bot or ntfy), and
can call an outside "still alive" address while the engine really works, so an outside monitor
warns the user when this computer sleeps or the engine hangs.

With nothing set up, nothing here runs: no thread, no network call.

How it works
* The user adds a channel on the dashboard page only (Connections > Away alerts). The address or
  bot token is a secret: it goes into ``secrets.py`` (the macOS Keychain, or a file in the user folder) and
  never into ``alerts.json``, a log, the journal, an error text, an API answer or the CLI. Only a
  masked form (the host and the last 4 characters) is shown anywhere.
* A background worker in the dashboard process reads the NEW lines of the trade journal
  (``trades.jsonl``) and of the state journal (``journal.jsonl``) from where it stopped, plus the
  venue check file (``checks.json``). It never takes a trading lock and never calls into the
  engine: the engine only marks ``beat()`` after each real round of its loops. Lines written by
  the command line (the kill switch, a news check) are read the same way.
* Each journal event maps to one level (``EVENT_LEVELS``); each channel has its own levels. Every
  message is plain text built from fixed words, with the data in it (strategy, market,
  connection names) defanged and escaped for the target format, so it cannot make a link, a
  mention or formatting. It carries no keys, account numbers or order ids, and no money amount
  unless the channel's ``amounts`` switch is on. It never holds a link or a command that acts on
  trading: alerts go one way.
* Delivery: a bounded queue, a timeout on each request, a few retries with growing waits, at most
  ``CAP_PER_MINUTE`` messages a minute per channel and then one "and N more", no duplicates after
  a restart (where reading stopped and what was sent are saved), and messages older than
  ``MAX_AGE`` dropped rather than sent hours late (a late one shows its original time). Failures
  are kept per channel for the page and the CLI and are never journalled.
* Network rules: HTTPS only; no redirects followed; the address is resolved once, every address
  it resolves to is checked, and the connection is made to exactly that checked address (so a
  name that changes its answer between the check and the connection cannot reach anything else).
  Loopback, private, link-local, cloud metadata and other non-public addresses are refused,
  unless the user ticked "my own receiver on my network" for that channel; link-local and
  metadata addresses are refused even then.
"""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

from . import kept, secrets, state

FILE = "alerts.json"           # channels (no secrets), the daily time, the masked ping address
STATE = "alerts_state.json"    # where reading stopped, what waits to go, what was sent, how it went
SOURCES = ("trades.jsonl", "journal.jsonl")
SERVICES = {"json": "Webhook (JSON)", "slack": "Slack", "discord": "Discord",
            "telegram": "Telegram bot", "ntfy": "ntfy"}
LEVELS = ("urgent", "decisions", "trades", "daily")
DEFAULT_LEVELS = {"urgent": True, "decisions": True, "trades": False, "daily": False}
_RANK = {lv: i for i, lv in enumerate(LEVELS)}

TICK = 3.0               # seconds between rounds of the worker
TIMEOUT = 8.0            # seconds for each connect and each read of one request
TOTAL_TIMEOUT = 15.0     # seconds for one whole request, however slowly the receiver answers
RETRY_WAITS = (5, 20, 60)  # waits before the 2nd, 3rd and 4th try; then the message is given up
CAP_PER_MINUTE = 6       # per channel; the rest become one "and N more"
MAX_QUEUE = 200          # messages waiting, all channels together
LATE_AFTER = 120         # a message sent this many seconds after its event shows its own time
MAX_AGE = 3600           # older than this: dropped, never sent
READ_LIMIT = 256 * 1024  # bytes read from one journal file in one round
UNREADABLE = "too_long_to_read"   # stands for a journal line longer than that
SENT_KEPT = 1000         # ids of sent messages remembered, so a restart sends none twice
PING_EVERY = 300         # seconds between still-alive calls
BEAT_FRESH = 180         # each engine loop must have finished a round this recently for a ping
ENGINE_LOOPS = ("reconcile", "poll")
SLEPT_AFTER = 60         # this long between two rounds of the worker: the computer was asleep
POSITIONS_LATE_AFTER = 120  # open positions not checked for this long: an urgent message of its own
STALL_ALERT_AFTER = 600  # the engine loops stuck this long: an urgent message (computer awake)
VENUE_DOWN_AFTER = 600   # a venue whose positions cannot be read for this long: urgent
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
_TG_TOKEN = re.compile(r"^\d{5,16}:[A-Za-z0-9_-]{30,64}$")
_TG_CHAT = re.compile(r"^(-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{4,31})$")
_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_METADATA = {ipaddress.ip_address(a) for a in ("169.254.169.254", "fd00:ec2::254", "100.100.100.200")}
_NAT64 = ipaddress.ip_network("64:ff9b::/96")   # an IPv6 gateway's way to write an IPv4 address
#: The phrases ``risk.check`` uses when a loss limit stops new entries (dashboard/risk.py).
_LOSS_PHRASES = (("daily", "reached your daily max"), ("total", "which reached your limit of"))
_CLOSE_WORDS = {"stop_loss": "stop hit", "take_profit": "target hit", "trailing_stop": "trailing stop hit",
                "app": "closed by the app", "system": "closed by the venue", "elsewhere": "closed elsewhere"}

#: Which journal event goes to which level (the event names are the engine's own).
EVENT_LEVELS = {
    "open_unprotected": "urgent",      # opened, stop refused and the close failed too
    "open_confirmed": "urgent",        # only when stop_seen is False: open with no stop found
    "close_failed": "urgent",          # the venue refused the close several times in a row
    "open_unknown": "urgent",          # sent; whether it filled is unknown
    "rejected": "urgent",              # only when the reason is a loss limit reached
    "kill_switch": "urgent",           # everything stopped, or resumed
    "approval_requested": "decisions",
    "news_check": "decisions",         # only a concern that waits for the user (journal.jsonl)
    "opened": "trades",
    "closed": "trades",
}


class AlertError(ValueError):
    """Plain words for the user. Never contains an address, a token or a venue's text."""


class _Delivery(Exception):
    def __init__(self, words: str, retry: bool):
        super().__init__(words)
        self.words, self.retry = words, retry


# ------------------------------------------------------------------ settings

def _conf() -> Dict:
    try:
        c = state.read_json(FILE, {})
    except (OSError, ValueError):
        c = {}
    c = c if isinstance(c, dict) else {}
    c.setdefault("channels", {})
    c.setdefault("daily_at", "20:00")
    c.setdefault("ping", None)
    return c


def _save_conf(c: Dict) -> None:
    state.write_json(FILE, c)


def configured(c: Optional[Dict] = None) -> bool:
    c = _conf() if c is None else c
    return bool(c["channels"] or c.get("ping"))


def _secret_name(name: str) -> str:
    return f"alerts.channel.{name}"   # a dot: a trading connection name can never hold one


PING_SECRET = "alerts.ping"


def _mask(host: str, secret: str) -> str:
    """The host, and the last 4 characters of a long secret part (a path or a token, never the host's
    own letters). A short one is not shown at all: 4 characters would be too much of it."""
    host = ".".join(p if len(p) <= 16 else p[:3] + "…" for p in host.split("."))   # some hosts are a secret
    last = re.split(r"[/?&=:]", secret)[-1]
    return f"{host} …{last[-4:]}" if len(last) >= 16 else host


def _secret_values(sec: Optional[Dict]) -> List[str]:
    """Every value worth hiding: the whole secret and each part of an address's path."""
    out = []
    for v in (sec or {}).values():
        v = str(v or "")
        out.append(v)
        if "://" in v:
            u = urllib.parse.urlsplit(v)
            out += [p for p in re.split(r"[/?&=]", u.path + "?" + u.query) if len(p) >= 6]
    return out


# ------------------------------------------------------------------ network rules

def _parts(url: str) -> Tuple[str, int, str]:
    if not isinstance(url, str) or any(ord(ch) < 33 or ord(ch) == 127 for ch in url.strip()):
        raise AlertError("the address has spaces or hidden characters in it")
    try:
        u = urllib.parse.urlsplit(url.strip())
        port = u.port or 443
    except ValueError:
        raise AlertError("the address could not be read") from None
    if u.scheme.lower() != "https":
        raise AlertError("the address must start with https://")
    if u.username is not None or u.password is not None:
        raise AlertError("the address must not hold a user name or password before the host")
    if not u.hostname:
        raise AlertError("the address has no host")
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    return u.hostname, port, path


def refused(ip, allow_local: bool = False) -> Optional[str]:
    """Why this address is not sent to, or None when it may be."""
    ip = ipaddress.ip_address(ip)
    if isinstance(ip, ipaddress.IPv6Address):
        nat64 = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if ip in _NAT64 else None
        for inner in (ip.ipv4_mapped, ip.sixtofour, nat64):
            if inner is not None:
                return refused(inner, allow_local)
    if ip in _METADATA or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return "a link-local, cloud metadata or reserved address"
    if ip.is_global:
        return None
    if allow_local and (ip.is_private or ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")):
        return None
    return "a local or private address"


def _resolve(host: str, port: int, allow_local: bool) -> List[Tuple]:
    """Resolve once and check EVERY answer; only these checked addresses are connected to."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise _Delivery("the receiver's name could not be found", True) from None
    if not infos:
        raise _Delivery("the receiver's name could not be found", True)
    for info in infos:
        why = refused(info[4][0].split("%")[0], allow_local)
        if why:
            hint = "" if allow_local or "metadata" in why else \
                " (for your own receiver at home, tick that choice on the page)"
            raise _Delivery(f"the receiver is at {why}, which is refused{hint}", False)
    return [info[4] for info in infos]


class _PinnedHTTPS(http.client.HTTPSConnection):
    """HTTPS to one address chosen beforehand; the certificate is still checked for the host."""

    def __init__(self, host: str, port: int, addr: Tuple, timeout: float):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._addr = addr

    def connect(self):
        sock = socket.create_connection((self._addr[0], self._addr[1]), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host, do_handshake_on_connect=False)
        self.sock.do_handshake()   # after ``self.sock`` is set, so ``_send`` can cut it off too


def _connection(host: str, port: int, addr: Tuple, timeout: float):
    return _PinnedHTTPS(host, port, addr, timeout)


def _send(url: str, body: Optional[bytes], headers: Dict[str, str], allow_local: bool,
          method: str = "POST") -> None:
    """One request. Raises ``_Delivery`` with plain words; never the address or its answer."""
    try:
        host, port, path = _parts(url)
    except AlertError as e:
        raise _Delivery(str(e), False) from None
    conn, live, late = None, [], threading.Event()

    def cut() -> None:
        """A receiver that sends one byte at a time never hits a read timeout: end it from outside."""
        late.set()
        for s in live + [getattr(conn, "sock", None)]:
            try:
                socket.socket.shutdown(s, socket.SHUT_RDWR)
            except (OSError, TypeError):
                pass
    timer = threading.Timer(TOTAL_TIMEOUT, cut)
    timer.daemon = True
    timer.start()
    try:
        addrs = _resolve(host, port, allow_local)[:3]
        for i, addr in enumerate(addrs):      # an IPv6 address first, on a network without IPv6
            conn = _connection(host, port, addr, TIMEOUT)
            try:
                conn.connect()
                live.append(conn.sock)
                break
            except ssl.SSLError:
                raise
            except OSError:
                conn.close()
                if i == len(addrs) - 1 or late.is_set():
                    raise
        if late.is_set():
            raise socket.timeout()
        conn.request(method, path, body=body, headers={"User-Agent": "opentradingagents-alerts",
                                                        "Connection": "close", **headers})
        code = conn.getresponse().status   # the body is not read: nothing in it is used
    except socket.timeout:
        raise _Delivery("the receiver did not answer in time", True) from None
    except ssl.SSLCertVerificationError:
        raise _Delivery("the receiver's certificate is not trusted", False) from None
    except ssl.SSLError:
        raise _Delivery("the receiver did not answer in time" if late.is_set()
                        else "the secure connection to the receiver failed", True) from None
    except ConnectionRefusedError:
        raise _Delivery("the receiver refused the connection", True) from None
    except (OSError, http.client.HTTPException, ValueError):
        raise _Delivery("the receiver did not answer in time" if late.is_set()
                        else "the connection to the receiver failed", True) from None
    finally:
        timer.cancel()
        if conn is not None:
            conn.close()
    if 300 <= code < 400:
        raise _Delivery(f"the receiver answered {code}, a redirect, which is not followed", False)
    if code == 429 or code >= 500:
        raise _Delivery(f"the receiver answered {code}", True)
    if code >= 400:
        raise _Delivery(f"the receiver answered {code}: check the address on the page", False)


# ------------------------------------------------------------------ message text

_DEFANG = str.maketrans({"@": "＠", ".": "․", "/": "∕", ":": "∶", "#": "＃"})


def data(value, limit: int = 40) -> str:
    """Text from a strategy, a venue or a file: printable, short, and unable to form a link,
    a mention, a domain name, a hashtag or a bot command in any receiver."""
    s = " ".join("".join(ch for ch in str(value if value is not None else "") if ch.isprintable()).split())
    if len(s) > limit:
        s = s[:limit - 1] + "…"
    return s.translate(_DEFANG)


def _slack(t: str) -> str:   # docs.slack.dev/messaging/formatting-message-text#escaping
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _discord(t: str) -> str:  # markdown characters escaped; mentions also switched off below
    return re.sub(r"([\\*_~`|>#\[\]()<@:-])", r"\\\1", t)


def text_of(msg: Dict, amounts: bool, now: Optional[float] = None) -> str:
    now = time.time() if now is None else now
    lines = [msg["title"]] + list(msg.get("lines") or []) + (list(msg.get("money") or []) if amounts else [])
    if now - msg["at"] > LATE_AFTER:
        lines.append(f"From {time.strftime('%H:%M %Z', time.localtime(msg['at']))}, sent late.")
    return "\n".join(lines)


def payload(service: str, msg: Dict, sec: Dict, amounts: bool,
            now: Optional[float] = None) -> Tuple[str, bytes, Dict[str, str]]:
    """The address, body and headers one service needs (see the docs linked in each line)."""
    text = text_of(msg, amounts, now)
    js = {"Content-Type": "application/json"}
    if service == "slack":      # docs.slack.dev/messaging/sending-messages-using-incoming-webhooks
        return sec["url"], json.dumps({"text": _slack(text), "mrkdwn": False, "parse": "none"}).encode(), js
    if service == "discord":    # docs.discord.com/developers/resources/webhook#execute-webhook
        body = {"content": _discord(text)[:2000], "allowed_mentions": {"parse": []}, "flags": 4}
        return sec["url"], json.dumps(body).encode(), js
    if service == "telegram":   # core.telegram.org/bots/api#sendmessage (no parse_mode: plain text)
        url = f"https://api.telegram.org/bot{sec['token']}/sendMessage"
        body = {"chat_id": sec["chat_id"], "text": text[:4096], "link_preview_options": {"is_disabled": True}}
        return url, json.dumps(body).encode(), js
    if service == "ntfy":       # docs.ntfy.sh/publish (plain text unless Markdown is asked for)
        return sec["url"], text.encode("utf-8"), {
            "Content-Type": "text/plain; charset=utf-8", "Title": msg["title"],
            "Priority": "high" if msg["level"] == "urgent" else "default"}
    body = {"source": "opentradingagents", "id": msg["id"], "level": msg["level"], "kind": msg["kind"],
            "title": msg["title"], "text": text, "at": msg["at"], "late": (time.time() if now is None else now) - msg["at"] > LATE_AFTER}
    return sec["url"], json.dumps(body).encode(), js


# ------------------------------------------------------------------ journal events -> messages

def _side(v) -> str:
    return "SHORT" if str(v or "").lower() in ("short", "sell") else "LONG"


def _what(row: Dict, order: Optional[Dict] = None) -> str:
    o = order or {}
    sym = data(row.get("symbol") or o.get("symbol"), 24)
    strat = data(row.get("strategy") or o.get("strategy"), 40)
    conn = data(row.get("connection"), 32)
    head = " ".join(p for p in (_side(row.get("side") or o.get("side")), sym) if p)
    return " · ".join(p for p in (head, strat, f"on {conn}" if conn else "") if p)


def _msg(mid: str, at, level: str, kind: str, title: str, lines: List[str],
         money: Optional[List[str]] = None, **extra) -> Dict:
    return {"id": mid, "at": int(at), "level": level, "kind": kind, "title": title,
            "lines": lines, "money": money or [], **extra}


def _clock(ts) -> str:
    return time.strftime("%H:%M %Z", time.localtime(ts))


def _r_of(rows: List[Dict], close: Dict) -> Optional[float]:
    """The result in R: the P&L over what the trade risked at its first stop."""
    pnl = close.get("pnl")
    if not isinstance(pnl, (int, float)):
        return None
    for r in reversed(rows):
        if r.get("event") == "opened" and r.get("connection") == close.get("connection") \
                and r.get("symbol") == close.get("symbol") and r.get("at", 0) <= close.get("at", 0):
            try:
                risk = abs(float(r["entry"]) - float(r.get("initial_stop") or r["stop"])) * float(close.get("qty") or r["qty"])
            except (KeyError, TypeError, ValueError):
                return None
            return round(pnl / risk, 2) if risk > 0 else None
    return None


def classify(source: str, row: Dict, mid: str, rows_for_r=None) -> Optional[Dict]:
    """The message one journal entry makes, or None. ``rows_for_r`` gives the trade rows that
    a closed trade's result in R is read from (called only for a close)."""
    ev, at = row.get("event"), row.get("at") or time.time()
    if source == "journal.jsonl":
        if ev == "news_check" and row.get("result") == "concern" and row.get("decision") is None:
            step = "going live" if row.get("step") == "live" else "paper"
            return _msg(mid, at, "decisions", "news_waiting", "News check waiting for you",
                        [f"{data(row.get('strategy'))} on {data(row.get('symbol'), 24)}, before {step}",
                         "Answer it on the dashboard."])
        return None
    if ev == UNREADABLE:
        return _msg(mid, at, "urgent", "unreadable", "An event could not be read",
                    ["One entry was too long for an alert. See the dashboard."])
    if ev == "open_unprotected":
        return _msg(mid, at, "urgent", "no_stop", "Open without a stop",
                    [_what(row), "The venue refused its stop and the close after it. Close it at the venue now."])
    if ev == "open_confirmed" and row.get("stop_seen") is False:
        return _msg(mid, at, "urgent", "no_stop", "No stop found at the venue",
                    [_what(row), "Its fill is now known, but no stop-loss was found. Check it at the venue."])
    if ev == "close_failed":
        if row.get("held"):   # waiting for the user's answer: nothing is trying to close it
            return _msg(mid, at, "urgent", "close_failed", "Still open, not covered by Stop all",
                        [_what(row), "The app cannot tell if this trade is its own, so it does not close it. "
                                     "Close it at the venue, or answer on the dashboard."])
        n, bare = row.get("attempts"), row.get("unprotected")
        return _msg(mid, at, "urgent", "close_failed", "Close failed, still open",
                    [_what(row), (f"{int(n)} closes refused in a row. " if isinstance(n, int) else "")
                     + ("It has NO stop at the venue. Close it there now." if bare else
                        "Still trying. Its stop stays at the venue." if bare is False else
                        "Still trying. Check it and its stop at the venue.")])
    if ev == "open_unknown":
        return _msg(mid, at, "urgent", "unknown", "Order result unknown",
                    [_what(row), "Sent, but the venue did not say if it filled. Tracked as open until it does."])
    if ev == "rejected":
        text = " ".join(str(x) for x in (row.get("reasons") or []))
        for which, phrase in _LOSS_PHRASES:
            if phrase in text:
                day = time.strftime("%Y-%m-%d", time.gmtime(at))
                return _msg(f"loss:{data(row.get('connection'))}:{which}:{day}", at, "urgent", "loss_limit",
                            "Loss limit reached",
                            [f"{data(row.get('connection'), 32)}: {'daily' if which == 'daily' else 'total'} loss limit reached",
                             "No new entries are placed."])
        return None
    if ev == "kill_switch":
        if row.get("on") is False:
            return _msg(mid, at, "urgent", "kill_off", "Trading resumed", ["The kill switch is off."])
        return _msg(mid, at, "urgent", "kill_on", "Everything stopped",
                    ["The kill switch is on: waiting approvals skipped, positions closing."])
    if ev == "approval_requested":
        a = (state.read_json("approvals.json", {}) or {}).get(f"{row.get('signal')}@{row.get('connection')}") or {}
        exp = a.get("expires_at")
        if not isinstance(exp, (int, float)) or a.get("status") not in (None, "pending"):
            exp = None
        return _msg(mid, at, "decisions", "approval", "Approval waiting",
                    [_what(row, row.get("order")), ("Its candle closed while the app was off or asleep. "
                                                     if row.get("asked_kind") == "late" else "")
                     + (f"Expires {_clock(exp)}. " if exp else "") + "Answer it on the dashboard."],
                    expires=int(exp) if exp else None)
    if ev == "opened":
        money = []
        if isinstance(row.get("entry"), (int, float)) and isinstance(row.get("qty"), (int, float)):
            money = [f"Size {row['qty']:g} at {row['entry']:g}"]
        return _msg(mid, at, "trades", "opened", "Trade opened", [_what(row)], money)
    if ev == "closed":
        r = _r_of(rows_for_r() if rows_for_r else [], row)
        res = (f"{r:+.2f}R" if r is not None else "result not known")
        why = _CLOSE_WORDS.get(row.get("close_reason"), "closed at the venue")
        money = [f"P&L {row['pnl']:+.2f} USD"] if isinstance(row.get("pnl"), (int, float)) else []
        return _msg(mid, at, "trades", "closed", "Trade closed", [_what(row), f"{res} · {why}"], money)
    return None


def daily_summary(rows: List[Dict], now: float, open_now: int, kill_on: bool) -> Dict:
    since = now - 86_400
    opens, n_open, closes, rs, pnl, urgent = {}, 0, 0, [], 0.0, 0
    for r in rows:
        ev = r.get("event")
        if ev == "opened":
            opens[(r.get("connection"), r.get("symbol"))] = r
        if r.get("at", 0) < since:
            continue
        if ev == "opened":
            n_open += 1
        elif ev == "closed":
            closes += 1
            o = opens.get((r.get("connection"), r.get("symbol")))
            rr = _r_of([o] if o else [], r)
            if rr is not None:
                rs.append(rr)
            if isinstance(r.get("pnl"), (int, float)):
                pnl += r["pnl"]
        elif ev in ("open_unprotected", "close_failed", "open_unknown"):
            urgent += 1
    won = sum(1 for x in rs if x > 0)
    lines = [f"{closes} closed · {won} won · {len(rs) - won} lost · {sum(rs):+.2f}R",
             f"{n_open} opened · {open_now} open now" + (" · kill switch ON" if kill_on else ""),
             f"{urgent} urgent in the last 24 hours"]
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    return _msg(f"daily:{day}", now, "daily", "daily", "Daily summary", lines, [f"P&L {pnl:+.2f} USD, closed trades"])


def _with_log_code(msg: Dict) -> Dict:
    """The daily message with today's short code of the activity log (logchain.py), so the code is
    kept where the files on this computer cannot reach it, and a line when the log is not as it was
    written, or when that could not be told."""
    from . import logchain
    got = logchain.check()   # never raises: a check that failed is said
    try:
        code = [f"Log code {logchain.new_code()['code']}"]
    except Exception:  # noqa: BLE001 - the message goes out without it, and says so
        code, got = [], {"state": "failed"}
    word = {"edited": "The activity log was changed. See Activity on the dashboard.",
            "not_checked": "A part of the activity log could not be checked. See Activity on the dashboard.",
            "failed": "The activity log could not be checked."}.get(got["state"])
    return {**msg, "lines": msg["lines"] + code + ([word] if word else [])}


# ------------------------------------------------------------------ the engine's heartbeat

_beats: Dict[str, float] = {}


def beat(loop: str) -> None:
    """Called by an engine loop after a round that really finished. Never raises, never blocks."""
    try:
        _beats[loop] = time.time()
    except Exception:  # noqa: BLE001
        pass


def engine_fresh(now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    return all(now - _beats.get(n, 0.0) <= BEAT_FRESH for n in ENGINE_LOOPS)


# ------------------------------------------------------------------ the worker

_lock = threading.RLock()
_worker: Optional["Worker"] = None
AUTOSTART = True   # tests switch this off and drive ``Worker.tick`` themselves


def _blank_state() -> Dict:
    return {"cursor": {}, "queue": [], "sent": [], "channels": {}, "daily": {}, "venue": {},
            "ping": {}, "engine": {}, "worker": {}}


def _load_state() -> Dict:
    try:
        s = state.read_json(STATE, None)
    except (OSError, ValueError):
        s = None
    base = _blank_state()
    if isinstance(s, dict):
        base.update({k: v for k, v in s.items() if k in base and isinstance(v, type(base[k]))})
    return base


class Worker:
    """Reads the journals, queues and sends. One per dashboard process."""

    def __init__(self):
        self.st = _load_state()
        self.window: Dict[str, List[float]] = {}   # channel -> when its last messages went
        self.started = time.time()
        self.ended: Optional[float] = None         # when the last round ended
        self._positions_told = 0.0                 # the late position check already said: its last round
        self._told_not_saved: Optional[int] = None   # the full disk already said (kept.py)
        self.stop = threading.Event()
        self._dirty = True
        self.publish()

    def publish(self) -> None:
        """A copy for ``status``. The engine loops ask for the status while building the page, so it
        must never wait for ``_lock``, which a round holds while it talks to a slow receiver."""
        self.public = json.loads(json.dumps({**{k: self.st[k] for k in ("channels", "ping", "worker")},
                                             "queue": [{"ch": q["ch"]} for q in self.st["queue"]]}))

    # -- persistence
    def save(self) -> None:
        with _lock:
            self.st["sent"] = self.st["sent"][-SENT_KEPT:]
            self.publish()
            try:
                state.write_json(STATE, self.st)
                self._dirty = False
            except OSError:
                pass

    def ch(self, name: str) -> Dict:
        return self.st["channels"].setdefault(name, {"sent": 0, "fails_in_row": 0})

    # -- reading
    def read_new(self, source: str) -> List[Tuple[str, Dict]]:
        p = state.home() / source
        cur = self.st["cursor"].get(source)
        try:
            stt = p.stat()
        except FileNotFoundError:
            if cur is None:
                self.st["cursor"][source] = {"ino": None, "pos": 0}
                self._dirty = True
            return []
        if cur is None:   # first start: what is already there is history, not news
            self.st["cursor"][source] = {"ino": stt.st_ino, "pos": stt.st_size}
            self._dirty = True
            return []
        pos = int(cur.get("pos") or 0)
        if cur.get("ino") not in (None, stt.st_ino) or stt.st_size < pos:
            pos = 0       # the file was replaced: read it again; sent ids and the age rule stop repeats
        if stt.st_size == pos:
            return []
        with open(p, "rb") as f:
            f.seek(pos)
            chunk = f.read(READ_LIMIT)
        end = chunk.rfind(b"\n")
        skip = bool(cur.get("skip"))
        if end < 0:
            if skip or len(chunk) >= READ_LIMIT:   # one line longer than a round reads: pass over it
                self.st["cursor"][source] = {"ino": stt.st_ino, "pos": pos + len(chunk), "skip": True}
                self._dirty = True
            return []     # else a line still being written
        out = []
        if skip:          # the end of that long line: it could have been anything, so say so
            out.append((hashlib.sha256(f"{source}|long|{pos}".encode()).hexdigest()[:20],
                        {"at": int(time.time()), "event": UNREADABLE}))
            first = chunk.find(b"\n") + 1
            pos, chunk, end = pos + first, chunk[first:], end - first
        if end < 0:       # nothing but that end
            self.st["cursor"][source] = {"ino": stt.st_ino, "pos": pos}
            self._dirty = True
            return out
        for raw in chunk[:end].split(b"\n"):
            try:
                row = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if isinstance(row, dict) and isinstance(row.get("event"), str):
                out.append((hashlib.sha256(source.encode() + b"|" + raw).hexdigest()[:20], row))
        self.st["cursor"][source] = {"ino": stt.st_ino, "pos": pos + end + 1}
        self._dirty = True
        return out

    def _trade_rows(self) -> List[Dict]:
        from . import trader
        return trader._journal_rows()[0]

    # -- queueing
    def enqueue(self, msg: Dict, conf: Dict) -> None:
        sent = set(self.st["sent"])
        queued = {(q["ch"], q["id"]) for q in self.st["queue"]}
        for name, c in conf["channels"].items():
            if not c.get("on", True) or not (c.get("levels") or {}).get(msg["level"]):
                continue
            if msg["at"] < int(c.get("added_at") or 0):
                continue                      # from before this channel was set up
            if f"{name}|{msg['id']}" in sent or (name, msg["id"]) in queued:
                continue
            self.st["queue"].append({**msg, "ch": name, "tries": 0, "next": 0})
            self._dirty = True
        while len(self.st["queue"]) > MAX_QUEUE:   # bounded: drop the least important, oldest first
            worst = max(range(len(self.st["queue"])),
                        key=lambda i: (_RANK.get(self.st["queue"][i]["level"], 9), -self.st["queue"][i]["at"]))
            gone = self.st["queue"].pop(worst)
            self.ch(gone["ch"])["dropped"] = self.ch(gone["ch"]).get("dropped", 0) + 1

    def enqueue_market(self, msg: Dict, conf: Dict) -> None:
        """A "tell me when" price watch (market_alerts.py). It does not use the trade levels: it
        goes only to channels that turned this kind on (``market``), each with its own switch, and
        never when a channel is off. Same dedup as ``enqueue`` so a restart sends none twice."""
        sent = set(self.st["sent"])
        queued = {(q["ch"], q["id"]) for q in self.st["queue"]}
        for name, c in conf["channels"].items():
            if not c.get("on", True) or not c.get("market"):
                continue
            if msg["at"] < int(c.get("added_at") or 0):
                continue
            if f"{name}|{msg['id']}" in sent or (name, msg["id"]) in queued:
                continue
            self.st["queue"].append({**msg, "ch": name, "tries": 0, "next": 0})
            self._dirty = True

    def gather(self, conf: Dict, now: float) -> None:
        rows_cache: List[List[Dict]] = []

        def rows():
            if not rows_cache:
                rows_cache.append(self._trade_rows())
            return rows_cache[0]
        for source in SOURCES:
            for mid, row in self.read_new(source):
                try:
                    m = classify(source, row, mid, rows)
                except Exception:  # noqa: BLE001 - one odd line never stops the rest
                    m = None
                if m:
                    self.enqueue(m, conf)
        self._venues(conf, now)
        self._engine(conf, now)
        self._positions(conf, now)
        self._daily(conf, now, rows)

    def _venues(self, conf: Dict, now: float) -> None:
        try:
            checks = state.read_json("checks.json", {}) or {}
        except (OSError, ValueError):
            return
        for conn, c in checks.items():
            if not isinstance(c, dict):
                continue
            v = self.st["venue"].setdefault(conn, {})
            if c.get("ok") is False:
                since = v.get("since") or c.get("checked_at") or now
                v["since"] = since
                if not v.get("told") and now - since >= VENUE_DOWN_AFTER:
                    v["told"] = True
                    self.enqueue(_msg(f"venue:{data(conn)}:{int(since)}", now, "urgent", "venue_down",
                                      "Venue not answering",
                                      [f"{data(conn, 32)}: positions could not be read for "
                                       f"{int((now - since) // 60)} min. Check your trades at the venue."]), conf)
            elif c.get("ok") is True:
                if v.get("told"):
                    self.enqueue(_msg(f"venue-ok:{data(conn)}:{int(v.get('since') or 0)}", now, "urgent",
                                      "venue_back", "Venue answering again",
                                      [f"{data(conn, 32)}: positions are read again."]), conf)
                self.st["venue"][conn] = {}
            self._dirty = True

    def _engine(self, conf: Dict, now: float) -> None:
        e = self.st["engine"]
        if engine_fresh(now):
            if e.get("told"):
                self.enqueue(_msg(f"engine-ok:{int(e.get('since') or 0)}", now, "urgent", "engine_back",
                                  "Engine working again", ["Its loops finish their rounds again."]), conf)
            if e:
                self.st["engine"] = {}
                self._dirty = True
            return
        if now - self.started < BEAT_FRESH:
            return   # just started: the loops have not had time for a first round
        stale = [_beats.get(n, self.started) for n in ENGINE_LOOPS if now - _beats.get(n, 0.0) > BEAT_FRESH]
        since = e.get("since") or max(self.started, min(stale or [now]))
        e["since"] = since
        if not e.get("told") and now - since >= STALL_ALERT_AFTER:
            e["told"] = True
            self.enqueue(_msg(f"engine:{int(since)}", now, "urgent", "engine_stalled", "Engine stuck",
                              [f"A trading loop has not finished a round for {int((now - since) // 60)} min. "
                               "Check this computer."]), conf)
        self._dirty = True

    def _positions(self, conf: Dict, now: float) -> None:
        """The loop that checks the open positions is late: said well before the engine counts as stuck."""
        last = max(_beats.get("reconcile", 0.0), self.started)
        e = self.st["engine"]
        if now - last < POSITIONS_LATE_AFTER:
            if self._positions_told:
                self._positions_told = 0.0
                if not e.get("told"):     # else "Engine working again" says it
                    self.enqueue(_msg(f"positions-ok:{int(now)}", now, "urgent", "positions_checked",
                                      "Positions checked again", ["The position check is on time again."]), conf)
            return
        if self._positions_told or e.get("told"):
            return
        try:
            held = bool(state.read_json("positions.json", {}))
        except (OSError, ValueError):
            held = True     # not known: said, rather than kept quiet
        if held:
            self._positions_told = last
            self.enqueue(_msg(f"positions:{int(last)}", now, "urgent", "positions_late", "Position check is late",
                              [f"Your open positions were last checked {int((now - last) // 60)} min ago. Stops placed "
                               "at the exchange still work. This computer may be overloaded."]), conf)

    def _daily(self, conf: Dict, now: float, rows) -> None:
        m = _TIME.match(str(conf.get("daily_at") or ""))
        if not m:
            return
        lt = time.localtime(now)
        due = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, int(m.group(1)), int(m.group(2)), 0, 0, 0, -1))
        if not 0 <= now - due <= MAX_AGE:
            return
        day = time.strftime("%Y-%m-%d", lt)
        wants = [n for n, c in conf["channels"].items() if c.get("on", True) and (c.get("levels") or {}).get("daily")
                 and self.st["daily"].get(n) != day]
        if not wants:
            return
        try:
            positions = state.read_json("positions.json", {}) or {}
            kill = bool((state.read_json("kill.json", {}) or {}).get("on"))
            msg = daily_summary(rows(), now, len(positions), kill)
        except Exception:  # noqa: BLE001
            return
        for n in wants:
            self.st["daily"][n] = day
        self.enqueue(_with_log_code(msg), conf)

    # -- sending
    def deliver(self, conf: Dict, now: float) -> None:
        q = sorted(self.st["queue"], key=lambda x: (_RANK.get(x["level"], 9), x["at"]))
        keep, failed = [], set()
        for item in q:
            name = item["ch"]
            c = conf["channels"].get(name)
            if not c or not c.get("on", True):
                continue                      # removed or switched off: dropped
            if f"{name}|{item['id']}" in self.st["sent"]:
                continue                      # sent just before the process was stopped
            st = self.ch(name)
            if now - item["at"] > MAX_AGE or (item.get("expires") and now > item["expires"]):
                st["dropped_late"] = st.get("dropped_late", 0) + 1
                self._dirty = True
                continue
            if item["next"] > now:
                keep.append(item)
                continue
            if name in failed:                # one try a round for a bad receiver: the others come first
                keep.append(item)
                continue
            win = [t for t in self.window.get(name, []) if now - t < 60]
            self.window[name] = win
            if len(win) >= CAP_PER_MINUTE:
                st["held"] = st.get("held", 0) + 1   # summed up in one "and N more"
                self._dirty = True
                continue
            if not self._try(name, c, item, now, keep):
                failed.add(name)
        # one "and N more" per channel once the minute has room again
        for name, c in conf["channels"].items():
            st = self.st["channels"].get(name) or {}
            n = st.get("held", 0)
            win = [t for t in self.window.get(name, []) if now - t < 60]
            if n and len(win) < CAP_PER_MINUTE and c.get("on", True):
                more = _msg(f"more:{name}:{int(now)}", now, "urgent", "more", f"And {n} more",
                            [f"{n} more alert{'s' if n != 1 else ''} in the last minute. See the dashboard."])
                more["ch"], more["tries"], more["next"] = name, 0, 0
                st["held"] = 0
                self._try(name, c, more, now, keep)
        self.st["queue"] = keep
        self._dirty = True

    def _try(self, name: str, c: Dict, item: Dict, now: float, keep: List[Dict]) -> bool:
        st = self.ch(name)
        sec = None
        try:
            sec = secrets.load(_secret_name(name))
            if not sec:
                raise _Delivery("its address is missing from the key store: add the channel again", False)
            url, body, headers = payload(c["service"], item, sec, bool(c.get("amounts")), now)
            _send(url, body, headers, bool(c.get("allow_local")))
        except _Delivery as e:
            item["tries"] += 1
            st.update(last_failure=secrets.redact(e.words, _secret_values(sec)), last_failure_at=int(now),
                      fails_in_row=st.get("fails_in_row", 0) + 1)
            if e.retry and item["tries"] <= len(RETRY_WAITS):
                item["next"] = now + RETRY_WAITS[item["tries"] - 1]
                keep.append(item)
            else:
                st["given_up"] = st.get("given_up", 0) + 1
            self._dirty = True
            return False
        except Exception:  # noqa: BLE001 - never the text: it could hold the address
            st.update(last_failure="sending failed for a reason this app does not know",
                      last_failure_at=int(now), fails_in_row=st.get("fails_in_row", 0) + 1)
            self._dirty = True
            return False
        self.window.setdefault(name, []).append(now)
        st.update(last_sent=int(now), fails_in_row=0, sent=st.get("sent", 0) + 1)
        self.st["sent"].append(f"{name}|{item['id']}")
        self._dirty = True
        self.save()   # right away: a restart now must not send it again
        return True

    def ping(self, conf: Dict, now: float) -> None:
        p, ps = conf.get("ping"), self.st["ping"]
        if not p:
            return
        every = max(60, int(p.get("every") or PING_EVERY))
        if now - float(ps.get("tried_at") or 0) < every:
            return
        if not engine_fresh(now):
            ps["held_since"] = ps.get("held_since") or int(now)
            self._dirty = True
            return   # the engine is not working: stay silent, so the outside monitor warns the user
        ps["tried_at"], ps["held_since"] = int(now), None
        sec = None
        try:
            sec = secrets.load(PING_SECRET)
            if not sec:
                raise _Delivery("its address is missing from the key store: set it again", False)
            _send(sec["url"], None, {}, bool(p.get("allow_local")), method="GET")
            ps.update(last_sent=int(now), last_failure=None)
        except _Delivery as e:
            ps.update(last_failure=secrets.redact(e.words, _secret_values(sec)), last_failure_at=int(now))
        except Exception:  # noqa: BLE001
            ps.update(last_failure="the call failed for a reason this app does not know", last_failure_at=int(now))
        self._dirty = True

    def _not_saved(self, conf: Dict, now: float) -> None:
        """Once each time the disk stops taking writes (kept.py). The logs an alert is read from are
        not written then, so this is the alert that still comes."""
        left = kept.status()
        if left and self._told_not_saved != left["since"]:
            self._told_not_saved = left["since"]
            self.enqueue(_msg(f"disk:{left['since']}", now, "urgent", "not_saved", "The disk takes no writes",
                              ["Exits, stops and the kill switch go on. No new trade opens.",
                               "Free some space before you stop the app."]), conf)

    def tick(self, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        conf, t0 = _conf(), time.monotonic()
        with _lock:
            if self.ended is not None and now - self.ended > SLEPT_AFTER:
                self.started = now            # the computer slept: the loops get time for a first round
                if not self.st["engine"].get("told"):
                    self.st["engine"] = {}
            self.gather(conf, now)
            self._not_saved(conf, now)
            self.deliver(conf, now)
            self.ping(conf, now)
            if now - float(self.st["worker"].get("alive_at") or 0) >= 30:
                self.st["worker"]["alive_at"] = int(now)
                self._dirty = True
            if self._dirty:
                self.save()
        self.ended = now + time.monotonic() - t0

    def run(self) -> None:
        global _worker
        while not self.stop.is_set():
            try:
                if not configured():
                    break   # everything removed: no thread is left running
                self.tick()
            except Exception as e:  # noqa: BLE001 - the type only: a message could hold an address
                print(json.dumps({"alerts": f"a round failed ({type(e).__name__})"}), flush=True)
            self.stop.wait(TICK)
        with _lock:
            if _worker is self:
                _worker = None
        start_if_needed()   # a channel added at that very moment still gets a worker


def start_if_needed() -> Optional[Worker]:
    """Start the worker when a channel or a ping is set up. With nothing set up: nothing runs."""
    global _worker
    try:
        if not AUTOSTART or not configured():
            return None
        if _worker is not None:
            return _worker      # without waiting for a round that is sending
        with _lock:
            if _worker is None:
                _worker = Worker()
                threading.Thread(target=_worker.run, name="alerts", daemon=True).start()
            return _worker
    except Exception:  # noqa: BLE001 - alerts never take the dashboard down
        return None


# ------------------------------------------------------------------ setting up (page only for secrets)

def _check_name(name) -> str:
    name = str(name or "").strip()
    if not NAME_RE.match(name):
        raise AlertError("give the channel a short name: letters, numbers, - or _, up to 32")
    return name


def _levels(given) -> Dict[str, bool]:
    out = dict(DEFAULT_LEVELS)
    if isinstance(given, dict):
        for k, v in given.items():
            if k not in LEVELS:
                raise AlertError(f"unknown level {data(k, 20)}: use {', '.join(LEVELS)}")
            out[k] = bool(v)
    return out


def _secret_from(service: str, body: Dict) -> Tuple[Dict[str, str], str, str]:
    """(secret, the address checked, its host) for one service, from what the page sent."""
    if service == "telegram":
        token, chat = str(body.get("token") or "").strip(), str(body.get("chat_id") or "").strip()
        if not _TG_TOKEN.match(token):
            raise AlertError("that does not look like a Telegram bot token (digits, a colon, then letters)")
        if not _TG_CHAT.match(chat):
            raise AlertError("the chat id is a number (a group's starts with -) or @channelname")
        return {"token": token, "chat_id": chat}, "https://api.telegram.org/", token
    url = str(body.get("url") or "").strip()
    _parts(url)
    return {"url": url}, url, _parts(url)[2]


def add_channel(body: Dict, tags: Optional[Dict] = None) -> Dict:
    """From the dashboard page only. Saves the secret in the key store; alerts.json gets the rest."""
    name = _check_name(body.get("name"))
    service = str(body.get("service") or "")
    if service not in SERVICES:
        raise AlertError(f"choose a service: {', '.join(SERVICES)}")
    conf = _conf()
    if name in conf["channels"]:
        raise AlertError(f"a channel called {name} already exists: remove it first")
    sec, url, tail = _secret_from(service, body)
    allow_local = body.get("allow_local") is True
    host, port, _ = _parts(url)
    try:
        _resolve(host, port, allow_local)
    except _Delivery as e:
        raise AlertError(e.words) from None
    secrets.save(_secret_name(name), sec)
    conf["channels"][name] = {"service": service, "levels": _levels(body.get("levels")),
                              "amounts": body.get("amounts") is True, "allow_local": allow_local,
                              "on": True, "masked": _mask(host, tail), "added_at": int(time.time())}
    _save_conf(conf)
    state.journal("alerts_channel", action="added", channel=name, service=service,
                  **(tags or state.agent_tags()))
    start_if_needed()
    return status()


def remove_channel(name: str, tags: Optional[Dict] = None) -> Dict:
    conf = _conf()
    if name not in conf["channels"]:
        raise AlertError("no channel by that name")
    conf["channels"].pop(name)
    _save_conf(conf)
    secrets.delete(_secret_name(name))
    with _lock:
        if _worker:
            _worker.st["queue"] = [q for q in _worker.st["queue"] if q["ch"] != name]
            _worker.st["channels"].pop(name, None)
            _worker.publish()
    state.journal("alerts_channel", action="removed", channel=name, **(tags or state.agent_tags()))
    return status()


def set_channel(name: str, on: Optional[bool] = None, levels: Optional[Dict] = None,
                amounts: Optional[bool] = None, tags: Optional[Dict] = None) -> Dict:
    conf = _conf()
    c = conf["channels"].get(name)
    if not c:
        raise AlertError("no channel by that name")
    if on is not None:
        c["on"] = bool(on)
    if levels is not None:
        c["levels"] = {**DEFAULT_LEVELS, **(c.get("levels") or {}),
                       **{k: bool(v) for k, v in _check_levels(levels).items()}}
    if amounts is not None:
        c["amounts"] = bool(amounts)
    _save_conf(conf)
    tags = tags or state.agent_tags()
    if on is not None:
        state.journal("alerts_channel", action="on" if on else "off", channel=name, **tags)
    if levels is not None or amounts is not None:
        state.journal("alerts_channel", action="levels", channel=name, amounts=c["amounts"],
                      levels=[lv for lv in LEVELS if c["levels"].get(lv)], **tags)
    return status()


def _check_levels(levels) -> Dict:
    if not isinstance(levels, dict):
        raise AlertError("levels must be a set of level: on or off")
    for k in levels:
        if k not in LEVELS:
            raise AlertError(f"unknown level {data(k, 20)}: use {', '.join(LEVELS)}")
    return levels


def set_daily(at: str) -> Dict:
    if not _TIME.match(str(at or "")):
        raise AlertError("the daily time is HH:MM, 24-hour, this computer's local time")
    conf = _conf()
    conf["daily_at"] = at
    _save_conf(conf)
    return status()


def set_ping(body: Dict, tags: Optional[Dict] = None) -> Dict:
    url = str(body.get("url") or "").strip()
    host, port, path = _parts(url)
    allow_local = body.get("allow_local") is True
    try:
        _resolve(host, port, allow_local)
    except _Delivery as e:
        raise AlertError(e.words) from None
    secrets.save(PING_SECRET, {"url": url})
    conf = _conf()
    conf["ping"] = {"masked": _mask(host, path), "allow_local": allow_local, "every": PING_EVERY,
                    "added_at": int(time.time())}
    _save_conf(conf)
    state.journal("alerts_ping", action="set", **(tags or state.agent_tags()))
    start_if_needed()
    return status()


def remove_ping(tags: Optional[Dict] = None) -> Dict:
    conf = _conf()
    conf["ping"] = None
    _save_conf(conf)
    secrets.delete(PING_SECRET)
    state.journal("alerts_ping", action="removed", **(tags or state.agent_tags()))
    return status()


def send_test(name: Optional[str] = None) -> Dict:
    """Send a test now, to one channel or all of them. Used by the page and by ``alerts test``."""
    conf = _conf()
    names = [name] if name else list(conf["channels"])
    if name and name not in conf["channels"]:
        raise AlertError("no channel by that name")
    out = []
    now = time.time()
    for n in names:
        c = conf["channels"][n]
        msg = _msg(f"test:{int(now)}", now, "urgent", "test", "Test alert",
                   ["Alerts from opentradingagents reach you here. Nothing was traded."])
        sec = None
        try:
            sec = secrets.load(_secret_name(n))
            if not sec:
                raise _Delivery("its address is missing from the key store: add the channel again", False)
            url, body, headers = payload(c["service"], msg, sec, False, now)
            _send(url, body, headers, bool(c.get("allow_local")))
            res = {"channel": n, "sent": True, "says": "Sent. Check that it arrived."}
        except _Delivery as e:
            res = {"channel": n, "sent": False, "says": secrets.redact(e.words, _secret_values(sec))}
        except Exception:  # noqa: BLE001
            res = {"channel": n, "sent": False, "says": "sending failed for a reason this app does not know"}
        with _lock:
            if _worker:
                st = _worker.ch(n)
                if res["sent"]:
                    st.update(last_sent=int(now), fails_in_row=0)
                else:
                    st.update(last_failure=res["says"], last_failure_at=int(now),
                              fails_in_row=st.get("fails_in_row", 0) + 1)
                _worker._dirty = True
                _worker.publish()
        out.append(res)
    return {"tests": out}


# ------------------------------------------------------------------ "tell me when" price watches

def market_channels() -> List[str]:
    """The names of away channels that turned the "tell me when" kind on."""
    return [n for n, c in _conf()["channels"].items() if c.get("on", True) and c.get("market")]


def set_channel_market(name: str, on: bool, tags: Optional[Dict] = None) -> Dict:
    """Turn the "tell me when" kind on or off for one away channel. Its own switch, kept apart
    from the trade levels, and off by default so an existing channel is never changed by surprise."""
    conf = _conf()
    c = conf["channels"].get(name)
    if not c:
        raise AlertError("no channel by that name")
    c["market"] = bool(on)
    _save_conf(conf)
    state.journal("alerts_channel", action="market_on" if on else "market_off", channel=name,
                  **(tags or state.agent_tags()))
    return status()


def queue_market(mid: str, at: int, title: str, lines: List[str]) -> None:
    """Hand a fired price watch to the away-alert worker, for the channels that turned this kind
    on. A plain one-way message: no amounts, no account, no link, nothing that acts on trading.
    With no such channel, or no worker, nothing is sent and the dashboard notice still stands."""
    msg = _msg(f"market:{mid}:{int(at)}", at, "market", "market_alert",
               data(title, 60), [data(ln, 160) for ln in (lines or [])])
    w = start_if_needed()
    if not w:
        return
    with _lock:
        w.enqueue_market(msg, _conf())
        w._dirty = True


# ------------------------------------------------------------------ status (masked only)

WHERE = "the dashboard: Connections > Away alerts"


def status() -> Dict:
    conf = _conf()
    w = _worker
    st = w.public if w else _load_state()     # never waits: see Worker.publish
    now = time.time()
    chans = []
    for name, c in conf["channels"].items():
        s = (st.get("channels") or {}).get(name) or {}
        failing = bool(s.get("fails_in_row"))
        chans.append({"name": name, "service": c.get("service"), "service_name": SERVICES.get(c.get("service"), "?"),
                      "masked": c.get("masked"), "on": c.get("on", True), "levels": {**DEFAULT_LEVELS, **(c.get("levels") or {})},
                      "amounts": bool(c.get("amounts")), "market": bool(c.get("market")),
                      "local_ok": bool(c.get("allow_local")),
                      "last_sent": s.get("last_sent"), "last_failure": s.get("last_failure"),
                      "last_failure_at": s.get("last_failure_at"), "failing": failing,
                      "queued": sum(1 for q in st.get("queue") or [] if q.get("ch") == name),
                      "sent": s.get("sent", 0), "dropped_late": s.get("dropped_late", 0)})
    p = conf.get("ping")
    ps = st.get("ping") or {}
    ping = None
    if p:
        ping = {"masked": p.get("masked"), "every_minutes": round((p.get("every") or PING_EVERY) / 60),
                "local_ok": bool(p.get("allow_local")), "last_sent": ps.get("last_sent"),
                "last_failure": ps.get("last_failure"), "last_failure_at": ps.get("last_failure_at"),
                "held_since": ps.get("held_since")}
    alive = float((st.get("worker") or {}).get("alive_at") or 0)
    running = bool(_worker) or (now - alive < 90)
    failing = [c for c in chans if c["failing"] and c["on"]]
    if not chans and not p:
        says = f"No alerts set up, so nothing is sent anywhere. To add one, the user opens {WHERE}."
    else:
        parts = [f"{len(chans)} channel{'s' if len(chans) != 1 else ''}"
                 + (f", {sum(1 for c in chans if not c['on'])} off" if any(not c["on"] for c in chans) else "")]
        if failing:
            f = failing[0]
            parts.append(f"failing: {f['name']}, {f['last_failure']}")
        if ping:
            parts.append("still-alive ping: " + ("held: the engine is not working" if ping["held_since"]
                                                else "failing" if ping["last_failure"] and not ping["last_sent"]
                                                else "set"))
        if not running:
            parts.append("not sending now: alerts go out only while the dashboard runs")
        says = ". ".join(parts) + "."
    return {"says": says, "where": WHERE, "channels": chans, "ping": ping, "daily_at": conf.get("daily_at"),
            "sending": running, "levels": list(LEVELS), "services": SERVICES}
