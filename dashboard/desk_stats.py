"""Read-only aggregates for the Desk, computed from the append-only trade journal.

Nothing here opens, closes or changes a trade. It reads the ``closed`` records the trader
already writes to ``trades.jsonl`` and turns them into the per-strategy scorecard and the
account equity series the Desk draws. One pure function, so the dashboard endpoint is a thin
caller and the tests feed it journal rows directly.

A ``closed`` record carries: ``at`` (unix seconds), ``strategy``, ``symbol``, ``side``,
``qty``, ``entry``, ``exit``, ``pnl`` (realised dollars; may be ``None`` when the exit price
was never known), ``connection``. We count every close as a round trip; a close with a
numeric ``pnl`` also counts toward wins/losses and the realised total and the equity curve.
"""
import math
from typing import Dict, List, Optional


def _is_num(v) -> bool:
    # A finite number only: one NaN would turn every sum it reaches into NaN, and the page's JSON
    # cannot carry it.
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def utc_day_start(now: float) -> float:
    """Start of the current UTC day, in unix seconds. Kept local so this module needs nothing
    from ``risk`` and stays importable on its own in a test."""
    return now - (now % 86400)


def scorecards(rows: List[dict], now: Optional[float] = None) -> Dict:
    """Aggregate closed trades into per-strategy scorecards, an account equity series, and the
    list of trades closed since the start of the UTC day.

    ``rows`` is the journal in any order (the live endpoint hands it newest-first); we sort by
    ``at`` ascending so the equity curves accumulate in time order regardless.
    """
    import time as _time
    if now is None:
        now = _time.time()
    day0 = utc_day_start(now)

    closed = [r for r in rows if r.get("event") == "closed"]
    closed.sort(key=lambda r: (r.get("at") or 0))

    strategies: Dict[str, dict] = {}
    equity: List[list] = []
    today: List[dict] = []
    cum = 0.0
    total_trades = total_wins = total_losses = 0
    total_pnl = 0.0

    for r in closed:
        strat = r.get("strategy") or "unknown"
        at = r.get("at")
        pnl = r.get("pnl")
        has_pnl = _is_num(pnl)
        sc = strategies.setdefault(strat, {
            "strategy": strat, "trades": 0, "wins": 0, "losses": 0,
            "win_pct": None, "realised_pnl": 0.0, "last_close_at": None,
            "equity": [], "decided": 0,
        })
        sc["trades"] += 1
        total_trades += 1
        sc["last_close_at"] = at if at is not None else sc["last_close_at"]
        if has_pnl:
            sc["realised_pnl"] = round(sc["realised_pnl"] + pnl, 6)
            sc["decided"] += 1
            if pnl > 0:
                sc["wins"] += 1
                total_wins += 1
            else:
                sc["losses"] += 1
                total_losses += 1
            cum = round(cum + pnl, 6)
            total_pnl = round(total_pnl + pnl, 6)
            if at is not None:
                equity.append([at, cum])
                sc["equity"].append([at, round(sc["realised_pnl"], 6)])
        if at is not None and at >= day0:
            today.append({"strategy": strat, "symbol": r.get("symbol"), "side": r.get("side"),
                          "pnl": pnl if has_pnl else None, "at": at,
                          "connection": r.get("connection")})

    for sc in strategies.values():
        sc["win_pct"] = round(sc["wins"] / sc["decided"] * 100, 1) if sc["decided"] else None

    today.sort(key=lambda t: -(t.get("at") or 0))
    return {
        "strategies": strategies,
        "equity": equity,
        "today_closed": today,
        "totals": {"realised_pnl": round(total_pnl, 6), "trades": total_trades,
                   "wins": total_wins, "losses": total_losses,
                   "win_pct": round(total_wins / (total_wins + total_losses) * 100, 1)
                   if (total_wins + total_losses) else None},
    }
