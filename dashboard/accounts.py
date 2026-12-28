"""The life of a trading account on a connection: it starts, it ends, a new one follows.

A connection is a set of keys. The account behind it can change while the keys stay the same:
an account with a time limit ends and a new one is opened on the same key, or the venue moves
the key to another account. Before this module every record was keyed by the connection name
only, so two accounts on one connection were read as one.

The core knows only "an account on a connection": a short local key ("a3"), a label the user
can edit ("Account 3"), a state (``active``, ``ended`` with a plain reason, or ``unknown``) and
its start and end times. The venue's own account id never leaves this file, and even here it is
kept only as a salted hash (``ref``), so nothing shown or exported can reveal it.

Where it comes from: an OPTIONAL adapter method, ``BaseAdapter.account_identity()``. An adapter
without it has one lasting account per connection, exactly as before. An adapter with it is read
on the account reads that already happen (``live_accounts``), never more often.

Rules, in order of importance:

* A change is never read from an error. Only a good read counts, and a read with no id says
  nothing. A new id must be seen on ``CONFIRM_READS`` good reads in a row, at least
  ``CONFIRM_GAP`` seconds apart, before it counts. A flapping id resets the count, so it can
  never split the history.
* A change happens once and is journalled once, also across a crash and across two processes:
  every read-change-write is done under a file lock, and the change is first saved with
  ``journalled: False``, then journalled, then marked.
* While an account has ended or changed and the user has not decided, entries on that
  connection fail closed (``entry_block``). Closing and stops are never blocked here.
* Starting on a new account is the user's decision (``start``), with its own loss floor. So is
  saying that an account marked ended has not ended (``reopen``). Both on the page only.

Files in the home folder: accounts.json (0600) and accounts.lock. Nothing in trades.jsonl is
rewritten: rows written before this existed are attributed when they are read
(``account_of``), and only where it can be shown; otherwise they go to "Earlier account".
"""
import hashlib
import json
import math
import os
import secrets as _rand
import time
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional

from . import state

try:
    import fcntl   # one writer at a time across processes: the dashboard and the command line
except ImportError:  # pragma: no cover - Windows: one process at a time is assumed
    fcntl = None  # type: ignore

FILE = "accounts.json"
LOCK = "accounts.lock"
VERSION = 1
#: Good reads in a row a new id (or an ended state) must be seen on before it counts.
CONFIRM_READS = 2
#: Two reads closer than this are one read for the count (two processes, or a cached reply).
CONFIRM_GAP = 20.0
#: A rise in the balance with nothing of ours open and no trade booked since the last read is
#: money moved in (a top-up or a reset), not profit, once it is above both of these.
JUMP_USD = 1.0
JUMP_PCT = 1.0
STATES = ("active", "ended", "unknown")
#: The words the page shows for a hold, and which of them a user action clears.
HOLD_KINDS = ("ended", "changed", "balance")


class Unreadable(RuntimeError):
    """accounts.json exists but cannot be read. Entries fail closed; nothing is rewritten."""


# ---------------------------------------------------------------- storage

def _path():
    return state.home() / FILE


def _empty() -> Dict:
    return {"version": VERSION, "salt": _rand.token_hex(16), "next": 1,
            "accounts": {}, "connections": {}, "changes": []}


def load(strict: bool = True) -> Dict:
    """The saved record. Missing: an empty one (nothing is known yet). Cut off or not ours:
    ``Unreadable`` when ``strict``, else an empty one (for display only)."""
    p = _path()
    if not p.exists():
        return _empty()
    try:
        data = json.loads(p.read_text())
        if not (isinstance(data, dict) and isinstance(data.get("accounts"), dict)
                and isinstance(data.get("connections"), dict)):
            raise ValueError("not an accounts record")
    except (OSError, ValueError) as e:
        if strict:
            raise Unreadable(f"{FILE} cannot be read ({e})") from e
        return _empty()
    data.setdefault("changes", [])
    data.setdefault("next", len(data["accounts"]) + 1)
    data.setdefault("salt", _rand.token_hex(16))
    return data


def _save(data: Dict) -> None:
    """Written whole to a new file, 0600, then moved over the old one: a crash leaves either
    the old record or the new one, never half of each."""
    p = _path()
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, json.dumps(data, indent=2, sort_keys=True).encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(str(tmp), 0o600)
    tmp.replace(p)


@contextmanager
def _locked() -> Iterator[None]:
    p = state.home() / LOCK
    fd = os.open(str(p), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def edit(change: Callable[[Dict], Any]) -> Any:
    """One read-change-write under the file lock. ``change(data)`` returns its result; the
    record is saved only when it changed. Never call a venue inside ``change``."""
    with _locked():
        data = load(strict=True)
        before = json.dumps(data, sort_keys=True)
        out = change(data)
        if json.dumps(data, sort_keys=True) != before:
            _save(data)
        return out


# ---------------------------------------------------------------- helpers

def _finite(x) -> bool:
    try:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    except OverflowError:   # a whole number too long for a float
        return False


def _ts(x) -> Optional[int]:
    """A time as whole seconds; milliseconds are recognised and divided down."""
    if not _finite(x) or x <= 0:
        return None
    return int(x / 1000) if x > 1e12 else int(x)


def ref_of(data: Dict, venue_id: Any) -> Optional[str]:
    """The venue's account id, salted and hashed: enough to tell two accounts apart, never
    enough to read the id back."""
    if venue_id is None or str(venue_id).strip() == "":
        return None
    raw = f"{data.get('salt', '')}\0{str(venue_id).strip()}".encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def aware(connection: Optional[Dict]) -> bool:
    """Whether this connection's adapter can say which account it trades (``account_identity``).
    Read from the adapter's class: no keys, no call to the venue."""
    if not connection:
        return False
    from . import adapters
    try:
        cls = adapters.adapter_class(connection)
    except Exception:  # noqa: BLE001 - an adapter that cannot be loaded trades nothing anyway
        return False
    return getattr(cls, "account_identity", None) is not adapters.BaseAdapter.account_identity


def _connections() -> Dict[str, Dict]:
    try:
        c = state.read_json("connections.json", {})
    except (OSError, ValueError):
        return {}
    return c if isinstance(c, dict) else {}


def _labels_used(data: Dict, connection: str) -> int:
    return sum(1 for a in data["accounts"].values() if a.get("connection") == connection and not a.get("legacy"))


def _new_account(data: Dict, connection: str, now: float, **fields) -> Dict:
    key = f"a{int(data['next'])}"
    data["next"] = int(data["next"]) + 1
    legacy = bool(fields.pop("legacy", False))
    label = "Earlier account" if legacy else f"Account {_labels_used(data, connection) + 1}"
    acct = {"key": key, "connection": connection, "label": label, "ref": None, "state": "active",
            "reason": None, "result": None, "started_at": None, "ends_at": None,
            "first_seen": int(now), "last_seen": int(now), "ended_at": None,
            "start_equity": None, "last_equity": None, "final_equity": None, "currency": None,
            "size_usd": None, "floor_usd": None, "legacy": legacy}
    acct.update({k: v for k, v in fields.items() if v is not None})
    data["accounts"][key] = acct
    return acct


def _conn_entry(data: Dict, connection: str) -> Dict:
    c = data["connections"].setdefault(connection, {})
    for k in ("current", "candidate", "ending", "hold", "legacy", "removed_at", "last_equity",
              "last_read_at", "connect_ref"):
        c.setdefault(k, None)
    return c


def _has_legacy(connection: str, before: Optional[int] = None) -> bool:
    """Whether anything was written for this connection before accounts were kept: a journal
    row with no account on it (and, with ``before``, from before that time)."""
    p = state.home() / "trades.jsonl"
    if not p.exists():
        return False
    quiet = ('"event": "connection_added"', '"event": "connection_removed"', '"event": "trade_settings"')
    try:
        for line in p.read_text(errors="replace").splitlines():
            if (f'"connection": {json.dumps(connection)}' in line and '"account":' not in line
                    and not any(q in line for q in quiet)):
                if before is None:
                    return True
                try:
                    if float(json.loads(line).get("at") or 0) < before:
                        return True
                except (ValueError, RecursionError):
                    return True
    except OSError:
        return True   # cannot tell: keep an earlier-account bucket rather than guess
    return False


def _gone_connections(connected) -> Dict[str, int]:
    """Connections the journal names that are not connected now and have no record yet:
    {name: time of their last row}."""
    p = state.home() / "trades.jsonl"
    out: Dict[str, int] = {}
    if not p.exists():
        return out
    try:
        text = p.read_text(errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        name = r.get("connection") if isinstance(r, dict) else None
        if isinstance(name, str) and name and name not in connected and _finite(r.get("at")):
            out[name] = max(out.get(name, 0), int(r["at"]))
    return out


def keep_gone(now: Optional[float] = None) -> List[str]:
    """Migration, once per name: a connection removed before this version kept accounts still
    has its rows in the journal. Each such name gets one ended "Earlier account" holding them,
    so its history stays readable on its own, and nothing of it reaches a connection added
    under another name. Additive: trades.jsonl is not touched."""
    now = time.time() if now is None else now
    connected = set(_connections())
    try:
        known = set(load(strict=True)["connections"])
    except Unreadable:
        return []
    gone = {n: at for n, at in _gone_connections(connected | known).items()}
    if not gone:
        return []

    def run(data):
        made = []
        for name, last in sorted(gone.items()):
            if name in data["connections"]:
                continue
            c = _conn_entry(data, name)
            acct = _new_account(data, name, now, legacy=True, state="ended", ended_at=last,
                                reason="its connection was removed before this version kept track of accounts")
            c["legacy"] = {"to": None, "from": None, "earlier": acct["key"], "positions": None,
                           "at": int(now), "basis": "connection removed earlier"}
            c["removed_at"] = int(last)
            made.append(name)
        return made
    try:
        return edit(run)
    except Unreadable:
        return []


def _first(data: Dict, connection: str, now: float, conn: Optional[Dict],
           ident: Optional[Dict] = None) -> Dict:
    """The first account of a connection, the moment it is first known. What was written for
    the connection before that is attributed here, and only where it can be shown:

    * an adapter that cannot tell accounts apart has one lasting account: all of it is that one;
    * an adapter that can, and says when the current account started: rows from then on are it,
      rows before go to an "Earlier account";
    * an adapter that can but does not say when it started: everything before goes to the
      "Earlier account". It is not guessed.

    Positions still open are kept on the current account (the venue's own reads keep deciding
    whether they are still there), except one opened before a known start."""
    c = _conn_entry(data, connection)
    ident = ident or {}
    base = (conn or {}).get("baseline_equity")
    started = _ts(ident.get("started_at"))
    cur = _new_account(data, connection, now, ref=ref_of(data, ident.get("id")),
                       started_at=started, ends_at=_ts(ident.get("ends_at")),
                       start_equity=float(base) if _finite(base) and base > 0 else None,
                       currency=ident.get("currency") or (conn or {}).get("baseline_currency"),
                       size_usd=ident.get("size_usd") if _finite(ident.get("size_usd")) else
                       ((conn or {}).get("capital_usd") if _finite((conn or {}).get("capital_usd")) else None),
                       testnet=(conn or {}).get("testnet"))
    c["current"] = cur["key"]
    if ident.get("id") is None:          # one lasting account: everything before is this one
        c["legacy"] = {"to": cur["key"], "from": None, "earlier": None, "positions": cur["key"],
                       "basis": "one lasting account"}
        return cur
    # Where the rows before this belong, from evidence only:
    # 1. the venue says when this account started: rows from then on are it;
    # 2. else the connection was set up on this very account (the id its keys check read when it
    #    was added is this one): rows from when it was added are it;
    # 3. else none of them is shown as it.
    stored = c.get("connect_ref") or ref_of(data, (conn or {}).get("account_id"))
    added = _ts((conn or {}).get("added_at"))
    frm, basis = None, None
    if started:
        frm, basis = started, "the venue's start time"
    elif stored and stored == cur["ref"] and added:
        frm, basis = added, "the connection was set up on this account"
    earlier = None
    if _has_legacy(connection, before=frm):
        earlier = _new_account(data, connection, now, legacy=True, state="ended",
                               reason="it was traded before this version kept track of accounts",
                               ended_at=frm or int(now),
                               ref=stored if stored and stored != cur["ref"] else None)["key"]
    c["legacy"] = {"to": cur["key"] if frm else None, "from": frm, "earlier": earlier,
                   "positions": cur["key"], "positions_from": started, "at": int(now), "basis": basis}
    return cur


# ---------------------------------------------------------------- reading

def current(connection: str, data: Optional[Dict] = None) -> Optional[str]:
    try:
        data = data if data is not None else load(strict=True)
    except Unreadable:
        return None
    return ((data.get("connections") or {}).get(connection) or {}).get("current")


def key_for(connection: Optional[str]) -> Optional[str]:
    """The account a new record on ``connection`` belongs to now. For an adapter with one lasting
    account it is created on first use. None while an adapter that can tell accounts apart has
    not been read yet (entries are refused meanwhile), or when the record cannot be read. Never
    raises: it is on the journal's path."""
    if not connection:
        return None
    try:
        data = load(strict=True)
    except Unreadable:
        return None
    k = current(connection, data)
    if k:
        return k
    conn = _connections().get(connection)
    if conn is None or aware(conn):
        return None
    try:
        def create(d):
            k2 = current(connection, d)
            if k2:
                return k2
            return _first(d, connection, time.time(), conn)["key"]
        return edit(create)
    except (OSError, Unreadable):
        return None


def account_of(row: Dict, data: Optional[Dict] = None) -> Optional[str]:
    """The account a journal row or position belongs to: its own ``account`` field, else the
    rule saved when the connection's first account was made (``_first``). None: not known."""
    if not isinstance(row, dict):
        return None
    if row.get("account"):
        return row["account"]
    conn = row.get("connection")
    if not conn:
        return None
    if data is None:
        try:
            data = load(strict=True)
        except Unreadable:
            return None
    leg = ((data.get("connections") or {}).get(conn) or {}).get("legacy")
    if not leg:
        return None
    is_pos = "opened_at" in row and "event" not in row
    if is_pos:
        frm = leg.get("positions_from")
        at = row.get("opened_at")
        if frm and _finite(at) and at < frm:
            return leg.get("earlier")
        return leg.get("positions")
    at = row.get("at")
    if leg.get("to") and (leg.get("from") is None or (_finite(at) and at >= leg["from"])):
        return leg["to"]
    return leg.get("earlier")


def attribute(rows: List[Dict], data: Optional[Dict] = None) -> List[Dict]:
    """Copies of ``rows`` with ``account`` filled in where it is known. Nothing on disk changes."""
    if data is None:
        data = load(strict=False)
    out = []
    for r in rows:
        if isinstance(r, dict) and not r.get("account") and r.get("connection"):
            k = account_of(r, data)
            r = {**r, "account": k} if k else r
        out.append(r)
    return out


def scope(rows: List[Dict], account: Optional[str], data: Optional[Dict] = None) -> List[Dict]:
    """Rows of one view: ``None`` or "all" keeps every row; "current" keeps rows of each
    connection's current account; a key keeps that account's. A row with no connection is not
    about an account and is always kept."""
    if not account or account == "all":
        return list(rows)
    if data is None:
        data = load(strict=False)
    if account == "current":
        keep = {c.get("current") for c in (data.get("connections") or {}).values()
                if c.get("current") and not c.get("removed_at")}
    else:
        keep = {account}
    conns = data.get("connections") or {}
    out = []
    for r in rows:
        if not isinstance(r, dict) or not r.get("connection"):
            out.append(r)
            continue
        k = account_of(r, data)
        if k in keep:
            out.append(r)
        elif k is None and account == "current" and not (conns.get(r["connection"]) or {}).get("current"):
            out.append(r)   # a connection whose account is not known yet: shown as now, as before
    return out


def floor_for(connection: str) -> Optional[float]:
    """The loss floor the user set for the account this connection trades now, or None. The
    entry check uses the tighter of this and the shared floor, so it can only tighten."""
    try:
        data = load(strict=True)
    except Unreadable:
        return None
    k = current(connection, data)
    v = (data["accounts"].get(k) or {}).get("floor_usd") if k else None
    return float(v) if _finite(v) and v > 0 else None


def unmeasured(connection: str) -> Optional[str]:
    """Why the balance read on ``connection`` now says nothing about a loss, or None. The start the
    loss is counted from is another account's: a new one waits for the user's start, or its start is
    not finished, or the venue showed a different account and it is read again first."""
    try:
        data = load(strict=True)
    except Unreadable:
        return None   # entries are refused already; the floor stays on guard with what it has
    c = (data.get("connections") or {}).get(connection) or {}
    label = (data["accounts"].get(c.get("current") or "") or {}).get("label")
    if (c.get("hold") or {}).get("kind") == "changed" or _unfinished(data, connection):
        return f"{label} is not started yet; its loss is counted from the balance it has when you start it"
    if c.get("candidate"):
        return f"the venue shows a different account than {label}; it is read again first"
    return None


def _unfinished(data: Dict, connection: str) -> bool:
    """Whether a start is on record and what follows it is not done (a crash in between)."""
    return any(ch.get("kind") == "started" and ch.get("connection") == connection and not ch.get("settled")
               for ch in data["changes"])


def entry_block(connection: str, prepared: Optional[str] = None,
                conn: Optional[Dict] = None) -> Optional[str]:
    """Why no new entry may open on ``connection`` now, or None. Fail closed: a record that
    cannot be read blocks. Exits never come here."""
    try:
        data = load(strict=True)
    except Unreadable as e:
        return f"the account record cannot be read ({e}); nothing new opens until it can"
    c = (data.get("connections") or {}).get(connection)
    if not c or not c.get("current"):
        conn = conn if conn is not None else _connections().get(connection)
        if conn is not None and aware(conn):
            return (f"the account on {connection} has not been read yet; nothing new opens until "
                    f"the venue says which account it is")
        return None   # one lasting account, made on first use: as before
    cur = data["accounts"].get(c["current"]) or {}
    hold = c.get("hold")
    if hold:
        return hold_text(data, connection, hold)
    if cur.get("state") == "ended":
        return f"{cur.get('label')} on {connection} has ended; nothing new opens on it"
    if _unfinished(data, connection):
        return (f"the start of {cur.get('label')} on {connection} is not finished yet; nothing new opens "
                f"until it is")
    cand = c.get("candidate")
    if cand and int(cand.get("reads") or 0) >= 1:
        return (f"the venue shows a different account on {connection}; it is read again before "
                f"anything new opens")
    if prepared and prepared != c["current"]:
        was = (data["accounts"].get(prepared) or {}).get("label") or "an earlier account"
        return (f"this order was prepared for {was}, but {connection} now trades {cur.get('label')}, "
                f"so it was not sent")
    return None


def hold_text(data: Dict, connection: str, hold: Dict) -> str:
    frm = (data["accounts"].get(hold.get("from")) or {})
    to = (data["accounts"].get(hold.get("to")) or {})
    kind = hold.get("kind")
    if kind == "balance":
        return (f"the balance of {frm.get('label') or connection} rose by ${hold.get('rise', 0):,.2f} with "
                f"nothing open: a top-up or a reset is not profit. Nothing new opens until you choose "
                f"how the loss is counted, in the dashboard")
    why = f" ({frm['reason']})" if frm.get("reason") else ""
    if to:
        return (f"{frm.get('label') or 'The account'} on {connection} ended{why} and {to.get('label')} "
                f"started. Nothing new opens until you choose what trades on it, in the dashboard")
    return f"{frm.get('label') or 'The account'} on {connection} ended{why}. Nothing new opens on it"


# ---------------------------------------------------------------- watching

def _change(data: Dict, connection: str, kind: str, now: float, **fields) -> Dict:
    ch = {"id": f"c{len(data['changes']) + 1}-{int(now)}", "connection": connection, "kind": kind,
          "at": int(now), "journalled": False, "settled": False, **fields}
    data["changes"].append(ch)
    return ch


def _count(prev: Optional[Dict], ident: Optional[Dict], now: float, **fields) -> Dict:
    """One more read that says the same as ``prev`` (None: the first). It counts only when it is a
    read of its own: ``CONFIRM_GAP`` after the last one, and not the same venue reply again
    (``as_of``, where the adapter says when its reply was read)."""
    as_of = (ident or {}).get("as_of")
    if prev is None:
        return {**fields, "reads": 1, "first_at": now, "last_at": now, "as_of": as_of}
    if now - float(prev.get("last_at") or 0) >= CONFIRM_GAP and (as_of is None or as_of != prev.get("as_of")):
        prev.update(reads=int(prev.get("reads") or 0) + 1, last_at=now, as_of=as_of)
    return prev


def _rose(cur: Dict, before, after) -> bool:
    """Whether the balance rose by more than reading noise."""
    return bool(_finite(before) and _finite(after) and float(after) - float(before) >
                max(JUMP_USD, abs(float(cur.get("start_equity") or after)) * JUMP_PCT / 100))


def _hold_balance(data: Dict, connection: str, cur: Dict, before, after, now: float) -> Dict:
    """Hold ``connection`` until the user says how a rise with nothing open is counted."""
    rise = round(float(after) - float(before), 2)
    data["connections"][connection]["hold"] = {
        "kind": "balance", "from": cur["key"], "to": cur["key"], "since": int(now),
        "before": float(before), "after": float(after), "rise": rise}
    return _change(data, connection, "balance", now, to=cur["key"], before=float(before),
                   after=float(after), rise=rise)


def observe(connection: str, ident: Optional[Dict], equity: Optional[float] = None,
            quiet: bool = False, now: Optional[float] = None, conn: Optional[Dict] = None) -> Dict:
    """One GOOD read of the account on ``connection``. ``ident`` is what the adapter's
    ``account_identity`` said (None: it cannot tell accounts apart). ``quiet``: nothing of ours
    was open and no trade was booked on it since the last read, so a rise in the balance cannot
    be a trade. Returns {"current": key, "changes": [the change records made now]}; the trader
    journals and settles them (``pending``)."""
    now = time.time() if now is None else now
    conn = conn if conn is not None else _connections().get(connection)

    def run(data):
        made: List[Dict] = []
        c = _conn_entry(data, connection)
        c["removed_at"] = None
        if ident is not None and not isinstance(ident, dict):
            return {"current": c.get("current"), "changes": made}
        vid = (ident or {}).get("id")
        if not c.get("current"):
            if ident is not None and vid is None:
                return {"current": None, "changes": made}   # no id yet: wait for one
            cur = _first(data, connection, now, conn, ident)
            made.append(_change(data, connection, "seen", now, to=cur["key"]))
        cur = data["accounts"][c["current"]]
        ref = ref_of(data, vid)
        if ident is not None and ref is not None and cur.get("ref") is not None and ref != cur["ref"]:
            # another account than the one on record
            cand = c.get("candidate")
            cand = c["candidate"] = _count(cand if cand and cand.get("ref") == ref else None, ident, now, ref=ref)
            if int(cand["reads"]) >= CONFIRM_READS:
                made.append(_switch(data, connection, c, cur, ref, ident, equity, now, conn))
            return {"current": c["current"], "changes": made}
        if ident is not None and ref is not None and cur.get("ref") is None:
            cur["ref"] = ref   # the first id seen on an account made before any id was known
        if c.get("candidate"):
            c["candidate"] = None   # the account on record again: the other read was a flap
        cur["last_seen"] = int(now)
        if _finite(equity):
            if cur.get("start_equity") is None:
                cur["start_equity"] = float(equity)
            last = c.get("last_equity")
            if quiet and _rose(cur, last, equity) and not c.get("hold") and cur.get("state") == "active":
                made.append(_hold_balance(data, connection, cur, last, equity, now))
            cur["last_equity"] = float(equity)
            c["last_equity"] = float(equity)
        c["last_read_at"] = int(now)
        for k in ("ends_at", "started_at"):
            v = _ts((ident or {}).get(k))
            if v and not cur.get(k):
                cur[k] = v
        if _finite((ident or {}).get("size_usd")):
            cur["size_usd"] = float(ident["size_usd"])
        # a state with no time on it could be a reply the adapter kept: it says nothing, here and
        # when an end is taken back (Trader.reopen_account), so no end is made that could not be undone
        st = (ident or {}).get("state") if _finite((ident or {}).get("as_of")) else None
        if st == "ended" and cur.get("state") == "active":
            ending = c["ending"] = _count(c.get("ending"), ident, now)
            if int(ending["reads"]) >= CONFIRM_READS:
                _end(cur, ident, equity, now)
                c["ending"] = None
                c["hold"] = {"kind": "ended", "from": cur["key"], "to": None, "since": int(now)}
                made.append(_change(data, connection, "ended", now, **{"from": cur["key"]}))
        elif st == "active" and c.get("ending"):
            c["ending"] = None
        return {"current": c["current"], "changes": made}

    return edit(run)


def _end(acct: Dict, ident: Optional[Dict], equity, now: float) -> None:
    acct["state"] = "ended"
    acct["ended_at"] = acct.get("ended_at") or int(now)
    acct["reason"] = acct.get("reason") or (ident or {}).get("reason") or "the venue shows it as ended"
    if (ident or {}).get("result"):
        acct["result"] = str(ident["result"])[:40]
    if _finite(equity):
        acct["final_equity"] = float(equity)
    elif _finite(acct.get("last_equity")):
        acct["final_equity"] = acct["last_equity"]


def _switch(data, connection, c, cur, ref, ident, equity, now, conn) -> Dict:
    """A new account is confirmed on ``connection``: the old one is ended (if it was not yet),
    an account already on record with this id is used again (a flap back never makes a third),
    and the connection is held until the user decides."""
    if cur.get("state") != "ended":
        _end(cur, None, None, now)
        cur["reason"] = cur.get("reason") if cur.get("reason") != "the venue shows it as ended" else None
        cur["reason"] = cur["reason"] or "a new account started on this connection"
    again = next((a for a in data["accounts"].values()
                  if a.get("connection") == connection and a.get("ref") == ref), None)
    if again is not None:
        again["state"] = "active"
        again["ended_at"] = None
        again["last_seen"] = int(now)
        new = again
    else:
        new = _new_account(data, connection, now, ref=ref, started_at=_ts((ident or {}).get("started_at")),
                           ends_at=_ts((ident or {}).get("ends_at")),
                           start_equity=float(equity) if _finite(equity) else None,
                           last_equity=float(equity) if _finite(equity) else None,
                           currency=(ident or {}).get("currency"),
                           size_usd=(ident or {}).get("size_usd") if _finite((ident or {}).get("size_usd")) else None,
                           testnet=(conn or {}).get("testnet"))
    c["current"] = new["key"]
    c["candidate"] = None
    c["ending"] = None
    c["last_equity"] = float(equity) if _finite(equity) else None
    prev_hold = c.get("hold") or {}
    c["hold"] = {"kind": "changed", "from": prev_hold.get("from") if prev_hold.get("kind") == "ended" else cur["key"],
                 "to": new["key"], "since": int(now), "offer": prev_hold.get("offer")}
    return _change(data, connection, "changed", now, **{"from": c["hold"]["from"], "to": new["key"]})


def on_removed(connection: str, now: Optional[float] = None) -> None:
    """The user removed the connection: its account history stays, marked as no longer
    watched. Nothing is deleted."""
    now = time.time() if now is None else now

    def run(data):
        c = data["connections"].get(connection)
        if not c:
            return
        c["removed_at"] = int(now)
        cur = data["accounts"].get(c.get("current") or "")
        if cur and cur.get("state") == "active":
            # no longer traded through this app: it reads as ended, with its result, and comes
            # back only if this very account is connected again under this name (on_added)
            cur["state"] = "ended"
            cur["reason"] = "you removed its connection"
            cur["ended_at"] = int(now)
            cur["removed_end"] = True
            if _finite(cur.get("last_equity")) and not _finite(cur.get("final_equity")):
                cur["final_equity"] = cur["last_equity"]
        c["candidate"] = None
        c["ending"] = None
    try:
        edit(run)
    except Unreadable:
        pass


def on_added(connection: str, check: Dict, conn: Dict, now: Optional[float] = None) -> List[Dict]:
    """The user added (or added again) ``connection``; ``check`` is what its keys check read. Added
    again on another account than the one on record: a change, held until the user decides, as
    for one found by the reads (the strategies that named this connection must not trade on the
    new account by themselves). Same account, or a new name: nothing to hold."""
    now = time.time() if now is None else now
    vid = check.get("account_id")

    def run(data):
        if vid is not None:   # the id the keys check read as the connection was added (a hash)
            _conn_entry(data, connection)["connect_ref"] = ref_of(data, vid)
        c = data["connections"].get(connection)
        if not c or not c.get("current"):
            if aware(conn) and vid is not None:   # the keys check is a good read: its first account
                cur = _first(data, connection, now, conn, {"id": vid})
                return [_change(data, connection, "seen", now, to=cur["key"])]
            return []
        cur = data["accounts"].get(c["current"]) or {}
        c["removed_at"] = None
        ref = ref_of(data, vid)
        if not aware(conn) or ref is None or cur.get("ref") is None or ref == cur.get("ref"):
            if cur.get("state") == "unknown" or cur.get("removed_end"):
                cur["state"], cur["reason"], cur["ended_at"] = "active", None, None
                cur.pop("removed_end", None)
            return []
        bal = check.get("balance")
        return [_switch(data, connection, c, cur, ref, {"id": vid}, bal if _finite(bal) else None, now, conn)]
    try:
        return edit(run)
    except Unreadable:
        return []


def change(change_id: str) -> Optional[Dict]:
    """One change as it is on record now; None once it is gone (settled long ago)."""
    return next((ch for ch in load(strict=True)["changes"] if ch.get("id") == change_id), None)


def pending() -> List[Dict]:
    try:
        return [ch for ch in load(strict=True)["changes"] if not (ch.get("journalled") and ch.get("settled"))]
    except Unreadable:
        return []


def mark(change_id: str, **fields) -> None:
    def run(data):
        for ch in data["changes"]:
            if ch.get("id") == change_id:
                ch.update(fields)
        # keep the file small: settled and journalled changes older than the last 200 go
        done = [ch for ch in data["changes"] if ch.get("journalled") and ch.get("settled")]
        if len(done) > 200:
            drop = {id(ch) for ch in done[:-200]}
            data["changes"] = [ch for ch in data["changes"] if id(ch) not in drop]
    edit(run)


# ---------------------------------------------------------------- the user's choices

def _check_shown(data: Dict, connection: str, account: Optional[str]) -> None:
    """A choice is for the account the user was shown (``account``, its key). None given, or another
    one there now: refused, because the floor and the strategies were not chosen for that one."""
    if not account:
        raise ValueError("the request did not say which account it is for, so nothing was changed. Look at "
                         "the account again and choose once more")
    now = data["accounts"].get((data["connections"].get(connection) or {}).get("current") or "") or {}
    if now.get("key") != account:
        raise ValueError(f"{connection} is on another account now ({now.get('label') or 'not known'}) than the "
                         f"one you were shown, so nothing was changed. Look at it again and choose once more")


def check_start(connection: str, floor_usd, account: Optional[str], data: Optional[Dict] = None) -> Dict:
    """Every reason a start may be refused, in one place: asked before anything is touched, and
    again by ``start`` under the lock. Returns the account it would start, else ValueError.
    ``account``: the key of the one the user was shown (``_check_shown``)."""
    data = load(strict=True) if data is None else data
    _check_shown(data, connection, account)
    c = data["connections"].get(connection) or {}
    hold = c.get("hold")
    if not hold or hold.get("kind") not in ("changed", "balance") or hold.get("to") != c.get("current"):
        raise ValueError(f"{connection} is not waiting for a new account to start")
    acct = data["accounts"][c["current"]]
    if acct.get("state") != "active":
        raise ValueError(f"{acct.get('label')} is not active")
    if floor_usd is None and hold["kind"] == "changed":
        raise ValueError(f"set a loss floor for {acct.get('label')} before it trades")
    if floor_usd is not None and not (_finite(floor_usd) and floor_usd > 0):
        raise ValueError("the loss floor must be an amount above zero")
    return acct


def start(connection: str, floor_usd: float, equity: float, account: Optional[str], now: Optional[float] = None,
          positions: Optional[List[Dict]] = None, currency: Optional[str] = None) -> Dict:
    """The user chose to trade on the new account: its loss floor (theirs, required) and the
    balance the loss is counted from. Clears the hold. The caller re-reads the venue first.

    What must follow (the balance the loss is counted from, and what was decided for each of
    ``positions``) is saved in the same write as a change of kind ``started``: the trader acts on
    it after this, so a start that is refused has touched nothing, and one cut off by a crash is
    finished later. Nothing new opens until it is (``entry_block``)."""
    now = time.time() if now is None else now
    if not (_finite(equity) and equity > 0):
        raise ValueError("the new account's balance could not be read, so nothing was changed")

    def run(data):
        acct = check_start(connection, floor_usd, account, data)
        c = data["connections"][connection]
        hold = c["hold"]
        if floor_usd is not None:
            acct["floor_usd"] = float(floor_usd)
        acct["start_equity"] = float(equity)
        acct["started_by_you_at"] = int(now)
        c["hold"] = None
        c["last_equity"] = float(equity)
        ch = _change(data, connection, "started", now, to=acct["key"], equity=float(equity), hold=hold["kind"],
                     currency=currency,
                     positions=positions or [], journalled=True)   # its row is written by the caller
        return {"connection": connection, "account": acct["key"], "label": acct["label"],
                "floor_usd": acct.get("floor_usd"), "start_equity": float(equity), "hold_was": hold,
                "change": ch}
    return edit(run)


def check_reopen(connection: str, account: Optional[str], data: Optional[Dict] = None) -> Dict:
    """The account on ``connection`` that is marked ended and held for it, else ValueError.
    ``account``: the key of the one the user was shown (``_check_shown``)."""
    data = load(strict=True) if data is None else data
    _check_shown(data, connection, account)
    c = data["connections"].get(connection) or {}
    acct = data["accounts"].get(c.get("current") or "") or {}
    if (c.get("hold") or {}).get("kind") != "ended" or acct.get("state") != "ended" or c.get("removed_at"):
        raise ValueError(f"the account on {connection} has not ended, so there is nothing to undo")
    if c.get("candidate"):
        raise ValueError(f"the venue shows a different account on {connection}; it is read again first")
    return acct


def reopen(connection: str, account: str, equity: float, quiet: bool = False, now: Optional[float] = None) -> Dict:
    """The user said the account marked ended has not ended, and a fresh read of the venue agrees
    (the caller made it). Only the mark and its hold go: the start the loss is counted from and
    the account's own floor stay as they were. A balance that rose while it was marked ended,
    with nothing of ours open (``quiet``), is money moved in, and is asked about as always."""
    now = time.time() if now is None else now
    if not _finite(equity):
        raise ValueError("the account's balance could not be read, so nothing was changed")

    def run(data):
        acct = check_reopen(connection, account, data)
        c = data["connections"][connection]
        before = acct.get("final_equity")
        acct.update(state="active", reason=None, result=None, ended_at=None, final_equity=None,
                    last_equity=float(equity), last_seen=int(now))
        c["ending"], c["hold"], c["last_equity"] = None, None, float(equity)
        if quiet and _rose(acct, before, equity):
            _hold_balance(data, connection, acct, before, equity, now)
        return {"connection": connection, "account": acct["key"], "label": acct["label"], "hold": c["hold"]}
    return edit(run)


def keep_counting(connection: str, account: Optional[str]) -> Dict:
    """The user said a balance rise was not a top-up: the loss keeps counting from the old start.
    ``account``: the key of the one the user was shown (``_check_shown``)."""
    def run(data):
        _check_shown(data, connection, account)
        c = data["connections"].get(connection) or {}
        if (c.get("hold") or {}).get("kind") != "balance":
            raise ValueError(f"{connection} is not waiting on a balance question")
        c["hold"] = None
        return {"connection": connection}
    return edit(run)


def set_label(key: str, label: str) -> Dict:
    label = " ".join(str(label or "").split())[:40]
    if not label:
        raise ValueError("give the account a short name")

    def run(data):
        if key not in data["accounts"]:
            raise ValueError(f"no account {key!r}; see `opentradingagents accounts`")
        data["accounts"][key]["label"] = label
        return dict(data["accounts"][key])
    return edit(run)


def set_offer(change_id: str, offer: List[Dict]) -> List[Dict]:
    """Remember which strategies traded on the connection when it was held, once: a crash and a
    second try keep the first list (the strategies are already off by then)."""
    def run(data):
        for ch in data["changes"]:
            if ch.get("id") == change_id:
                if ch.get("offer") is None:
                    ch["offer"] = offer
                c = data["connections"].get(ch["connection"]) or {}
                if c.get("hold") and c["hold"].get("offer") is None:
                    c["hold"]["offer"] = ch["offer"]
                return ch["offer"]
        return offer
    return edit(run)


# ---------------------------------------------------------------- what the page and CLI show

PUBLIC = ("key", "connection", "label", "state", "reason", "result", "started_at", "ends_at",
          "first_seen", "ended_at", "start_equity", "final_equity", "last_equity", "currency",
          "size_usd", "floor_usd", "legacy", "testnet")


def results(rows: List[Dict], data: Dict) -> Dict[str, Dict]:
    """Per account, from the closed trades: trades, wins, losses, P&L known, trades whose P&L is
    not known."""
    out: Dict[str, Dict] = {}
    for r in rows:
        if not isinstance(r, dict) or r.get("event") != "closed":
            continue
        k = account_of(r, data)
        if not k:
            continue
        o = out.setdefault(k, {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0, "unknown_pnl": 0})
        o["trades"] += 1
        p = r.get("pnl")
        if _finite(p):
            o["pnl"] = round(o["pnl"] + p, 6)
            o["wins" if p > 0 else "losses"] += 1 if p != 0 else 0
        else:
            o["unknown_pnl"] += 1
    return out


def public(rows: Optional[List[Dict]] = None, data: Optional[Dict] = None) -> Dict:
    """Accounts for the page and the CLI: never a ref or a venue id. Each with its result: the
    change in its balance from start to end where both are known (``result_usd``), and the sum
    of its closed trades (``trades_pnl``)."""
    if data is None:
        try:
            data = load(strict=True)
            unreadable = None
        except Unreadable as e:
            data, unreadable = _empty(), str(e)
    else:
        unreadable = None
    res = results(rows or [], data)
    accts = []
    for a in sorted(data["accounts"].values(), key=lambda a: (a.get("connection") or "", a.get("first_seen") or 0)):
        o = {k: a.get(k) for k in PUBLIC}
        c = data["connections"].get(a.get("connection")) or {}
        o["current"] = c.get("current") == a["key"] and not c.get("removed_at")
        end = a.get("final_equity") if a.get("state") != "active" else a.get("last_equity")
        o["result_usd"] = (round(float(end) - float(a["start_equity"]), 2)
                           if _finite(end) and _finite(a.get("start_equity")) else None)
        o.update({f"trades_{k}" if k != "trades" else "trades": v for k, v in (res.get(a["key"]) or
                  {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0, "unknown_pnl": 0}).items()})
        accts.append(o)
    conns = {}
    for name, c in data["connections"].items():
        hold = c.get("hold")
        conns[name] = {"current": None if c.get("removed_at") else c.get("current"),
                       "removed": bool(c.get("removed_at")),
                       "checking": bool(c.get("candidate")),
                       "hold": ({**{k: v for k, v in hold.items() if k != "offer"},
                                 "offer": hold.get("offer") or [], "says": hold_text(data, name, hold)}
                                if hold else None)}
    return {"accounts": accts, "connections": conns, "unreadable": unreadable}
