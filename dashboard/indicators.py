"""Small, dependency-free indicator helpers for strategy authors.

The classical helpers take plain lists of floats (oldest first) and return a list of the
same length; values that cannot be computed yet are ``None``.

The price-structure helpers below take candles and return a LIST OF EVENTS rather than a
series, because a swing or a gap happens at a bar rather than having a value at every bar.
Each carries the index it occurred at, so a strategy can ask "has anything happened since
the bar I last acted on" instead of re-reading the whole history.
"""
from typing import List, Optional, Sequence

Series = List[Optional[float]]


def closes(candles: Sequence[dict]) -> List[float]:
    return [c["close"] for c in candles]


def highs(candles: Sequence[dict]) -> List[float]:
    return [c["high"] for c in candles]


def lows(candles: Sequence[dict]) -> List[float]:
    return [c["low"] for c in candles]


def sma(values: Sequence[float], period: int) -> Series:
    out: Series = [None] * len(values)
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= period:
            running -= values[i - period]
        if i >= period - 1:
            out[i] = running / period
    return out


def ema(values: Sequence[float], period: int) -> Series:
    out: Series = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(values: Sequence[float], period: int = 14) -> Series:
    """Wilder's RSI."""
    out: Series = [None] * len(values)
    if len(values) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        change = values[i] - values[i - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    avg_gain, avg_loss = gains / period, losses / period
    out[period] = _rsi_value(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        change = values[i] - values[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def atr(candles: Sequence[dict], period: int = 14) -> Series:
    """Wilder's Average True Range."""
    out: Series = [None] * len(candles)
    if len(candles) <= period:
        return out
    trs = [candles[0]["high"] - candles[0]["low"]]
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    prev = sum(trs[1 : period + 1]) / period
    out[period] = prev
    for i in range(period + 1, len(candles)):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i] = prev
    return out


def atr_active(candles: Sequence[dict], period: int = 14, key: str = "market_open") -> Series:
    """Wilder's Average True Range over the candles in which the real market behind a 24/7 market was
    open, for a tokenised stock: closed candles barely move, so a plain ATR shrinks over a weekend
    (to a median 0.38 of its size by Monday) and puts the next stop too close and the size too big.

    It needs ``inputs: [market_open]`` in strategy.md, which puts the open share on every candle. A
    candle less than half open is left out of the average, and the value then stays what it was at
    the last open candle. Every other candle keeps exactly the true range it has in ``atr``, so the
    first open candle after a weekend is measured from the candle just before it: its jump at the
    reopening counts in full, once, as a move a stop can meet. The slow drift over the closed hours
    before it is not added on top, because no single candle made that move.

    With every candle open (crypto, or a market with no hours) the result is ``atr`` itself."""
    if all((c.get(key) is None or c[key] >= 0.5) for c in candles):
        return atr(candles, period)
    out: Series = [None] * len(candles)
    seen: List[float] = []
    prev: Optional[float] = None
    for i in range(1, len(candles)):
        c, pc = candles[i], candles[i - 1]["close"]
        if c.get(key) is None or c[key] >= 0.5:
            tr = max(c["high"] - c["low"], abs(c["high"] - pc), abs(c["low"] - pc))
            if prev is not None:
                prev = (prev * (period - 1) + tr) / period
            else:
                seen.append(tr)
                if len(seen) == period:
                    prev = sum(seen) / period
        out[i] = prev
    return out


def highest(values: Sequence[float], period: int) -> Series:
    out: Series = [None] * len(values)
    for i in range(period - 1, len(values)):
        out[i] = max(values[i - period + 1 : i + 1])
    return out


def lowest(values: Sequence[float], period: int) -> Series:
    out: Series = [None] * len(values)
    for i in range(period - 1, len(values)):
        out[i] = min(values[i - period + 1 : i + 1])
    return out


def crossed_above(a: Series, b: Series, i: int = -1) -> bool:
    """True if series ``a`` crossed above ``b`` on bar ``i``."""
    i = i % len(a)
    if i < 1 or None in (a[i], b[i], a[i - 1], b[i - 1]):
        return False
    return a[i - 1] <= b[i - 1] and a[i] > b[i]


def crossed_below(a: Series, b: Series, i: int = -1) -> bool:
    i = i % len(a)
    if i < 1 or None in (a[i], b[i], a[i - 1], b[i - 1]):
        return False
    return a[i - 1] >= b[i - 1] and a[i] < b[i]


# --------------------------------------------------------------- price structure
#
# What the Library's most-used indicators are actually built from. Checked rather than
# guessed: across the hundred indicators with the most chart-adds, the concepts that recur
# are fair value gaps (13), liquidity sweeps (12), change of character (9), break of
# structure (7), order blocks (6) and swing highs and lows (6). RSI appears three times.
#
# Everything here is confirmed-only. A pivot is not a pivot until the bars after it exist,
# so each function says how far back the newest usable result is -- a strategy that reads
# the last bar as a swing high is reading a lookahead, and would backtest beautifully and
# lose money.


def swings(candles: Sequence[dict], left: int = 2, right: int = 2) -> List[dict]:
    """Confirmed pivot highs and lows: ``{"i", "ts", "price", "kind"}``, oldest first.

    A pivot high at ``i`` is higher than the ``left`` bars before it and at least as high as
    the ``right`` bars after it. It therefore cannot be known until bar ``i + right`` has
    closed, and the last ``right`` bars never contain one. Everything else in this section
    builds on that, so the no-lookahead rule only has to be right here.
    """
    out: List[dict] = []
    for i in range(left, len(candles) - right):
        hi, lo = candles[i]["high"], candles[i]["low"]
        if (all(candles[j]["high"] < hi for j in range(i - left, i))
                and all(candles[j]["high"] <= hi for j in range(i + 1, i + right + 1))):
            out.append({"i": i, "ts": candles[i]["ts"], "price": hi, "kind": "high"})
        if (all(candles[j]["low"] > lo for j in range(i - left, i))
                and all(candles[j]["low"] >= lo for j in range(i + 1, i + right + 1))):
            out.append({"i": i, "ts": candles[i]["ts"], "price": lo, "kind": "low"})
    return sorted(out, key=lambda s: s["i"])


def fair_value_gaps(candles: Sequence[dict]) -> List[dict]:
    """Three-candle imbalances: a range price moved through without trading both sides.

    Bullish when the third candle's low is above the first candle's high, leaving the middle
    unvisited; bearish the other way round. ``filled_i`` is when price later traded back
    through the gap, or None while it is still open -- which is the half strategies use.
    """
    out: List[dict] = []
    for i in range(2, len(candles)):
        a, c = candles[i - 2], candles[i]
        if c["low"] > a["high"]:
            out.append({"i": i, "ts": c["ts"], "kind": "bullish",
                        "bottom": a["high"], "top": c["low"]})
        elif c["high"] < a["low"]:
            out.append({"i": i, "ts": c["ts"], "kind": "bearish",
                        "bottom": c["high"], "top": a["low"]})
    for gap in out:
        gap["filled_i"] = next(
            (j for j in range(gap["i"] + 1, len(candles))
             if candles[j]["low"] <= gap["bottom"] and candles[j]["high"] >= gap["top"]), None)
    return out


def structure(candles: Sequence[dict], left: int = 2, right: int = 2) -> List[dict]:
    """Breaks of structure and changes of character, in order.

    A close beyond the last confirmed swing continues the trend (**break of structure**) or
    reverses it (**change of character**) depending on which way the trend was already
    going. The distinction is the whole point: a break in the direction you were already
    facing is confirmation, the other one is a warning.

    A swing breaks once. After that it is used up: the next event on that side needs a newer
    swing to confirm first, so a close that stays beyond the level is not reported again.
    """
    piv = swings(candles, left, right)
    events: List[dict] = []
    trend = 0            # +1 up, -1 down, 0 not yet established
    last_high = last_low = None
    k = 0                # the next pivot not yet confirmed
    for i, bar in enumerate(candles):
        while k < len(piv) and piv[k]["i"] + right <= i:   # pivots newly confirmed by bar i
            if piv[k]["kind"] == "high":
                last_high = piv[k]
            else:
                last_low = piv[k]
            k += 1
        close = bar["close"]
        if last_high and close > last_high["price"]:
            kind = "choch" if trend < 0 else "bos"
            events.append({"i": i, "ts": bar["ts"], "kind": kind, "direction": "up",
                           "level": last_high["price"]})
            trend, last_high = 1, None
        elif last_low and close < last_low["price"]:
            kind = "choch" if trend > 0 else "bos"
            events.append({"i": i, "ts": bar["ts"], "kind": kind, "direction": "down",
                           "level": last_low["price"]})
            trend, last_low = -1, None
    return events


def order_blocks(candles: Sequence[dict], left: int = 2, right: int = 2) -> List[dict]:
    """The last opposite candle before the move that broke structure.

    The idea is that the move began from there, so price returning to it is returning to
    where the imbalance started. ``mitigated_i`` is when price traded back into the zone.
    Each candle is one block: a later break that starts from the same candle adds nothing.
    """
    out: List[dict] = []
    seen = set()
    for ev in structure(candles, left, right):
        want_down = ev["direction"] == "up"       # a bullish move starts from a down candle
        j = next((k for k in range(ev["i"], max(ev["i"] - 20, -1), -1)
                  if (candles[k]["close"] < candles[k]["open"]) == want_down), None)
        if j is None or (j, want_down) in seen:
            continue
        seen.add((j, want_down))
        out.append({"i": j, "ts": candles[j]["ts"],
                    "kind": "bullish" if want_down else "bearish",
                    "bottom": candles[j]["low"], "top": candles[j]["high"],
                    "broke_at_i": ev["i"],
                    "mitigated_i": next((k for k in range(ev["i"] + 1, len(candles))
                                         if candles[k]["low"] <= candles[j]["high"]
                                         and candles[k]["high"] >= candles[j]["low"]), None)})
    return out


def liquidity_levels(candles: Sequence[dict], tolerance_pct: float = 0.1,
                     left: int = 2, right: int = 2) -> List[dict]:
    """Prices where several swings stacked up, and when one was swept.

    Equal highs or lows are where stops accumulate, so they are worth knowing as a level
    rather than as two separate pivots. ``swept_i`` is the bar that traded through it.
    """
    out: List[dict] = []
    for kind in ("high", "low"):
        piv = [s for s in swings(candles, left, right) if s["kind"] == kind]
        used = set()
        for a in piv:
            if a["i"] in used:
                continue
            group = [b for b in piv if b["i"] not in used
                     and abs(b["price"] - a["price"]) / a["price"] * 100 <= tolerance_pct]
            if len(group) < 2:
                continue
            used.update(b["i"] for b in group)
            price = sum(b["price"] for b in group) / len(group)
            last = max(b["i"] for b in group)
            swept = next((k for k in range(last + right + 1, len(candles))
                          if (candles[k]["high"] > price if kind == "high"
                              else candles[k]["low"] < price)), None)
            out.append({"price": price, "kind": kind, "touches": len(group),
                        "first_i": min(b["i"] for b in group), "last_i": last, "swept_i": swept})
    return sorted(out, key=lambda x: x["last_i"])


def volume_profile(candles: Sequence[dict], rows: int = 24, value_area: float = 0.7) -> dict:
    """Volume by price: the busiest price, and the band holding most of the trade.

    Each candle's volume is spread evenly across the rows its range covers, because an OHLCV
    bar does not say where inside itself the volume happened. That makes this an
    approximation of a true volume profile, and a strategy leaning on the exact edge of a
    value area should know it is leaning on an estimate.
    """
    if not candles:
        return {"rows": [], "poc": None, "vah": None, "val": None}
    lo = min(c["low"] for c in candles)
    hi = max(c["high"] for c in candles)
    step = (hi - lo) / rows or 1.0
    buckets = [0.0] * rows
    for c in candles:
        first = min(int((c["low"] - lo) / step), rows - 1)
        last = min(int((c["high"] - lo) / step), rows - 1)
        share = (c.get("volume") or 0.0) / (last - first + 1)
        for k in range(first, last + 1):
            buckets[k] += share
    total = sum(buckets)
    poc = buckets.index(max(buckets)) if total else 0
    lo_i = hi_i = poc
    got = buckets[poc]
    while total and got < value_area * total and (lo_i > 0 or hi_i < rows - 1):
        below = buckets[lo_i - 1] if lo_i > 0 else -1.0
        above = buckets[hi_i + 1] if hi_i < rows - 1 else -1.0
        if above >= below:
            hi_i += 1
            got += above
        else:
            lo_i -= 1
            got += below
    return {"rows": [{"low": lo + k * step, "high": lo + (k + 1) * step, "volume": v}
                     for k, v in enumerate(buckets)],
            "poc": lo + (poc + 0.5) * step,
            "val": lo + lo_i * step, "vah": lo + (hi_i + 1) * step,
            "total_volume": total}


def vwap(candles: Sequence[dict], session_ms: Optional[int] = 86_400_000) -> Series:
    """Volume-weighted average price, reset every ``session_ms`` (a UTC day by default).

    ``session_ms=None`` anchors it at the first candle and never resets.
    """
    out: Series = []
    pv = vol = 0.0
    bucket = None
    for c in candles:
        here = None if session_ms is None else c["ts"] // session_ms
        if here != bucket:
            bucket, pv, vol = here, 0.0, 0.0
        typical = (c["high"] + c["low"] + c["close"]) / 3
        pv += typical * (c.get("volume") or 0.0)
        vol += c.get("volume") or 0.0
        out.append(pv / vol if vol else None)
    return out
