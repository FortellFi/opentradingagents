"""Supertrend: an ATR band that only ratchets toward the trend, and is itself the stop."""
from dashboard.indicators import atr


def _bands(candles, period, mult):
    """Final upper/lower bands and the trend direction on each bar (1 long, -1 short)."""
    a = atr(candles, period)
    up, dn, trend = [None] * len(candles), [None] * len(candles), [0] * len(candles)
    for i, c in enumerate(candles):
        if a[i] is None:
            continue
        mid = (c["high"] + c["low"]) / 2
        basic_up, basic_dn = mid + mult * a[i], mid - mult * a[i]
        prev_close = candles[i - 1]["close"] if i else c["close"]
        # the band ratchets: it may only move toward the trend while price respects it
        up[i] = basic_up if up[i - 1] is None or basic_up < up[i - 1] or prev_close > up[i - 1] else up[i - 1]
        dn[i] = basic_dn if dn[i - 1] is None or basic_dn > dn[i - 1] or prev_close < dn[i - 1] else dn[i - 1]
        prev = trend[i - 1] if i else 0
        if prev <= 0 and c["close"] > (up[i - 1] if i and up[i - 1] is not None else up[i]):
            trend[i] = 1
        elif prev >= 0 and c["close"] < (dn[i - 1] if i and dn[i - 1] is not None else dn[i]):
            trend[i] = -1
        else:
            trend[i] = prev or 1
    return up, dn, trend


def generate(candles, params, position):
    period, mult = int(params["atr_period"]), float(params["multiplier"])
    if len(candles) < period + 2:
        return {"action": "hold", "reason": "warming up"}
    up, dn, trend = _bands(candles, period, mult)
    if dn[-1] is None or up[-1] is None:
        return {"action": "hold", "reason": "warming up"}
    now, before = trend[-1], trend[-2]
    if now == 1 and before != 1:
        return {"action": "long", "stop": dn[-1], "target": None,
                "reason": f"trend flipped up; band stop {dn[-1]:.2f}"}
    if now == -1 and before != -1:
        return {"action": "short", "stop": up[-1], "target": None,
                "reason": f"trend flipped down; band stop {up[-1]:.2f}"}
    if position == "long" and now == 1:
        return {"action": "long", "stop": dn[-1], "target": None, "reason": "trailing the band up"}
    if position == "short" and now == -1:
        return {"action": "short", "stop": up[-1], "target": None, "reason": "trailing the band down"}
    return {"action": "hold", "reason": "no flip"}
