"""How likely an account is to reach its loss floor, given the room left and how the
deployed strategies actually trade.

Good strategies have losing streaks. When the room left to the floor
(``limits.max_total_loss_usd``, measured from the connection's baseline) is only a few times
the risk per trade, luck alone can end an account or an evaluation before the edge ever shows.
This module says how likely that is, so the user can see the trade-off at smaller risk sizes.

It is **report-only**. It never changes a limit or a setting, and it never names one number
as "the" answer: it gives the table and lets the user decide.

The maths is a Monte Carlo with a fixed seed, pure standard library:

* Each path plays the next ``n_trades`` trades. Each trade draws one outcome in R multiples
  (profit or loss divided by the risk at entry) from the pool of real outcomes, with
  replacement, and moves the account by ``R * risk_per_trade``.
* The floor is reached the first time the running total falls to ``-room_left``. That is an
  absolute equity line, so a path that touches it is closed there even if it would recover.
* The same random draws are reused across the risk-per-trade sizes, so the only thing that
  changes between rows of the table is the sizing, not the luck.

The R multiples come from the deployed strategies, in this fallback order, labelled so the
reader knows which was used: live trades, then paper trades, then backtests.
"""
import random
import statistics
from typing import Dict, List, Optional, Sequence, Tuple

#: A fixed seed so the same inputs always give the same table. Not a setting: a report that
#: moved every time it was read would not be a report.
SEED = 1729
#: How many trades ahead each path plays, and how many paths. 5000 paths of 50 trades is
#: a steady estimate in a fraction of a second, pure stdlib.
N_TRADES = 50
PATHS = 5000
#: The current risk-per-trade limit, and smaller sizes, so the trade-off is visible. These
#: are fractions of ``max_risk_per_trade_usd``; nothing here changes the limit itself.
RISK_FRACTIONS = (1.0, 0.75, 0.5)

#: Below this many trades the pool is too small to say anything honest.
MIN_TRADES = 5


# ---------------------------------------------------------------- reading R multiples

def _close(a: float, b: float, rel: float = 1e-6, absolute: float = 1e-9) -> bool:
    return abs(a - b) <= max(rel * max(abs(a), abs(b)), absolute)


def _match_open(opens: List[Dict], closed: Dict) -> Optional[Dict]:
    """Find and remove the earliest ``opened`` event that this ``closed`` event finishes.

    The journal records the stop on the ``opened`` event but the realised P&L on the
    ``closed`` one, so the risk at entry is only knowable by joining the two. They are matched
    on the connection, market, side and the entry price and quantity the close copied from the
    position it closed."""
    for i, o in enumerate(opens):
        if (o.get("connection") == closed.get("connection")
                and o.get("symbol") == closed.get("symbol")
                and o.get("side") == closed.get("side")
                and o.get("entry") is not None and closed.get("entry") is not None
                and _close(float(o["entry"]), float(closed["entry"]))
                and o.get("qty") is not None and closed.get("qty") is not None
                and _close(float(o["qty"]), float(closed["qty"]))):
            return opens.pop(i)
    return None


def _day(ts) -> Optional[int]:
    """The UTC day number of a time in seconds or milliseconds, None without one."""
    if not isinstance(ts, (int, float)) or isinstance(ts, bool) or ts <= 0:
        return None
    return int((ts / 1000 if ts >= 1e11 else ts) // 86_400)


def live_r_multiples(rows: Sequence[Dict], strategies: Optional[set] = None) -> List[float]:
    """The results of ``live_r_dated`` without their days."""
    return [r for r, _ in live_r_dated(rows, strategies)]


def live_r_dated(rows: Sequence[Dict], strategies: Optional[set] = None) -> List[Tuple[float, Optional[int]]]:
    """``(R multiple, UTC day it closed on)`` of closed live trades, oldest first.

    ``rows`` is the trade journal (``trader.journal``). R is the realised P&L divided by the
    risk at entry (``|entry - stop| * qty``). Trades with no stop, no P&L, or no matching open
    are skipped rather than guessed at. ``strategies`` limits it to the deployed ones.

    The journal is served newest-first, so the rows are read chronologically here (open before
    its close on the same second) to join each close to the position it finishes, whatever
    order the caller passes them in."""
    opens: List[Dict] = []
    out: List[Tuple[float, Optional[int]]] = []
    ordered = sorted(rows, key=lambda e: (e.get("at", 0), 0 if e.get("event") == "opened" else 1))
    for e in ordered:
        if strategies is not None and e.get("strategy") not in strategies:
            continue
        ev = e.get("event")
        if ev == "opened":
            opens.append(e)
        elif ev == "closed" and e.get("pnl") is not None:
            o = _match_open(opens, e)
            if o is None:
                continue
            entry, stop, qty = o.get("entry"), o.get("stop"), o.get("qty")
            if entry is None or stop is None or not qty:
                continue
            risk = abs(float(entry) - float(stop)) * float(qty)
            if risk <= 0:
                continue
            out.append((float(e["pnl"]) / risk, _day(e.get("at"))))
    return out


def trade_r_multiples(trades: Optional[Sequence[Dict]]) -> List[float]:
    """The results of ``trade_r_dated`` without their days."""
    return [r for r, _ in trade_r_dated(trades)]


def trade_r_dated(trades: Optional[Sequence[Dict]]) -> List[Tuple[float, Optional[int]]]:
    """``(R multiple, UTC day it closed on)`` of paper or backtest trades, which already carry an
    ``r`` field (P&L over the risk at entry). Trades still open (no round trip) are skipped."""
    if not trades:
        return []
    out = []
    for t in trades:
        if t.get("exit_reason") == "end":   # still open: not a finished outcome
            continue
        r = t.get("r")
        if isinstance(r, (int, float)):
            out.append((float(r), _day(t.get("exit_ts"))))
    return out


def gather_r_multiples(live: Sequence[float], paper: Sequence[float],
                       backtest: Sequence[float], min_trades: int = MIN_TRADES) -> Dict:
    """Pick the R-multiple pool by the fallback order live -> paper -> backtest, and say which
    was used. A source counts only when it has at least ``min_trades`` outcomes; otherwise the
    next one is tried. Returns ``{"r", "source", "n"}`` with ``source`` None when none qualify."""
    for name, pool in (("live", live), ("paper", paper), ("backtest", backtest)):
        r = [float(x) for x in (pool or [])]
        if len(r) >= min_trades:
            return {"r": r, "source": name, "n": len(r)}
    return {"r": [], "source": None, "n": 0}


# ---------------------------------------------------------------- the Monte Carlo

def _draws(r_multiples: Sequence[float], n_trades: int, paths: int, seed: int) -> List[List[float]]:
    """``paths`` sequences of ``n_trades`` outcomes, sampled with replacement from the pool.
    Built once from the seed and reused across risk sizes, so the only thing that differs
    between table rows is the sizing, not the luck."""
    rng = random.Random(seed)
    pool = list(r_multiples)
    k = len(pool)
    return [[pool[rng.randrange(k)] for _ in range(n_trades)] for _ in range(paths)]


def _run(draws: List[List[float]], room_left_usd: float, risk_usd: float, n_trades: int) -> Dict:
    reached = 0
    hits: List[int] = []
    for path in draws:
        cum = 0.0
        for i in range(n_trades):
            cum += path[i] * risk_usd
            if cum <= -room_left_usd:
                reached += 1
                hits.append(i + 1)
                break
    paths = len(draws) or 1
    return {"prob": reached / paths, "reached": reached, "paths": len(draws),
            "median_trades_to_floor": statistics.median(hits) if hits else None}


def simulate(room_left_usd: float, risk_per_trade_usd: float, r_multiples: Sequence[float], *,
             n_trades: int = N_TRADES, paths: int = PATHS, seed: int = SEED,
             draws: Optional[List[List[float]]] = None) -> Dict:
    """Probability of reaching the floor within ``n_trades``, and the median trades to the
    floor among the paths that reach it.

    * ``room_left_usd <= 0``: the floor is already reached. Probability 1, zero trades.
    * ``risk_per_trade_usd <= 0``: sizing cannot move the account, so the probability is 0.

    ``draws`` lets a caller share one set of random paths across several risk sizes."""
    if room_left_usd <= 0:
        return {"prob": 1.0, "reached": paths, "paths": paths, "median_trades_to_floor": 0}
    if risk_per_trade_usd <= 0 or not r_multiples:
        return {"prob": 0.0, "reached": 0, "paths": paths, "median_trades_to_floor": None}
    if draws is None:
        draws = _draws(r_multiples, n_trades, paths, seed)
    return _run(draws, room_left_usd, risk_per_trade_usd, n_trades)


def odds_table(room_left_usd: float, max_risk_per_trade_usd: float, r_multiples: Sequence[float], *,
               n_trades: int = N_TRADES, paths: int = PATHS, seed: int = SEED,
               fractions: Sequence[float] = RISK_FRACTIONS) -> List[Dict]:
    """One row per risk-per-trade size: the size in dollars, the fraction of the limit it is,
    the probability of reaching the floor within ``n_trades``, and the median trades to it.
    Every row reuses the same random draws, so the rows differ only by sizing."""
    draws = _draws(r_multiples, n_trades, paths, seed) if (room_left_usd > 0 and r_multiples) else None
    rows = []
    for f in fractions:
        risk = round(max_risk_per_trade_usd * f, 2)
        res = simulate(room_left_usd, risk, r_multiples, n_trades=n_trades, paths=paths,
                       seed=seed, draws=draws)
        rows.append({"risk_fraction": f, "risk_per_trade_usd": risk, **res})
    return rows


# ---------------------------------------------------------------- a full account report

def _room_left(room_to_floor: Optional[float], venue_loss_room: Optional[float]) -> Dict:
    """The binding room and which line it is. When the venue reports its own loss room, the
    smaller of the two binds: whichever closes the account first."""
    opts = []
    if isinstance(room_to_floor, (int, float)):
        opts.append(("your floor", float(room_to_floor)))
    if isinstance(venue_loss_room, (int, float)):
        opts.append(("the venue", float(venue_loss_room)))
    if not opts:
        return {"room_left_usd": None, "room_basis": None}
    basis, val = min(opts, key=lambda kv: kv[1])
    return {"room_left_usd": round(val, 2), "room_basis": basis}


def account_report(*, room_to_floor: Optional[float], venue_loss_room: Optional[float],
                   max_risk_per_trade_usd: Optional[float], r_multiples: Sequence[float],
                   source: Optional[str], n_trades: int = N_TRADES, paths: int = PATHS,
                   seed: int = SEED, fractions: Sequence[float] = RISK_FRACTIONS) -> Dict:
    """Assemble the report for one account from values already read elsewhere.

    Pure: it takes the room (its two possible bounds), the per-trade risk limit, the R-multiple
    pool and its source label, and returns the table. It reads nothing and changes nothing."""
    room = _room_left(room_to_floor, venue_loss_room)
    base = {"source": source, "n_trades": n_trades, "paths": paths, "seed": seed,
            "trades_used": len(r_multiples), **room}
    if room["room_left_usd"] is None:
        return {**base, "ok": False,
                "says": "Cannot read the room left to the floor for this account yet."}
    if max_risk_per_trade_usd is None or max_risk_per_trade_usd <= 0:
        return {**base, "ok": False,
                "says": "Set a risk-per-trade limit (max_risk_per_trade_usd) to estimate this."}
    if source is None or len(r_multiples) < MIN_TRADES:
        return {**base, "ok": False,
                "says": "Not enough trades to estimate the odds yet."}
    rows = odds_table(room["room_left_usd"], max_risk_per_trade_usd, r_multiples,
                      n_trades=n_trades, paths=paths, seed=seed, fractions=fractions)
    full = next((r for r in rows if _close(r["risk_fraction"], 1.0)), rows[0])
    pct = round(full["prob"] * 100, 1)
    says = (f"About {pct}% chance of reaching the floor within {n_trades} trades at the current "
            f"risk size, from {len(r_multiples)} {source} trades. Smaller risk, lower odds; "
            f"the table shows the trade-off. You decide.")
    return {**base, "ok": True, "max_risk_per_trade_usd": round(float(max_risk_per_trade_usd), 2),
            "rows": rows, "says": says}


# ---------------------------------------------------------------- reading from live state

def collect_r_multiples(cfg: Dict, trader_obj, min_trades: int = MIN_TRADES) -> Dict:
    """Read the R-multiple pool for the deployed strategies from the live state, trying each
    source in turn: live trades, then paper, then backtests. Each source is guarded: one
    unreachable data source (a paper track whose candles will not load offline, say) must not
    hide the others or raise.

    ``groups`` holds the same results with the day each closed on, one list per strategy (and per
    market on paper), for ``odds``. A pooled backtest counts there only for the markets the
    strategy runs on, else its pace would be that of the whole list.

    ``min_trades`` is how many a source needs to be used. When none has that many, ``source`` is
    None and ``groups`` holds the longest history there was, so a report can say how short it is."""
    from . import deployments, state, trader as trader_mod
    deployed = deployments.summary()
    markets: Dict[str, set] = {}
    for row in deployed:
        markets.setdefault(row["strategy"], set()).add(row.get("symbol"))

    def done(source: str, groups: List[List], r: List[float]) -> Dict:
        return {**gather_r_multiples(*(r if s == source else [] for s in ("live", "paper", "backtest")),
                                     min_trades=min_trades), "groups": groups}

    def size(groups: List[List]) -> int:
        return sum(map(len, groups))

    live: List = []
    try:
        live = live_r_dated(trader_mod.journal(5000), set(markets) or None)
    except Exception:  # noqa: BLE001
        pass
    if len(live) >= min_trades:
        return done("live", [live], [r for r, _ in live])

    from . import paper
    groups = []
    for row in deployed:
        if not row.get("paper"):
            continue
        try:
            t = paper.track(row["strategy"], row["symbol"], cfg, with_trades=True)
            groups.append(trade_r_dated(t.get("closed") or t.get("trades")))
        except Exception:  # noqa: BLE001
            continue
    if size(groups) >= min_trades:
        return done("paper", groups, [r for g in groups for r, _ in g])

    short = max([live], groups, key=size)
    groups, every = [], []
    for name in markets:
        runs = state.read_runs(name)
        if not runs:
            continue
        trades = max(runs, key=lambda r: r.get("n", 0)).get("trades") or []
        here = [t for t in trades if t.get("symbol") in markets[name]] or trades
        groups.append(trade_r_dated(here))
        every += trade_r_multiples(trades)
    got = done("backtest", groups, every)
    return got if got["source"] else {**got, "groups": max(groups, short, key=size)}


def reports(cfg: Dict, trader_obj, *, n_trades: int = N_TRADES, paths: int = PATHS,
            seed: int = SEED, fractions: Sequence[float] = RISK_FRACTIONS,
            pool: Optional[Dict] = None, floors: Optional[Dict] = None) -> Dict:
    """One report per connection, read from the live trader and the deployed strategies.

    This is the only part that touches the account (through ``trader_obj.floors()``, the same
    read the trading status already does) and the strategy history. The maths it hands off to
    ``account_report`` is pure. ``pool`` and ``floors``, when the caller has them, are not read again."""
    pool = collect_r_multiples(cfg, trader_obj) if pool is None else pool
    limits = cfg.get("limits") or {}
    max_risk = limits.get("max_risk_per_trade_usd")
    try:
        floors = trader_obj.floors() if floors is None else floors
    except Exception:  # noqa: BLE001
        floors = {}
    out: Dict[str, Dict] = {}
    for name, f in floors.items():
        total_floor = f.get("max_total_loss_usd")
        account_loss = f.get("account_loss")
        room_to_floor = (round(float(total_floor) - float(account_loss), 2)
                         if isinstance(total_floor, (int, float)) and isinstance(account_loss, (int, float))
                         else None)
        out[name] = account_report(
            room_to_floor=room_to_floor, venue_loss_room=f.get("venue_loss_room"),
            max_risk_per_trade_usd=max_risk, r_multiples=pool["r"], source=pool["source"],
            n_trades=n_trades, paths=paths, seed=seed, fractions=fractions)
    return {"connections": out, "source": pool["source"], "trades_used": pool["n"]}
