"""Pooled backtest: one single-market rule, tested across a list of markets, judged together.

Stocks, ETFs and commodities only have long, useful history on daily candles, so one market
gives too few trades to tell an idea from luck. Running the same fixed rule on each market of
a list and judging the pooled result gives the verdict enough trades to mean something.

How it works:

* **Equal capital.** The starting equity ``E`` is split evenly, ``E / N`` per market, and the
  unchanged single-market engine (``backtest.run``) runs once per market on its share. No
  market can borrow another's cash, so the pooled book is just N small books side by side.
* **One calendar.** The pooled curve runs on the union of every market's bar times. On a
  daily or longer timeframe the times are bucketed to the UTC date first, because sources
  stamp a day differently (Yahoo at the session open, 13:30 UTC for US stocks; most others
  at 00:00 UTC) and the same day must line up. Each market's equity is carried forward
  across bars it did not trade, held as cash before its first bar and after its last, and
  the N curves are summed.
* **Pooled trades.** Every market's trades are listed together, each tagged with its
  ``symbol``, and the usual metrics are computed from them and the pooled curve.
* **One out-of-sample split.** The split sits at ``1 - oos_fraction`` of the union
  calendar, the same date for every market, with the same optional embargo gap as a
  single-market run. Pooled out-of-sample counts the trades entered on or after the gap's
  end, and its worst drop is read off the pooled curve.

Report only, beside the usual numbers: each market's own row (``per_symbol``), how many
markets made money (``breadth``), how much of the profit came from the best one
(``concentration``), how many positions were open at once (``concurrency``), how many
independent markets the list really is (``n_eff``, from the markets' daily returns) and an
equal-weight buy-and-hold of the same list.

This is not a strategy that ranks markets against each other: that is a ``universe:``
strategy and ``backtest.run_universe``. Here each market is traded on its own rule alone.
"""
import bisect
from typing import Dict, List, Optional

from . import backtest
from . import edge as edge_mod
from . import effective_bets, sessions
from .data import timeframe_ms

DAY_MS = 86_400_000


def _bucketer(timeframe: str):
    """Daily or longer: bucket a timestamp to its UTC date. Shorter: leave it as it is."""
    if timeframe_ms(timeframe) >= DAY_MS:
        return lambda ts: ts - ts % DAY_MS
    return lambda ts: ts


def _carry(series: Dict[int, float], stamps: List[int], before: float) -> List[float]:
    """A market's equity on every stamp: ``before`` until its first bar, its own value on
    its bars, and the last value carried forward through gaps and after its last bar."""
    out, last = [], before
    for t in stamps:
        if t in series:
            last = series[t]
        out.append(last)
    return out


def _equal_weight_index(by_sym: Dict[str, Dict[int, dict]], stamps: List[int],
                        start: float) -> List[dict]:
    """Candles for an equal-weight buy-and-hold of the list, worth ``start`` at the first
    open. Each market gets ``start / N``, bought at its first open on or after the first
    stamp and held to the end; until then its share waits as cash. Fees and slippage charged
    on this one series equal the sum charged on each market's own entry and exit, because
    both are proportional to the value traded."""
    share = start / len(by_sym)
    first_open: Dict[str, float] = {}
    last_close: Dict[str, float] = {}
    out = []
    for t in stamps:
        o_val = c_val = 0.0
        for sym, bars in by_sym.items():
            c = bars.get(t)
            if sym not in first_open:
                if c is None:
                    o_val += share
                    c_val += share
                    continue
                first_open[sym] = c["open"]
                o_val += share
            else:
                o_val += share * (c["open"] if c else last_close[sym]) / first_open[sym]
            if c is not None:
                last_close[sym] = c["close"]
            c_val += share * last_close[sym] / first_open[sym]
        out.append({"ts": t, "open": o_val, "high": max(o_val, c_val),
                    "low": min(o_val, c_val), "close": c_val, "volume": 0.0})
    return out


def _daily_returns(candles: List[dict]) -> Dict[int, float]:
    """Log returns of the market's last close per UTC date, keyed by date."""
    by_day: Dict[int, dict] = {}
    for c in candles:
        by_day[c["ts"] - c["ts"] % DAY_MS] = {"ts": c["ts"] - c["ts"] % DAY_MS, "close": c["close"]}
    return effective_bets.returns_by_ts([by_day[k] for k in sorted(by_day)])


def _n_eff(candles_by_symbol: Dict[str, List[dict]]) -> Dict:
    bets = [{"label": s, "symbol": s, "side": "long", "returns": _daily_returns(c)}
            for s, c in candles_by_symbol.items()]
    core = effective_bets.effective_bets(bets)
    n, neff = len(bets), core["n_eff"]
    return {
        "markets": n,
        "n_eff": neff,
        "rho_avg": core["rho_avg"],
        "top_pairs": core["top_pairs"],
        "method": core["method"],
        "measured_on": "daily returns of the markets themselves",
        "says": (f"These {n} markets move together like about {round(neff, 1):g} independent "
                 f"markets."
                 if n > 1 else "One market is one bet."),
    }


def _concurrency(trades: List[dict], stamps: List[int], bucket,
                 limit: Optional[int]) -> Dict:
    """How many positions were open at once across the list, bar by bar."""
    diff = [0] * (len(stamps) + 1)
    for t in trades:
        a = bisect.bisect_left(stamps, bucket(t["entry_ts"]))
        b = bisect.bisect_left(stamps, bucket(t["exit_ts"]))
        b = max(b, a + 1)          # in and out inside one bar still held it on that bar
        diff[a] += 1
        diff[min(b, len(stamps))] -= 1
    counts, run = [], 0
    for i in range(len(stamps)):
        run += diff[i]
        counts.append(run)
    mx = max(counts) if counts else 0
    mean = round(sum(counts) / len(counts), 2) if counts else 0.0
    above = sum(1 for c in counts if limit is not None and c > limit)
    says = f"Up to {mx} positions were open at once, about {mean:g} on average."
    if limit is not None and above:
        says += (f" On {above} bars that is more than your limit of {limit} open positions, "
                 f"so a live desk would have refused some of these entries.")
    return {"max_open": mx, "mean_open": mean, "limit": limit, "bars_above_limit": above,
            "says": says}


def _concentration(rows: List[dict], start: float) -> Dict:
    gross = sum(r["net_pnl"] for r in rows if r["net_pnl"] > 0)
    total = sum(r["net_pnl"] for r in rows)
    top = max(rows, key=lambda r: r["net_pnl"])
    share = round(top["net_pnl"] / gross, 4) if gross > 0 and top["net_pnl"] > 0 else None
    without = round((total - top["net_pnl"]) / start * 100, 2)
    says = None
    if share is not None and share > 0.5:
        says = (f"{top['symbol']} made {round(share * 100)}% of the profit across the markets "
                f"that made money; without it the pooled return is {without}%.")
    return {"top_symbol": top["symbol"], "top_share_of_profit": share,
            "without_top_return_pct": without, "says": says}


def _pooled_cost(runs: Dict[str, Dict], starting_equity: float) -> Dict:
    """Each market's costs added up, in dollars and in percent of the pooled starting equity. A cost
    only some of the markets have (a stop at the US open) is added up over those."""
    each = [r["cost_usd"] for r in runs.values()]
    kinds = [k for k in dict.fromkeys(k for c in each for k in c) if k not in ("pct", "funding_settlements", "total")]
    out = {k: round(sum(c.get(k, 0.0) for c in each), 2) for k in (*kinds, "total")}
    out["pct"] = {k: round(v / starting_equity * 100, 3) for k, v in out.items()}
    out["funding_settlements"] = sum(c["funding_settlements"] for c in each)
    return out


def _pooled_open_stop(runs: Dict[str, Dict], rules: Optional[Dict[str, Dict]]) -> Dict:
    """``{"open_stop": block}`` for the markets that have such a cost, added up; empty for none."""
    rows = [runs[s]["costs"]["open_stop"] for s in (rules or {}) if s in runs]
    return {"open_stop": sessions.open_stop_record(
        next(iter(rules.values())), sum(r["stops"] for r in rows), sum(r["usd"] for r in rows))} if rows else {}


def run_pooled(
    strategy,
    candles_by_symbol: Dict[str, List[dict]],
    params: Optional[dict] = None,
    starting_equity: float = 10_000.0,
    fee_bps: float = 0.0,
    slippage_bps: float = 0.0,
    oos_fraction: float = 0.3,
    exits: Optional[Dict] = None,
    funding_bps: float = 0.0,
    trials: int = 1,
    trial_variance: Optional[float] = None,
    oos_gap_bars=0,
    wf_blocks: int = 5,
    wf_min_gap_bars: int = 1,
    max_open_positions: Optional[int] = None,
    universe: Optional[str] = None,
    skipped: Optional[List[dict]] = None,
    funding_by_symbol: Optional[Dict[str, list]] = None,
    stop_slippage_bps: Optional[float] = None,
    open_stop_by_symbol: Optional[Dict[str, Dict]] = None,
) -> Dict:
    """Backtest a single-market strategy on every market in ``candles_by_symbol`` (in its
    order) with equal capital, and report the pooled result. See the module docstring.
    ``funding_by_symbol`` holds each market's settlements (``funding.events_for``); a market
    missing from it pays the flat ``funding_bps``. ``open_stop_by_symbol`` holds the cost of a stop at
    the real market's open for the markets that have one (``sessions.open_stop``)."""
    if strategy.is_universe:
        raise ValueError(f"{strategy.name} ranks markets against each other: use run_universe()")
    if not candles_by_symbol:
        raise ValueError("a pooled run needs at least one market")
    symbols = list(candles_by_symbol)
    n = len(symbols)
    share = starting_equity / n
    tf = strategy.timeframe
    tf_ms = timeframe_ms(tf)
    bucket = _bucketer(tf)

    runs: Dict[str, Dict] = {}
    series: Dict[str, Dict[int, float]] = {}
    bars_by_sym: Dict[str, Dict[int, dict]] = {}
    for sym in symbols:
        r = backtest.run(strategy, candles_by_symbol[sym], params=params, starting_equity=share,
                         fee_bps=fee_bps, slippage_bps=slippage_bps, oos_fraction=oos_fraction,
                         exits=exits, funding_bps=funding_bps, trials=1, wf_blocks=0,
                         keep_curve=True, funding_events=(funding_by_symbol or {}).get(sym),
                         stop_slippage_bps=stop_slippage_bps, open_stop=(open_stop_by_symbol or {}).get(sym))
        series[sym] = {bucket(ts): v for ts, v in r.pop("curve")}
        bars_by_sym[sym] = {bucket(c["ts"]): c for c in candles_by_symbol[sym]}
        runs[sym] = r

    stamps = sorted(set().union(*(set(s) for s in series.values())))
    curve = [0.0] * len(stamps)
    for sym in symbols:
        for i, v in enumerate(_carry(series[sym], stamps, share)):
            curve[i] += v

    trades = sorted(({"symbol": sym, **t} for sym in symbols for t in runs[sym]["trades"]),
                    key=lambda t: (t["entry_ts"], t["symbol"]))
    # the same trades on the pooled calendar, for the split and the walk-forward blocks
    on_cal = [{**t, "entry_ts": bucket(t["entry_ts"]), "exit_ts": bucket(t["exit_ts"])}
              for t in trades]

    # the pooled curve's own calendar: a list of stocks is a weekday calendar, and one that
    # mixes in a market open every day is a 7-day one, which is what its curve then is
    bpy = backtest.bars_per_year(stamps, tf)
    all_metrics = backtest._metrics(trades, curve, starting_equity, bpy)

    split_idx = min(int(len(stamps) * (1 - oos_fraction)), len(stamps) - 1)
    split_ts = stamps[split_idx]
    gap_bars = backtest._resolve_gap(oos_gap_bars, on_cal, tf_ms)
    oos_from = stamps[min(split_idx + gap_bars, len(stamps) - 1)]
    oos_trades = [t for t, c in zip(trades, on_cal) if c["entry_ts"] >= oos_from]
    oos_curve = [v for t, v in zip(stamps, curve) if t >= oos_from]
    oos_metrics = backtest._trade_metrics(oos_trades, starting_equity)
    oos_dd = backtest._max_drawdown_pct(oos_curve)

    index = _equal_weight_index(bars_by_sym, stamps, starting_equity)
    bh = edge_mod.buy_and_hold(index, fee_bps, slippage_bps, starting_equity,
                               all_metrics["return_pct"], all_metrics["max_drawdown_pct"])
    if bh is not None:
        bh["sizing"] = "equal_weight"
        oos_stamps = [t for t in stamps if t >= oos_from]
        oos_bh = edge_mod.buy_and_hold(
            _equal_weight_index(bars_by_sym, oos_stamps, starting_equity), fee_bps,
            slippage_bps, starting_equity, oos_metrics["return_pct"], oos_dd)
        bh["out_of_sample"] = {"from_ts": oos_from, "strategy_max_drawdown_pct": oos_dd,
                               **(oos_bh or {})}

    rows = []
    for sym in symbols:
        r, a = runs[sym], runs[sym]["all"]
        oos_pnl = sum(t["pnl"] for t, c in zip(trades, on_cal)
                      if t["symbol"] == sym and c["entry_ts"] >= oos_from)
        rows.append({
            "symbol": sym, "bars": r["bars"], "from_ts": r["from_ts"], "trades": a["trades"],
            "net_pnl": a["net_pnl"], "return_pct": a["return_pct"], "sharpe": a["sharpe"],
            "profit_factor": a["profit_factor"], "max_drawdown_pct": a["max_drawdown_pct"],
            "oos_return_pct": round(oos_pnl / share * 100, 2),
        })

    positive = sum(1 for r in rows if r["net_pnl"] > 0)
    breadth = {"positive": positive, "markets": n,
               "says": f"{positive} of {n} markets made money."}
    concentration = _concentration(rows, starting_equity)
    concurrency = _concurrency(trades, stamps, bucket, max_open_positions)
    n_eff = _n_eff(candles_by_symbol)
    skipped = list(skipped or [])

    says = [f"Each of the {n} markets was given an equal {round(share, 2):g} of the "
            f"{starting_equity:g} starting equity.", breadth["says"]]
    if concentration["says"]:
        says.append(concentration["says"])
    says += [n_eff["says"], concurrency["says"]]
    if skipped:
        says.append(f"{len(skipped)} market{'s were' if len(skipped) > 1 else ' was'} left out: "
                    + "; ".join(f"{x['symbol']} ({x['error']})" for x in skipped) + ".")

    first = runs[symbols[0]]
    result = {
        "strategy": strategy.name,
        "version": strategy.version,
        "params": first["params"],
        "timeframe": tf,
        "symbols": symbols,
        "bars": len(stamps),
        "from_ts": stamps[0],
        "to_ts": stamps[-1],
        "costs": {"fee_bps": fee_bps, "slippage_bps": slippage_bps, "funding_bps": funding_bps,
                  **_pooled_open_stop(runs, open_stop_by_symbol)},
        "funding_usd": round(sum(t["funding_usd"] for t in trades), 2),
        "cost_usd": _pooled_cost(runs, starting_equity),
        "exits": first["exits"],
        "skipped_entries": sum(r["skipped_entries"] for r in runs.values()),
        "bars_per_year": round(bpy, 2),
        "pooled": {"sizing": "equal_capital", "capital_per_market": round(share, 2),
                   "universe": universe, "symbols": symbols, "skipped": skipped},
        "all": all_metrics,
        "out_of_sample": {"from_ts": oos_from, "split_ts": split_ts, "gap_bars": gap_bars,
                          **oos_metrics, "max_drawdown_pct": oos_dd},
        "break_even": edge_mod.break_even(trades, fee_bps, slippage_bps),
        "buy_and_hold": bh,
        "bad_luck": edge_mod.bad_luck(trades, starting_equity),
        "per_symbol": rows,
        "breadth": breadth,
        "concentration": concentration,
        "concurrency": concurrency,
        "n_eff": n_eff,
        "says": says,
        "trades": trades,
        "equity_curve": backtest._downsample(
            [[t, round(v, 2)] for t, v in zip(stamps, curve)], 240),
    }
    if wf_blocks:
        result["walk_forward"] = backtest.walk_forward(
            on_cal, curve, [{"ts": t} for t in stamps], tf_ms, blocks=wf_blocks,
            min_gap_bars=wf_min_gap_bars, starting_equity=starting_equity)
    backtest._attach_deflated(result, curve, trials, trial_variance)
    return result
