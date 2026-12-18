"""How many distinct variants of a strategy were tried before one passed.

Trying many parameter sets, code versions or markets and keeping the one that clears the
pass rules is multiple testing: the more you try, the more likely one passes by luck alone,
so a pass that was the best of many tries is weaker evidence than a pass on the first try.

This module reads the recorded run history (``state.read_runs``) and counts DISTINCT
variants, where a variant is a combination of:

* the strategy ``params``,
* the strategy code ``version``,
* the market (its ``symbols``) and ``timeframe``.

Two runs with the same combination are the same variant and are counted once, so re-running
an unchanged strategy does not inflate the count. Markets are kept apart: trying ten
parameter sets on BTC says nothing about a pass on ETH, so the per-market count is what the
warning on a passing run is built from.

This is report-only. Nothing here changes a verdict; it adds context next to one.
"""
import json
from typing import Dict, List, Optional

#: Warn on a passing run once at least this many distinct variants were tried on its market.
#: Below it, a pass is an ordinary result; at or above it, the pass was the best of enough
#: tries that luck is a real competing explanation and the page says so.
WARN_AT = 5

#: Illustrative per-try false-pass rate, used only to word the Bonferroni-style note. It is
#: not a measured number and does not enter any verdict: it turns "best of N tries" into a
#: figure a non-statistician can read ("after N tries, luck alone clears it about X% of the
#: time if each try were a 1-in-20 coin flip").
PER_TRY_LUCK = 0.05


def _symbols(run: dict) -> List[str]:
    syms = run.get("symbols")
    if not syms:
        one = run.get("symbol")
        syms = [one] if one else []
    return sorted(str(s) for s in syms if s)


def variant_key(run: dict) -> str:
    """A stable identity for a variant: params + code version + market + timeframe."""
    return json.dumps(
        {
            "params": run.get("params") or {},
            "version": run.get("version"),
            "symbols": _symbols(run),
            "timeframe": run.get("timeframe"),
        },
        sort_keys=True,
        default=str,
    )


def market_key(run: dict) -> str:
    """The market a run was on: its symbols and timeframe, apart from params and version."""
    return json.dumps(
        {"symbols": _symbols(run), "timeframe": run.get("timeframe")},
        sort_keys=True,
        default=str,
    )


def market_label(run: dict) -> str:
    syms = ", ".join(_symbols(run)) or "?"
    tf = run.get("timeframe")
    return f"{syms} {tf}" if tf else syms


def _passed(run: dict) -> bool:
    return run.get("verdict") == "pass"


def summary(runs: List[dict]) -> Dict:
    """Per-strategy counts: distinct variants tried and how many passed, overall and per
    market. ``runs`` are the recorded runs for ONE strategy."""
    tried = set()
    passed = set()
    markets: Dict[str, Dict] = {}
    for r in runs:
        vk = variant_key(r)
        tried.add(vk)
        mk = market_key(r)
        m = markets.setdefault(mk, {"label": market_label(r), "tried": set(), "passed": set()})
        m["tried"].add(vk)
        if _passed(r):
            passed.add(vk)
            m["passed"].add(vk)
    by_market = [
        {"market": m["label"], "tried": len(m["tried"]), "passed": len(m["passed"])}
        for m in markets.values()
    ]
    return {
        "runs": len(runs),
        "variants_tried": len(tried),
        "variants_passed": len(passed),
        "by_market": by_market,
    }


def bonferroni_pct(n: int) -> Optional[float]:
    """The chance at least one of ``n`` tries passes by luck, if each try were an independent
    1-in-20 coin flip. ``None`` for a single try, where there is nothing to adjust for."""
    if n <= 1:
        return None
    return round((1 - (1 - PER_TRY_LUCK) ** n) * 100, 1)


def for_run(runs: List[dict], run: dict) -> Dict:
    """Variant context for one run among its strategy's ``runs``.

    Always returns the counts (so every run can show "N variants tried on this market").
    ``warn`` and ``warning`` are set only on a PASSING run that was the best of at least
    ``WARN_AT`` distinct variants on its market, because that is the case where a pass is
    weaker evidence; a failing run needs no such caution.
    """
    mk = market_key(run)
    same = [r for r in runs if market_key(r) == mk]
    tried = {variant_key(r) for r in same}
    passed = {variant_key(r) for r in same if _passed(r)}
    whole = summary(runs)
    n = len(tried)
    out = {
        "market": market_label(run),
        "on_market_tried": n,
        "on_market_passed": len(passed),
        "variants_tried": whole["variants_tried"],
        "variants_passed": whole["variants_passed"],
        "warn": False,
        "warning": None,
        "note": None,
    }
    if _passed(run) and n >= WARN_AT:
        out["warn"] = True
        out["warning"] = (
            f"best of {n} variants tried on this market; a pass after many tries is "
            f"weaker evidence"
        )
        pct = bonferroni_pct(n)
        if pct is not None:
            out["note"] = (
                f"If each try were an independent 1-in-{int(round(1 / PER_TRY_LUCK))} chance "
                f"of passing by luck, then after {n} tries the chance at least one passes by "
                f"luck alone is about {pct}%. This is a rough illustration, not a measured "
                f"number, and it does not change the verdict."
            )
    return out
