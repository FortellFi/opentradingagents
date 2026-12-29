"""An entry the venue did not take: try it again, ask you, or stop. One place for the rule.

What happens next depends on why it failed (``classify``):

* ``retry``: a fault that passes on its own (a connection never made, a rate limit, a server
  fault), and it is certain that no order was placed. Tried again after ``WAITS``, through the
  same full path as a first entry, and only until ``execution.entry_retry_cutoff`` of a candle
  has gone by since the signal.
* ``ask``: no order was placed either, but a person should decide (a key without a permission,
  not enough margin, a venue rule, a code nobody knows). It goes to the approvals with the
  reason. A retry that runs out of tries or time ends here too.
* ``unsure``: the order may have reached the venue. Never sent again and never asked, since
  approving would send a second one.

Refusals by the user's own limits, skips and unknown fills (``open_unknown``) never come here.
Nothing here is called by an exit, a stop, a close or the kill switch.

One record per signal, timeframe and connection (``FILE``) makes two orders for one signal
impossible, across threads, processes and restarts: a try starts only by changing the record
under one lock (``begin`` for the first, ``take_due`` for the rest), and the record is marked
"sending" just before the order goes out. A try that a stopped run had claimed but not sent is
taken over by the next run; one it was sending never is.
"""
import errno
import json
import os
import shutil
import socket
import threading
import time
import urllib.error
import uuid
from contextlib import contextmanager
from typing import Dict, Iterator, List, Optional, Tuple

try:
    import fcntl   # one writer at a time across processes: the command line and the dashboard
except ImportError:  # Windows: the lock in this process alone
    fcntl = None  # type: ignore

from . import state
from .adapters import orders

FILE = "entry_tries.json"
LOCK = "entry_tries.lock"
#: Seconds between a failed try and the next: long enough not to hammer a venue in trouble.
WAITS = (60, 180, 480)
#: How late a retry may still go out, as a share of the signal's candle
#: (``execution.entry_retry_cutoff``). Later, the price has usually left the trade that was
#: backtested, so it is asked instead. 0 = never tried again on its own.
CUTOFF_SHARE = 0.1
#: How far price may have run the trade's way before a RETRY counts as chasing, in stop
#: distances. The first try keeps ``execution.max_favourable_drift``.
RETRY_MAX_CHASE = 0.25
#: Finished records are dropped this long after their signal expired.
KEEP_SECONDS = 2 * 86_400
#: The longest wait for the record's lock. The engine's own lock is held meanwhile, so this is
#: also the most that a stuck record can add to an exit or the kill switch.
LOCK_WAIT_S = 0.3
#: This run of the app. A pid alone is not enough: in a container every run has the same one.
RUN = f"{os.getpid()}-{uuid.uuid4().hex[:12]}"
#: The network is gone: a laptop that just woke up, a dropped Wi-Fi.
NO_NETWORK = (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)
_MUTEX = threading.Lock()


# ------------------------------------------------------------------ the rule

def passing(e: Optional[BaseException]) -> bool:
    """Whether the fault behind ``e`` passes on its own, in terms every venue shares: a rate
    limit, a 5xx, a timeout, a connection that failed or was never made."""
    lost, seen = e is not None and orders.ambiguous(e), set()
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        said = getattr(e, "__dict__", {}).get("passing")
        if said is not None:   # the adapter knows its venue: its word goes before the general rule
            return bool(said)
        if isinstance(e, (ConnectionRefusedError, socket.gaierror)) or getattr(e, "errno", None) in NO_NETWORK \
                or (isinstance(e, urllib.error.HTTPError) and e.code == 429):
            return True
        reason = getattr(e, "reason", None) if isinstance(e, urllib.error.URLError) else None
        e = reason if isinstance(reason, BaseException) else (e.__cause__ or e.__context__)
    return lost


def classify(e: BaseException, nothing_sent: bool) -> str:
    """``retry``, ``ask`` or ``unsure`` for an entry that failed with ``e``. ``nothing_sent``:
    it failed before the order went out, or the adapter is certain (``adapters.not_placed``)."""
    if not nothing_sent:
        return "unsure"
    return "retry" if passing(e) else "ask"


def cutoff_share(cfg: Dict) -> float:
    try:
        v = float((cfg.get("execution") or {}).get("entry_retry_cutoff", CUTOFF_SHARE))
    except (TypeError, ValueError):
        return 0.0
    return min(max(v, 0.0), 1.0) if v == v else 0.0


def signal_time(sig: Dict) -> float:
    """When the signal was made: the close of its candle, halfway from its open to its expiry."""
    return (float(sig["bar_ts"]) / 1000.0 + float(sig["expires_at"])) / 2.0


def last_retry_at(sig: Dict, share: float) -> float:
    at = signal_time(sig)
    return at + share * (float(sig["expires_at"]) - at)


def age_text(sig: Dict, now: Optional[float] = None) -> str:
    mins = max(0, int(((now or time.time()) - signal_time(sig)) // 60))
    if mins >= 120:
        return f"{mins // 60} hours"
    return f"{mins} minute{'s' if mins != 1 else ''}"


def next_try(sig: Dict, tries: int, now: float, share: float) -> Optional[float]:
    """When to try again after ``tries`` failed tries. None: no tries left, or too late."""
    if not 1 <= tries <= len(WAITS):
        return None
    at = now + WAITS[tries - 1]
    return at if at <= last_retry_at(sig, share) else None


def of() -> int:
    """Tries in all: the first and the retries."""
    return 1 + len(WAITS)


# ------------------------------------------------------------------ the record

@contextmanager
def _locked() -> Iterator[None]:
    """The record's lock, in this process and across processes. Raises TimeoutError when it
    cannot be had in ``LOCK_WAIT_S``: the caller then sends nothing. Never nested."""
    busy = TimeoutError("the record of entry tries is in use")
    if not _MUTEX.acquire(timeout=LOCK_WAIT_S):
        raise busy
    try:
        fd = os.open(str(state.home() / LOCK), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            deadline = time.monotonic() + LOCK_WAIT_S
            while fcntl is not None:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > deadline:
                        raise busy from None
                    time.sleep(0.01)
            yield
        finally:
            os.close(fd)   # closing it lets the lock go
    finally:
        _MUTEX.release()


def _read() -> Optional[Dict]:
    """The file as it is, or None when it is damaged (a power cut can leave it empty)."""
    p = state.home() / FILE
    if not p.exists():
        return {"lost_at": None, "tries": {}}
    try:
        d = json.loads(p.read_text())
    except ValueError:
        return None
    ok = isinstance(d, dict) and isinstance(d.get("tries"), dict) \
        and all(isinstance(r, dict) for r in d["tries"].values())
    return d if ok else None


def _load() -> Dict:
    """The record, under its lock. A damaged one is copied aside and a new one started that
    remembers when: a signal from before that moment may have been tried, so ``begin`` answers
    "careful" for it. The new file replaces the damaged one in one step, and only once it is
    saved: until then every entry is refused, and nothing forgets the damage."""
    d = _read()
    if d is not None:
        return d
    now = time.time()
    aside = f"entry_tries.damaged-{int(now)}.json"
    shutil.copyfile(str(state.home() / FILE), str(state.home() / aside))
    d = {"lost_at": now, "tries": {}}
    state.write_json(FILE, d)
    from .trader import _journal   # late: trader imports this module
    _journal("entry_record_reset", moved_to=aside,
             message=f"The record of entry tries could not be read. It was kept as {aside} and a new one was "
                     f"started. An entry signal from before now is asked, not sent, in case it was tried already. "
                     f"A retry that was waiting is not sent.")
    return d


def _alive(pid) -> bool:
    if os.name == "nt":
        return True   # no harmless way to ask there, so another run's try is never taken over
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError, OverflowError):
        return False
    return True


def _stopped(rec: Dict) -> bool:
    """Whether the run of the app that holds ``rec`` has stopped."""
    return rec.get("run") != RUN and (rec.get("pid") == os.getpid() or not _alive(rec.get("pid")))


def record_id(sig: Dict, connection: str) -> str:
    """The timeframe is part of it: two versions of a strategy on other candles can share a
    signal id (strategy, market, candle start and action)."""
    return f"{sig['id']}:{sig.get('timeframe') or ''}@{connection}"


def begin(sig: Dict, connection: str, strategy_risk: Optional[Dict] = None) -> str:
    """Claim the first try of a signal. "go": claimed. "careful": claimed, but it may have been
    tried before (see ``_load``). "handled": it has a record, so it is not entered again.
    "busy": another run of the app is on it. "left": a run that stopped had claimed it and sent
    nothing; ``take_due`` continues it, with the tries and the size it had."""
    now, tid = time.time(), record_id(sig, connection)
    with _locked():
        d = _load()
        old = d["tries"].get(tid)
        if old is not None:
            if old.get("state") not in ("trying", "sending") or old.get("run") == RUN:
                return "handled"
            return "busy" if not _stopped(old) else "left" if old["state"] == "trying" else "handled"
        for k in [k for k, r in d["tries"].items()
                  if r.get("state") == "done" and float(r.get("expires_at") or 0) + KEEP_SECONDS < now]:
            d["tries"].pop(k)
        # whole seconds: a candle that closed in the second the damage was found was not tried yet
        careful = d.get("lost_at") is not None and int(signal_time(sig)) < int(d["lost_at"])
        d["tries"][tid] = {"id": tid, "state": "trying", "pid": os.getpid(), "run": RUN, "first_at": now,
                           "updated_at": now, "tries": 0, "careful": careful, "signal": sig,
                           "connection": connection, "strategy_risk": strategy_risk or {},
                           "expires_at": sig["expires_at"]}
        state.write_json(FILE, d)
    return "careful" if careful else "go"


def update(tid: str, only_if_trying: bool = False, **fields) -> bool:
    """Change a record; returns whether it was. With ``only_if_trying``, only while this run
    holds a try of it that was not sent."""
    with _locked():
        d = _load()
        rec = d["tries"].get(tid)
        if rec is None or (only_if_trying and not (rec.get("state") == "trying" and rec.get("run") == RUN)):
            return False
        rec.update(fields, pid=os.getpid(), run=RUN, updated_at=time.time())
        state.write_json(FILE, d)
        return True


def mark_sending(tid: str) -> None:
    """Just before the order goes out. From here a stopped app means it may have been sent.
    Raises, and then nothing may be sent, when this cannot be saved or the try is not ours."""
    if not update(tid, only_if_trying=True, state="sending"):
        raise RuntimeError("another run of the app took this try over")


def finish(tid: str, outcome: str, only_if_trying: bool = False) -> bool:
    """No more tries."""
    return update(tid, only_if_trying, state="done", outcome=outcome, next_at=None)


def get(tid: str) -> Optional[Dict]:
    with _locked():
        return _load()["tries"].get(tid)


def take_due(now: Optional[float] = None) -> Tuple[List[Dict], List[Dict]]:
    """(tries due now, each claimed for this run; tries a stopped run was SENDING, closed for
    good). Changed under the lock, so two callers never both get one."""
    now = time.time() if now is None else now
    due, cut = [], []
    if not (state.home() / FILE).exists():
        return due, cut
    with _locked():
        d = _load()
        for rec in d["tries"].values():
            if rec.get("state") == "trying" and _stopped(rec):
                rec.update(state="waiting", next_at=now, taken_over=True)
            if rec.get("state") == "waiting" and float(rec.get("next_at") or 0) <= now:
                rec.update(state="trying", pid=os.getpid(), run=RUN, updated_at=now)
                due.append(dict(rec))
            elif rec.get("state") == "sending" and _stopped(rec):
                rec.update(state="done", outcome="interrupted", updated_at=now)
                cut.append(dict(rec))
        if due or cut:
            state.write_json(FILE, d)
    return due, cut


def status(limit: int = 50) -> List[Dict]:
    """The newest records, for a status read. Takes no lock, changes nothing."""
    rows = []
    for r in ((_read() or {}).get("tries") or {}).values():
        sig = r.get("signal") or {}
        rows.append({"signal": sig.get("id"), "connection": r.get("connection"), "strategy": sig.get("strategy"),
                     "symbol": sig.get("symbol"), "timeframe": sig.get("timeframe"),
                     "action": sig.get("action"), "state": r.get("state"),
                     "outcome": r.get("outcome"), "tries": r.get("tries"), "of": of(), "next_at": r.get("next_at"),
                     "why": r.get("why"), "expires_at": r.get("expires_at"), "updated_at": r.get("updated_at")})
    return sorted(rows, key=lambda r: -(r["updated_at"] or 0))[:limit]
