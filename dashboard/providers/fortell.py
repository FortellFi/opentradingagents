"""Candles from fortell.finance: Phoenix perps across crypto, US stocks and commodities.

Uses the key of the Fortell connection the user added in the dashboard, so no second
place to put a key. There is no price WebSocket, so the live engine polls this source.

History starts at each market's listing on Phoenix (``listedAt``), about a year for BTC,
and a page holds at most 1000 candles. Candles come from trades; positions mark against
Fortell's own mark price, so a backtest here and a live fill will not agree exactly.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

from .. import state

URL = "https://api.fortell.finance/v1/agent/price-history"
PAGE = 1000
INTERVALS = ("1m", "5m", "15m", "1h", "4h", "1d")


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


def candles(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """The most recent ``bars`` candles, paging backwards. The forming one is dropped by
    ``data.load``'s closed-only filter."""
    if timeframe not in INTERVALS:
        raise ValueError(f"Fortell has no {timeframe} candles (it has {', '.join(INTERVALS)})")
    out: List[dict] = []
    to: Optional[int] = None
    while len(out) < bars:
        params = {"marketId": market_id(symbol), "candles": timeframe, "limit": min(PAGE, bars - len(out) + 1)}
        if to is not None:
            params["to"] = to
        res = _get(params)
        page = _rows(res)
        if not page:
            break
        out = page + out
        prev = res.get("prevTo")
        if not prev or len(page) < params["limit"]:
            break
        to = int(prev)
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
