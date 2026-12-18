"""RSI(14) mean reversion, both sides, with an ATR stop and target.

Pure standard-library Python, as every community strategy signal must be. ``generate``
sees only CLOSED candles (oldest first) and returns one decision. No network, no files, no
state between calls. The RSI and ATR are Wilder's, computed here so the file stands alone.
"""


def _wilder_rsi(closes, period):
    if len(closes) <= period:
        return None
    gains = losses = 0.0
    for i in range(1, period + 1):
        change = closes[i] - closes[i - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    avg_gain, avg_loss = gains / period, losses / period
    for i in range(period + 1, len(closes)):
        change = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def _wilder_atr(candles, period):
    if len(candles) <= period:
        return None
    trs = [candles[0]["high"] - candles[0]["low"]]
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    prev = sum(trs[1:period + 1]) / period
    for i in range(period + 1, len(candles)):
        prev = (prev * (period - 1) + trs[i]) / period
    return prev


def generate(candles, params, position):
    rsi_n = int(params.get("rsi_period", 14))
    lower = float(params.get("lower", 30.0))
    upper = float(params.get("upper", 70.0))
    atr_n = int(params.get("atr_period", 14))
    stop_mult = float(params.get("stop_mult", 1.0))
    take_mult = float(params.get("take_mult", 2.0))

    if len(candles) < max(rsi_n, atr_n) + 2:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "not enough history yet"}

    closes = [c["close"] for c in candles]
    rsi = _wilder_rsi(closes, rsi_n)
    atr = _wilder_atr(candles, atr_n)
    if rsi is None or atr is None or atr <= 0:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "indicators not ready"}

    price = closes[-1]
    if rsi < lower and position != "long":
        return {"action": "long",
                "stop": price - stop_mult * atr,
                "target": price + take_mult * atr,
                "reason": f"RSI({rsi_n})={rsi:.1f} below {lower:g}: fade the oversold dip"}
    if rsi > upper and position != "short":
        return {"action": "short",
                "stop": price + stop_mult * atr,
                "target": price - take_mult * atr,
                "reason": f"RSI({rsi_n})={rsi:.1f} above {upper:g}: fade the overbought spike"}
    return {"action": "hold", "stop": None, "target": None,
            "reason": f"RSI({rsi_n})={rsi:.1f} inside [{lower:g}, {upper:g}]"}
