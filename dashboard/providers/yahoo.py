"""Long-history daily candles from Yahoo's public chart JSON
(``https://query1.finance.yahoo.com/v8/finance/chart/<SYMBOL>``): US stocks, ETFs,
commodities and FX, going back years (AAPL to 1980).

This is a research and backtest source only. It serves daily history for backtests and
paper trading, so there is no ``forming`` candle and nothing here is wired into live
trading. Orders are never sent to Yahoo: it is data, not a venue. Prices are the split
adjusted open/high/low/close/volume Yahoo returns in its ``quote`` arrays.

Public, no key, no cookie and no captcha for the daily chart endpoint. Only ``1d`` is
served; any other timeframe is refused. History is downloaded once and cached on disk under
``state.home()/cache/yahoo-<SYM>-1d.csv``; a later call that finds the cache fresh (built
within a day) does not touch the network, and a stale cache is refreshed by fetching only
the tail since the newest cached candle. If a bar both hold has a different close (Yahoo
re-adjusted its history for a split), the cache is dropped and rebuilt from a full fetch,
so old and adjusted prices never mix. One request at a time, a polite User-Agent, and a
persisted 429 back-off reused from ``ratelimit`` so a block stops every symbol calling until
it recovers.

Symbols (``symbol`` -> Yahoo ticker):

* US stocks and ETFs: passed through unchanged and upper-cased, e.g. ``AAPL`` -> ``AAPL``,
  ``spy`` -> ``SPY``. A ``USD``/``USDT``/``USDC`` quote suffix is stripped (``AAPLUSD`` ->
  ``AAPL``) so a strategy written for a perp symbol still resolves.
* Commodities (continuous futures): friendly aliases map to Yahoo's ``=F`` tickers --
  ``GOLD``/``XAU`` -> ``GC=F``, ``SILVER``/``XAG`` -> ``SI=F``, ``OIL``/``WTI``/``CRUDE``/``WTIOIL`` ->
  ``CL=F``, ``BRENT``/``BRENTOIL`` -> ``BZ=F``, ``NATGAS``/``GAS`` -> ``NG=F``, ``COPPER`` -> ``HG=F``.
* FX: a six-letter pair maps to Yahoo's ``=X`` ticker, e.g. ``EURUSD`` -> ``EURUSD=X``,
  ``USDJPY`` -> ``USDJPY=X``.
* Indices and anything already in Yahoo's own notation: a symbol that starts with ``^`` or
  contains ``=`` is passed straight through, e.g. ``^GSPC``, ``GC=F``, ``EURUSD=X``.

Yahoo's data is for personal and research use under its terms of service; this provider
downloads on demand for the user's own backtests and never redistributes or bulk-mirrors it.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

from .. import ratelimit, reqbudget, state

VENUE = "yahoo"          # key under which a 429 back-off is recorded (persisted, fail-fast)
BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"
TIMEFRAME = "1d"
_DAY_MS = 86_400_000
CACHE_KEEP = 20_000      # most closed daily candles kept on disk per symbol (~55 years)
CACHE_TTL = 72_000.0     # seconds a cache file is treated as fresh (20h: once a day is plenty)
USER_AGENT = "opentradingagents/0.1 (+research; daily history)"

#: Friendly commodity aliases -> Yahoo continuous-future tickers.
_COMMODITIES = {
    "GOLD": "GC=F", "XAU": "GC=F", "XAUUSD": "GC=F",
    "SILVER": "SI=F", "XAG": "SI=F", "XAGUSD": "SI=F",
    "OIL": "CL=F", "WTI": "CL=F", "CRUDE": "CL=F", "WTIOIL": "CL=F",
    "BRENT": "BZ=F", "BRENTOIL": "BZ=F", "NATGAS": "NG=F", "GAS": "NG=F", "COPPER": "HG=F",
}
_FX_CODES = {"USD", "EUR", "JPY", "GBP", "AUD", "NZD", "CAD", "CHF", "CNY", "HKD",
             "SEK", "NOK", "MXN", "SGD", "ZAR"}
_DEFAULT_BACKOFF = (60.0, 120.0, 300.0)   # 60s -> 2m -> 5m while 429s keep coming, no header
_backoff_step = 0        # advances on each default back-off, reset to 0 on any success

#: Polite pacing: about one call every two seconds, with a burst of two. A pooled backtest
#: over a list of markets fetches them one after another, and this keeps that gentle. It
#: never drops a call, only delays one; the persisted 429 back-off stays the backstop.
RATE_PER_SEC = 0.5
RATE_BURST = 2.0
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)


def yahoo_symbol(symbol: str) -> str:
    """Map a strategy symbol to a Yahoo ticker. See the module docstring for the rules."""
    s = (symbol or "").strip()
    if not s:
        raise ValueError("yahoo: empty symbol")
    if s.startswith("^") or "=" in s:        # already Yahoo's own notation
        return s
    up = s.upper()
    if up in _COMMODITIES:
        return _COMMODITIES[up]
    # strip a crypto-style quote suffix a perp symbol may carry (AAPLUSD -> AAPL)
    for quote in ("USDT", "USDC", "USD"):
        if up.endswith(quote) and len(up) > len(quote):
            base = up[: -len(quote)]
            # a six-letter FX pair (EURUSD) is an FX ticker, not a stock with a USD suffix
            if quote == "USD" and len(up) == 6 and base in _FX_CODES:
                return up + "=X"
            up = base
            break
    # a bare six-letter pair of known currency codes is FX
    if len(up) == 6 and up[:3] in _FX_CODES and up[3:] in _FX_CODES:
        return up + "=X"
    return up


def _blocked_msg(until: float) -> str:
    return (f"Yahoo has rate-limited us until {ratelimit.until_text(until)}; "
            f"not calling it until then")


def _fetch(ysym: str, period1: int, period2: int) -> dict:
    """One GET against Yahoo's public chart API for a daily series.

    Honours any recorded back-off for the venue and fails fast before touching the network.
    On a 429 it records a block (from ``Retry-After`` if present, else a short escalating
    default) and raises the same clear message, so every symbol stops calling Yahoo until
    the limit recovers. The block lives on disk under ``state.home()`` so a restart honours
    it too. One request, one symbol at a time."""
    global _backoff_step
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(_blocked_msg(until))
    q = urllib.parse.urlencode({"period1": period1, "period2": period2, "interval": "1d"})
    url = BASE + urllib.parse.quote(ysym) + "?" + q
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    _bucket.acquire()       # wait for a token: pace calls so a long list cannot trip the limit
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read() or b"null")
        _backoff_step = 0        # a good call means the limit has recovered
        return data if isinstance(data, dict) else {}
    except urllib.error.HTTPError as e:
        body = e.read() or b""
        if e.code == 429:
            secs = ratelimit.retry_after_seconds(body, getattr(e, "headers", None))
            if not secs:
                secs = _DEFAULT_BACKOFF[min(_backoff_step, len(_DEFAULT_BACKOFF) - 1)]
                _backoff_step += 1
            raise ValueError(_blocked_msg(ratelimit.record(VENUE, secs))) from e
        raise ValueError(f"Yahoo failed ({e.code}): {body.decode(errors='replace')[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Yahoo failed: {e}") from e


def parse_chart(obj: dict) -> List[dict]:
    """Turn Yahoo's chart JSON into candles (oldest first). Rows with a null OHLC are
    dropped (Yahoo pads holidays/halts with nulls). Pure: no network, so tests feed it a
    small inline sample."""
    chart = (obj or {}).get("chart") or {}
    err = chart.get("error")
    if err:
        msg = err.get("description") or err.get("code") or err
        raise ValueError(f"Yahoo chart error: {msg}")
    results = chart.get("result") or []
    if not results:
        return []
    res = results[0]
    stamps = res.get("timestamp") or []
    quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    opens, highs = quote.get("open") or [], quote.get("high") or []
    lows, closes = quote.get("low") or [], quote.get("close") or []
    vols = quote.get("volume") or []
    out: List[dict] = []
    for i, ts in enumerate(stamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        if None in (o, h, l, c):
            continue
        v = vols[i] if i < len(vols) and vols[i] is not None else 0
        out.append({"ts": int(ts) * 1000, "open": float(o), "high": float(h),
                    "low": float(l), "close": float(c), "volume": float(v)})
    out.sort(key=lambda r: r["ts"])
    return out


def _period_for(bars: int) -> int:
    """Epoch seconds far enough back to cover ``bars`` trading days, with margin for
    weekends and holidays (about 5 trading days in 7, plus a cushion)."""
    calendar_days = int(bars * 7 / 5) + 15
    return max(0, int(time.time()) - calendar_days * 86_400)


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` daily candles for ``symbol``.

    Daily only. Downloads once and caches under ``state.home()/cache``; a cache built within
    ``CACHE_TTL`` and already long enough is returned without a network call, and an older
    cache is refreshed by fetching only the tail since its newest candle and merging. The
    forming (still-open) candle is not provided: this is history for backtests and paper."""
    if timeframe != TIMEFRAME:
        raise ValueError(f"Yahoo serves only {TIMEFRAME} candles, not {timeframe!r} "
                         f"(it is long daily history for backtests)")
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(_blocked_msg(until))
    ysym = yahoo_symbol(symbol)
    cache = _cache_path(symbol)
    have = _read_cache(cache)
    if have and len(have) >= bars and _cache_fresh(cache):
        return have[-bars:]
    if have:
        # stale cache: fetch only the tail since the newest candle and merge
        period1 = have[-1]["ts"] // 1000 - _DAY_MS // 1000
        fresh = parse_chart(_fetch(ysym, period1, int(time.time()) + 86_400))
        if not _agrees(have, fresh):
            have = []     # Yahoo re-adjusted its history (a split): rebuild from a full fetch
        else:
            merged = _merge(have, fresh)
            if len(merged) >= bars:
                _write_cache(cache, merged)
                return merged[-bars:]
    full = parse_chart(_fetch(ysym, _period_for(bars), int(time.time()) + 86_400))
    if not _agrees(have, full):
        have = []
    merged = _merge(have, full)
    _write_cache(cache, merged)
    return merged[-bars:]


# ------------------------------------------------------------------ disk cache (closed candles)

def _cache_path(symbol: str):
    ysym = yahoo_symbol(symbol)
    safe = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in ysym)
    return state.home() / "cache" / f"yahoo-{safe}-{TIMEFRAME}.csv"


def _cache_fresh(path) -> bool:
    try:
        return (time.time() - path.stat().st_mtime) < CACHE_TTL
    except OSError:
        return False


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


def _write_cache(path, candles_: List[dict]) -> None:
    """Keep only genuinely closed daily candles, bounded to the most recent ``CACHE_KEEP``."""
    now_ms = int(time.time() * 1000)
    closed = [c for c in candles_ if c["ts"] + _DAY_MS <= now_ms]
    if not closed:
        return
    from .. import data
    data.write_csv(path, closed[-CACHE_KEEP:])


#: How far a bar's close may move between the cache and a fresh fetch before the cache is
#: treated as priced on an older basis. A split moves every older bar by its ratio (at least
#: 20% for any real split); a late correction to one day's close is far smaller.
REBASE_TOLERANCE = 0.005


def _agrees(cached: List[dict], fresh: List[dict]) -> bool:
    """Whether the bars both lists hold have the same close. Yahoo adjusts its whole history
    for a split, so after one the cached bars sit on the old basis and the fresh ones on the
    new: merging them would put a fake crash (or jump) where the cache ends."""
    old = {c["ts"]: c["close"] for c in cached}
    for c in fresh:
        was = old.get(c["ts"])
        if was and abs(c["close"] - was) > REBASE_TOLERANCE * abs(was):
            return False
    return True


def _merge(a: List[dict], b: List[dict]) -> List[dict]:
    by_ts = {c["ts"]: c for c in a}
    by_ts.update({c["ts"]: c for c in b})
    return [by_ts[k] for k in sorted(by_ts)]
