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

from . import (backtest, certs, costs as costs_mod, data, deployments, events, exits, funding, inputs as inputs_mod,
               sessions, spec, state, stats, versions)

DAY = 86_400.0
#: A backtest needs a minimum of bars before its numbers mean anything.
MIN_BARS = 50


def _candles_for(s: spec.Strategy, strategy: str, symbol: str, cfg: Dict) -> List[dict]:
    """The candles the live card of this strategy and market reads: once it trades on a venue
    that publishes prices, that venue's, not the config default. Reading the default sent a
    stock or a venue-only market to Binance, which answered 400 for every paper row of it.
    Comes from the dashboard's shared candle cache, so a page that polls paper rows does not
    fetch the same history again from a rate-limited venue."""
    from .dashboard import _load_candles  # lazy: dashboard imports paper
    return _load_candles(_source_for(s, strategy, symbol, cfg), symbol, s.timeframe)


def _source_for(s: spec.Strategy, strategy: str, symbol: str, cfg: Dict) -> str:
    """Where this strategy's paper prices come from -- the same source the live card reads
    (an explicit ``data:``, else the venue it trades on, else the config default). It does
    not decide the costs: those follow the venue, see costs.py."""
    from .dashboard import _entry_for, strategy_source  # lazy: dashboard imports paper
    return strategy_source(s, cfg, _entry_for(strategy, symbol))


def _source_label(src: str) -> str:
    """A short, safe name for a price source. A file path or a feed URL carries a user's disk
    layout or a private endpoint, so neither ever reaches the page: a file becomes "csv file",
    a URL becomes its host, and a plain venue name is left as it is."""
    s = str(src or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        return urlparse(s).hostname or "a data feed"
    if low.startswith(("csv:", "file:")) or "/" in s or "\\" in s:
        return "csv file" if "csv" in low or low.endswith(".csv") else "a local file"
    return s


def track(strategy: str, symbol: str, cfg: Dict, candles: Optional[List[dict]] = None,
          with_trades: bool = False, since: Optional[int] = None,
          recent_ctx: Optional[Dict] = None) -> Dict:
    """What the paper deployment of one strategy and market has done since it started.

    ``since`` measures from a moment of the caller's own instead, for a strategy that is not on
    paper: what it would have done from there (see ``newsgate.held_back``)."""
    d = None
    if since is None:
        d = next((x for x in deployments.for_strategy(strategy, symbol) if x["mode"] == "paper"), None)
        if d is None:
            raise ValueError(f"{strategy} is not running on paper on {symbol.upper()}")
        since = d["since"]
    # Funding is charged on a paper record that STARTED under the full cost model
    # (``deployments.paper_start``). One started before keeps the fee and slippage it started with,
    # so its numbers never change in the middle of a run; it says so below. With no row at all (worked
    # out afresh from ``since``) every cost is charged, as a record that starts now would be.
    full = d is None or (d.get("costs_model") or 0) >= backtest.COSTS_MODEL
    # The paper row's own version (versions.py), so an edit to the files never rewrites what paper
    # did. A strategy not on paper here (``since`` given) is measured as its files are now.
    s = versions.paper_strategy(strategy, symbol, cfg)
    # Forward tests are never costless: charge the user's pinned fee/slippage when they set one,
    # otherwise the usual cost of the venue this trades on (costs.py). A paper return with no
    # costs flatters the result (one BTC strategy: +14.9% costless vs -66.6% with real costs).
    try:   # with no venue picked, the price source decides which funding is charged
        source = _source_for(s, strategy, symbol, cfg)
    except Exception:  # noqa: BLE001 - never fatal to the track
        source = None
    costs = costs_mod.charge(cfg, strategy, symbol, source=source)
    days = (time.time() - since) / DAY
    if candles is None:
        candles = _candles_for(s, strategy, symbol, cfg)
    used_inputs = None
    if s.inputs:   # the same inputs as the backtest and the live card, read without blocking
        candles, used_inputs = inputs_mod.attach(s, _source_for(s, strategy, symbol, cfg), symbol,
                                                 candles, live=True)
    start = next((i for i, c in enumerate(candles) if c["ts"] >= since * 1000), len(candles))
    # The candles reach back past the day this started, so the numbers cover the whole run.
    # False means paper has run longer than the history on hand: the oldest `lookback` bars
    # become the warm-up and the figures begin after them, later than the deployment did.
    complete = bool(candles) and candles[0]["ts"] <= since * 1000
    if not complete:
        start = min(s.lookback, len(candles))
    window, warm = candles[start:], candles[max(0, start - s.lookback):start]
    # Where the prices come from, so the detail page can name the source the same way the
    # backtest page does. Derived, not stored, and never fatal to the track if it cannot be read.
    # Labelled, so a file path or a feed URL never reaches the page.
    data_source = _source_label(source) if source else ""
    open_stop, open_absent = sessions.for_paper(d, cfg, source, symbol, s.timeframe)
    base = {"strategy": strategy, "symbol": symbol.upper(), "since": since,
            "days": round(days, 1), "timeframe": s.timeframe, "complete": complete,
            "fingerprint": s.fingerprint,
            "data_source": data_source,
            "from_ts": window[0]["ts"] if window else None, "warmup_bars": len(warm),
            # What the numbers below are after, so the dashboard and user can see the return is
            # net of costs rather than the best case.
            "fee_bps": costs["fee_bps"], "slippage_bps": costs["slippage_bps"],
            "costs": costs_mod.without_funding(costs, "This record started under fee and slippage only, and is "
                                                      "kept that way so its numbers never change in the middle of a run."
                                               if not full else "There are no prices to work with yet.")}
    open_cost = {"open_stop": open_absent} if open_absent else {}
    if used_inputs:
        base["inputs"] = {n: used_inputs[n]["says"] for n in used_inputs["used"]}
    fund = None
    if full and candles:
        fund = funding.events_for(costs["funding"], symbol, candles[0]["ts"],
                                  candles[-1]["ts"] + data.timeframe_ms(s.timeframe))
    res = None
    # the event pause as it stood at each decision (events.gate_on_record): switching it on or
    # changing it never rewrites an earlier paper trade. None runs exactly as before.
    gate = events.gate_on_record(s, symbol)
    if window and len(warm) + len(window) >= MIN_BARS:
        res = backtest.run(s, warm + window, fee_bps=costs["fee_bps"], slippage_bps=costs["slippage_bps"],
                           oos_fraction=0.0, trade_from_ts=window[0]["ts"], exits=exits.effective(s, cfg),
                           entry_gate=gate, funding_events=fund["events"] if fund else None, open_stop=open_stop)
        if gate is not None:
            base["event_pause"] = {"rule": events.rule_record(gate), "held": res["event_pause"]["held"]}
        if open_stop:
            open_cost = {"open_stop": res["costs"]["open_stop"]}
    if fund:
        took = res["cost_usd"] if res else {"funding": 0.0, "funding_settlements": 0, "pct": {"funding": 0.0}}
        base["costs"] = costs_mod.public({**costs, "model": backtest.COSTS_MODEL,
                                          **({"charged_usd": took} if res else {}),
                                          "funding": funding.summary(fund, took)})
    base["costs"].update(open_cost)   # stops at the US open, on their own line whatever else is charged
    # What paper holds right now: its own run's last trade, if the run ended inside it. Not the
    # full-history backtest's open trade, which can have been entered before this started.
    position = ({k: res["trades"][-1][k] for k in ("side", "entry", "entry_ts")}
                if res and res["trades"] and res["trades"][-1]["exit_reason"] == "end" else None)
    hours = sessions.for_position([source], symbol) if position else None
    if hours:   # a stock that trades 24/7: when its real market next opens or closes
        base["market_hours"] = hours
    # Recent form, from the trades this run already computed (never a second replay). Only when a
    # caller passes the shared context (built once for the whole Desk in ``recent.ctx_all``); the
    # live windows and the tested reference come from there, not from a per-strategy read here.
    if recent_ctx is not None:
        from . import recent as recent_mod
        base["last_days"] = recent_mod.from_track(res["trades"] if res else None, round(days, 1), recent_ctx)
    if res is None or len(window) < MIN_BARS:
        # Honest rather than wrong: a return computed from four bars is not a result. What it
        # has done so far -- its trades, and the position it is in -- is still a fact worth
        # showing. The count is None only when the engine was never run at all, because then
        # nothing has counted the trades and a printed 0 is a claim rather than a count.
        return {**base, "bars": len(window), "metrics": None, "position": position,
                "trades": res["all"]["trades"] if res else None,
                "last_trade": _last_trade(res["trades"]) if res else None, "bars_need": MIN_BARS,
                "recent": _recent_trades(res["trades"] if res else None),
                "says": f"Started {_ago(days)}. Too early to say anything yet."}
    return {**base, "bars": res["bars"], "metrics": res["all"], "trades": res["all"]["trades"],
            "position": position, "last_trade": _last_trade(res["trades"]),
            "recent": _recent_trades(res["trades"]),
            "equity_curve": res["equity_curve"],
            # Only the detail page asks for these: the list of every paper track would carry
            # every trade of every strategy on each poll.
            **({"closed": res["trades"]} if with_trades else {}),
            "says": _says(days, res["all"])}


#: The paper starting balance every per-trade percent below is measured on, matching
#: ``backtest.run``'s default ``starting_equity``, so the card's cumulative line reads as a true
#: return percent.
_PAPER_BALANCE = 10_000.0
#: How many of the newest closed paper trades the Desk list carries per track. The whole run is not
#: sent on every poll; this short tail is enough to draw the sparkline and the win/loss marks.
_RECENT_MAX = 40


def _recent_trades(trades: Optional[List[dict]]) -> List[Dict]:
    """The newest closed round trips in the shape the Desk paper card reads: ``{"w", "pct", "at"}``,
    newest last. ``pct`` is the trade's PnL as a percent of the paper balance, so the card's
    cumulative line, its win/loss marks and the headline return it shows are all the one series.
    These come from the trades the run already computed (no second replay). The open position (the
    trailing ``end`` trade) is left out; the card shows the holding on its own."""
    done = [t for t in (trades or []) if t.get("exit_reason") != "end"]
    return [{"w": t["pnl"] > 0, "pct": round(t["pnl"] / _PAPER_BALANCE * 100, 4), "at": t["exit_ts"]}
            for t in done[-_RECENT_MAX:]]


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
            f"{abs(m['return_pct'])}% on paper.")


def detail(strategy: str, symbol: str, cfg: Dict) -> Dict:
    """One paper track with everything the row has no room for: every closed trade, the
    readiness gates, and where else it runs. Derived on demand like the track itself."""
    t = track(strategy, symbol, cfg, with_trades=True)
    # Recent form: the last 7 and 30 days beside the long tested result, from the trades this
    # track already computed (plus any real trades on the account trading now). No new backtest.
    from . import recent
    t["last_days"] = recent.for_strategy(strategy, symbol, cfg, paper_track=t)
    t["readiness"] = readiness(t, cfg)
    row = next((r for r in deployments.summary()
                if r["strategy"] == strategy and r["symbol"] == symbol.upper()), None)
    t["also_live_on"] = [d["venue"] for d in (row or {}).get("live", [])]
    t["vs_backtest"] = _vs_backtest(strategy, t)
    if row and row.get("paper"):
        t["version"] = versions.status(row["paper"], cfg)
    t.setdefault("closed", [])
    t["losing_streak"] = _losing_streak(strategy, symbol, t, cfg)
    return t


def _losing_streak(strategy: str, symbol: str, t: Dict, cfg: Dict) -> Dict:
    """How long a run of losses in a row is normal for this track, report-only. Uses the one
    shared reader so the page, the CLI and the live page never disagree; it passes the paper
    trades already in hand so no extra backtest runs, and the Monte Carlo is cached by the
    trades it used. Room to the floor is account level and not read here, so the page stays
    offline and fast; the cost in dollars still shows against the risk-per-trade limit."""
    from . import losing_streak
    return losing_streak.for_strategy(
        strategy, symbol, cfg, paper_trades={symbol: t.get("closed") or []})


def _charged_costs(run: dict) -> bool:
    c = run.get("costs") or {}
    return (c.get("fee_bps") or 0) > 0 or (c.get("slippage_bps") or 0) > 0


def _pick_run(runs: List[dict], symbol: str) -> Optional[dict]:
    """The backtest this paper track is the forward test of: runs on its own market when there
    are any, then runs that charged costs, then the last one that passed, else the last one.
    Nothing records which run a deployment came from, so this mirrors the dashboard's own
    choice (pickRun in detail.js) so the two never disagree about which backtest paper is read
    against."""
    want = symbol.upper()
    runs = [r for r in runs if want in [str(x).upper() for x in r.get("symbols") or []]] or runs
    runs = [r for r in runs if _charged_costs(r)] or runs
    ordered = sorted(runs, key=lambda r: r.get("n", 0))
    passed = [r for r in ordered if r.get("verdict") == "pass"]
    return (passed or ordered)[-1] if ordered else None


def _vs_backtest(strategy: str, t: Dict) -> Optional[Dict]:
    """Is the paper win rate inside the range the backtest implies for this many trades, or
    worse than it beyond luck? Also how many more trades it would take to tell the gap apart.
    None when there is no scored paper track or no backtest on record to compare with."""
    m = t.get("metrics") or {}
    n = m.get("trades") or 0
    wins = m.get("wins")
    if not n or wins is None:
        return None
    run = _pick_run(state.read_runs(strategy), t.get("symbol") or "")
    backtest_rate = ((run or {}).get("metrics") or {}).get("win_rate")
    cmp = stats.compare_to_backtest(wins, n, backtest_rate)
    if cmp is None:
        return None
    gap = abs(cmp["observed"] - cmp["backtest"])
    need = stats.trades_needed(cmp["backtest"], gap)
    cmp["run_n"] = (run or {}).get("n")
    cmp["gap"] = round(gap, 4)
    cmp["trades_needed"] = need
    cmp["more_trades_needed"] = max(0, need - n) if need is not None else None
    return cmp


def readiness(t: Dict, cfg: Dict) -> Dict:
    """Is this paper track long enough, busy enough, and *profitable* enough to risk real
    money on?

    Two plain conditions used to stand here -- enough days, enough trades -- because the
    question a user is really asking is "has this been tested on anything other than luck".
    But a run can clear both and still have lost money the whole time, and "Ready for real
    money." over a losing forward test is exactly the claim this gate exists to stop. So a
    third plain condition: the net result after costs must not be a loss (``paper_profit_min_pct``,
    0.0 by default). The pass rules did the skill-from-luck job for the backtest; these three
    do it for the forward test.

    And all three must be read over the whole run. When paper has run longer than the prices
    on hand (``complete`` False), the figures cover only the latest part of it, and a run that
    lost money before that window could read as a winner. So it is never ready then, and says
    how much of the run the prices still cover.
    """
    need = cfg["promotion"]
    trades = t["trades"] or 0          # None means not counted yet, which is not yet enough
    # The net return after fees and slippage, from the same engine as the backtest. None until
    # enough bars have run to score the track at all -- in which case the days/trades gate is
    # already short, so the profit test adds nothing and cannot wrongly pass a loser.
    ret = (t.get("metrics") or {}).get("return_pct")
    profit_min = need.get("paper_profit_min_pct", 0.0)
    days_short = max(0, need["paper_days_min"] - int(t["days"]))
    trades_short = max(0, need["paper_trades_min"] - trades)
    unprofitable = ret is not None and ret < profit_min
    partial = t.get("complete") is False
    have = {"days": int(t["days"]), "days_need": need["paper_days_min"],
            "trades": trades, "trades_need": need["paper_trades_min"],
            "return_pct": ret, "profit_need": profit_min, "covers_whole_run": not partial}
    from . import example
    if t.get("strategy") in example.names():      # however well it does: nobody is told to put money on it
        return {"ready": False, "example": True, "says": example.SAYS, **have}
    if not days_short and not trades_short and not unprofitable and not partial:
        return {"ready": True, "says": "Ready for real money.", **have}
    missing = []
    if days_short:
        missing.append(f"{days_short} more day" + ("s" if days_short != 1 else ""))
    if trades_short:
        missing.append(f"{trades_short} more trade" + ("s" if trades_short != 1 else ""))
    parts = []
    if missing:
        parts.append("needs " + " and ".join(missing))
    if unprofitable:
        parts.append(f"lost {abs(ret)}% on paper" if ret < 0
                     else f"only made {ret}% on paper, under the {profit_min}% needed")
    if partial:
        covered = t["days"]
        if t.get("from_ts") and t.get("since"):
            covered = max(0.0, t["days"] - (t["from_ts"] / 1000 - t["since"]) / DAY)
        parts.append(f"the prices on hand cover only the last {_days(covered)} of the "
                     f"{_days(t['days'])} it has run, so the whole run cannot be checked")
    return {"ready": False, "says": "Not yet - " + ", and ".join(parts) + ".", **have}


def _days(d: float) -> str:
    if d < 1:
        n = int(d * 24)
        return f"{n} hour" + ("" if n == 1 else "s")
    n = int(d)
    return f"{n} day" + ("" if n == 1 else "s")


class NotReady(ValueError):
    """A strategy that has not finished its forward test. Still a ValueError with the same
    words for the CLI; the dashboard reads ``missing`` to ask the person rather than refuse."""

    def __init__(self, message: str, says: str, missing: Dict):
        super().__init__(message)
        self.says, self.missing = says, missing


def check_ready(strategy: str, symbol: str, cfg: Dict, anyway: bool = False,
                venue: Optional[str] = None) -> Dict:
    """Refuse to take a strategy live before its forward test says anything.

    This lives at the doors rather than inside ``go_live`` because it needs candles, and the
    gates that guard the engine itself must not depend on a data source being reachable.
    ``anyway`` is the escape hatch for someone who has read the number and decided.

    A live row already on record at ``venue`` trades its own locked version, so a paper record
    made by another version says nothing about it and does not count.
    """
    live = versions.row_for(strategy, symbol, "live", venue) if venue else None
    row = versions.row_for(strategy, symbol, "paper")
    a, b = (live or {}).get("fingerprint"), (row or {}).get("fingerprint")
    if a and b and a != b and not anyway:
        says = (f"Live trading at {venue} uses another version ({versions.short(a)}) than paper "
                f"({versions.short(b)}), so the paper record says nothing about it.")
        raise NotReady(f"{strategy} on {symbol.upper()} is not ready for real money. {says} Switch it with "
                       f"version-switch --venue {venue}, or pass --anyway to go on with its old version.",
                       says, {"days": 0, "trades": 0})
    t = track(strategy, symbol, cfg)
    r = readiness(t, cfg)
    if not r["ready"] and not anyway:
        raise NotReady(f"{strategy} on {symbol.upper()} is not ready for real money. {r['says']} "
                       f"Pass --anyway if you have read that and still want to.", r["says"],
                       {"days": max(0, r["days_need"] - r["days"]),
                        "trades": max(0, r["trades_need"] - r["trades"])})
    return {**r, "track": t}


def tracks(cfg: Dict) -> List[Dict]:
    """Every paper deployment, with its readiness. A strategy that has gone live keeps its
    row here, tagged with where else it is running, because paper is still the control."""
    from . import recent
    rows = deployments.summary()
    # One journal read and one runs read for the whole Desk, not one per strategy; no backtest.
    ctx_map = recent.ctx_all([r for r in rows if r["paper"]], cfg)
    out = []
    for row in rows:
        if not row["paper"]:
            continue
        try:
            t = track(row["strategy"], row["symbol"], cfg,
                      recent_ctx=ctx_map.get((row["strategy"], row["symbol"].upper())))
        except Exception as e:  # noqa: BLE001 - one unreachable data source must not hide the rest
            out.append({"strategy": row["strategy"], "symbol": row["symbol"], **certs.fields(e)})
            continue
        t["readiness"] = readiness(t, cfg)
        t["also_live_on"] = [d["venue"] for d in row["live"]]
        out.append(t)
    return out
