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

It is warmed up the way the live signal is: ``generate`` sees the strategy's ``lookback`` of
history from before the start, and only what it enters from the start on counts. Without
that, a 4h strategy said nothing for 50 bars (8 days), and one with a 300-bar lookback
decided on truncated indicators for 50 days while the live signal, on full history, said
something else.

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
    start = next((i for i, c in enumerate(candles) if c["ts"] >= since * 1000), len(candles))
    # The candles reach back past the day this started, so the numbers cover the whole run.
    # False means paper has run longer than the history on hand: the oldest `lookback` bars
    # become the warm-up and the figures begin after them, later than the deployment did.
    complete = bool(candles) and candles[0]["ts"] <= since * 1000
    if not complete:
        start = min(s.lookback, len(candles))
    window, warm = candles[start:], candles[max(0, start - s.lookback):start]
    base = {"strategy": strategy, "symbol": symbol.upper(), "since": since,
            "days": round(days, 1), "timeframe": s.timeframe, "complete": complete,
            "from_ts": window[0]["ts"] if window else None, "warmup_bars": len(warm)}
    res = None
    if window and len(warm) + len(window) >= 50:
        res = backtest.run(s, warm + window, fee_bps=ex["fee_bps"], slippage_bps=ex["slippage_bps"],
                           oos_fraction=0.0, trade_from_ts=window[0]["ts"])
    trades = res["trades"] if res else []
    # what paper holds right now: the run's last trade, if the run ended inside it
    position = ({k: trades[-1][k] for k in ("side", "entry", "entry_ts")}
                if trades and trades[-1]["exit_reason"] == "end" else None)
    if res is None or len(window) < MIN_BARS:
        # Honest rather than wrong: a return computed from four bars is not a result. What it
        # has done so far -- trades, and the position it is in -- is still a fact worth showing.
        return {**base, "bars": len(window), "metrics": None, "position": position,
                "trades": len(trades),
                "says": f"Started {_ago(days)}. Too early to say anything yet."}
    return {**base, "bars": res["bars"], "metrics": res["all"], "trades": res["all"]["trades"],
            "position": position, "equity_curve": res["equity_curve"],
            "says": _says(days, res["all"])}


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
    days_short = max(0, need["paper_days_min"] - int(t["days"]))
    trades_short = max(0, need["paper_trades_min"] - t["trades"])
    if not days_short and not trades_short:
        return {"ready": True, "says": "Ready for real money."}
    missing = []
    if days_short:
        missing.append(f"{days_short} more day" + ("s" if days_short != 1 else ""))
    if trades_short:
        missing.append(f"{trades_short} more trade" + ("s" if trades_short != 1 else ""))
    return {"ready": False, "says": "Not yet - needs " + " and ".join(missing) + "."}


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
