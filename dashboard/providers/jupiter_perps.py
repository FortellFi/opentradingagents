"""Candles for Jupiter Perps markets (https://jup.ag/perps), read from Jupiter's own public
chart data on Solana.

Jupiter prices its SOL, ETH and BTC perps against an oracle (Edge by Chaos Labs, with Chainlink
and Pyth as backups). Jupiter has no public OHLC endpoint for the oracle itself, but its app
draws its charts from a public, keyless price-history service, and that is what this provider
reads. The price is the token's USD price on Solana, which tracks the perp mark closely but is
not the exact oracle mark, so a backtest and a live fill will not agree to the last cent.

Public data, no API key. There is no stream here, so the live engine polls.

Symbols: ``SOL``/``SOLUSDT``/``SOLUSDC`` all mean SOL; likewise ETH and BTC. Each maps to the
token's Solana mint, which is what the chart service is keyed by.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

URL = "https://datapi.jup.ag/v2/charts/"

#: opentradingagents symbol -> (Solana mint). Only the three JLP-pool perp markets are charted
#: here; the beta (orderbook) markets are not covered by this provider.
MINTS = {
    "SOL": "So11111111111111111111111111111111111111112",
    "ETH": "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs",
    "BTC": "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh",
}

#: opentradingagents timeframe -> Jupiter interval name and its length in milliseconds.
INTERVAL = {"1m": "1_MINUTE", "5m": "5_MINUTE", "15m": "15_MINUTE", "30m": "30_MINUTE",
            "1h": "1_HOUR", "4h": "4_HOUR", "1d": "1_DAY"}
_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000,
       "4h": 14_400_000, "1d": 86_400_000}
PAGE = 5000   # the most candles the chart service returns in one page


def market(symbol: str) -> str:
    """SOLUSDT -> SOL. Only the USDT/USDC quote suffix is stripped."""
    s = (symbol or "").strip().upper()
    for quote in ("USDT", "USDC"):
        if s.endswith(quote) and len(s) > len(quote):
            s = s[: -len(quote)]
            break
    return s


def _mint(symbol: str) -> str:
    name = market(symbol)
    if name not in MINTS:
        raise ValueError(f"Jupiter Perps charts cover {', '.join(MINTS)} only, not {name}")
    return MINTS[name]


def _fetch(mint: str, interval: str, candles: int, to_ms: int) -> List[dict]:
    params = {"interval": interval, "candles": candles, "type": "price", "to": to_ms}
    url = URL + urllib.parse.quote(mint) + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raise ValueError(f"Jupiter charts failed ({e.code}): {(e.read() or b'').decode()[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Jupiter charts failed: {e}") from e
    rows = (res or {}).get("candles")
    if not isinstance(rows, list):
        raise ValueError(f"Jupiter charts failed: {(res or {}).get('message') or res}")
    out = []
    for c in rows:
        out.append({"ts": int(c["time"]) * 1000,                 # the service sends seconds
                    "open": float(c["open"]), "high": float(c["high"]),
                    "low": float(c["low"]), "close": float(c["close"]),
                    "volume": float(c.get("volume") or 0.0)})
    return out


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` candles, paging backwards by end time."""
    if timeframe not in INTERVAL:
        raise ValueError(f"Jupiter has no {timeframe} candles (it has {', '.join(INTERVAL)})")
    mint, iv, step = _mint(symbol), INTERVAL[timeframe], _MS[timeframe]
    out: List[dict] = []
    to_ms = int(time.time() * 1000)
    while len(out) < bars:
        page = _fetch(mint, iv, min(PAGE, bars - len(out) + 1), to_ms)
        page = [c for c in page if not out or c["ts"] < out[0]["ts"]]
        if not page:
            break
        out = page + out
        to_ms = out[0]["ts"] - step        # one step before the earliest we have
        if len(page) < PAGE:
            break                          # reached the start of history
    return out[-bars:]


def mark(symbol: str) -> float:
    """The latest charted price, used to build the still-forming candle."""
    page = _fetch(_mint(symbol), "1_MINUTE", 1, int(time.time() * 1000))
    if not page:
        raise ValueError(f"Jupiter has no recent price for {market(symbol)}")
    return page[-1]["close"]


def forming(symbol: str, timeframe: str) -> Optional[dict]:
    """The candle still being built: this period's closed 1m candles plus the live price."""
    if timeframe not in _MS:
        return None
    now = int(time.time() * 1000)
    start = now - now % _MS[timeframe]
    mins = [c for c in _fetch(_mint(symbol), "1_MINUTE", max(1, _MS[timeframe] // 60_000),
                              now) if c["ts"] >= start]
    price = mins[-1]["close"] if mins else mark(symbol)
    return {"ts": start, "open": mins[0]["open"] if mins else price,
            "high": max([c["high"] for c in mins] + [price]),
            "low": min([c["low"] for c in mins] + [price]),
            "close": price, "volume": sum(c["volume"] for c in mins)}
