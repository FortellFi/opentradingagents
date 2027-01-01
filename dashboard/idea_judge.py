"""The judge of Auto ideas: does adding this idea to what already runs on this account make "gain X before
losing Y" more likely, on prices it did not see?

Two parts. ``test`` runs one strategy over several markets with the app's own backtest engine
(``backtest.run``) and each market's own costs. ``judge`` reads that and decides. ``judge`` is pure: no file,
no price, no clock, the same answer for the same input.

**In R.** R is what one trade risks. Every trade is counted in R after costs, and beside it before costs, so a
dollar size is only a multiplication: the person's own risk per trade.

**Sealed.** The newest ``SEALED_DAYS`` days are cut off before the first test sees a candle, so nothing learned
from it (a result, a reason, a lesson) can hold them. A candidate opens them once (``open_sealed``), by its code
and not its name, and every opening is one line in ``sealed.jsonl``.

**The rules**, in the order the cause of a fail is looked for:

1. *no edge*: before costs it made nothing;
2. *costs*: before costs it made something, after costs nothing;
3. *too few trades*: trades in markets that move together are partly one trade told several times, so they count
   by the number of really separate markets (``pooled._n_eff``);
4. *one market*: without its best market it makes nothing;
5. *no edge*: what is left is too small to tell from luck. ``avg_r_low`` is the average less ``Z_FIRST`` times
   its own uncertainty, and that uncertainty counts trades of one week together, whatever market they are in;
6. *drop too big*: at the person's size the account more often loses what it can still lose now than not. The
   worst drop of the test stands beside it in R and in dollars, against the room now and in all, but does not
   decide: in two years even a rule that really makes 0.10R a trade falls some 20R once (tools/judge_check.json),
   more than most accounts have left, so as a rule it would throw out nearly every real edge;
7. *does not fit*: with it, the goal is no more likely and no sooner than with what already runs.

**The goal** is played forward on the same random days for three books: what runs, what runs with the idea, and
the same trades without an edge (``odds.no_edge``). Days are drawn whole, so results that came together stay
together, and the idea and what runs are drawn from the same dates where both have them. Tests flatter, so
every average is first pulled toward zero by how uncertain it is (``careful``). No amount to make: twelve
months, and the usual gain against the usual drop decides.

**Where the thresholds come from**: ``tools/judge_check.py`` sends rules without an edge and rules with a
planted one through these same functions. Its table is in ``tools/judge_check.json``.

A pass here is a candidate, never proof. Nothing here places an order or changes a setting.
"""
import bisect
import json
import math
import random
import sys
import time
import zlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import backtest, costs, data, effective_bets, exits, funding, inputs, kept, odds, pooled, sessions, spec, state, testplan
from .goals import usd
from .plain_words import per_dollar, times_risk

DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS
SEALED_DAYS = 183
FILE = "sealed.jsonl"

# Chosen with ``tools/judge_check.py --choose`` on 432 rules, among the pairs that let noise through both steps at
# most 2 times in 100: it sees as much real edge as the best of them and still asks more than zero of the sealed
# part. Then measured on 432 other rules (tools/judge_check.json), six markets, some 560 trades in the first test.
# How many of 100 rules become a candidate / also hold on the sealed part:
#     no edge, pays its costs   1.6 / 0.5        earns 0.10R after costs   50 / 35
#     earns exactly its costs   4.4 / 1.4        earns 0.15R after costs   71 / 57
#     earns 0.05R after costs    20 / 10         earns 0.25R after costs   94 / 85
# So an edge of 0.10R is missed two times in three. Fewer trades or fewer markets see less. A lower bar finds more
# and lets more noise through; run the tool again after any change here (a test compares the table with these).
Z_FIRST = 1.5           # the average must be this many of its own uncertainties above zero
Z_SEALED = 0.5          # and again on the sealed part, which is short
MIN_SEPARATE = 30       # separate trades: fewer, and the uncertainty itself is a guess
MIN_SEALED = 10         # fewer in the sealed part: too few to tell

#: How far apart real edges are, in R: what an average is pulled toward zero with (``careful``).
EDGE_SPREAD = 0.10
HORIZON_DAYS, GROW_DAYS = 1095, 365
PATHS, SEED = 1000, odds.SEED
CLEARER = 0.01          # a chance must rise by this much; the futures are the same, so less is only noise
SOONER = 0.9            # or, at the same chance, the goal comes in this share of the time
SHARED_DAYS = 90        # fewer days in common: what runs and the idea are drawn apart


# ================================================================== the test

def sealed_from(now: Optional[float] = None) -> int:
    """The start (ms, UTC midnight) of the newest ``SEALED_DAYS`` days. ``now`` in seconds."""
    return (int((time.time() if now is None else now) // 86_400) - SEALED_DAYS) * DAY_MS


def _finished(t: Dict, charged: Dict) -> Dict:
    """One trade of the engine in R, after and before costs. The costs are taken back out of the trade's own
    fills, so the trade is the same one in both."""
    d = 1 if t["side"] == "long" else -1
    risk = abs(t["pnl"] / t["r"]) if t["r"] else abs(t["entry"] - (t["stop"] or 0.0)) * t["qty"]
    fee, slip = charged["fee_bps"] / 1e4, charged["slippage_bps"] / 1e4
    stop = charged.get("stop_slippage_bps")      # a stop can slip on its own; left out, it slips like the rest
    out = stop / 1e4 if stop is not None and t["exit_reason"] in backtest.STOP_REASONS else slip
    paid = t["entry"] * t["qty"] * (fee + d * (1 - 1 / (1 + d * slip)))
    paid += t["exit"] * t["qty"] * (fee + d * (1 / (1 - d * out) - 1))
    paid += (t.get("funding_usd") or 0.0) + (t.get("open_stop_usd") or 0.0)
    return {"side": t["side"], "entry_ts": t["entry_ts"], "exit_ts": t["exit_ts"], "r": round(t["r"], 5),
            "gross_r": round((t["pnl"] + paid) / risk, 5) if risk else 0.0, "cost_r": round(paid / risk, 5) if risk else 0.0,
            "stop_pct": round(risk / (t["qty"] * t["entry"]) * 100, 3) if t["qty"] and t["entry"] else None}


def run_market(s: Any, candles: List[dict], cut: int, sealed: bool, charged: Dict, **engine: Any) -> Dict:
    """One market through ``backtest.run``: every candle closed by ``cut``, or with ``sealed`` only what came
    after it, with the candles just before as history that opens nothing."""
    bar = data.timeframe_ms(s.timeframe)
    at = bisect.bisect_left([c["ts"] for c in candles], cut)
    if sealed:
        candles, engine = candles[max(0, at - max(s.lookback, 50)):], {**engine, "trade_from_ts": cut}
    else:
        candles = [c for c in candles[:at] if c["ts"] + bar <= cut]
    if len(candles) < data.MIN_BARS:
        raise ValueError(f"only {len(candles)} candles there, need at least {data.MIN_BARS}")
    res = backtest.run(s, candles, fee_bps=charged["fee_bps"], slippage_bps=charged["slippage_bps"],
                       stop_slippage_bps=charged.get("stop_slippage_bps"), wf_blocks=0, oos_fraction=0.0, **engine)
    # a trade still open at the end has no result yet
    trades = [_finished(t, charged) for t in res["trades"] if t["exit_reason"] != "end"]
    return {"trades": trades, "candles": candles, "bars": res["bars"], "from_ts": res["from_ts"],
            "to_ts": res["to_ts"] + bar, "skipped_entries": res["skipped_entries"]}


def together(runs: Dict[str, Dict], **more: Any) -> Dict:
    """The markets of one test as one result: every trade in time order, and how many separate markets those
    with a trade really are."""
    trades = sorted(({"symbol": sym, **t} for sym, r in runs.items() for t in r["trades"]),
                    key=lambda t: (t["entry_ts"], _tie(t)))
    with_trades = {sym: r["candles"] for sym, r in runs.items() if r["trades"]}
    n = pooled._n_eff(with_trades) if with_trades else {"markets": 0, "n_eff": 0.0, "says": "No market had a trade."}
    return {**more, "trades": trades, "n_eff": n, "from_ts": min(r["from_ts"] for r in runs.values()),
            "to_ts": max(r["to_ts"] for r in runs.values()),
            "markets": {sym: {k: v for k, v in r.items() if k not in ("trades", "candles")} for sym, r in runs.items()}}


def test(name: str, markets: Sequence[str], source: str, timeframe: str, bars: int, goal: Optional[Dict] = None,
         running: Optional[Sequence[Dict]] = None, sealed: bool = False, cut: Optional[int] = None) -> Dict:
    """Run strategy ``name`` over ``markets`` once and return its trades, for ``judge``.

    ``bars`` is the whole history asked for, the sealed part included. ``cut`` is where the sealed part starts:
    leave it out for the first test, and hand the first test's ``sealed_from`` in for the sealed one, so a day
    that passed in between seals nothing anew. ``goal`` (``goals.for_account``) names the connection whose costs
    are charged; ``running`` is not needed here and only kept so both calls look alike.

    ``sealed`` needs the opening on record first (``open_sealed``). It runs the strategy's code, so the caller
    gives it a process of its own (``child``). Markets that cannot be tested are listed in ``skipped``."""
    s, cfg = spec.get(name), state.load_config()
    if s.is_universe:
        raise ValueError(f"{name} ranks markets against each other, and the judge tests one market at a time")
    if timeframe != s.timeframe:
        raise ValueError(f"{name} is written for {s.timeframe} candles, not {timeframe}")
    code = testplan.code_id(s)
    if sealed and not any(r.get("code") == code for r in openings()):
        raise ValueError("the sealed part is opened first (open_sealed), so that every opening is counted")
    cut = sealed_from() if cut is None else int(cut)
    markets = list(dict.fromkeys(markets))
    if len(markets) > 1:
        candles, skipped = data.load_many(source, markets, timeframe, bars)
    else:
        candles, skipped = {markets[0]: data.load(source, markets[0], timeframe, bars)}, []
    conn = (state.read_json("connections.json", {}) or {}).get((goal or {}).get("connection")) or {}
    venue = costs.venue_of(conn) if conn else None
    runs: Dict[str, Dict] = {}
    for sym, cs in candles.items():
        try:
            # every cost a backtest charges, so the sealed part is judged as the first test was (``from_run``)
            charged = costs.charge(cfg, name, sym, venue=venue if venue in costs.venues() else None, measured=True, source=source)
            cs, _ = inputs.attach(s, source, sym, cs)
            fund = funding.events_for(charged["funding"], sym, cs[0]["ts"], cs[-1]["ts"] + data.timeframe_ms(timeframe))
            stop = sessions.open_stop(cfg, source, sym, timeframe)
            runs[sym] = run_market(s, cs, cut, sealed, charged, exits=exits.effective(s, cfg), funding_events=fund["events"], open_stop=stop)
        except (ValueError, inputs.InputsError) as e:
            skipped.append({"symbol": sym, "error": str(e)[:200]})
            continue
        runs[sym]["costs"] = {**{k: charged[k] for k in ("venue", "fee_bps", "slippage_bps", "stop_slippage_bps", "assumed")},
                              "funding": fund["model"], "says": charged["says_shared"]}
    if not runs:
        raise ValueError("no market could be tested: " + "; ".join(f"{x['symbol']}: {x['error']}" for x in skipped))
    return together(runs, name=name, code=code, source=source, timeframe=timeframe, sealed=bool(sealed), sealed_from=cut,
                    skipped=skipped)


def from_run(name: str, run: Dict, bars: int, cut: int) -> Dict:
    """What ``test`` gives for a first test, from the trades of the backtest that was just saved: the same engine, candles, exits
    and costs, so the rules need not run a second time. Only the prices are read again, for how separate the markets are."""
    s, c, source = spec.get(name), run.get("costs") or {}, run["data_source"]
    if not run.get("until") or run["until"] != cut:
        raise ValueError("that backtest did not stop where the sealed part starts")
    charged = {k: float(c[k]) for k in ("fee_bps", "slippage_bps", "stop_slippage_bps")}
    bar, runs = data.timeframe_ms(s.timeframe), {}
    for sym in run["symbols"]:
        cs = [x for x in data.load(source, sym, s.timeframe, bars) if run["from_ts"] <= x["ts"] and x["ts"] + bar <= cut]
        if not cs:
            raise ValueError(f"the prices of {sym} could not be read again")
        mine = [t for t in run["trades"] if (t.get("symbol") or sym) == sym and t.get("exit_reason") != "end"]
        runs[sym] = {"trades": [_finished(t, charged) for t in mine], "candles": cs, "bars": len(cs), "from_ts": cs[0]["ts"], "to_ts": cs[-1]["ts"] + bar,
                     "costs": {**{k: c.get(k) for k in ("venue", "assumed")}, **charged, "funding": (c.get("funding") or {}).get("model"),
                               "says": c.get("says_shared") or c.get("says")}}
    return together(runs, name=name, code=testplan.code_id(s), source=source, timeframe=s.timeframe, sealed=False, sealed_from=cut,
                    skipped=list((run.get("pooled") or {}).get("skipped") or []))


def child(argv: Sequence[str] = ()) -> None:
    """``test`` for a process of its own: its arguments as one JSON object in, its result as one out."""
    real, sys.stdout = sys.stdout, sys.stderr     # nothing a strategy prints can pass for the answer
    try:
        out = test(**json.loads(sys.stdin.read()))
    except Exception as e:  # noqa: BLE001 - the caller gets the reason, not a trace
        out = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    finally:
        sys.stdout = real
    real.write(json.dumps(out))
    real.flush()


# ================================================================== the sealed part

class AlreadyOpened(ValueError):
    """This code has seen the sealed part before."""


def openings() -> List[Dict]:
    """Every opening on record, oldest first. A file that cannot be read raises: nothing is opened then."""
    p = state.home() / FILE
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                raise ValueError(f"{FILE} has a line that cannot be read, so nothing more is opened. Repair it first") from None
    return out


def open_sealed(name: str, plan_id: Optional[str]) -> Dict:
    """Put one opening of the sealed part on record, before anything of it is read. The same code is refused a
    second time, under any name: a second look is no longer unseen."""
    code = testplan.code_id(spec.get(name))
    if not code:
        raise ValueError(f"{name} has no code yet")
    with state.exclusive(FILE):
        rows = openings()
        old = next((r for r in rows if r.get("code") == code), None)
        if old:
            raise AlreadyOpened(f"this code has already seen the sealed part (as {old.get('strategy')}), so its answer stands")
        row = {"at": int(time.time()), "strategy": name, "code": code, "plan": plan_id, "sealed_from": sealed_from(), "n": len(rows) + 1}
        kept.append(state.home() / FILE, row)
    return row


# ================================================================== what the numbers say

def _tie(t: Dict) -> int:
    """A fixed order for trades of the same moment that favours no market."""
    return zlib.crc32(f"{t['entry_ts']}{t.get('symbol')}".encode())


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def spread(trades: Sequence[Dict]) -> float:
    """How far the average of these trades could be off (one standard error). Trades entered in the same week
    count as one group, in whatever market, so ten coins that fell together are not ten proofs."""
    n = len(trades)
    if n < 2:
        return float("inf")
    mean = _mean([t["r"] for t in trades])
    weeks: Dict[int, float] = {}
    for t in trades:
        w = t["entry_ts"] // WEEK_MS
        weeks[w] = weeks.get(w, 0.0) + t["r"] - mean
    k = len(weeks)
    return math.sqrt(sum(v * v for v in weeks.values()) * k / (k - 1)) / n if k > 1 else float("inf")


def careful(avg: float, se: float) -> float:
    """An average pulled toward zero by how uncertain it is: what to expect of it later, not what it showed."""
    return avg * EDGE_SPREAD ** 2 / (EDGE_SPREAD ** 2 + se ** 2) if math.isfinite(se) else 0.0


def played(trades: Sequence[Dict], max_open: Optional[int]) -> List[Dict]:
    """The trades an account could have taken, in time order: at most ``max_open`` at once and one per market.
    At the same moment what already runs comes first."""
    held: List[Dict] = []
    out = []
    for t in sorted(trades, key=lambda t: (t["entry_ts"], t.get("new", False), _tie(t))):
        held = [h for h in held if h["exit_ts"] > t["entry_ts"]]
        sym = effective_bets.base_symbol(t.get("symbol") or "")
        if (max_open and len(held) >= max_open) or any(effective_bets.base_symbol(h.get("symbol") or "") == sym for h in held):
            continue
        held.append(t)
        out.append(t)
    return out


def drop_of(trades: Sequence[Dict]) -> float:
    """The worst fall in R from a high of the closed results, in the order they closed."""
    by: Dict[int, float] = {}
    for t in trades:
        by[t["exit_ts"]] = by.get(t["exit_ts"], 0.0) + t["r"]
    total = high = worst = 0.0
    for ts in sorted(by):
        total += by[ts]
        high = max(high, total)
        worst = max(worst, high - total)
    return worst


def _ms(ts: Any) -> Optional[int]:
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts) or ts <= 0:
        return None
    return int(ts if ts >= 1e11 else ts * 1000)


def history(running: Optional[Sequence[Dict]]) -> List[Dict]:
    """The finished trades of what runs that can be placed in time, in the shape used here."""
    out = []
    for t in running or []:
        a, b, r = _ms(t.get("entry_ts")), _ms(t.get("exit_ts")), t.get("r")
        if a and b and b >= a and t.get("exit_reason") != "end" and isinstance(r, (int, float)) and math.isfinite(r):
            out.append({"symbol": str(t.get("symbol") or ""), "strategy": str(t.get("strategy") or ""), "side": t.get("side"),
                        "entry_ts": a, "exit_ts": b, "r": float(r)})
    return out


def running_on(connection: Optional[str]) -> List[Dict]:
    """The closed trades of what trades on ``connection`` now, from each strategy's newest saved backtest on that
    market. Stored files only. A strategy without one adds nothing."""
    from . import deployments
    out: List[Dict] = []
    for row in deployments.summary():
        if connection in row["trading_on"]:
            runs = [r for r in state.read_runs(row["strategy"]) if row["symbol"] in (r.get("symbols") or [])
                    and isinstance(r.get("trades"), list)]
            for t in (runs[-1]["trades"] if runs else []):
                if isinstance(t, dict) and (t.get("symbol") or row["symbol"]) == row["symbol"]:
                    out.append({"strategy": row["strategy"], "symbol": row["symbol"],
                                **{k: t.get(k) for k in ("side", "entry_ts", "exit_ts", "r", "exit_reason")}})
    return out


# ================================================================== the goal, played forward

class _Counted:
    """One future's days, and how many of them were lived: ``odds`` stops at the first line crossed."""

    def __init__(self, days):
        self.days, self.n = days, 0

    def __iter__(self):
        for d in self.days:
            self.n += 1
            yield d


def _days_of(trades: Sequence[Dict], first: int, last: int, at: int) -> List[List[int]]:
    """Per day from ``first`` to ``last``, the positions (from ``at`` on) of the trades that closed on it."""
    out: List[List[int]] = [[] for _ in range(last - first + 1)]
    for i, t in enumerate(trades):
        d = t["exit_ts"] // DAY_MS - first
        if 0 <= d < len(out):
            out[d].append(at + i)
    return out


def _span(trades: Sequence[Dict]) -> Tuple[int, int]:
    """The days every strategy among them covers; all their days when that is too short."""
    by: Dict[str, List[int]] = {}
    for t in trades:
        by.setdefault(t.get("strategy") or "", []).extend((t["entry_ts"] // DAY_MS, t["exit_ts"] // DAY_MS))
    lo, hi = max(min(v) for v in by.values()), min(max(v) for v in by.values())
    if hi - lo + 1 < SHARED_DAYS:
        lo, hi = min(min(v) for v in by.values()), max(max(v) for v in by.values())
    return lo, hi


def _pulled(trades: Sequence[Dict], se: Optional[float] = None) -> List[float]:
    avg = _mean([t["r"] for t in trades])
    less = avg - careful(avg, spread(trades) if se is None else se)
    return [t["r"] - less for t in trades]


def _books(idea: List[Dict], span: Tuple[int, int], runs: List[Dict], max_open: Optional[int], rng: random.Random,
           ahead: int, paths: int, se: float) -> Dict:
    """The results and the days of the three books, and the futures all of them live through."""
    lo, hi = span
    shared = False
    if runs:
        a, b = _span(runs)
        shared = min(b, hi) - max(a, lo) + 1 >= max(SHARED_DAYS, (hi - lo + 1) / 2)
        if shared:
            lo, hi = max(a, lo), min(b, hi)
            inside = [t for t in runs if lo <= t["exit_ts"] // DAY_MS <= hi]
            mine = [t for t in idea if lo <= t["exit_ts"] // DAY_MS <= hi]
            both = played([*inside, *({**t, "new": True} for t in mine)], max_open)
            old, new = [t for t in both if not t.get("new")], [t for t in both if t.get("new")]
            alone = played(inside, max_open)
        else:
            old = alone = played([t for t in runs if a <= t["exit_ts"] // DAY_MS <= b], max_open)
            new = played(idea, max_open)
    else:
        old, alone, new = [], [], played(idea, max_open)
    # the pull is worked out on every trade there is, not only on those with a free place
    less_new = _mean([t["r"] for t in idea]) - careful(_mean([t["r"] for t in idea]), se)
    less_old = _mean([t["r"] for t in runs]) - _mean(_pulled(runs)) if runs else 0.0
    r = [t["r"] - less_new for t in new] + [t["r"] - less_old for t in old] + [t["r"] - less_old for t in alone]
    n, m = len(new), len(new) + len(old)
    days_new = _days_of(new, lo, hi, 0)
    if runs:
        x, y = (lo, hi) if shared else (a, b)
        days_old, days_alone = _days_of(old, x, y, n), _days_of(alone, x, y, m)
    else:
        days_old = days_alone = None
    draw = rng.choices
    first = odds._paths(rng, list(range(len(days_new))), 0, ahead, paths)
    second = first if shared or days_old is None else [draw(range(len(days_old)), k=ahead) for _ in range(paths)]
    zero = odds.no_edge(r[:m]) + [0.0] * (len(r) - m) if m else r

    def lives(kind: str):
        for p, q in zip(first, second):
            if kind == "now":
                yield map(days_alone.__getitem__, q)
            elif days_old is None:
                yield map(days_new.__getitem__, p)
            else:
                yield (days_old[j] + days_new[i] for i, j in zip(p, q))
    return {"r": r, "zero": zero, "lives": lives, "shared": shared if runs else None, "taken": n}


def _reach(lives, r: Sequence[float], risk: float, rules: Dict) -> Dict:
    """How often the goal comes first, how often the loss, and how many months it usually takes."""
    won, lost, n = [], 0, 0
    for life in lives:
        life = _Counted(life)
        end = odds._end_of(life, r, risk, rules)
        n += 1
        if end == "pass":
            won.append(life.n)
        lost += end in ("total_loss", "daily_loss")
    return {"chance": len(won) / n, "lost": lost / n, "months": sorted(won)[len(won) // 2] / 30.4 if len(won) >= n / 20 else None}


def _grow(lives, r: Sequence[float], risk: float, room: Optional[float]) -> Dict:
    """Twelve months: the usual gain and the usual worst drop, and how often it ends higher with the room kept."""
    gains, drops, good, lost, n = [], [], 0, 0, 0
    for life in lives:
        total = high = drop = 0.0
        gone = False
        for day in life:
            for i in day:
                total += r[i] * risk
                high = max(high, total)
                drop = max(drop, high - total)
                gone = gone or (room is not None and total <= -room)
        gains.append(total)
        drops.append(drop)
        n, good, lost = n + 1, good + (total > 0 and not gone), lost + gone
    gain, drop = sorted(gains)[n // 2], sorted(drops)[n // 2]
    return {"chance": good / n, "lost": lost / n, "months": None, "gain_usd": round(gain, 2), "drop_usd": round(drop, 2),
            "ratio": round(gain / drop, 3) if drop else None if gain > 0 else 0.0}      # None: it never fell


def play(idea: List[Dict], span: Tuple[int, int], goal: Dict, runs: List[Dict], se: float, paths: int = PATHS,
         seed: int = SEED) -> Dict:
    """The goal for what runs, for that with the idea, and for the same trades without an edge."""
    risk, room, make = goal.get("risk_usd") or 1.0, goal.get("left_to_lose"), goal.get("left_to_make")
    reach = bool(make and room)
    ahead = HORIZON_DAYS if reach else GROW_DAYS
    b = _books(idea, span, runs, goal.get("max_open"), random.Random(seed), ahead, paths, se)
    if reach:
        rules = {"target": make, "max_loss": room, "daily_loss": None, "daily_stop": goal.get("max_daily_loss_usd"),
                 "days": None, "min_days": 0}

        def run(kind, r):
            return _reach(b["lives"](kind), r, risk, rules)
    else:
        def run(kind, r):
            return _grow(b["lives"](kind), r, risk, room)
    return {"mode": "reach" if reach else "grow", "no_edge": run("with", b["zero"]), "with_idea": run("with", b["r"]),
            "now": run("now", b["r"]) if runs else None, "shared_days": b["shared"], "taken": b["taken"]}


# ================================================================== the verdict

def _shown(v: Any, unit: str) -> str:
    """One measured number as a page shows it. The number itself stays beside it."""
    if v is None:
        return "nothing to measure"
    if unit == "R":
        return f"{'-' if v < -0.0004 else '+'}${abs(v):.2f}"
    return _pct(v) if unit == "share" else usd(v) if unit == "usd" else f"{v:g}"


def _pct(x: float) -> str:
    return odds._pct(x)


def _luck(avg: float, se: float) -> Dict:
    """How rare a result this good is among rules that earn exactly their costs. Shown, never deciding."""
    z = (math.inf if avg > 0 else 0.0) if se == 0 else avg / se if math.isfinite(se) else 0.0
    p = 0.5 * math.erfc(z / math.sqrt(2))
    if z <= 0:
        return {"one_in": 1, "says": "Most rules without an edge do at least this well."}
    n = max(2, round(1 / p)) if p > 1e-6 else 1_000_000
    n = n if n < 1000 else round(n, 1 - len(str(n)))
    return {"one_in": n, "says": f"About 1 in {n:,} rules without an edge looks this good by luck."}


def _per_market(trades: Sequence[Dict], tested: Dict) -> Dict[str, Dict]:
    out = {}
    for sym, m in tested["markets"].items():
        mine = [t for t in trades if t["symbol"] == sym]
        stops = sorted(t["stop_pct"] for t in mine if t.get("stop_pct"))
        out[sym] = {**m, "trades": len(mine), "avg_r": round(_mean([t["r"] for t in mine]), 4),
                    "gross_r": round(_mean([t["gross_r"] for t in mine]), 4), "cost_r": round(_mean([t["cost_r"] for t in mine]), 4),
                    "total_r": round(sum(t["r"] for t in mine), 2), "stop_pct": stops[len(stops) // 2] if stops else None}
    return out


def _facts(out: Dict, tested: Dict, goal: Dict) -> None:
    """The plain facts beside the rules. None of them decides."""
    info, now, whole, risk = out["info"], goal.get("left_to_lose"), goal.get("lose_usd"), goal.get("risk_usd")
    drop = "Worst drop in the test: " + (f"{usd(out['drop_usd'])} at {usd(risk)} a trade" if risk else times_risk(out["drop_r"]))
    if risk:
        if now:
            left = goal.get("left_now")
            drop += (f". The account can lose {usd(now)} from its start" + (f", and has {usd(left)} of it left today" if left < now else "")
                     if left is not None else f". The account can lose {usd(now)} now" + (f", {usd(whole)} in all" if whole and whole > now else ""))
            if out["drop_usd"] > now and out["avg_r"] > 0:
                out["fits_at_usd"] = math.floor(now / out["drop_r"] * 100) / 100
                drop += (f". Started at its worst moment it would have ended the account; at {usd(out['fits_at_usd'])} a trade "
                         f"or less it would not have")
    info.append(drop + ".")
    good = sum(1 for m in out["markets"].values() if m["total_r"] > 0)
    info.append(f"{good} of {len(out['markets'])} markets made money. They move like about {max(1, round(out['separate_markets']))} separate "
                f"one{'' if round(out['separate_markets']) <= 1 else 's'}.")
    sides = {s: [t["r"] for t in tested["trades"] if t["side"] == s] for s in ("long", "short")}
    if out["trades"]:
        info.append("; ".join(f"{len(v)} {s} trades, on average {per_dollar(_mean(v))}" if v else f"no {s} trades" for s, v in sides.items()) + ".")
    if tested.get("skipped"):
        info.append("Left out: " + "; ".join(f"{x['symbol']} ({x['error']})" for x in tested["skipped"]) + ".")


def _worth(year: Dict) -> Tuple[float, float]:
    """A usual year to compare with another: its gain for each dollar of drop, then the gain."""
    return (math.inf if year["ratio"] is None else year["ratio"], year["gain_usd"])


def _goal(out: Dict, tested: Dict, goal: Dict, runs: List[Dict], se: float, paths: int, row: Any, cause: Optional[str]) -> Optional[str]:
    """The last two rules, from the futures played forward. Returns the cause, an earlier one first."""
    info = out["info"]
    if goal.get("left_to_lose") == 0:
        row("goal", "Room left to lose", 0.0, "above $0", False, "usd")
        info.append("This account has nothing left to lose, so no idea can be added to it.")
        return cause or "does_not_fit"
    span = (tested["from_ts"] // DAY_MS, tested["to_ts"] // DAY_MS)
    got = play(tested["trades"], span, goal, runs, se, paths)
    yours, base = got["with_idea"], got["now"] or got["no_edge"]
    than = "what runs now" if got["now"] else "no edge"
    size = f"at {usd(goal['risk_usd'])} a trade" if goal.get("risk_usd") else "at $1 a trade, since no size is set"
    if goal.get("left_to_lose"):
        ok = yours["lost"] <= 0.5 or (got["now"] is not None and yours["lost"] < got["now"]["lost"])
        fine = row("drop", "Chance to lose the room first" if got["mode"] == "reach" else "Chance to lose the room in a year",
                   round(yours["lost"], 3), "50% or less" + (", or less than now" if got["now"] else ""), ok, "share")
        cause = cause or (None if fine else "drop_too_big")
    up = yours["chance"] - base["chance"]
    if got["mode"] == "reach":
        sooner = yours["months"] and base["months"] and yours["months"] <= SOONER * base["months"]
        ok = up >= CLEARER or (up > -CLEARER and bool(sooner))
        fine = row("goal", "Chance to reach the goal", round(yours["chance"], 3), f"more than {_pct(base['chance'])} ({than})", ok, "share")
        when = f". When it gets there it usually takes about {max(1, round(yours['months']))} month{'' if round(yours['months']) <= 1 else 's'}" if yours["months"] else ""
        says = (f"Make {usd(goal['left_to_make'])} before losing {usd(goal['left_to_lose'])}, {size}: {_pct(got['no_edge']['chance'])} without "
                f"an edge" + (f", {_pct(got['now']['chance'])} with what runs now" if got["now"] else "")
                + f", {_pct(yours['chance'])} with this idea{' added' if got['now'] else ''}{when}.")
    else:
        # without any drop there is nothing to divide by: that is the best there is, and among two such the larger gain
        ok = yours["gain_usd"] > 0 and (not got["now"] or _worth(yours) > _worth(base))
        fine = row("goal", "Usual gain in a year for each dollar of drop", yours["ratio"],
                   f"more than {'no drop at all' if base['ratio'] is None else usd(base['ratio']) if got['now'] else '$0'} ({than})", ok, "",
                   shown="no drop at all" if yours["ratio"] is None else usd(yours["ratio"]))
        says = (f"No amount to reach, so growth against the drop decides. A usual year {size}: {usd(yours['gain_usd'])} with a worst drop of "
                f"{usd(yours['drop_usd'])}" + (f"; what runs now alone: {usd(base['gain_usd'])} with {usd(base['drop_usd'])}" if got["now"] else "")
                + ".")
    if got["shared_days"] is False:
        says += " What runs now shares too few days with this test, so trades that fall together are not measured."
    expect = careful(out["avg_r"], se)
    says += f" It counts on {per_dollar(expect)}, not the {per_dollar(out['avg_r']).split(' ')[0]} of the test, because tests flatter."
    out["goal"] = {"mode": got["mode"], "no_edge": round(got["no_edge"]["chance"], 3), "now": round(got["now"]["chance"], 3) if got["now"] else None,
                   "with_idea": round(yours["chance"], 3), "months": round(yours["months"], 1) if yours["months"] else None,
                   "months_now": round(got["now"]["months"], 1) if got["now"] and got["now"]["months"] else None,
                   "expected_r": round(expect, 4), "says": says,
                   **({"year": {k: {x: v[x] for x in ("gain_usd", "drop_usd", "ratio")} for k, v in got.items()
                                if k in ("no_edge", "now", "with_idea") and v}} if got["mode"] == "grow" else {})}
    return cause or (None if fine else "does_not_fit")


def judge(tested: Dict, goal: Dict, running: Optional[Sequence[Dict]] = None, paths: int = PATHS) -> Dict:
    """The verdict on one result of ``test``. ``goal`` is ``goals.for_account``; ``running`` the closed trades of
    what runs there (``running_on``). A first test ends as ``candidate`` or ``dropped``. The sealed one too, and says
    in ``sealed`` whether it ``held``, ``failed``, or had ``too_few`` trades to tell: neither a pass nor a fail, so
    the idea stays a candidate and goes to its paper trial marked so."""
    trades = tested["trades"]
    n, neff, k = len(trades), tested["n_eff"]["n_eff"], max(1, tested["n_eff"]["markets"])
    separate = n * min(1.0, neff / k)
    avg, gross, cost = (_mean([t[x] for t in trades]) for x in ("r", "gross_r", "cost_r"))
    se = spread(trades)
    sealed = bool(tested.get("sealed"))
    z = Z_SEALED if sealed else Z_FIRST
    low = avg - z * se if math.isfinite(se) else None
    per = _per_market(trades, tested)
    best = max(per, key=lambda s: per[s]["total_r"]) if per else None
    rest = [t["r"] for t in trades if t["symbol"] != best]
    risk = goal.get("risk_usd") or None
    drop = drop_of(played(trades, goal.get("max_open")))
    least = MIN_SEALED if sealed else MIN_SEPARATE

    measures, info = [], []

    def row(key: str, label: str, got: Any, needed: str, ok: bool, unit: str = "R", shown: Optional[str] = None) -> bool:
        measures.append({"key": key, "label": label, "got": got, "shown": shown or _shown(got, unit), "needed": needed, "ok": bool(ok), "unit": unit})
        return bool(ok)

    enough = row("trades", "Separate trades", round(separate), f"{least} or more", separate >= least, "")
    before = row("gross_r", "Made for each $1 risked, before costs", round(gross, 3), "above $0", gross > 0)
    after = row("avg_r", "Made for each $1 risked, after costs", round(avg, 3), "above $0", avg > 0)
    sure = row("avg_r_low", "The same, counted carefully", None if low is None else round(low, 3), "above $0", low is not None and low > 0)
    out = {"state": "dropped", "cause": None, "measures": measures, "info": info, "avg_r": round(avg, 4),
           "avg_r_low": None if low is None else round(low, 4), "cost_r": round(cost, 4), "gross_r": round(gross, 4),
           "drop_r": round(drop, 2), "drop_usd": round(drop * risk, 2) if risk else None, "trades": n,
           "independent_trades": round(separate), "markets": per, "separate_markets": neff, "goal": None,
           "luck": _luck(avg, se), "sealed": None}
    if separate < MIN_SEALED:      # not even enough to say why
        cause = "too_few_trades"
    elif not before:
        cause = "no_edge"
    elif not after:
        cause = "costs"
    elif not enough:
        cause = "too_few_trades"
    else:
        cause = None if sure else "no_edge"
    _facts(out, tested, goal)

    if sealed:
        few = separate < least
        out["sealed"] = "too_few" if few else "failed" if cause else "held"
        if few:
            info.insert(0, "The sealed part had too few trades to tell. That is no pass and no fail: only the paper trial can say.")
        elif cause:
            info.insert(0, "On the prices kept back it did not hold up.")
        out["state"], out["cause"] = ("dropped", "sealed_failed") if out["sealed"] == "failed" else ("candidate", None)
        return out

    alone = row("one_market", f"The same without {best or 'its best market'}", round(_mean(rest), 3) if rest else None, "above $0",
                bool(rest) and _mean(rest) > 0)
    if cause is None and not alone:
        cause = "one_market"
    if after:       # an idea that makes nothing cannot help a goal: nothing to play forward
        cause = _goal(out, tested, goal, history(running), se, paths, row, cause)
    out["cause"] = cause
    out["state"] = "dropped" if cause else "candidate"
    return out
