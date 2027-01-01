"""Report-only what-if scenarios for the What if page.

Two things live here, both read-only and both off the trading loop:

* :func:`pools` reads the three result pools (live trades, paper trades, backtests) that the
  "Based on" selector offers. Each pool is a list of trips, one closed trade each, with its R
  multiple, its close time and its strategy, so the page can build the result, the worst drop,
  the curve and the per-strategy rows from the chosen pool and nothing else. The live pool is
  scoped to the account in view, the same way :func:`whatif.build` scopes its real trades.
* :func:`size_report` answers "a different trade size". It scales the chosen pool's result by
  **planned risk only** (R multiples are P&L over the risk at entry, so a result at a new risk
  size is ``R * risk``), and it takes the chance of reaching the loss limit from
  :mod:`floor_odds` (:func:`floor_odds.simulate`), never a new formula.

Nothing here sends an order or changes a setting. Below :data:`MIN_BASIS` trades a pool is too
small to say a chance, so the report shows the count and says "not enough trades" and no number.
"""
import statistics
from typing import Any, Dict, List, Optional, Sequence

from . import floor_odds

#: Below this many trades in the chosen pool, show the count but no loss-limit chance.
MIN_BASIS = 20

#: A trip: {"r": float, "at": int|None, "strategy": str|None}. The live pool also keeps the
#: planned risk of each trade, so "now" can use the risk the real trades actually carried.
Trip = Dict[str, Any]


def _account_trips(account: str) -> List[Dict[str, Any]]:
    """The current account's closed real trades as trips with R, close time, strategy and the
    planned risk each carried. The trade log is read and scoped to ``account`` exactly as
    :func:`whatif.build` does (``accounts.scope(accounts.attribute(log), account)``), so the live
    pool never mixes an ended account in. Read-only."""
    from . import accounts, review, state, whatif
    try:
        log = whatif._read_jsonl(state.home() / "trades.jsonl")
        if account and account != "all":
            log = accounts.scope(accounts.attribute(log), account)
        out = []
        for t in review.build_trips(log):
            pr, pnl, closed = getattr(t, "planned_risk", None), getattr(t, "pnl", None), getattr(t, "closed_at", None)
            if pr and pnl is not None and closed is not None and float(pr) > 0:
                out.append({"r": round(float(pnl) / float(pr), 4), "at": int(closed),
                            "strategy": getattr(t, "strategy", None), "risk": float(pr)})
        return out
    except Exception:  # noqa: BLE001 - one unreadable source must not hide the others
        return []


def _trip_from_trade(tr: Dict, strategy: str) -> Optional[Dict[str, Any]]:
    """A paper or backtest trade (which carries an ``r`` and ``exit_ts``) as a trip, or ``None``
    for a still-open or unknown-result row, matching :func:`floor_odds.trade_r_dated`."""
    if not isinstance(tr, dict) or tr.get("exit_reason") == "end":
        return None
    r = tr.get("r")
    if not isinstance(r, (int, float)) or r != r:  # None or NaN: neither a win nor a loss
        return None
    # exit_ts is a candle time in milliseconds; the page's day labels and the real-trade close
    # times are in seconds, so normalise to seconds here.
    at = tr.get("exit_ts")
    if isinstance(at, (int, float)) and at > 1e12:
        at = int(at / 1000)
    return {"r": float(r), "at": at, "strategy": strategy}


def _paper_trips(deployed, cfg) -> List[Dict[str, Any]]:
    from . import paper
    out = []
    for row in deployed:
        if not row.get("paper"):
            continue
        try:
            t = paper.track(row["strategy"], row["symbol"], cfg, with_trades=True)
            for tr in (t.get("closed") or t.get("trades") or []):
                trip = _trip_from_trade(tr, row["strategy"])
                if trip:
                    out.append(trip)
        except Exception:  # noqa: BLE001
            continue
    return out


def _backtest_trips(markets) -> List[Dict[str, Any]]:
    from . import state as st
    out = []
    for name in markets:
        runs = st.read_runs(name)
        if not runs:
            continue
        best = max(runs, key=lambda r: r.get("n", 0) if isinstance(r.get("n", 0), (int, float)) else 0)
        trades = best.get("trades")
        trades = [t for t in trades if isinstance(t, dict)] if isinstance(trades, list) else []
        here = [t for t in trades if t.get("symbol") in markets[name]] or trades
        for tr in here:
            trip = _trip_from_trade(tr, name)
            if trip:
                out.append(trip)
    return out


def _default_basis(bases: Dict[str, int], floor_source: Optional[str]) -> Optional[str]:
    """Which pool the selector starts on: the real trades when there are enough of them, else the
    first that has enough (paper, then past tests), else whatever :mod:`floor_odds` would pick,
    else the largest. Item 8: real under 20 and paper 20 or more starts on paper."""
    for k in ("live", "paper", "backtest"):
        if bases.get(k, 0) >= MIN_BASIS:
            return k
    if floor_source in bases:
        return floor_source
    return max(bases, key=lambda k: bases.get(k, 0)) if any(bases.values()) else None


def replayed(cfg: Dict) -> Dict[str, List[Dict[str, Any]]]:
    """The two pools that take time: the paper trades (every paper track is replayed, which can take
    many seconds) and the past tests. The dashboard works them out on a thread of their own."""
    from . import deployments
    deployed = deployments.summary()
    markets: Dict[str, set] = {}
    for row in deployed:
        markets.setdefault(row["strategy"], set()).add(row.get("symbol"))
    return {"paper": _paper_trips(deployed, cfg), "backtest": _backtest_trips(markets)}


def pools(cfg: Dict, trader_obj, account: str = "current", ready: Optional[Dict] = None) -> Dict[str, Any]:
    """The three pools as trip lists, plus the default basis and the median risk the real trades
    carried (``now_risk_real``, ``None`` when there is no real trade). Each read is guarded on its
    own. Pure of writes."""
    ready = ready if ready is not None else replayed(cfg)   # ``replayed`` from before, when given
    live = _account_trips(account)
    paper_t, bt = ready["paper"], ready["backtest"]

    g = floor_odds.gather_r_multiples([t["r"] for t in live], [t["r"] for t in paper_t],
                                      [t["r"] for t in bt])
    bases = {"live": len(live), "paper": len(paper_t), "backtest": len(bt)}
    risks = [t["risk"] for t in live if t.get("risk")]
    return {"live": live, "paper": paper_t, "backtest": bt,
            "default": _default_basis(bases, g.get("source")),
            "now_risk_real": round(statistics.median(risks), 4) if risks else None}


def account_room(cfg: Dict, account: str = "current"):
    """Room to the loss limit for the current account, from the local account record only (never a
    venue request). Used when the live venue room is not on hand (offline, or before the first floor
    loop). The floor is the tightest of the shared limit, the connection's own and the account's own
    (``risk.with_account_floor``), and the room is the risk module's own sum (``risk.loss_room``).
    Returns the room in dollars, or None. Read-only."""
    from . import accounts, risk, state
    def _finite(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")
    try:
        data = accounts.load(strict=False)
        conns = data.get("connections") or {}
        rec = state.read_json("connections.json", {}) or {}
        cur = next((cn for cn, c in conns.items() if c.get("current")), None)
        c = conns.get(cur) or {}
        k = c.get("current")
        a = (data.get("accounts") or {}).get(k) if k and not c.get("removed_at") else None
        if not a:
            return None
        lim = risk.with_account_floor(
            risk.with_account_floor((cfg.get("limits") or {}), (rec.get(cur) or {}).get("max_total_loss_usd")),
            a.get("floor_usd"))
        value = a.get("last_equity")
        base = (rec.get(cur) or {}).get("baseline_equity")
        if _finite(value) and _finite(base) and base > 0 and _finite(lim.get("max_total_loss_usd")):
            room = risk.loss_room({"account_loss": float(base) - float(value)}, lim, None)["room_to_floor_usd"]
            return float(room) if _finite(room) else None
        return None
    except Exception:  # noqa: BLE001
        return None


def _one_sign(rs: Sequence[float]) -> bool:
    """True when every trade won or every trade lost: a floor chance then has no meaning."""
    return all(r >= 0 for r in rs) or all(r <= 0 for r in rs)


def chance(room_left_usd: Optional[float], risk_usd: Optional[float], r_multiples: Sequence[float],
           *, n_trades: int = floor_odds.N_TRADES, paths: int = floor_odds.PATHS,
           seed: int = floor_odds.SEED) -> Optional[float]:
    """The probability of reaching the loss limit at ``risk_usd``, straight from
    :func:`floor_odds.simulate`. ``None`` when the room, the risk or the pool is missing, the pool
    is below :data:`MIN_BASIS`, or the pool has only wins or only losses. Never a formula of its
    own."""
    if room_left_usd is None or risk_usd is None or risk_usd <= 0:
        return None
    if len(r_multiples) < MIN_BASIS or _one_sign(r_multiples):
        return None
    res = floor_odds.simulate(float(room_left_usd), float(risk_usd), list(r_multiples),
                              n_trades=n_trades, paths=paths, seed=seed)
    return round(res["prob"], 4)


def size_report(*, risk_usd: float, now_risk_usd: Optional[float], now_risk_is_cap: bool,
                room_left_usd: Optional[float], room_known: bool, pools_dated: Dict[str, Any],
                basis: Optional[str] = None, n_trades: int = floor_odds.N_TRADES,
                paths: int = floor_odds.PATHS, seed: int = floor_odds.SEED) -> Dict[str, Any]:
    """The "a different trade size" answer, pure.

    The chosen pool's trips travel in the result so the page builds the result, the worst drop,
    the curve and the per-strategy rows from them (``R * risk``). The loss-limit chance comes from
    :func:`chance` (floor_odds) at the current risk and at ``risk_usd``.
    """
    bases = {k: len(pools_dated.get(k) or []) for k in ("live", "paper", "backtest")}
    default = pools_dated.get("default")
    chosen = basis if (basis in bases) else default
    trips = list(pools_dated.get(chosen) or []) if chosen else []
    used = len(trips)
    enough = used >= MIN_BASIS
    r_multiples = [t["r"] for t in trips]
    per_strategy = bool(trips) and all(t.get("strategy") for t in trips)

    ch_now = chance(room_left_usd, now_risk_usd, r_multiples, n_trades=n_trades, paths=paths, seed=seed)
    ch_wi = chance(room_left_usd, risk_usd, r_multiples, n_trades=n_trades, paths=paths, seed=seed)

    name = {"live": "real", "paper": "paper", "backtest": "past-test"}.get(chosen, chosen or "")
    if not chosen or not used:
        note = "No result pool yet. There are no trades to base this on."
    elif not enough:
        note = f"{used} {name} trade{'s' if used != 1 else ''} behind this, not enough trades to say a chance."
    elif _one_sign(r_multiples):
        note = (f"{used} {name} trade{'s' if used != 1 else ''} behind this, all the same way, so a "
                f"loss-limit chance has no meaning here.")
    else:
        note = (f"{used} {name} trade{'s' if used != 1 else ''} behind this. An estimate from past prices, "
                f"not advice. Costs and the smallest order a venue takes can differ at another size. "
                f"The loss-limit chance is a simulation of the next {n_trades} trades.")

    return {"bases": bases, "basis": chosen, "default": default, "used": used, "enough": enough,
            "trips": trips, "per_strategy": per_strategy,
            "room_left_usd": None if room_left_usd is None else round(float(room_left_usd), 2),
            "room_known": bool(room_known),
            "now_risk_usd": None if now_risk_usd is None else round(float(now_risk_usd), 4),
            "now_risk_is_cap": bool(now_risk_is_cap),
            "risk_usd": round(float(risk_usd), 4),
            "chance_now": ch_now, "chance_whatif": ch_wi,
            "n_trades": n_trades, "note": note}
