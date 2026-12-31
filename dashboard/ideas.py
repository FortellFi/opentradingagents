"""Which kinds of ideas pay off: what kind each strategy is, which of its saved backtests counts, how much a small
count says, and what kind to test next. Reads what is on file; it starts nothing and changes no setting.

**Kinds.** A strategy's kind comes from ``family:`` in its strategy.md when it is one of ``FAMILIES``; else from
its tags through ``TAG_FAMILY`` (a tag such as ``idea`` or ``long-only`` says nothing about the kind and is not
mapped); when several match, the most specific in ``PRIORITY`` wins and the others are named; else ``other``.

**Which run counts.** Each strategy once, not each run, judged by the pass rules in force today. ``mainrun.py`` picks
the main run of each market, and every run left out is counted with its reason.

**Small counts.** A group's pass share is pulled toward the overall share by ``PRIOR_WEIGHT`` made-up strategies (a
Beta prior centred on the overall share), so 1 of 2 does not read as 50%. Its likely range is the 10th to 90th
percentile of that Beta, from seeded draws. Below ``ENOUGH_PASSES`` passes in all no group is named as standing out.
Above it, a group stands out only when a range widened for the number of groups compared leaves the overall share.

**Next.** ``suggest`` draws a family by chance from those Betas (seedable), with an ``EXPLORE`` chance of the least
tried one instead. Then an asset class and timeframe the same way, from pairs on record or a timeframe next to one on
record (``TF_ORDER``). A family, asset class and timeframe already on record together is never suggested. Choosing where
to look does not make a pass less likely to be luck: each new try still counts (``variants.py``, ``deflated.py``).
"""
import random
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import backtest, floor_odds, mainrun, markets, state, testplan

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
EXPLORE = 0.1          # chance to pick the least-tried family instead of the draw
ENOUGH_PASSES = 10     # fewer passes than this in all: groups cannot be told apart
LUCK = ("Choosing where to look does not make a passing result less likely to be luck: every new "
        "try still counts as a try for the luck adjustment.")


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

def judge(run: Dict, rules: Dict) -> Dict:
    """The run judged by today's pass rules."""
    return testplan.keep_missed(run, backtest.verdict(run.get("metrics") or {}, rules))


MAIN_RULE = mainrun.MAIN_RULE + " A strategy passes when the main run of any of those markets passes."


def _bump(d: Dict[str, int], k: str, n: int = 1) -> None:
    if n:
        d[k] = d.get(k, 0) + n


def main_runs(runs: Sequence[Dict], declared: Optional[Sequence[str]]) -> Tuple[List[Dict], Dict[str, int]]:
    """The main run of each market of one strategy (``mainrun.main_runs``), and why each other run was
    left out ({reason: count})."""
    mains = mainrun.main_runs(runs, declared)
    chosen = {mainrun.market_of(m["run"]): m["run"] for m in mains}
    left: Dict[str, int] = {}
    for r in runs:
        main = chosen.get(mainrun.market_of(r))
        if not mainrun.costs_charged(r):
            _bump(left, "no costs charged")
        elif not isinstance(r.get("metrics"), dict) or "trades" not in r["metrics"]:
            _bump(left, "no results recorded")
        elif main is None:
            _bump(left, "a market the strategy does not declare")
        elif r is not main:
            harsher = (mainrun.cost_kind(main) == "venue" and mainrun.cost_kind(r) != "venue"
                       or mainrun.per_side_bps(r) > mainrun.per_side_bps(main) + 1e-9)
            _bump(left, "a harsher cost check on the same market" if harsher
                  else "a shorter or older run on the same market")
    return mains, left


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
        shown = passing[0] if passing else max(mains, key=lambda m: (mainrun.window(m["run"]), m["run"].get("n") or 0))
        latest = max((r for r in rs if mainrun.costs_charged(r) and isinstance(r.get("metrics"), dict)),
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


def _group(rows: List[Dict], key: str, p0: float, lessons_by: Dict[str, List[str]],
           compared: int = 1, may_stand_out: bool = True) -> List[Dict]:
    out: Dict[str, Dict] = {}
    for r in rows:
        g = out.setdefault(r[key], {"group": r[key], "tried": 0, "passed": 0, "near_misses": 0,
                                    "missed": {}, "strategies": [], "lessons": []})
        g["tried"] += 1
        g["strategies"].append(r["strategy"])
        g["lessons"].extend(i for i in lessons_by.get(r["strategy"], []) if i not in g["lessons"])
        if r["passed"]:
            g["passed"] += 1
        else:
            if len(r["missed"]) == 1:
                g["near_misses"] += 1
            for m in r["missed"]:
                g["missed"][m] = g["missed"].get(m, 0) + 1
    res = []
    for g in out.values():
        sh = shrunk(g["passed"], g["tried"], p0, compared)
        top = max(g["missed"].items(), key=lambda kv: (kv[1], kv[0]))[0] if g["missed"] else None
        stands = None
        if may_stand_out:
            stands = "above" if sh["wide_low"] > p0 else "below" if sh["wide_high"] < p0 else None
        res.append({**g, "pass_share": sh["share"], "range": {"low": sh["low"], "high": sh["high"]},
                    "missed_most": top, "stands_out": stands})
    return sorted(res, key=lambda g: (-g["tried"], g["group"]))


# ---------------------------------------------------------------- after the backtest

def _after(rows: List[Dict], deployments: List[Dict], journal_rows: List[Dict], cfg: Dict,
           paper_reader: Optional[Callable]) -> Dict:
    need = int((cfg.get("promotion") or {}).get("paper_trades_min") or 20)
    passed = [r for r in rows if r["passed"]]
    on_paper, paper_read, live = [], [], []
    for r in passed:
        papers = [d for d in deployments if d.get("strategy") == r["strategy"] and d.get("mode") == "paper"]
        if papers:
            on_paper.append(r["strategy"])
            if paper_reader is not None:
                for d in papers:
                    try:
                        t = paper_reader(r["strategy"], d.get("symbol"))
                    except Exception:  # noqa: BLE001 - a track that cannot be read is skipped, and counted
                        t = None
                    if t:
                        paper_read.append({"strategy": r["strategy"], "symbol": d.get("symbol"),
                                           "trades": t.get("trades"), "return_pct": t.get("return_pct")})
        rr = floor_odds.live_r_multiples(journal_rows, {r["strategy"]})
        if rr:
            live.append({"strategy": r["strategy"], "trades": len(rr), "total_r": round(sum(rr), 2),
                         "average_r": round(sum(rr) / len(rr), 3)})
    enough_paper = [p for p in paper_read if (p.get("trades") or 0) >= need]
    enough_live = [x for x in live if x["trades"] >= need]
    bits = [f"{len(passed)} passed; {len(on_paper)} of them went to paper"]
    if paper_reader is None:
        bits.append("paper results not read (add --paper)")
    elif enough_paper:
        up = sum(1 for p in enough_paper if (p.get("return_pct") or 0) > 0)
        bits.append(f"{up} of {len(enough_paper)} with {need}+ paper trades made money")
    else:
        bits.append(f"none has {need} paper trades yet, too few to judge")
    if enough_live:
        up = sum(1 for x in enough_live if x["total_r"] > 0)
        bits.append(f"{up} of {len(enough_live)} with {need}+ live trades are ahead")
    else:
        bits.append(f"{len(live)} traded live, none with {need} trades yet, too few to judge")
    return {"passed": len(passed), "on_paper": on_paper, "paper": paper_read, "live": live,
            "enough_at": need, "says": "; ".join(bits) + "."}


# ---------------------------------------------------------------- the report

def report(runs: Optional[Sequence[Dict]] = None, cfg: Optional[Dict] = None,
           fronts: Optional[Dict[str, Optional[Dict]]] = None, deployments: Optional[List[Dict]] = None,
           journal_rows: Optional[List[Dict]] = None, lesson_items: Optional[List[Dict]] = None,
           paper_reader: Optional[Callable] = None) -> Dict:
    """Which kinds of ideas pass. Every input may be given (tests, the page); left out, it is read
    from the files in the app home. Reads only."""
    cfg = cfg if cfg is not None else state.load_config()
    rules = cfg.get("rules") or {}
    runs = list(runs) if runs is not None else state.read_runs()
    names = sorted({r.get("strategy") for r in runs if r.get("strategy")})
    if fronts is None:
        fronts = {n: front_matter(n) for n in names}
    chosen, left = pick(runs, fronts, rules)
    if deployments is None:
        from . import deployments as dep
        deployments = dep.load()
    if journal_rows is None:
        from . import trader
        journal_rows = trader.journal(10 ** 7)
    if lesson_items is None:
        from . import lessons
        lesson_items = lessons.load().get("lessons") or []
    lessons_by: Dict[str, List[str]] = {}
    for it in lesson_items:
        if it.get("strategy") and it.get("id"):
            lessons_by.setdefault(it["strategy"], []).append(it["id"])

    rows = []
    for name, ch in sorted(chosen.items()):
        lab = label(fronts.get(name))
        run = ch["shown"]["run"]
        n_pass = sum(1 for m in ch["markets"] if m["passed"])
        rows.append({"strategy": name, "run": run.get("n"), "family": lab["family"], "labelled_from": lab["from"],
                     "how": lab["how"], "asset_class": asset_class(run), "timeframe": run.get("timeframe") or "?",
                     "passed": ch["passed"], "missed": [] if ch["passed"] else ch["shown"]["missed"],
                     "saved_verdict": run.get("verdict"), "markets_tried": len(ch["markets"]),
                     "markets_passed": n_pass, "latest_run_passed": ch["latest_passed"],
                     "why": ch["shown"]["why"] + (f"; passed on {n_pass} of {len(ch['markets'])} markets"
                                                  if len(ch["markets"]) > 1 else ""),
                     "markets": [{"market": m["market"], "run": m["run"].get("n"), "passed": m["passed"],
                                  "missed": m["missed"], "why": m["why"]} for m in ch["markets"]]})
    tried = len(rows)
    passed = sum(1 for r in rows if r["passed"])
    by_latest = sum(1 for r in rows if r["latest_run_passed"])
    p0 = passed / tried if tried else 0.0
    keys = ("family", "asset_class", "timeframe")
    compared = sum(len({r[k] for r in rows}) for k in keys)
    enough = passed >= ENOUGH_PASSES
    groups = {k: _group(rows, k, p0, lessons_by, compared, enough) for k in keys}
    standing = [f"{word(g['group'])} ({g['stands_out']})" for k in groups for g in groups[k] if g["stands_out"]]
    if not tried:
        conclusion = ("No strategy has a run with costs charged yet, so nothing can be said about which "
                      "kinds pass. Backtest one with costs first.")
    elif not enough:
        conclusion = (f"{passed} of {tried} strategies pass today's rules. Fewer than {ENOUGH_PASSES} passes is too "
                      f"few to tell the kinds apart, so no group is named as standing out.")
    elif not standing:
        conclusion = (f"{passed} of {tried} strategies pass today's rules. Allowing for the {compared} groups "
                      f"compared, no group's range leaves the overall {round(p0 * 100)}%, so the kinds cannot be "
                      f"told apart yet.")
    else:
        conclusion = (f"{passed} of {tried} strategies pass today's rules. Allowing for the {compared} groups "
                      f"compared, these leave the overall {round(p0 * 100)}%: {', '.join(standing)}.")
    left_n = sum(left["runs"].values())
    return {"ok": True, "tried": tried, "passed": passed, "overall_share": round(p0, 3),
            "rules": rules, "main_rule": MAIN_RULE,
            "compared_with_latest": {"passed_by_main_run": passed, "passed_by_latest_run": by_latest,
                                     "says": f"{passed} pass by the main run of each market; judging each "
                                             f"strategy by its latest costed run instead gives {by_latest}."},
            "how": ("Each strategy counted once, by the main run of each market it declares, judged by today's "
                    f"pass rules. Shares are pulled toward the overall share by {PRIOR_WEIGHT:g} made-up "
                    f"strategies; the range is the 10th to 90th percentile. A group stands out only with "
                    f"{ENOUGH_PASSES} or more passes in all, and only when a range widened for the {compared} "
                    f"groups compared leaves the overall share."),
            "left_out": {**left, "runs_total": left_n},
            "groups": groups, "strategies": rows,
            "labels": {"families": list(FAMILIES), "tag_map": TAG_FAMILY, "priority": list(PRIORITY),
                       "from_family_field": sum(1 for r in rows if r["labelled_from"] == "family"),
                       "from_tags": sum(1 for r in rows if r["labelled_from"] == "tags"),
                       "other": sum(1 for r in rows if r["family"] == "other")},
            "after": _after(rows, deployments, journal_rows, cfg, paper_reader),
            "lessons": "Lessons are linked by id in each group; read them with `opentradingagents lessons`.",
            "conclusion": conclusion, "luck": LUCK,
            "says": f"{conclusion} {left_n} runs left out ({', '.join(f'{v} {k}' for k, v in left['runs'].items()) or 'none'})."}


# ---------------------------------------------------------------- what to test next

def _draw(groups: List[Dict], names: Sequence[str], p0: float, rng: random.Random) -> Dict[str, float]:
    known = {g["group"]: g for g in groups}
    p0 = min(max(p0, 0.01), 0.99)
    out = {}
    for n in names:
        g = known.get(n) or {"passed": 0, "tried": 0}
        out[n] = rng.betavariate(g["passed"] + PRIOR_WEIGHT * p0, g["tried"] - g["passed"] + PRIOR_WEIGHT * (1 - p0))
    return out


TF_ORDER = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w")


def sensible_pairs(rows: Sequence[Dict]) -> Dict[Tuple[str, str], Dict]:
    """Asset class and timeframe pairs worth drawing from: each pair on record, and each timeframe
    next to one on record for that asset class. ``{(class, tf): {"tried", "passed"}}``."""
    out: Dict[Tuple[str, str], Dict] = {}
    for r in rows:
        if r["asset_class"] in ("unknown", "mixed") or r["timeframe"] not in TF_ORDER:
            continue
        g = out.setdefault((r["asset_class"], r["timeframe"]), {"tried": 0, "passed": 0})
        g["tried"] += 1
        g["passed"] += 1 if r["passed"] else 0
    for (cls, tf) in list(out):
        i = TF_ORDER.index(tf)
        for k in (i - 1, i + 1):
            if 0 <= k < len(TF_ORDER):
                out.setdefault((cls, TF_ORDER[k]), {"tried": 0, "passed": 0})
    return out


def suggest(rep: Dict, seed: Optional[int] = None, n: int = 1,
            exclude: Sequence[str] = ()) -> Dict:
    """``n`` kinds to test next: a family, then an asset class and timeframe pair that makes sense
    (``sensible_pairs``), never on record together with that family (no exact repeats), each drawn
    by Thompson sampling. ``exclude`` drops families. Starts nothing and changes no setting."""
    if seed is None:
        seed = random.SystemRandom().randrange(1, 10 ** 9)
    rng = random.Random(seed)
    if not rep.get("ok") or not rep.get("tried"):
        return {"ok": False, "seed": seed, "suggestions": [],
                "says": "Nothing on record with costs charged yet: backtest an idea with costs first."}
    p0 = min(max(rep["overall_share"], 0.01), 0.99)
    fam_groups = rep["groups"]["family"]
    families = [f for f in FAMILIES if f != "other" and f not in set(exclude)]
    pairs = sensible_pairs(rep["strategies"])
    cls_share = {g["group"]: g["pass_share"] for g in rep["groups"]["asset_class"]}
    tf_share = {g["group"]: g["pass_share"] for g in rep["groups"]["timeframe"]}
    seen = {(r["family"], r["asset_class"], r["timeframe"]) for r in rep["strategies"]}
    tried_by = {g["group"]: g["tried"] for g in fam_groups}
    out, used = [], set()
    for _ in range(max(1, n) * 20):
        if len(out) >= n or not pairs or not families:
            break
        explore = rng.random() < EXPLORE
        if explore:
            least = min(tried_by.get(f, 0) for f in families)
            fam = rng.choice([f for f in families if tried_by.get(f, 0) == least])
        else:
            fd = _draw(fam_groups, families, p0, rng)
            fam = max(fd, key=fd.get)
        draws = {}
        for pc, g in sorted(pairs.items()):
            # a pair's prior: its asset class's share times its timeframe's, over the overall share,
            # so an untried pair next to a class that passed starts nearer that class
            m = min(max(cls_share.get(pc[0], p0) * tf_share.get(pc[1], p0) / p0, 0.01), 0.99)
            draws[pc] = rng.betavariate(g["passed"] + PRIOR_WEIGHT * m, g["tried"] - g["passed"] + PRIOR_WEIGHT * (1 - m))
        free = [pc for pc in draws if (fam, pc[0], pc[1]) not in seen and (fam, pc[0], pc[1]) not in used]
        if not free:
            continue
        cls, tf = max(free, key=lambda pc: draws[pc])
        used.add((fam, cls, tf))
        g = next((x for x in fam_groups if x["group"] == fam), None)
        rec = (f"{word(fam)}: {g['passed']} of {g['tried']} passed, likely {round(g['range']['low'] * 100)}% to "
               f"{round(g['range']['high'] * 100)}%" if g else f"{word(fam)}: never tried")
        pg = pairs[(cls, tf)]
        prec = (f"{cls} {tf}: {pg['passed']} of {pg['tried']} passed" if pg["tried"] else
                f"{cls} {tf}: never tried, next to a timeframe on record for {cls}")
        why = ("the family was picked as the least-tried kind, so little-tried kinds keep a chance" if explore else
               "each drawn by chance from its likely range, which favours what passed and leaves room for "
               "little-tried ones")
        out.append({"family": fam, "asset_class": cls, "timeframe": tf, "explore": explore,
                    "record": rec, "pair_record": prec,
                    "reason": f"{word(fam)} on {cls} {tf}. {rec}; {prec}; {why}."})
    return {"ok": True, "seed": seed, "suggestions": out,
            "says": (out[0]["reason"] if out else "Every sensible family, asset class and timeframe is already "
                     "on record together; nothing new to suggest.")
                    + " It only suggests: it starts nothing and changes no setting. " + LUCK}
