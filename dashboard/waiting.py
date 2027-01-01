"""``opentradingagents wait``: block quietly, then answer once with what happened.

Read-only. It looks at a few local files and nothing else: the trade journal (trades.jsonl),
the state journal (journal.jsonl), the signal log (signals.jsonl), the approvals file
(approvals.json) and when the dashboard last checked an account. It makes no venue call, no network call, reads no key, takes no lock and
writes no file. The dashboard is what writes those files; if it is not running nothing new
will ever appear.

The cursor is what makes it exact. It holds, for each log file, a byte offset (always the
start of a line that was not yet answered), a short fingerprint of the bytes just before that offset and
its inode, so a replaced or cut-down file is noticed. It also holds the approvals already
reported. Passing it back as ``--since`` continues exactly after the last event answered: an
event is never answered twice and never skipped, however many land in the same second.

The core (``poll``, ``wait``) is pure apart from reading those files: the clock and the sleep
are passed in, so a test can drive it without waiting.
"""
import base64
import hashlib
import heapq
import json
import math
import os
import re
import shlex
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

# File names. tests/test_wait.py checks they are the same ones the app writes.
TRADES, JOURNAL, SIGNALS, APPROVALS = "trades.jsonl", "journal.jsonl", "signals.jsonl", "approvals.json"
CHECKS = "checks.json"   # when the dashboard last checked each account
LOGS = (("trades", TRADES), ("journal", JOURNAL), ("signals", SIGNALS))

KINDS = ("signal", "opened", "closed", "approval", "problem", "stopped", "any")
DEFAULT_TIMEOUT_MIN = 30.0
MAX_TIMEOUT_MIN = 24 * 60.0
INTERVAL = 1.0           # seconds between two looks
MAX_EVENTS = 20          # one answer holds at most this many; the cursor continues after the last
HEAD = 64                # bytes just before the offset that identify the file
READ_LIMIT = 8 << 20     # most bytes read from one file in one look
TEXT_CAP = 200
SEEN_CAP = 100

#: Every event name the app records, and the kinds it belongs to. An empty tuple means "only
#: ``any``": a decision was made that it is not a signal, trade, approval, problem or stop.
#: tests/test_wait.py fails when the code records a name that is not listed here.
EVENT_KINDS: Dict[str, Tuple[str, ...]] = {
    # trades.jsonl
    "opened": ("opened",), "open_confirmed": ("opened",),
    "closed": ("closed",), "closed_after_missing": ("closed",),
    "closed_without_proof": ("closed", "problem"),
    "approval_requested": ("approval",),
    "failed": ("problem",), "rejected": ("problem",), "close_failed": ("problem",),
    "open_unprotected": ("problem",), "open_unknown": ("problem",), "open_not_filled": ("problem",),
    "nofill": ("problem",), "missing_but_protected": ("problem",), "missing_no_close_shown": ("problem",),
    "journal_unreadable": ("problem",), "entry_record_reset": ("problem",),
    "late_signal_set": (),   # the late signal setting changed (late_signal.py): journal.jsonl
    "entry_retry": (),   # the "failed" before it is the problem; an ask is an approval
    "kill_switch": (),   # a stop only when it was switched on, see _kinds
    "stop_entries": (),  # the same: a stop only when new trades were stopped, see _kinds
    "skipped": (), "stop_moved": (), "exit_caught_up": (), "foreign_positions": (), "approvals_cancelled": (),
    "connection_added": (), "connection_removed": (), "floor_rebaselined": (),
    # names other open changes record, listed so that merging them in any order stays quiet
    "switched_off": ("stopped",), "floor_reached": ("stopped",), "floor_released": (),
    "cleanup_limited": ("problem",), "cleanup_skipped": ("problem",),
    "liquidation_before_stop": ("problem",),
    "switch_off_rule": (), "version_lock": (), "version_copy_restored": ("problem",),
    "lesson_added": (), "lesson_edited": (), "lesson_removed": (), "alerts_channel": (), "alerts_ping": (),
    # accounts on a connection (accounts.py): an ended or changed account stops new entries there
    # until the user chooses; a position kept open because its account is unconfirmed is a problem
    "account_ended": ("stopped",), "account_changed": ("stopped",), "account_balance_rose": ("stopped",),
    "account_position_check": ("problem",), "missing_account_unsure": ("problem",),
    "account_seen": (), "account_started": (), "account_reopened": (), "account_kept": (), "account_position_kept": (),
    "account_other_trade_left": (),
    # journal.jsonl
    "limits_set": (), "event_pause_set": (), "size_rule_set": (), "trade_settings": (), "deployment": (), "backtest": (),
    # the order book check and recorder (book_check.py, book_record.py): a setting changed
    "book_check_set": (), "book_record_set": (),
    "test_plan_locked": (), "test_plan_answer": (), "test_plan_setting": (), "test_not_saved": (),
    "sceptic_setting": (), "sceptic_review": (), "sceptic_answer": (),
    "weights_set": (), "weight_moved": (),
    "review_ready": (), "news_check": (), "news_answer": (), "news_sources_set": (),
    "log_code": (), "log_started": (),   # the log check's own marks (logchain.py)
    "auto_idea_trial": (), "goal_set": (),   # a paper trial of an idea ended, or how much to make was set (goals.py)
    "second_build": (),   # a strategy was built once more from its words and compared (second_build.py)
    "auto_idea": (), "auto_ideas_set": (), "auto_idea_read": (),   # one idea ended, its settings changed, or its code was read
    "data_source": (),   # a data source switched on or off: a setting, not a problem
    "market_alert": (),  # a "tell me when" price watch added, removed or fired (market_alerts.py)
    "agent_model_set": (),   # a preferred model for a kind of work: a setting, grants no right
    "chat_action": (),   # an action the dashboard chat ran or was refused: the chat shows it
}
#: What a refused order says when a loss limit is the reason (dashboard/risk.py wording).
LOSS_LIMIT_PHRASES = ("reached your daily max", "reached your limit")

_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
CURSOR_PREFIX = "otw1."
CURSOR_HELP = ("The cursor is not one this command gave. Leave out --since to start from now, "
               "or pass the cursor from the last answer exactly as it was printed.")


class CursorError(ValueError):
    pass


def home_dir() -> Path:
    """The data folder, found the way the app finds it, but never created."""
    return Path(os.environ.get("OPENTRADINGAGENTS_HOME", Path.home() / ".opentradingagents"))


# ------------------------------------------------------------------ text

def clean(v: Any, cap: int = TEXT_CAP) -> Optional[str]:
    """Venue text is data: one line, no control characters, capped."""
    if v is None or isinstance(v, bool):
        return None
    s = _CTRL.sub(" ", str(v)).strip()
    s = re.sub(r"\s+", " ", s)
    if not s:
        return None
    return s if len(s) <= cap else s[:cap - 3] + "..."


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return float(v) if math.isfinite(v) else None
    except OverflowError:   # a whole number too long for a float
        return None


def _stamp(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(epoch))


# ------------------------------------------------------------------ cursor

def _empty_file() -> Dict[str, Any]:
    return {"o": 0, "i": 0, "n": 0, "h": ""}


def encode_cursor(cur: Dict[str, Any]) -> str:
    raw = json.dumps(cur, sort_keys=True, separators=(",", ":")).encode()
    return CURSOR_PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(text: str) -> Dict[str, Any]:
    """The cursor, or CursorError naming the fix. Everything in it is checked."""
    try:
        if not isinstance(text, str) or not text.startswith(CURSOR_PREFIX):
            raise ValueError
        body = text[len(CURSOR_PREFIX):]
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        cur = json.loads(raw.decode("utf-8"))
        if not isinstance(cur, dict) or cur.get("v") != 1:
            raise ValueError
        t = cur.get("t")
        if isinstance(t, bool) or not isinstance(t, int) or t < 0:
            raise ValueError
        files = cur.get("f")
        if not isinstance(files, dict) or set(files) != {k for k, _ in LOGS}:
            raise ValueError
        for f in files.values():
            if not isinstance(f, dict) or set(f) != {"o", "i", "n", "h"}:
                raise ValueError
            for k in ("o", "i", "n"):
                if isinstance(f[k], bool) or not isinstance(f[k], int) or f[k] < 0:
                    raise ValueError
            if not isinstance(f["h"], str) or len(f["h"]) > 40 or f["n"] > HEAD:
                raise ValueError
        seen = cur.get("a")
        if not isinstance(seen, list) or len(seen) > SEEN_CAP or not all(isinstance(x, str) for x in seen):
            raise ValueError
        return cur
    except (ValueError, TypeError, UnicodeError):
        raise CursorError(CURSOR_HELP)


def _head_hash(path: Path, start: int, n: int) -> Optional[str]:
    """Fingerprint of the ``n`` bytes that end at the cursor's offset (``start`` + ``n``)."""
    if n <= 0:
        return ""
    try:
        with open(path, "rb") as f:
            f.seek(start)
            b = f.read(n)
    except OSError:
        return None
    return hashlib.sha1(b).hexdigest()[:16] if len(b) == n else None


def _stat(path: Path) -> Optional[os.stat_result]:
    try:
        return os.stat(str(path))
    except OSError:
        return None


def _line_start_at_end(path: Path, size: int) -> int:
    """The offset of the end of the last complete line: a line being written right now is new."""
    if size <= 0:
        return 0
    try:
        with open(path, "rb") as f:
            end = size
            while end > 0:
                start = max(0, end - 65536)
                f.seek(start)
                chunk = f.read(end - start)
                k = chunk.rfind(b"\n")
                if k >= 0:
                    return start + k + 1
                end = start
    except OSError:
        return 0
    return 0


def _file_cursor(path: Path, offset: int) -> Dict[str, Any]:
    st = _stat(path)
    n = min(HEAD, offset)
    h = _head_hash(path, offset - n, n) if st else ""
    if h is None:
        n, h = 0, ""
    return {"o": offset, "i": int(getattr(st, "st_ino", 0) or 0) if st else 0, "n": n, "h": h}


def start_cursor(home: Path, now: float) -> Dict[str, Any]:
    """A cursor for "from now": the end of each log as it is, nothing seen yet."""
    files = {}
    for key, name in LOGS:
        p = home / name
        st = _stat(p)
        files[key] = _file_cursor(p, _line_start_at_end(p, st.st_size) if st else 0)
    return {"v": 1, "t": int(now), "f": files, "a": []}


# ------------------------------------------------------------------ events

def _kinds(event: str, row: Dict[str, Any]) -> Tuple[str, ...]:
    kinds = EVENT_KINDS.get(event)
    if kinds is None:   # a name this code does not know yet: treated as a problem, never silent
        return ("problem",)
    out = list(kinds)
    if event in ("kill_switch", "stop_entries") and row.get("on"):
        out.append("stopped")
    if event == "rejected":
        reasons = row.get("reasons")
        text = " ".join(str(x) for x in reasons) if isinstance(reasons, list) else str(reasons or "")
        if any(p in text for p in LOSS_LIMIT_PHRASES):
            out.append("stopped")
    return tuple(out)


def _reason(row: Dict[str, Any]) -> Optional[str]:
    for k in ("reason", "error", "message"):
        s = clean(row.get(k))
        if s:
            return s
    r = row.get("reasons")
    if isinstance(r, list):
        return clean("; ".join(str(x) for x in r))
    return clean(r)


def make_event(source: str, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """One event from one recorded row, or None when it is not one (a row without a time or
    a name). ``seq`` is filled in by the reader."""
    if source == "signals":
        at = _num(row.get("logged_at"))
        if at is None:
            bar = _num(row.get("bar_ts"))
            at = bar / 1000.0 if bar is not None else None
        if at is None:
            return None
        act = clean(row.get("action"), 20)
        ev = {"event": "signal", "kinds": ("signal",), "at_epoch": int(at),
              "strategy": clean(row.get("strategy"), 64), "symbol": clean(row.get("symbol"), 32),
              "connection": None, "side": act if act in ("long", "short") else None,
              "price": _num(row.get("price")), "pnl": None, "reason": _reason(row),
              "action": act, "approval_id": None, "expires_at": None}
        return ev
    name = row.get("event")
    at = _num(row.get("at"))
    if not isinstance(name, str) or at is None:
        return None
    order = row.get("order") if isinstance(row.get("order"), dict) else {}
    price = row.get("entry") if name in ("opened", "open_confirmed") else (
        row.get("exit") if name.startswith("closed") else row.get("price"))
    if price is None:
        price = order.get("price")
    is_approval = name == "approval_requested"
    sig = row.get("signal")
    conn = row.get("connection")
    return {"event": clean(name, 40), "kinds": _kinds(name, row), "at_epoch": int(at),
            "strategy": clean(row.get("strategy") or order.get("strategy"), 64),
            "symbol": clean(row.get("symbol") or order.get("symbol"), 32),
            "connection": clean(conn, 64),
            "side": clean(row.get("side") or order.get("side"), 20),
            "price": _num(price), "pnl": _num(row.get("pnl")), "reason": _reason(row),
            "action": None,
            "approval_id": (f"{sig}@{conn}" if is_approval and isinstance(sig, str) and conn else None),
            "expires_at": None}


def _approval_event(a: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    sig = a.get("signal") if isinstance(a.get("signal"), dict) else {}
    order = a.get("order") if isinstance(a.get("order"), dict) else {}
    at, exp = _num(a.get("created_at")), _num(a.get("expires_at"))
    if at is None or not isinstance(a.get("id"), str):
        return None
    return {"event": "approval_waiting", "kinds": ("approval",), "at_epoch": int(at),
            "strategy": clean(sig.get("strategy") or order.get("strategy"), 64),
            "symbol": clean(sig.get("symbol") or order.get("symbol"), 32),
            "connection": clean(a.get("connection"), 64),
            "side": clean(order.get("side"), 20), "price": _num(order.get("price")), "pnl": None,
            "reason": clean(sig.get("reason")), "action": None, "approval_id": a["id"],
            "expires_at": int(exp) if exp is not None else None}


def _same(a: Optional[str], b: Optional[str]) -> bool:
    return a is not None and b is not None and a.lower() == b.lower()


def matches(ev: Dict[str, Any], kinds: Set[str], strategy: Optional[str], symbol: Optional[str],
            connection: Optional[str]) -> bool:
    """Kind and filters. An event that does not record a strategy, symbol or connection passes
    that filter: a failure with no market named is still worth hearing."""
    if "any" not in kinds and not (set(ev["kinds"]) & kinds):
        return False
    for want, have in ((strategy, ev["strategy"]), (symbol, ev["symbol"]), (connection, ev["connection"])):
        if want and have is not None and not _same(want, have):
            return False
    return True


def _public(ev: Dict[str, Any], kinds: Set[str]) -> Dict[str, Any]:
    mine = [k for k in ev["kinds"] if k in kinds]
    kind = mine[0] if mine else (ev["kinds"][0] if ev["kinds"] else "any")
    out = {"kind": kind, "event": ev["event"], "at": _stamp(ev["at_epoch"]), "at_epoch": ev["at_epoch"]}
    for k in ("strategy", "symbol", "connection", "side", "price", "pnl", "reason"):
        if ev.get(k) is not None:
            out[k] = ev[k]
    if ev.get("approval_id"):
        out["approval_id"] = ev["approval_id"]
    if ev.get("expires_at") is not None:
        out["expires_at"] = _stamp(ev["expires_at"])
        out["expires_at_epoch"] = ev["expires_at"]
    out["says"] = _says(out, ev)
    return out


def _says(out: Dict[str, Any], ev: Dict[str, Any]) -> str:
    who = out.get("strategy") or "a strategy"
    sym = f" {out['symbol']}" if out.get("symbol") else ""
    on = f" on {out['connection']}" if out.get("connection") else ""
    side = f"{out['side']} " if out.get("side") else ""
    px = f" at {out['price']:g}" if out.get("price") is not None else ""
    why = f" ({out['reason']})" if out.get("reason") else ""
    k, e = out["kind"], out["event"]
    if e == "signal":
        return f"{who} signalled {out.get('action') or 'a change'}{sym}{px}{why}."
    if k == "approval":
        left = ""
        if ev.get("expires_at") is not None:
            left = f" It expires at {out['expires_at']}."
        return f"A {side}{sym.strip()} order from {who}{on} waits for the user's answer.{left}"
    if k == "opened":
        return f"{who} opened a {side}{sym.strip()}{on}{px}."
    if k == "closed":
        pnl = f", result {out['pnl']:+g}" if out.get("pnl") is not None else ""
        return f"{who} closed{sym}{on}{px}{pnl}{why}."
    if k == "stopped":
        return f"Trading was stopped ({e}){on}{why}."
    return f"Problem ({e}){sym}{on}{why}."


# ------------------------------------------------------------------ reading

class _Scan:
    """What one look at one log file found."""
    def __init__(self, key: str):
        self.key = key
        self.items: List[Tuple[int, Optional[Dict[str, Any]]]] = []   # (end offset, event or None)
        self.reset = False
        self.cur = _empty_file()


def _scan(key: str, path: Path, cur: Dict[str, Any], t: int, notices: List[str]) -> _Scan:
    s = _Scan(key)
    s.cur = dict(cur)
    st = _stat(path)
    if st is None:
        if cur["o"] > 0:
            notices.append(f"{path.name} is gone; going on from its start if it comes back.")
            s.cur, s.reset = _empty_file(), True
        return s
    ino = int(getattr(st, "st_ino", 0) or 0)
    why = None
    if cur["o"] > 0:
        if st.st_size < cur["o"]:
            why = "was cut shorter"
        elif cur["i"] and ino and cur["i"] != ino:
            why = "was replaced by another file"
        elif st.st_size > cur["o"] and cur["n"] and _head_hash(path, cur["o"] - cur["n"], cur["n"]) != cur["h"]:
            why = "was replaced by another file"
    if why:
        notices.append(f"{path.name} {why}. Going on from its start with entries from the time of the "
                       f"last answer on; some older entries may not be shown.")
        s.cur, s.reset = _empty_file(), True
    o = s.cur["o"]
    if st.st_size <= o:
        if ino and not s.cur["i"]:
            s.cur["i"] = ino
        return s
    try:
        with open(path, "rb") as f:
            f.seek(o)
            data = f.read(READ_LIMIT)
    except OSError:
        return s
    last = data.rfind(b"\n")
    if last < 0:
        if len(data) < READ_LIMIT:
            return s    # a line still being written: wait for the rest, never skip it
        last = len(data) - 1   # a single line past the limit is not an entry: skip it whole
    pos = o
    for line in data[:last + 1].split(b"\n")[:-1]:
        end = pos + len(line) + 1
        pos = end
        ev = None
        try:
            row = json.loads(line.decode("utf-8", "replace")) if line.strip() else None
        except (ValueError, RecursionError):
            row = None
        if isinstance(row, dict):
            ev = make_event(key, row)
            if ev is not None and s.reset and ev["at_epoch"] < t:
                ev = None
        s.items.append((end, ev))
    return s


def _read_approvals(home: Path) -> Optional[Dict[str, Any]]:
    try:
        d = json.loads((home / APPROVALS).read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def poll(home: Path, cur: Dict[str, Any], kinds: Set[str], strategy: Optional[str] = None,
         symbol: Optional[str] = None, connection: Optional[str] = None, now: Optional[float] = None,
         max_events: int = MAX_EVENTS) -> Dict[str, Any]:
    """One look. Returns ``events`` (oldest first, at most ``max_events``), the ``cursor`` that
    continues exactly after them, ``more`` (matches were left for the next look) and
    ``notices``. Pure but for reading the four files."""
    now = time.time() if now is None else now
    notices: List[str] = []
    scans = [_scan(k, home / name, cur["f"][k], cur["t"], notices) for k, name in LOGS]
    snap = _read_approvals(home)
    seen = set(cur["a"])

    def stream(sc: _Scan) -> Iterator[Tuple[Tuple[int, int, int], str, int, Optional[Dict[str, Any]]]]:
        idx = [k for k, _ in LOGS].index(sc.key)
        run = 0
        for end, ev in sc.items:
            if ev is not None:
                run = max(run, ev["at_epoch"])
            yield (run, idx, end), sc.key, end, ev

    def approvals_stream() -> Iterator[Tuple[Tuple[int, int, int], str, int, Optional[Dict[str, Any]]]]:
        rows = []
        for a in (snap or {}).values():
            if isinstance(a, dict) and a.get("status") == "pending":
                ev = _approval_event(a)
                exp = _num(a.get("expires_at"))
                if ev is not None and (exp is None or exp > now):
                    rows.append(ev)
        for n, ev in enumerate(sorted(rows, key=lambda e: (e["at_epoch"], e["approval_id"]))):
            yield (ev["at_epoch"], len(LOGS), n), "approvals", 0, ev

    expiry = {}
    for a in (snap or {}).values():
        if isinstance(a, dict) and isinstance(a.get("id"), str):
            expiry[a["id"]] = _num(a.get("expires_at"))

    streams = [stream(sc) for sc in scans] + [approvals_stream()]
    consumed = {sc.key: sc.cur["o"] for sc in scans}
    out: List[Dict[str, Any]] = []
    more = False
    for _, key, end, ev in heapq.merge(*streams, key=lambda x: x[0]):
        if ev is not None and matches(ev, kinds, strategy, symbol, connection):
            aid = ev["approval_id"]
            if "approval" in ev["kinds"] and aid is not None:
                if aid in seen:
                    ev = None
                else:
                    if ev["expires_at"] is None and expiry.get(aid) is not None:
                        ev["expires_at"] = int(expiry[aid])
                    if ev["expires_at"] is not None and ev["expires_at"] <= now and ev["event"] == "approval_waiting":
                        ev = None
            if ev is not None:
                if len(out) >= max_events:
                    more = True
                    break
                out.append(ev)
                if aid is not None:
                    seen.add(aid)
        if key in consumed:
            consumed[key] = end
    # Offsets move to the end of the last entry looked at in each file; a file is only
    # re-fingerprinted when its offset moved or it was reset.
    files = {}
    for sc in scans:
        o = consumed[sc.key]
        if o != cur["f"][sc.key]["o"] or sc.reset or (sc.cur["i"] and not cur["f"][sc.key]["i"]):
            files[sc.key] = _file_cursor(home / dict(LOGS)[sc.key], o)
        else:
            files[sc.key] = dict(cur["f"][sc.key])
    if snap is not None:
        keep = {a.get("id") for a in snap.values() if isinstance(a, dict)}
        seen = {x for x in seen if x in keep}
    new = {"v": 1, "t": cur["t"], "f": files, "a": sorted(seen)[-SEEN_CAP:]}
    # t only matters for resets; keep it moving so a later reset never reaches back far
    if out:
        new["t"] = max(new["t"], max(e["at_epoch"] for e in out))
    return {"events": out, "cursor": new, "more": more, "notices": notices}


# ------------------------------------------------------------------ the wait

def running_warning(home: Path, now: float) -> Optional[str]:
    """What to say about the dashboard, which is what records events. While it runs it notes
    every account check in a file (``Trader.checks`` calls one older than three rounds
    stale). A fresh note means it runs: nothing to say. An old one means it is probably
    stopped. With no connection there is no note, so this cannot tell."""
    try:
        d = json.loads((home / CHECKS).read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        d = None
    rows = [c for c in d.values() if isinstance(c, dict)] if isinstance(d, dict) else []
    seen = [(_num(c.get("checked_at")), _num(c.get("every")) or 15.0) for c in rows]
    seen = [(at, every) for at, every in seen if at]
    if any(now - at <= 3 * max(every, 15.0) for at, every in seen):
        return None
    if seen:
        return (f"The dashboard last checked an account at {_stamp(max(at for at, _ in seen))}, so it is "
                f"probably not running. Nothing new is recorded until it runs again.")
    return ("Cannot tell whether the dashboard is running. If it is not, nothing new will be recorded.")


def _minutes(m: float) -> str:
    return f"{m:g} minute" + ("" if m == 1 else "s")


def _next_command(kinds: List[str], strategy, symbol, connection, cursor_text: str) -> str:
    parts = ["opentradingagents wait --for " + " ".join(kinds)]
    for flag, v in (("--strategy", strategy), ("--symbol", symbol), ("--connection", connection)):
        if v:
            # quoted for a shell, and joined with "=" so a value that starts with a dash stays a value
            parts.append(f"{flag}={shlex.quote(v)}")
    parts.append(f"--since {cursor_text}")
    return " ".join(parts)


def wait(home: Path, kinds: List[str], strategy: Optional[str] = None, symbol: Optional[str] = None,
         connection: Optional[str] = None, timeout_min: float = DEFAULT_TIMEOUT_MIN,
         since: Optional[str] = None, wall: Callable[[], float] = time.time,
         mono: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
         interval: float = INTERVAL, max_events: int = MAX_EVENTS) -> Dict[str, Any]:
    """Look, and keep looking about once a second, until a matching event is found or the time
    is up. Always returns one answer. Raises CursorError for a bad ``since`` and ValueError for
    a bad ``kinds`` or ``timeout_min``. Ctrl+C ends it with ``interrupted: true`` and the
    cursor of the last look."""
    want = [k for k in kinds if k in KINDS]
    if not want or len(want) != len(kinds):
        raise ValueError(f"--for takes one or more of: {', '.join(KINDS)}")
    if (isinstance(timeout_min, bool) or not isinstance(timeout_min, (int, float))
            or not math.isfinite(timeout_min) or timeout_min < 0 or timeout_min > MAX_TIMEOUT_MIN):
        raise ValueError(f"--timeout is minutes from 0 to {MAX_TIMEOUT_MIN:g} (0 looks once and returns)")
    kindset = set(want)
    cur = decode_cursor(since) if since else start_cursor(home, wall())
    started = mono()
    deadline = started + timeout_min * 60.0
    res: Dict[str, Any] = {"events": [], "cursor": cur, "more": False, "notices": []}
    interrupted = False
    notices: List[str] = []
    try:
        while True:
            res = poll(home, cur, kindset, strategy, symbol, connection, wall(), max_events)
            cur = res["cursor"]
            for n in res["notices"]:
                if n not in notices:
                    notices.append(n)
            if res["events"] or mono() >= deadline:
                break
            sleep(max(0.0, min(interval, deadline - mono())))
    except KeyboardInterrupt:
        interrupted = True
    events = [_public(e, kindset) for e in res["events"]]
    cursor_text = encode_cursor(cur)
    out: Dict[str, Any] = {"events": events, "event": events[0] if events else None,
                           "cursor": cursor_text, "timed_out": False}
    nxt = [_next_command(want, strategy, symbol, connection, cursor_text)]
    if events:
        pos = "opentradingagents trading   (shows the positions and the state of the account)"
        nxt.insert(0, pos)
        says = " ".join(e["says"] for e in events[:3])
        if len(events) > 3:
            says += f" And {len(events) - 3} more."
        if res["more"]:
            says += " More matching events are waiting: continue with the cursor to get them."
    elif interrupted:
        says = "Stopped by the user before anything happened. The cursor continues from the last look."
    else:
        out["timed_out"] = True
        says = ("Nothing new right now." if timeout_min == 0
                else f"Nothing happened in {_minutes(timeout_min)}.")
        says += " Call again with the cursor to keep waiting without missing anything."
    if interrupted:
        out["interrupted"] = True
    out["says"] = says
    out["more"] = bool(res["more"])
    if notices:
        out["notices"] = notices
    warn = running_warning(home, wall())
    if warn:
        out["warnings"] = [warn]
    out["next"] = nxt
    return out
