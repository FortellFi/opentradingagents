"""Order books, venue-neutral: one read of the bids and asks resting on a market, and the plain
numbers taken from it (spread, the average price an order of a given size would pay walking the
book, how many dollars rest within a few basis points of the middle).

A price source may offer a book: it registers a reader here under its source name
(``register``). An adapter whose orders fill against that book names the source in
``BOOK_SOURCE`` and maps a symbol to the source's market with ``book_market``. Nothing here names
a venue: a source or adapter without a book simply has none, and every caller says "no order book
for this venue" and changes nothing.

What a reader returns is untrusted data from the network. ``normalize`` is the one door: every
price and size must be a finite number above zero, at most ``MAX_LEVELS`` levels a side are kept,
bids are sorted high to low and asks low to high, and a crossed book (best bid at or over the best
ask) or a book with both sides empty is refused as unreadable. One empty side is kept: the book is
then too thin for an order on that side, which is a fact, not a read error.

A reader also says, when it can, whether the market is in its trading hours (``session``: "open",
"closed" or "always" for a market with no hours) and whether the book looks stale (``stale`` with
``stale_why``). A stale book is never used for a decision.
"""
import math
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

#: Most levels kept per side from one read. A real book this deep is far from the middle anyway.
MAX_LEVELS = 1000
#: The depth bands every snapshot reports, in basis points from the middle price.
BANDS_BPS = (10, 25, 50, 100, 200)
SESSIONS = ("open", "closed", "always")


class BookUnreadable(ValueError):
    """The book could not be read or could not be trusted. The message is one plain clause."""


class BudgetBusy(BookUnreadable):
    """The source's shared request budget had no room in time: nothing was sent."""


class RateLimited(BookUnreadable):
    """The venue asked us to wait; ``until`` is the epoch second the back-off ends (or None)."""

    def __init__(self, message: str, until: Optional[float] = None):
        super().__init__(message)
        self.until = until


# ---------------------------------------------------------------- registry

#: source name -> reader(market, timeout_s, keep_tokens) -> raw dict for ``normalize``
_READERS: Dict[str, Callable[..., Dict]] = {}
_MARKETS: Dict[str, Callable[[str], str]] = {}   # source name -> symbol to the source's market name
_RESERVES: Dict[str, Callable[[bool], None]] = {}   # source name -> keep budget room for entry reads
_LOCK = threading.Lock()


def register(source: str, reader: Callable[..., Dict], market: Optional[Callable[[str], str]] = None,
             reserve: Optional[Callable[[bool], None]] = None) -> None:
    """Called by a price source module at import: this source can show its order book. ``reserve``
    keeps a little of the source's request budget for the read before an entry while it is on."""
    with _LOCK:
        _READERS[str(source)] = reader
        if market is not None:
            _MARKETS[str(source)] = market
        if reserve is not None:
            _RESERVES[str(source)] = reserve


def set_entry_reserve(on: bool) -> None:
    """Keep (or stop keeping) budget room for entry reads on every source that offers it."""
    _load_sources()
    with _LOCK:
        hooks = list(_RESERVES.values())
    for fn in hooks:
        try:
            fn(bool(on))
        except Exception:  # noqa: BLE001 - room for a read is a help, never a failure
            pass


def market_of(source: str, symbol: str) -> str:
    """The source's own market name for ``symbol`` (BTCUSDT may be BTC there)."""
    _load_sources()
    with _LOCK:
        fn = _MARKETS.get(source)
    return fn(symbol) if fn else str(symbol)


def _load_sources() -> None:
    """Price source modules register themselves when they are imported; ``data`` imports all of
    the built-in ones. Late, so this module never imports a provider at its own import."""
    try:
        from . import data  # noqa: F401
    except Exception:  # noqa: BLE001 - a missing optional source leaves the others
        pass


def sources() -> List[str]:
    _load_sources()
    with _LOCK:
        return sorted(_READERS)


def has_book(source: Optional[str]) -> bool:
    if not source:
        return False
    _load_sources()
    with _LOCK:
        return str(source) in _READERS


def for_adapter(ad, symbol: str) -> Optional[Tuple[str, str]]:
    """(source, market) of the book ``ad``'s orders for ``symbol`` fill against, or None when the
    adapter names no book. Never a network call."""
    src = getattr(ad, "BOOK_SOURCE", None)
    if not src or not has_book(src):
        return None
    try:
        market = ad.book_market(symbol)
    except Exception:  # noqa: BLE001 - a symbol the adapter cannot map has no book here
        return None
    return (str(src), str(market)) if market else None


def for_adapter_class(cls, symbol: str) -> Optional[Tuple[str, str]]:
    """The same from the adapter class alone (no keys needed): the recorder's market list."""
    src = getattr(cls, "BOOK_SOURCE", None)
    if not src or not has_book(src):
        return None
    try:
        market = cls.book_market(symbol)
    except Exception:  # noqa: BLE001
        return None
    return (str(src), str(market)) if market else None


def read(source: str, market: str, timeout_s: float = 2.0, keep_tokens: float = 0.0,
         priority: bool = False, budget_wait_s: Optional[float] = None) -> Dict:
    """One read through the source's own paced reader, normalized. Raises BookUnreadable with a
    plain reason on any failure (time out, rate limit, bad data). Never holds a lock while it
    reads. ``priority`` (the read just before an entry) goes before other reads of the source for
    the next budget token and may wait up to ``budget_wait_s`` for one."""
    _load_sources()
    with _LOCK:
        reader = _READERS.get(source)
    if reader is None:
        raise BookUnreadable(f"there is no order book for {source}")
    started = time.monotonic()
    try:
        extra = {"priority": True, "budget_wait_s": budget_wait_s} if priority else {}
        raw = reader(market, timeout_s=timeout_s, keep_tokens=keep_tokens, **extra)
    except BookUnreadable:
        raise
    except Exception as e:  # noqa: BLE001 - every failure is one plain reason, never a crash
        text = str(e)[:200] or type(e).__name__
        if "timed out" in text.lower() or isinstance(e, TimeoutError):
            raise BookUnreadable(f"the book read timed out after {timeout_s:g} s") from e
        raise BookUnreadable(text) from e
    book = normalize(raw.get("bids"), raw.get("asks"))
    named = raw.get("market") if isinstance(raw.get("market"), str) else None
    book.update({"source": source, "market": named or market, "asked_as": market,
                 "read_ms": int(time.time() * 1000),
                 "took_s": round(time.monotonic() - started, 3),
                 "seq": raw.get("seq") if isinstance(raw.get("seq"), int) else None,
                 "session": raw.get("session") if raw.get("session") in SESSIONS else None,
                 "session_until_ms": raw.get("session_until_ms") if isinstance(raw.get("session_until_ms"), int) else None,
                 "stale": bool(raw.get("stale")),
                 "stale_why": str(raw.get("stale_why"))[:200] if raw.get("stale_why") else None})
    return book


# ---------------------------------------------------------------- untrusted data in

def _levels(side, name: str) -> List[Tuple[float, float]]:
    if side is None:
        return []
    if not isinstance(side, (list, tuple)):
        raise BookUnreadable(f"the {name} side of the book is not a list")
    out: List[Tuple[float, float]] = []
    for lv in list(side)[: MAX_LEVELS * 4]:   # read a bounded slice, keep the best after sorting
        if not isinstance(lv, (list, tuple)) or len(lv) < 2:
            continue
        try:
            px, q = float(lv[0]), float(lv[1])
        except (TypeError, ValueError):
            continue
        if math.isfinite(px) and math.isfinite(q) and px > 0 and q > 0:
            out.append((px, q))
    return out


def normalize(bids, asks) -> Dict:
    """Clean levels, best first, at most ``MAX_LEVELS`` a side. Raises BookUnreadable for a
    crossed book and for a book with nothing on either side."""
    b = sorted(_levels(bids, "bid"), key=lambda x: -x[0])[:MAX_LEVELS]
    a = sorted(_levels(asks, "ask"), key=lambda x: x[0])[:MAX_LEVELS]
    if not b and not a:
        raise BookUnreadable("the book is empty on both sides")
    if b and a and b[0][0] >= a[0][0]:
        raise BookUnreadable(f"the book is crossed (best bid {b[0][0]:g} at or above best ask {a[0][0]:g})")
    return {"bids": b, "asks": a}


# ---------------------------------------------------------------- numbers from a book

def mid(book: Dict) -> Optional[float]:
    b, a = book.get("bids") or [], book.get("asks") or []
    if b and a:
        return (b[0][0] + a[0][0]) / 2
    return None


def spread_bps(book: Dict) -> Optional[float]:
    m = mid(book)
    if not m:
        return None
    return (book["asks"][0][0] - book["bids"][0][0]) / m * 1e4


def depth_usd(book: Dict, side: str, band_bps: float, ref: Optional[float] = None) -> float:
    """Dollars resting on ``side`` ("bids" or "asks") within ``band_bps`` of the middle."""
    m = ref if ref else mid(book)
    if not m:
        return 0.0
    if side == "asks":
        edge = m * (1 + band_bps / 1e4)
        return sum(px * q for px, q in book.get("asks") or [] if px <= edge)
    edge = m * (1 - band_bps / 1e4)
    return sum(px * q for px, q in book.get("bids") or [] if px >= edge)


def bands(book: Dict) -> Dict[str, float]:
    """Depth in dollars each side within each of ``BANDS_BPS``: {"bid_10": .., "ask_10": .., ...}."""
    out: Dict[str, float] = {}
    m = mid(book)
    for bp in BANDS_BPS:
        out[f"bid_{bp}"] = round(depth_usd(book, "bids", bp, m), 2)
        out[f"ask_{bp}"] = round(depth_usd(book, "asks", bp, m), 2)
    return out


def walk(book: Dict, side: str, qty: float) -> Dict:
    """What a market order for ``qty`` (base units) on ``side`` ("long" buys the asks, "short"
    sells into the bids) would fill at, level by level. ``short_qty`` is what the book could not
    hold."""
    levels = book.get("asks" if side == "long" else "bids") or []
    left, cost, used, worst = float(qty), 0.0, 0, None
    for px, q in levels:
        if left <= 1e-15:
            break
        take = min(left, q)
        cost += take * px
        left -= take
        used += 1
        worst = px
    filled = float(qty) - max(left, 0.0)
    return {"avg_price": (cost / filled) if filled > 0 else None, "filled_qty": filled,
            "short_qty": max(left, 0.0) if left > 1e-12 else 0.0, "levels": used, "worst_price": worst}


def measure(book: Dict, side: str, qty: float, band_bps: float = 50.0) -> Dict:
    """The numbers the entry check and the CLI show for one order: middle, spread, the average
    fill and its cost against the middle (positive = worse for you), in dollars and bps, and the
    dollars resting within ``band_bps`` on the side the order takes."""
    m = mid(book)
    ref = m
    if ref is None:   # one side empty: measure against the side that is there
        lv = (book.get("asks") or book.get("bids") or [(None, None)])[0][0]
        ref = lv
    w = walk(book, side, qty)
    d = 1 if side == "long" else -1
    notional = float(qty) * ref if ref else 0.0
    cost = None
    if w["avg_price"] is not None and ref:
        cost = (w["avg_price"] - ref) * d * w["filled_qty"]
    take = "asks" if side == "long" else "bids"
    return {"mid": m, "spread_bps": spread_bps(book), "notional_usd": round(notional, 4),
            "avg_price": w["avg_price"], "worst_price": w["worst_price"], "levels_used": w["levels"],
            "short_qty": w["short_qty"], "short_usd": round(w["short_qty"] * ref, 2) if ref else None,
            "cost_usd": None if cost is None else round(cost, 6),
            "cost_bps": None if (cost is None or not notional) else round(cost / notional * 1e4, 3),
            "band_bps": band_bps, "depth_usd": round(depth_usd(book, take, band_bps, m), 2) if m else 0.0,
            "side_usd": round(sum(px * q for px, q in book.get(take) or []), 2)}


def summary(book: Dict) -> Dict:
    """Best bid and ask, middle, spread and the depth bands: what a snapshot keeps."""
    b, a = book.get("bids") or [], book.get("asks") or []
    return {"bid": b[0][0] if b else None, "ask": a[0][0] if a else None, "mid": mid(book),
            "spread_bps": None if spread_bps(book) is None else round(spread_bps(book), 3),
            **bands(book), "levels_bid": len(b), "levels_ask": len(a)}
