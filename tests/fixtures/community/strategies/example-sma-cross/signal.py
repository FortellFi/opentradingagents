"""Example community strategy: a simple moving-average crossover.

Pure standard-library Python, as every strategy signal must be. ``generate`` sees only
CLOSED candles (oldest first) and returns one decision. See the new-strategy skill for the
full contract.
"""


def _sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _atr(candles, period):
    if len(candles) < period + 1:
        return None
    trs = []
    for prev, cur in zip(candles[-period - 1:-1], candles[-period:]):
        tr = max(
            cur["high"] - cur["low"],
            abs(cur["high"] - prev["close"]),
            abs(cur["low"] - prev["close"]),
        )
        trs.append(tr)
    return sum(trs) / period if trs else None


def generate(candles, params, position):
    fast = int(params.get("fast", 10))
    slow = int(params.get("slow", 30))
    atr_n = int(params.get("atr", 14))
    atr_mult = float(params.get("atr_mult", 2.0))

    if len(candles) < slow + 2:
        return {"action": "hold", "reason": "not enough history yet"}

    closes = [c["close"] for c in candles]
    fast_now, slow_now = _sma(closes, fast), _sma(closes, slow)
    fast_prev, slow_prev = _sma(closes[:-1], fast), _sma(closes[:-1], slow)
    if None in (fast_now, slow_now, fast_prev, slow_prev):
        return {"action": "hold", "reason": "moving averages not ready"}

    price = closes[-1]
    atr = _atr(candles, atr_n) or (price * 0.01)

    crossed_up = fast_prev <= slow_prev and fast_now > slow_now
    crossed_down = fast_prev >= slow_prev and fast_now < slow_now

    if crossed_up and position != "long":
        return {"action": "long", "stop": price - atr_mult * atr, "target": None,
                "reason": f"fast SMA({fast}) crossed above slow SMA({slow})"}
    if crossed_down and position != "short":
        return {"action": "short", "stop": price + atr_mult * atr, "target": None,
                "reason": f"fast SMA({fast}) crossed below slow SMA({slow})"}
    return {"action": "hold", "reason": "no fresh crossover"}
