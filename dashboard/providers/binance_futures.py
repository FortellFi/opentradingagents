"""Funding and open interest of Binance USD-M perpetuals (https://fapi.binance.com).

Public market data, no key. Used only as optional inputs beside price (see ``inputs.py``):
the ``binance`` candle source is Binance SPOT, so these come from a different market, the
perpetual with the same symbol (``BTCUSDT`` spot -> ``BTCUSDT`` perpetual). A spot pair with
no perpetual of that name (``PEPEUSDT`` trades as ``1000PEPEUSDT``) gets a clear error.

Each function returns ``[(known_at_ms, value)]``, oldest first, where ``known_at`` is the
earliest moment the value could have been read:

* ``funding``: ``GET /fapi/v1/fundingRate``. ``fundingTime`` is the settlement (it is a few
  ms after the hour in practice). known_at = fundingTime (whole seconds) + 60 s, a margin for the
  venue to list it. The value is the SETTLED rate, scaled to basis points per 8 hours: a symbol that
  settles every 4 h has its rate doubled. The period is read from the gap to the previous
  settlement (snapped to 1, 2, 4 or 8 h; a gap over 8 h counts as 8 h), so this fetches 17 h
  before the start asked for and leaves out the first settlement it gets: its period is unknown.
  History goes back to each market's listing.
* ``open_interest``: ``GET /futures/data/openInterestHist`` with ``period=1h``. Binance
  documents ``timestamp`` as the end of the period, but rows are listed minutes later, so
  known_at = timestamp + 1 h. The value is ``sumOpenInterest``, in coins (base asset).
  Binance keeps only the latest month: a start older than about 30 days is refused, so this
  asks for 29 days at most. Older values exist only if the local cache kept them.

Calls are sequential and paced by token buckets (funding pages of 1000 use Binance's
separate 100 per 5 min limit), and a 429 or 418 is recorded in ``ratelimit`` under
``binance-futures`` so every later call fails fast until the block ends.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import List, Optional, Tuple

from .. import ratelimit, reqbudget

VENUE = "binance-futures"
API = "https://fapi.binance.com"
LABEL = "Binance USD-M perpetual"
NOTE = "Prices are Binance spot; funding and open interest are the USD-M perpetual's."
HISTORY = {"funding": "from each market's listing",
           "open_interest": "the last 29 days only (Binance keeps one month)"}
HOUR = 3_600_000
PUBLISH_MARGIN_MS = 60_000
OI_PERIOD_MS = HOUR
OI_DAYS = 29
FUNDING_PAGE = 1000
OI_PAGE = 500

_funding_bucket = reqbudget.TokenBucket(0.25, 20.0)   # under 100 calls / 5 min; many markets close at once
_oi_bucket = reqbudget.TokenBucket(2.0, 5.0)        # 1000 calls / 5 min


def _get(path: str, params: dict, bucket, timeout: float) -> list:
    until = ratelimit.blocked_until(VENUE)
    if until:
        raise ValueError(f"Binance futures has rate-limited us until {ratelimit.until_text(until)}")
    bucket.acquire()
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read() or b"[]")
    except urllib.error.HTTPError as e:
        body = e.read() or b""
        if e.code in (418, 429):
            ratelimit.record(VENUE, ratelimit.retry_after_seconds(body, e.headers) or 60)
        if b"-1121" in body:
            raise ValueError(f"Binance USD-M has no perpetual called {params.get('symbol')}") from e
        if e.code in (403, 451):
            raise ValueError("Binance futures data is not served in this region "
                             f"({e.code}); use hyperliquid instead") from e
        raise ValueError(f"Binance futures {path} failed ({e.code}): {body.decode()[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Binance futures {path} failed: {e}") from e
    if not isinstance(res, list):
        raise ValueError(f"Binance futures {path} failed: {str(res)[:200]}")
    return res


def _snap_hours(gap_ms: int) -> int:
    """The funding period of a settlement, from the gap to the one before it."""
    h = gap_ms / HOUR
    if h > 8.5:
        return 8
    return min((1, 2, 4, 8), key=lambda p: abs(p - h))


def funding_rows(rows: list) -> List[Tuple[int, float]]:
    """Binance funding rows -> [(known_at, bps per 8 h)], without the first row: nothing before it
    says how long its period was. Split out so tests can feed it."""
    rows = sorted(rows, key=lambda r: int(r["fundingTime"]))
    out, prev = [], None
    for r in rows:
        t = int(r["fundingTime"])
        if prev is not None:
            out.append((t // 1000 * 1000 + PUBLISH_MARGIN_MS, float(r["fundingRate"]) * (8 / _snap_hours(t - prev)) * 10_000))
        prev = t
    return out


def funding(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0) -> List[Tuple[int, float]]:
    return funding_rows(_funding_raw(symbol, start_ms - 17 * HOUR, end_ms, timeout))


def settled_rows(rows: list) -> List[Tuple[int, float]]:
    """Binance funding rows -> [(settled_ms, fraction of notional, longs pay)], as paid: the
    rate of each settlement for its own period, never rescaled. Split out so tests can feed it."""
    return sorted((int(r["fundingTime"]), float(r["fundingRate"])) for r in rows)


def funding_settled(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0) -> List[Tuple[int, float]]:
    """Every settlement of one USD-M perpetual in ``[start_ms, end_ms]``, as paid (see
    ``settled_rows``). Binance charges ``position size x mark price x rate`` at each
    ``fundingTime`` (every 8 h, 4 h or 1 h, per market)."""
    return settled_rows(_funding_raw(symbol, start_ms, end_ms, timeout))


def _funding_raw(symbol: str, start_ms: int, end_ms: int, timeout: float) -> list:
    raw, cursor = [], start_ms
    while cursor <= end_ms:
        page = _get("/fapi/v1/fundingRate", {"symbol": symbol.upper(), "startTime": cursor,
                                              "endTime": end_ms, "limit": FUNDING_PAGE},
                    _funding_bucket, timeout)
        raw.extend(page)
        if len(page) < FUNDING_PAGE:
            break
        nxt = int(page[-1]["fundingTime"]) + 1
        if nxt <= cursor:
            break
        cursor = nxt
    return raw


def oi_rows(rows: list) -> List[Tuple[int, float]]:
    """Binance open-interest rows -> [(known_at, coins)]."""
    return sorted((int(r["timestamp"]) + OI_PERIOD_MS, float(r["sumOpenInterest"])) for r in rows)


def open_interest(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0,
                  now_ms: Optional[int] = None) -> List[Tuple[int, float]]:
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    # stamps are period ends; a value known at start was stamped one period earlier
    cursor = max(start_ms - OI_PERIOD_MS, now_ms - OI_DAYS * 86_400_000)
    raw = []
    while cursor <= end_ms:
        stop = min(end_ms, cursor + OI_PAGE * OI_PERIOD_MS - 1)   # a window never holds more than a page
        raw.extend(_get("/futures/data/openInterestHist",
                        {"symbol": symbol.upper(), "period": "1h", "startTime": cursor,
                         "endTime": stop, "limit": OI_PAGE}, _oi_bucket, timeout))
        cursor = stop + 1
    return oi_rows(raw)
