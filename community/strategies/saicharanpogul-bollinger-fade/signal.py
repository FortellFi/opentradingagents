"""Bollinger-band fade, short only, with an ATR stop and target.

Pure standard-library Python, as every community strategy signal must be. ``generate`` sees
only CLOSED candles (oldest first) and returns one decision. No network, no files, no state
between calls. The moving average, standard deviation and ATR are computed here so the file
stands alone.
"""


def _sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _stdev(values, period, mean):
    if len(values) < period:
        return None
    window = values[-period:]
    var = sum((v - mean) ** 2 for v in window) / period
    return var ** 0.5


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
    bb_n = int(params.get("bb_period", 20))
    bb_mult = float(params.get("bb_mult", 2.0))
    atr_n = int(params.get("atr_period", 14))
    stop_mult = float(params.get("stop_mult", 1.0))
    take_mult = float(params.get("take_mult", 2.0))

    if len(candles) < max(bb_n, atr_n) + 2:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "not enough history yet"}

    closes = [c["close"] for c in candles]
    mid = _sma(closes, bb_n)
    sd = _stdev(closes, bb_n, mid) if mid is not None else None
    atr = _wilder_atr(candles, atr_n)
    if mid is None or sd is None or atr is None or atr <= 0:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "indicators not ready"}

    price = closes[-1]
    upper = mid + bb_mult * sd
    if price > upper and position != "short":
        return {"action": "short",
                "stop": price + stop_mult * atr,
                "target": price - take_mult * atr,
                "reason": f"close {price:g} above the {bb_mult:g}-sigma band {upper:g}: fade it"}
    return {"action": "hold", "stop": None, "target": None,
            "reason": f"close {price:g} not above the upper band {upper:g}"}
