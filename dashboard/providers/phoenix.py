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
import json
import os
import re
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
    _bucket.acquire()       # wait for a token: pace calls so a burst cannot trip the limit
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
    return state.home() / "cache" / f"phoenix-{market(symbol)}-{timeframe}.csv"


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
_NAME_OK = re.compile(r"[A-Za-z0-9._-]{1,32}")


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
