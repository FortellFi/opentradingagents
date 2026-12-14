"""Candles from Pacifica (https://pacifica.fi): perpetual futures on Solana, order book.

Public market data, no key: the REST API serves klines and prices without a signature.
A page holds at most 4000 candles and there is no public candle stream here, so the live
engine polls. Pacifica serves the candle still forming as well, so ``data.load``'s
closed-only filter drops it and ``forming`` rebuilds the current period from its own 1m
candles plus the live mark price.

Symbols are Pacifica's own base names (``BTC``, ``ETH``, ``SOL``, ``PUMP``); ``BTCUSDT`` and
``BTCUSDC`` are accepted and mean ``BTC``. Names are CASE SENSITIVE on Pacifica.

Rate limits: Pacifica counts "credits" per IP over a rolling 60s window (an unidentified IP
gets 100). A 429 is written to the shared back-off (keyed ``pacifica``, the same record the
adapter honours) so one blocked IP stops every Pacifica call until the window resets. The
live price of every pair comes from a single ``/info/prices`` read, so a dashboard watching
many pairs makes one call, not one per pair.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

from .. import ratelimit

VENUE = "pacifica"        # shared with the adapter for back-off
API = "https://api.pacifica.fi"
KLINE_URL = API + "/api/v1/kline"
PRICES_URL = API + "/api/v1/info/prices"
PAGE = 4000               # Pacifica's most candles per request
#: Fixed-length intervals Pacifica serves (``1M`` is left out: a month is not a fixed span).
INTERVALS = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "8h", "12h", "1d", "1w")
_MS = {"1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
       "1h": 3_600_000, "2h": 7_200_000, "4h": 14_400_000, "8h": 28_800_000,
       "12h": 43_200_000, "1d": 86_400_000, "1w": 604_800_000}
#: Pacifica's 429 body is not documented to carry a retry-after, so a block defaults to a
#: full window when no ``Retry-After`` header says otherwise.
DEFAULT_COOLDOWN = 60.0


def market(symbol: str) -> str:
    """BTCUSDT -> BTC. Only USDT/USDC/USD are stripped; the case of the base name is kept
    (``kPEPE`` stays ``kPEPE``)."""
    s = symbol.strip()
    for quote in ("USDT", "USDC", "USD"):
        if s.upper().endswith(quote) and len(s) > len(quote):
            return s[: -len(quote)]
    return s


def _blocked_msg(until: float) -> str:
    return (f"Pacifica has rate-limited this IP until {ratelimit.until_text(until)}; "
            f"not calling it until then")


def _fetch(url: str):
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(_blocked_msg(until))
    req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read() or b""
        if e.code == 429:
            secs = ratelimit.retry_after_seconds(raw, getattr(e, "headers", None)) or DEFAULT_COOLDOWN
            until = ratelimit.record(VENUE, secs)
            raise ValueError(_blocked_msg(until)) from e
        raise ValueError(f"Pacifica failed ({e.code}): {raw.decode(errors='replace')[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Pacifica failed: {e}") from e


def _rows(res) -> List[dict]:
    if not isinstance(res, dict) or not res.get("success"):
        raise ValueError(f"Pacifica candles failed: {(res or {}).get('error') or res}")
    data = res.get("data") or []
    out = []
    for c in data:
        try:
            out.append({"ts": int(c["t"]), "open": float(c["o"]), "high": float(c["h"]),
                        "low": float(c["l"]), "close": float(c["c"]),
                        "volume": float(c.get("v") or 0.0)})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _get(symbol: str, interval: str, start_ms: int, end_ms: int) -> List[dict]:
    params = {"symbol": market(symbol), "interval": interval,
              "start_time": int(start_ms), "end_time": int(end_ms), "limit": PAGE}
    return _rows(_fetch(KLINE_URL + "?" + urllib.parse.urlencode(params)))


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` candles, paging backwards by time windows. A short page is
    only treated as the start of the market's history when it comes back EMPTY, so gaps in a
    thin market (Pacifica can skip quiet minutes) do not cut the history short."""
    if timeframe not in INTERVALS:
        raise ValueError(f"Pacifica has no {timeframe} candles (it has {', '.join(INTERVALS)})")
    tf = _MS[timeframe]
    out: List[dict] = []
    end = int(time.time() * 1000)
    while len(out) < bars:
        start = end - PAGE * tf
        page = [c for c in _get(symbol, timeframe, start, end) if c["ts"] <= end]
        if not page:
            break                                    # reached the listing (or no data this far back)
        page = [c for c in page if not out or c["ts"] < out[0]["ts"]]
        if page:
            out = page + out
        end = start - 1
    return out[-bars:]


def _prices() -> Dict[str, dict]:
    res = _fetch(PRICES_URL)
    if not isinstance(res, dict) or not res.get("success"):
        raise ValueError(f"Pacifica prices failed: {(res or {}).get('error') or res}")
    return {r["symbol"]: r for r in (res.get("data") or []) if r.get("symbol")}


def mark(symbol: str) -> float:
    r = _prices().get(market(symbol))
    px = (r or {}).get("mark")
    if px is None:
        raise ValueError(f"Pacifica has no mark price for {market(symbol)}")
    return float(px)


def forming(symbol: str, timeframe: str) -> Optional[dict]:
    """The candle still being built: this period's own 1m candles with the live mark price
    as the latest price, so the live view does not wait for the period to close."""
    if timeframe not in _MS:
        return None
    now = int(time.time() * 1000)
    start = now - now % _MS[timeframe]
    price = mark(symbol)
    mins = [] if timeframe == "1m" else [c for c in _get(symbol, "1m", start, now) if c["ts"] >= start]
    return {"ts": start, "open": mins[0]["open"] if mins else price,
            "high": max([c["high"] for c in mins] + [price]),
            "low": min([c["low"] for c in mins] + [price]),
            "close": price, "volume": sum(c["volume"] for c in mins)}
