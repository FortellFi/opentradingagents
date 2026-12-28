"""What are my chances? Two questions, each answered beside the same number with no edge.

* **pass**: an account with rules (an evaluation). The chance to make the profit target before
  the total loss limit, a daily loss limit or the deadline ends it, optionally with a minimum
  number of trading days.
* **profit**: any other account. The chance to be in profit after N trades, and to touch the
  user's own loss limit on the way.

It is **report-only**: it changes no setting, and it never calls one trade size the best.

How it works. A Monte Carlo with a fixed seed over the strategy's real results in R (profit or
loss over the risk at entry), the same draws for every size and for the no-edge figure.

* **No edge** is the same results moved by their average, so the average is zero and the spread is
  kept. Costs are inside the results, so this is a trader who just covers costs: a real one
  without an edge does a little worse, and the gap shown is, if anything, too small.
* **Days.** Daily limits and deadlines are about days, so whole calendar days are drawn (trades
  that closed together stay together, days without a trade count). Several strategies are drawn
  from the days all their histories share, else their pace would be wrong. A history without dates
  falls back to single trades at ``TRADES_PER_DAY`` a day, and the report says so.
* **Your own daily limit** (``daily_stop``) does what the app does: no more trades that day. Only a
  daily limit of the account's rules (``daily_loss``) ends the account.
* **The range** (10th to 90th percentile) redraws the history itself: it is how far a history this
  short could be off. The draws alone would look far more certain than they are.

* **No certainty.** Under ``MIN_TRADES`` results, or with only wins or only losses, there is no
  figure: such a history can only repeat itself. A share that rounds to 0% or 100% is written as
  "under 1%" or "over 99%".

Not modelled: the swing of open trades, positions that move together beyond one day's closes, and
changing the size on the way.
"""
import random
from typing import Dict, List, Optional, Sequence, Tuple

from . import floor_odds
from .floor_odds import N_TRADES, PATHS, RISK_FRACTIONS, SEED

#: Below this many trades no chance is given: a handful of results drawn again and again only repeats
#: them. Its own number, since the floor odds (``floor_odds.MIN_TRADES``) ask an easier question.
MIN_TRADES = 20
DAYS_AHEAD = 90          # how far the pass question looks when the account has no deadline
TRADES_PER_DAY = 3       # only for a history without dates
RANGE_SAMPLES = 40       # histories redrawn for the range, and the paths played in each
RANGE_PATHS = 250
PAGE_PATHS = 2000        # the page recomputes every few minutes, so it plays fewer
#: Shares of paths a pass question ends in. ``undecided`` only without a deadline.
ENDS = ("pass", "total_loss", "daily_loss", "deadline", "undecided")

Dated = Sequence[Tuple[float, Optional[int]]]


def _num(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _pct(x: float) -> str:
    """A share as a whole percent, and never as a certainty."""
    n = round(100 * x)
    return "under 1%" if n < 1 else "over 99%" if n > 99 else f"{n}%"


def _about(x: float) -> str:
    p = _pct(x)
    return f"About {p}" if p[0].isdigit() else p.capitalize()


def _usd(x: float) -> str:
    return f"${x:,.0f}" if float(x).is_integer() else f"${x:,.2f}"


# ---------------------------------------------------------------- the history

def shared_days(groups: Sequence[Dated]) -> List[Tuple[float, Optional[int]]]:
    """The results of several strategies, from the days all their histories cover. All of them
    when some have no dates, or the shared days hold too few trades."""
    groups = [list(g) for g in groups if g]
    every = [x for g in groups for x in g]
    if len(groups) < 2 or any(d is None for _, d in every):
        return every
    lo = max(min(d for _, d in g) for g in groups)
    hi = min(max(d for _, d in g) for g in groups)
    inside = [x for x in every if lo <= x[1] <= hi]
    return inside if len(inside) >= MIN_TRADES else every


def day_blocks(dated: Dated) -> Optional[List[List[int]]]:
    """Per calendar day from the first to the last, the positions of the results that closed on
    it. None when any result has no date."""
    days = [d for _, d in dated]
    if not days or any(d is None for d in days):
        return None
    lo = min(days)
    out: List[List[int]] = [[] for _ in range(max(days) - lo + 1)]
    for i, d in enumerate(days):
        out[d - lo].append(i)
    return out


def no_edge(pool: Sequence[float]) -> List[float]:
    mean = sum(pool) / len(pool)
    return [r - mean for r in pool]


# ---------------------------------------------------------------- playing it forward

def _paths(rng: random.Random, blocks: Optional[List[List[int]]], size: int, days: int, paths: int):
    """``paths`` futures of ``days`` days, each day the positions of its results."""
    if blocks is not None:
        return [rng.choices(blocks, k=days) for _ in range(paths)]
    ids = range(size)
    return [[rng.choices(ids, k=TRADES_PER_DAY) for _ in range(days)] for _ in range(paths)]


def _end_of(path, r: Sequence[float], risk: float, rules: Dict) -> str:
    """How one future ends. The first line crossed decides."""
    target, max_loss = rules["target"], rules["max_loss"]
    daily_loss, daily_stop, min_days = rules["daily_loss"], rules["daily_stop"], rules["min_days"]
    total, traded = 0.0, 0
    for day in path:
        if not day:
            continue
        traded += 1
        today = 0.0
        for i in day:
            move = r[i] * risk
            total += move
            today += move
            if total <= -max_loss:
                return "total_loss"
            if daily_loss is not None and today <= -daily_loss:
                return "daily_loss"
            if total >= target and traded >= min_days:
                return "pass"
            if daily_stop is not None and today <= -daily_stop:
                break          # the app opens nothing more that day
    return "deadline" if rules["days"] is not None else "undecided"


def _pass_shares(futures, r: Sequence[float], risk: float, rules: Dict) -> Dict:
    n = dict.fromkeys(ENDS, 0)
    for path in futures:
        n[_end_of(path, r, risk, rules)] += 1
    return {k: v / len(futures) for k, v in n.items()}


def _profit_shares(futures, r: Sequence[float], risk: float, max_loss: Optional[float]) -> Dict:
    won = touched = 0
    for path in futures:
        total, low = 0.0, 0.0
        for i in path:
            total += r[i] * risk
            if total < low:
                low = total
        won += total > 1e-9
        touched += max_loss is not None and low <= -max_loss
    return {"profit": won / len(futures),
            "touch_loss": touched / len(futures) if max_loss is not None else None}


def _band(vals: List[float]) -> Dict:
    vals = sorted(vals)
    k = len(vals) // 10
    return {"low": round(vals[k], 3), "high": round(vals[-1 - k], 3)}


# ---------------------------------------------------------------- the report

def _refuse(base: Dict, short: str, says: str) -> Dict:
    return {**base, "ok": False, "short": short, "says": says}


def report(dated: Dated, source: Optional[str], *, max_risk=None, risk_sizes: Optional[Sequence[float]] = None,
           target=None, max_loss=None, daily_loss=None, daily_stop=None, days=None, min_days: int = 0,
           n_trades: int = N_TRADES, paths: int = PATHS, seed: int = SEED) -> Dict:
    """The answer for one account, from results and rules already in hand. Pure."""
    dated = [(float(r), d) for r, d in (dated or [])]
    pool = [r for r, _ in dated]
    question = "pass" if target is not None else "profit"
    rules = {"target": target, "max_loss": max_loss, "daily_loss": daily_loss, "daily_stop": daily_stop,
             "days": days, "min_days": int(min_days or 0)}
    base = {"question": question, "source": source, "trades_used": len(pool), "rules": rules}
    if source is None or len(pool) < MIN_TRADES:
        return _refuse(base, "not enough trades",
                       f"Not enough trades to say yet: {len(pool)}, and it needs at least {MIN_TRADES}.")
    for kind, missing in (("losing", all(r >= 0 for r in pool)), ("winning", all(r <= 0 for r in pool))):
        if missing:
            return _refuse(base, f"no {kind} trade yet",
                           f"No {kind} trade in {len(pool)}, so this history cannot say how likely one is.")
    if question == "pass" and max_loss is None:
        return _refuse(base, "no loss limit", "To estimate a pass it needs the total loss limit too: add --max-loss.")
    if max_loss is not None and max_loss <= 0:
        return _refuse(base, "loss limit reached", "The loss limit is already reached.")
    if target is not None and target <= 0:
        return _refuse(base, "target reached", "The profit target is already reached.")
    if days is not None and days <= 0:
        return _refuse(base, "deadline passed", "The deadline has passed.")
    if risk_sizes:
        sizes = [(None, float(x)) for x in risk_sizes if x > 0]
    else:
        sizes = [(f, round(max_risk * f, 2)) for f in RISK_FRACTIONS] if max_risk and max_risk > 0 else []
    if not sizes:
        return _refuse(base, "no risk per trade", "It needs a risk per trade: set max_risk_per_trade_usd or add --risk-usd.")

    rng, zero = random.Random(seed), no_edge(pool)
    ids = range(len(pool))
    if question == "pass":
        blocks = day_blocks(dated)
        ahead = max(1, int(round(days))) if days is not None else DAYS_AHEAD
        futures = _paths(rng, blocks, len(pool), ahead, paths)
        pace = len(pool) / len(blocks) if blocks is not None else TRADES_PER_DAY
        base.update(days_ahead=ahead, trades_per_day=round(pace, 2),
                    drawn="days" if blocks is not None else "trades")

        def play(r, risk):
            return _pass_shares(futures, r, risk, rules)

        def again(risk):
            if blocks is not None:
                redrawn, r = rng.choices(blocks, k=len(blocks)), pool
            else:
                redrawn, r = None, rng.choices(pool, k=len(pool))
            return _pass_shares(_paths(rng, redrawn, len(pool), ahead, RANGE_PATHS), r, risk, rules)["pass"]
    else:
        futures = [rng.choices(ids, k=n_trades) for _ in range(paths)]
        base.update(trades_ahead=n_trades, drawn="trades")

        def play(r, risk):
            return _profit_shares(futures, r, risk, max_loss)

        def again(risk):
            r = rng.choices(pool, k=len(pool))
            return _profit_shares([rng.choices(ids, k=n_trades) for _ in range(RANGE_PATHS)], r, risk, None)["profit"]

    rows = [{"risk_per_trade_usd": usd, "risk_fraction": f, "yours": play(pool, usd), "no_edge": play(zero, usd)}
            for f, usd in sizes]
    band = _band([again(sizes[0][1]) for _ in range(RANGE_SAMPLES)])
    rep = {**base, "ok": True, "paths": paths, "seed": seed, "rows": rows, "range": band,
           "could_be_luck": band["low"] <= rows[0]["no_edge"][question]}
    return {**rep, "says": _says(rep)}


def _says(rep: Dict) -> str:
    row, rules, q = rep["rows"][0], rep["rules"], rep["question"]
    you, low, high = _about(row["yours"][q]), _pct(rep["range"]["low"]), _pct(rep["range"]["high"])
    span = f"(likely between {low} and {high})" if low != high else f"(likely {low})"
    size = f"risking {_usd(row['risk_per_trade_usd'])} a trade"
    if q == "pass":
        when = f"within {rep['days_ahead']} days"
        out = [f"{you} chance to pass {span}: make {_usd(rules['target'])} before losing "
               f"{_usd(rules['max_loss'])}, {when}, {size}."]
        out.append(f"Its pace is {rep['trades_per_day']:g} trades a day." if rep["drawn"] == "days" else
                   f"The history has no dates, so it assumes {TRADES_PER_DAY} trades a day.")
    else:
        out = [f"{you} chance to be in profit after {rep['trades_ahead']} trades {span}, {size}."]
        if row["yours"]["touch_loss"] is not None:
            out.append(f"{_about(row['yours']['touch_loss'])} chance to touch the "
                       f"{_usd(rules['max_loss'])} loss limit on the way.")
    out.append(f"With no edge at all it would be {_pct(row['no_edge'][q])}.")
    if rep["could_be_luck"]:
        out.append("The likely range reaches that, so this history could still be luck.")
    out.append(f"From {rep['trades_used']} {rep['source']} trades"
               + (", and backtests flatter." if rep["source"] == "backtest" else "."))
    out.append("Report only: the size is your decision.")
    return " ".join(out)


# ---------------------------------------------------------------- the accounts

def _to_target(summary: Dict) -> Optional[float]:
    """Profit still to make, when the account has a target."""
    left = _num(summary.get("to_target_usd"))
    if left is not None:
        return left
    goal, equity, start = (_num(summary.get(k)) for k in ("profit_target_usd", "equity_usd", "capital_usd"))
    return round(goal - (equity - start), 2) if None not in (goal, equity, start) else None


def collect(cfg: Dict, trader_obj, floor_pool: Optional[Dict] = None) -> Dict:
    """The history for this question: the first source with ``MIN_TRADES`` results. ``floor_pool``,
    what the floor odds already read, is used again when it is long enough."""
    if floor_pool and sum(map(len, floor_pool["groups"])) >= MIN_TRADES:
        return floor_pool
    return floor_odds.collect_r_multiples(cfg, trader_obj, min_trades=MIN_TRADES)


def reports(cfg: Dict, floors: Dict, pool: Dict, accounts: Optional[Dict] = None, *,
            typed: Optional[Dict] = None, n_trades: int = N_TRADES, paths: int = PATHS) -> Dict:
    """One report per connection. ``floors`` (``trader.floors()``), ``pool``
    (``collect``) and ``accounts`` (the cached live-account summaries) are
    already read, so this makes no venue call. ``typed`` (from the CLI) wins over what is read."""
    limits = cfg.get("limits") or {}
    dated = shared_days(pool["groups"])
    out = {}
    for name, f in floors.items():
        lost, floor = _num(f.get("account_loss")), _num(f.get("max_total_loss_usd"))
        room = floor_odds._room_left(floor - lost if None not in (floor, lost) else None, f.get("venue_loss_room"))
        summary = ((accounts or {}).get(name) or {}).get("summary") or {}
        out[name] = report(dated, pool["source"], n_trades=n_trades, paths=paths, **{
            "max_risk": _num(limits.get("max_risk_per_trade_usd")),
            "daily_stop": _num(limits.get("max_daily_loss_usd")),
            "target": _to_target(summary), "max_loss": room["room_left_usd"],
            "days": _num(summary.get("days_left")), **(typed or {})})
    return {"connections": out}
