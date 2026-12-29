"""A small, venue-neutral request budget: a token bucket and a rolling request counter.

A data provider that polls a public API shares one :class:`TokenBucket` across every call
it makes, so a burst (a restart that re-adds many pairs, a backtest running alongside the
live poll) waits for a token instead of firing all at once and tripping the venue's rate
limit. The bucket caps the sustained rate at ``rate_per_sec`` with room for a short burst of
``capacity`` calls; it never drops a call, it only delays one until a token is free. The
persisted 429 back-off in :mod:`ratelimit` stays the backstop for when the venue says no
anyway.

:class:`RequestCounter` keeps the timestamps of the last minute of calls so the dashboard
can show how many requests a provider is making, which is what told us the poll was the
problem in the first place.

Both take an injectable clock (and the bucket an injectable sleep) so a test can prove the
budget holds without waiting in real time.
"""
import threading
import time
from collections import deque
from typing import Callable, Deque, Optional


class TokenBucket:
    """Classic token bucket. ``acquire`` blocks until a token is available, so callers are
    paced to ``rate_per_sec`` on average with bursts of up to ``capacity``."""

    def __init__(self, rate_per_sec: float, capacity: float,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        if rate_per_sec <= 0 or capacity <= 0:
            raise ValueError("rate_per_sec and capacity must be positive")
        self.rate = float(rate_per_sec)
        self.capacity = float(capacity)
        self._tokens = float(capacity)
        self._clock = clock
        self._sleep = sleep
        self._updated = clock()
        self._lock = threading.Lock()
        #: Tokens only a priority taker may use (``try_acquire(priority=True)``); 0 = none. While a
        #: priority taker waits, ``acquire`` takes nothing, so it gets the next token. With no
        #: reserve and no priority taker, ``acquire`` behaves exactly as it always did. The total
        #: rate and burst never change: priority only decides who gets a token, never adds one.
        self.reserve = 0.0
        self._prio_waiting = 0

    def _refill(self, now: float) -> None:
        self._tokens = min(self.capacity, self._tokens + (now - self._updated) * self.rate)
        self._updated = now

    def acquire(self, n: float = 1.0) -> None:
        """Wait until ``n`` tokens are available, then take them."""
        while True:
            with self._lock:
                now = self._clock()
                self._refill(now)
                held = min(max(self.reserve, 0.0), self.capacity - n)
                if self._tokens >= n + held and not self._prio_waiting:
                    self._tokens -= n
                    return
                # short of tokens: the same wait as always; else only a priority taker is ahead
                wait = (n + held - self._tokens) / self.rate if self._tokens < n + held else 0.001
            self._sleep(wait)      # released the lock first: other threads keep refilling

    def try_acquire(self, n: float = 1.0, max_wait: float = 0.0, keep: float = 0.0,
                    priority: bool = False) -> bool:
        """Take ``n`` tokens if they come within ``max_wait`` seconds while leaving at least
        ``keep`` tokens in the bucket; else take nothing and return False. A short read with a
        time limit (an order book look before an entry) waits a little and never longer; a
        background reader passes ``keep`` so it only spends what trading reads would not need.
        ``priority`` may use the reserve and goes before every ``acquire`` that waits.
        ``acquire`` is unchanged."""
        need = float(n) + (0.0 if priority else max(float(keep), 0.0, min(self.reserve, self.capacity - n)))
        if need > self.capacity:
            return False
        deadline = self._clock() + max(float(max_wait), 0.0)
        waiting = False
        try:
            while True:
                with self._lock:
                    now = self._clock()
                    self._refill(now)
                    if self._tokens >= need and (priority or not self._prio_waiting):
                        self._tokens -= n
                        return True
                    wait = max((need - self._tokens) / self.rate, 0.001)
                    if now + wait > deadline:
                        return False
                    if priority and not waiting:
                        self._prio_waiting += 1
                        waiting = True
                self._sleep(wait)
        finally:
            if waiting:
                with self._lock:
                    self._prio_waiting -= 1

    def tokens(self) -> float:
        with self._lock:
            self._refill(self._clock())
            return self._tokens


class RequestCounter:
    """How many calls happened in the last ``window`` seconds, as a per-minute rate."""

    def __init__(self, window: float = 60.0, clock: Callable[[], float] = time.time):
        self._window = float(window)
        self._clock = clock
        self._events: Deque[float] = deque()
        self._lock = threading.Lock()

    def _trim(self, now: float) -> None:
        cutoff = now - self._window
        while self._events and self._events[0] < cutoff:
            self._events.popleft()

    def record(self) -> None:
        with self._lock:
            now = self._clock()
            self._events.append(now)
            self._trim(now)

    def per_minute(self, now: Optional[float] = None) -> float:
        with self._lock:
            now = self._clock() if now is None else now
            self._trim(now)
            return len(self._events) * (60.0 / self._window)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
