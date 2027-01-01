"""Random-entry baseline: does a strategy's ENTRY signal add anything?

A strategy is three things stuck together: when it enters, how it sizes and stops, and when
it leaves. A good return can come from any of them. This module holds the entry rule fixed in
the only way that isolates it -- it throws the entry away and enters at random bars instead,
then manages each trade the same way the real run did. If the real run does no better than a
pile of coin-flip entries with the same stops, the same holding times and the same costs, the
entry timing was not the thing that made the money.

How one random run is built
---------------------------

* **Same shape as the real run.** Each random run makes the same number of trades as the real
  run, with the same long/short split. The sides are the real run's own sides, shuffled.
* **Random entry bars.** Entry bars are drawn uniformly (without replacement when there is
  room) from the tested window.
* **The same stop distance.** Each random trade borrows a real trade's stop distance (as a
  fraction of the entry price) and puts its stop there, so sizing by ``risk_per_trade_pct``
  works out the same way.
* **The same holding times.** Each random trade borrows a real trade's holding time in bars.
  A stop touched inside that window still closes the trade early, exactly as in the backtest.
* **The same costs.** The run's ``fee_bps`` and ``slippage_bps`` are charged on both fills, and the
  same slippage of a stop, funding and loss of a stop at the US open.

Then it does this ``runs`` times from a fixed ``seed`` and reports where the real run's return
and profit factor sit in that cloud: the median random outcome, the 95th percentile, and the
share of random runs that matched or beat the real one. That share is an empirical p-value.

Approximations, stated plainly (see ``APPROXIMATIONS``)
-------------------------------------------------------

This is a baseline, not a second backtester, and it does not re-run the strategy's exit logic
from the forced entry. It reuses what the real trades *did*:

1. **Exits are the realized holding times, not a re-run of the rules.** A real trade that left
   on its target or on an exit signal contributes its holding length; the random trade holds
   that many bars and then closes at the bar's close. So a target that would have been hit at
   a random entry is not modelled -- only the stop is re-applied bar by bar. This tends to
   make the random cloud a touch pessimistic on trades that really exited into a target, which
   is the honest direction for a baseline to err (it does not flatter the real run).
2. **Stop distance and holding time are borrowed per real trade of the same side**, drawn
   independently, not kept as the pair they were on one real trade.
3. **Trades may overlap.** Random entries are not spaced out; each is sized off the running
   equity in entry order, like the single-position engine, but two can occupy the same bars.
4. Entries never land on the final bar, matching the engine (it never fills with nothing left
   to manage).
"""
import random as _random
from typing import Dict, List, Optional

from . import sessions
from .backtest import FUNDING_PERIOD_MS, Settlements, _trade_metrics
from .data import timeframe_ms

#: The honest small print, carried in the result so the CLI and any page show it verbatim.
APPROXIMATIONS = [
    "Exits use each real trade's realized holding time, not a re-run of the strategy's exit "
    "rules; only the stop is re-applied inside that window.",
    "Stop distance and holding time are sampled from real trades of the same side.",
    "Random trades can overlap in time; each is still sized off the running equity in order.",
    "Targets and exit signals are folded into the borrowed holding time, so a target that "
    "would have been hit at a random entry is not modelled.",
]

#: Hard cap so a CLI run can never spin for minutes on a pathological request.
MAX_RUNS = 2000


def _percentile(values: List[float], q: float) -> float:
    """Linear-interpolated percentile (q in 0..100) of an unsorted list."""
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q / 100.0
    lo = int(pos)
    frac = pos - lo
    if lo + 1 >= len(xs):
        return xs[-1]
    return xs[lo] + (xs[lo + 1] - xs[lo]) * frac


def _stop_frac(trade: dict) -> Optional[float]:
    """A real trade's stop distance as a fraction of its entry price.

    Prefers the recorded ``stop``; falls back to recovering it from ``pnl``, ``r`` and ``qty``
    (``risk_usd = pnl / r``) for a run saved before the stop was recorded. None when neither
    works (for example a universe leg, which carries no stop and ``r == 0``)."""
    entry = trade.get("entry")
    if not entry:
        return None
    stop = trade.get("stop")
    if stop is not None:
        frac = abs(entry - stop) / entry
    else:
        r, pnl, qty = trade.get("r"), trade.get("pnl"), trade.get("qty")
        if not r or not qty:
            return None
        frac = abs(pnl / r) / qty / entry
    return frac if 0 < frac < 1 else None


def _hold_bars(trade: dict, tf_ms: int) -> Optional[int]:
    """A real trade's holding time in whole bars (at least 1)."""
    a, b = trade.get("entry_ts"), trade.get("exit_ts")
    if a is None or b is None or tf_ms <= 0:
        return None
    return max(1, round((b - a) / tf_ms))


class HeldFunding:
    """What one unit held long pays in funding, as ``backtest.run`` charges it: at each settlement on
    the candle price nearest it, or a flat rate on the entry price for the time held. Summed once
    over the candles, because a baseline asks for thousands of spans."""

    def __init__(self, candles: List[dict], bar_ms: int, events: Optional[list], funding_bps: float = 0.0):
        self.candles, self.bar_ms = candles, bar_ms
        self.settled = None if events is None else Settlements(events)
        self.per_ms = 0.0 if self.settled else funding_bps / 10_000 / FUNDING_PERIOD_MS
        self.to_open = [0.0]   # paid from the first bar's open up to and at each bar's open
        for a, b in zip(candles, candles[1:]) if self.settled else ():
            end = a["ts"] + bar_ms - 1
            self.to_open.append(self.to_open[-1] + self.settled.between(a["ts"], end)[0] * a["close"]
                                + self.settled.between(end, b["ts"])[0] * b["open"])

    def per_unit(self, e: int, i: int, how: str, entry: float) -> float:
        """From the open of bar ``e`` to an exit in bar ``i``: at its ``open``, ``inside`` it (half way
        through) or at its ``close``."""
        bar = self.candles[i]
        if self.settled is None:
            held = bar["ts"] - self.candles[e]["ts"] + (0 if how == "open" else self.bar_ms)
            return entry * self.per_ms * held
        out = self.to_open[i] - self.to_open[e]
        if how == "inside":
            out += self.settled.between(bar["ts"], bar["ts"] + self.bar_ms // 2)[0] * bar["open"]
        elif how == "close":
            out += self.settled.between(bar["ts"], bar["ts"] + self.bar_ms)[0] * bar["close"]
        return out


def _simulate_trade(candles: List[dict], e: int, side: str, stop_frac: float, hold_bars: int,
                    equity: float, risk: Dict, fee: float, slip: float,
                    funding: Optional["HeldFunding"] = None, stop_slip: Optional[float] = None,
                    open_stop: Optional[Dict] = None) -> Optional[float]:
    """Enter at bar ``e``'s open and manage one trade exactly as the backtester would: size
    by ``risk_per_trade_pct`` against the stop, cap at ``max_leverage``, charge ``fee`` and
    ``slip`` on both fills, stop out inside the holding window, else close at the close of the
    last held bar. Returns the trade pnl, or None if it could not be sized.

    Every cost is the engine's own: a stop slips by ``stop_slip`` (None: like the other fills), one hit
    in the candle that holds the real market's open first loses ``open_stop``
    (``sessions.open_stop_worse``), and ``funding`` is what the time held paid (``HeldFunding``)."""
    d = 1 if side == "long" else -1
    entry_fill = candles[e]["open"] * (1 + d * slip)
    if entry_fill <= 0:
        return None
    stop = entry_fill * (1 - d * stop_frac)       # long: below the entry, short: above it
    dist = abs(entry_fill - stop)
    if dist <= 0:
        return None
    risk_usd = equity * risk["risk_per_trade_pct"] / 100
    qty = min(risk_usd / dist, equity * risk["max_leverage"] / entry_fill)
    if qty <= 0:
        return None
    entry_fee = entry_fill * qty * fee

    s_slip = slip if stop_slip is None else stop_slip

    def booked(exit_price: float, i: int, how: str, at_stop: bool) -> float:
        fill = exit_price * (1 - d * (s_slip if at_stop else slip))
        exit_pnl = (fill - entry_fill) * qty * d - fill * qty * fee
        owed = d * qty * funding.per_unit(e, i, how, entry_fill) if funding is not None else 0.0
        return exit_pnl - entry_fee - owed

    last = min(e + hold_bars - 1, len(candles) - 1)
    for i in range(e, last + 1):
        bar = candles[i]
        if (bar["open"] - stop) * d <= 0:                      # gapped through the stop
            return booked(bar["open"], i, "open", True)
        if (bar["low"] if d == 1 else bar["high"]) * d <= stop * d:
            worse = sessions.open_stop_worse(open_stop, side, stop, dist, bar)
            return booked(stop - d * worse, i, "inside", True)
    return booked(candles[last]["close"], last, "close", False)


def baseline(
    trades: List[dict],
    candles: List[dict],
    risk: Dict,
    timeframe: str,
    *,
    fee_bps: float = 0.0,
    slippage_bps: float = 0.0,
    starting_equity: float = 10_000.0,
    runs: int = 500,
    seed: int = 0,
    real_return_pct: Optional[float] = None,
    real_profit_factor: Optional[float] = None,
    funding_bps: float = 0.0,
    funding_events: Optional[list] = None,
    stop_slippage_bps: Optional[float] = None,
    open_stop: Optional[Dict] = None,
) -> Dict:
    """Compare the real run against ``runs`` random-entry runs. Report-only: it decides no
    pass or fail. ``real_return_pct`` / ``real_profit_factor`` are the real run's own numbers
    (from the backtest) so the comparison uses the engine's figures, not a re-derivation.
    ``funding_events``, else the flat ``funding_bps``, ``stop_slippage_bps`` and ``open_stop`` are the ones
    the real run was charged, so both sides pay every cost.

    Returns a dict with the real numbers, the random median and 95th percentile, the empirical
    p-value (share of random runs matching or beating the real return), one plain sentence and
    the list of approximations. ``skipped`` with a reason instead when it cannot be built."""
    runs = max(1, min(int(runs), MAX_RUNS))
    n = len(trades)
    if n == 0:
        return {"skipped": "the real run made no trades, so there is nothing to compare"}
    if len(candles) < 3:
        return {"skipped": "too few bars to place random entries"}

    tf_ms = timeframe_ms(timeframe)
    # templates: per side, the (stop distance, holding bars) a random trade can borrow
    by_side: Dict[str, List[tuple]] = {"long": [], "short": []}
    for t in trades:
        frac = _stop_frac(t)
        held = _hold_bars(t, tf_ms)
        if frac is None or held is None:
            continue
        by_side.setdefault(t.get("side", "long"), []).append((frac, held))
    pooled = by_side["long"] + by_side["short"]
    if not pooled:
        return {"skipped": "no real trade carried a usable stop distance to reuse"}

    real_sides = [t.get("side", "long") for t in trades]
    longs = real_sides.count("long")
    shorts = n - longs

    fee = fee_bps / 10_000
    slip = slippage_bps / 10_000
    stop_slip = None if stop_slippage_bps is None else stop_slippage_bps / 10_000
    funding = (HeldFunding(candles, tf_ms, funding_events, funding_bps)
               if funding_events is not None or funding_bps else None)
    lo, hi = 0, max(1, len(candles) - 1)          # entries never land on the final bar
    rnd = _random.Random(seed)

    rand_returns: List[float] = []
    rand_pfs: List[float] = []
    for _ in range(runs):
        if n <= hi - lo:
            entries = rnd.sample(range(lo, hi), n)
        else:
            entries = [rnd.randrange(lo, hi) for _ in range(n)]
        sides = list(real_sides)
        rnd.shuffle(sides)
        # process in entry order so compounding matches the single-position engine
        order = sorted(range(n), key=lambda k: entries[k])
        equity = starting_equity
        legs: List[dict] = []
        for k in order:
            side = sides[k]
            pool = by_side.get(side) or pooled
            frac, held = rnd.choice(pool)
            pnl = _simulate_trade(candles, entries[k], side, frac, held, equity, risk, fee, slip,
                                  funding, stop_slip, open_stop)
            if pnl is None:
                continue
            equity += pnl
            legs.append({"pnl": pnl, "r": 0.0})
        m = _trade_metrics(legs, starting_equity)
        rand_returns.append(m["return_pct"])
        if m["profit_factor"] is not None:
            rand_pfs.append(m["profit_factor"])

    real_ret = real_return_pct if real_return_pct is not None else _trade_metrics(
        [{"pnl": t["pnl"], "r": 0.0} for t in trades], starting_equity)["return_pct"]
    beat_or_tied = sum(1 for r in rand_returns if r >= real_ret)
    p_value = beat_or_tied / len(rand_returns)
    beat_pct = round((1 - p_value) * 100)

    out = {
        "runs": runs,
        "seed": seed,
        "trades_per_run": n,
        "sides": {"long": longs, "short": shorts},
        "costs": {"fee_bps": fee_bps, "slippage_bps": slippage_bps,
                  "funding": "settled history" if funding_events is not None else
                  f"a flat {funding_bps:g} bps per 8 h" if funding_bps else "none",
                  **({"stop_slippage_bps": stop_slippage_bps} if stop_slippage_bps is not None else {}),
                  **({"open_stop_extra_r": open_stop["extra_r"]} if open_stop else {})},
        "real": {"return_pct": round(real_ret, 2), "profit_factor": real_profit_factor},
        "random": {
            "return_pct": {
                "median": round(_percentile(rand_returns, 50), 2),
                "p95": round(_percentile(rand_returns, 95), 2),
            },
        },
        "p_value": round(p_value, 4),
        "beat_pct": beat_pct,
        "says": f"The entries beat {beat_pct}% of random entries.",
        "approximations": APPROXIMATIONS,
    }
    if rand_pfs:
        out["random"]["profit_factor"] = {
            "median": round(_percentile(rand_pfs, 50), 3),
            "p95": round(_percentile(rand_pfs, 95), 3),
        }
    return out
