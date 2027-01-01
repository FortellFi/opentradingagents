"""Candles from Phoenix (https://phoenix.trade): perps on Solana across crypto, US stocks,
ETFs, commodities and FX.

Public market data, no key. History starts at each market's listing (October 2025 for BTC),
a page holds at most 2500 candles, and there is no stream here, so the live engine polls.
Phoenix serves only candles that have closed, so the one still forming is put together
here from this period's closed 1m candles and the live mark price.
Candles are built from trades; positions mark against Phoenix's mark price, so a backtest
and a live fill will not agree exactly.
Before a market listed, Phoenix answers with placeholder candles (one flat price, no range,
zero volume); those are dropped from the front of what ``candles`` returns, so a backtest
never trades a price nobody could have traded at.

Symbols are Phoenix's own (``BTC``, ``AAPL``, ``EURUSD``, ``kPEPE``); ``BTCUSDT`` and
``BTCUSDC`` are accepted and mean ``BTC``.
"""
import contextlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from .. import ratelimit, reqbudget, state

VENUE = "phoenix"       # key under which a 429 back-off is recorded (persisted, fail-fast)
API = "https://perp-api.phoenix.trade"
URL = API + "/v1/candles/"
PAGE = 2500
INTERVALS = ("1m", "5m", "15m", "1h", "4h", "1d")
_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000,
       "1d": 86_400_000}
CACHE_KEEP = 5000       # most closed candles kept on disk per market+timeframe
#: Phoenix sends a standard ``Retry-After`` header on 429 (exposed via CORS); its JSON body
#: ("rate_limited") carries no wait, so without the header an escalating default is used.
RETRY_AFTER_FIELDS = ("retryAfterSeconds", "retryAfter")
_DEFAULT_BACKOFF = (60.0, 120.0, 300.0)   # 60s -> 2m -> 5m while 429s keep coming, no header
_backoff_step = 0        # advances on each default back-off, reset to 0 on any success


def _env_float(name: str, default: float) -> float:
    try:
        v = float(os.environ.get(name, ""))
        return v if v > 0 else default
    except (TypeError, ValueError):
        return default


#: A shared, in-process request budget every Phoenix call passes through, so a restart or a
#: backtest running next to the live poll cannot burst past the limit. The sustained rate is
#: well under the ~36 requests a minute at which the poll was being 429'd; normal demand sits
#: far below it, so the bucket only bites on a burst. Tunable by env for an operator who
#: knows their own quota.
RATE_PER_SEC = _env_float("OPENTRADINGAGENTS_PHOENIX_RATE_PER_SEC", 0.5)   # 30/min sustained
RATE_BURST = _env_float("OPENTRADINGAGENTS_PHOENIX_RATE_BURST", 5.0)       # short burst room
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)
_counter = reqbudget.RequestCounter()
_ctx = threading.local()   # this thread's reads: {"background"}
#: Tokens a background read (the screener) always leaves in the bucket, so a price read of the live
#: dashboard never waits behind it. The total rate and burst stay the same: only the order changes.
BACKGROUND_KEEP = 2.0


@contextlib.contextmanager
def background():
    """Reads made inside this block, on this thread, only use tokens the live reads leave over."""
    was = getattr(_ctx, "background", False)
    _ctx.background = True
    try:
        yield
    finally:
        _ctx.background = was

#: The forming candle for each (market, timeframe), built locally from successive mark prices
#: and reseeded from this period's closed 1m candles only when a new period starts (or on
#: first sight / restart). And one shared mark price per market, reused across every timeframe
#: and strategy on that market within a short window so a poll cycle makes one mark read per
#: market, not one per polled pair.
MARK_TTL = _env_float("OPENTRADINGAGENTS_PHOENIX_MARK_TTL", 5.0)
_forming: Dict[Tuple[str, str], dict] = {}
_mark_cache: Dict[str, Tuple[float, float]] = {}   # market -> (price, fetched_at monotonic)


def requests_per_minute() -> float:
    """How many HTTP requests this process has made to Phoenix in the last minute."""
    return _counter.per_minute()


def _reset_state() -> None:
    """Forget in-memory price/forming state and the request counter (used by tests)."""
    _forming.clear()
    _mark_cache.clear()
    _counter.reset()


def market(symbol: str) -> str:
    """BTCUSDT -> BTC. Only USDT/USDC are stripped: EURUSD is a Phoenix market of its own."""
    s = symbol.strip()
    for quote in ("USDT", "USDC"):
        if s.upper().endswith(quote) and len(s) > len(quote):
            return s[: -len(quote)]
    return s


def _blocked_msg(until: float) -> str:
    return (f"Phoenix has rate-limited us until {ratelimit.until_text(until)}; "
            f"not calling it until then")


def _fetch(url: str):
    """One GET against Phoenix's public API.

    Before touching the network it honours any back-off already recorded for the venue and
    fails fast. On a 429 it records a block (from the ``Retry-After`` header, else a short
    escalating default) and raises the same clear message, so every pair stops calling
    Phoenix until the limit recovers instead of each retrying every minute and holding the
    quota down. The block lives on disk under ``state.home()`` so a restart honours it too."""
    global _backoff_step
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(_blocked_msg(until))
    if getattr(_ctx, "background", False):   # a long read of many markets: the live reads go first
        while not _bucket.try_acquire(1, max_wait=60.0, keep=min(BACKGROUND_KEEP, RATE_BURST - 1)):
            until = ratelimit.blocked_until(VENUE)
            if until:
                raise ValueError(_blocked_msg(until))
    else:
        _bucket.acquire()   # wait for a token: pace calls so a burst cannot trip the limit
    _counter.record()
    req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read() or b"null")
        _backoff_step = 0       # a good call means the limit has recovered
        return data
    except urllib.error.HTTPError as e:
        body = e.read() or b""
        if e.code == 429:
            secs = ratelimit.retry_after_seconds(body, getattr(e, "headers", None), RETRY_AFTER_FIELDS)
            if not secs:
                secs = _DEFAULT_BACKOFF[min(_backoff_step, len(_DEFAULT_BACKOFF) - 1)]
                _backoff_step += 1
            raise ValueError(_blocked_msg(ratelimit.record(VENUE, secs))) from e
        raise ValueError(f"Phoenix failed ({e.code}): {body.decode()[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Phoenix failed: {e}") from e


def _get(symbol: str, params: Dict) -> List[dict]:
    res = _fetch(URL + urllib.parse.quote(market(symbol)) + "?" + urllib.parse.urlencode(params))
    if not isinstance(res, list):
        raise ValueError(f"Phoenix candles failed: {(res or {}).get('error') or res}")
    return [{"ts": int(c["time"]), "open": float(c["open"]), "high": float(c["high"]),
             "low": float(c["low"]), "close": float(c["close"]),
             "volume": float(c.get("volume") or 0.0)} for c in res]


#: Settled funding history (docs.phoenix.trade, "Get funding rate history"): every hour's applied
#: rate, in percent of USD notional, positive when longs pay. Phoenix settles hourly and each hour
#: pays ``size x index price x F / 8`` (docs.phoenix.trade, "Funding"); the history already holds
#: that hourly share, so a row is what one position paid at that hour. A range is at most a year
#: and a page at most 10000 rows, so this asks for 300 days (7200 hours) a page.
FUNDING_URL = API + "/v1/funding/"
FUNDING_LIMIT = 10_000
FUNDING_SPAN_MS = 300 * 86_400_000


def _stamp_ms(v) -> int:
    """A funding row's time: whole seconds as served (the docs say an ISO 8601 string, so that
    is read too)."""
    if isinstance(v, str) and not v.strip().lstrip("-").isdigit():
        from datetime import datetime
        return int(datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp() * 1000)
    n = int(v)
    return n * 1000 if n < 10 ** 11 else n


def funding_rows(res) -> List[Tuple[int, float]]:
    """A funding reply -> [(settled_ms, fraction of notional, longs pay)]. Split out so tests can
    feed it."""
    if not isinstance(res, dict) or not isinstance(res.get("rates"), list):
        raise ValueError(f"Phoenix funding failed: {str((res or {}).get('error') or res)[:200]}")
    return sorted((_stamp_ms(r["timestamp"]), float(r["fundingRatePercentage"]) / 100) for r in res["rates"])


def funding_settled(symbol: str, start_ms: int, end_ms: int, timeout: float = 30.0) -> List[Tuple[int, float]]:
    """Every hourly settlement of one Phoenix perp in ``[start_ms, end_ms]``, as paid, through the
    same paced and rate-limited ``_fetch`` the candles use."""
    out: Dict[int, float] = {}
    cur = start_ms
    while cur <= end_ms:
        upto = min(end_ms, cur + FUNDING_SPAN_MS)
        res = _fetch(FUNDING_URL + urllib.parse.quote(market(symbol)) + "/rates?" + urllib.parse.urlencode(
            {"startTime": cur, "endTime": upto, "limit": FUNDING_LIMIT}))
        out.update(funding_rows(res))
        cur = upto + 1
    return sorted(out.items())


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` candles. The forming one is dropped by ``data.load``'s
    closed-only filter.

    Closed candles are cached on disk per market+timeframe under ``state.home()/cache`` so a
    dashboard restart fetches only the handful of candles that closed while it was down, not
    the full history again for every pair at once. Anything uncertain -- no cache, a gap, too
    short, or a corrupt file -- falls back to the proven full backward page, which is
    authoritative."""
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(_blocked_msg(until))
    if timeframe not in INTERVALS:
        raise ValueError(f"Phoenix has no {timeframe} candles (it has {', '.join(INTERVALS)})")
    tf_ms = _MS[timeframe]
    cache = _cache_path(symbol, timeframe)
    have = _read_cache(cache)
    if have:
        newest = have[-1]["ts"]
        # The cache holds only closed candles, so the next one closes at newest + 2 periods.
        # Before then nothing newer exists: answer from disk with no request at all. Without
        # this, every paper track and every page view asked Phoenix for an empty forward page.
        if int(time.time() * 1000) < newest + 2 * tf_ms and len(have) >= bars:
            # The cache holds Phoenix's raw answer, placeholders and all, so this path filters
            # them too -- every return from candles() drops the pre-listing run.
            return _drop_prelisting(have[-bars:])
        recent = _page_forward(symbol, timeframe, newest)
        merged = _merge(have, recent)
        tail = merged[-bars:]
        contiguous = recent and recent[0]["ts"] <= newest + tf_ms and _contiguous(tail, tf_ms)
        if contiguous and len(merged) >= bars:
            _write_cache(cache, merged, tf_ms)
            return _drop_prelisting(tail)
    full = _page_back(symbol, timeframe, bars)
    merged = _merge(have, full)
    _write_cache(cache, merged, tf_ms)
    return _drop_prelisting(merged[-bars:])


def _placeholder(c: dict) -> bool:
    """A candle Phoenix fills in before a market listed: one flat price and no volume."""
    return not c["volume"] and c["open"] == c["high"] == c["low"] == c["close"]


def _drop_prelisting(seq: List[dict]) -> List[dict]:
    """Drop the leading run of placeholder candles, so the series starts at the listing.

    Only the leading run goes: a quiet candle later in the history is real and kept, so the
    series stays contiguous. The cache keeps Phoenix's raw answer, so how much is fetched
    and when does not change."""
    for i, c in enumerate(seq):
        if not _placeholder(c):
            return seq[i:]
    return []


def _page_back(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` closed candles, paging backwards to the listing."""
    out: List[dict] = []
    end: Optional[int] = None
    while len(out) < bars:
        params = {"timeframe": timeframe, "limit": min(PAGE, bars - len(out) + 1)}
        if end is not None:
            params["endTime"] = end
        page = [c for c in _get(symbol, params) if end is None or c["ts"] <= end]
        if not page:
            break
        out = page + out
        if len(page) < params["limit"]:
            break                                   # reached the listing
        end = page[0]["ts"] - 1
    return out[-bars:]


def _page_forward(symbol: str, timeframe: str, newest: int) -> List[dict]:
    """The candles that closed since ``newest`` (one page: an incremental restart is small)."""
    return [c for c in _get(symbol, {"timeframe": timeframe, "startTime": newest, "limit": PAGE})
            if c["ts"] >= newest]


# ------------------------------------------------------------------ disk cache (closed candles)

def _cache_path(symbol: str, timeframe: str):
    return state.home() / "cache" / f"phoenix-{state.safe_name(market(symbol))}-{timeframe}.csv"


def _read_cache(path) -> List[dict]:
    if not path.exists():
        return []
    try:
        from .. import data
        rows = data.read_csv(path)
    except (OSError, ValueError, KeyError, TypeError):
        return []  # corrupt cache: a full load rebuilds it
    rows.sort(key=lambda c: c["ts"])
    return rows


def _write_cache(path, candles_: List[dict], tf_ms: int) -> None:
    """Keep only genuinely closed candles, bounded to the most recent ``CACHE_KEEP``."""
    now_ms = int(time.time() * 1000)
    closed = [c for c in candles_ if c["ts"] + tf_ms <= now_ms]
    if not closed:
        return
    from .. import data
    data.write_csv(path, closed[-CACHE_KEEP:])


def _merge(a: List[dict], b: List[dict]) -> List[dict]:
    by_ts = {c["ts"]: c for c in a}
    by_ts.update({c["ts"]: c for c in b})
    return [by_ts[k] for k in sorted(by_ts)]


def _contiguous(seq: List[dict], tf_ms: int) -> bool:
    return all(seq[i]["ts"] - seq[i - 1]["ts"] == tf_ms for i in range(1, len(seq)))


def mark(symbol: str) -> float:
    """One mark-price read, straight from Phoenix (goes through the shared budget)."""
    res = _fetch(f"{API}/v1/market/{urllib.parse.quote(market(symbol))}/mark-price") or {}
    price = (res.get("markPrice") or {}).get("price")
    if price is None:
        raise ValueError(f"Phoenix mark price failed: {res.get('error') or res}")
    return float(price)


def _mark_shared(symbol: str) -> float:
    """The mark price for a market, reused for ``MARK_TTL`` seconds. A poll cycle touches
    every timeframe and strategy on a market back to back, so the first read serves them all
    and only one request goes out per market per cycle instead of one per polled pair."""
    m = market(symbol)
    now = time.monotonic()
    cached = _mark_cache.get(m)
    if cached and now - cached[1] < MARK_TTL:
        return cached[0]
    price = mark(symbol)
    _mark_cache[m] = (price, now)
    return price


def forming(symbol: str, timeframe: str) -> Optional[dict]:
    """The candle still being built, kept in memory per (market, timeframe).

    Phoenix serves only closed candles, so the forming one is built here. Its open, high and
    low are seeded from this period's closed 1m candles -- but that 1m fetch happens only when
    a new period starts, or the first time we see this pair, or after a restart. On every
    other poll the candle is advanced from the shared mark price alone (close = mark, high and
    low stretched to include it), so a running poll makes one mark read per market and no 1m
    fetch, roughly halving the calls a pair made before."""
    if timeframe not in _MS:
        return None
    m = market(symbol)
    now = int(time.time() * 1000)
    start = now - now % _MS[timeframe]
    price = _mark_shared(symbol)
    key = (m, timeframe)
    cur = _forming.get(key)
    if cur is None or cur["ts"] != start:
        # New period, first sight, or restart: seed open/high/low/volume from the closed 1m
        # candles so far this period (none yet right at a boundary -> seed from the mark).
        mins = [] if timeframe == "1m" else [
            c for c in _get(symbol, {"timeframe": "1m", "startTime": start}) if c["ts"] >= start]
        cur = {"ts": start, "open": mins[0]["open"] if mins else price,
               "high": max([c["high"] for c in mins] + [price]),
               "low": min([c["low"] for c in mins] + [price]),
               "close": price, "volume": sum(c["volume"] for c in mins)}
    else:
        # Same period, already seeded: advance from the mark price only, no network.
        cur = {**cur, "high": max(cur["high"], price), "low": min(cur["low"], price),
               "close": price}
    _forming[key] = cur
    return dict(cur)


# ------------------------------------------------------------------ order book (orderbook.py)
#
# GET /v1/view/orderbook/{symbol} (docs.phoenix.trade/api/exchange/get-orderbook): public, no
# key. ``bids`` and ``asks`` are [price, size] pairs, price in USD and size in base units (BTC,
# shares, ounces), every level Phoenix shows; ``slot`` is the Solana slot of the snapshot and the
# only time it carries (no clock time). Stock and commodity markets have trading hours: out of
# them Phoenix prices from its own oracle and caps fills to a band around the last outside price
# (docs: real-world-assets/mark-price-and-bounds), so the book is real but quotes around that
# price. Whether a market is in its hours comes from
# GET /v1/market/{symbol}/next-market-calendar-transition (``currentState`` open or afterHours
# and the time of the next change); a market with no hours (crypto) answers 404
# market_calendar_not_configured. That answer is kept until the next change (or a day for a
# market with no hours), so it costs about one request per market per open or close.

BOOK_URL = API + "/v1/view/orderbook/"
CALENDAR_URL = API + "/v1/market/"
BOOK_MAX_BYTES = 2_000_000          # a deep book is about 10 KB; anything this big is refused
SESSIONS_FILE = "book-sessions.json"
NO_HOURS_KEEP_MS = 86_400_000       # a market with no hours is asked again after a day
SESSION_RETRY_MS = 600_000          # a calendar that could not be read is asked again after 10 min
#: Staleness by slot. Solana makes a slot about every 0.4 s; the slowest normal pace is used to
#: work out the lowest slot a fresh book could have since an earlier read, so a fast chain only
#: makes a book look newer. A book more than STALE_AFTER_S behind that is stale. Earlier reads
#: older than SLOT_REF_KEEP_S are not used (the pace is not steady enough over longer).
SLOT_SECONDS_SLOW = 0.45
STALE_AFTER_S = 30.0
SLOT_REF_KEEP_S = 600.0
_slot_ref: Dict[str, float] = {}    # {"slot": newest slot seen, "at": time.time() it was seen}
_last_book: Dict[str, Tuple[int, float]] = {}   # market -> (slot, time.time()) of its last read
_sessions: Dict[str, dict] = {}
NAMES_URL = API + "/v1/view/exchange"
NAMES_FILE = "book-markets.json"
NAMES_KEEP_S = 86_400.0             # Phoenix's market names are asked again after a day
_names: Dict[str, object] = {}      # {"names": [...], "at": time.time()}
_NAME_OK = re.compile(r"[A-Za-z0-9._-]{1,32}")


#: The read just before an entry goes before candle reads for the next token, and while the book
#: check is on ENTRY_RESERVE tokens of the bucket are kept for it (candle reads get the rest of the
#: same burst). The total rate and burst are unchanged, so the venue never sees more than before.
#: So candle reads a decision needs are not starved, at most PRIORITY_PER_MIN reads a minute go
#: first; past that a book read waits in line like any other. A recorded back-off still stops all.
ENTRY_RESERVE = min(_env_float("OPENTRADINGAGENTS_PHOENIX_ENTRY_RESERVE", 2.0), RATE_BURST - 1)
PRIORITY_PER_MIN = int(_env_float("OPENTRADINGAGENTS_PHOENIX_PRIORITY_PER_MIN", 10.0))
_prio_counter = reqbudget.RequestCounter()
_ctx = threading.local()   # this thread's priority read: {"priority", "until"}


def set_entry_reserve(on: bool) -> None:
    """Keep ``ENTRY_RESERVE`` tokens for the pre-entry read while the book check is on; none when
    it is off, so candle reads are exactly what they were."""
    _bucket.reserve = ENTRY_RESERVE if on else 0.0


def _fetch_quick(url: str, timeout_s: float, keep_tokens: float = 0.0):
    """One GET with a short time limit, through the same back-off record, request budget and
    counter as ``_fetch``. It waits for a budget token at most ``timeout_s`` and leaves
    ``keep_tokens`` in the bucket (a background reader keeps room for trading). Returns
    (status, parsed JSON). A 429 records the same back-off ``_fetch`` records."""
    global _backoff_step
    from .. import orderbook
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise orderbook.RateLimited(_blocked_msg(until), until)
    prio = bool(getattr(_ctx, "priority", False)) and _prio_counter.per_minute() < PRIORITY_PER_MIN
    until = getattr(_ctx, "until", None)
    wait = max(0.0, until - time.monotonic()) if (prio or until) and until else timeout_s
    if not _bucket.try_acquire(1, max_wait=wait, keep=keep_tokens, priority=prio):
        raise orderbook.BudgetBusy("the shared Phoenix request budget is busy with trading reads right now")
    _counter.record()
    if prio:
        _prio_counter.record()
    req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            raw = r.read(BOOK_MAX_BYTES + 1)
        if len(raw) > BOOK_MAX_BYTES:
            raise ValueError("Phoenix sent more than 2 MB for one book, so it was not used")
        _backoff_step = 0
        return 200, json.loads(raw or b"null")
    except urllib.error.HTTPError as e:
        body = (e.read(4096) or b"")
        if e.code == 429:
            secs = ratelimit.retry_after_seconds(body, getattr(e, "headers", None), RETRY_AFTER_FIELDS)
            if not secs:
                secs = _DEFAULT_BACKOFF[min(_backoff_step, len(_DEFAULT_BACKOFF) - 1)]
                _backoff_step += 1
            until = ratelimit.record(VENUE, secs)
            raise orderbook.RateLimited(_blocked_msg(until) if until else "Phoenix rate-limited us", until) from e
        try:
            return e.code, json.loads(body or b"null")
        except ValueError:
            return e.code, None
    except (TimeoutError, OSError) as e:   # socket.timeout is an OSError on 3.9
        if "timed out" in str(e).lower() or isinstance(e, TimeoutError):
            raise ValueError(f"the Phoenix book read timed out after {timeout_s:g} s") from e
        raise ValueError(f"Phoenix could not be reached: {str(e)[:120]}") from e
    except json.JSONDecodeError as e:
        raise ValueError("Phoenix answered with something that is not JSON") from e


def _session_rows() -> Dict[str, dict]:
    if not _sessions:
        disk = state.read_json(SESSIONS_FILE, {})
        if isinstance(disk, dict):
            _sessions.update({k: v for k, v in disk.items() if isinstance(v, dict)})
    return _sessions


def _iso_ms(v) -> Optional[int]:
    if not isinstance(v, str):
        return None
    from datetime import datetime
    try:
        return int(datetime.fromisoformat(v.replace("Z", "+00:00")[:32]).timestamp() * 1000)
    except ValueError:
        return None


def session(symbol: str, timeout_s: float = 2.0, keep_tokens: float = 0.0) -> Tuple[Optional[str], Optional[int]]:
    """("open" | "closed" | "always" | None, ms of the next change) for one market, from the
    calendar answer kept until it can have changed. None when it is not known."""
    m = market(symbol)
    now = int(time.time() * 1000)
    rows = _session_rows()
    row = rows.get(m)
    if row and isinstance(row.get("until_ms"), int) and now < row["until_ms"]:
        return row.get("session"), row.get("change_ms")
    try:
        code, res = _fetch_quick(CALENDAR_URL + urllib.parse.quote(m) + "/next-market-calendar-transition",
                                 timeout_s, keep_tokens)
    except ValueError:
        rows[m] = {"session": None, "change_ms": None, "until_ms": now + SESSION_RETRY_MS}
        return None, None
    if code == 404 and isinstance(res, dict) and res.get("error") == "market_calendar_not_configured":
        rows[m] = {"session": "always", "change_ms": None, "until_ms": now + NO_HOURS_KEEP_MS}
    elif code == 200 and isinstance(res, dict) and res.get("currentState") in ("open", "afterHours"):
        change = _iso_ms(res.get("utcNextTransition"))
        until = change if change and change > now else now + SESSION_RETRY_MS
        rows[m] = {"session": "open" if res["currentState"] == "open" else "closed",
                   "change_ms": change, "until_ms": min(until, now + NO_HOURS_KEEP_MS)}
    else:
        rows[m] = {"session": None, "change_ms": None, "until_ms": now + SESSION_RETRY_MS}
    try:
        state.write_json(SESSIONS_FILE, rows)
    except OSError:
        pass
    return rows[m].get("session"), rows[m].get("change_ms")


def _stale(m: str, slot: int, now: float) -> Optional[str]:
    """Why a book with this slot looks stale, or None. Uses earlier reads in this process only."""
    ref = _slot_ref
    if ref and now - ref["at"] <= SLOT_REF_KEEP_S:
        lowest = ref["slot"] + (now - ref["at"]) / SLOT_SECONDS_SLOW
        behind = (lowest - slot) * SLOT_SECONDS_SLOW
        if behind > STALE_AFTER_S:
            return f"the book is from about {behind:.0f} s before the newest Solana slot seen"
    last = _last_book.get(m)
    if last and slot == last[0] and now - last[1] > STALE_AFTER_S:
        return f"the book has not changed slot in {now - last[1]:.0f} s"
    return None


def market_names(timeout_s: float = 2.0, keep_tokens: float = 0.0) -> Optional[List[str]]:
    """Phoenix's own market names, kept a day (one request), or None when they cannot be read."""
    now = time.time()
    if not _names:
        disk = state.read_json(NAMES_FILE, {})
        if isinstance(disk, dict) and isinstance(disk.get("names"), list):
            _names.update(disk)
    if isinstance(_names.get("names"), list) and now - float(_names.get("at") or 0) < NAMES_KEEP_S:
        return list(_names["names"])
    try:
        code, res = _fetch_quick(NAMES_URL, timeout_s, keep_tokens)
    except ValueError:
        return None
    rows = res.get("markets") if code == 200 and isinstance(res, dict) else None
    if not isinstance(rows, list):
        return None
    names = sorted({str(m["symbol"]) for m in rows if isinstance(m, dict) and isinstance(m.get("symbol"), str)
                    and _NAME_OK.fullmatch(m["symbol"])})
    _names.clear()
    _names.update({"names": names, "at": now})
    try:
        state.write_json(NAMES_FILE, dict(_names))
    except OSError:
        pass
    return names


def _one_book(m: str, timeout_s: float, keep_tokens: float):
    code, res = _fetch_quick(BOOK_URL + urllib.parse.quote(m), timeout_s, keep_tokens)
    if code == 200 and isinstance(res, dict):
        return res
    return None


def book(symbol: str, timeout_s: float = 2.0, keep_tokens: float = 0.0, priority: bool = False,
         budget_wait_s: Optional[float] = None) -> Dict:
    """``priority``: the read just before an entry (see ``ENTRY_RESERVE``); it may wait up to
    ``budget_wait_s`` in all for budget tokens, and each request still has ``timeout_s``."""
    if not priority and budget_wait_s is None:
        return _book(symbol, timeout_s, keep_tokens)
    _ctx.priority = priority
    _ctx.until = time.monotonic() + (budget_wait_s if budget_wait_s is not None else timeout_s)
    try:
        return _book(symbol, timeout_s, keep_tokens)
    finally:
        _ctx.priority = False
        _ctx.until = None


def _book(symbol: str, timeout_s: float = 2.0, keep_tokens: float = 0.0) -> Dict:
    """The raw book for ``orderbook.read``: bids, asks, the slot as ``seq``, the session and
    whether it looks stale. One request, plus the calendar when its kept answer has run out.

    ``symbol`` is used exactly as given (the adapter already named the market its order goes to);
    the answer must be for that very market. A name Phoenix spells in another case (KPEPE for
    kPEPE) is matched through Phoenix's market list only when exactly one market matches;
    anything else has no book here, so another market is never checked."""
    m = str(symbol or "")
    if not _NAME_OK.fullmatch(m):
        raise ValueError(f"{m[:40]!r} is not a Phoenix market name, so there is no book to check")
    started = time.monotonic()
    res = _one_book(m, timeout_s, keep_tokens)
    if res is None or res.get("symbol") != m:
        names = market_names(max(0.3, timeout_s - (time.monotonic() - started)), keep_tokens)
        if names is None:
            raise ValueError(f"Phoenix showed no book named exactly {m}, and its market list could not be "
                             f"read to find its own spelling")
        same = [n for n in names if n.upper() == m.upper()]
        if len(same) != 1:
            raise ValueError(f"Phoenix has no market that is surely {m} ({len(same)} match), so there is "
                             f"no book to check")
        m = same[0]
        res = res if (res is not None and res.get("symbol") == m) else _one_book(
            m, max(0.3, timeout_s - (time.monotonic() - started)), keep_tokens)
        if res is None or res.get("symbol") != m:
            raise ValueError(f"Phoenix did not answer with the book of {m}, so there is no book to check")
    slot = res.get("slot")
    slot = slot if isinstance(slot, int) and not isinstance(slot, bool) and slot >= 0 else None
    now = time.time()
    stale = _stale(m, slot, now) if slot is not None else None
    if slot is not None and not stale:
        if not _slot_ref or slot > _slot_ref.get("slot", -1):
            _slot_ref.update({"slot": slot, "at": now})
        if m not in _last_book or _last_book[m][0] != slot:
            _last_book[m] = (slot, now)
    left = max(0.3, timeout_s - (time.monotonic() - started))
    sess, change = session(m, left, keep_tokens)
    return {"bids": res.get("bids"), "asks": res.get("asks"), "seq": slot, "session": sess,
            "session_until_ms": change, "stale": bool(stale), "stale_why": stale, "market": m}


def _register_book() -> None:
    from .. import orderbook
    orderbook.register(VENUE, book, market, reserve=set_entry_reserve)


_register_book()


# ------------------------------------------------------------------ market hours (sessions.py)
#
# Phoenix's own hours for its stock and ETF markets, its ``us_equities_extended`` calendar (GET
# /v1/market/{symbol}/market-calendar, read 2026-12-27; docs: real-world-assets/index-price):
# prices come from outside from 20:00 ET the evening before a trading day to 20:00 ET on the day,
# or to an early close at 13:00; otherwise (weekends, holidays, the evening before a holiday)
# Phoenix prices from its own book. tests/test_sessions.py checks the rule against every date that
# calendar lists. Its commodity markets follow another calendar and have none here.

STOCK_HOURS = ("20:00", "20:00")
#: Every market with that calendar in GET /v1/view/exchange/markets on 2026-12-27.
STOCKS = frozenset(
    "AAPL AMAT AMD AMZN ANT ARM ASML AVGO BABA BAC CBRS COIN CRCL CRDO CRM CRWD CRWV CSCO DELL EWY "
    "GOOGL HOOD IBM INTC IREN JPM KLAC KORU KRE LLY META MRNA MRVL MSFT MSTR MU NBIS NET NFLX NVDA "
    "ORCL PANW PLTR QCOM QQQ SHAZ SKHY SNDK SNOW SOXL SPCX SPY TLT TSLA TSM TXN".split())
STOCKS_URL = API + "/v1/view/exchange/markets"
STOCKS_FILE = "phoenix-stock-markets.json"   # markets listed since, as Phoenix answered


def _listed_since() -> dict:
    got = state.read_json(STOCKS_FILE, {})
    return got if isinstance(got, dict) and isinstance(got.get("names"), list) else {"names": [], "at": 0}


def calendar(symbol: str) -> Optional[dict]:
    """The hours of the real market behind one Phoenix market, or None (crypto, commodities, FX)."""
    from .. import sessions
    m = market(symbol)
    if m.upper() in STOCKS or m in _listed_since()["names"]:
        return sessions.us_stocks(STOCK_HOURS)
    return None


def learn_stocks(symbol: str) -> None:
    """Ask Phoenix which markets are stocks, for a market it may have listed since ``STOCKS`` was
    written: one request, at most once a day, only from a command a person ran. A failure changes
    nothing: the market then has no hours, as before."""
    from .. import markets as kinds
    if calendar(symbol) or kinds.asset_class(symbol) not in ("us_equity", "etf", "unknown"):
        return
    if time.time() - float(_listed_since().get("at") or 0) < 86_400:
        return
    try:
        rows = _fetch(STOCKS_URL)
        names = sorted({str(r["symbol"]) for r in rows
                        if ((r.get("metadata") or {}).get("calendar") or {}).get("id") == "us_equities_extended"
                        and _NAME_OK.fullmatch(str(r["symbol"]))})
        state.write_json(STOCKS_FILE, {"names": names, "at": time.time()})
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        pass
