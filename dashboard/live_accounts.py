"""A cached, rate-limited reader of each connection's LIVE account.

The dashboard's account value used to be guessed on the page from the balance recorded at
connect time plus the profit and loss in the journal plus the open position. That guess
drifts: it misses fees, funding, and anything closed outside the app, and it never shows the
venue's own drawdown room (``BaseAdapter.loss_room``), which until now was read only at order
time inside the risk gate and never shown.

This reader asks each connection's adapter for its real numbers -- the balance, the venue's
own loss room, and the account summary where the adapter has one -- and caches them. Reads are
deliberately slow and gentle: at most one burst of reads per connection per ``interval``
seconds (60 by default, never more often), because some venues rate-limit hard. A read that
fails is cached as an error with its read time, so it is shown as "could not read" and is NOT
retried until the interval is up. Nothing here ever places an order or touches keys.
"""
import threading
import time
from typing import Callable, Dict, List, Optional

from . import certs, secrets

#: The account_summary fields that are safe to put on the page: money and timing, never a key
#: or an account identifier. account_id, account numbers and the like are deliberately absent.
_SUMMARY_PUBLIC = (
    "equity_usd", "capital_usd", "loss_room_usd", "max_notional_usd", "days_left",
    "profit_target_usd", "to_target_usd", "drawdown_mode", "pass_rules", "active",
    "currency", "label",
)


def _num(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _msg(e: Exception, name: str) -> str:
    """A venue's error in its own words, with this connection's keys taken out: some venues repeat
    the key they refused, and this text is shown on the page."""
    try:
        hide = [str(v) for v in (secrets.load(name) or {}).values()]
    except Exception:  # noqa: BLE001 - an unreadable store has nothing to hide
        hide = []
    return secrets.redact(certs.say(e, key=True), hide) or e.__class__.__name__


def _public_summary(summary) -> Optional[Dict]:
    if not isinstance(summary, dict):
        return None
    return {k: summary[k] for k in _SUMMARY_PUBLIC if k in summary}


class LiveAccountReader:
    """Reads and caches the live account for each connection, one burst per interval.

    ``trader`` only needs ``connections()`` and ``adapter(name)``. ``now`` is injectable so
    tests can drive the clock without sleeping.
    """

    def __init__(self, trader, interval: float = 60.0, now: Callable[[], float] = time.time):
        self._trader = trader
        self.interval = float(interval)
        self._now = now
        self._cache: Dict[str, Dict] = {}
        self._lock = threading.Lock()

    # -- reads ---------------------------------------------------------------
    def refresh_due(self, names: Optional[List[str]] = None) -> None:
        """Read every connection whose cached entry is at least ``interval`` old (or missing).
        A fresh entry -- success OR error -- is left alone, so a failing venue is never hit in
        a tight loop. One call reads each due connection once."""
        if names is None:
            try:
                names = list(self._trader.connections().keys())
            except Exception:  # noqa: BLE001 - never let a bad store stop the loop
                names = []
        now = self._now()
        with self._lock:
            live = set(self._cache)
        for gone in live - set(names):   # a removed connection should not linger on the page
            with self._lock:
                self._cache.pop(gone, None)
        for name in names:
            with self._lock:
                entry = self._cache.get(name)
            if entry is not None and (now - entry.get("as_of", 0)) < self.interval:
                continue
            self._read_one(name, now)

    def _read_one(self, name: str, now: float) -> None:
        entry: Dict = {"as_of": int(now), "balance": None, "loss_room": None,
                       "summary": None, "journey": None, "error": None}
        try:
            ad = self._trader.adapter(name)
        except Exception as e:  # noqa: BLE001 - keys missing, build failed: show it, do not retry
            entry["error"] = _msg(e, name)
            self._store(name, entry)
            return
        # One burst: the account summary first (a venue that has one answers balance and loss
        # room in the same call), then only what the summary did not already give.
        summary = None
        try:
            summary = ad.account_summary("")
        except Exception:  # noqa: BLE001 - optional; fall back to the plain balance below
            summary = None
        if isinstance(summary, dict):
            entry["summary"] = _public_summary(summary)
            entry["balance"] = _num(summary.get("equity_usd"))
            entry["loss_room"] = _num(summary.get("loss_room_usd"))
        if entry["balance"] is None:
            try:
                entry["balance"] = _num(ad.balance(""))
            except Exception as e:  # noqa: BLE001 - this is the "could not read" case
                entry["error"] = _msg(e, name)
        if entry["loss_room"] is None and not isinstance(summary, dict):
            try:
                entry["loss_room"] = _num(ad.loss_room())
            except Exception:  # noqa: BLE001 - loss room is optional; its absence is not an error
                pass
        # The optional post-Live journey, read in the same gentle burst and saved, so `next` and
        # a page load never call the venue for it. A bad or raising adapter hides only the extra
        # steps (sanitize_journey validates and caps; an exception leaves journey None).
        try:
            from . import adapters
            entry["journey"] = adapters.sanitize_journey(ad.journey())
        except Exception:  # noqa: BLE001 - the journey is optional; a failure never breaks the read
            entry["journey"] = None
        self._store(name, entry)
        # Which account the venue shows, from the read just made (accounts.py). Only after a
        # good read: an error is never taken as a new account.
        watch = getattr(self._trader, "observe_account", None)
        if watch is not None and entry["error"] is None and entry["balance"] is not None:
            try:
                watch(name, ad, entry["balance"])
            except Exception:  # noqa: BLE001 - the account card must never fail over this
                pass

    def _store(self, name: str, entry: Dict) -> None:
        with self._lock:
            self._cache[name] = entry

    # -- out -----------------------------------------------------------------
    def public_snapshot(self) -> Dict[str, Dict]:
        """Per connection: live balance, venue loss room, the read time, any error, and the
        safe account-summary fields. Never a key or an account identifier."""
        with self._lock:
            return {name: dict(entry) for name, entry in self._cache.items()}
