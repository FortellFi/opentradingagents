"""Dashboard chat: the user talks to their own agent session from the dashboard page.

The user types in a panel on the dashboard; the message is saved on this computer with the
page it was about. The user's own agent session runs ``opentradingagents chat wait``, which
blocks until the next user message, prints it and exits. The agent does the work with the
normal commands, replies with ``chat reply``, and waits again. No model runs in the dashboard
and no network call is made: the chat is only a way to steer an agent that is already running
on the user's own login.

Storage is two files in the OTA home, Python 3.9 standard library only:

* ``chat.jsonl`` -- an append-only log, one JSON row a line: user messages, agent replies,
  agent status lines and system markers. Rows are never edited in place.
* ``chat-meta.json`` -- a small sidecar, rewritten whole under a lock: the current waiter's
  heartbeat, which messages were handed out, the last status line and the clear point.

Both are guarded by an advisory lock (``chat.lock``) so two agent processes writing at once
never corrupt either file. Delivery is exactly-once for a live waiter and redelivered after a
crash: a message handed to a waiter that dies without replying becomes deliverable again to
the next waiter, and is never lost.

The three states the dashboard shows are *derived*, never guessed:

* **Listening** -- a waiter's heartbeat is fresh.
* **Working** -- a status line is recent, or a message was just delivered and not answered.
* **Not listening** -- neither. A crashed waiter turns into Not listening within seconds,
  because its heartbeat stops being refreshed.
"""
import json
import math
import os
import re
import shlex
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

from . import chat_actions, kept, state
from .secret_scan import HIDDEN, KeyRefused, REFUSAL, looks_like_secret, scrub_secrets  # noqa: F401 - HIDDEN for callers

try:  # advisory file locking on POSIX; a plain fallback elsewhere (see _locked)
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore

LOG = "chat.jsonl"
META = "chat-meta.json"
LOCK = "chat.lock"

#: Longest a single message may be. A longer one is refused, not cut, so nothing is silently lost.
MAX_TEXT = 4000
#: Soft cap on the log. When it grows past this many rows it is compacted under the lock,
#: keeping the most recent rows and any user message still waiting for an answer.
MAX_ROWS = 4000
KEEP_ROWS = 1500

#: A waiter whose heartbeat is within this many seconds is Listening.
LISTEN_STALE = 12.0
#: While waiting, the heartbeat is refreshed about this often.
HEARTBEAT = 4.0
#: A status line newer than this keeps the state at Working.
STATUS_RECENT = 90.0
#: A message delivered within this window, with no answer yet, reads as Working (the agent is
#: spinning up). After it, with no fresh heartbeat or status, the state falls to Not listening
#: and the message shows as still waiting -- which is what a crash looks like.
WORK_GRACE = 25.0
#: After an answer the agent needs a few seconds to start waiting again.
REPLY_GRACE = 15.0
#: One look between two checks while waiting.
POLL = 1.0
DEFAULT_TIMEOUT = 300.0
MAX_TIMEOUT = 24 * 3600.0

LISTENING, WORKING, NOT_LISTENING = "listening", "working", "not_listening"

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def home() -> Path:
    """The data folder, the one answer the whole app uses."""
    return state.home()


#: ``O_NOFOLLOW`` where the platform has it, so a swapped-in symlink is not followed.
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def _tighten(p: Path) -> None:
    """If a chat file already exists wider than 0600, pull it back to owner-only."""
    try:
        mode = p.stat().st_mode & 0o777
        if mode & 0o077:
            os.chmod(p, 0o600)
    except OSError:
        pass


def _write_private(p: Path, data: str) -> None:
    """Write ``data`` to ``p`` atomically, owner-only from the first byte. The temp file has an
    unpredictable name and is created exclusively, so another user cannot pre-create it."""
    home()
    tmp = p.with_name(f"{p.name}.{_new_id()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _tighten(p)   # a pre-existing wider file is tightened before it is replaced
    os.replace(str(tmp), str(p))


def _append_private(p: Path, line: str) -> None:
    """Append one line, creating the file owner-only if it is new and tightening it if it was
    wider than 0600. On a full disk the whole line fails (``kept.whole``), and a line that a crash
    cut off is ended first, so a new message is never glued onto it and lost."""
    _tighten(p)
    fd = os.open(str(p), os.O_RDWR | os.O_CREAT | os.O_APPEND | _NOFOLLOW, 0o600)
    with os.fdopen(fd, "a+b", buffering=0) as f:
        kept.whole(f, kept.end_of(f)[1] + line.encode("utf-8"))


# ------------------------------------------------------------------ locking

@contextmanager
def _locked() -> Iterator[None]:
    """A short advisory lock around a read-modify-write of the two files. On POSIX this is
    ``flock``, which the kernel drops when the process dies, so a crash never leaves it held.
    Without ``fcntl`` it falls back to an exclusive-create lock file with a stale timeout."""
    p = home() / LOCK
    if fcntl is not None:
        fd = os.open(str(p), os.O_CREAT | os.O_RDWR | _NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        return
    deadline = time.time() + 15
    while True:  # pragma: no cover - exercised only without fcntl
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY | _NOFOLLOW, 0o600)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - p.stat().st_mtime > 30:
                    p.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise RuntimeError(f"another run holds {p}")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


# ------------------------------------------------------------------ files

def _read_log(h: Path) -> List[Dict[str, Any]]:
    p = h / LOG
    if not p.exists():
        return []
    out: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


#: The layout of the stored permissions. A file with any other number is not guessed at: every
#: row asks again and no account is allowed.
PERM_VERSION = 2


def _blank_meta() -> Dict[str, Any]:
    return {"waiter": None, "delivered": {}, "pending": {}, "last_status": None,
            "last_activity": 0.0, "cleared_before": 0.0,
            "perms": {}, "grants": {}, "proposal": None, "runs": {}, "perm_version": PERM_VERSION}


def _broken_meta() -> Dict[str, Any]:
    """What a meta file that cannot be read becomes: empty, and every permission row on "Ask each
    time". Never the defaults, so a damaged file can never allow more than the user chose. It is
    written back like this on the next write, so the fail-closed state lasts."""
    m = _blank_meta()
    m["perms"] = chat_actions.all_ask()
    return m


def _read_meta(h: Path) -> Dict[str, Any]:
    p = h / META
    if not p.exists():
        return _blank_meta()
    try:
        m = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return _broken_meta()
    if not isinstance(m, dict):
        return _broken_meta()
    perms_bad = not isinstance(m.get("perms"), dict)      # missing too: this file always holds them
    grants_bad = "grants" in m and not isinstance(m.get("grants"), dict)
    base = _blank_meta()
    base.update(m)
    for k, default in _blank_meta().items():
        if default is not None and not isinstance(base.get(k), type(default)):
            base[k] = default
    if perms_bad:
        base["perms"] = chat_actions.all_ask()
    if grants_bad:
        base["grants"] = {}
    if m.get("perm_version") != PERM_VERSION:
        base.update(perms=chat_actions.all_ask(), grants={}, proposal=None, runs={}, perm_version=PERM_VERSION)
    return _sound(base)


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def use(rid: str) -> None:
    """End a yes at the moment it is acted on: it was given for one run, and that run is now."""
    with _locked():
        h = home()
        m = _read_meta(h)
        r = _runs(m).get(rid)
        if not isinstance(r, dict) or r.get("state") != "running" or r.get("used"):
            raise Refused("this was already used, so nothing was done. Ask again")
        r["used"] = True
        _write_meta(h, m)


def _sound(m: Dict[str, Any]) -> Dict[str, Any]:
    """Drop every part of a damaged record that a time or an id cannot be read from: a waiter, a
    progress line, an open box or a run. What is dropped is not listening, not open and not allowed."""
    for k in ("last_activity", "cleared_before", "replied_at"):
        if k in m and not _num(m[k]):
            m[k] = 0.0
    for k, at in (("waiter", "beat"), ("last_status", "at"), ("proposal", "created")):
        if m.get(k) is not None and not (isinstance(m[k], dict) and _num(m[k].get(at))):
            m[k] = None
    p = m.get("proposal")
    if p is not None and not (isinstance(p.get("id"), str) and p.get("kind") in chat_actions.KINDS
                              and isinstance(p.get("target"), dict) and isinstance(p.get("fields"), dict)
                              and isinstance(p.get("snapshot"), dict)):
        m["proposal"] = None
    m["runs"] = {k: r for k, r in m["runs"].items() if isinstance(r, dict) and _num(r.get("at"))
                 and isinstance(r.get("state"), str) and r.get("kind") in chat_actions.KINDS}
    return m


def _write_meta(h: Path, meta: Dict[str, Any]) -> None:
    _write_private(h / META, json.dumps(meta, sort_keys=True))


def _append(h: Path, row: Dict[str, Any], log: Optional[List[Dict[str, Any]]] = None) -> None:
    """Append one row, compacting first if the log has grown too large. ``log`` is the rows
    already read under the lock, so compaction does not read the file twice."""
    p = h / LOG
    rows = log if log is not None else _read_log(h)
    if len(rows) >= MAX_ROWS:
        meta = _read_meta(h)
        answered = {r.get("to") for r in rows if r.get("from") == "agent" and r.get("to")}
        cleared = meta.get("cleared_before", 0.0)
        keep = rows[-KEEP_ROWS:]
        unanswered = [r for r in rows[:-KEEP_ROWS]
                      if r.get("from") == "user" and r.get("id") not in answered
                      and (r.get("at") or 0) > cleared]
        kept = unanswered + keep
        _write_private(p, "".join(json.dumps(r, sort_keys=True) + "\n" for r in kept))
    _append_private(p, json.dumps(row, sort_keys=True) + "\n")


def _new_id() -> str:
    import secrets as _secrets
    return _secrets.token_hex(8)


# ------------------------------------------------------------------ text + key refusal

def clean(text: Any) -> str:
    """One trimmed string with control characters (but not newlines or tabs) removed."""
    s = _CTRL.sub("", str(text if text is not None else ""))
    return s.strip()


def _check_text(text: str) -> str:
    s = clean(text)
    if not s:
        raise ValueError("the message is empty")
    if len(s) > MAX_TEXT:
        raise ValueError(f"the message is too long (limit {MAX_TEXT} characters)")
    if looks_like_secret(s):
        raise KeyRefused(KEY_REFUSED)
    return s


def _check_reply(text: str) -> str:
    """Like :func:`_check_text` but for an agent reply: a key-like token is blanked, not
    refused, so an answer that quotes a long order id is never thrown away."""
    s = clean(text)
    if not s:
        raise ValueError("the reply is empty")
    if len(s) > MAX_TEXT:
        raise ValueError(f"the reply is too long (limit {MAX_TEXT} characters)")
    return scrub_secrets(s)


#: What the user reads when the message they typed looks like a key.
KEY_REFUSED = ("That looks like a key or the recovery words of a wallet, so it was not saved or sent. If it "
               "is real, treat it as exposed: revoke the key at the exchange and make a new one. Keys go "
               "only in the dashboard's connect form, never in the chat.")

#: The longest a session label or agent name may be when stored.
MAX_LABEL = 64
#: A session or agent label may use only these characters. It is echoed into a copy-paste
#: command (``claude --resume <label>``) and into the log, so a space, a shell metacharacter or a
#: newline is refused outright, not quietly stripped.
_LABEL_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
#: a Claude Code session id is a UUID; only then is it a real resume target
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _safe_label(value: Any) -> Optional[str]:
    """A session label or agent name. Empty becomes None. Anything outside the strict character
    set is refused with a clear message (it would otherwise ride into a shell command), and a
    key-like label is refused as a secret."""
    s = clean(value)
    if not s:
        return None
    if not _LABEL_OK.match(s):
        raise ValueError("a session or agent label may use only letters, numbers, dot, dash and "
                         "underscore, and must be 64 characters or fewer")
    if looks_like_secret(s):
        raise KeyRefused(REFUSAL)
    return s


#: the dashboard's own page names, the only context a message may carry besides a strategy name
_PAGES = frozenset(("Overview", "Desk", "Positions", "Activity", "What if", "Agents", "Library",
                    "Trading", "Connections", "Data", "Screener", "Settings", "Your profile"))
#: a strategy name (kebab): the other thing the page context may be
_STRAT = re.compile(r"[a-z0-9][a-z0-9-]{0,48}$")


def _safe_page(value: Any) -> Optional[str]:
    """The page context the message was sent from. Only a known dashboard page name or a strategy
    name is kept; anything else (a long string, line breaks, text shaped like an instruction) is
    dropped to None, because this value is read back to the agent."""
    s = clean(value)
    if not s:
        return None
    if s in _PAGES or _STRAT.match(s):
        return s
    return None


# ------------------------------------------------------------------ state

def state_of(meta: Dict[str, Any], now: float) -> str:
    w = meta.get("waiter") or None
    if isinstance(w, dict) and now - float(w.get("beat") or 0) <= LISTEN_STALE:
        return LISTENING
    ls = meta.get("last_status") or None
    if isinstance(ls, dict) and now - float(ls.get("at") or 0) <= STATUS_RECENT:
        return WORKING
    if meta.get("pending") and now - float(meta.get("last_activity") or 0) <= WORK_GRACE:
        return WORKING
    if now - float(meta.get("replied_at") or 0) <= REPLY_GRACE:
        return WORKING   # it just answered and is about to wait again: not "gone" for those seconds
    return NOT_LISTENING


def _answered(log: List[Dict[str, Any]]) -> set:
    return {r.get("to") for r in log if r.get("from") == "agent" and r.get("to")}


def _visible(log: List[Dict[str, Any]], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    cleared = meta.get("cleared_before", 0.0)
    return [r for r in log if (r.get("at") or 0) > cleared]


def _public_row(r: Dict[str, Any]) -> Dict[str, Any]:
    out = {"id": r.get("id"), "at": r.get("at"), "from": r.get("from"),
           "text": r.get("text", ""), "kind": r.get("kind", "message")}
    for k in ("page", "session", "agent", "to", "status"):
        if r.get(k) is not None:
            out[k] = r[k]
    return out


def summary(h: Optional[Path] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """A cheap readout for the dashboard dot and header: the state, the waiter's session and
    agent name, how many user messages are still waiting for an answer, and the last status
    line. Read-only."""
    h = h or home()
    now = time.time() if now is None else now
    meta = _read_meta(h)
    log = _read_log(h)
    vis = _visible(log, meta)
    answered = _answered(log)
    waiting = [r for r in vis if r.get("from") == "user" and r.get("id") not in answered]
    w = meta.get("waiter") or {}
    ls = meta.get("last_status") or None
    return {
        "state": state_of(meta, now),
        "session": (w.get("session") if isinstance(w, dict) else None),
        "agent": (w.get("agent") if isinstance(w, dict) else None),
        "waiting": len(waiting),
        "messages": len(vis),
        "last_status": (clean(ls.get("text")) if isinstance(ls, dict) else None),
        "ask": _open_proposal(meta, now) is not None,   # a permission box is waiting for the user
    }


def dot(h: Optional[Path] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """The smallest readout for the top-bar dot: the state and how many user messages are still
    waiting for an answer. Kept light on purpose so it can ride along in /api/state."""
    s = summary(h, now)
    return {"state": s["state"], "waiting": s["waiting"], "ask": s["ask"]}


# ------------------------------------------------------------------ writes

def send_user(text: str, page: Optional[str] = None) -> Dict[str, Any]:
    """Record a message from the user (the dashboard page is the only caller). Refuses anything
    that looks like a key."""
    s = _check_text(text)
    h = home()
    row = {"id": _new_id(), "at": time.time(), "from": "user", "text": s,
           "page": _safe_page(page), "status": "sent"}
    with _locked():
        _append(h, row)
    return _public_row(row)


def reply(text: str, to: Optional[str] = None, session: Optional[str] = None,
          agent: Optional[str] = None) -> Dict[str, Any]:
    """Record the agent's reply. ``to`` marks which user message it answers, so that message is
    no longer redelivered. A key-like token is blanked so the answer is never lost."""
    s = _check_reply(text)
    h = home()
    now = time.time()
    row = {"id": _new_id(), "at": now, "from": "agent", "text": s, "status": "sent"}
    to = clean(to)
    if to:
        row["to"] = to
    sess, ag = _safe_label(session), _safe_label(agent)
    if sess:
        row["session"] = sess
    if ag:
        row["agent"] = ag
    with _locked():
        log = _read_log(h)
        meta = _read_meta(h)
        if to and not any(r.get("id") == to and r.get("from") == "user" for r in log):
            raise ValueError("--to must be the id of a message from the user, as `chat wait` printed it "
                             "(see `opentradingagents chat history`)")
        _append(h, row, log)
        if to and isinstance(meta.get("pending"), dict):
            meta["pending"].pop(to, None)
        meta["last_activity"] = now
        meta["last_status"] = None   # the progress line was about the work this answers
        meta["replied_at"] = now
        _write_meta(h, meta)
    return _public_row(row)


def status(text: str, session: Optional[str] = None) -> Dict[str, Any]:
    """Record a short progress line from the agent. Keeps the state at Working and shows in the
    header. Not a reply, so it answers nothing."""
    s = _check_text(text)   # a status is agent-written and stored, so it gets the key refusal too
    h = home()
    now = time.time()
    row = {"id": _new_id(), "at": now, "from": "agent", "kind": "status", "text": s}
    sess = _safe_label(session)
    if sess:
        row["session"] = sess
    with _locked():
        log = _read_log(h)
        meta = _read_meta(h)
        _append(h, row, log)
        meta["last_status"] = {"at": now, "text": s, "session": row.get("session")}
        meta["last_activity"] = now
        _write_meta(h, meta)
    return _public_row(row)


def clear(now: Optional[float] = None) -> Dict[str, Any]:
    """Hide everything said so far (the dashboard confirms first). The log is kept; a marker is
    written and the clear point advances, so history and delivery both start fresh after it."""
    h = home()
    t = time.time() if now is None else now
    with _locked():
        meta = _read_meta(h)
        meta["cleared_before"] = t + 0.0
        meta["pending"] = {}
        meta["delivered"] = {}
        _write_meta(h, meta)
        _append(h, {"id": _new_id(), "at": t, "from": "system", "kind": "cleared", "text": ""})
    return {"ok": True, "cleared_before": t}


def history(last: int = 50, h: Optional[Path] = None) -> Dict[str, Any]:
    """The recent chat, oldest first, after the clear point. Read-only."""
    h = h or home()
    meta = _read_meta(h)
    vis = _visible(_read_log(h), meta)
    vis = [r for r in vis if r.get("from") in ("user", "agent")]
    if last and last > 0:
        vis = vis[-last:]
    return {"messages": [_public_row(r) for r in vis], "state": summary(h)["state"]}


# ------------------------------------------------------------------ delivery (wait)

def _deliverable(log: List[Dict[str, Any]], meta: Dict[str, Any], waiter_id: str) -> Optional[Dict[str, Any]]:
    answered = _answered(log)
    cleared = meta.get("cleared_before", 0.0)
    delivered = meta.get("delivered") or {}
    for r in log:
        if r.get("from") != "user":
            continue
        mid = r.get("id")
        if (r.get("at") or 0) <= cleared or mid in answered:
            continue
        # delivered to THIS live waiter already? skip. Delivered to a different (now gone)
        # waiter? deliver again -- that is the redelivery after a crash.
        if delivered.get(mid) == waiter_id:
            continue
        return r
    return None


def claim_and_next(waiter_id: str, session: Optional[str], agent: Optional[str],
                   now: Optional[float] = None) -> Dict[str, Any]:
    """One atomic step of a wait. Claims the single listening slot for this waiter and either
    hands it the next undelivered user message, reports that another session is listening, or
    reports that there is nothing new (heartbeat refreshed). ``outcome`` is one of
    "message", "busy", "none"."""
    h = home()
    now = time.time() if now is None else now
    sess, ag = _safe_label(session), _safe_label(agent)
    with _locked():
        log = _read_log(h)
        meta = _read_meta(h)
        w = meta.get("waiter") or None
        # Another waiter holds the slot only when it is a *different* session that is still fresh.
        # The same session resuming (a new process, same label) takes the slot over; a crashed
        # waiter (stale heartbeat) is not in the way.
        if (isinstance(w, dict) and w.get("id") and w.get("id") != waiter_id
                and now - float(w.get("beat") or 0) <= LISTEN_STALE
                and (w.get("session") or w.get("id")) != (sess or waiter_id)):
            return {"outcome": "busy", "other": {"session": w.get("session"), "agent": w.get("agent")}}
        # claim (or refresh) the slot for this waiter
        meta["waiter"] = {"id": waiter_id, "beat": now, "session": sess, "agent": ag}
        meta["last_activity"] = now
        nxt = _deliverable(log, meta, waiter_id)
        if nxt is not None:
            delivered = meta.setdefault("delivered", {})
            pending = meta.setdefault("pending", {})
            delivered[nxt["id"]] = waiter_id
            pending[nxt["id"]] = now
            _write_meta(h, meta)
            return {"outcome": "message", "message": _public_row(nxt)}
        _write_meta(h, meta)
        return {"outcome": "none"}


def release(waiter_id: str) -> None:
    """Give up the listening slot if we still hold it (clean exit of a wait)."""
    h = home()
    with _locked():
        meta = _read_meta(h)
        w = meta.get("waiter") or None
        if isinstance(w, dict) and w.get("id") == waiter_id:
            meta["waiter"] = None
            _write_meta(h, meta)


def wait(session: Optional[str] = None, agent: Optional[str] = None, timeout: float = DEFAULT_TIMEOUT,
         waiter_id: Optional[str] = None, now: Callable[[], float] = time.time,
         sleep: Callable[[float], None] = time.sleep, poll: float = POLL) -> Dict[str, Any]:
    """Block until the next user message arrives or the timeout, then return it once. Cheap: it
    reads two small local files on a ~1s poll and makes no network call. If another session is
    already listening it returns straight away without waiting. Ctrl+C ends it; the slot is
    released on any exit."""
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout < 0 or timeout > MAX_TIMEOUT:
        raise ValueError(f"--timeout is seconds from 0 to {MAX_TIMEOUT:g} (0 looks once and returns)")
    wid = waiter_id or _new_id()
    deadline = now() + timeout
    try:
        while True:
            res = claim_and_next(wid, session, agent, now())
            if res["outcome"] == "busy":
                other = res.get("other") or {}
                who = other.get("session") or "another session"
                return {"delivered": False, "listening_elsewhere": True, "waiter": wid,
                        "says": (f"Another session is already listening here ({who}). It will get the "
                                 "next message. Close it, or wait for it to stop, before listening from "
                                 "this session."),
                        "other": other}
            if res["outcome"] == "message":
                # The agent now stops listening and goes to work, so it no longer holds the slot.
                # The state falls to Working (the message is delivered and not answered yet), not
                # Listening, which is the truth until the agent waits again.
                release(wid)
                return {"delivered": True, "message": res["message"], "waiter": wid,
                        "says": _delivered_says(res["message"]),
                        "next": _delivered_next(res["message"], wid, session, agent)}
            if now() >= deadline:
                # Do not release on a plain timeout: the agent re-runs wait straight away, so the
                # fresh heartbeat left behind keeps the state at Listening across the gap. If the
                # agent really stops, the heartbeat goes stale within LISTEN_STALE seconds.
                return {"delivered": False, "timed_out": True, "waiter": wid,
                        "says": ("Nothing new yet." if timeout == 0 else
                                 f"No new message in {_secs(timeout)}. Your agent session is still the one "
                                 "listening."),
                        "next": [_wait_again(wid, session, agent)]}
            sleep(max(0.0, min(poll, deadline - now())))
    except KeyboardInterrupt:
        release(wid)
        return {"delivered": False, "interrupted": True, "waiter": wid,
                "says": "Stopped before a message arrived. The listening slot was released."}


HANDOVER_NOTE = ("Anything said only in the old agent session, outside this dashboard chat, is not "
                 "included here. Ask the user if something is missing.")


def handover(last_messages: int = 12) -> Dict[str, Any]:
    """A short brief for a brand-new session that did not see the old conversation: the goal and
    profile, the strategies with their stage and latest result, the lessons on record, and the
    recent dashboard chat. Built only from what is stored locally, and honest that anything said
    only in the old session is not here."""
    out: Dict[str, Any] = {"goal": None, "profile": {}, "strategies": [], "lessons": [],
                           "recent_messages": [], "note": HANDOVER_NOTE}
    try:
        from . import state as _state
        prof = _state.read_json("profile.json", {}) or {}
        ob = _state.onboarding()
        ans = ob.get("answers", {})
        out["goal"] = prof.get("goal") or prof.get("notes") or ans.get("goal")
        out["profile"] = {k: ans.get(k) for k in ("experience", "risk_per_trade_usd", "venues", "goal")
                          if ans.get(k) is not None}
        if prof.get("lessons"):
            out["lessons"] = [clean(x) for x in prof["lessons"]][:8]
    except Exception:  # noqa: BLE001 - a brief is best-effort; a missing piece is not a failure
        pass
    try:
        from . import deployments as _dep
        for st in _dep.stages():
            if st.get("stage") in ("describe",) and not st.get("runs"):
                continue
            lr = st.get("latest_run") or {}
            out["strategies"].append({"strategy": st.get("strategy"), "stage": st.get("stage"),
                                      "verdict": lr.get("verdict"), "says": clean(lr.get("says")) or None})
        out["strategies"] = out["strategies"][:12]
    except Exception:  # noqa: BLE001
        pass
    out["recent_messages"] = history(last_messages)["messages"]
    out["says"] = ("Handover for a new session. Use it to continue without the old chat history, then "
                   "start listening with `opentradingagents chat wait`. Tell the user the session must "
                   "stay open to chat from the dashboard.")
    return out


def _secs(s: float) -> str:
    s = int(s)
    if s < 120:
        return f"{s} second" + ("" if s == 1 else "s")
    m = s // 60
    return f"{m} minute" + ("" if m == 1 else "s")


def _delivered_says(msg: Dict[str, Any]) -> str:
    about = f" (about: {msg['page']!r})" if msg.get("page") else ""
    return (f"New message from the user{about}: {msg.get('text', '')!r}. Do the work with the normal "
            "commands, then reply with `chat reply`, then wait again. Keep this session open so the "
            "user can keep chatting here.")


def given() -> Dict[str, Any]:
    """The real items a new session is handed, for the "What your agent was given" note: the goal,
    a short step, and the counts of strategies, lessons and chat messages. Built only from local
    data; a missing piece is left out, never guessed."""
    g: Dict[str, Any] = {"goal": None, "step": None, "strategies": None, "lessons": 0, "messages": 0}
    try:
        from . import state as _state
        prof = _state.read_json("profile.json", {}) or {}
        ans = _state.onboarding().get("answers", {})
        g["goal"] = clean(prof.get("goal") or ans.get("goal")) or None
        g["lessons"] = len(prof.get("lessons") or [])
    except Exception:  # noqa: BLE001 - best effort
        pass
    try:
        from . import deployments as _dep
        stages = _dep.stages()
        g["strategies"] = len(stages)
        kinds = {st.get("stage") for st in stages}
        if "live" in kinds:
            g["step"] = "trading live"
        elif "paper" in kinds:
            g["step"] = "testing on paper"
        elif any(st.get("runs") for st in stages):
            g["step"] = "backtested, not live yet"
        elif stages:
            g["step"] = "building strategies"
        else:
            g["step"] = "setting up"
    except Exception:  # noqa: BLE001
        pass
    try:
        h = home()
        g["messages"] = len(_visible(_read_log(h), _read_meta(h)))
    except Exception:  # noqa: BLE001
        pass
    return g


# ------------------------------------------------------------------ permissions + proposals

PROPOSAL_TTL = 300.0     # an unanswered box expires after a few minutes
CLOCK_SLACK = 60.0       # a stored time further ahead than this is not believed (the clock was moved)
FOR_FRESH = 1800.0       # --for must name a user message from the last half hour
#: An action recorded as running for longer than this, whose process is gone or unknown, is
#: reported as unclear. It is never run again by itself.
RUN_STALE = 600.0
#: How long a finished entry is kept in the record of what each message led to.
RUNS_KEEP = FOR_FRESH + 3600.0
#: This process, so a "running" entry left by an earlier dashboard process (a crash, a restart)
#: is told apart from one this process is running now.
_BOOT = _new_id()

PERM_NOTE = ("These permissions cover only what your agent asks in this dashboard chat. Your "
             "agent's own session keeps its normal rules. Connecting an account, entering keys, "
             "setting or loosening the loss floor, approving a waiting order and turning the kill "
             "switch off are done in the dashboard, not here. A program running as you could still "
             "edit the file or call the normal commands: this guards a well-behaved agent, it is "
             "not a lock.")

Refused = chat_actions.Refused


def _perms_grants(meta: Dict[str, Any]):
    return chat_actions.clean_perms(meta.get("perms")), chat_actions.clean_grants(meta.get("grants"))


def _label(kind: Optional[str]) -> str:
    return chat_actions.BY_KIND.get(kind or "", {}).get("label", "the action")


def _where(t: Optional[Dict[str, Any]]) -> str:
    """Where an action acts, in a few plain words, for the chat notes."""
    t = t or {}
    if t.get("scope") == "connection":
        return f" on {t.get('connection')} ({'real money' if t.get('real') else 'practice'})"
    if t.get("scope") == "all_live":
        return " on " + ", ".join(t.get("all") or [])
    if t.get("scope") == "paper":
        return f" for {t.get('strategy')} on {t.get('symbol')}"
    if t.get("scope") == "limits":
        return " (all accounts)"
    return ""


def _note(h: Path, text: str, now: float) -> None:
    _append(h, {"id": _new_id(), "at": now, "from": "agent", "kind": "note", "text": clean(text)[:MAX_TEXT],
                "status": "sent"})


def _journal(kind: Optional[str], state_word: str, by: str, t: Optional[Dict[str, Any]]) -> None:
    try:
        from . import state as _state
        _state.journal("chat_action", action=kind, outcome=state_word, allowed_by=by,
                       connection=(t or {}).get("connection"), **_state.agent_tags())
    except Exception:  # noqa: BLE001 - the chat note is the record of first resort
        pass


def _runner(now: float) -> Dict[str, Any]:
    return {"pid": os.getpid(), "boot": _BOOT, "at": now}


def _runner_gone(r: Any, now: float) -> bool:
    """True when the process that started an action is no longer running it: it died, or this
    is a new dashboard process, or it has been far too long."""
    if not isinstance(r, dict):
        return True
    if now - float(r.get("at") or 0) > RUN_STALE:
        return True
    pid = r.get("pid")
    if pid == os.getpid():
        return r.get("boot") != _BOOT
    if os.name != "posix":
        return False   # signal 0 is not a harmless question there; RUN_STALE decides
    if not isinstance(pid, int) or pid <= 0:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:   # alive but not ours to signal
        return False
    return False


def _runs(m: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    r = m.get("runs")
    if not isinstance(r, dict):
        r = {}
        m["runs"] = r
    return r


UNCLEAR = ("Unclear: {label}{where} was started, but its result was not recorded (the dashboard or "
           "the command stopped). Check the dashboard before asking again. It will not run again "
           "by itself.")


def _sweep(h: Path, m: Dict[str, Any], now: float) -> bool:
    """Under the lock: expire an unanswered box, turn a "running" entry whose process is gone into
    "unclear" (posting a note once), and drop old finished entries. Returns True if it changed."""
    changed = False
    runs = _runs(m)
    p = m.get("proposal")
    if isinstance(p, dict):
        if p.get("state") == "open" and _open_proposal(m, now) is None:
            p["state"] = "expired"
            if p.get("id") in runs:
                runs[p["id"]]["state"] = "expired"
            changed = True
    for rid, r in list(runs.items()):
        if not isinstance(r, dict):
            runs.pop(rid, None)
            changed = True
            continue
        if r.get("state") == "running" and _runner_gone(r.get("runner"), now):
            r["state"] = "unclear"
            if isinstance(p, dict) and p.get("id") == rid:
                p["state"] = "unclear"
            _note(h, UNCLEAR.format(label=_label(r.get("kind")), where=_where(r.get("target"))), now)
            changed = True
        elif r.get("state") in ("asked",) and not (isinstance(p, dict) and p.get("id") == rid
                                                   and p.get("state") == "open"):
            r["state"] = "expired"     # its box is gone without an answer
            changed = True
        elif r.get("state") != "running" and now - float(r.get("at") or 0) > RUNS_KEEP:
            runs.pop(rid, None)
            changed = True
    if isinstance(p, dict) and p.get("state") == "running" and p.get("id") not in runs \
            and _runner_gone(p.get("runner"), now):
        p["state"] = "unclear"
        _note(h, UNCLEAR.format(label=_label(p.get("kind")), where=_where(p.get("target"))), now)
        changed = True
    return changed


def sweep(now: Optional[float] = None) -> None:
    """Tidy the record (see :func:`_sweep`). The dashboard calls it when the chat is read."""
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        if _sweep(h, m, now):
            _write_meta(h, m)


def _for_ok(log: List[Dict[str, Any]], for_id: str, now: float, cleared: float = 0.0) -> bool:
    for r in log:
        if r.get("id") == for_id and r.get("from") == "user":
            at = float(r.get("at") or 0)
            return at > cleared and -CLOCK_SLACK <= (now - at) <= FOR_FRESH
    return False


def for_ok(for_id: Optional[str], now: Optional[float] = None) -> bool:
    """True when ``for_id`` names a real user message from the last half hour, after the clear
    point. Every action the agent asks for must hang on something the user actually wrote."""
    now = time.time() if now is None else now
    h = home()
    return _for_ok(_read_log(h), clean(for_id), now, float(_read_meta(h).get("cleared_before") or 0))


def _open_proposal(meta: Dict[str, Any], now: float) -> Optional[Dict[str, Any]]:
    p = meta.get("proposal")
    if isinstance(p, dict) and p.get("state") == "open" and isinstance(p.get("target"), dict) \
            and -CLOCK_SLACK <= now - float(p.get("created") or 0) <= PROPOSAL_TTL:
        return p
    return None


def _target_public(t: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    t = t or {}
    return {k: t.get(k) for k in ("scope", "connection", "real", "strategy", "symbol", "all", "venue")
            if t.get(k) is not None}


def _proposal_public(p: Dict[str, Any]) -> Dict[str, Any]:
    a = chat_actions.BY_KIND.get(p.get("kind"), {})
    return {"id": p.get("id"), "kind": p.get("kind"), "label": a.get("label"), "money": a.get("money"),
            "for": p.get("for"), "fields": p.get("fields") or {}, "target": _target_public(p.get("target")),
            "state": p.get("state")}


def request(kind: str, fields: Dict[str, Any], target: Dict[str, Any], for_id: Optional[str],
            snapshot: Optional[Dict[str, Any]] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """The agent asks for one checked action on one resolved target. Under one lock: the message
    named by ``--for`` is checked, the user's permission is read, and the record of what that
    message already led to is checked, so the same (message, action, target) is used once and one
    message leads to at most a few actions. ``outcome`` is one of:

    * ``run`` -- allowed by the user's setting; the caller runs it now and calls
      :func:`finish_run` with ``run``. It is recorded as running first, so a crash in between is
      reported as unclear, never run again by itself.
    * ``asked`` -- one box is stored for the user (only one at a time).
    * ``busy`` -- another box is already waiting. ``refused`` -- the setting is Never.
    * ``already`` / ``too_many`` -- this message was already used for this, or for enough."""
    if kind not in chat_actions.BY_KIND:
        raise Refused(f"unknown action {kind!r}")
    a = chat_actions.BY_KIND[kind]
    now = time.time() if now is None else now
    fid = clean(for_id)
    with _locked():
        h = home()
        log, m = _read_log(h), _read_meta(h)
        _sweep(h, m, now)
        if not _for_ok(log, fid, now, float(m.get("cleared_before") or 0)):
            _write_meta(h, m)
            raise Refused("`--for` must name a recent message that the user sent in the dashboard chat")
        perms, grants = _perms_grants(m)
        decision = chat_actions.resolve(perms, grants, kind, target)
        if decision == "refuse":
            _note(h, f"Refused: {a['label']}{_where(target)}. Your setting for it is Never.", now)
            _write_meta(h, m)
            _journal(kind, "refused", "setting", target)
            return {"outcome": "refused"}
        runs = _runs(m)
        key = f"{kind}|{target.get('key')}"
        mine = [r for r in runs.values() if r.get("for") == fid and r.get("state") not in ("expired", "cancelled")]
        dup = next((r for r in mine if r.get("key") == key), None)
        if dup is not None:
            _write_meta(h, m)
            return {"outcome": "already", "state": dup.get("state"), "id": dup.get("id")}
        if len(mine) >= chat_actions.MAX_PER_MESSAGE:
            _write_meta(h, m)
            return {"outcome": "too_many"}
        rid = _new_id()
        # the last two parts of what a yes is bound to: when it ends, and that it is used once
        approved = {**(snapshot or {}), "until": now + PROPOSAL_TTL, "run": rid}
        entry = {"id": rid, "for": fid, "kind": kind, "key": key, "at": now, "target": _target_public(target)}
        if decision == "run" and a["agent_runs"]:
            entry.update(state="running", by="setting", runner=_runner(now))
            runs[rid] = entry
            _write_meta(h, m)
            return {"outcome": "run", "run": rid, "approved": approved}
        cur = _open_proposal(m, now)
        if cur is not None:
            _write_meta(h, m)
            return {"outcome": "busy", "proposal": _proposal_public(cur)}
        prop = {"id": rid, "kind": kind, "fields": dict(fields or {}), "target": dict(target), "for": fid,
                "created": now, "state": "open", "snapshot": approved}
        entry.update(state="asked", proposal=rid)
        runs[rid] = entry
        m["proposal"] = prop
        _write_meta(h, m)
    return {"outcome": "asked", "proposal": _proposal_public(prop)}


def _small(result: Any) -> Any:
    try:
        return result if len(json.dumps(result, default=str)) <= 2000 else None
    except (TypeError, ValueError):
        return None


def _finish(h: Path, m: Dict[str, Any], rid: str, ok: bool, error: Optional[str], by: str, now: float,
            result: Any = None) -> Optional[Dict[str, Any]]:
    runs = _runs(m)
    r = runs.get(rid)
    if not isinstance(r, dict) or r.get("state") != "running":
        return None
    r["state"] = "done" if ok else "failed"
    r["error"] = None if ok else (scrub_secrets(clean(error)) or "it did not run")[:500]
    r["result"] = _small(result) if ok else None
    r["finished"] = now
    p = m.get("proposal")
    if isinstance(p, dict) and p.get("id") == rid and p.get("state") == "running":
        p["state"] = r["state"]
        p["error"] = r["error"]
    tail = "allowed by your setting" if by == "setting" else "you allowed this"
    label, where = _label(r.get("kind")), _where(r.get("target"))
    _note(h, (f"Done: {label}{where} ({tail})." if ok else
              f"Could not do {label}{where}: {r['error']}. Nothing else was tried."), now)
    m["last_activity"] = now
    return r


def finish_run(rid: str, ok: bool, result: Any = None, error: Optional[str] = None,
               now: Optional[float] = None) -> None:
    """After an action allowed by the user's setting ran: record its result and post it in the chat
    as "allowed by your setting"."""
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        r = _finish(h, m, clean(rid), ok, error, "setting", now, result)
        _write_meta(h, m)
    if r:
        _journal(r.get("kind"), r["state"], "setting", r.get("target"))


def current_proposal(now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """The open box exactly as stored (fields, target and snapshot), or None. For the dashboard,
    which builds the box from its own data."""
    import copy
    now = time.time() if now is None else now
    p = _open_proposal(_read_meta(home()), now)
    return copy.deepcopy(p) if p is not None else None


def open_box(now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """The open permission box in public form, or None."""
    p = current_proposal(now)
    return _proposal_public(p) if p is not None else None


def proposal_status(pid: Optional[str] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """The outcome of one action the agent asked for, by the id `chat do` printed."""
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        if _sweep(h, m, now):
            _write_meta(h, m)
    r = _runs(m).get(clean(pid)) if pid else None
    if not isinstance(r, dict):
        return {"state": "none"}
    st = r.get("state")
    says = {"asked": "Waiting for the user to answer the box.",
            "running": "Running now.", "done": "Done.", "failed": "It did not work: " + str(r.get("error")),
            "denied": "The user did not allow it.", "expired": "The box was not answered in time.",
            "cancelled": "Cancelled: " + str(r.get("error") or "what the user saw changed"),
            "unclear": ("Unclear: it was started but its result was not recorded. Ask the user to "
                        "check the dashboard. It will not run again by itself.")}.get(st, "")
    return {"state": st, "id": r.get("id"), "kind": r.get("kind"), "target": r.get("target"),
            "error": r.get("error"), "says": says}


def decide(pid: str, choice: str, current: Optional[Dict[str, Any]], now: Optional[float] = None) -> Dict[str, Any]:
    """Record the user's answer to the box they saw. ``pid`` is the id of that box: a click on a box
    that is no longer the open one does nothing. Under the lock the permission is read again (a row
    set to Never since cancels the box), everything the yes is bound to (``chat_actions.BOUND``,
    ``current`` is how it stands now, None when it cannot be read) is compared with what was shown, and the action is recorded as running before it is returned. The caller runs exactly
    the stored proposal returned here and calls :func:`record_outcome`. Two clicks run it once."""
    import copy
    if choice not in ("allow_once", "always", "deny"):
        raise ValueError("bad choice")
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        _sweep(h, m, now)
        p = _open_proposal(m, now)
        if p is None or p.get("id") != clean(pid):
            _write_meta(h, m)
            return {"outcome": "none" if p is None else "stale"}
        kind = p.get("kind")
        a = chat_actions.BY_KIND[kind]
        runs = _runs(m)
        r = runs.setdefault(p["id"], {"id": p["id"], "kind": kind, "for": p.get("for"), "at": now,
                                      "key": f"{kind}|{(p.get('target') or {}).get('key')}",
                                      "target": _target_public(p.get("target"))})

        def _close(state_word: str, text: str, error: Optional[str] = None):
            p["state"] = state_word
            p["decided"] = now
            r["state"] = state_word
            r["error"] = error
            _note(h, text, now)
            _write_meta(h, m)
            _journal(kind, state_word, "box", p.get("target"))
            return {"outcome": state_word, "proposal": _proposal_public(p)}

        if choice == "deny":
            return _close("denied", f"You did not allow: {a['label']}{_where(p.get('target'))}.")
        if choice == "always" and (not a["can_always"] or (p.get("target") or {}).get("stopped")):
            _write_meta(h, m)
            raise ValueError("this action cannot be set to Always allow")
        perms, grants = _perms_grants(m)
        if chat_actions.resolve(perms, grants, kind, p.get("target")) == "refuse":
            return _close("cancelled", f"Cancelled: {a['label']}. Your setting for it is now Never. "
                                       "Nothing was done.", "your setting for it is now Never")
        t = p.get("target") or {}
        reason = chat_actions.changed(p.get("snapshot"), current)
        if reason:
            reason += " since your agent asked"
            return _close("cancelled", f"Cancelled: {a['label']}, because {reason}. Nothing was done.", reason)
        if choice == "always":
            if a["grantable"]:
                g = grants.setdefault(kind, {})
                g[t["id"]] = {"name": t.get("connection"), "real": bool(t.get("real")), "added": now}
                m["grants"] = grants
            else:
                perms[kind] = chat_actions.ALLOW
                m["perms"] = perms
        p["state"] = "running"
        p["decided"] = now
        p["by"] = choice
        p["runner"] = _runner(now)
        r.update(state="running", by=choice, runner=p["runner"])
        _write_meta(h, m)
        out = copy.deepcopy(p)
    return {"outcome": "run", "proposal": out}


def record_outcome(pid: str, ok: bool, result: Any = None, error: Optional[str] = None,
                   now: Optional[float] = None) -> None:
    """After an action the user allowed in the box ran: record its result and post it in the chat,
    so the user sees it there and the agent with ``chat do --status``."""
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        r = _finish(h, m, clean(pid), ok, error, "box", now, result)
        _write_meta(h, m)
    if r:
        _journal(r.get("kind"), r["state"], "box", r.get("target"))


# ------------------------------------------------------------------ the settings

def settings_view(accts: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """The settings payload for the panel: the group state, one row per action with its allowed
    settings and its current one, and for each money row the accounts allowed by name (with
    whether each is still connected the same way) and the accounts that could be added.
    ``accts`` is the dashboard's own list from :func:`chat_actions.accounts`."""
    meta = _read_meta(home())
    perms, grants = _perms_grants(meta)
    accts = list(accts or [])
    ids = {x["id"] for x in accts}
    rows = []
    for a in chat_actions.ACTIONS:
        g = grants.get(a["kind"], {})
        rows.append({"kind": a["kind"], "label": a["label"], "money": a["money"], "reduces": a["reduces"],
                     "grantable": a["grantable"], "real_confirm": a["real_confirm"],
                     "modes": chat_actions.modes_for(a["kind"]), "mode": perms[a["kind"]],
                     "grants": [{"id": aid, "name": info["name"], "real": info["real"], "connected": aid in ids}
                                for aid, info in sorted(g.items(), key=lambda kv: kv[1]["name"])],
                     "addable": ([x for x in accts if x["id"] not in g] if a["grantable"] else [])})
    return {"group": chat_actions.group_state(perms, grants), "rows": rows, "note": PERM_NOTE,
            "covers": chat_actions.group_covers(), "accounts": accts}


def _cancel_open(h: Path, m: Dict[str, Any], kinds, why: str, now: float) -> None:
    p = _open_proposal(m, now)
    if p is not None and p.get("kind") in kinds:
        p["state"] = "cancelled"
        r = _runs(m).get(p.get("id"))
        if isinstance(r, dict):
            r["state"], r["error"] = "cancelled", why
        _note(h, f"Cancelled: {_label(p.get('kind'))}, because {why}. Nothing was done.", now)


def set_permission(kind: str, mode: str, now: Optional[float] = None) -> None:
    """Set one row. A money row may be Ask each time or Never only. Setting Never cancels a box
    for that action that is waiting now."""
    if kind not in chat_actions.BY_KIND:
        raise ValueError("unknown action")
    if mode not in chat_actions.modes_for(kind):
        raise ValueError("that setting is not available for this action")
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        p = chat_actions.clean_perms(m.get("perms"))
        p[kind] = mode
        m["perms"] = p
        if mode == chat_actions.NEVER:
            _cancel_open(h, m, (kind,), "you set it to Never", now)
        _write_meta(h, m)


def _pick(accts: List[Dict[str, Any]], ids) -> List[Dict[str, Any]]:
    by_id = {x["id"]: x for x in accts or []}
    out = []
    for i in ids or []:
        if i not in by_id:
            raise Refused("an account you picked is no longer connected the same way. Look at the list again.")
        if by_id[i] not in out:
            out.append(by_id[i])
    return out


def set_group(choice: str, accts: Optional[List[Dict[str, Any]]] = None, ids=None,
              confirm_real: bool = False, now: Optional[float] = None) -> Dict[str, Any]:
    """Set every row at once.

    * "allow": every row that cannot use money becomes Always allow; every money row asks, and the
      money actions that may be allowed per account are allowed on exactly the accounts in ``ids``
      (ticked by name in the confirmation). A real money account needs ``confirm_real``.
      Raising a limit still always asks.
    * "ask": every row asks, and every per-account grant is removed.
    * "never": every row is Never (grants are kept but never used while it is so)."""
    if choice not in (chat_actions.ALLOW, chat_actions.ASK, chat_actions.NEVER):
        raise ValueError("bad group choice")
    now = time.time() if now is None else now
    chosen = _pick(accts or [], ids) if choice == chat_actions.ALLOW else []
    if any(x["real"] for x in chosen) and not confirm_real:
        return {"outcome": "confirm_real", "real": [x["name"] for x in chosen if x["real"]]}
    with _locked():
        h = home()
        m = _read_meta(h)
        p = chat_actions.clean_perms(m.get("perms"))
        g = chat_actions.clean_grants(m.get("grants"))
        for a in chat_actions.ACTIONS:
            if choice == chat_actions.ALLOW:
                p[a["kind"]] = chat_actions.ASK if a["money"] else chat_actions.ALLOW
            else:
                p[a["kind"]] = choice
        if choice == chat_actions.ALLOW:
            for k in chat_actions.GRANTABLE:
                g[k] = {x["id"]: {"name": x["name"], "real": bool(x["real"]), "added": now} for x in chosen}
                if not g[k]:
                    g.pop(k)
        elif choice == chat_actions.ASK:
            g = {}
        else:
            _cancel_open(h, m, chat_actions.KINDS, "you set every action to Never", now)
        m["perms"], m["grants"] = p, g
        _write_meta(h, m)
    return {"outcome": "ok"}


def add_grant(kind: str, aid: str, accts: List[Dict[str, Any]], confirm_real: bool = False,
              now: Optional[float] = None) -> Dict[str, Any]:
    """Allow one money action with no box on one account, picked by name in the settings. A real
    money account needs ``confirm_real``, the one extra confirmation."""
    a = chat_actions.BY_KIND.get(kind)
    if not a or not a["grantable"]:
        raise ValueError("this action cannot be allowed per account")
    acct = _pick(accts, [aid])[0]
    if acct["real"] and not confirm_real:
        return {"outcome": "confirm_real", "real": [acct["name"]]}
    now = time.time() if now is None else now
    with _locked():
        h = home()
        m = _read_meta(h)
        g = chat_actions.clean_grants(m.get("grants"))
        g.setdefault(kind, {})[acct["id"]] = {"name": acct["name"], "real": bool(acct["real"]), "added": now}
        m["grants"] = g
        _write_meta(h, m)
    return {"outcome": "ok"}


def remove_grant(kind: str, aid: str) -> Dict[str, Any]:
    with _locked():
        h = home()
        m = _read_meta(h)
        g = chat_actions.clean_grants(m.get("grants"))
        if kind in g:
            g[kind].pop(clean(aid), None)
            if not g[kind]:
                g.pop(kind)
        m["grants"] = g
        _write_meta(h, m)
    return {"outcome": "ok"}


def _wait_again(wid: str, session: Optional[str], agent: Optional[str]) -> str:
    # shlex.quote so a label can never break out of the command, even though _safe_label already
    # restricts the characters allowed.
    parts = ["opentradingagents chat wait"]
    if session:
        parts.append(f"--session {shlex.quote(session)}")
    if agent:
        parts.append(f"--agent {shlex.quote(agent)}")
    return " ".join(parts)


def _delivered_next(msg: Dict[str, Any], wid: str, session: Optional[str], agent: Optional[str]) -> List[str]:
    return [
        f'opentradingagents chat reply --to {msg.get("id")} "your answer"   (shows in the dashboard)',
        'opentradingagents chat status "what you are doing"   (optional, while you work)',
        _wait_again(wid, session, agent) + "   (wait for the next one)",
    ]
