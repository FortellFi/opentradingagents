"""Recent form: how a strategy did in the last 7 and 30 days, beside its long tested result.

A backtest or a forward test tells you a strategy worked over its whole history. It does not
tell you whether it is still working *now*. A strategy can pass every gate and then quietly
stop paying in the last two weeks while its long number still looks fine. This module answers
the narrower question the long result cannot: what has this strategy actually done lately.

Three kinds of result exist, and they are never mixed:

* **tested on past prices** -- the recorded backtest. It is the REFERENCE here, shown as its own
  quiet row so the recent rows can really be compared with it. Nothing here re-runs a backtest.
* **paper since it was started** -- the forward test (``paper.py``). Its closed trades are
  sliced by the day they closed to give the paper recent windows.
* **real trades** -- live fills from the trade journal, scoped to the account trading NOW so an
  earlier, ended account never counts as this one's (``accounts.scope``).

For each window we show real trades when the strategy trades live, else paper. Real always wins
over paper because real is what happened with money; the trade count is shown beside it so a
one-trade "win rate" is never read as more than it is.

How long a track has run
------------------------
Paper's run length is how long it has been on paper. LIVE's run length is the live deployment's
own start on the account trading now, NOT the oldest closed trade: a strategy that is live but has
closed nothing yet reads as live ("no trades" or "running 3 days"), it never falls back to a paper
number.

The quiet "worse" mark
----------------------
One question is asked: is the average result per trade (R) lower than the test's own trades would
give by bad luck? The test's trades are drawn again and again (:data:`DRAWS` times, as many as the
window has); the mark shows only when the recent average is lower than all but 1 in 100 of those
draws. So it follows the real shape of the results: a strategy that wins seldom and big is not
marked for a normal run of small losses, and one that wins as often but loses more is.

It needs at least :data:`MIN_TRADES` recent trades and :data:`MIN_TESTED` tested ones. With fewer it
says that it cannot tell. A test of 8 trades that all won says nothing about the ninth.

The mark is information only. It switches nothing off and gives no advice.

Damaged rows
------------
A trade with a missing, non-numeric or NaN time or result is dropped from EVERYTHING -- the
count, the win rate, the return and the R -- not counted as a loss or a zero. A non-numeric time
can never reach the window maths.

Everything is deterministic given its inputs, so the tests pin exact values. ``now`` is
injectable for the same reason. The gather step reads the trade journal ONCE for all strategies
and the recorded runs ONCE, never once per strategy, and runs no backtest of its own.
"""
import math
import random
import time
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

DAY = 86_400.0
#: The paper/backtest starting balance every paper return percent is measured on, so the hover
#: can say on what amount. Matches ``backtest.run``'s default ``starting_equity``.
PAPER_BALANCE = 10_000.0
#: The windows shown, in days. 7 catches a strategy that has just turned; 30 is steadier.
WINDOWS = (7, 30)
#: Fewest recent trades, and fewest tested trades with a result, before a window is judged at all.
MIN_TRADES = 8
MIN_TESTED = 30
#: How often the test's trades are drawn again, and how rare a recent average must be to be marked.
DRAWS = 2000
RARE = 0.01


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _ago(days: float) -> str:
    n = int(days)
    if days < 1:
        h = max(0, int(days * 24))
        return f"{h} hour" + ("" if h == 1 else "s")
    return f"{n} day" + ("" if n == 1 else "s")


def _r_sign(v: Optional[float]) -> str:
    if v is None:
        return "n/a"
    return f"{'+' if v >= 0 else '-'}{abs(round(v, 2))}R"


# --------------------------------------------------------------------- cleaning

def _clean_paper(trades: Optional[Sequence[Dict]]) -> List[Dict]:
    """Closed paper trips as ``{"ts": seconds, "pnl": float, "r": float|None}``. The open "end"
    trade and any row with a bad time or result are dropped from everything."""
    out: List[Dict] = []
    for t in trades or []:
        if not isinstance(t, dict) or t.get("exit_reason") == "end":
            continue
        ts, pnl = t.get("exit_ts"), t.get("pnl")
        if not _is_num(ts) or not _is_num(pnl):
            continue
        r = t.get("r")
        out.append({"ts": float(ts) / 1000.0, "pnl": float(pnl), "r": float(r) if _is_num(r) else None})
    return out


def _clean_live(trips) -> List[Dict]:
    """Live trips (``review.Trip``) as ``{"ts": seconds, "pnl": float, "r": float|None}``. A trip
    with a bad close time or result is dropped from everything. ``r`` is the live R the backtest
    would read (``live_check.live_r``)."""
    from . import live_check
    out: List[Dict] = []
    for t in trips or []:
        ts, pnl = getattr(t, "closed_at", None), getattr(t, "pnl", None)
        if not _is_num(ts) or not _is_num(pnl):
            continue
        r = live_check.live_r(t.entry, t.initial_stop, t.qty, t.pnl)
        out.append({"ts": float(ts), "pnl": float(pnl), "r": float(r) if _is_num(r) else None})
    return out


# --------------------------------------------------------------------- one window

@lru_cache(maxsize=2048)
def _low(tested_rs: Tuple[float, ...], n: int) -> float:
    """The average of ``n`` trades that only 1 in 100 draws from the test's own trades falls below.
    The same input always gives the same answer."""
    rng = random.Random(n)
    means = sorted(sum(rng.choices(tested_rs, k=n)) / n for _ in range(DRAWS))
    return means[int(DRAWS * RARE)]


def _judge(rs: Sequence[float], tested: Optional[Dict]) -> Tuple[str, Optional[float]]:
    """``("worse" | "expected" | "cannot_judge", the lowest average that is still normal)``."""
    tested_rs = tuple((tested or {}).get("rs") or ())
    if len(rs) < MIN_TRADES or len(tested_rs) < MIN_TESTED:
        return "cannot_judge", None
    low = _low(tested_rs, len(rs))
    return ("worse" if sum(rs) / len(rs) < low - 1e-9 else "expected"), round(low, 3)


def window_result(clean: Sequence[Dict], days: int, kind: str, run_days: float,
                  tested: Optional[Dict], now: float) -> Dict:
    """One window (7 or 30 days) from already-cleaned, already-costed trades.

    ``kind`` is ``"paper"`` or ``"real"`` and is copied onto the result so the number always says
    which it is. ``run_days`` is how long the track has run; a window longer than the run says
    "running N days" rather than a false "no trades", and a window with trades but a shorter run
    says it covers only that many days."""
    covers = round(min(float(days), run_days), 1)
    base = {"days": days, "label": f"Last {days} days", "kind": kind, "run_days": round(run_days, 1),
            "covers_days": covers, "trades": 0, "wins": None, "win_rate": None, "return_pct": None,
            "net_pnl": None, "avg_r": None, "worse": False, "open_excluded": True}
    too_young = run_days + 1e-9 < days
    frm = now - days * DAY
    picked = [t for t in clean if frm - 1e-9 <= t["ts"] <= now + 1e-9]
    n = len(picked)
    if n == 0:
        if too_young:
            return {**base, "status": "too_young",
                    "says": f"{_label(kind)} {_ago(run_days)}, too short for a {days} day view."}
        return {**base, "status": "no_trades",
                "says": f"{_label(kind)}, no closed trades in the last {days} days."}
    pnls = [t["pnl"] for t in picked]
    rs = [t["r"] for t in picked if t["r"] is not None]
    wins = sum(1 for p in pnls if p > 0)
    net = sum(pnls)
    win_rate = round(wins / n, 4)
    avg_r = round(sum(rs) / len(rs), 3) if rs else None
    verdict, low = _judge(rs, tested)
    worse = verdict == "worse"
    out = {**base, "status": "ok", "trades": n, "wins": wins, "win_rate": win_rate,
           "avg_r": avg_r, "worse": worse, "run_short": too_young, "verdict": verdict, "expected_low_r": low}
    cover = f" It covers only the {_ago(covers)} this has run." if too_young else ""
    if kind == "real":
        out["net_pnl"] = round(net, 2)
        out["says"] = _says_real(days, n, wins, net, avg_r) + cover
    else:
        out["return_pct"] = round(net / PAPER_BALANCE * 100, 2)
        out["basis"] = f"as a percent of the {int(PAPER_BALANCE):,} paper balance, net of the costs this record is charged"
        out["says"] = _says_paper(days, n, wins, out["return_pct"]) + cover
    out["says"] += _judged_says(out, net, len((tested or {}).get("rs") or ()))
    return out


def _label(kind: str) -> str:
    return "Live" if kind == "real" else "On paper"


def _won(n: int, wins: int) -> str:
    return f"{wins} of {n} won"


def _says_paper(days: int, n: int, wins: int, ret: float) -> str:
    verb = "up" if ret >= 0 else "down"
    return (f"On paper, last {days} days: {n} trade" + ("" if n == 1 else "s") +
            f", {verb} {abs(ret)}% on {int(PAPER_BALANCE):,}, {_won(n, wins)}.")


def _says_real(days: int, n: int, wins: int, net: float, avg_r: Optional[float]) -> str:
    money = f"{'+' if net >= 0 else '-'}{abs(round(net, 2))}"
    r = f", {_r_sign(avg_r)} a trade" if avg_r is not None else ""
    return (f"Live, last {days} days: {n} trade" + ("" if n == 1 else "s") +
            f", {money} net{r}, {_won(n, wins)}.")


def _judged_says(out: Dict, net: float, tested_n: int) -> str:
    if out["verdict"] == "worse":
        return (f" Worse than the test led to expect: {_r_sign(out['avg_r'])} a trade, and with {out['trades']} trades "
                f"bad luck alone rarely goes below {_r_sign(out['expected_low_r'])}.")
    if out["verdict"] == "expected":
        return (" Losing, but this much bad luck is normal for its test." if net < 0 else
                " Within what the test led to expect.")
    if tested_n < MIN_TESTED:
        return f" Its test has too few trades to compare with ({tested_n}, it takes {MIN_TESTED})." if tested_n else \
            " No tested trades to compare with."
    return f" Too few trades to compare with the test ({out['trades']}, it takes {MIN_TRADES})."


# --------------------------------------------------------------------- the block

def _none_windows() -> List[Dict]:
    """The placeholder windows for a track that has neither paper nor live to show."""
    return [{"days": days, "label": f"Last {days} days", "kind": None,
             "status": "none", "trades": 0, "worse": False,
             "says": f"Not on paper or live, so there is no last {days} days to show."}
            for days in WINDOWS]


def _sub_block(kind: Optional[str], src: Optional[Sequence[Dict]], run_days: Optional[float],
               tested: Optional[Dict], now: float) -> Dict:
    """One side of the recent view (paper OR live) as its own ``{windows, kind_available, says}``.
    ``kind`` None means that side has nothing to show, so the Desk card for it draws no line."""
    if kind is None:
        windows = _none_windows()
    else:
        windows = [window_result(src, days, kind, run_days or 0.0, tested, now) for days in WINDOWS]
    return {"windows": windows, "kind_available": kind, "says": _overall_says(windows)}


def build(paper_clean: Optional[Sequence[Dict]], paper_run_days: Optional[float],
          live_clean: Optional[Sequence[Dict]], live_run_days: Optional[float],
          tested: Optional[Dict], now: Optional[float] = None) -> Dict:
    """Assemble the 7 and 30 day view plus the Tested reference row from cleaned trades.

    ``live_run_days`` is the live deployment's run length on the account trading now, counted from
    rows whose approval is ``ask`` or ``auto`` (a switched-off row does not make a strategy live).
    A strategy still counts as live when a real trade has closed on the account trading now inside
    the longest window, even if the row is now off, so that recent live result is not lost.

    The result carries three views so each Desk step shows the right one, each line still naming
    its kind: ``paper`` (always the paper result, for the Paper step), ``live`` (the real result,
    for the Live step), and the top-level ``windows``/``kind_available`` kept for older readers
    (the strategy page, the detail page, the CLI), where real still wins over paper."""
    now = time.time() if now is None else now
    paper_clean = list(paper_clean or [])
    live_clean = list(live_clean or [])
    live = live_run_days is not None
    if not live and live_clean:
        # A row can be switched off yet still have closed a real trade recently; that result is
        # real and belongs on the Live step. The run length then starts at the oldest such trade.
        cut = now - max(WINDOWS) * DAY
        if any(t["ts"] >= cut - 1e-9 for t in live_clean):
            live = True
            live_run_days = max(0.0, (now - min(t["ts"] for t in live_clean)) / DAY)
    paper_present = bool(paper_clean) or paper_run_days is not None
    paper_block = (_sub_block("paper", paper_clean, paper_run_days or 0.0, tested, now)
                   if paper_present else _sub_block(None, None, None, tested, now))
    live_block = (_sub_block("real", live_clean, live_run_days, tested, now)
                  if live else _sub_block(None, None, None, tested, now))
    combined = live_block if live else paper_block
    return {"windows": combined["windows"], "kind_available": combined["kind_available"],
            "says": combined["says"], "tested": _tested_row(tested),
            "paper": paper_block, "live": live_block}


def _tested_row(tested: Optional[Dict]) -> Optional[Dict]:
    """The quiet reference row: the tested return and average per trade, its trade count and its
    period, so the recent rows can be compared with it like for like (per-trade measures, not a
    7 day percent against a multi-year one)."""
    if not tested:
        return None
    period_days = None
    if _is_num(tested.get("from_ts")) and _is_num(tested.get("to_ts")) and tested["to_ts"] > tested["from_ts"]:
        period_days = round((tested["to_ts"] - tested["from_ts"]) / 1000.0 / DAY, 1)
    return {"win_rate": tested.get("win_rate"), "avg_r": tested.get("avg_r"),
            "return_pct": tested.get("return_pct"), "trades": tested.get("trades"),
            "n": tested.get("n"), "period_days": period_days,
            "period_says": _period_says(period_days),
            "says": _tested_says(tested, period_days)}


def _period_says(period_days: Optional[float]) -> str:
    if period_days is None:
        return "its whole test"
    if period_days >= 365:
        y = period_days / 365.0
        return f"{y:.1f} year" + ("" if abs(y - 1) < 0.05 else "s")
    if period_days >= 60:
        return f"{round(period_days / 30.0)} months"
    return _ago(period_days)


def _tested_says(tested: Dict, period_days: Optional[float]) -> str:
    ret = tested.get("return_pct")
    ar = tested.get("avg_r")
    n = tested.get("trades")
    bits = []
    if _is_num(ret):
        bits.append(f"{'+' if ret >= 0 else ''}{round(ret, 1)}% over {_period_says(period_days)}")
    if _is_num(ar):
        bits.append(f"{_r_sign(ar)} a trade")
    if _is_num(n):
        bits.append(f"{n} trades")
    head = "Tested on past prices: " + ", ".join(bits) + "." if bits else "Tested on past prices."
    if tested.get("without_funding"):   # a paper record that started since pays it, and so does live
        head += " That test was made without funding."
    return head + " Compare by the average per trade: this percent covers its whole period, not 7 or 30 days."


def _overall_says(windows: List[Dict]) -> str:
    worse = [w for w in windows if w.get("worse")]
    if worse:
        w = worse[0]
        return (f"Watch this one: the last {w['days']} days are below what the test led to expect "
                f"for {w['trades']} trades. Information only.")
    ok = [w for w in windows if w.get("status") == "ok"]
    if any(w.get("verdict") == "expected" for w in ok):
        return "The last days are within what the test led to expect."
    if ok:
        return "Too few trades to compare the last days with the test."
    return "Too early or too quiet to show a recent result yet."


# --------------------------------------------------------------------- gather (light I/O)

def _tested_for(runs: List[Dict], symbol: str) -> Optional[Dict]:
    """The tested reference for one market from this strategy's recorded runs, picked the same
    way the paper detail picks it (``paper._pick_run``)."""
    from . import paper as paper_mod
    from .backtest import COSTS_MODEL
    run = paper_mod._pick_run(runs, symbol)
    if not run:
        return None
    m = run.get("metrics") or {}
    c = run.get("costs")
    old = isinstance(c, dict) and (c.get("model") or 0) < COSTS_MODEL and not c.get("funding_bps")
    return {"win_rate": m.get("win_rate"), "avg_r": m.get("avg_r"), "return_pct": m.get("return_pct"),
            "trades": m.get("trades"), "n": run.get("n"),
            "from_ts": run.get("from_ts"), "to_ts": run.get("to_ts"), **({"without_funding": True} if old else {}),
            "rs": [float(t["r"]) for t in run.get("trades") or []
                   if isinstance(t, dict) and t.get("exit_reason") != "end" and _is_num(t.get("r"))]}


def _live_run_days(row_live: List[Dict], symbol: str, data: Dict, now: float) -> Optional[float]:
    """How long real trading has run on the account trading now: from the live deployment's own
    start (not the oldest trade). ``None`` when the strategy is not live, so the caller shows paper
    instead.

    Only a row whose approval is ``ask`` or ``auto`` counts: a switched-off row is on record but
    is not live, so it never makes the recent view read as live on its own. (A row that is off but
    has closed a real trade in the window is picked up by ``build`` from the trades themselves.)
    A deployment tagged with an account other than the one trading now is not this account's run."""
    from . import accounts
    starts = []
    for d in row_live or []:
        if d.get("approval") not in ("ask", "auto"):
            continue
        since = d.get("since")
        if not _is_num(since):
            continue
        venue = d.get("venue")
        cur = accounts.current(venue, data) if venue else None
        if d.get("account") and cur and d.get("account") != cur:
            continue
        starts.append(float(since))
    if not starts:
        return None
    return max(0.0, (now - min(starts)) / DAY)


def ctx_all(rows: Sequence[Dict], cfg: Dict, now: Optional[float] = None) -> Dict[Tuple[str, str], Dict]:
    """One context per (strategy, symbol) with the tested reference, the current-account live
    trades and the live run length. Reads the trade journal ONCE for every strategy together and
    the recorded runs ONCE, never per strategy, and runs no backtest."""
    from . import accounts, review, state
    now = time.time() if now is None else now
    home = state.home()
    # One journal read, scoped to the account trading now, grouped by (strategy, symbol).
    live_by: Dict[Tuple[str, str], List] = {}
    try:
        log = accounts.scope(accounts.attribute(review._trade_log(home)), "current")
        for t in review.build_trips(log):
            if t.strategy and t.symbol:
                live_by.setdefault((t.strategy, t.symbol.upper()), []).append(t)
    except Exception:  # noqa: BLE001 - a missing or unreadable journal must not break the page
        live_by = {}
    try:
        all_runs = state.read_runs()                     # one read; a long history is large
    except Exception:  # noqa: BLE001
        all_runs = []
    runs_by: Dict[str, List[Dict]] = {}
    for r in all_runs:
        runs_by.setdefault(r.get("strategy"), []).append(r)
    try:
        data = accounts.load(strict=False)
    except Exception:  # noqa: BLE001
        data = {"accounts": {}, "connections": {}}
    out: Dict[Tuple[str, str], Dict] = {}
    for row in rows:
        strat, sym = row["strategy"], row["symbol"].upper()
        live_rows = row.get("live") or []
        out[(strat, sym)] = {
            "tested": _tested_for(runs_by.get(strat, []), sym),
            "live_clean": _clean_live(live_by.get((strat, sym), [])),
            "live_run_days": _live_run_days(live_rows, sym, data, now),
            "now": now,
        }
    return out


def from_track(paper_closed: Optional[Sequence[Dict]], paper_run_days: Optional[float],
               ctx: Dict) -> Dict:
    """The recent block for one track, given its own closed trades (reused, not re-run) and the
    context ``ctx_all`` built once for the batch."""
    return build(_clean_paper(paper_closed), paper_run_days, ctx.get("live_clean"),
                 ctx.get("live_run_days"), ctx.get("tested"), now=ctx.get("now"))


def for_strategy(strategy: str, symbol: str, cfg: Dict, paper_track: Optional[Dict] = None,
                 now: Optional[float] = None) -> Dict:
    """The recent view for one strategy and market, for a single-strategy caller (the CLI, the
    strategy page). Reuses ``paper_track``'s trades when given; without it the paper windows are
    empty rather than triggering a backtest, and only real recent form is shown."""
    from . import deployments
    now = time.time() if now is None else now
    row = next((r for r in deployments.summary()
                if r["strategy"] == strategy and r["symbol"] == symbol.upper()),
               {"strategy": strategy, "symbol": symbol.upper(), "live": []})
    ctx = ctx_all([row], cfg, now=now).get((strategy, symbol.upper()), {"now": now})
    paper_closed = (paper_track or {}).get("closed")
    paper_days = (paper_track or {}).get("days")
    return from_track(paper_closed, paper_days, ctx)
