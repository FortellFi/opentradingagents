"""Candles from Hyperliquid (https://hyperliquid.xyz), including its HIP-3 markets.

Public market data, no key. Hyperliquid keeps only the most recent 5000 candles of each
timeframe (about 2.3 years of 4h), and there is no stream here, so the live engine polls.

HIP-3 lets others list perps on Hyperliquid under their own prefix. A source for one of
them is the same code with a ``dex``: ``tradexyz`` is trade.xyz (``xyz:``), with US stocks,
indices, commodities and FX. Symbols stay plain: ``AAPL`` on ``tradexyz`` is ``xyz:AAPL``,
and ``BTCUSDT`` on ``hyperliquid`` is ``BTC``.

Funding (an optional input, see ``inputs.py``): ``fundingHistory`` gives each hourly
settlement, back to the market's listing, at most 500 rows a response. Hyperliquid pays one
eighth of its 8 h rate every hour, so the hourly ``fundingRate`` times 8 is the rate per 8 h.
known_at = ``time`` (the settlement, in whole seconds) + 60 s, a margin for the venue
to list it. There is no open-interest history here: Hyperliquid publishes only the current
value, so open interest is not offered rather than built up from guesses.
"""
import json
import time
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

from .. import ratelimit, reqbudget

URL = "https://api.hyperliquid.xyz/info"
KEEPS = 5000
INTERVALS = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "8h", "12h", "1d", "3d", "1w")
_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}

LABEL = "Hyperliquid perpetual"
HISTORY = {"funding": "hourly, from each market's listing"}
WHY_NOT = {"open_interest": "Hyperliquid publishes only the current value, no history"}
PUBLISH_MARGIN_MS = 60_000
FUNDING_PAGE = 500
_funding_bucket = reqbudget.TokenBucket(2.0, 4.0)

#: source name -> HIP-3 dex prefix ("" is Hyperliquid's own perps)
DEXES = {"hyperliquid": "", "tradexyz": "xyz"}


def _ms(tf: str) -> int:
    return int(tf[:-1]) * _UNIT_MS[tf[-1]]


def coin(symbol: str, dex: str = "") -> str:
    """BTCUSDT -> BTC; AAPL on dex xyz -> xyz:AAPL. A symbol already prefixed is kept."""
    s = symbol.strip()
    if ":" in s:
        return s
    for quote in ("USDT", "USDC"):
        if s.upper().endswith(quote) and len(s) > len(quote):
            s = s[: -len(quote)]
            break
    return f"{dex}:{s}" if dex else s


#: trade.xyz's US stock and ETF markets by the time their outside prices start (ET): 04:00 on the day,
#: or the evening before. They end at 20:00 (docs.trade.xyz, Specification Index and Holiday Closures, read 2026-12-27).
#: Its foreign stocks, indices, commodities and FX keep other hours and have none here.
_XYZ_US = {
    "20:05": frozenset(
        "TSLA NVDA GOOGL INTC MU PLTR ORCL MSTR MSFT META AMZN AMD AAPL COIN HOOD NFLX CRCL SNDK RIVN TSM "
        "EWY EWJ EWT BABA CRWV HIMS COST LLY DRAM XLE LITE GME RKLB MRVL EWZ CBRS ARM ASML IBM DELL AVGO "
        "NOW WDC NBIS SPCX BE SMH NOK QCOM STRC AMAT SKHY GEV IREN AAOI RDDT NET CRWD MAGS MRNA XBI BMNR "
        "KSTR SNXX CVX UMC LRCX GLW MUU TTWO ANT TQQQ APP COHR RBLX SMCI SNOW STX PANW ACN NU TLT".split()),
    "04:00": frozenset("URNM DKNG BIRD BX ZM EBAY BB BOT SHAZ LYTE NCLD TWST ICE WULF KRE MELI U".split()),
    "21:15": frozenset("USAR PURRDAT QNT KORU SOXL SOXS".split()),
}


def calendar(symbol: str, dex: str = "") -> Optional[dict]:
    """The hours of the real market behind one market of a dex (``sessions.py``), or None."""
    if dex != "xyz":
        return None
    from .. import sessions
    name = coin(symbol, dex).split(":", 1)[1].upper()
    start = next((t for t, names in _XYZ_US.items() if name in names), None)
    return sessions.us_stocks((start, "20:00")) if start else None


def _post(body: dict) -> list:
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read() or b"[]")
    except urllib.error.HTTPError as e:
        raise ValueError(f"Hyperliquid candles failed ({e.code}): {(e.read() or b'').decode()[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Hyperliquid candles failed: {e}") from e
    if not isinstance(res, list):
        raise ValueError(f"Hyperliquid candles failed: {res}")
    return res


def _snapshot(symbol: str, timeframe: str, start: int, end: int, dex: str) -> List[dict]:
    c = coin(symbol, dex)
    rows = _post({"type": "candleSnapshot",
                  "req": {"coin": c, "interval": timeframe, "startTime": start, "endTime": end}})
    return [{"ts": int(r["t"]), "open": float(r["o"]), "high": float(r["h"]),
             "low": float(r["l"]), "close": float(r["c"]), "volume": float(r.get("v") or 0.0)}
            for r in rows]


def candles(symbol: str, timeframe: str, bars: int, dex: str = "") -> List[dict]:
    """The most recent ``bars`` candles (at most 5000: older ones are not kept). The forming
    one is dropped by ``data.load``'s closed-only filter."""
    if timeframe not in INTERVALS:
        raise ValueError(f"Hyperliquid has no {timeframe} candles (it has {', '.join(INTERVALS)})")
    now = int(time.time() * 1000)
    start = now - (min(bars, KEEPS) + 1) * _ms(timeframe)
    rows = _snapshot(symbol, timeframe, start, now, dex)
    if not rows:
        raise ValueError(f"Hyperliquid has no candles for {coin(symbol, dex)}")
    return rows[-bars:]


def forming(symbol: str, timeframe: str, dex: str = "") -> Optional[dict]:
    """The candle still being built: the newest one, if its period has not ended."""
    if timeframe not in INTERVALS:
        return None
    now = int(time.time() * 1000)
    rows = _snapshot(symbol, timeframe, now - 2 * _ms(timeframe), now, dex)
    if not rows:
        return None
    last = rows[-1]
    return last if last["ts"] + _ms(timeframe) > now else None


def funding_rows(rows: list) -> List[Tuple[int, float]]:
    """Hyperliquid funding rows -> [(known_at, bps per 8 h)]. Split out so tests can feed it."""
    return sorted((int(r["time"]) // 1000 * 1000 + PUBLISH_MARGIN_MS, float(r["fundingRate"]) * 8 * 10_000)
                  for r in rows)


def funding(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0,
            dex: str = "") -> List[Tuple[int, float]]:
    """Settled hourly funding of one perp, paged forward from ``start_ms``."""
    return funding_rows(_funding_raw(symbol, start_ms - 3_600_000, end_ms, timeout, dex))


def settled_rows(rows: list) -> List[Tuple[int, float]]:
    """Hyperliquid funding rows -> [(settled_ms, fraction of notional, longs pay)], each hour's
    rate as paid. Split out so tests can feed it."""
    return sorted((int(r["time"]), float(r["fundingRate"])) for r in rows)


def funding_settled(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0,
                    dex: str = "") -> List[Tuple[int, float]]:
    """Every hourly settlement of one perp in ``[start_ms, end_ms]``, as paid. Hyperliquid
    charges ``position size x oracle price x rate`` every hour."""
    return settled_rows(_funding_raw(symbol, start_ms, end_ms, timeout, dex))


def _funding_raw(symbol: str, start_ms: int, end_ms: int, timeout: float, dex: str) -> list:
    c, raw, cursor = coin(symbol, dex), [], start_ms
    while cursor <= end_ms:
        until = ratelimit.blocked_until("hyperliquid")
        if until:
            raise ValueError(f"Hyperliquid has rate-limited us until {ratelimit.until_text(until)}")
        _funding_bucket.acquire()
        body = {"type": "fundingHistory", "coin": c, "startTime": cursor, "endTime": end_ms}
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "opentradingagents/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                page = json.loads(r.read() or b"[]")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                ratelimit.record("hyperliquid", ratelimit.retry_after_seconds(None, e.headers) or 60)
            raise ValueError(f"Hyperliquid funding failed ({e.code})") from e
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            raise ValueError(f"Hyperliquid funding failed: {e}") from e
        if not isinstance(page, list):
            raise ValueError(f"Hyperliquid has no funding for {c}: {str(page)[:200]}")
        raw.extend(page)
        if len(page) < FUNDING_PAGE:
            break
        nxt = int(page[-1]["time"]) + 1
        if nxt <= cursor:
            break
        cursor = nxt
    return raw
