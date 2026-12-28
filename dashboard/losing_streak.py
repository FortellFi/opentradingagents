"""What losing streak is normal for a strategy, before it goes live.

People switch off a good strategy after six losses because nobody told them six was normal,
and keep a broken one running after twelve because nobody told them twelve was not. This
module says, from the strategy's own trades, how long a run of losses in a row to expect over
the next 50 and 100 trades, and what the long end of that costs at the user's risk per trade.

It is **report-only**. It never changes a limit and never switches anything off.

The maths is a Monte Carlo with a fixed seed, pure standard library:

* Each path plays the next ``n`` trades. Every trade is a win, a loss or neither (a trade that
  closes at exactly zero is neither), drawn from the pool of real outcomes. The longest run of
  losses in a row on that path is recorded.
* Across the paths, the run length that is *typical* is the median, and the one only 1 in 20
  runs would pass is the 95th percentile.
* Wins and losses that cluster make streaks longer than plain chance, so the pool is resampled
  two ways: plain (each trade on its own) and in blocks of consecutive trades (which keeps the
  clustering). The **longer** of the two answers is reported.

The R multiples come from the strategy's own trades, in the fallback order live -> paper ->
backtest, labelled so the reader knows which was used. One shared reader (:func:`for_strategy`)
feeds the CLI, the paper page and the live page, so the three never disagree. The run the
strategy is on **now** never counts toward what is "normal": when the pool and the current run
come from the same source, the trailing losing run is left out of the pool.
"""
import random
import statistics
from typing import Dict, List, Optional, Sequence

from . import floor_odds

#: A fixed seed so the same trades always give the same answer.
SEED = 90125
#: How many trades ahead to look, and how many paths per horizon.
HORIZONS = (50, 100)
PATHS = 5000
#: Below this many outcomes the pool is too small to say what is normal. Its own constant,
#: deliberately higher than floor_odds': a handful of trades cannot show a losing streak.
MIN_TRADES = 20
#: The run length only 1 in 20 runs would pass.
EXTREME_PCT = 95


# ---------------------------------------------------------------- counting runs

def longest_losing_run(r_multiples: Sequence[float]) -> int:
    """The longest run of losses in a row. A loss is ``r < 0``; a win or a trade that closed at
    exactly zero ends the run, because zero is neither."""
    best = cur = 0
    for r in r_multiples:
        if r < 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def current_losing_run(r_multiples: Sequence[float]) -> int:
    """How many losses in a row the strategy is on right now: the trailing losses at the end of
    the sequence, stopping at the first trade that was not a loss."""
    run = 0
    for r in reversed(list(r_multiples)):
        if r < 0:
            run += 1
        else:
            break
    return run


def _percentile(values: List[int], pct: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, min(len(ordered), -(-int(pct) * len(ordered) // 100)))  # ceil(pct/100 * n)
    return ordered[rank - 1]


# ---------------------------------------------------------------- the Monte Carlo

#: One Monte Carlo per distinct (win/loss pattern, horizon, paths, seed): the page polls often
#: but the trades rarely change, so the draw is reused by the pattern it was run on.
_CACHE: Dict = {}
_CACHE_MAX = 256


def default_block(n_pool: int) -> int:
    """Blocks about the square root of the sample long: long enough to carry the clustering,
    short enough that the paths are not just the history repeated."""
    return max(2, min(n_pool, round(n_pool ** 0.5)))


def _plain_runs(losses: Sequence[bool], n_trades: int, paths: int, rng: random.Random) -> List[int]:
    k = len(losses)
    out = []
    for _ in range(paths):
        best = cur = 0
        for _ in range(n_trades):
            if losses[rng.randrange(k)]:
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        out.append(best)
    return out


def _block_runs(losses: Sequence[bool], n_trades: int, paths: int, block: int,
                rng: random.Random) -> List[int]:
    k = len(losses)
    out = []
    for _ in range(paths):
        best = cur = 0
        filled = 0
        while filled < n_trades:
            start = rng.randrange(k)
            for j in range(block):
                if filled >= n_trades:
                    break
                if losses[(start + j) % k]:
                    cur += 1
                    best = max(best, cur)
                else:
                    cur = 0
                filled += 1
        out.append(best)
    return out


def project(r_multiples: Sequence[float], *, n_trades: int, paths: int = PATHS, seed: int = SEED,
            block: Optional[int] = None) -> Dict:
    """Over the next ``n_trades``, the typical (median) longest losing run and the 1-in-20 (95th
    percentile) one. Resampled plain and in blocks; the **longer** answer is kept for each."""
    losses = [r < 0 for r in r_multiples]
    if block is None:
        block = default_block(len(losses))
    key = (tuple(losses), n_trades, paths, seed, block)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    rng = random.Random(seed)
    plain = _plain_runs(losses, n_trades, paths, rng)
    rng = random.Random(seed)
    blk = _block_runs(losses, n_trades, paths, block, rng)
    plain_typ, plain_ext = int(statistics.median(plain)), _percentile(plain, EXTREME_PCT)
    block_typ, block_ext = int(statistics.median(blk)), _percentile(blk, EXTREME_PCT)
    out = {"typical": max(plain_typ, block_typ), "extreme": max(plain_ext, block_ext),
           "plain": {"typical": plain_typ, "extreme": plain_ext},
           "block": {"typical": block_typ, "extreme": block_ext}, "block_len": block}
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[key] = out
    return out


def _avg_loss_r(r_multiples: Sequence[float]) -> Optional[float]:
    losses = [-float(r) for r in r_multiples if r < 0]
    return sum(losses) / len(losses) if losses else None


# ---------------------------------------------------------------- choosing the pool

def choose_pool(live: Sequence[float], paper: Sequence[float], backtest: Sequence[float], *,
                current_source: Optional[str] = None, min_trades: int = MIN_TRADES) -> Dict:
    """Pick the pool by the fallback order live -> paper -> backtest, each oldest first. A source
    counts only when it has at least ``min_trades`` outcomes once the run the strategy is on now
    is removed: when the current run shares this source, its trailing losing run is dropped, so a
    bad run never makes itself look normal. ``worst_seen`` is read off the full (untrimmed)
    source, because the worst run really did happen."""
    best_available = 0
    for name, seq in (("live", live), ("paper", paper), ("backtest", backtest)):
        seq = [float(x) for x in (seq or [])]
        best_available = max(best_available, len(seq))
        pool = seq
        if current_source == name and seq:
            pool = seq[:len(seq) - current_losing_run(seq)]   # leave the ongoing run out
        if len(pool) >= min_trades:
            return {"r": pool, "source": name, "worst_seen": longest_losing_run(seq),
                    "available": len(seq)}
    return {"r": [], "source": None, "worst_seen": 0, "available": best_available}


# ---------------------------------------------------------------- the report

def _plural(n: int) -> str:
    return "loss" if n == 1 else "losses"


def _where(source: Optional[str], market: Optional[str], markets: Optional[int] = None) -> str:
    """Where the run now is, as " (live, ZEPHUSDT)" or " (live, all 3 markets together)"; nothing
    when none of it is known."""
    if not market and markets and markets > 1:
        market = f"all {markets} markets together"
    bits = [b for b in (source, market) if b]
    return f" ({', '.join(bits)})" if bits else ""


def streak_report(*, r_multiples: Sequence[float], source: Optional[str], worst_seen: Optional[int] = None,
                  risk_per_trade_usd: Optional[float] = None, room_left_usd: Optional[float] = None,
                  current_run: Optional[int] = None, current_source: Optional[str] = None,
                  current_market: Optional[str] = None, current_markets: Optional[int] = None,
                  trades_available: Optional[int] = None,
                  horizons: Sequence[int] = HORIZONS, paths: int = PATHS, seed: int = SEED) -> Dict:
    """Assemble the report from values already chosen by :func:`choose_pool`. Pure: it reads
    nothing and changes nothing."""
    pool = [float(x) for x in (r_multiples or [])]
    n_avail = trades_available if trades_available is not None else len(pool)
    base = {"source": source, "trades_used": len(pool), "min_trades": MIN_TRADES,
            "current_run": current_run, "current_source": current_source,
            "current_market": current_market, "current_markets": current_markets,
            "method": ("Wins and losses that cluster make streaks longer than chance, so this "
                       "also draws in blocks of consecutive trades and keeps the longer answer.")}
    if source is None or len(pool) < MIN_TRADES:
        where = _where(current_source, current_market, current_markets)
        now = f" It has lost {current_run} in a row now{where}." if current_run else ""
        return {**base, "ok": False,
                "says": f"Not enough trades to say yet ({n_avail} of {MIN_TRADES}).{now}"}

    runs = {str(n): project(pool, n_trades=n, paths=paths, seed=seed) for n in horizons}
    main = str(max(horizons))
    typical, extreme = runs[main]["typical"], runs[main]["extreme"]
    if worst_seen is None:
        worst_seen = longest_losing_run(pool)
    avg_loss = _avg_loss_r(pool)

    cost_usd = reaches_floor = None
    risk = float(risk_per_trade_usd) if isinstance(risk_per_trade_usd, (int, float)) else None
    if risk and risk > 0 and avg_loss is not None:
        cost_usd = round(extreme * avg_loss * risk, 2)
        if isinstance(room_left_usd, (int, float)):
            reaches_floor = cost_usd >= float(room_left_usd)

    out = {**base, "ok": True,
           "horizons": {k: {"typical": v["typical"], "normal_up_to": v["extreme"]} for k, v in runs.items()},
           "typical": typical, "normal_up_to": extreme, "worst_seen": worst_seen,
           "past_normal": bool(isinstance(current_run, int) and current_run > extreme),
           "avg_loss_r": round(avg_loss, 2) if avg_loss is not None else None,
           "risk_per_trade_usd": round(risk, 2) if risk else None, "cost_usd": cost_usd,
           "room_left_usd": round(float(room_left_usd), 2) if isinstance(room_left_usd, (int, float)) else None,
           "reaches_floor": bool(reaches_floor)}

    says = (f"In {main} trades, {typical} {_plural(typical)} in a row is typical and {extreme} "
            f"is still normal.")
    if cost_usd is not None:
        says += f" At your ${risk:.2f} limit a trade, {extreme} in a row costs about ${cost_usd:.2f}."
        if reaches_floor:
            says += f" That alone would reach the ${out['room_left_usd']:.2f} room to the floor."
    elif not risk:
        says += " Set a risk-per-trade limit to see what that costs."
    if current_run:
        says += (f" It has lost {current_run} in a row now"
                 f"{_where(current_source, current_market, current_markets)}, "
                 + ("more than normal. Nothing was switched off." if out["past_normal"] else "which is normal."))
    out["says"] = says
    return out


# ---------------------------------------------------------------- reading from live state

def in_time_order(trades: Sequence[Dict]) -> List[Dict]:
    """Paper or backtest trades by the time they closed, whatever market they were on. Trades with
    no close time keep the order they came in, at the end."""
    def closed(t: Dict) -> float:
        ts = t.get("exit_ts")
        return ts if isinstance(ts, (int, float)) and not isinstance(ts, bool) else float("inf")
    return sorted(trades or [], key=closed)


def _live_by_market(rows, strategy: str, symbol: Optional[str]) -> Dict[str, List[float]]:
    """Closed live R multiples for this strategy, per market, oldest first. Filtered to one
    market when a symbol is given."""
    want = symbol.upper() if symbol else None
    markets = sorted({r.get("symbol") for r in rows
                      if r.get("strategy") == strategy and r.get("symbol")
                      and (want is None or str(r.get("symbol")).upper() == want)})
    out = {}
    for m in markets:
        seq = floor_odds.live_r_multiples([r for r in rows if r.get("symbol") == m], strategies={strategy})
        if seq:
            out[m] = seq
    return out


def _current(live: Sequence[float], paper: Sequence[float]):
    """The run the strategy is on now and where it was read: any closed live trade gives it from
    live, otherwise any closed paper trade gives it from paper, otherwise there is none. Both
    sequences are the very ones "normal" is drawn from, so the two are always counted alike."""
    for src, seq in (("live", live), ("paper", paper)):
        if seq:
            return current_losing_run(seq), src
    return None, None


def for_strategy(strategy: str, symbol: Optional[str], cfg: Dict, *,
                 risk_per_trade_usd: Optional[float] = None, room_left_usd: Optional[float] = None,
                 trader_obj=None, include_paper: bool = True,
                 paper_trades: Optional[Dict[str, List[Dict]]] = None,
                 paths: int = PATHS, seed: int = SEED) -> Dict:
    """The one shared reader. Reads the strategy's own trades (live journal, paper tracks, saved
    runs) and hands the pure maths to :func:`streak_report`. Never calls a venue. Guards each
    source so one unreadable source cannot hide the others or raise.

    ``include_paper`` is False for the live page, so it reads the journal and saved runs only.
    ``paper_trades`` (closed trades per market) lets the paper page pass what it already has, so no
    backtest is rerun.

    With no ``symbol`` the strategy is read as one: all its markets' trades in the order they closed.
    Both the run it is on now and what is normal come from that one sequence. Three markets that
    each lost their last 4 have lost 12 in a row, which is what the account felt.
    """
    from . import deployments, paper as paper_mod, state, trader as trader_mod

    try:
        rows = trader_obj.journal(5000) if trader_obj is not None else trader_mod.journal(5000)
    except Exception:  # noqa: BLE001
        rows = []
    try:
        live_by_mkt = _live_by_market(rows, strategy, symbol)
    except Exception:  # noqa: BLE001
        live_by_mkt = {}

    try:   # the journal reader puts whatever rows it is given in time order, one market or many
        live_seq = (live_by_mkt.get(symbol.upper(), []) if symbol
                    else floor_odds.live_r_multiples(rows, strategies={strategy}))
    except Exception:  # noqa: BLE001
        live_seq = []

    paper_by_mkt: Dict[str, List[Dict]] = {}
    if paper_trades is not None:
        paper_by_mkt = {k.upper(): v for k, v in paper_trades.items() if v}
    elif include_paper:
        try:
            syms = ([symbol.upper()] if symbol else
                    [d["symbol"] for d in deployments.for_strategy(strategy) if d.get("mode") == "paper"])
            for m in syms:
                if not m:
                    continue
                t = paper_mod.track(strategy, m, cfg, with_trades=True)
                trades = t.get("closed") or t.get("trades")
                if floor_odds.trade_r_multiples(trades):
                    paper_by_mkt[m.upper()] = trades
        except Exception:  # noqa: BLE001
            paper_by_mkt = {}
    here = paper_by_mkt.get(symbol.upper(), []) if symbol else [t for ts in paper_by_mkt.values() for t in ts]
    paper_seq = floor_odds.trade_r_multiples(in_time_order(here))

    backtest_r: List[float] = []
    try:
        runs = state.read_runs(strategy)
        run = paper_mod._pick_run(runs, symbol or "")   # this market's run, as the paper page picks it
        backtest_r = floor_odds.trade_r_multiples(in_time_order((run or {}).get("trades")))
    except Exception:  # noqa: BLE001
        backtest_r = []

    cur_run, cur_src = _current(live_seq, paper_seq)
    markets = [symbol.upper()] if symbol else sorted({"live": live_by_mkt, "paper": paper_by_mkt}.get(cur_src, {}))

    chosen = choose_pool(live_seq, paper_seq, backtest_r, current_source=cur_src)
    if risk_per_trade_usd is None:
        risk_per_trade_usd = (cfg.get("limits") or {}).get("max_risk_per_trade_usd")
    return {"strategy": strategy, "symbol": symbol,
            **streak_report(r_multiples=chosen["r"], source=chosen["source"],
                            worst_seen=chosen["worst_seen"], risk_per_trade_usd=risk_per_trade_usd,
                            room_left_usd=room_left_usd, current_run=cur_run,
                            current_source=cur_src,
                            current_market=markets[0] if cur_src and len(markets) == 1 else None,
                            current_markets=len(markets) if cur_src else None,
                            trades_available=chosen["available"], paths=paths, seed=seed)}
