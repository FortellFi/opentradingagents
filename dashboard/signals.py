"""The opentradingagents signal standard (``opentradingagents.signal/v1``).

Every strategy's decision is published in this one format, whatever reads it (dashboard,
history file, trader, webhooks)::

    {"spec": "opentradingagents.signal/v1", "id": "fast-ema-1m:BTCUSDT:1796211960000:enter_long",
     "strategy": "fast-ema-1m", "strategy_version": "0.1.0", "symbol": "BTCUSDT", "timeframe": "1m",
     "bar_ts": 1796211960000, "action": "enter_long" | "enter_short" | "exit",
     "ref_price": 60046.39, "stop": 59950.1, "target": 60190.5, "reason": "...",
     "created_at": 1796212020, "expires_at": 1796212080}

``id`` is unique per strategy, market, candle and action, so a consumer never acts twice.
``expires_at`` is the close of the next candle: a signal older than that must not be traded.
There is deliberately no quantity: sizing depends on each user's account.
"""
import time
from typing import Dict, Optional

SPEC = "opentradingagents.signal/v1"
ACTIONS = {"long": "enter_long", "short": "enter_short", "flat": "exit"}


def make(strategy: str, version: str, symbol: str, timeframe_ms: int, timeframe: str, bar_ts: int, action: str,
         ref_price: float, stop: Optional[float], target: Optional[float], reason: str) -> Dict:
    act = ACTIONS.get(action, action)
    if act not in ACTIONS.values():
        raise ValueError(f"not a tradable action: {action!r}")
    now = int(time.time())
    return {
        "spec": SPEC, "id": f"{strategy}:{symbol}:{bar_ts}:{act}",
        "strategy": strategy, "strategy_version": version, "symbol": symbol, "timeframe": timeframe,
        "bar_ts": bar_ts, "action": act, "ref_price": ref_price,
        "stop": stop if act != "exit" else None, "target": target if act != "exit" else None,
        "reason": reason, "created_at": now,
        "expires_at": (bar_ts + 2 * timeframe_ms) // 1000,  # close of the candle after the signal
    }


def side(signal: Dict) -> Optional[str]:
    return {"enter_long": "long", "enter_short": "short"}.get(signal["action"])


def candle_close(signal: Dict) -> Optional[float]:
    """Wall-clock time (seconds) the signal's candle closed, derived from the signal alone.

    ``bar_ts`` is the candle's open and ``expires_at`` the close of the candle after it
    (``bar_ts + 2 * timeframe_ms``), so the close of the signal candle is exactly halfway
    between them. Returns ``None`` if either mark is missing or not a number. Used only to
    measure how long a live order took from that close; it never drives a trade."""
    try:
        bar_ts, expires_at = float(signal["bar_ts"]), float(signal["expires_at"])
    except (KeyError, TypeError, ValueError):
        return None
    return (bar_ts / 1000.0 + expires_at) / 2.0


def setup_invalid(sig: Dict, price: float, execution: Dict, max_chase: Optional[float] = None) -> Optional[str]:
    """Why ``sig`` can no longer be entered at ``price`` (None = fine). One function for the trader, before every
    entry (``Trader._setup_invalid``, which says what each limit is for), and for the check of a late entry
    (late_entry.py), so the two never disagree. ``execution`` is that part of the config."""
    d = 1 if side(sig) == "long" else -1
    ref, stop, target = sig["ref_price"], sig.get("stop"), sig.get("target")
    if stop is not None and (price - stop) * d <= 0:
        return f"price {price:,.2f} is already past the stop {stop:,.2f}"
    if target is not None and (target - price) * d <= 0:
        return f"price {price:,.2f} already reached the target {target:,.2f}"
    dist = abs(ref - stop) if stop is not None else 0.0
    favour = (price - ref) * d  # >0 our way, <0 toward the stop, since the signal
    if dist > 0:
        adverse = float(execution.get("max_adverse_drift", 0.5))
        if -favour > adverse * dist:
            return (f"price has moved most of the way to the stop since the signal: "
                    f"{-favour / ref * 100:.2f}% ({-favour / dist:.0%} of the stop distance, "
                    f"limit {adverse:.0%})")
        chase = float(execution.get("max_favourable_drift", 1.0))
        if max_chase is not None:
            chase = min(chase, max_chase)
        if favour > chase * dist:
            return (f"price moved {favour / ref * 100:.2f}% our way since the signal "
                    f"({favour / dist:.0%} of the stop distance, limit {chase:.0%}); "
                    f"entering now would be chasing")
    return None
