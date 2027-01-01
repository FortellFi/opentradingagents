"""What kind of idea a strategy is, which of its saved backtests counts, and how much a small count says.
Reads what is on file; it starts nothing and changes no setting.

**Kinds.** A strategy's kind comes from ``family:`` in its strategy.md when it is one of ``FAMILIES``; else from
its tags through ``TAG_FAMILY`` (a tag such as ``idea`` or ``long-only`` says nothing about the kind and is not
mapped); when several match, the most specific in ``PRIORITY`` wins and the others are named; else ``other``.

**Which run counts.** Each strategy once, not each run, judged by the pass rules in force today. People run a main
backtest and then checks around it (a harsher cost run, a short confirmation, another market), so the latest run is
often not the main one. ``MAIN_RULE`` picks it per market, and every run left out is counted with its reason.

**Small counts.** A group's pass share is pulled toward the overall share by ``PRIOR_WEIGHT`` made-up strategies (a
Beta prior centred on the overall share), so 1 of 2 does not read as 50%. Its likely range is the 10th to 90th
percentile of that Beta, from seeded draws. Below ``ENOUGH_PASSES`` passes in all no group is named as standing out.
"""
import random
import re
from typing import Dict, List, Optional, Sequence, Tuple

from . import backtest, markets, state, testplan

FAMILIES = ("trend", "momentum", "breakout", "pullback", "mean_reversion", "volume", "volatility",
            "seasonality", "funding_positioning", "other")
WORDS = {"mean_reversion": "mean reversion", "funding_positioning": "funding and positioning"}

#: Tag -> family. Only tags that say what kind of idea it is; anything else is ignored.
TAG_FAMILY = {
    "trend": "trend", "trend-following": "trend", "trend-filter": "trend", "trend-quality": "trend",
    "trend-continuation": "trend", "moving-average": "trend", "ma-cross": "trend", "ema": "trend",
    "hull": "trend", "supertrend": "trend", "ichimoku": "trend", "adx": "trend", "aroon": "trend",
    "efficiency-ratio": "trend", "robust-slope": "trend", "regression": "trend", "time-series": "trend",
    "momentum": "momentum", "macd": "momentum", "kst": "momentum", "acceleration": "momentum",
    "impulse": "momentum", "relative-vigor": "momentum", "tstat": "momentum", "multi-horizon": "momentum",
    "rank": "momentum", "persistence": "momentum",
    "breakout": "breakout", "donchian": "breakout", "turtle": "breakout", "channel": "breakout",
    "range": "breakout", "compression": "breakout", "inside-bar": "breakout",
    "pullback": "pullback", "reclaim": "pullback", "retracement": "pullback",
    "mean-reversion": "mean_reversion", "reversion": "mean_reversion", "reversal": "mean_reversion",
    "contrarian": "mean_reversion", "oscillator": "mean_reversion", "bollinger": "mean_reversion",
    "zscore": "mean_reversion", "stochastic": "mean_reversion", "exhaustion": "mean_reversion",
    "divergence": "mean_reversion", "envelope": "mean_reversion", "rsi": "mean_reversion",
    "trap": "mean_reversion",
    "volume": "volume", "volume-profile": "volume", "money-flow": "volume", "order-flow": "volume",
    "absorption": "volume", "pressure": "volume", "volume-clock": "volume", "climax": "volume",
    "nvi": "volume", "vwap": "volume", "obv": "volume", "volume-regime": "volume",
    "volatility": "volatility", "volatility-regime": "volatility", "atr": "volatility",
    "semivariance": "volatility", "volatility-scaled": "volatility", "mass-index": "volatility",
    "variance-ratio": "volatility",
    "seasonality": "seasonality", "calendar": "seasonality", "day-of-week": "seasonality",
    "session": "seasonality", "overnight": "seasonality", "weekly-open": "seasonality",
    "funding": "funding_positioning", "positioning": "funding_positioning", "open-interest": "funding_positioning",
    "crowd": "funding_positioning", "retail-rush": "funding_positioning", "basis": "funding_positioning",
    "cot": "funding_positioning", "insider": "funding_positioning", "short-interest": "funding_positioning",
}
#: When tags match several families, the most specific one wins (first in this list).
PRIORITY = ("funding_positioning", "seasonality", "pullback", "breakout", "mean_reversion", "volume",
            "volatility", "momentum", "trend")

PRIOR_WEIGHT = 4.0     # made-up strategies at the overall share, added to every group
BAND_DRAWS = 4000
BAND_SEED = 1729
ENOUGH_PASSES = 10     # fewer passes than this in all: groups cannot be told apart


def word(family: str) -> str:
    return WORDS.get(family, family)


# ---------------------------------------------------------------- labels

def front_matter(name: str) -> Optional[Dict]:
    """The strategy.md front matter of ``name`` from the strategy folders, or None."""
    from . import spec
    try:
        folder = spec.discover().get(name)
        if folder is None:
            return None
        raw, _ = spec.read_front_matter(folder / "strategy.md")
        fm = state.yaml.safe_load(raw)
        return fm if isinstance(fm, dict) else None
    except Exception:  # noqa: BLE001 - a strategy that cannot be read is labelled "other", and says so
        return None


def label(front: Optional[Dict]) -> Dict:
    """``{"family", "from": "family" | "tags" | "none", "how"}`` for one strategy."""
    if front is None:
        return {"family": "other", "from": "none", "how": "its strategy.md was not found, so it is other"}
    fam = front.get("family")
    if isinstance(fam, str):
        key = fam.strip().lower().replace(" ", "_").replace("-", "_")
        key = {"funding": "funding_positioning", "positioning": "funding_positioning"}.get(key, key)
        if key in FAMILIES:
            return {"family": key, "from": "family", "how": f"family: {fam} in strategy.md"}
    tags = [str(t).strip().lower() for t in (front.get("tags") or []) if t is not None]
    hits = {}
    for tg in tags:
        if tg in TAG_FAMILY:
            hits.setdefault(TAG_FAMILY[tg], []).append(tg)
    if hits:
        best = next(f for f in PRIORITY if f in hits)
        others = [f"{word(f)} ({', '.join(hits[f])})" for f in PRIORITY if f in hits and f != best]
        how = f"tag {', '.join(hits[best])} -> {word(best)}"
        if others:
            how += f"; also matched {', '.join(others)}, {word(best)} is more specific"
        if isinstance(fam, str):
            how = f"family: {fam} is not one of the known families; " + how
        return {"family": best, "from": "tags", "how": how}
    why = f"family: {fam} is not a known family and " if isinstance(fam, str) else ""
    return {"family": "other", "from": "none",
            "how": f"{why}no tag names a kind ({', '.join(tags) or 'no tags'}), so it is other"}


def asset_class(run: Dict) -> str:
    kinds = {markets.asset_class(s) for s in run.get("symbols") or [] if s}
    if not kinds:
        return "unknown"
    return kinds.pop() if len(kinds) == 1 else "mixed"


# ---------------------------------------------------------------- picking and judging

def costs_charged(run: Dict) -> bool:
    c = run.get("costs") or {}
    return (c.get("fee_bps") or 0) > 0 or (c.get("slippage_bps") or 0) > 0


def judge(run: Dict, rules: Dict) -> Dict:
    """The run judged by today's pass rules."""
    return testplan.keep_missed(run, backtest.verdict(run.get("metrics") or {}, rules))


MAIN_RULE = ("Per market (its markets and timeframe), the main run is: costs recorded as the venue's or "
             "measured first, then the lowest cost per side among the rest (typed in, or with no source on "
             "record; a harsher check charges more by design), then the longest window, then the latest. Only markets the strategy "
             "declares count when any run is on one. A strategy passes when the main run of any of those "
             "markets passes.")


def cost_kind(run: Dict) -> str:
    """``venue`` (recorded as the venue's or measured), ``typed`` (recorded as typed in, such as
    --fee-bps) or ``unrecorded`` (an older run that does not say)."""
    f = (run.get("costs") or {}).get("from") or {}
    if not f:
        return "unrecorded"
    if any(isinstance(v, str) and v.strip().startswith("--") for v in f.values()):
        return "typed"
    return "venue"


def per_side_bps(run: Dict) -> float:
    c = run.get("costs") or {}
    return float(c.get("fee_bps") or 0) + float(c.get("slippage_bps") or 0)


def window(run: Dict) -> float:
    a, b = run.get("from_ts"), run.get("to_ts")
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > a:
        return float(b - a)
    return float(run.get("bars") or 0) * 1e-9   # no dates: the bar count only breaks ties


def market_of(run: Dict) -> Tuple[Tuple[str, ...], str]:
    return tuple(sorted(str(x).upper() for x in run.get("symbols") or [] if x)), str(run.get("timeframe") or "?")


def _label_market(m: Tuple[Tuple[str, ...], str]) -> str:
    # a market as it is really written: anything else may be a sentence, and an agent reads this text
    syms, tf = [x if re.match(r"^[A-Z0-9^][A-Z0-9.:/_=^-]{0,31}$", x) else "another market" for x in m[0]], m[1]
    head = ", ".join(syms[:3]) + (f" +{len(syms) - 3}" if len(syms) > 3 else "")
    return f"{head} {tf}"


#: Typed-in costs and runs that do not say where theirs came from rank together, and the lowest cost
#: then decides: an old harsher check that recorded no source must never beat the run at usual costs.
_KIND_RANK = {"venue": 0, "unrecorded": 1, "typed": 1}
_KIND_WORDS = {"venue": "the venue's or measured costs", "typed": "the lowest costs on record for it, typed in",
               "unrecorded": "the lowest costs on record for it"}


def _bump(d: Dict[str, int], k: str, n: int = 1) -> None:
    if n:
        d[k] = d.get(k, 0) + n


def main_runs(runs: Sequence[Dict], declared: Optional[Sequence[str]]) -> Tuple[List[Dict], Dict[str, int]]:
    """The main run of each market of one strategy, by ``MAIN_RULE``, and why each other run was
    left out ({reason: count})."""
    left: Dict[str, int] = {}
    ok = []
    for r in runs:
        if not costs_charged(r):
            _bump(left, "no costs charged")
        elif not isinstance(r.get("metrics"), dict) or "trades" not in r["metrics"]:
            _bump(left, "no results recorded")
        else:
            ok.append(r)
    want = {str(x).upper() for x in declared or [] if x}
    on_declared = [r for r in ok if want & set(market_of(r)[0])]
    if want and on_declared:
        _bump(left, "a market the strategy does not declare", len(ok) - len(on_declared))
        ok = on_declared
    by: Dict[Tuple, List[Dict]] = {}
    for r in ok:
        by.setdefault(market_of(r), []).append(r)
    out = []
    for m, rs in by.items():
        # at equal costs a side, a run that also charged stops at the US open (sessions.py) is the truer one
        rs = sorted(rs, key=lambda r: (_KIND_RANK[cost_kind(r)], per_side_bps(r),
                                       not ((r.get("costs") or {}).get("open_stop") or {}).get("extra_r"),
                                       -window(r), -(r.get("n") or 0)))
        main = rs[0]
        for r in rs[1:]:
            harsher = (_KIND_RANK[cost_kind(r)] > _KIND_RANK[cost_kind(main)]
                       or per_side_bps(r) > per_side_bps(main) + 1e-9)
            _bump(left, "a harsher cost check on the same market" if harsher
                  else "a shorter or older run on the same market")
        days = window(main) / 86_400_000 if window(main) >= 1 else None
        why = (f"main run on {_label_market(m)}: {_KIND_WORDS[cost_kind(main)]} ({per_side_bps(main):g} bps a side)"
               + (f", {days:.0f} days" if days else "")
               + (f", the main one of {len(rs)} runs on this market" if len(rs) > 1 else ""))
        out.append({"market": _label_market(m), "run": main, "why": why})
    return out, left


def pick(runs: Sequence[Dict], fronts: Optional[Dict[str, Optional[Dict]]] = None,
         rules: Optional[Dict] = None) -> Tuple[Dict[str, Dict], Dict]:
    """Per strategy: its main run per market (``main_runs``), judged by ``rules``. Returns
    ({name: {"markets", "passed", "shown", "latest_passed"}}, {"runs": {reason: n},
    "strategies": {reason: n}})."""
    rules = rules if rules is not None else (state.load_config().get("rules") or {})
    by: Dict[str, List[Dict]] = {}
    left_runs: Dict[str, int] = {}
    for r in runs:
        if not r.get("strategy"):
            _bump(left_runs, "no strategy name")
            continue
        by.setdefault(r["strategy"], []).append(r)
    chosen: Dict[str, Dict] = {}
    left_strats: Dict[str, int] = {}
    for name, rs in by.items():
        front = (fronts or {}).get(name)
        declared = front.get("markets") if isinstance(front, dict) and isinstance(front.get("markets"), list) else None
        mains, left = main_runs(rs, declared)
        for k, v in left.items():
            _bump(left_runs, k, v)
        if not mains:
            _bump(left_strats, "no run with costs charged")
            continue
        for m in mains:
            v = judge(m["run"], rules)
            m.update(passed=v["verdict"] == "pass", missed=v["missed"])
        passing = sorted((m for m in mains if m["passed"]), key=lambda m: m["run"].get("n") or 0)
        shown = passing[0] if passing else max(mains, key=lambda m: (window(m["run"]), m["run"].get("n") or 0))
        latest = max((r for r in rs if costs_charged(r) and isinstance(r.get("metrics"), dict)),
                     key=lambda r: r.get("n") or 0, default=None)
        chosen[name] = {"markets": mains, "passed": bool(passing), "shown": shown,
                        "latest_passed": bool(latest and judge(latest, rules)["verdict"] == "pass")}
    return chosen, {"runs": left_runs, "strategies": left_strats}


# ---------------------------------------------------------------- shares

def _beta_band(a: float, b: float, rng: random.Random, q: float = 0.1) -> Tuple[float, float]:
    draws = sorted(rng.betavariate(a, b) for _ in range(BAND_DRAWS))
    k = max(0, min(len(draws) // 2 - 1, int(len(draws) * q)))
    return draws[k], draws[-1 - k]


def shrunk(passed: int, tried: int, p0: float, groups: int = 1) -> Dict:
    """Pass share pulled toward ``p0``, its likely range (10th to 90th percentile), and the range
    widened for ``groups`` groups compared (each end at 10% / groups) that decides standing out."""
    p0 = min(max(p0, 0.01), 0.99)
    a, b = passed + PRIOR_WEIGHT * p0, (tried - passed) + PRIOR_WEIGHT * (1 - p0)
    seed = BAND_SEED + 7919 * tried + passed
    lo, hi = _beta_band(a, b, random.Random(seed))
    wlo, whi = _beta_band(a, b, random.Random(seed), 0.1 / max(1, groups))
    return {"share": round(a / (a + b), 3), "low": round(lo, 3), "high": round(hi, 3),
            "wide_low": round(wlo, 4), "wide_high": round(whi, 4)}
