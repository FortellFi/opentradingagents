"""Does a backtest show a real edge, or does it only look like one?

Three report-only checks, each built from numbers the backtest already has. None of
them changes a verdict or a pass rule: they sit next to the result and give it context.

* ``break_even`` -- the win rate the strategy needs just to cover its costs, next to the
  win rate it actually got. A strategy can win most of its trades and still lose money if
  the few losses are large, and it can win less than half and still make money. The gap
  between the two is the honest headroom.
* ``buy_and_hold`` -- what the same money would have done sitting in the market over the
  same window, paying the same costs once. A strategy that trades all year to match what
  one buy would have earned has no edge over doing nothing.
* ``bad_luck`` -- the strategy's own trades, re-drawn in a different order two thousand
  times, to show how much of the headline result is the order the trades happened to come
  in. The median and the one-in-twenty worst outcome bracket what luck alone can move.

Pure standard library (``random`` only), so the core stays stdlib plus PyYAML.
"""
import random
from typing import Dict, List, Optional

#: Fixed so a bootstrap is reproducible: the same trades give the same range every time.
BOOTSTRAP_SEED = 1_234_567
BOOTSTRAP_RUNS = 2000


def _trade_returns(trades: List[dict]) -> List[float]:
    """Each closed trade's net result as a fraction of its own notional at entry.

    ``pnl / (entry * qty)``. The engine's ``pnl`` is already net of fees and slippage, so
    these are after-cost returns. A trade with no notional on record is dropped."""
    out = []
    for t in trades:
        notional = (t.get("entry") or 0.0) * (t.get("qty") or 0.0)
        if notional:
            out.append(t["pnl"] / notional)
    return out


def break_even(trades: List[dict], fee_bps: float, slippage_bps: float) -> Optional[Dict]:
    """The win rate needed to break even after costs, beside the actual win rate.

    Working in per-trade returns (fractions of the notional traded):

    * ``W`` is the average winning trade's return, gross of the round-trip cost.
    * ``L`` is the average losing trade's return as a positive magnitude, gross of cost.
    * ``c`` is the round-trip cost: fee plus slippage, charged on both the entry and the
      exit, so ``c = 2 * (fee_bps + slippage_bps) / 10_000``.

    An average trade breaks even when ``p * W - (1 - p) * L - c = 0``. Solving for the win
    rate ``p``::

        p_be = (L + c) / (W + L)

    The engine's recorded ``pnl`` is net of cost, so a winner's gross return is its net
    return plus ``c`` and a loser's gross magnitude is its net magnitude minus ``c``; ``W``
    and ``L`` are reported on that gross basis so the formula above reads straight off them.

    Returns None when there are no trades with a notional to measure, so a run with nothing
    to say shows nothing rather than a made-up number."""
    rets = _trade_returns(trades)
    if not rets:
        return None
    wins = [r for r in rets if r > 0]
    losses = [-r for r in rets if r <= 0]
    c = 2 * (fee_bps + slippage_bps) / 10_000
    w_net = sum(wins) / len(wins) if wins else 0.0
    l_net = sum(losses) / len(losses) if losses else 0.0
    w_gross = w_net + c       # a winner's gross return is its net return plus the cost it paid
    l_gross = l_net - c       # a loser's gross magnitude is its net magnitude less that cost
    denom = w_gross + l_gross
    if denom <= 0:
        return None
    needed = (l_gross + c) / denom
    actual = len(wins) / len(rets)
    return {
        "avg_win": round(w_gross, 6),
        "avg_loss": round(l_gross, 6),
        "round_trip_cost": round(c, 6),
        "win_rate_needed": round(needed, 4),
        "win_rate_actual": round(actual, 4),
        "margin": round(actual - needed, 4),
    }


def _curve_stats(entry: float, closes: List[float], exit_: float, start: float) -> Dict:
    """Mark a fully-invested long to market over ``closes`` and report its return and worst
    drop. ``entry`` and ``exit_`` are the fills already charged their side of the cost."""
    qty = start / entry
    fee_paid = start - qty * entry        # whatever the entry fill cost above the stake
    peak = start
    max_dd = 0.0
    for px in closes:
        value = qty * px - fee_paid
        peak = max(peak, value)
        if peak > 0:
            max_dd = max(max_dd, (peak - value) / peak)
    final = qty * exit_ - fee_paid
    peak = max(peak, final)
    if peak > 0:
        max_dd = max(max_dd, (peak - final) / peak)
    return {"return_pct": round((final - start) / start * 100, 2),
            "max_drawdown_pct": round(max_dd * 100, 2)}


def _ratio(ret: float, dd: float) -> Optional[float]:
    """Return per unit of worst drop: ``return_pct / max_drawdown_pct``. None when the drop
    is zero, so a line with nothing to divide by shows nothing rather than infinity."""
    return round(ret / dd, 2) if dd and dd > 0 else None


def buy_and_hold(candles: List[dict], fee_bps: float, slippage_bps: float,
                 start: float, strategy_return_pct: float,
                 strategy_max_drawdown_pct: float) -> Optional[Dict]:
    """What one buy-and-hold of the same market over the same window would have done.

    One entry at the first bar's open and one exit at the last bar's close, both paying the
    same fee and slippage the strategy pays. Reports the baseline's return and worst drop.

    Two comparisons, because the raw one is not like for like: buy-and-hold is fully
    invested the whole window, while the strategy risks only a fraction of equity per trade,
    so a bigger raw return usually comes with a far bigger drop.

    * ``edge_pct`` is the raw return gap, ``strategy return - baseline return``. Kept, but
      read it next to the two worst-drop numbers, not on its own.
    * ``return_per_drawdown`` and ``baseline_return_per_drawdown`` put each side on the same
      footing: points of return earned per point of worst drop. The higher one is the better
      deal per unit of risk taken.
    * ``baseline_scaled_return_pct`` is the baseline's return rescaled to the strategy's own
      worst drop (``baseline_return * strategy_drop / baseline_drop``), and
      ``risk_adjusted_edge_pct`` is ``strategy return - baseline_scaled_return``: the edge
      once both are taking the same amount of drawdown.

    Returns None with fewer than two bars."""
    if len(candles) < 2:
        return None
    slip = slippage_bps / 10_000
    fee = fee_bps / 10_000
    buy = candles[0]["open"] * (1 + slip)
    sell = candles[-1]["close"] * (1 - slip)
    qty = start / buy
    entry_fee = buy * qty * fee
    exit_fee = sell * qty * fee
    # fold the exit fee into the exit fill so the shared curve helper charges both sides
    stats = _curve_stats(buy + entry_fee / qty, [c["close"] for c in candles[:-1]],
                         sell - exit_fee / qty, start)
    bh_ret, bh_dd = stats["return_pct"], stats["max_drawdown_pct"]
    scaled = round(bh_ret * strategy_max_drawdown_pct / bh_dd, 2) if bh_dd > 0 else None
    return {
        "return_pct": bh_ret,
        "max_drawdown_pct": bh_dd,
        "edge_pct": round(strategy_return_pct - bh_ret, 2),
        "return_per_drawdown": _ratio(strategy_return_pct, strategy_max_drawdown_pct),
        "baseline_return_per_drawdown": _ratio(bh_ret, bh_dd),
        "baseline_scaled_return_pct": scaled,
        "risk_adjusted_edge_pct": None if scaled is None else round(strategy_return_pct - scaled, 2),
    }


def _percentile(sorted_vals: List[float], q: float) -> float:
    """The value at the ``q`` fraction of a sorted list, by nearest rank. ``q`` in [0, 1]."""
    if not sorted_vals:
        return 0.0
    i = min(len(sorted_vals) - 1, max(0, int(round(q * (len(sorted_vals) - 1)))))
    return sorted_vals[i]


def bad_luck(trades: List[dict], start: float, runs: int = BOOTSTRAP_RUNS,
             seed: int = BOOTSTRAP_SEED) -> Optional[Dict]:
    """How much of the headline result is the order the trades came in.

    The strategy's own closed-trade results are resampled with replacement, the same number
    of trades each time, ``runs`` times (default 2000) from a fixed seed so the range is
    reproducible. Each resample is compounded into an equity path from the same starting
    money; its worst drop and its final return are recorded. Reported:

    * ``median_max_drawdown_pct`` and ``worst_max_drawdown_pct`` -- the middle and the
      one-in-twenty worst (95th percentile) worst-drop across the resamples.
    * ``median_return_pct`` and ``worst_return_pct`` -- the middle and the one-in-twenty
      worst (5th percentile) final return.
    * ``share_losing`` -- the fraction of resamples that ended below the starting money.

    Returns None with fewer than two trades: there is nothing to reshuffle."""
    pnls = [t["pnl"] for t in trades]
    if len(pnls) < 2:
        return None
    rng = random.Random(seed)
    n = len(pnls)
    dds: List[float] = []
    rets: List[float] = []
    losing = 0
    for _ in range(runs):
        equity = start
        peak = start
        mdd = 0.0
        for _ in range(n):
            equity += pnls[rng.randrange(n)]
            peak = max(peak, equity)
            if peak > 0:
                mdd = max(mdd, (peak - equity) / peak)
        dds.append(mdd * 100)
        rets.append((equity - start) / start * 100)
        if equity < start:
            losing += 1
    dds.sort()
    rets.sort()
    return {
        "runs": runs,
        "seed": seed,
        "median_max_drawdown_pct": round(_percentile(dds, 0.50), 2),
        "worst_max_drawdown_pct": round(_percentile(dds, 0.95), 2),
        "median_return_pct": round(_percentile(rets, 0.50), 2),
        "worst_return_pct": round(_percentile(rets, 0.05), 2),
        "share_losing": round(losing / runs, 4),
    }
