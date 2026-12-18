"""Honest uncertainty for a handful of trades.

A win rate, a profit factor or an average result read off twenty or thirty trades is a point
estimate standing on very little. Shown bare, it invites a judgement the data cannot support:
"this one wins 47% of the time" when the truth is "somewhere between a third and two thirds,
we cannot yet say which". Every function here turns a count or a list of results into the
range it honestly implies, so the dashboard and the CLI can show the range beside the number
instead of the number alone.

Everything is pure standard library and deterministic: given the same inputs it returns the
same interval, which is what lets the offline tests pin exact values. The one place a method
could be stochastic -- a bootstrap for the mean -- is avoided in favour of the normal
approximation, which needs no seed and is exact to pin.

Conventions:

* proportions are fractions in ``[0, 1]`` (a 47% win rate is ``0.47``), not percents;
* ``z`` is the standard-normal multiplier. ``1.96`` is the usual 95% two-sided value and the
  default everywhere a confidence interval is built;
* a function returns ``None`` when the input cannot support an interval at all (no trades, or
  fewer than two results for a spread), rather than inventing a zero-width one.
"""
import math
from typing import List, Optional, Sequence, Tuple

#: Standard-normal multiplier for a two-sided 95% interval.
Z95 = 1.96

#: The constant in the trades-needed formula, spelled out so the source of each term is on
#: the page. A one-sided test at the 5% level uses ``z = 1.64`` (``1.645`` rounded as the
#: brief writes it); 80% power adds ``z = 0.84``. Their sum, squared, is the sample-size
#: multiplier in ``n ~= (z_alpha + z_beta)^2 * p(1-p) / d^2``.
_TRADES_NEEDED_Z = 1.64 + 0.84


def wilson_interval(wins: int, n: int, z: float = Z95) -> Optional[Tuple[float, float]]:
    """The Wilson score interval for a win rate of ``wins`` out of ``n`` trades.

    Preferred over the textbook ``p +/- z*sqrt(p(1-p)/n)`` because that normal interval
    misbehaves exactly where trading results live: few trades, and rates near 0 or 1, where
    it runs off past 0% or 100% and claims a certainty it has not got. Wilson stays inside
    ``[0, 1]`` by construction and is well behaved for small ``n``.

    Edge cases are handled by the formula itself, not special-cased:

    * ``n == 0`` -> ``None``: no trade, no interval.
    * ``wins == 0`` -> the lower bound is exactly ``0.0`` and the interval is one-sided up.
    * ``wins == n`` -> the upper bound is exactly ``1.0`` and the interval is one-sided down.

    Returns ``(lo, hi)`` as proportions.
    """
    if n <= 0:
        return None
    phat = wins / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (phat + z2 / (2 * n)) / denom
    half = (z / denom) * math.sqrt(phat * (1 - phat) / n + z2 / (4 * n * n))
    lo, hi = center - half, center + half
    # Floating point can leave these a hair outside [0, 1]; the maths keeps them in, so clamp
    # only to undo rounding, never to hide a real excursion.
    return (max(0.0, lo), min(1.0, hi))


def win_rate_phrase(wins: int, n: int, z: float = Z95) -> Optional[str]:
    """A plain sentence for a win rate and its Wilson range, e.g.
    ``"47% (range 30 to 64% after 32 trades)"``.

    The point estimate is rounded to the nearest percent; the range is widened outward (floor
    the low, ceil the high) so the printed bounds never understate the uncertainty the
    interval found. ``None`` when there are no trades to rate.
    """
    if n <= 0:
        return None
    ci = wilson_interval(wins, n, z)
    assert ci is not None  # n > 0 guarantees it
    point = round(wins / n * 100)
    lo = math.floor(ci[0] * 100)
    hi = math.ceil(ci[1] * 100)
    noun = "trade" if n == 1 else "trades"
    return f"{point}% (range {lo} to {hi}% after {n} {noun})"


def mean_interval(values: Sequence[float], z: float = Z95) -> Optional[Tuple[float, float]]:
    """A normal-approximation confidence interval for the mean of ``values``.

    Used for the average result per trade. The interval is ``mean +/- z * (s / sqrt(n))``,
    where ``s`` is the sample standard deviation (``ddof = 1``). ``None`` for fewer than two
    values, because a spread needs at least two points to exist.
    """
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    se = math.sqrt(var) / math.sqrt(n)
    return (mean - z * se, mean + z * se)


def distinguishable_from_zero(values: Sequence[float], z: float = Z95) -> Optional[bool]:
    """Is the average result telling apart from zero, or could the true average be no edge
    at all? ``True`` when the whole confidence interval sits on one side of zero, ``False``
    when it straddles zero, ``None`` when there is not enough to say (fewer than two values).
    """
    ci = mean_interval(values, z)
    if ci is None:
        return None
    lo, hi = ci
    return lo > 0 or hi < 0


def binomial_range(p: float, n: int, z: float = Z95) -> Optional[Tuple[float, float]]:
    """The range of win rates ``n`` trades would land in, by luck alone, if the true rate
    were ``p``. A normal approximation to the binomial proportion: ``p +/- z*sqrt(p(1-p)/n)``,
    clamped to ``[0, 1]``. ``None`` when ``n <= 0``. Returned as proportions.
    """
    if n <= 0:
        return None
    sd = math.sqrt(p * (1 - p) / n)
    return (max(0.0, p - z * sd), min(1.0, p + z * sd))


def compare_to_backtest(wins: int, n: int, backtest_rate: Optional[float],
                        z: float = Z95) -> Optional[dict]:
    """Is a paper or live win rate inside the range the backtest implies for this many trades?

    ``wins`` / ``n`` is what was actually observed; ``backtest_rate`` is the win rate the
    backtest showed. We build the binomial range the backtest rate would produce over ``n``
    trades (see :func:`binomial_range`) and ask where the observed rate falls:

    * ``"within"`` -- indistinguishable from the backtest at this sample size. The honest
      reading: do not call it worse yet, the gap is inside luck.
    * ``"worse"`` -- below the lower bound, so worse than the backtest beyond what this many
      trades could do by chance.
    * ``"better"`` -- above the upper bound.

    ``None`` when there is nothing to compare (no trades, or no backtest rate on record).
    """
    if n <= 0 or backtest_rate is None:
        return None
    rng = binomial_range(backtest_rate, n, z)
    assert rng is not None
    lo, hi = rng
    observed = wins / n
    if observed < lo:
        verdict = "worse"
    elif observed > hi:
        verdict = "better"
    else:
        verdict = "within"
    return {"observed": observed, "lo": lo, "hi": hi, "backtest": backtest_rate,
            "n": n, "verdict": verdict, "inside": verdict == "within"}


def trades_needed(p: float, d: float) -> Optional[int]:
    """Roughly how many trades it takes to tell a win rate of ``p`` apart from one ``d`` away.

    ``n ~= (z_alpha + z_beta)^2 * p(1-p) / d^2`` with ``z_alpha = 1.64`` (one-sided 5%) and
    ``z_beta = 0.84`` (80% power) -- see :data:`_TRADES_NEEDED_Z`. ``p`` is the baseline rate,
    ``d`` the gap to detect, both as proportions. Rounded up to a whole trade. ``None`` when
    the gap is zero or negative, since telling a rate apart from itself takes no end of trades.
    """
    if d <= 0:
        return None
    return math.ceil(_TRADES_NEEDED_Z ** 2 * p * (1 - p) / (d * d))


def trade_uncertainty(trades: List[dict]) -> dict:
    """Bundle the uncertainty fields a metrics block carries, from a list of closed trades.

    Each trade is a dict with a numeric ``pnl``. Returns the win-rate interval and phrase, the
    average result per trade with its interval, and whether that average is distinguishable
    from zero -- all keyed for the dashboard and CLI to read. Empty or missing fields come
    back as ``None`` rather than a fabricated zero, so a row that has not traded says nothing
    rather than something false.
    """
    n = len(trades)
    wins = sum(1 for t in trades if t["pnl"] > 0)
    pnls = [t["pnl"] for t in trades]
    ci = wilson_interval(wins, n)
    avg_ci = mean_interval(pnls)
    return {
        "wins": wins,
        "win_rate_ci": [round(ci[0], 4), round(ci[1], 4)] if ci else None,
        "win_rate_says": win_rate_phrase(wins, n),
        "avg_pnl": round(sum(pnls) / n, 4) if n else None,
        "avg_pnl_ci": [round(avg_ci[0], 4), round(avg_ci[1], 4)] if avg_ci else None,
        "avg_pnl_distinct": distinguishable_from_zero(pnls),
    }
