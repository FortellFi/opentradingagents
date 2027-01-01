"""Small, dependency-free indicator helpers for strategy authors.

The classical helpers take plain lists of floats (oldest first) and return a list of the
same length; values that cannot be computed yet are ``None``.

The price-structure helpers below take candles and return a LIST OF EVENTS rather than a
series, because a swing or a gap happens at a bar rather than having a value at every bar.
Each carries the index it occurred at, so a strategy can ask "has anything happened since
the bar I last acted on" instead of re-reading the whole history.
"""
import math
from bisect import bisect_left, bisect_right, insort
from operator import mul
from typing import List, Optional, Sequence, Tuple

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


# --------------------------------------------------------------- more tools
#
# Written from the published formulas. The rules for all of them:
#
# * One value per candle, ``None`` while there are too few. A tool with several lines returns
#   them as a tuple of lists. Tools that find events return a list of dicts, as above.
# * Never a look ahead: the value on a candle is the same whether or not later candles exist.
# * Flat prices and a volume of 0 give the neutral value of the tool (0, or 50 on a 0 to 100
#   scale), never an error.
# * A list of numbers may hold ``None`` (another tool's warm-up, a market input that was not
#   known): each unbroken stretch is then worked out on its own, with its own warm-up.
# * Bands and stops use ``atr_active``, which is ``atr`` for a market that never closes.

_HOUR = 3_600_000
_DAY = 24 * _HOUR
_WEEK = 7 * _DAY


def _n(period, least: int = 1) -> int:
    return max(least, int(period))


def _stretches(values: Sequence[Optional[float]], work) -> Series:
    """``work`` on every unbroken stretch of numbers; ``None`` stays ``None``."""
    if None not in values:
        return work(values)
    out: Series = [None] * len(values)
    start = None
    for i in range(len(values) + 1):
        here = i < len(values) and values[i] is not None
        if here and start is None:
            start = i
        elif not here and start is not None:
            out[start:i] = work(values[start:i])
            start = None
    return out


def _each(work, *series) -> Series:
    """``work`` on the values of one candle, ``None`` when one of them is."""
    return [None if None in row else work(*row) for row in zip(*series)]


def volumes(candles: Sequence[dict]) -> List[float]:
    """The volume of every candle, 0.0 where the source gave none."""
    return [c.get("volume") or 0.0 for c in candles]


def typical(candles: Sequence[dict]) -> List[float]:
    """The typical price: (high + low + close) / 3."""
    return [(c["high"] + c["low"] + c["close"]) / 3 for c in candles]


def true_range(candles: Sequence[dict]) -> List[float]:
    """The range of a candle with the jump from the last close in it. The first is high - low."""
    out = [c["high"] - c["low"] for c in candles[:1]]
    for before, c in zip(candles, candles[1:]):
        close = before["close"]
        out.append(max(c["high"], close) - min(c["low"], close))
    return out


# ---- moving averages

def _wma(values: Sequence[float], n: int) -> Series:
    out: Series = [None] * len(values)
    weights, total = range(1, n + 1), n * (n + 1) / 2
    for i in range(n - 1, len(values)):
        out[i] = sum(map(mul, weights, values[i - n + 1 : i + 1])) / total
    return out


def wma(values: Sequence[Optional[float]], period: int) -> Series:
    """Weighted average: the newest value counts ``period`` times, the oldest once."""
    n = _n(period)
    return _stretches(values, lambda v: _wma(v, n))


def _rma(values: Sequence[float], n: int) -> Series:
    out: Series = [None] * len(values)
    if len(values) >= n:
        prev = out[n - 1] = sum(values[:n]) / n
        for i in range(n, len(values)):
            prev = out[i] = (prev * (n - 1) + values[i]) / n
    return out


def smooth(values: Sequence[Optional[float]], period: int, kind: str = "ema") -> Series:
    """An average of another tool's line: "ema", "sma", "wma" or "rma" (Wilder's). ``None`` in it is fine."""
    work = {"ema": ema, "sma": sma, "wma": _wma, "rma": _rma}[kind]
    n = _n(period)
    return _stretches(values, lambda v: work(v, n))


def dema(values: Sequence[Optional[float]], period: int) -> Series:
    """Double EMA: 2 x EMA - EMA of EMA. Reacts sooner than an EMA."""
    one = smooth(values, period)
    return _each(lambda a, b: 2 * a - b, one, smooth(one, period))


def tema(values: Sequence[Optional[float]], period: int) -> Series:
    """Triple EMA: 3 x EMA - 3 x EMA of EMA + EMA of that. Reacts sooner still."""
    one = smooth(values, period)
    two = smooth(one, period)
    return _each(lambda a, b, c: 3 * a - 3 * b + c, one, two, smooth(two, period))


def hma(values: Sequence[Optional[float]], period: int) -> Series:
    """Hull average: WMA over sqrt(period) of 2 x WMA(period / 2) - WMA(period). Smooth with little lag."""
    n = _n(period, 2)
    raw = _each(lambda half, full: 2 * half - full, wma(values, n // 2), wma(values, n))
    return wma(raw, int(n ** 0.5))


def kama(values: Sequence[Optional[float]], period: int = 10, fast: int = 2, slow: int = 30) -> Series:
    """Kaufman's adaptive average: quick while price moves straight, nearly still while it chops."""
    n, quick, idle = _n(period), 2 / (_n(fast) + 1), 2 / (_n(slow) + 1)

    def work(v):
        out: Series = [None] * len(v)
        if len(v) >= n:
            prev = out[n - 1] = v[n - 1]
            for i, straight in enumerate(_efficiency(v, n)[n:], n):
                prev = out[i] = prev + (straight * (quick - idle) + idle) ** 2 * (v[i] - prev)
        return out
    return _stretches(values, work)


def vwma(candles: Sequence[dict], period: int, price: str = "close") -> Series:
    """Average price weighted by volume. ``price="typical"`` makes it a rolling VWAP. Plain average without volume."""
    n = _n(period)
    p = typical(candles) if price == "typical" else [c[price] for c in candles]
    vol = volumes(candles)
    out: Series = [None] * len(p)
    for i in range(n - 1, len(p)):
        a, b = p[i - n + 1 : i + 1], vol[i - n + 1 : i + 1]
        total = sum(b)
        out[i] = sum(map(mul, a, b)) / total if total > 0 else sum(a) / n
    return out


def super_smoother(values: Sequence[Optional[float]], period: int = 10) -> Series:
    """Ehlers' two-pole filter: takes out swings shorter than ``period`` with little lag."""
    n = _n(period, 2)
    a = math.exp(-math.sqrt(2) * math.pi / n)
    c2, c3 = 2 * a * math.cos(math.sqrt(2) * math.pi / n), -a * a
    c1 = 1 - c2 - c3

    def work(v):
        out: Series = [None] * len(v)
        one = two = v[0] if len(v) else 0.0
        for i in range(1, len(v)):
            one, two = c1 * (v[i] + v[i - 1]) / 2 + c2 * one + c3 * two, one
            if i >= n - 1:
                out[i] = one
        return out
    return _stretches(values, work)


# ---- statistics

def _mean_dev(v: Sequence[float], n: int):
    """(mean, standard deviation) of every last ``n`` values, rolled forward. A stretch of equal values starts it afresh,
    so a flat price has a deviation of exactly 0."""
    out = [None] * len(v)
    if len(v) < n:
        return out
    mean = sum(v[:n]) / n
    square = sum([(x - mean) ** 2 for x in v[:n]])
    same = 0
    for i, new in enumerate(v):
        same = same + 1 if i and new == v[i - 1] else 1
        if i >= n:
            old, before = v[i - n], mean
            mean += (new - old) / n
            square += (new - old) * (new - mean + old - before)
        if i >= n - 1:
            if same >= n:
                mean, square = new, 0.0
            out[i] = (mean, math.sqrt(square / n) if square > 0 else 0.0)
    return out


def stdev(values: Sequence[Optional[float]], period: int = 20) -> Series:
    """Standard deviation of the last ``period`` values (divided by ``period``)."""
    n = _n(period)
    return _stretches(values, lambda v: [x and x[1] for x in _mean_dev(v, n)])


def zscore(values: Sequence[Optional[float]], period: int = 20) -> Series:
    """How many standard deviations a value is from the average of the last ``period`` (itself included). Flat: 0."""
    n = _n(period)
    return _stretches(values, lambda v: [
        x and ((v[i] - x[0]) / x[1] if x[1] > 1e-12 * abs(x[0]) else 0.0) for i, x in enumerate(_mean_dev(v, n))])


def percentile_rank(values: Sequence[Optional[float]], period: int = 100) -> Series:
    """How many of the ``period`` values BEFORE it a value is above, 0 to 100. An equal one counts half."""
    n = _n(period)

    def work(v):
        out: Series = [None] * len(v)
        ranked = sorted(v[:n])
        for i in range(n, len(v)):
            low, high = bisect_left(ranked, v[i]), bisect_right(ranked, v[i])
            out[i] = 50.0 * (low + high) / n
            del ranked[bisect_left(ranked, v[i - n])]
            insort(ranked, v[i])
        return out
    return _stretches(values, work)


def _fits(v: Sequence[float], n: int):
    """(mean, slope, share explained) of the straight line through every last ``n`` values."""
    spread = n * (n * n - 1) / 12
    steps = [k - (n - 1) / 2 for k in range(n)]
    out = []
    for i, x in enumerate(_mean_dev(v, n)):
        if x is None:
            out.append(None)
            continue
        slope_ = sum(map(mul, steps, v[i - n + 1 : i + 1])) / spread if x[1] else 0.0
        out.append((x[0], slope_, min(1.0, slope_ * slope_ * spread / (n * x[1] * x[1])) if x[1] else 0.0))
    return out


def slope(values: Sequence[Optional[float]], period: int = 20) -> Series:
    """Change per candle of the straight line that fits the last ``period`` values best. Divide by price to compare."""
    n = _n(period, 2)
    return _stretches(values, lambda v: [x and x[1] for x in _fits(v, n)])


def linreg(values: Sequence[Optional[float]], period: int = 20) -> Series:
    """The end point of the straight line that fits the last ``period`` values best."""
    n = _n(period, 2)
    return _stretches(values, lambda v: [x and x[0] + x[1] * (n - 1) / 2 for x in _fits(v, n)])


def r_squared(values: Sequence[Optional[float]], period: int = 20) -> Series:
    """How well a straight line fits the last ``period`` values: 1 is a perfect line, 0 is none."""
    n = _n(period, 2)
    return _stretches(values, lambda v: [x and x[2] for x in _fits(v, n)])


def correlation(a: Sequence[Optional[float]], b: Sequence[Optional[float]], period: int = 20) -> Series:
    """How closely two lists move together over the last ``period`` values, -1 to 1. A flat list gives 0."""
    n = _n(period, 2)
    pairs = [None if x is None or y is None else (x, y) for x, y in zip(a, b)]

    def work(rows):
        x, y = [r[0] for r in rows], [r[1] for r in rows]
        out: Series = [None] * len(rows)
        dx, dy = _mean_dev(x, n), _mean_dev(y, n)
        for i in range(n - 1, len(rows)):
            (mx, sx), (my, sy) = dx[i], dy[i]
            if sx <= 1e-12 * abs(mx) or sy <= 1e-12 * abs(my):
                out[i] = 0.0
                continue
            both = sum([(p - mx) * (q - my) for p, q in rows[i - n + 1 : i + 1]])
            out[i] = max(-1.0, min(1.0, both / (n * sx * sy)))
        return out
    return _stretches(pairs, work)


def _efficiency(v: Sequence[float], n: int) -> Series:
    steps = [0.0] + [abs(y - x) for x, y in zip(v, v[1:])]
    out: Series = [None] * len(v)
    for i in range(n, len(v)):
        walked = sum(steps[i - n + 1 : i + 1])
        out[i] = min(1.0, abs(v[i] - v[i - n]) / walked) if walked else 0.0
    return out


def efficiency_ratio(values: Sequence[Optional[float]], period: int = 10) -> Series:
    """Distance made good over distance walked in ``period`` candles: 1 is a straight move, near 0 is chop."""
    n = _n(period)
    return _stretches(values, lambda v: _efficiency(v, n))


def roc(values: Sequence[Optional[float]], period: int = 10) -> Series:
    """Percent change against ``period`` candles ago. ``None`` when that value was 0."""
    n = _n(period)
    return [None if i < n or values[i] is None or not values[i - n] else 100.0 * (values[i] - values[i - n]) / abs(values[i - n])
            for i in range(len(values))]


def streak(values: Sequence[Optional[float]]) -> List[int]:
    """How many candles in a row it has risen (3) or fallen (-3). An unchanged value gives 0."""
    out = [0] * len(values)
    for i in range(1, len(values)):
        a, b = values[i - 1], values[i]
        if a is not None and b is not None and a != b:
            out[i] = max(out[i - 1], 0) + 1 if b > a else min(out[i - 1], 0) - 1
    return out


# ---- momentum

def macd(values: Sequence[Optional[float]], fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[Series, Series, Series]:
    """(MACD line, signal line, histogram): the gap between two EMAs, its own EMA, and the gap between those."""
    line = _each(lambda a, b: a - b, smooth(values, fast), smooth(values, slow))
    sig = smooth(line, signal)
    return line, sig, _each(lambda a, b: a - b, line, sig)


def _place(candles: Sequence[dict], n: int) -> Series:
    """Where the close sits between the low (0) and the high (100) of the last ``n`` candles."""
    return _each(lambda c, hi, lo: 100.0 * (c - lo) / (hi - lo) if hi > lo else 50.0,
                 closes(candles), highest(highs(candles), n), lowest(lows(candles), n))


def stochastic(candles: Sequence[dict], period: int = 14, k_smooth: int = 3, d_period: int = 3) -> Tuple[Series, Series]:
    """(%K, %D), 0 to 100: where the close sits in the range of ``period`` candles, and its average."""
    k = smooth(_place(candles, _n(period)), k_smooth, "sma")
    return k, smooth(k, d_period, "sma")


def williams_r(candles: Sequence[dict], period: int = 14) -> Series:
    """Williams %R, -100 (at the low of the range) to 0 (at its high)."""
    return [None if v is None else v - 100.0 for v in _place(candles, _n(period))]


def cci(candles: Sequence[dict], period: int = 20) -> Series:
    """Commodity Channel Index: typical price against its average, over 0.015 times the mean distance from it."""
    n, p = _n(period), typical(candles)
    out: Series = [None] * len(p)
    for i in range(n - 1, len(p)):
        w = p[i - n + 1 : i + 1]
        mean = sum(w) / n
        away = sum([abs(x - mean) for x in w]) / n
        out[i] = (p[i] - mean) / (0.015 * away) if away > 1e-12 * abs(mean) else 0.0
    return out


def mfi(candles: Sequence[dict], period: int = 14) -> Series:
    """Money Flow Index, 0 to 100: an RSI of typical price times volume. 50 when nothing traded or moved."""
    n, p, vol = _n(period), typical(candles), volumes(candles)
    up, down = [0.0] * len(p), [0.0] * len(p)
    for i in range(1, len(p)):
        if p[i] > p[i - 1]:
            up[i] = p[i] * vol[i]
        elif p[i] < p[i - 1]:
            down[i] = p[i] * vol[i]
    out: Series = [None] * len(p)
    for i in range(n, len(p)):
        a, b = sum(up[i - n + 1 : i + 1]), sum(down[i - n + 1 : i + 1])
        out[i] = 100.0 * a / (a + b) if a + b > 0 else 50.0
    return out


# ---- trend

def adx(candles: Sequence[dict], period: int = 14) -> Tuple[Series, Series, Series]:
    """(ADX, +DI, -DI), Wilder's: how strong the trend is, and how much of the range was up and down."""
    n, size = _n(period), len(candles)
    strength, plus, minus = [None] * size, [None] * size, [None] * size
    ranges, ups, downs = true_range(candles), [0.0] * size, [0.0] * size
    for i in range(1, size):
        up = candles[i]["high"] - candles[i - 1]["high"]
        down = candles[i - 1]["low"] - candles[i]["low"]
        ups[i] = up if up > down and up > 0 else 0.0
        downs[i] = down if down > up and down > 0 else 0.0
    if size <= n:
        return strength, plus, minus
    tr, pos, neg = sum(ranges[1 : n + 1]), sum(ups[1 : n + 1]), sum(downs[1 : n + 1])
    dx: List[float] = []
    prev = 0.0
    for i in range(n, size):
        if i > n:
            tr, pos, neg = tr - tr / n + ranges[i], pos - pos / n + ups[i], neg - neg / n + downs[i]
        plus[i], minus[i] = (100.0 * pos / tr, 100.0 * neg / tr) if tr > 0 else (0.0, 0.0)
        both = plus[i] + minus[i]
        dx.append(100.0 * abs(plus[i] - minus[i]) / both if both > 0 else 0.0)
        if len(dx) == n:
            prev = strength[i] = sum(dx) / n
        elif len(dx) > n:
            prev = strength[i] = (prev * (n - 1) + dx[-1]) / n
    return strength, plus, minus


def aroon(candles: Sequence[dict], period: int = 25) -> Tuple[Series, Series]:
    """(up, down), 0 to 100: how recent the highest high and the lowest low of ``period`` candles are."""
    n, hi, lo = _n(period), highs(candles), lows(candles)
    up: Series = [None] * len(hi)
    down: Series = [None] * len(hi)
    for i in range(n, len(hi)):
        a, b = hi[i - n : i + 1][::-1], lo[i - n : i + 1][::-1]
        up[i], down[i] = 100.0 * (n - a.index(max(a))) / n, 100.0 * (n - b.index(min(b))) / n
    return up, down


def supertrend(candles: Sequence[dict], period: int = 10, multiplier: float = 3.0) -> Tuple[Series, Series]:
    """(line, direction): a stop line ``multiplier`` ATRs from the middle of the candle; direction 1 is up, -1 is down."""
    line: Series = [None] * len(candles)
    way: Series = [None] * len(candles)
    top = bottom = None
    now = 1
    for i, a in enumerate(atr_active(candles, _n(period))):
        if a is None:
            continue
        c, before = candles[i], candles[i - 1]["close"]
        middle = (c["high"] + c["low"]) / 2
        high, low = middle + multiplier * a, middle - multiplier * a
        if top is None:
            now = 1 if c["close"] >= middle else -1
            top, bottom = high, low
        else:
            top = high if high < top or before > top else top
            bottom = low if low > bottom or before < bottom else bottom
            if now > 0 and c["close"] < bottom:
                now = -1
            elif now < 0 and c["close"] > top:
                now = 1
        line[i], way[i] = (bottom if now > 0 else top), now
    return line, way


def parabolic_sar(candles: Sequence[dict], step: float = 0.02, most: float = 0.2) -> Tuple[Series, Series]:
    """(dots, direction), Wilder's stop and reverse: a stop that speeds up as the trend goes on; direction 1 up, -1 down."""
    dots: Series = [None] * len(candles)
    way: Series = [None] * len(candles)
    if len(candles) < 2:
        return dots, way
    a, b = candles[0], candles[1]
    now = 1 if b["close"] >= a["close"] else -1
    sar = a["low"] if now > 0 else a["high"]
    far = max(a["high"], b["high"]) if now > 0 else min(a["low"], b["low"])
    speed = step
    dots[1], way[1] = sar, now
    for i in range(2, len(candles)):
        c, one, two = candles[i], candles[i - 1], candles[i - 2]
        sar += speed * (far - sar)
        if now > 0:
            sar = min(sar, one["low"], two["low"])
            if c["low"] < sar:
                now, sar, far, speed = -1, max(far, c["high"]), c["low"], step
            elif c["high"] > far:
                far, speed = c["high"], min(speed + step, most)
        else:
            sar = max(sar, one["high"], two["high"])
            if c["high"] > sar:
                now, sar, far, speed = 1, min(far, c["low"]), c["high"], step
            elif c["low"] < far:
                far, speed = c["low"], min(speed + step, most)
        dots[i], way[i] = sar, now
    return dots, way


def ichimoku(candles: Sequence[dict], conversion: int = 9, base: int = 26, span: int = 52) -> Tuple[Series, Series, Series, Series]:
    """(conversion, base, cloud A, cloud B). The cloud is the one drawn under this candle: worked out ``base`` candles ago."""
    hi, lo, shift = highs(candles), lows(candles), _n(base)

    def middle(n):
        return _each(lambda a, b: (a + b) / 2, highest(hi, _n(n)), lowest(lo, _n(n)))
    quick, idle = middle(conversion), middle(base)
    ahead_a, ahead_b = _each(lambda a, b: (a + b) / 2, quick, idle), middle(span)
    late: Series = [None] * shift
    return quick, idle, (late + ahead_a)[: len(hi)], (late + ahead_b)[: len(hi)]


def heikin_ashi(candles: Sequence[dict]) -> List[dict]:
    """Averaged candles that show a trend more calmly. Not real prices: never use them for an entry, a stop or a target."""
    out: List[dict] = []
    for c in candles:
        close = (c["open"] + c["high"] + c["low"] + c["close"]) / 4
        start = (out[-1]["open"] + out[-1]["close"]) / 2 if out else (c["open"] + c["close"]) / 2
        out.append({**c, "open": start, "high": max(c["high"], start, close), "low": min(c["low"], start, close), "close": close})
    return out


# ---- volume

def obv(candles: Sequence[dict]) -> List[float]:
    """On-Balance Volume: adds the volume of a candle that closed higher, takes off that of one that closed lower."""
    out: List[float] = []
    for i, v in enumerate(volumes(candles)):
        change = candles[i]["close"] - candles[i - 1]["close"] if i else 0.0
        out.append((out[-1] if out else 0.0) + (v if change > 0 else -v if change < 0 else 0.0))
    return out


def cmf(candles: Sequence[dict], period: int = 20) -> Series:
    """Chaikin Money Flow, -1 to 1: volume weighted by where each candle closed in its own range."""
    n, vol = _n(period), volumes(candles)
    flow = [v * (2 * c["close"] - c["high"] - c["low"]) / (c["high"] - c["low"]) if c["high"] > c["low"] else 0.0
            for c, v in zip(candles, vol)]
    out: Series = [None] * len(vol)
    for i in range(n - 1, len(vol)):
        total = sum(vol[i - n + 1 : i + 1])
        out[i] = sum(flow[i - n + 1 : i + 1]) / total if total > 0 else 0.0
    return out


def volume_zscore(candles: Sequence[dict], period: int = 20) -> Series:
    """How unusual this candle's volume is against the ``period`` candles BEFORE it, in standard deviations."""
    n, vol = _n(period), volumes(candles)
    before = _mean_dev(vol, n)
    return [None if i < n else (vol[i] - before[i - 1][0]) / before[i - 1][1] if before[i - 1][1] > 1e-12 * before[i - 1][0] else 0.0
            for i in range(len(vol))]


# ---- bands and volatility

def bollinger(values: Sequence[Optional[float]], period: int = 20, width: float = 2.0) -> Tuple[Series, Series, Series]:
    """(middle, upper, lower): the average, and ``width`` standard deviations above and below it."""
    n = _n(period)
    middle, dev = smooth(values, n, "sma"), stdev(values, n)
    return middle, _each(lambda m, s: m + width * s, middle, dev), _each(lambda m, s: m - width * s, middle, dev)


def keltner(candles: Sequence[dict], period: int = 20, multiplier: float = 2.0, atr_period: int = 10) -> Tuple[Series, Series, Series]:
    """(middle, upper, lower): an EMA of the close, and ``multiplier`` ATRs above and below it."""
    middle, a = ema(closes(candles), _n(period)), atr_active(candles, _n(atr_period))
    return (middle, _each(lambda m, r: m + multiplier * r, middle, a), _each(lambda m, r: m - multiplier * r, middle, a))


def donchian(candles: Sequence[dict], period: int = 20) -> Tuple[Series, Series, Series]:
    """(middle, upper, lower) of the last ``period`` candles, this one included: for a breakout compare with the value before."""
    top, bottom = highest(highs(candles), _n(period)), lowest(lows(candles), _n(period))
    return _each(lambda a, b: (a + b) / 2, top, bottom), top, bottom


def choppiness(candles: Sequence[dict], period: int = 14) -> Series:
    """Choppiness Index, 0 to 100: high (above 62) is sideways, low (below 38) is trending. Flat: 100."""
    n, ranges, hi, lo = _n(period, 2), true_range(candles), highs(candles), lows(candles)
    out: Series = [None] * len(hi)
    for i in range(n, len(hi)):
        a = i - n + 1
        span = max(hi[a : i + 1]) - min(lo[a : i + 1])
        out[i] = min(100.0, 100.0 * math.log10(sum(ranges[a : i + 1]) / span) / math.log10(n)) if span > 0 else 100.0
    return out


def realised_vol(candles: Sequence[dict], period: int = 20, kind: str = "close") -> Series:
    """Volatility per candle as a share of price (0.02 = 2%). kind: "close", "parkinson", "garman_klass", "rogers_satchell",
    "yang_zhang" (the last four use the whole candle, so they need fewer of them)."""
    if kind not in ("close", "parkinson", "garman_klass", "rogers_satchell", "yang_zhang"):
        raise ValueError(f"realised_vol: unknown kind {kind}")
    n, size = _n(period, 2), len(candles)

    def ln(a, b):
        return math.log(a / b) if a > 0 and b > 0 else 0.0
    out: Series = [None] * size
    jump = [ln(c["close" if kind == "close" else "open"], b["close"]) for b, c in zip(candles, candles[1:])]
    if kind == "close":
        return [None, *stdev(jump, n)][:size]
    if kind == "parkinson":
        part = [ln(c["high"], c["low"]) ** 2 / (4 * math.log(2)) for c in candles]
    elif kind == "garman_klass":
        part = [ln(c["high"], c["low"]) ** 2 / 2 - (2 * math.log(2) - 1) * ln(c["close"], c["open"]) ** 2 for c in candles]
    else:
        part = [ln(c["high"], c["close"]) * ln(c["high"], c["open"]) + ln(c["low"], c["close"]) * ln(c["low"], c["open"])
                for c in candles]
    if kind != "yang_zhang":
        return [None if i < n - 1 else math.sqrt(max(sum(part[i - n + 1 : i + 1]) / n, 0.0)) for i in range(size)]
    body = _mean_dev([ln(c["close"], c["open"]) for c in candles], n)
    night = _mean_dev(jump, n)
    k = 0.34 / (1.34 + (n + 1) / (n - 1))
    for i in range(n, size):
        share = n / (n - 1)          # both variances divide by n - 1 in the published formula
        out[i] = math.sqrt(max(share * night[i - 1][1] ** 2 + k * share * body[i][1] ** 2
                               + (1 - k) * sum(part[i - n + 1 : i + 1]) / n, 0.0))
    return out


# ---- time: days, weeks and larger candles. All hours are UTC, a week starts on Monday.

def _date(day: int) -> Tuple[int, int, int]:
    """(year, month, day of the month) of a day counted from 1 January 1970."""
    z = day + 719_468
    era, doe = z // 146_097, z % 146_097
    yoe = (doe - doe // 1460 + doe // 36_524 - doe // 146_096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    month = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (month <= 2), month, doy - (153 * mp + 2) // 5 + 1


def calendar(candles: Sequence[dict]) -> List[dict]:
    """When each candle opened, UTC: {"hour", "weekday" (Monday 0), "day", "days_left" (in the month), "month", "year"}."""
    out: List[dict] = []
    seen = {}
    for c in candles:
        n = c["ts"] // _DAY
        if n not in seen:
            year, month, day = _date(n)
            length = 31 if month in (1, 3, 5, 7, 8, 10, 12) else 30 if month != 2 else \
                29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28
            seen[n] = {"weekday": (n + 3) % 7, "day": day, "days_left": length - day, "month": month, "year": year}
        out.append({"hour": c["ts"] % _DAY // _HOUR, **seen[n]})
    return out


def _groups(candles: Sequence[dict], key, starts) -> List[dict]:
    """Candles put together by ``key``: [{"open", "high", "low", "close", "volume", "ts", "first", "last"}]. The first group is
    left out unless it was seen from its start."""
    out: List[dict] = []
    now = object()
    for i, c in enumerate(candles):
        k = key(c["ts"])
        if k != now:
            now = k
            out.append({"ts": c["ts"], "open": c["open"], "high": c["high"], "low": c["low"], "close": c["close"],
                        "volume": 0.0, "first": i, "last": i})
        g = out[-1]
        g["high"], g["low"] = max(g["high"], c["high"]), min(g["low"], c["low"])
        g["close"], g["last"], g["volume"] = c["close"], i, g["volume"] + (c.get("volume") or 0.0)
    return out[1:] if out and not starts(candles[0]["ts"]) else out


def _period(period: str):
    if period == "day":
        return (lambda ts: ts // _DAY), (lambda ts: ts % _DAY == 0)
    if period == "week":
        return (lambda ts: (ts + 3 * _DAY) // _WEEK), (lambda ts: (ts + 3 * _DAY) % _WEEK == 0)
    if period == "month":
        return (lambda ts: _date(ts // _DAY)[:2]), (lambda ts: ts % _DAY == 0 and _date(ts // _DAY)[2] == 1)
    raise ValueError(f"unknown period {period}: use day, week or month")


def period_levels(candles: Sequence[dict], period: str = "day") -> List[Optional[dict]]:
    """The "day", "week" or "month" so far and the one before: {"open", "high", "low", "prev_open", "prev_high", "prev_low",
    "prev_close"}. ``None`` until one whole period has been seen."""
    out: List[Optional[dict]] = [None] * len(candles)
    groups = _groups(candles, *_period(period))
    for before, g in zip(groups, groups[1:]):
        hi, lo = float("-inf"), float("inf")
        for i in range(g["first"], g["last"] + 1):
            hi, lo = max(hi, candles[i]["high"]), min(lo, candles[i]["low"])
            out[i] = {"open": g["open"], "high": hi, "low": lo, "prev_open": before["open"], "prev_high": before["high"],
                      "prev_low": before["low"], "prev_close": before["close"]}
    return out


def pivot_levels(candles: Sequence[dict], period: str = "day", kind: str = "floor") -> List[Optional[dict]]:
    """Levels from the period before: {"p", "r1", "r2", "r3", "s1", "s2", "s3"}. kind: "floor", "fibonacci", "camarilla", "woodie"."""
    if kind not in ("floor", "fibonacci", "camarilla", "woodie"):
        raise ValueError(f"pivot_levels: unknown kind {kind}")
    out: List[Optional[dict]] = []
    for lv in period_levels(candles, period):
        if lv is None:
            out.append(None)
            continue
        h, l, c = lv["prev_high"], lv["prev_low"], lv["prev_close"]
        r, p = h - l, (h + l + c) / 3 if kind != "woodie" else (h + l + 2 * c) / 4
        if kind in ("floor", "woodie"):
            up, down = (2 * p - l, p + r, h + 2 * (p - l)), (2 * p - h, p - r, l - 2 * (h - p))
        else:
            base = p if kind == "fibonacci" else c
            sizes = (0.382, 0.618, 1.0) if kind == "fibonacci" else (1.1 / 12, 1.1 / 6, 1.1 / 4)
            up, down = tuple(base + r * s for s in sizes), tuple(base - r * s for s in sizes)
        out.append({"p": p, "r1": up[0], "r2": up[1], "r3": up[2], "s1": down[0], "s2": down[1], "s3": down[2]})
    return out


def _ends(candles: Sequence[dict]) -> List[Optional[int]]:
    """When each candle closed. ``None`` until its length is known: the smallest step so far, once it was seen twice (one step
    alone may be a hole in the prices)."""
    step, times, out = 0, 0, []
    for i, c in enumerate(candles):
        gap = c["ts"] - candles[i - 1]["ts"] if i else 0
        if i and (not step or gap < step):
            step, times = gap, 1
        elif i and gap == step:
            times += 1
        out.append(c["ts"] + step if times > 1 else None)
    return out


def session_range(candles: Sequence[dict], start_hour: int, end_hour: int) -> List[Optional[dict]]:
    """The last FINISHED session between two UTC hours, on every candle: {"open", "high", "low", "close", "ago"} (candles since it
    ended, 0 on its last). Needs candles that fit in the session, so 4h or smaller."""
    long = (int(end_hour) - int(start_hour)) % 24 * _HOUR or _DAY
    out: List[Optional[dict]] = []
    now = done = None
    for i, (c, end) in enumerate(zip(candles, _ends(candles))):
        if end is None:
            out.append(None)
            continue
        began = c["ts"] - (c["ts"] - int(start_hour) * _HOUR) % _DAY
        if now and now["began"] != began:
            done, now = (now if now["whole"] else done), None
        if c["ts"] < began + long and end <= began + long:          # the candle lies in the session
            if now is None:
                now = {"began": began, "whole": c["ts"] == began, "open": c["open"], "high": c["high"], "low": c["low"]}
            now["high"], now["low"] = max(now["high"], c["high"]), min(now["low"], c["low"])
            now["close"], now["i"] = c["close"], i
        if now and end >= began + long:
            done, now = (now if now["whole"] else done), None
        out.append(done and {**{k: done[k] for k in ("open", "high", "low", "close")}, "ago": i - done["i"]})
    return out


def higher_candles(candles: Sequence[dict], hours: int) -> List[dict]:
    """FINISHED larger candles (24 a day, 168 a week from Monday), oldest first, each with "i", the candle that finished it."""
    size = _n(hours) * _HOUR
    off = 3 * _DAY if size % _WEEK == 0 else 0
    groups = _groups(candles, lambda ts: (ts + off) // size, lambda ts: (ts + off) % size == 0)
    ends = _ends(candles)
    out: List[dict] = []
    for k, g in enumerate(groups):
        over = (ends[g["last"]] or 0) + off >= ((g["ts"] + off) // size + 1) * size
        if over or k + 1 < len(groups):
            out.append({**{x: g[x] for x in ("ts", "open", "high", "low", "close", "volume")}, "i": g["last"] + (not over)})
    return out


# ---- turning points and patterns

def zigzag(candles: Sequence[dict], percent: float = 5.0) -> List[dict]:
    """Turning points followed by a move of ``percent`` the other way: {"i", "ts", "price", "kind", "known_i"}. Before the candle
    ``known_i`` nobody could know it."""
    out: List[dict] = []
    if not candles:
        return out
    top = bottom = 0
    way = 0
    share = abs(percent) / 100
    for i, c in enumerate(candles):
        if way >= 0 and c["high"] > candles[top]["high"]:
            top = i
        if way <= 0 and c["low"] < candles[bottom]["low"]:
            bottom = i
        hi, lo = candles[top]["high"], candles[bottom]["low"]
        if way >= 0 and top < i and c["low"] <= hi * (1 - share):
            out.append({"i": top, "ts": candles[top]["ts"], "price": hi, "kind": "high", "known_i": i})
            way, bottom = -1, i
        elif way <= 0 and bottom < i and c["high"] >= lo * (1 + share):
            out.append({"i": bottom, "ts": candles[bottom]["ts"], "price": lo, "kind": "low", "known_i": i})
            way, top = 1, i
    return out


def divergences(candles: Sequence[dict], values: Sequence[Optional[float]], left: int = 2, right: int = 2, most: int = 60) -> List[dict]:
    """Price and another line disagree at two swings in a row: {"i" (when it is known), "ts", "kind", "hidden", "from_i", "to_i"}.
    Plain bullish: a lower low in price, a higher one in the line. Hidden bullish: the other way round. Bearish: at highs."""
    out: List[dict] = []
    last = {}
    for s in swings(candles, left, right):
        a, last[s["kind"]] = last.get(s["kind"]), s
        if a is None or s["i"] - a["i"] > most or values[a["i"]] is None or values[s["i"]] is None:
            continue
        price, line = s["price"] - a["price"], values[s["i"]] - values[a["i"]]
        if price * line >= 0:
            continue
        low = s["kind"] == "low"
        known = s["i"] + right
        out.append({"i": known, "ts": candles[known]["ts"], "kind": "bullish" if low else "bearish",
                    "hidden": (price > 0) == low, "from_i": a["i"], "to_i": s["i"]})
    return sorted(out, key=lambda d: d["i"])


def candle_patterns(candles: Sequence[dict]) -> List[dict]:
    """Known shapes, each known at the close of candle "i": {"i", "ts", "name", "direction" (1 up, -1 down, 0 undecided)}.
    Names: doji, marubozu, hammer, shooting_star, engulfing, harami, piercing, dark_cloud, tweezer, inside, outside, morning_star,
    evening_star, three_soldiers, three_crows."""
    out: List[dict] = []
    for i, c in enumerate(candles):
        o, h, l, e = c["open"], c["high"], c["low"], c["close"]
        size, body = h - l, abs(e - o)

        def add(name, direction):
            out.append({"i": i, "ts": c["ts"], "name": name, "direction": direction})
        if size <= 0:
            continue
        came = candles[i - 1]["close"] - candles[i - 6]["close"] if i >= 6 else 0.0     # the five candles before it
        top, bottom = h - max(o, e), min(o, e) - l
        if body <= 0.1 * size:
            add("doji", 0)
        elif body >= 0.95 * size:
            add("marubozu", 1 if e > o else -1)
        if body <= size / 3 and bottom >= 2 * body and bottom >= 0.6 * size and top <= 0.15 * size and came < 0:
            add("hammer", 1)
        if body <= size / 3 and top >= 2 * body and top >= 0.6 * size and bottom <= 0.15 * size and came > 0:
            add("shooting_star", -1)
        if i < 1:
            continue
        p = candles[i - 1]
        po, ph, pl, pe = p["open"], p["high"], p["low"], p["close"]
        before = abs(pe - po)
        if h < ph and l > pl:
            add("inside", 0)
        elif h > ph and l < pl:
            add("outside", 1 if e > o else -1 if e < o else 0)
        if body and before and (e > o) != (pe > po):
            up = 1 if e > o else -1
            if body > before and min(o, e) <= min(po, pe) and max(o, e) >= max(po, pe):
                add("engulfing", up)
            elif body < before / 2 and min(o, e) >= min(po, pe) and max(o, e) <= max(po, pe):
                add("harami", up)
            elif before >= 0.5 * (ph - pl) and up > 0 and o <= pe and (po + pe) / 2 < e < po:
                add("piercing", 1)
            elif before >= 0.5 * (ph - pl) and up < 0 and o >= pe and po < e < (po + pe) / 2:
                add("dark_cloud", -1)
            if up > 0 and came < 0 and abs(l - pl) <= 0.05 * size:
                add("tweezer", 1)
            elif up < 0 and came > 0 and abs(h - ph) <= 0.05 * size:
                add("tweezer", -1)
        if i < 2:
            continue
        q = candles[i - 2]
        first = q["close"] - q["open"]
        if abs(first) >= 0.5 * (q["high"] - q["low"]) > 0 and before <= 0.3 * abs(first) and body >= 0.5 * size:
            if first < 0 < e - o and max(po, pe) <= (q["open"] + q["close"]) / 2 < e:
                add("morning_star", 1)
            elif first > 0 > e - o and min(po, pe) >= (q["open"] + q["close"]) / 2 > e:
                add("evening_star", -1)
        three = (q, p, c)
        for name, up in (("three_soldiers", 1), ("three_crows", -1)):
            if all((x["close"] - x["open"]) * up >= 0.5 * (x["high"] - x["low"]) > 0 for x in three) \
                    and (pe - q["close"]) * up > 0 and (e - pe) * up > 0:
                add(name, up)
    return out
