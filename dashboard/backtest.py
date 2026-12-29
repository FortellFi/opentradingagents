"""Bar-by-bar backtester for the strategy spec.

Rules (kept simple and conservative so results are comparable across strategies):

* ``generate`` sees only closed bars up to bar ``i``; its action fills at the OPEN of bar
  ``i + 1`` (no look-ahead).
* Stops and targets are checked against each bar's high/low. If both are touched in the
  same bar the STOP is assumed to fill first. A gap through the stop fills at the open, and
  so does a gap past the target: venues hold both as trigger orders, which fire on the
  first price beyond them, the open.
* Entries are sized so that hitting the stop loses ``risk_per_trade_pct`` of equity, capped
  at ``max_leverage`` x equity in notional.
* An entry whose target the open has already reached is skipped, as live skips it ("already
  reached the target"), and counted in ``skipped_entries``. Live compares the target with the
  price it reads before it sends the order, so this compares it with the open, before slippage.
* Extra exits (``exits:`` in strategy.md, see ``exits.py``) are checked after the bar's stop
  and target: a time limit closes at the bar's close once the trade has been held that many
  bars, and only if neither the stop nor the target was hit in the bar first. A trailing
  stop is moved at the bar's close from the best close since entry and is in force from the
  next bar, so the bar's own high is never used to tighten the stop it is tested against.
  It only tightens, and a stop it moved that is then hit is labelled ``trailing_stop``.
* Fees and slippage are off by default (``fee_bps`` / ``slippage_bps`` = 0); set them to
  charge every fill.
* Stop exits can slip on their own (``stop_slippage_bps``); left out, they slip like every
  other fill.
* Funding is off by default in this engine; the command line decides what a run is charged
  (``funding.py``). ``funding_events`` are the settlements of the market: a position pays each
  one it was open at. Without them ``funding_bps`` is a flat rate in basis points per 8 hours on
  the position's entry notional, positive meaning longs pay shorts, pro-rated by the time held:
  a bar held through pays for the time until the next bar opens (a 4h bar costs half an 8h
  period, and a hole in the data is still time held). A trade closed inside a bar (stop, target,
  time limit) pays that whole bar; one closed at a bar's open does not pay it. Nothing here
  knows whether a market is a perpetual, so the caller decides: pass 0 for spot.
* A stop hit inside the candle that holds the cash open of the real market behind a 24/7 market (a
  tokenised stock) fills worse than the stop, by ``open_stop`` (``sessions.open_stop``): the price
  jumps when that market opens. Its own cost line, and never past the candle's worst price. A stop
  the candle already opened beyond fills at the open, as above, and pays nothing more. The stop
  slippage comes on top of that worse price, as on every stop. None (every market without such
  hours) runs exactly the code that ran before.
* ``cost_usd`` in the result is what fee, slippage and funding each took, in dollars, and what the
  stops at the open took on a market that has that cost. The numbers they are made of are kept as
  the run goes (``paid``), so another cost of a venue is one more key there and one more line in
  ``_cost_usd``.
* The last ``oos_fraction`` of bars is reported separately as out-of-sample.
* The last ``oos_fraction`` of bars is reported separately as out-of-sample. By default the
  out-of-sample part starts exactly where the in-sample part ends. ``oos_gap_bars`` inserts
  an embargo gap between the two, so a trade opened just before the split cannot leak into
  the out-of-sample numbers. It is opt-in: ``oos_gap_bars=0`` (the default) keeps the old
  numbers unchanged so runs made before this change stay comparable. The out-of-sample block
  always keeps its old keys; ``gap_bars`` and ``split_ts`` are added beside them to record
  the gap, and ``from_ts`` is the real out-of-sample start (the gap end).
* ``walk_forward`` (on by default, ``wf_blocks=0`` to switch off) adds a report, never a
  pass rule: it cuts the history into ``wf_blocks`` consecutive test blocks, each preceded by
  an embargo gap at least as long as the strategy's own typical holding time (measured from
  this run's trades, or ``wf_min_gap_bars`` if that is larger), and reports every block's
  return, worst drop, trade count and profit factor, how many blocks were positive and the
  spread between the best and worst block. Strategies here have no fitting step -- params are
  fixed -- so this does not refit per block. It asks one thing: does the one fixed rule hold
  up in every later block, not whether a refit rule would have.

``run_universe`` is the same engine for a strategy that ranks symbols against each other.
It asks for TARGET WEIGHTS every bar and trades the difference from what is held, so a
weekly rotation simply returns the same weights in between and nothing changes hands.
"""
import bisect
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import edge as edge_mod
from . import deflated as deflated_mod
from . import exits as exits_mod
from . import sessions
from . import stats
from .data import timeframe_ms
from .spec import Strategy

YEAR_MS = 365 * 86_400_000
#: The cost model a saved result was made with. 2: fee, slippage (measured once there are
#: enough fills, stops on their own) and funding at every settlement held. A result without it
#: was made with fee and slippage only, and no funding unless --funding-bps was typed.
COSTS_MODEL = 2
FUNDING_PERIOD_MS = 8 * 3_600_000
DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS
#: Trading days a year on a weekday-only market (US stocks: 252). Used only when the data is
#: too short to measure its own week.
SESSION_DAYS_PER_YEAR = 252


def _window_counts(stamps: List[int], width: int, half_bar: int) -> List[int]:
    """How many bars fall in ``[t, t + width)`` for every bar ``t`` whose window ends inside
    the data. Half a bar of slack keeps the same bar one window later (shifted an hour by a
    clock change) out of the count."""
    end = stamps[-1] + 2 * half_bar
    out, j = [], 0
    for i, t in enumerate(stamps):
        if t + width > end:
            break
        j = max(j, i)
        while j < len(stamps) and stamps[j] < t + width - half_bar:
            j += 1
        out.append(j - i)
    return out


def bars_per_year(stamps: List[int], timeframe: str) -> float:
    """How many bars of ``timeframe`` this market prints in a year, read from its own bar
    times, for annualising the Sharpe.

    A market open every hour of every day (crypto) gets ``365 days / bar``, exactly as before.
    A session market gets fewer: daily stock bars about 252, 1h US-session bars about 7 a
    day on about 252 days. It counts the bars in every 7-day window, then averages the
    windows that hold at least half the usual count, so holidays lower it a little, as they
    should, while a gap in the data or a few missing bars do not. Under a week of data, an
    intraday market that trades only part of each day is taken to trade
    ``SESSION_DAYS_PER_YEAR`` days a year. Weekly and longer bars, and anything too short
    to read, keep ``365 days / bar``. Within 3% of the round-the-clock count reads as
    round-the-clock, so a few missing bars never move a 24/7 market's Sharpe.
    """
    bar = timeframe_ms(timeframe)
    nominal = YEAR_MS / bar
    stamps = sorted(set(stamps))
    if bar >= WEEK_MS or len(stamps) < 2:
        return nominal
    span = stamps[-1] + bar - stamps[0]
    if span >= WEEK_MS:
        counts = _window_counts(stamps, WEEK_MS, bar // 2)
        usual = sorted(counts)[len(counts) // 2]
        kept = [c for c in counts if 2 * c >= usual]
        per_year = sum(kept) / len(kept) * YEAR_MS / WEEK_MS
    elif bar < DAY_MS and span >= DAY_MS:
        counts = sorted(_window_counts(stamps, DAY_MS, bar // 2))
        per_day = counts[len(counts) // 2]
        if per_day >= 0.97 * DAY_MS / bar:
            return nominal
        per_year = per_day * SESSION_DAYS_PER_YEAR
    else:
        return nominal
    return nominal if per_year >= 0.97 * nominal else per_year


def _returns(curve: List[float]) -> List[float]:
    """The per-bar equity-curve returns the Sharpe is measured on (see ``_metrics``)."""
    return [(b - a) / a for a, b in zip(curve, curve[1:]) if a]


def _attach_deflated(result: Dict, curve: List[float], trials: int,
                     trial_variance: Optional[float]) -> None:
    """Add ``trials``, ``deflated_sharpe`` and a ``deflated`` detail block to a run result.

    The probability is computed on the same per-bar returns as the Sharpe, so it reads the
    strategy exactly as the verdict does. Report only: it never changes a metric here.
    """
    rets = _returns(curve)
    trials = max(1, int(trials))
    if len(rets) < 2:
        result["trials"] = trials
        result["deflated_sharpe"] = None
        result["deflated"] = {
            "trials": trials, "deflated_sharpe": None,
            "says": "Too few bars moved to measure a deflated Sharpe yet.",
        }
        return
    d = deflated_mod.from_returns(rets, trials, variance=trial_variance)
    prob = round(d["deflated_sharpe"], 4)
    d = {**d, "deflated_sharpe": prob,
         "sharpe_per_bar": round(d["sharpe_per_bar"], 6),
         "benchmark_sharpe_per_bar": round(d["benchmark_sharpe_per_bar"], 6),
         "skew": round(d["skew"], 4), "kurtosis": round(d["kurtosis"], 4),
         "variance": round(d["variance"], 8),
         "says": deflated_mod.sentence(prob, trials)}
    result["trials"] = trials
    result["deflated_sharpe"] = prob
    result["all"]["deflated_sharpe"] = prob  # so the opt-in verdict rule can read it
    result["deflated"] = d


#: Exit reasons that are a stop order firing: they pay the stop slippage.
STOP_REASONS = frozenset({"stop", "stop_gap", "trailing_stop"})


class Settlements:
    """The settled rates of one market, ``[(settled_ms, rate)]``, summed once so that any span is
    two look-ups. A run asks for thousands of spans over years of hourly rates."""

    def __init__(self, events: Sequence[Tuple[int, float]]):
        rows = sorted((int(t), float(v)) for t, v in events)
        self.times = [t for t, _ in rows]
        self.sums = [0.0]
        for _, v in rows:
            self.sums.append(self.sums[-1] + v)

    def between(self, after_ms: int, upto_ms: int) -> Tuple[float, int]:
        """The sum of the rates in ``(after_ms, upto_ms]``, and how many there were."""
        lo = bisect.bisect_right(self.times, after_ms)
        hi = max(lo, bisect.bisect_right(self.times, upto_ms))
        return self.sums[hi] - self.sums[lo], hi - lo


def _cost_usd(paid: Dict, trades: List[dict], starting_equity: float) -> Dict:
    """What each cost took, in dollars and in percent of the starting equity. Funding is the sum
    over the booked trades (negative: earned); fee and slippage are every fill's. ``open_stop`` is
    there only for a market with hours of its own: what stops at its open lost past the stop, which
    is not in the slippage."""
    out = {"fee": paid["fee"], "slippage": paid["slippage"],
           "funding": sum(t.get("funding_usd") or 0.0 for t in trades),
           **({"open_stop": paid["open_stop"]} if "open_stop" in paid else {})}
    out["total"] = sum(out.values())
    pct = {k: round(v / starting_equity * 100, 3) if starting_equity else None for k, v in out.items()}
    return {**{k: round(v, 2) for k, v in out.items()}, "pct": pct, "funding_settlements": paid["settlements"]}


def run(
    strategy: Strategy,
    candles: List[dict],
    params: Optional[dict] = None,
    starting_equity: float = 10_000.0,
    fee_bps: float = 0.0,
    slippage_bps: float = 0.0,
    oos_fraction: float = 0.3,
    trade_from_ts: Optional[int] = None,
    exits: Optional[Dict] = None,
    funding_bps: float = 0.0,
    trials: int = 1,
    trial_variance: Optional[float] = None,
    holdout_fraction: float = 0.0,
    oos_gap_bars=0,
    wf_blocks: int = 5,
    wf_min_gap_bars: int = 1,
    keep_curve: bool = False,
    entry_gate: Optional[Callable[[int], Optional[Dict]]] = None,
    funding_events: Optional[Sequence[Tuple[int, float]]] = None,
    stop_slippage_bps: Optional[float] = None,
    open_stop: Optional[Dict] = None,
) -> Dict:
    """``funding_events`` (``funding.events_for``) are the settlements of the market,
    ``[(settled_ms, rate)]`` with a positive rate paid by longs. When given, they replace the flat
    ``funding_bps``: a position pays each settlement it was open at (filled before it, closed at
    or after it; a stop or target inside a bar counts as filled half way through the bar), on
    its size times the candle price at that time. None keeps the flat model.

    ``stop_slippage_bps`` is the slippage of a stop exit (stops usually slip more than other
    fills); None charges stops ``slippage_bps`` like every other fill.

    ``open_stop`` (``sessions.open_stop``) is the extra loss of a stop hit in the candle that holds
    the real market's cash open; the result then has it under ``costs.open_stop`` and as a line of
    ``cost_usd``. None charges nothing and adds nothing.

    ``exits`` are the extra exits to apply (``exits.effective`` for a strategy under a
    config). None means the strategy's own ``exits:`` block alone, without a config default.

    ``trade_from_ts`` makes the bars before it warm-up only: ``generate`` sees them, as it
    would see history in a live run, but nothing is entered before it and the curve, the
    metrics and ``bars`` start there. Paper uses it so a strategy started today decides on
    the same history the live signal does, instead of on the few bars since it started.

    ``trials`` and ``trial_variance`` feed the Deflated Sharpe Ratio reported alongside the
    metrics (see ``deflated.py``); the defaults (one trial, fallback variance) make it the
    Probabilistic Sharpe Ratio against zero.

    ``holdout_fraction`` (0..1) carves the last fraction of bars off FIRST and keeps it
    untouched: the usual in/out-of-sample split runs on the bars before it, and the carved
    tail is reported separately under ``holdout``. The two never share a traded bar, and the
    main run never sees the tail, so it cannot look ahead into it. Default 0 changes nothing.

    ``keep_curve`` adds ``curve``, the full ``[[ts, equity], ...]`` curve over the traded
    bars, unrounded and not downsampled, for a caller that combines several runs (the pooled
    backtest in ``pooled.py``). Off by default, so the result is otherwise unchanged.

    ``entry_gate`` (``events.gate_for``) is the event pause: a function of a new entry's
    decision time (the close of the candle the signal was made on, ms) that returns a hold or
    None. A held entry is not opened (an exit or a flip's close still happens) and is listed under
    ``event_pause``; each trade then carries its ``decided_ts``. None (the default) runs exactly
    the code that ran before, and the result has no ``event_pause`` key.
    """
    if holdout_fraction and holdout_fraction > 0:
        return _run_with_holdout(
            strategy, candles, params, starting_equity, fee_bps, slippage_bps,
            oos_fraction, trade_from_ts, exits, trials, trial_variance, holdout_fraction,
            entry_gate=entry_gate, funding_bps=funding_bps, funding_events=funding_events,
            stop_slippage_bps=stop_slippage_bps, open_stop=open_stop)
    if len(candles) < 50:
        raise ValueError(f"need at least 50 candles, got {len(candles)}")
    first = 0
    if trade_from_ts is not None:
        first = next((i for i, c in enumerate(candles) if c["ts"] >= trade_from_ts), len(candles))
        if first >= len(candles):
            raise ValueError("no candles at or after trade_from_ts")
    risk = strategy.risk
    rules = exits_mod.merge(None, strategy.exits if exits is None else exits)
    limit_bars = exits_mod.time_limit_bars(rules, strategy.timeframe)
    trail = exits_mod.trailing(rules)
    fee = fee_bps / 10_000
    slip = slippage_bps / 10_000
    bar_ms = timeframe_ms(strategy.timeframe)
    stop_slip = slip if stop_slippage_bps is None else stop_slippage_bps / 10_000
    settled = None if funding_events is None else Settlements(funding_events)
    if settled is not None:   # settlements replace the flat rate
        funding_bps = 0.0
    fund_per_ms = funding_bps / 10_000 / FUNDING_PERIOD_MS   # per ms held, long pays
    fund_rate = fund_per_ms * bar_ms                          # one whole bar
    paid = {"fee": 0.0, "slippage": 0.0, "settlements": 0, **({"open_stop": 0.0} if open_stop is not None else {})}
    equity = starting_equity
    pos: Optional[dict] = None
    pending: Optional[dict] = None
    pending_at = 0   # the close of the candle the pending signal was made on (ms)
    trades: List[dict] = []
    curve: List[float] = []
    skipped = 0
    held: List[dict] = []
    open_stops = 0
    traded = candles[first:]

    def settle(upto: int, price: float) -> None:
        """Pay every settlement in (what this position paid up to, ``upto``] at ``price``."""
        nonlocal equity
        if settled is None:
            return
        rate, n = settled.between(pos["paid_to"], upto)
        pos["paid_to"] = max(pos["paid_to"], upto)
        owed = (1 if pos["side"] == "long" else -1) * pos["qty"] * price * rate
        equity -= owed
        pos["funding"] += owed
        paid["settlements"] += n

    def close(price: float, ts: int, why: str, extra_bar: bool = False, worse: float = 0.0) -> None:
        nonlocal equity, pos, open_stops
        d = 1 if pos["side"] == "long" else -1
        if worse:   # a stop hit at the real market's open: it fills this far past the stop
            price -= d * worse
            open_stops += 1
            paid["open_stop"] += worse * pos["qty"]
        if extra_bar and fund_rate:   # closed inside a bar: that bar was held too
            owed = d * pos["qty"] * pos["entry"] * fund_rate
            equity -= owed
            pos["funding"] += owed
        fill = price * (1 - d * (stop_slip if why in STOP_REASONS else slip))
        paid["fee"] += fill * pos["qty"] * fee
        paid["slippage"] += abs(fill - price) * pos["qty"]
        exit_pnl = (fill - pos["entry"]) * pos["qty"] * d - fill * pos["qty"] * fee
        equity += exit_pnl  # the entry fee was already taken from equity at entry
        pnl = exit_pnl - pos["entry_fee"] - pos["funding"]
        trades.append(
            {
                "side": pos["side"],
                "entry_ts": pos["ts"],
                "exit_ts": ts,
                "entry": round(pos["entry"], 8),
                "exit": round(fill, 8),
                "qty": pos["qty"],
                # the stop the trade was entered with: the random-entry baseline reads it to
                # reuse the same stop distance, and it is undefined from pnl/r alone
                "stop": round(pos["stop"], 8) if pos["stop"] is not None else None,
                "pnl": pnl,
                "funding_usd": pos["funding"],
                "r": pnl / pos["risk_usd"] if pos["risk_usd"] else 0.0,
                "exit_reason": why,
                **({"decided_ts": pos["decided_ts"]} if "decided_ts" in pos else {}),
                **({"open_stop_usd": worse * pos["qty"]} if worse else {}),
            }
        )
        pos = None

    def open_(side: str, price: float, ts: int, stop: Optional[float], target: Optional[float],
              bar_i: int) -> bool:
        nonlocal equity, pos
        d = 1 if side == "long" else -1
        fill = price * (1 + d * slip)
        if stop is None or (stop - fill) * d >= 0:
            return False  # no stop, or the open already gapped through it
        if target is not None and (target - price) * d <= 0:
            return False  # the open already reached the target: live skips it (trader._setup_invalid)
        risk_usd = equity * risk["risk_per_trade_pct"] / 100
        qty = risk_usd / abs(fill - stop)
        qty = min(qty, equity * risk["max_leverage"] / fill)
        if qty <= 0:
            return False
        entry_fee = fill * qty * fee
        equity -= entry_fee
        paid["fee"] += entry_fee
        paid["slippage"] += abs(fill - price) * qty
        pos = {
            "side": side,
            "qty": qty,
            "entry": fill,
            "stop": stop,
            "target": target,
            "ts": ts,
            "bar": bar_i,  # the entry bar: bars held = this bar's index - bar + 1 at a close
            "r_dist": abs(fill - stop),  # 1R, for the trailing stop
            "best": fill,                # best close since entry, for the trailing stop
            "trailed": False,            # has the trailing stop moved the stop yet
            "risk_usd": abs(fill - stop) * qty,
            "entry_fee": entry_fee,
            "funding": 0.0,   # funding paid so far (negative = received)
            "paid_to": ts,    # settlements up to and at this fill are not this trade's
        }
        return True

    for i, bar in enumerate(candles):
        # 1. act on the previous bar's signal at this bar's open -- not during warm-up
        if pending is not None and i < first:
            pending = None
        if pos:   # settlements since the last bar, up to and at this open
            settle(bar["ts"], bar["open"])
        if pending is not None:
            action = pending["action"]
            if action == "short" and not risk["allow_short"]:
                action = "flat"
            if pos and (action == "flat" or action != pos["side"]):
                close(bar["open"], bar["ts"], "signal")
            if action in ("long", "short"):
                if pos is None:
                    hold = entry_gate(pending_at) if entry_gate is not None else None
                    if hold:
                        held.append({"decided_ts": pending_at, "side": action, "why": hold["why"],
                                     "unknown": bool(hold.get("unknown"))})
                    elif not open_(action, bar["open"], bar["ts"], pending["stop"], pending["target"], i):
                        skipped += 1
                    elif entry_gate is not None:
                        pos["decided_ts"] = pending_at
                elif pending["stop"] is not None:
                    # once the trail has moved the stop, the strategy may tighten it, never loosen it
                    pos["stop"] = (exits_mod.tighter(pos["side"], pos["stop"], pending["stop"])
                                   if pos["trailed"] else pending["stop"])
                    pos["target"] = pending["target"]
            pending = None

        # 2. stops and targets inside this bar (one inside the bar counts as filled half way)
        mid = bar["ts"] + bar_ms // 2
        if pos:
            d = 1 if pos["side"] == "long" else -1
            stop, target = pos["stop"], pos["target"]
            trailed = pos["trailed"]
            if (bar["open"] - stop) * d <= 0:
                close(bar["open"], bar["ts"], "trailing_stop" if trailed else "stop_gap")
            elif target is not None and (bar["open"] - target) * d >= 0:
                close(bar["open"], bar["ts"], "target")   # gapped past it: fills at the open
            elif (bar["low"] if d == 1 else bar["high"]) * d <= stop * d:
                settle(mid, bar["open"])
                close(stop, bar["ts"], "trailing_stop" if trailed else "stop", True,
                      sessions.open_stop_worse(open_stop, pos["side"], stop, pos["r_dist"], bar))
            elif target is not None and (bar["high"] if d == 1 else bar["low"]) * d >= target * d:
                settle(mid, bar["open"])
                close(target, bar["ts"], "target", True)

        # 2b. the time limit, at the close, once the stop and target had their chance
        if pos and limit_bars and i - pos["bar"] + 1 >= limit_bars:
            settle(bar["ts"] + bar_ms, bar["close"])   # it closes just after the bar ends
            close(bar["close"], bar["ts"], "time_limit", True)

        # 3. mark to market; a trade still open here was held through this whole bar
        # 2c. the trailing stop, moved at the close for the bars after this one
        if pos and trail:
            pos["best"] = (max if pos["side"] == "long" else min)(pos["best"], bar["close"])
            new = exits_mod.trail_stop(rules, pos["side"], pos["entry"], pos["r_dist"], pos["best"], pos["stop"])
            if new is not None:
                pos["stop"], pos["trailed"] = new, True

        # 3. mark to market
        unreal = 0.0
        if pos:
            settle(bar["ts"] + bar_ms - 1, bar["close"])   # the settlements strictly inside this bar
            d = 1 if pos["side"] == "long" else -1
            if fund_per_ms:   # for the time until the next bar opens: a hole is still time held
                held_ms = candles[i + 1]["ts"] - bar["ts"] if i + 1 < len(candles) else bar_ms
                owed = d * pos["qty"] * pos["entry"] * fund_per_ms * held_ms
                equity -= owed
                pos["funding"] += owed
            unreal = (bar["close"] - pos["entry"]) * pos["qty"] * d
        curve.append(equity + unreal)

        # 4. new signal at this bar's close
        if i < len(candles) - 1 and i + 1 >= min(strategy.lookback, 50):
            window = candles[max(0, i + 1 - strategy.lookback) : i + 1]
            sig = strategy.generate(window, pos["side"] if pos else "flat", params)
            if sig["action"] != "hold":
                pending = sig
                pending_at = bar["ts"] + bar_ms   # the decision time: this candle's close

    if pos:
        close(candles[-1]["close"], candles[-1]["ts"], "end")
        curve[-1] = equity

    tf_ms = timeframe_ms(strategy.timeframe)
    # read off every bar handed in, warm-up included: the calendar is the same, and more of it
    # reads truer
    bpy = bars_per_year([c["ts"] for c in candles], strategy.timeframe)
    # warm-up bars were flat at the starting equity; measuring them would only dilute
    curve = curve[first:]
    # The drawdown and the Sharpe are measured from the equity before the first traded bar.
    # Without warm-up that is the first bar itself (nothing can be held on bar 0). After a
    # warm-up the first traded bar can already hold a trade, filled at its open from the
    # signal before it, and its move must count.
    measured = [starting_equity] + curve if first > 0 else curve
    all_metrics = _metrics(trades, measured, starting_equity, bpy)

    # Out-of-sample split, with an optional embargo gap in front of it. The split index is
    # unchanged from before; the gap only pushes the out-of-sample START later, so with
    # oos_gap_bars=0 every existing key keeps its old value.
    split_idx = min(int(len(traded) * (1 - oos_fraction)), len(traded) - 1)
    split_ts = traded[split_idx]["ts"]
    gap_bars = _resolve_gap(oos_gap_bars, trades, tf_ms)
    oos_idx = min(split_idx + gap_bars, len(traded) - 1)
    oos_from_ts = traded[oos_idx]["ts"]

    # The buy-and-hold comparison measures the same unseen tail, so it starts where
    # out-of-sample starts: the gap end. With oos_gap_bars=0 that is the split, unchanged.
    oos_trades = [t for t in trades if t["entry_ts"] >= oos_from_ts]
    oos_metrics = _trade_metrics(oos_trades, starting_equity)
    oos_candles = [c for c in traded if c["ts"] >= oos_from_ts]
    bh = edge_mod.buy_and_hold(traded, fee_bps, slippage_bps, starting_equity,
                               all_metrics["return_pct"], all_metrics["max_drawdown_pct"])
    if bh is not None:
        # the strategy's drawdown over the unseen tail alone, measured off its own curve
        oos_curve = [v for c, v in zip(traded, curve) if c["ts"] >= oos_from_ts]
        oos_dd = _max_drawdown_pct(oos_curve)
        oos_bh = edge_mod.buy_and_hold(oos_candles, fee_bps, slippage_bps, starting_equity,
                                       oos_metrics["return_pct"], oos_dd)
        bh["out_of_sample"] = {"from_ts": oos_from_ts, "strategy_max_drawdown_pct": oos_dd,
                               **(oos_bh or {})}
    result = {
        "strategy": strategy.name,
        "version": strategy.version,
        "params": {**strategy.params, **(params or {})},
        "timeframe": strategy.timeframe,
        "bars": len(traded),
        "warmup_bars": first,
        "from_ts": traded[0]["ts"],
        "to_ts": candles[-1]["ts"],
        "costs": {"fee_bps": fee_bps, "slippage_bps": slippage_bps, "funding_bps": funding_bps,
                  "stop_slippage_bps": slippage_bps if stop_slippage_bps is None else stop_slippage_bps,
                  **({"open_stop": sessions.open_stop_record(open_stop, open_stops, paid["open_stop"])}
                     if open_stop is not None else {})},
        "funding_usd": round(sum(t["funding_usd"] for t in trades), 2),
        "cost_usd": _cost_usd(paid, trades, starting_equity),
        "exits": rules,
        "skipped_entries": skipped,
        "bars_per_year": round(bpy, 2),
        "all": all_metrics,
        "out_of_sample": {
            "from_ts": oos_from_ts,
            # split_ts is where in-sample ends; from_ts is where out-of-sample begins. They
            # differ only when an embargo gap sits between them (gap_bars > 0).
            "split_ts": split_ts,
            "gap_bars": gap_bars,
            **oos_metrics,
        },
        # Report-only edge checks (see edge.py). They never change a verdict or a pass rule.
        "break_even": edge_mod.break_even(trades, fee_bps, slippage_bps),
        "buy_and_hold": bh,
        "bad_luck": edge_mod.bad_luck(trades, starting_equity),
        "trades": trades,
        "equity_curve": _downsample([[c["ts"], round(v, 2)] for c, v in zip(traded, curve)], 240),
    }
    if wf_blocks:
        result["walk_forward"] = walk_forward(
            trades, curve, traded, tf_ms, blocks=wf_blocks,
            min_gap_bars=wf_min_gap_bars, starting_equity=starting_equity)
    _attach_deflated(result, measured, trials, trial_variance)
    if keep_curve:
        result["curve"] = [[c["ts"], v] for c, v in zip(traded, curve)]
    if entry_gate is not None:
        result["event_pause"] = {"held": len(held), "held_unknown": sum(1 for h in held if h["unknown"]),
                                 "held_entries": held[:200]}
    return result


def _run_with_holdout(strategy, candles, params, starting_equity, fee_bps, slippage_bps,
                      oos_fraction, trade_from_ts, exits, trials, trial_variance,
                      holdout_fraction, entry_gate=None, funding_bps=0.0, funding_events=None,
                      stop_slippage_bps=None, open_stop=None):
    """Carve the last ``holdout_fraction`` of bars off, backtest the rest as usual, and run
    the carved tail on its own (the bars before it are warm-up only, so it sees history but
    trades no bar the main run traded). The tail is reported under ``holdout``."""
    if not 0.0 < holdout_fraction < 1.0:
        raise ValueError("holdout_fraction must be between 0 and 1")
    n = len(candles)
    cut = n - int(n * holdout_fraction)
    if cut < 50:
        raise ValueError(f"holdout leaves only {cut} bars for the main test, need at least 50")
    if n - cut < 50:
        raise ValueError(f"holdout is only {n - cut} bars, need at least 50")
    result = run(strategy, candles[:cut], params=params, starting_equity=starting_equity,
                 fee_bps=fee_bps, slippage_bps=slippage_bps, oos_fraction=oos_fraction,
                 trade_from_ts=trade_from_ts, exits=exits, trials=trials,
                 trial_variance=trial_variance, entry_gate=entry_gate, funding_bps=funding_bps,
                 funding_events=funding_events, stop_slippage_bps=stop_slippage_bps, open_stop=open_stop)
    tail = run(strategy, candles, params=params, starting_equity=starting_equity,
               fee_bps=fee_bps, slippage_bps=slippage_bps, oos_fraction=0.0,
               trade_from_ts=candles[cut]["ts"], exits=exits, entry_gate=entry_gate, funding_bps=funding_bps,
               funding_events=funding_events, stop_slippage_bps=stop_slippage_bps, open_stop=open_stop)
    result["holdout"] = {
        "from_ts": candles[cut]["ts"],
        "to_ts": candles[-1]["ts"],
        "bars": n - cut,
        "fraction": holdout_fraction,
        "note": ("The held-out final slice. Look at it once, after the idea is fixed: "
                 "every look at it spends some of its power to surprise you."),
        **tail["all"],
    }
    return result


def verdict(metrics: Dict, rules: Dict) -> Dict:
    """Does this run clear all four pass rules, and if not, say so in the user's own numbers.

    The sentences live here rather than in the page so the chat and the dashboard explain a
    failure identically -- a user told two different reasons for the same number learns
    nothing. Plain words lead; the jargon is the page's job to put in a sub-label.

    Two metrics can be absent rather than bad, and they are not the same case:

    * ``sharpe`` is None when the equity curve never moved or there are too few bars to
      measure. That is a fail -- nothing was demonstrated.
    * ``profit_factor`` is None when there were no losing trades at all, which is the best
      possible result, not a missing one. That passes, and ``trades_min`` is what guards
      against reading three lucky trades as an edge.
    """
    missed, says = [], []

    sharpe = metrics.get("sharpe")
    if sharpe is None:
        missed.append("sharpe_min")
        says.append("The equity curve barely moved, so there is no steadiness to measure yet.")
    elif sharpe < rules["sharpe_min"]:
        missed.append("sharpe_min")
        says.append(f"Steadiness {sharpe} is below the {rules['sharpe_min']} you asked for.")

    dd = metrics.get("max_drawdown_pct")
    if dd is not None and dd > rules["max_drawdown_pct"]:
        missed.append("max_drawdown_pct")
        says.append(f"Worst drop {dd}% is deeper than your {rules['max_drawdown_pct']}% limit.")

    trades = metrics.get("trades", 0)
    if trades < rules["trades_min"]:
        missed.append("trades_min")
        says.append(f"Only {trades} trades, and you asked for at least {rules['trades_min']} "
                    f"-- too few to tell skill from luck.")

    pf = metrics.get("profit_factor")
    if pf is not None and pf < rules["profit_factor_min"]:
        missed.append("profit_factor_min")
        says.append(f"Wins outweigh losses by {pf}x, under the {rules['profit_factor_min']}x you asked for.")

    # Opt-in: the Deflated Sharpe Ratio only gates the verdict when the user sets a floor.
    # Left unset (None) it is reported but never fails a run, so existing verdicts stand.
    ds_min = rules.get("deflated_sharpe_min")
    if ds_min is not None:
        ds = metrics.get("deflated_sharpe")
        if ds is None:
            missed.append("deflated_sharpe_min")
            says.append("No deflated Sharpe to measure, so the trials-corrected edge is unproven.")
        elif ds < ds_min:
            missed.append("deflated_sharpe_min")
            says.append(f"After the tries, the chance the edge is real is {round(ds * 100)}%, "
                        f"under the {round(ds_min * 100)}% you asked for.")

    return {"verdict": "fail" if missed else "pass", "missed": missed, "says": says}


def align(candles_by_symbol: Dict[str, List[dict]]) -> Tuple[List[int], Dict[str, Dict[int, dict]]]:
    """Timestamps present in EVERY symbol, plus each symbol's bars keyed by timestamp.

    Ranking symbols against each other means comparing them at the same instant, so a bar
    one symbol is missing is a bar none of them can be ranked on. Intersecting is the
    conservative read; it also means one late listing shortens the whole test, which
    ``bars_dropped`` in the result reports rather than hides.

    ponytail: intersection, not forward-fill. Revisit if real equity universes with
    staggered listings lose too much history -- it needs point-in-time membership anyway.
    """
    by_sym = {s: {c["ts"]: c for c in cs} for s, cs in candles_by_symbol.items()}
    if not by_sym:
        return [], {}
    common = set.intersection(*(set(d) for d in by_sym.values()))
    return sorted(common), by_sym


def run_universe(
    strategy: Strategy,
    candles_by_symbol: Dict[str, List[dict]],
    params: Optional[dict] = None,
    starting_equity: float = 10_000.0,
    fee_bps: float = 0.0,
    slippage_bps: float = 0.0,
    oos_fraction: float = 0.3,
    funding_bps: float = 0.0,
    trials: int = 1,
    trial_variance: Optional[float] = None,
    funding_by_symbol: Optional[Dict[str, Sequence[Tuple[int, float]]]] = None,
) -> Dict:
    """Backtest a universe strategy: weights in, orders out, one book across all symbols.

    ``funding_by_symbol`` holds each market's settlements (``funding.events_for``); when given it
    replaces the flat ``funding_bps``. The book moves only at a bar's open, so a leg held from
    one open to the next pays the settlements in between, at the bar's close price."""
    if not strategy.is_universe:
        raise ValueError(f"{strategy.name} is single-symbol: use run()")
    if len(candles_by_symbol) < 2:
        raise ValueError(f"a universe needs at least two symbols, got {len(candles_by_symbol)}")
    stamps, by_sym = align(candles_by_symbol)
    if len(stamps) < 50:
        raise ValueError(f"need at least 50 bars common to every symbol, got {len(stamps)}")
    longest = max(len(c) for c in candles_by_symbol.values())
    fee = fee_bps / 10_000
    slip = slippage_bps / 10_000
    settled = None if funding_by_symbol is None else {k: Settlements(v) for k, v in funding_by_symbol.items()}
    if settled is not None:
        funding_bps = 0.0
    fund_per_ms = funding_bps / 10_000 / FUNDING_PERIOD_MS
    bar_ms = timeframe_ms(strategy.timeframe)
    paid = {"fee": 0.0, "slippage": 0.0, "settlements": 0}
    #: No-trade band, in weight terms. A leg is only touched once it is this far from its
    #: target, because fees alone move the equity/price ratio every bar and chasing that
    #: exactly would re-trade the whole book forever for nothing.
    #: ponytail: one number for every strategy. Make it a risk key if a strategy ever needs
    #: tighter tracking than half a percent of equity.
    band = 0.005
    cash = starting_equity
    held: Dict[str, dict] = {}   # symbol -> {qty, entry, ts}
    pending: Optional[Dict[str, float]] = None
    trades: List[dict] = []
    curve: List[float] = []
    split_ts = stamps[min(int(len(stamps) * (1 - oos_fraction)), len(stamps) - 1)]

    def price_at(sym: str, ts: int, field: str) -> float:
        return by_sym[sym][ts][field]

    def equity_at(ts: int, field: str = "close") -> float:
        return cash + sum(h["qty"] * price_at(s, ts, field) for s, h in held.items())

    def trade_leg(sym: str, delta: float, price: float, ts: int, why: str) -> None:
        """Move one symbol's position by ``delta`` contracts, booking any part that closes."""
        nonlocal cash
        d = 1 if delta > 0 else -1
        fill = price * (1 + d * slip)
        fee_paid = abs(delta) * fill * fee
        paid["fee"] += fee_paid
        paid["slippage"] += abs(fill - price) * abs(delta)
        cash -= delta * fill + fee_paid
        h = held.get(sym)
        if h is None or h["qty"] == 0:
            held[sym] = {"qty": delta, "entry": fill, "ts": ts, "funding": 0.0}
            return
        if (h["qty"] > 0) == (delta > 0):          # adding to the same side
            total = h["qty"] + delta
            h["entry"] = (h["qty"] * h["entry"] + delta * fill) / total
            h["qty"] = total
            return
        closed = min(abs(delta), abs(h["qty"]))     # reducing, closing or flipping
        side = 1 if h["qty"] > 0 else -1
        share = closed / abs(h["qty"])
        owed = h["funding"] * share
        pnl = (fill - h["entry"]) * closed * side - closed * fill * fee - closed * h["entry"] * fee - owed
        trades.append({
            "symbol": sym, "side": "long" if side > 0 else "short",
            "entry_ts": h["ts"], "exit_ts": ts,
            "entry": round(h["entry"], 8), "exit": round(fill, 8), "qty": closed,
            "pnl": pnl,
            "funding_usd": owed,
            # ponytail: legs carry no stop yet, so R per trade is undefined. Phase 1 adds
            # per-name stops and this becomes pnl / risk_usd like the single-symbol engine.
            "r": 0.0,
            "exit_reason": why,
        })
        left = h["qty"] + delta
        if abs(left) < 1e-12:
            del held[sym]
        else:
            flipped = (left > 0) != (h["qty"] > 0)
            held[sym] = {"qty": left, "entry": fill if flipped else h["entry"],
                         "ts": ts if flipped else h["ts"],
                         "funding": 0.0 if flipped else h["funding"] - owed}

    lookback = max(strategy.lookback, 50)
    for i, ts in enumerate(stamps):
        # 1. move the book to the previous bar's targets, at this bar's open
        if pending is not None:
            eq = equity_at(ts, "open")
            for sym in sorted(set(pending) | set(held)):
                px = price_at(sym, ts, "open")
                qty = held.get(sym, {}).get("qty", 0.0)
                current_w = qty * px / eq if eq else 0.0
                target_w = pending.get(sym, 0.0)
                if abs(target_w - current_w) < band:
                    continue
                trade_leg(sym, target_w * eq / px - qty, px, ts, "rebalance")
            pending = None

        # 2. every leg held through this bar pays (or earns) its share of funding, for the time
        #    until the next bar opens
        upto = stamps[i + 1] if i + 1 < len(stamps) else ts + bar_ms
        if fund_per_ms:
            for h in held.values():
                owed = h["qty"] * h["entry"] * fund_per_ms * (upto - ts)
                cash -= owed
                h["funding"] += owed
        elif settled is not None:
            for sym, h in held.items():
                if sym not in settled:
                    continue
                rate, n = settled[sym].between(ts, upto if i + 1 < len(stamps) else upto - 1)
                owed = h["qty"] * price_at(sym, ts, "close") * rate
                cash -= owed
                h["funding"] += owed
                paid["settlements"] += n

        # 2b. mark the whole book to market
        curve.append(equity_at(ts, "close"))

        # 3. ask for new targets at this bar's close
        if i < len(stamps) - 1 and i + 1 >= lookback:
            window = stamps[max(0, i + 1 - strategy.lookback): i + 1]
            eq = curve[-1]
            windows = {s: [by_sym[s][t] for t in window] for s in by_sym}
            positions = {s: h["qty"] * price_at(s, ts, "close") / eq for s, h in held.items()} if eq else {}
            pending = strategy.generate_universe(windows, positions, params)

    for sym in list(held):                                   # flatten at the end
        trade_leg(sym, -held[sym]["qty"], price_at(sym, stamps[-1], "close"), stamps[-1], "end")
    if curve:
        curve[-1] = cash

    bpy = bars_per_year(stamps, strategy.timeframe)
    result = {
        "strategy": strategy.name,
        "version": strategy.version,
        "params": {**strategy.params, **(params or {})},
        "timeframe": strategy.timeframe,
        "universe": dict(strategy.universe),
        "symbols": sorted(candles_by_symbol),
        "bars": len(stamps),
        "bars_dropped": longest - len(stamps),
        "from_ts": stamps[0],
        "to_ts": stamps[-1],
        "costs": {"fee_bps": fee_bps, "slippage_bps": slippage_bps, "funding_bps": funding_bps},
        "funding_usd": round(sum(t["funding_usd"] for t in trades), 2),
        "cost_usd": _cost_usd(paid, trades, starting_equity),
        "skipped_entries": 0,
        "bars_per_year": round(bpy, 2),
        "all": _metrics(trades, curve, starting_equity, bpy),
        # Report-only edge checks (see edge.py). A buy-and-hold baseline is a single-market
        # idea, so it is left out for a universe; the other two read off the trade list.
        "break_even": edge_mod.break_even(trades, fee_bps, slippage_bps),
        "bad_luck": edge_mod.bad_luck(trades, starting_equity),
        # Split on the EXIT, not the entry: a rebalanced leg keeps its original entry
        # timestamp while it is trimmed, so splitting on entry_ts reports a book that has
        # traded all year as having done nothing out of sample.
        "out_of_sample": {
            "from_ts": split_ts,
            **_trade_metrics([t for t in trades if t["exit_ts"] >= split_ts], starting_equity),
        },
        "trades": trades,
        "equity_curve": _downsample([[t, round(v, 2)] for t, v in zip(stamps, curve)], 240),
    }
    _attach_deflated(result, curve, trials, trial_variance)
    return result


def _max_drawdown_pct(curve: List[float]) -> float:
    """Worst peak-to-trough drop of an equity curve, as a percent. Peak starts at the
    curve's own first point, so a slice is measured from its own start -- what the unseen
    tail did on its own, not carried over from the in-sample peak."""
    if not curve:
        return 0.0
    peak, max_dd = curve[0], 0.0
    for v in curve:
        peak = max(peak, v)
        if peak > 0:
            max_dd = max(max_dd, (peak - v) / peak)
    return round(max_dd * 100, 2)


def _hold_bars(trades: List[dict], tf_ms: int) -> int:
    """The strategy's own typical holding time, in whole bars, read off this run's trades.

    The median, not the mean: one trade left open through a quiet stretch should not stretch
    the embargo for all of them. 0 when there are no trades or the timeframe is unknown, in
    which case the caller falls back to its configured minimum."""
    if not trades or tf_ms <= 0:
        return 0
    held = sorted(max(0, round((t["exit_ts"] - t["entry_ts"]) / tf_ms)) for t in trades)
    mid = len(held) // 2
    return held[mid] if len(held) % 2 else (held[mid - 1] + held[mid]) // 2


def _resolve_gap(gap, trades: List[dict], tf_ms: int) -> int:
    """Turn the ``oos_gap_bars`` argument into a whole number of bars. ``"auto"`` sizes it
    from the run's own typical holding time; a number (or numeric string) is used as given;
    0 or None means no gap, which keeps the out-of-sample numbers as they were before."""
    if gap is None:
        return 0
    if isinstance(gap, str):
        gap = gap.strip().lower()
        if gap in ("", "0", "off", "none"):
            return 0
        if gap == "auto":
            return _hold_bars(trades, tf_ms)
        return max(0, int(gap))
    return max(0, int(gap))


def _wf_block(index: int, from_ts: int, to_ts: int, bars: int, curve_slice: List[float],
              trades_in: List[dict]) -> Dict:
    """One walk-forward block. Return and worst drop are read off the equity curve over the
    block's own bars; trades and profit factor count only trades that opened and closed
    inside the block, so none straddles an embargo gap."""
    start, end = curve_slice[0], curve_slice[-1]
    ret = round((end - start) / start * 100, 2) if start else 0.0
    peak, max_dd = curve_slice[0], 0.0
    for v in curve_slice:
        peak = max(peak, v)
        if peak:
            max_dd = max(max_dd, (peak - v) / peak)
    wins = sum(t["pnl"] for t in trades_in if t["pnl"] > 0)
    gross_loss = -sum(t["pnl"] for t in trades_in if t["pnl"] <= 0)
    return {
        "index": index,
        "from_ts": from_ts,
        "to_ts": to_ts,
        "bars": bars,
        "return_pct": ret,
        "max_drawdown_pct": round(max_dd * 100, 2),
        "trades": len(trades_in),
        "profit_factor": round(wins / gross_loss, 3) if gross_loss > 0 else None,
    }


def walk_forward(trades: List[dict], curve: List[float], traded: List[dict], tf_ms: int,
                 blocks: int = 5, min_gap_bars: int = 1, starting_equity: float = 10_000.0) -> Dict:
    """Cut the traded history into ``blocks`` consecutive test blocks, each preceded by an
    embargo gap, and report how the one fixed rule did in each. Report only: nothing here
    feeds the pass/fail verdict.

    The gap is ``max(typical holding time, min_gap_bars)`` bars. Each of the ``blocks`` equal
    segments spends its first ``gap`` bars as the embargo and the rest as the test block, so
    the blocks never touch and no trade is counted across a gap. If the history is too short
    to fit the asked-for number of blocks around the gap, fewer blocks are used and ``note``
    says so; if it will not fit even one, ``results`` is empty."""
    n = len(traded)
    requested = max(1, int(blocks))
    gap = max(_hold_bars(trades, tf_ms), max(0, int(min_gap_bars)))
    base = {
        "requested_blocks": requested,
        "gap_bars": gap,
        "typical_hold_bars": _hold_bars(trades, tf_ms),
        "min_gap_bars": max(0, int(min_gap_bars)),
        "fixed_rule": True,
        "says": "Fixed rule, no refit. Each block runs the same params on a later block the "
                "rule did not see tuned; the embargo before each block keeps a trade open at "
                "the seam from leaking across it.",
    }
    # A block needs at least one bar of its own after the embargo: seg >= gap + 1.
    k = requested
    while k > 1 and n // k < gap + 1:
        k -= 1
    seg = n // k if k else 0
    if not seg or seg < gap + 1:
        return {**base, "blocks": 0, "block_bars": 0, "results": [], "gaps": [],
                "positive_blocks": 0, "best_return_pct": None, "worst_return_pct": None,
                "return_spread_pct": None,
                "note": f"{n} bars is too few for a walk-forward with a {gap}-bar embargo gap."}

    results, gaps = [], []
    for j in range(k):
        seg_start = j * seg
        lo = seg_start + gap
        hi = (j + 1) * seg if j < k - 1 else n
        if gap:
            gaps.append({"from_ts": traded[seg_start]["ts"], "to_ts": traded[lo - 1]["ts"],
                         "bars": gap})
        start_ts, end_ts = traded[lo]["ts"], traded[hi - 1]["ts"]
        trades_in = [t for t in trades if t["entry_ts"] >= start_ts and t["exit_ts"] <= end_ts]
        results.append(_wf_block(j + 1, start_ts, end_ts, hi - lo, curve[lo:hi], trades_in))

    rets = [b["return_pct"] for b in results]
    note = None if k == requested else (
        f"{requested} blocks asked for, {k} used: fewer fit once a {gap}-bar embargo sits "
        f"before each block.")
    return {
        **base,
        "blocks": k,
        "block_bars": seg,
        "results": results,
        "gaps": gaps,
        "positive_blocks": sum(1 for r in rets if r > 0),
        "best_return_pct": round(max(rets), 2),
        "worst_return_pct": round(min(rets), 2),
        "return_spread_pct": round(max(rets) - min(rets), 2),
        "note": note,
    }


def _downsample(points: List[list], n: int) -> List[list]:
    if len(points) <= n:
        return points
    step = len(points) / n
    out = [points[int(i * step)] for i in range(n)]
    out[-1] = points[-1]
    return out


def _trade_metrics(trades: List[dict], start: float) -> Dict:
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [t["pnl"] for t in trades if t["pnl"] <= 0]
    gross_loss = -sum(losses)
    net = sum(t["pnl"] for t in trades)
    return {
        "trades": len(trades),
        "win_rate": round(len(wins) / len(trades), 4) if trades else 0.0,
        "net_pnl": round(net, 2),
        "return_pct": round(net / start * 100, 2),
        "profit_factor": round(sum(wins) / gross_loss, 3) if gross_loss > 0 else None,
        "avg_r": round(sum(t["r"] for t in trades) / len(trades), 3) if trades else 0.0,
        # The honest range behind each point estimate above: a win rate is a Wilson interval,
        # the average result per trade a normal-approximation interval, so a handful of trades
        # is never read as more certain than it is. Derived purely from the trades, so paper
        # and the backtest -- same engine, same trades -- carry identical fields.
        **stats.trade_uncertainty(trades),
    }


def _metrics(trades: List[dict], curve: List[float], start: float, bars_per_year: float) -> Dict:
    peak, max_dd = curve[0], 0.0
    for v in curve:
        peak = max(peak, v)
        max_dd = max(max_dd, (peak - v) / peak)
    rets = [(b - a) / a for a, b in zip(curve, curve[1:]) if a]
    sharpe = None
    if len(rets) > 1:
        mean = sum(rets) / len(rets)
        sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1))
        if sd > 0:
            sharpe = round(mean / sd * math.sqrt(bars_per_year), 3)
    out = _trade_metrics(trades, start)
    out.update(
        {
            "final_equity": round(curve[-1], 2),
            "max_drawdown_pct": round(max_dd * 100, 2),
            "sharpe": sharpe,
        }
    )
    return out


def funding_note(res: Dict, starting_equity: float = 10_000.0) -> Optional[str]:
    """One plain sentence when funding moved the return by more than a tenth of it, else None."""
    paid = res.get("funding_usd") or 0.0
    ret = res["all"]["return_pct"]
    pct = paid / starting_equity * 100
    if not paid or abs(pct) <= abs(ret) / 10:
        return None
    word = "cost" if paid > 0 else "added"
    return (f"Funding {word} {abs(round(pct, 2))}% of starting equity "
            f"(${abs(paid):.2f}), against a net return of {ret}%.")
