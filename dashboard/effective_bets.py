"""How many truly independent bets a set of positions really is.

Six altcoin longs that all rise and fall with BTC are closer to one or two bets than six.
This module reads the recent returns of each position's market, flips the sign for shorts,
builds the correlation matrix and reduces it to one number: the effective number of
independent bets.

Method (documented, so the number means something)
---------------------------------------------------
We use the **participation ratio of the sign-adjusted return correlation matrix**::

    n_eff = (trace C) ** 2 / trace(C @ C)

For a correlation matrix the diagonal is all ones, so ``trace C = n`` and, because C is
symmetric, ``trace(C @ C)`` is just the sum of every squared entry. So the whole thing is
plain arithmetic, no eigen-decomposition needed::

    n_eff = n ** 2 / sum_ij C_ij ** 2

It is the participation ratio of C's eigenvalues (``(sum lam)^2 / sum lam^2``), a standard
measure of how many dimensions the variance really spreads across. It behaves the way the
intuition wants:

* ``n`` identical, perfectly correlated positions  ->  n_eff = 1  (one bet).
* ``n`` independent positions                      ->  n_eff = n  (n bets).
* a long and a short in the same market            ->  the pair collapses to n_eff = 1 for
  that pair (correlation -1): they are not two independent bets, one offsets the other.

We prefer it to the simpler ``n / (1 + (n - 1) * rho_avg)`` because that formula divides by
zero the moment the average correlation reaches ``-1 / (n - 1)`` (exactly the long/short
offset case), while the participation ratio stays finite and well behaved everywhere.

Everything here is pure standard library. No candle fetching lives in this file: the caller
passes a ``load_returns`` function, so the maths can be tested offline against synthetic
series and the dashboard can wire in its own cached providers.
"""
import math
import time
from typing import Callable, Dict, List, Optional, Tuple

#: fewest aligned return points before a pair's correlation is trusted; below this the pair
#: is treated as unknown (0) rather than a noisy estimate.
MIN_OVERLAP = 20
DEFAULT_TIMEFRAME = "1d"
DEFAULT_BARS = 60
#: recompute no more often than this (seconds); the dashboard warms it in the background.
CACHE_TTL = 180.0

_QUOTES = ("USDT", "USDC", "USD", "PERP", "-PERP", "/USD", "/USDT")


def base_symbol(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC``; a best-effort short name for the sentence only."""
    s = (symbol or "").upper().replace(":", "").strip()
    for q in sorted(_QUOTES, key=len, reverse=True):
        if s.endswith(q) and len(s) > len(q):
            return s[: -len(q)].rstrip("-/")
    return s


def returns_by_ts(candles: List[dict]) -> Dict[int, float]:
    """Log returns keyed by the closing candle's timestamp. Flat or bad bars are skipped."""
    out: Dict[int, float] = {}
    prev: Optional[float] = None
    for c in candles or []:
        try:
            close = float(c["close"])
            ts = int(c["ts"])
        except (KeyError, TypeError, ValueError):
            prev = None
            continue
        if close <= 0:
            prev = None
            continue
        if prev is not None and prev > 0:
            out[ts] = math.log(close / prev)
        prev = close
    return out


def sign_adjust(returns: Dict[int, float], side: str) -> Dict[int, float]:
    """Flip the sign of a short's returns so co-movement reads as direction shared, not price."""
    d = -1.0 if (side or "long").lower() == "short" else 1.0
    return {ts: d * r for ts, r in returns.items()}


def pearson(xs: List[float], ys: List[float]) -> Optional[float]:
    """Pearson correlation, or None when either series has no variance."""
    n = len(xs)
    if n < 2:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    r = sxy / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, r))


def aligned_corr(a: Dict[int, float], b: Dict[int, float],
                 min_overlap: int = MIN_OVERLAP) -> Optional[float]:
    """Correlation of two timestamp->return maps over the timestamps they share. None when
    they overlap on fewer than ``min_overlap`` points or one side is flat."""
    common = sorted(set(a) & set(b))
    if len(common) < min_overlap:
        return None
    return pearson([a[t] for t in common], [b[t] for t in common])


def effective_bets(bets: List[dict], min_overlap: int = MIN_OVERLAP) -> dict:
    """Core maths. ``bets`` is a list of ``{"label", "symbol", "side", "returns"}`` where
    ``returns`` is an already sign-adjusted timestamp->return map. Returns the summary dict
    (without ``missing`` / ``n_positions`` / ``sentence`` padding, which the caller adds)."""
    n = len(bets)
    base = {
        "method": "participation ratio of the sign-adjusted return correlation matrix",
        "n_with_data": n,
        "n_eff": float(n),
        "rho_avg": None,
        "top_pairs": [],
        "points": 0,
    }
    if n <= 1:
        base["n_eff"] = float(n)
        return base

    # pairwise correlations; unknown pairs (too little overlap / flat) count as 0 in n_eff,
    # which biases toward "independent" rather than inventing a correlation.
    corr: Dict[Tuple[int, int], float] = {}
    computed: List[float] = []
    pairs: List[dict] = []
    neighbour_sum = [0.0] * n
    neighbour_cnt = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            r = aligned_corr(bets[i]["returns"], bets[j]["returns"], min_overlap)
            if r is None:
                continue
            corr[(i, j)] = r
            computed.append(r)
            pairs.append({"a": bets[i]["label"], "b": bets[j]["label"], "rho": round(r, 3)})
            for k in (i, j):
                neighbour_sum[k] += abs(r)
                neighbour_cnt[k] += 1

    # n_eff = n^2 / sum_ij C_ij^2, with C symmetric, diagonal 1, off-diagonal the pairwise
    # correlations (unknown -> 0).
    sq = float(n)  # the n diagonal ones
    for r in corr.values():
        sq += 2.0 * r * r
    n_eff = (n * n) / sq if sq > 0 else float(n)
    n_eff = max(1.0, min(float(n), n_eff))

    pairs.sort(key=lambda p: p["rho"], reverse=True)
    points = len(set().union(*[set(b["returns"]) for b in bets])) if bets else 0

    base.update(
        n_eff=round(n_eff, 2),
        rho_avg=round(sum(computed) / len(computed), 3) if computed else None,
        top_pairs=pairs[:3],
        points=points,
        _neighbour=(neighbour_sum, neighbour_cnt),
    )
    return base


def _driver_clause(bets: List[dict], core: dict) -> str:
    """The plain-English tail: a common driver, or that the book is its own thing."""
    n = core["n_with_data"]
    rho = core.get("rho_avg")
    neighbour = core.pop("_neighbour", None)
    if n <= 1 or not neighbour or rho is None:
        return "nothing links them in the window read"
    sums, cnts = neighbour
    avg = [(sums[i] / cnts[i]) if cnts[i] else 0.0 for i in range(n)]
    hub = max(range(n), key=lambda i: avg[i])
    if core["n_eff"] >= 0.8 * n:
        return "they move mostly on their own"
    if rho >= 0.6 and avg[hub] >= 0.6:
        return f"most move with {base_symbol(bets[hub]['symbol'])}"
    if rho is not None and rho < 0:
        return "some offset each other"
    return "they share some common movement"


def summarize(positions: List[dict],
              load_returns: Callable[[dict], Tuple[Optional[Dict[int, float]], Optional[str]]],
              *, min_overlap: int = MIN_OVERLAP) -> dict:
    """Full summary for a set of positions.

    ``positions`` are dicts with at least ``symbol`` and ``side`` (``long`` / ``short``) and
    optionally ``strategy`` / ``connection`` / ``label``. ``load_returns(position)`` returns
    ``(returns_map, source)``; a falsy map means the market's data was missing and that
    position is reported under ``missing`` instead of counting toward the maths.
    """
    bets: List[dict] = []
    missing: List[dict] = []
    for p in positions:
        label = p.get("label") or _label(p)
        try:
            rmap, source = load_returns(p)
        except Exception:  # noqa: BLE001 - a missing market must never break the summary
            rmap, source = None, None
        if not rmap:
            missing.append({"label": label, "symbol": p.get("symbol"), "source": source})
            continue
        side = (p.get("side") or "long").lower()
        bets.append({"label": label, "symbol": p.get("symbol"), "side": side,
                     "returns": sign_adjust(rmap, side)})

    core = effective_bets(bets, min_overlap)
    clause = _driver_clause(bets, core)
    core["missing"] = missing
    core["n_positions"] = len(positions)
    core["computed_at"] = int(time.time())
    core["sentence"] = _sentence(core, clause)
    return core


def _label(p: dict) -> str:
    sym = p.get("symbol") or "?"
    side = (p.get("side") or "long").lower()
    return f"{sym} ({side})"


def _sentence(core: dict, clause: str) -> str:
    n = core["n_with_data"]
    if core["n_positions"] == 0:
        return "No open positions."
    if n == 0:
        return "No market data for the open positions in the window read."
    if n == 1:
        return "1 position; a single bet."
    neff = core["n_eff"]
    tail = f" ({core['n_positions'] - n} had no data)" if core["n_positions"] > n else ""
    return f"{n} positions behave like about {neff:g} independent bets; {clause}.{tail}"
