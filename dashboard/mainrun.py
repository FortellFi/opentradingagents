"""Which saved backtest is the main one for a market, by one stated rule (``MAIN_RULE``).

People run a main backtest and then checks around it (a harsher cost run, a short confirmation,
another market), so the latest run is often not the main one.
"""
import re
from typing import Dict, List, Optional, Sequence, Tuple

MAIN_RULE = ("Per market (its markets and timeframe), the main run is: costs recorded as the venue's or "
             "measured first, then the lowest cost per side among the rest (typed in, or with no source on "
             "record; a harsher check charges more by design), then the longest window, then the latest. "
             "Only markets the strategy declares count when any run is on one.")
#: Typed-in costs and runs that do not say where theirs came from rank together, and the lowest cost
#: then decides: an old harsher check that recorded no source must never beat the run at usual costs.
_KIND_RANK = {"venue": 0, "unrecorded": 1, "typed": 1}
_KIND_WORDS = {"venue": "the venue's or measured costs", "typed": "the lowest costs on record for it, typed in",
               "unrecorded": "the lowest costs on record for it"}


def costs_charged(run: Dict) -> bool:
    c = run.get("costs") or {}
    return (c.get("fee_bps") or 0) > 0 or (c.get("slippage_bps") or 0) > 0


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


def _label(m: Tuple[Tuple[str, ...], str]) -> str:
    # a market as it is really written: anything else may be a sentence, and this text is read by an agent
    syms, tf = [x if re.match(r"^[A-Z0-9^][A-Z0-9.:/_=^-]{0,31}$", x) else "another market" for x in m[0]], m[1]
    head = ", ".join(syms[:3]) + (f" +{len(syms) - 3}" if len(syms) > 3 else "")
    return f"{head} {tf}"


def main_runs(runs: Sequence[Dict], declared: Optional[Sequence[str]]) -> List[Dict]:
    """The main run of each market of one strategy, by ``MAIN_RULE``: ``{"market", "run", "why"}``."""
    ok = [r for r in runs if costs_charged(r) and isinstance(r.get("metrics"), dict) and "trades" in r["metrics"]]
    want = {str(x).upper() for x in declared or [] if x}
    ok = [r for r in ok if want & set(market_of(r)[0])] or ok
    by: Dict[Tuple, List[Dict]] = {}
    for r in ok:
        by.setdefault(market_of(r), []).append(r)
    out = []
    for m, rs in by.items():
        # at equal costs a side, a run that also charged stops at the US open (sessions.py) is the truer one
        main = min(rs, key=lambda r: (_KIND_RANK[cost_kind(r)], per_side_bps(r),
                                      not ((r.get("costs") or {}).get("open_stop") or {}).get("extra_r"),
                                      -window(r), -(r.get("n") or 0)))
        days = window(main) / 86_400_000 if window(main) >= 1 else None
        out.append({"market": _label(m), "run": main,
                    "why": (f"main run on {_label(m)}: {_KIND_WORDS[cost_kind(main)]} ({per_side_bps(main):g} bps a side)"
                            + (f", {days:.0f} days" if days else "")
                            + (f", the main one of {len(rs)} runs on this market" if len(rs) > 1 else ""))})
    return out
