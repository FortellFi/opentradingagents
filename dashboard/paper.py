"""The paper track: what a strategy has actually done since the day it was sent to paper.

Paper is the control group. It runs forever, alongside live, and the comparison between the
three tracks is the diagnostic:

* live behind paper        -> this venue is expensive: fees, slippage, latency, partials
* both behind the backtest -> the edge itself is decaying

For that comparison to mean anything, paper and the backtest have to be measured the same
way. So paper is not a second simulator: it is the same engine, run over the bars since the
deployment started. Identical rules by construction, and nothing to drift.

It is also derived rather than accumulated, so a restart loses nothing -- there is no paper
state to corrupt, only a date to remember.

ponytail: derived from the candle window the data source will serve. Paper that has run for
longer than that window silently starts at the oldest bar available, which ``from_ts`` and
``complete`` report rather than hide. Persist fills if anyone needs a paper run longer than
the available history.
"""
import time
from typing import Dict, List, Optional

from . import backtest, data, deployments, spec, state

DAY = 86_400.0
#: A backtest needs a minimum of bars before its numbers mean anything.
MIN_BARS = 50


def track(strategy: str, symbol: str, cfg: Dict, candles: Optional[List[dict]] = None) -> Dict:
    """What the paper deployment of one strategy and market has done since it started."""
    d = next((x for x in deployments.for_strategy(strategy, symbol) if x["mode"] == "paper"), None)
    if d is None:
        raise ValueError(f"{strategy} is not running on paper on {symbol.upper()}")
    s = spec.get(strategy)
    ex = cfg["execution"]
    since = d["since"]
    days = (time.time() - since) / DAY
    if candles is None:
        source = s.data or cfg["data"]["source"]
        candles = data.load(source, symbol, s.timeframe, 1500)
    window = [c for c in candles if c["ts"] >= since * 1000]
    base = {"strategy": strategy, "symbol": symbol.upper(), "since": since,
            "days": round(days, 1), "timeframe": s.timeframe}
    if len(window) < MIN_BARS:
        # Honest rather than wrong: a day-old daily strategy has no result yet, and saying
        # so is worth more than a return computed from four bars. The trade count is None
        # rather than 0 for the same reason -- the engine has not been run over this window,
        # so nothing here has counted the trades, and a printed 0 is a claim, not a count.
        return {**base, "bars": len(window), "complete": True, "from_ts": window[0]["ts"] if window else None,
                "metrics": None, "trades": None, "last_trade": None, "bars_need": MIN_BARS,
                "says": f"Started {_ago(days)}. Too early to say anything yet."}
    res = backtest.run(s, window, fee_bps=ex["fee_bps"], slippage_bps=ex["slippage_bps"],
                       oos_fraction=0.0)
    return {**base, "bars": res["bars"], "from_ts": res["from_ts"],
            # The candle window reaches back past the day this started, so the numbers cover
            # the whole run. False means paper has been going longer than the available
            # history and the figures begin later than the deployment did.
            "complete": candles[0]["ts"] <= since * 1000,
            "metrics": res["all"], "trades": res["all"]["trades"],
            "last_trade": _last_trade(res["trades"]),
            "equity_curve": res["equity_curve"],
            "says": _says(days, res["all"])}


def _last_trade(trades: List[dict]) -> Optional[Dict]:
    """The most recent round trip that actually closed. A trade still open is the position,
    which the live state already reports; this is the last thing that finished."""
    done = [t for t in trades if t["exit_reason"] != "end"]
    if not done:
        return None
    t = done[-1]
    cost = abs(t["entry"] * t["qty"]) or 1.0
    return {"side": t["side"], "exit_ts": t["exit_ts"], "exit_reason": t["exit_reason"],
            "pnl": round(t["pnl"], 2), "pnl_pct": round(t["pnl"] / cost * 100, 2),
            "r": round(t["r"], 2)}


def _ago(days: float) -> str:
    if days < 1:
        return "today"
    return "yesterday" if days < 2 else f"{int(days)} days ago"


def _says(days: float, m: Dict) -> str:
    verb = "up" if m["return_pct"] >= 0 else "down"
    return (f"Running {int(days)} days, {m['trades']} trades, {verb} "
            f"{abs(m['return_pct'])}% on pretend money.")


def readiness(t: Dict, cfg: Dict) -> Dict:
    """Is this paper track long enough and busy enough to risk real money on?

    Two plain conditions -- enough days, enough trades -- because the question a user is
    really asking is "has this been tested on anything other than luck". The pass rules did
    that job for the backtest; this does it for the forward test.
    """
    need = cfg["promotion"]
    trades = t["trades"] or 0          # None means not counted yet, which is not yet enough
    days_short = max(0, need["paper_days_min"] - int(t["days"]))
    trades_short = max(0, need["paper_trades_min"] - trades)
    have = {"days": int(t["days"]), "days_need": need["paper_days_min"],
            "trades": trades, "trades_need": need["paper_trades_min"]}
    if not days_short and not trades_short:
        return {"ready": True, "says": "Ready for real money.", **have}
    missing = []
    if days_short:
        missing.append(f"{days_short} more day" + ("s" if days_short != 1 else ""))
    if trades_short:
        missing.append(f"{trades_short} more trade" + ("s" if trades_short != 1 else ""))
    return {"ready": False, "says": "Not yet - needs " + " and ".join(missing) + ".", **have}


def check_ready(strategy: str, symbol: str, cfg: Dict, anyway: bool = False) -> Dict:
    """Refuse to take a strategy live before its forward test says anything.

    This lives at the doors rather than inside ``go_live`` because it needs candles, and the
    gates that guard the engine itself must not depend on a data source being reachable.
    ``anyway`` is the escape hatch for someone who has read the number and decided.
    """
    t = track(strategy, symbol, cfg)
    r = readiness(t, cfg)
    if not r["ready"] and not anyway:
        raise ValueError(f"{strategy} on {symbol.upper()} is not ready for real money. {r['says']} "
                         f"Pass --anyway if you have read that and still want to.")
    return {**r, "track": t}


def tracks(cfg: Dict) -> List[Dict]:
    """Every paper deployment, with its readiness. A strategy that has gone live keeps its
    row here, tagged with where else it is running, because paper is still the control."""
    out = []
    for row in deployments.summary():
        if not row["paper"]:
            continue
        try:
            t = track(row["strategy"], row["symbol"], cfg)
        except Exception as e:  # noqa: BLE001 - one unreachable data source must not hide the rest
            out.append({"strategy": row["strategy"], "symbol": row["symbol"], "error": str(e)})
            continue
        t["readiness"] = readiness(t, cfg)
        t["also_live_on"] = [d["venue"] for d in row["live"]]
        out.append(t)
    return out
