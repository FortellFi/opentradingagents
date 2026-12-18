"""MFI(14) mean reversion, both sides, with an ATR stop and target.

Pure standard-library Python, as every community strategy signal must be. ``generate`` sees
only CLOSED candles (oldest first) and returns one decision. No network, no files, no state
between calls. The Money Flow Index and Wilder's ATR are computed here so the file stands
alone (the engine has no MFI helper).
"""


def _mfi(candles, period):
    if len(candles) < period + 1:
        return None
    tp = [(c["high"] + c["low"] + c["close"]) / 3.0 for c in candles]
    pos = neg = 0.0
    for i in range(len(candles) - period, len(candles)):
        raw = tp[i] * candles[i]["volume"]
        if tp[i] > tp[i - 1]:
            pos += raw
        elif tp[i] < tp[i - 1]:
            neg += raw
    if neg == 0:
        return 100.0 if pos > 0 else 50.0
    ratio = pos / neg
    return 100.0 - 100.0 / (1.0 + ratio)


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
    mfi_n = int(params.get("mfi_period", 14))
    lower = float(params.get("lower", 20.0))
    upper = float(params.get("upper", 80.0))
    atr_n = int(params.get("atr_period", 14))
    stop_mult = float(params.get("stop_mult", 2.0))
    take_mult = float(params.get("take_mult", 4.0))

    if len(candles) < max(mfi_n, atr_n) + 2:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "not enough history yet"}

    mfi = _mfi(candles, mfi_n)
    atr = _wilder_atr(candles, atr_n)
    if mfi is None or atr is None or atr <= 0:
        return {"action": "hold", "stop": None, "target": None,
                "reason": "indicators not ready"}

    price = candles[-1]["close"]
    if mfi < lower and position != "long":
        return {"action": "long",
                "stop": price - stop_mult * atr,
                "target": price + take_mult * atr,
                "reason": f"MFI({mfi_n})={mfi:.1f} below {lower:g}: fade the oversold flow"}
    if mfi > upper and position != "short":
        return {"action": "short",
                "stop": price + stop_mult * atr,
                "target": price - take_mult * atr,
                "reason": f"MFI({mfi_n})={mfi:.1f} above {upper:g}: fade the overbought flow"}
    return {"action": "hold", "stop": None, "target": None,
            "reason": f"MFI({mfi_n})={mfi:.1f} inside [{lower:g}, {upper:g}]"}
