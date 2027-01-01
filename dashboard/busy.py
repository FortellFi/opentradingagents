"""The engine first: what keeps a page from ever holding up the trading loops on a slow computer.

Seen on an overloaded computer: page requests came faster than they were answered, and each of a dozen
threads worked out the whole state on its own. The loops that check the open positions waited behind them
for 16 minutes. So:

* a heavy answer is worked out once at a time. Whoever asks meanwhile gets the next one, begun after they
  asked, so nobody is ever given an answer from before their question (``Shared``);
* the loops never work out the page's state themselves: one thread does, and tells every page (``Pusher``);
* only so many page requests work at once. One more is told "busy" at once and the page asks again by
  itself; the kill switch, approvals and stops are never counted and never wait (``Gate``);
* a position check that is late is said out loud (``position_check``).

No trading rule is here, and nothing here is asked before an order."""
import contextlib
import functools
import http.server
import itertools
import json
import select
import socket
import threading
import time
import traceback
import urllib.parse
from typing import Any, Callable, Dict, Iterator, Optional, Tuple

from . import plain_words


class Busy(Exception):
    """This request was not worked on: too much is going on."""


class Late(Busy):
    """The answer was not ready within the time this caller waits."""


class Gone(Exception):
    """The browser that asked has hung up: nothing is worked out for it."""


SAYS = "This computer is busy. The page asks again by itself in a few seconds"
NOT_DONE = "This computer is busy, so nothing was changed. Try again in a few seconds"
RETRY_AFTER = 3            # seconds: when the page asks again

IN_FLIGHT = 24             # page requests in progress at once, those that only wait included
WORKING = 6                # of these, working at the same time
SLOW = 3                   # of these, on an answer that may take many seconds (``SLOW_GETS``)
CHANGES = 8                # changes sent from the page at once, those in ``FIRST`` not counted
WAIT_FOR_A_PLACE = 5.0     # seconds to wait for one of those places before "busy"
STATE_WAIT = 8.0           # seconds a page waits for a new state; then it gets the last one, with its age
LONGEST_WAIT = 120.0       # seconds to wait for any other shared answer

#: Heavy answers, the same for every page that asks: worked out once for all who wait.
SHARED_GETS = frozenset({
    "/api/stages", "/api/runs", "/api/deployments", "/api/desk/scorecards", "/api/paper", "/api/paper/detail",
    "/api/live-check", "/api/streak", "/api/whatif", "/api/strategy", "/api/news-checks", "/api/log-check",
    "/api/weights", "/api/accounts", "/api/sceptic", "/api/sceptic/detail", "/api/test-plan"})
#: May take many seconds (they replay candles or ask a venue): they never fill every place.
SLOW_GETS = frozenset({
    "/api/paper", "/api/paper/detail", "/api/live-check", "/api/streak", "/api/whatif", "/api/news-checks",
    "/api/sceptic/detail", "/api/connections/setup"})
#: The state is shared in its own way, and a picture cannot ask again: they need no place.
NO_PLACE = frozenset({"/api/state", "/api/library/image"})
#: What stops something (trading, a link, Auto ideas), and the answer to a waiting trade: never counted, never told "busy".
FIRST = frozenset({
    "/api/kill", "/api/stop-entries", "/api/stop", "/api/discard", "/api/deactivate", "/api/trade-settings",
    "/api/approvals/decide", "/api/remote/lower", "/api/remote/end-sessions", "/api/auto-ideas/on",
    "/api/auto-ideas/pause", "/api/auto-ideas/first-run"})


# ------------------------------------------------------------------ one calculation for all who ask

class _Slot:
    def __init__(self):
        self.building, self.waiting, self.began = False, 0, 0   # ``began``: when the result here was begun
        self.value, self.error = None, None
        self.good = None        # (begun, the time then, value): the last one that worked, for ``last``


class Shared:
    """One calculation at a time per key, for everyone who asks for it."""

    def __init__(self):
        self._cond = threading.Condition()
        self._count = itertools.count(1)    # an order of events, not a clock: two are never equal
        self._slots: Dict[Any, _Slot] = {}

    def mark(self) -> int:
        with self._cond:
            return next(self._count)

    def get(self, key: Any, build: Callable[[], Any], wait: Optional[float] = None, keep: bool = False,
            aside: bool = False, gone: Optional[Callable[[], bool]] = None) -> Any:
        """What ``build()`` gives, begun after this call: never a result from before it. While one is
        being worked out the others wait, then one of them does the next for all. An error of it goes to
        everyone who waited. ``wait``: raises ``Late`` after so many seconds. ``aside``: worked out on a
        thread of its own, so ``wait`` holds for the first who asks too. ``keep``: remembered for ``last``."""
        end = None if wait is None else time.monotonic() + wait
        with self._cond:
            asked = next(self._count)
            s = self._slots.setdefault(key, _Slot())
            s.waiting += 1
            try:
                while True:
                    if s.began > asked:
                        if s.error is not None:
                            raise s.error
                        return s.value
                    if gone is not None and gone():
                        raise Gone()
                    if not s.building:
                        s.building, began = True, next(self._count)
                        if not aside:
                            break
                        threading.Thread(target=self._quietly, args=(key, s, began, build, keep),
                                         daemon=True, name="page-answer").start()
                    left = 1.0 if end is None else min(1.0, end - time.monotonic())
                    if left <= 0:
                        raise Late()
                    self._cond.wait(left)
            finally:
                s.waiting -= 1
                self._tidy(key, s)
        return self._build(key, s, began, build, keep)

    def _build(self, key: Any, s: _Slot, began: int, build: Callable[[], Any], keep: bool) -> Any:
        value, error, at = None, None, time.time()
        try:
            value = build()
            return value
        except BaseException as e:
            error = e
            raise
        finally:
            with self._cond:
                s.building, s.began, s.value, s.error = False, began, value, error
                if keep and error is None:
                    s.good = (began, at, value)
                self._tidy(key, s)
                self._cond.notify_all()

    def _quietly(self, *a: Any) -> None:
        with contextlib.suppress(BaseException):   # those who wait are told
            self._build(*a)

    def _tidy(self, key: Any, s: _Slot) -> None:
        """A large answer is let go as soon as the last one who waited has it."""
        if not s.waiting and not s.building:
            s.value, s.error = None, None
            if s.good is None and self._slots.get(key) is s:
                del self._slots[key]

    def last(self, key: Any, after: int = 0) -> Optional[tuple]:
        """(value, how many seconds old) of the last one kept, when it was begun after ``after``."""
        with self._cond:
            s = self._slots.get(key)
            if s is None or s.good is None or s.good[0] <= after:
                return None
            return s.good[2], max(0.0, time.time() - s.good[1])


class State(dict):
    """The page's state. Its text is made once per kind of reader, whoever sends it."""

    def text(self, kind: Any = True, of: Optional[Callable[[], Any]] = None,
             write: Optional[Callable[[Any], str]] = None) -> str:
        texts = self.__dict__.setdefault("_texts", {})
        if kind not in texts:   # twice at the same moment only costs time: both are the same
            what = of() if of else self
            texts[kind] = write(what) if write else json.dumps(plain_words.payload(what), default=str)
        return texts[kind]


class Pusher:
    """Works out the state and tells every open page, on a thread of its own. However many ask
    meanwhile, one more round is done for all of them."""

    def __init__(self, work: Callable[[], None]):
        self._work, self._cond, self._asked, self._done = work, threading.Condition(), 0, 0
        threading.Thread(target=self._run, daemon=True, name="state-pusher").start()

    def ask(self, wait: float = 0.0) -> None:
        """Ask for a round. ``wait``: come back once it was sent, or after so many seconds at the latest."""
        with self._cond:
            self._asked += 1
            mine = self._asked
            self._cond.notify_all()
            if wait:
                self._cond.wait_for(lambda: self._done >= mine, wait)

    def _run(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._asked > self._done)
                upto = self._asked
            try:
                self._work()
            except Exception:  # noqa: BLE001 - the next round is a new try
                traceback.print_exc()
            with self._cond:
                self._done = upto
                self._cond.notify_all()


# ------------------------------------------------------------------ how many requests work at once

class Gate:
    def __init__(self):
        self.shared = Shared()
        self._lock, self._in = threading.Lock(), 0
        self._working, self._slow = threading.BoundedSemaphore(WORKING), threading.BoundedSemaphore(SLOW)
        self._changes = threading.BoundedSemaphore(CHANGES)

    @contextlib.contextmanager
    def inside(self) -> Iterator[None]:
        with self._lock:
            if self._in >= IN_FLIGHT:
                raise Busy()
            self._in += 1
        try:
            yield
        finally:
            with self._lock:
                self._in -= 1

    @contextlib.contextmanager
    def _slot(self, *places: Any) -> Iterator[None]:
        got = []
        try:
            for p in places:
                if not p.acquire(timeout=WAIT_FOR_A_PLACE):
                    raise Busy()
                got.append(p)
            yield
        finally:
            for p in got:
                p.release()

    def working(self, path: str) -> Any:
        return self._slot(*([self._slow] if path in SLOW_GETS else []), self._working)

    def changing(self) -> Any:
        return self._slot(self._changes)


class ThreadingHTTPServer(http.server.ThreadingHTTPServer):
    """Room for the connections of a busy moment, so a Stop is never refused at the door."""
    daemon_threads = True
    request_queue_size = 128


_gates_lock = threading.Lock()


def gate(live: Any) -> Gate:
    """The one gate of this dashboard: its own page and the remote link go through the same."""
    with _gates_lock:
        g = getattr(live, "_gate", None)
        if not isinstance(g, Gate):
            g = live._gate = Gate()
        return g


def hung_up(handler: Any) -> bool:
    """Whether the browser behind this request has closed the connection."""
    sock = getattr(handler, "connection", None)
    try:
        if sock is None or not select.select([sock], [], [], 0)[0]:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except (BlockingIOError, InterruptedError):
        return False
    except (OSError, ValueError):   # closed under us; a TLS or stand-in socket that cannot peek
        return isinstance(sock, socket.socket)


def told(words: str = SAYS) -> Dict:
    return {"error": words, "busy": True, "retry_after_s": RETRY_AFTER}


def _route(handler: Any) -> Tuple[str, str]:
    """(path, query) as ``do_GET`` and ``do_POST`` read them: with the same parser, so ``/api/events;x`` or
    ``/api/kill#x`` is the same route here as there. What it cannot read is no route: the router says so."""
    try:
        u = urllib.parse.urlparse(handler.path)
    except ValueError:
        return "", ""
    return u.path, u.query


def reads(do_get: Callable) -> Callable:
    """Around ``do_GET``: heavy answers are shared, and only so many requests work at once. A request that
    may not be answered at all is left to ``do_GET``, which refuses it."""
    @functools.wraps(do_get)
    def run(self):
        path, query = _route(self)
        if not path.startswith("/api/") or path == "/api/events" or not self._host_ok():
            return do_get(self)
        g = gate(self.live)

        def answer():
            kept = self._kept = []
            try:
                with g.working(path):
                    do_get(self)
            finally:
                self._kept = None
            return kept[0]

        self._in_gate = True      # an endless answer is refused meanwhile (``_Handler._events``)
        try:
            with g.inside():
                if path in NO_PLACE:     # the state is shared in its own way (``Live.state_for_page``)
                    return do_get(self)
                if path in SHARED_GETS:
                    code, body = g.shared.get((type(self), path, query), answer, wait=LONGEST_WAIT,
                                              gone=lambda: hung_up(self))
                    return self._text(code, body)
                with g.working(path):
                    return do_get(self)
        except Gone:
            self.close_connection = True
        except Busy:
            self._json(503, told())
        finally:
            self._in_gate = False
    return run


def changes(do_post: Callable) -> Callable:
    """Around ``do_POST``: what is in ``FIRST`` goes straight through, the rest has places of its own.
    Afterwards no state from before the change is shown any more, not even marked as old."""
    @functools.wraps(do_post)
    def run(self):
        path, g = _route(self)[0], gate(self.live)
        try:
            if path in FIRST:
                return do_post(self)
            with g.changing():
                return do_post(self)
        except Busy:
            self.close_connection = True
            with contextlib.suppress(Exception):   # read what was sent, else the answer can be lost
                self._body_bytes()
            self._json(503, told(NOT_DONE))
        finally:
            self.live._acted = g.shared.mark()
    return run


# ------------------------------------------------------------------ is the position check on time

LATE_ROUNDS = 3


def _how_long(s: float) -> str:
    return f"{int(s)} s" if s < 120 else f"{int(s // 60)} min"


def position_check(checks: Dict[str, Dict], positions: Dict[str, Dict], round_done: Optional[float] = None,
                   every: float = 15.0) -> Dict:
    """Whether the open positions are checked at the venues on time: late is three times the pace. ``checks``
    and ``positions`` are the trader's. ``round_done``: when the loop of this program last finished a round
    (``time.monotonic``, which stands still while the computer sleeps); it alone decides here, so a start or a
    wake-up is not called late before the first round had its time. None from another program, which only sees
    the checks on file: there a venue with an open position counts, by its own pace."""
    now, held = time.time(), {p.get("connection") for p in positions.values()}
    old = {}
    for n, c in (checks or {}).items():   # a venue that did not answer was still asked: that is its own notice
        tried = max(c.get("checked_at") or 0, c.get("failed_at") or 0)
        if n in held and tried and now - tried > LATE_ROUNDS * max(float(c.get("every") or every), every):
            old[n] = now - tried
    since = time.monotonic() - round_done if round_done is not None else 0.0
    late = bool(checks) and since > LATE_ROUNDS * every if round_done is not None else bool(old)
    out = {"late": late, "connections": sorted(old) if late else [], "late_s": None, "says": None,
           "last_at": min((c["checked_at"] for c in (checks or {}).values() if c.get("checked_at")), default=None)}
    if late:
        ago = max([since, *old.values()])
        where = f" on {', '.join(sorted(old))}" if old else ""
        out.update(late_s=int(ago), says=(
            f"The position check is late: positions{where} were last checked {_how_long(ago)} ago. Stops placed at "
            f"the exchange still work. " + ("This computer may be overloaded." if round_done is not None else
                                           "The dashboard may be stopped, or this computer overloaded.")))
    return out
