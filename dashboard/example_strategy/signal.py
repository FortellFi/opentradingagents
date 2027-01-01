"""The example that comes with the app: two moving averages that cross. Long only, with a stop.

``generate`` sees closed candles only, oldest first, and gives one decision. It keeps nothing between calls.
"""


def average(closes, n):
    return sum(closes[-n:]) / n


def generate(candles, params, position):
    fast, slow = int(params["fast"]), int(params["slow"])
    if len(candles) < slow + 1:
        return {"action": "hold", "reason": "not enough candles yet"}
    closes = [c["close"] for c in candles]
    above = average(closes, fast) > average(closes, slow)
    was_above = average(closes[:-1], fast) > average(closes[:-1], slow)
    if position == "long":
        if not above:
            return {"action": "flat", "reason": f"the {fast} average is back below the {slow} average"}
        return {"action": "hold", "reason": "still above"}
    if above and not was_above:
        return {"action": "long", "stop": closes[-1] * (1 - params["stop_pct"] / 100),
                "reason": f"the {fast} average crossed above the {slow} average"}
    return {"action": "hold", "reason": "no cross"}
