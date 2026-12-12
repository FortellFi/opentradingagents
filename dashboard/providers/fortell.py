"""Candles from fortell.finance: Phoenix perps across crypto, US stocks and commodities.

Uses the key of the Fortell connection the user added in the dashboard, so no second
place to put a key. There is no price WebSocket, so the live engine polls this source.

History starts at each market's listing on Phoenix (``listedAt``), about a year for BTC,
and a page holds at most 1000 candles. Candles come from trades; positions mark against
Fortell's own mark price, so a backtest here and a live fill will not agree exactly.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

from .. import state

URL = "https://api.fortell.finance/v1/agent/price-history"
PAGE = 1000
INTERVALS = ("1m", "5m", "15m", "1h", "4h", "1d")
RETRIES = 2          # extra tries for a page that failed or came back cut short
BACKOFF = 0.5        # seconds; doubles each retry


def market_id(symbol: str) -> str:
    """BTCUSDT -> PHOENIX-PERP-BTC, AAPL -> PHOENIX-PERP-AAPL."""
    from ..adapters.fortell import market_id as mid  # one mapping, not two
    return mid(symbol)


def _key() -> str:
    """The key of any Fortell connection; the user adds it once, in the dashboard."""
    from .. import secrets
    conns = state.read_json("connections.json", {})
    for name, conn in conns.items():
        if conn.get("kind") == "fortell":
            secret = secrets.load(name) or {}
            if secret.get("api_key"):
                return secret["api_key"]
    raise ValueError("no Fortell connection yet: add one in the dashboard to use its market data")


def _get(params: Dict) -> Dict:
    req = urllib.request.Request(
        f"{URL}?{urllib.parse.urlencode(params)}",
        headers={"Authorization": f"Bearer {_key()}", "User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise ValueError(f"Fortell price-history failed ({e.code}): {(e.read() or b'').decode()[:200]}") from e
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        raise ValueError(f"Fortell price-history failed: {e}") from e


def _rows(res: Dict) -> List[dict]:
    """columns: ts, open, high, low, close, trades, volume, volumeQuote. ts is in seconds."""
    cols = res.get("columns") or []
    idx = {name: i for i, name in enumerate(cols)}
    out = []
    for row in res.get("candles") or []:
        out.append({"ts": int(row[idx["ts"]]) * 1000,
                    "open": float(row[idx["open"]]), "high": float(row[idx["high"]]),
                    "low": float(row[idx["low"]]), "close": float(row[idx["close"]]),
                    "volume": float(row[idx["volume"]]) if "volume" in idx else 0.0})
    return out


def _page(params: Dict):
    """One page, as (rows, prevTo, ended). ``ended`` is True only when the history really
    ends here: no ``prevTo``, which is Fortell's pointer to older candles. A page that
    fails, or comes back short or empty with no ``prevTo``, may only have been cut short
    under load, so it is asked for again a couple of times before it is believed."""
    last: Optional[Exception] = None
    got = ([], None)
    for attempt in range(RETRIES + 1):
        if attempt:
            time.sleep(BACKOFF * 2 ** (attempt - 1))
        try:
            res = _get(params)
        except ValueError as e:
            if "(429)" in str(e):
                raise  # rate-limited: asking again only extends the wait, so say so at once
            last = e
            continue
        last = None
        rows, prev = _rows(res), res.get("prevTo")
        got = (rows, int(prev) if prev else None)
        if prev or len(rows) >= params["limit"]:
            return got[0], got[1], not prev
        # short with no prevTo: believe it only if it repeats
    if last is not None:
        raise last
    return got[0], None, True


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` candles, paging backwards. The forming one is dropped by
    ``data.load``'s closed-only filter.

    Paging stops only when Fortell says the history ends (no ``prevTo``). A short page that
    still has a ``prevTo`` does not end it. If a page keeps failing, this raises instead of
    returning a short list: a backtest on a third of the history looks like a real result
    (39 trades instead of 121), so an error is safer than a silent shortfall."""
    if timeframe not in INTERVALS:
        raise ValueError(f"Fortell has no {timeframe} candles (it has {', '.join(INTERVALS)})")
    out: List[dict] = []
    to: Optional[int] = None
    while len(out) < bars:
        params = {"marketId": market_id(symbol), "candles": timeframe, "limit": min(PAGE, bars - len(out) + 1)}
        if to is not None:
            params["to"] = to
        try:
            page, prev, ended = _page(params)
        except ValueError as e:
            raise ValueError(f"Fortell gave only {len(out)} of the {bars} {timeframe} candles asked "
                             f"for {symbol}, so the history is incomplete. Try again. ({e})") from e
        out = page + out
        if ended:
            break
        if to is not None and prev >= to:
            raise ValueError(f"Fortell gave only {len(out)} of the {bars} {timeframe} candles asked "
                             f"for {symbol}: paging did not move back. Try again.")
        to = prev
    return out[-bars:]


def forming(symbol: str, timeframe: str) -> Optional[dict]:
    """The candle still being built: the last row of the newest page, flagged by ``forming``."""
    res = _get({"marketId": market_id(symbol), "candles": timeframe, "limit": 2})
    rows, start = _rows(res), res.get("forming")
    if not rows or start is None:
        return None
    last = rows[-1]
    if last["ts"] != int(start) * 1000:
        return None
    return last
