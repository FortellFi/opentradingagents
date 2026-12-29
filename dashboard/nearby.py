"""Do nearby settings work too? A report-only robustness check for a backtest.

A strategy that only makes money at its one exact set of parameters was probably fitted to
the past: the market does not know the number you picked, so a real edge survives small
changes to it. This module takes the run's own parameters, nudges each numeric one a little
(minus 20%, minus 10%, plus 10%, plus 20%), re-runs the same backtest with only that one
parameter changed, and reports how many of those neighbours still hold up.

It is NOT an optimiser. It never names, ranks or suggests a "best" setting, and it never
changes the pass or fail verdict: it sits beside the result and gives it context, exactly
like the checks in ``edge.py``. It uses the same past data as the main run, so a steady
result here is reassurance, not proof.

A result is only ``steady`` when BOTH 80% or more of the steps that moved the result held up
AND no single setting failed half or more of its own moving steps: an average over many
settings can hide a cliff where changing one setting a little breaks the strategy, so a
single setting that falls apart makes the whole thing ``mixed`` and is named plainly. A step
whose numbers come back exactly equal to the base run changed nothing, so it is marked "no
effect" and left out of the held/ran counts entirely rather than padding the score.

Pure standard library (``math`` only), no file, network or state access. The caller supplies
``run_fn``, which re-runs the backtest for a set of parameters and returns its metrics dict,
and ``rules``, the user's own pass rules (so the count of neighbours that also clear them is
measured with the very same ``backtest.verdict`` the main run was judged by).
"""
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

#: The percentage nudges applied to each numeric parameter, one at a time.
STEPS = (-20, -10, 10, 20)

#: Default ceiling on how many neighbour backtests one check may run, so a strategy with many
#: parameters can never spin for minutes. The caller may lower it.
MAX_RUNS = 60

#: Significant figures a varied float keeps, so a nudge reads as a clean number not float noise.
_FLOAT_SIG = 6


def _sig(x: float, figs: int = _FLOAT_SIG) -> float:
    """Round a float to ``figs`` significant figures, so a nudged value reads cleanly."""
    if x == 0 or not math.isfinite(x):
        return x
    d = figs - int(math.floor(math.log10(abs(x)))) - 1
    return round(x, d)


def _int_neighbours(value: int, steps: Sequence[int] = STEPS) -> List[Tuple[int, int]]:
    """The integer nudges of ``value``: round ``value * (1 + step)`` for each nominal step,
    enforce only a minimum move of one (never below magnitude 1 when the original is 1 or
    more), and let two steps that round to the same number merge. So 2 gives 1 and 3, 5 gives
    4 and 6, 10 gives 8, 9, 11 and 12. The sign is kept. Duplicates and the original are merged
    by the caller, which keeps the smallest nominal step for each value."""
    sign = 1 if value >= 0 else -1
    mag = abs(value)
    out: List[Tuple[int, int]] = []
    for pct in steps:
        r = int(round(mag * (1 + pct / 100.0)))
        if r == mag:                              # a small value must still move by at least one
            r = mag + (1 if pct > 0 else -1)
        if mag >= 1:                              # a count or a length never drops below 1
            r = max(r, 1)
        out.append((pct, sign * r))
    return out


def _float_neighbours(value: float, steps: Sequence[int] = STEPS) -> List[Tuple[int, float]]:
    """The four float nudges of ``value``, each kept to a sensible precision. The sign is kept
    because the multiplier is positive."""
    return [(pct, _sig(value * (1 + pct / 100.0))) for pct in steps]


def _change_pct(original, new) -> Optional[int]:
    """The REAL change from ``original`` to ``new`` as a whole percent, so the page and the saved
    rows show what actually changed (an integer rounded to the nearest 1 can differ a lot from
    its nominal step). None when there is no scale to divide by."""
    if not original:
        return None
    return int(round((new - original) / abs(original) * 100))


def neighbours(params: Dict, steps: Sequence[int] = STEPS) -> Tuple[List[Dict], List[Dict]]:
    """Split ``params`` into the neighbours to try and the numeric ones that cannot be varied.

    Returns ``(to_try, not_checked)``. ``to_try`` is a list of
    ``{"param", "pct", "change_pct", "value"}``, one per distinct nearby value (the original and
    duplicates merged). ``pct`` is the nominal step, kept only so the run cap can drop the 20%
    steps first; ``change_pct`` is the REAL whole-percent change the page and the saved rows
    show. ``not_checked`` is a list of ``{"param", "reason"}`` for a numeric parameter with no
    scale to nudge (a value of 0) or one that is not a finite number. Non-numeric parameters
    (bool, string, None, list) are skipped silently: there is no "10% more" of a flag or a name.

    The caller's dict is never mutated and never aliased: each neighbour carries only its own
    name, step and value, and the full parameter set is rebuilt in :func:`check`."""
    to_try: List[Dict] = []
    not_checked: List[Dict] = []
    for name, value in params.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue                              # a flag or a name has no nearby value
        if not math.isfinite(value):
            not_checked.append({"param": name, "reason": "it is not a finite number"})
            continue
        if value == 0:
            not_checked.append({"param": name,
                                "reason": "a value of 0 has no scale to vary by a percentage"})
            continue
        nudged = (_int_neighbours(value, steps) if isinstance(value, int)
                  else _float_neighbours(value, steps))
        # Merge by value, keeping the smallest nominal step so a value also reachable by a 10%
        # step survives when the 20% steps are dropped under the run cap.
        by_value: Dict = {}
        for pct, nv in nudged:
            if nv == value:                       # drop anything equal to the original
                continue
            if nv not in by_value or abs(pct) < abs(by_value[nv]):
                by_value[nv] = pct
        for nv in sorted(by_value):
            to_try.append({"param": name, "pct": by_value[nv],
                           "change_pct": _change_pct(value, nv), "value": nv})
    return to_try, not_checked


def _numeric_param_count(params: Dict) -> int:
    """How many parameters are a real number we could in principle vary (0 and non-finite
    included; bool, string, None and list excluded)."""
    return sum(1 for v in params.values()
               if not isinstance(v, bool) and isinstance(v, (int, float)))


def _held(metrics: Dict, base_sharpe: float) -> bool:
    """A neighbour holds up when it still makes money AND keeps at least half the base run's
    steadiness. ``base_sharpe`` is already known to be above 0 by the time this is called."""
    ret = metrics.get("return_pct")
    sharpe = metrics.get("sharpe")
    return (isinstance(ret, (int, float)) and ret > 0
            and isinstance(sharpe, (int, float)) and sharpe >= base_sharpe / 2.0)


#: The metrics a step must match, exactly, for a nudge to count as having had no effect.
_SAME_KEYS = ("return_pct", "max_drawdown_pct", "sharpe", "profit_factor", "trades")


def _same(metrics: Dict, base_metrics: Dict) -> bool:
    """True when a step's numbers are exactly the base run's: the nudge changed nothing, so the
    setting does not touch the result at this point. Compared as reported, with no tolerance."""
    return all(metrics.get(k) == base_metrics.get(k) for k in _SAME_KEYS)


def _label(held: int, ran: int) -> Optional[str]:
    """steady / mixed / fragile from the share of neighbours that held up, or None when none
    ran."""
    if ran <= 0:
        return None
    share = held / ran
    if share >= 0.80:
        return "steady"
    if share >= 0.50:
        return "mixed"
    return "fragile"


_LABEL_WORDS = {
    "steady": "so the result does not hang on one exact setting",
    "mixed": "so the result leans somewhat on the exact settings",
    "fragile": "so the result hangs on its exact settings and may be fitted to the past",
}


def check(params: Dict, base_metrics: Dict, run_fn: Callable[[Dict], Dict], rules: Dict,
          max_runs: int = MAX_RUNS, steps: Sequence[int] = STEPS) -> Dict:
    """Vary each numeric parameter a little and report how many neighbours still hold up.

    ``params`` are the run's effective parameters, ``base_metrics`` the run's own metrics
    (``return_pct``, ``sharpe``, ``profit_factor``, ``trades``, ``max_drawdown_pct``),
    ``run_fn(new_params) -> metrics`` re-runs the same backtest with one parameter changed, and
    ``rules`` are the user's pass rules (reused through ``backtest.verdict``). Report-only: it
    decides no pass or fail and it never ranks the neighbours.

    A neighbour that raises becomes a row marked "could not run" with a short reason; it is not
    counted and it never aborts the check. When there are more neighbours than ``max_runs`` the
    20% steps are dropped first (and said so); if still too many, whole parameters are left
    unchecked (and named). Nothing is ever truncated silently.

    ``steps`` are the nudges to try (default ``STEPS``); the sceptic check passes ``(-20, 20)``.
    """
    base_ret = base_metrics.get("return_pct")
    base_sharpe = base_metrics.get("sharpe")
    base_trades = base_metrics.get("trades") or 0
    base = {"return_pct": base_ret, "sharpe": base_sharpe, "trades": base_trades}

    # No edge to test: the strategy itself must make money and have steadiness above zero,
    # otherwise there is no result for a nearby setting to hold up or fail against.
    if not (isinstance(base_ret, (int, float)) and base_ret > 0
            and isinstance(base_sharpe, (int, float)) and base_sharpe > 0):
        return {
            "has_edge": False,
            "label": None,
            "base": base,
            "rows": [],
            "not_checked": [],
            "notes": [],
            "says": "The strategy itself does not make money with steadiness above zero, so "
                    "there is no edge for nearby settings to test.",
        }

    # Whether the base run itself clears the user's pass rules, by the same verdict the run was
    # judged by. The "also clear your pass rules" count is only meaningful, and only shown, when
    # the base passed; when it failed, that count would read as a hint to pick another setting.
    from . import backtest
    try:
        base_passes = backtest.verdict(base_metrics, rules).get("verdict") == "pass"
    except Exception:  # noqa: BLE001 - never let the pass check abort the robustness check
        base_passes = False

    numeric = _numeric_param_count(params)
    to_try, not_checked = neighbours(params, steps)
    notes: List[str] = []

    if numeric == 0:
        return {
            "has_edge": True,
            "label": None,
            "base": base,
            "base_passes": base_passes,
            "rows": [],
            "not_checked": not_checked,
            "notes": [],
            "says": "This strategy has no numeric settings to vary, so there is nothing to "
                    "test nearby.",
        }

    # Budget. Drop the 20% steps first; if that is still too many, leave whole parameters out
    # (so a parameter is never half-checked) and name them. Keep the parameter file's order.
    if len(to_try) > max_runs and any(abs(n["pct"]) != 20 for n in to_try):
        to_try = [n for n in to_try if abs(n["pct"]) != 20]
        notes.append("Too many settings to try within the run budget, so the 20% steps were "
                     "dropped and only the 10% steps were checked.")
    if len(to_try) > max_runs:
        kept: List[Dict] = []
        by_param: Dict[str, List[Dict]] = {}
        order: List[str] = []
        for n in to_try:
            by_param.setdefault(n["param"], []).append(n)
            if n["param"] not in order:
                order.append(n["param"])
        capped: List[str] = []
        for p in order:
            group = by_param[p]
            if len(kept) + len(group) <= max_runs:
                kept.extend(group)
            else:
                capped.append(p)
        to_try = kept
        for p in capped:
            not_checked.append({"param": p,
                                "reason": "not checked: too many settings to stay within the "
                                          "run budget"})
        if capped:
            notes.append("Capped at the run budget, so these were not checked: "
                         + ", ".join(capped) + ".")

    # Run each neighbour. A raise is kept as a row, not counted, and never aborts the check.
    per_param: Dict[str, Dict] = {}
    for name in [n["param"] for n in to_try]:
        if name not in per_param:
            per_param[name] = {"param": name, "value": params[name], "cells": []}
    ran = held = could_not_run = held_pass = no_effect = 0
    for n in to_try:
        new_params = dict(params)
        new_params[n["param"]] = n["value"]
        cell = {"pct": n["pct"], "change_pct": n.get("change_pct"), "value": n["value"]}
        try:
            m = run_fn(new_params)
        except Exception as exc:  # noqa: BLE001 - a broken neighbour is data, not a crash
            cell["ran"] = False
            cell["reason"] = str(exc)[:160] or exc.__class__.__name__
            could_not_run += 1
            per_param[n["param"]]["cells"].append(cell)
            continue
        cell["ran"] = True
        cell["return_pct"] = m.get("return_pct")
        cell["max_drawdown_pct"] = m.get("max_drawdown_pct")
        cell["sharpe"] = m.get("sharpe")
        cell["profit_factor"] = m.get("profit_factor")
        cell["trades"] = m.get("trades")
        # A step that reproduced the base run exactly changed nothing: it is not evidence either
        # way, so it is marked and left out of held/ran (and the pass count) rather than padding.
        if _same(m, base_metrics):
            cell["same"] = True
            no_effect += 1
            per_param[n["param"]]["cells"].append(cell)
            continue
        cell["same"] = False
        ran += 1
        h = _held(m, base_sharpe)
        cell["held"] = h
        if h:
            held += 1
        # Reuse the user's own pass rules, via the same verdict the main run was judged by.
        try:
            if backtest.verdict(m, rules).get("verdict") == "pass":
                held_pass += 1
        except Exception:  # noqa: BLE001 - never let the pass-rule count abort the check
            pass
        per_param[n["param"]]["cells"].append(cell)

    rows = list(per_param.values())

    # Per setting, over only the steps that MOVED the result (ran and had an effect): how many
    # failed, and whether this setting is a cliff (half or more of its own moving steps failed).
    # Also the settings whose every moving step did nothing, to say so in the words.
    def _moving(row):
        return [c for c in row["cells"] if c.get("ran") and not c.get("same")]
    breaking = sorted(row["param"] for row in rows
                      if _moving(row) and sum(1 for c in _moving(row) if not c.get("held")) * 2
                      >= len(_moving(row)))
    no_diff = sorted(row["param"] for row in rows
                     if not _moving(row) and any(c.get("same") for c in row["cells"]))

    # Label from the overall share, then the cliff rule: a would-be-steady result with any
    # setting that broke is downgraded to mixed and those settings are named in the words.
    share_label = _label(held, ran)
    name_breaking = share_label == "steady" and bool(breaking)
    label = "mixed" if name_breaking else share_label
    # No moving steps ran at all: no label. Say the settings made no difference, or (if none
    # even ran) fall through to the empty-run wording in _says.
    if ran == 0 and no_effect > 0:
        label = None

    # The weakest settings, named only where that adds something the sentence has not already
    # said (so not when the breaking settings are already named). Ties are all named, up to 3.
    weakest: List[str] = []
    if ran > held and not name_breaking:
        shares = {}
        for row in rows:
            mv = _moving(row)
            if mv:
                shares[row["param"]] = sum(1 for c in mv if c.get("held")) / len(mv)
        if shares:
            worst = min(shares.values())
            weakest = sorted(p for p, sh in shares.items() if sh == worst)[:3]

    says = _says(label, share_label, held, ran, could_not_run, no_effect, breaking,
                 name_breaking, weakest, no_diff, base_trades, not_checked, notes)

    return {
        "has_edge": True,
        "label": label,
        "base": base,
        "base_passes": base_passes,
        # held_pass is only meaningful when the base itself passed; left None otherwise so the
        # page and the words never read it as a nudge toward some other setting.
        "counts": {"held": held, "ran": ran, "could_not_run": could_not_run,
                   "no_effect": no_effect, "held_pass": held_pass if base_passes else None},
        "weakest_param": weakest[0] if weakest else None,
        "weakest_params": weakest,
        "breaking_params": breaking,
        "no_effect_params": no_diff,
        "rows": rows,
        "not_checked": not_checked,
        "notes": notes,
        "says": says,
    }


def _join(names: List[str]) -> str:
    """Plain-English join: "a", "a and b", "a, b and c"."""
    names = list(names)
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " and " + names[-1]


def _says(label: Optional[str], share_label: Optional[str], held: int, ran: int,
          could_not_run: int, no_effect: int, breaking: List[str], name_breaking: bool,
          weakest: List[str], no_diff: List[str], base_trades: int, not_checked: List[Dict],
          notes: List[str]) -> str:
    """One or two plain sentences for a non-developer. Never names a best setting."""
    tail = "It uses the same past data as the backtest, so it is not proof."
    if ran == 0:
        if no_effect:
            return ("The settings tried made no difference to the result, so there is nothing "
                    f"to tell from nearby settings. {tail}")
        if could_not_run:
            return ("None of the nearby settings could be run, so this check has nothing to "
                    f"say. {tail}")
        return f"There were no nearby settings to try. {tail}"
    lead = f"{held} of {ran} nearby settings still make money at half the steadiness or better"
    if name_breaking:
        word = "that setting" if len(breaking) == 1 else "those settings"
        body = (f"{lead}, but small changes to {_join(breaking)} break it, so the result leans "
                f"on {word}.")
    else:
        body = f"{lead}, {_LABEL_WORDS.get(label, '')}."
    extra = ""
    if weakest:
        extra += f" Weakest: {_join(weakest)}."
    if no_diff:
        extra += f" {_join(no_diff)} made no difference."
    if base_trades < 20:
        extra += (f" The backtest made only {base_trades} trades, so read every one of these "
                  f"numbers with caution.")
    if could_not_run:
        extra += f" {could_not_run} could not run."
    return f"{body}{extra} {tail}"
