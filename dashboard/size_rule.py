"""Trade size while losing: what happens to the risk per trade as an account loses.

One setting of the user, three choices:

* ``same`` (the default): the usual size whatever the account has lost. Nothing here runs, nothing
  is read and nothing is added to the order.
* ``smaller``: once a share of the total loss limit is used, your agent risks less per trade, and
  the usual size again when the loss is under that mark. Shipped as one step: from 50% of the
  limit used, 50% of the usual risk.
* ``bigger``: from the mark, more risk per trade. It reaches the loss limit faster in a bad run,
  so it needs an explicit confirm. It never passes a hard limit: the max risk per trade, the room
  left before the loss limit and the max open risk hold it, and the caps on position size still
  cut the order after it.

With the strategy weights on (``weights.py``) both apply, the weight first: 80% and then 50% of that.
Bigger never lifts a trade over what its weight allows: a strategy at 100% or less stays at its weight, and
only one the user let go above 100% can be raised by both.

"Used" for smaller is ``1 - room left / total loss limit``, where the room is the nearer of the
user's own limit and the venue's loss room, as ``risk.loss_room`` gives it to the entry check. A
venue that allows less than the user's own limit therefore counts as partly used from the start.
Bigger looks only at what was really lost, so a small venue room never raises a size.

What cannot be read never raises a size:

* a loss that cannot be read now: smaller uses its smallest size, bigger the usual one;
* no total loss limit: the usual size (the entry check refuses the trade anyway);
* a damaged ``size_rule.json``: smaller, as shipped, until the user sets it again on the page.

It is one step of ``size_steps.py``: new entries only, once per order. Exits, stops, targets and
open positions are never read or changed.

Who may change it: anything that risks the same or less at every loss level may be set from the
command line. Anything that risks more at any level is the user's own step on the dashboard page,
as for a hard limit (``state.limits_loosening_reason``).
"""
import json
import math
import time
from typing import Dict, List, Optional

from . import risk, state

FILE = "size_rule.json"
NAME = "Size while losing"
OFF = "same"
MODES = (OFF, "smaller", "bigger")
MAX_STEPS = 3
FROM_RANGE = (5.0, 95.0)          # when a step starts, as a % of the total loss limit used
SMALLER_RANGE = (10.0, 95.0)      # % of the usual risk while smaller
BIGGER_RANGE = (105.0, 200.0)     # % of the usual risk while bigger
DEFAULT_STEPS = {OFF: [],
                 "smaller": [{"from_pct": 50.0, "size_pct": 50.0}],
                 "bigger": [{"from_pct": 50.0, "size_pct": 150.0}]}
USER_SOURCE = "dashboard"
PAGE_ONLY = "choosing that is the user's own step: do it on the dashboard page (Connections, Your limits)"
WARNING = ("Bigger risks more per trade while the account is losing, so a bad run reaches your loss "
           "limit faster. Every hard limit still applies.")
#: The words for the ceiling a strategy weight of 100% or less puts on "bigger" (``Trader._size_while_losing``).
WEIGHT_HOLDS = "its strategy weight"
APPLIES = ("New entries only, for auto, ask and the practice run. Open positions, stops, targets and "
           "exits are never touched.")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _usd(x: float) -> str:
    return f"${x:,.2f}"


# ---------------------------------------------------------------- the rule

def validate(rule) -> Dict:
    """A clean rule from ``{"mode", "steps": [{"from_pct", "size_pct"}]}``; raises ValueError with a
    plain sentence that names the next step. ``steps`` left out: the shipped steps of the mode."""
    if not isinstance(rule, dict):
        raise ValueError('the size rule must be a mapping with a mode, e.g. {"mode": "smaller"}')
    mode = rule.get("mode")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)} (got {mode!r})")
    if mode == OFF:
        return {"mode": OFF, "steps": []}
    steps = rule.get("steps")
    if steps is None:
        steps = DEFAULT_STEPS[mode]
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"give 1 to {MAX_STEPS} steps, each a share of the loss limit used and a size, "
                         f"e.g. --step 50:50")
    lo, hi = SMALLER_RANGE if mode == "smaller" else BIGGER_RANGE
    out: List[Dict] = []
    for st in steps:
        if not isinstance(st, dict):
            raise ValueError('each step needs from_pct and size_pct, e.g. {"from_pct": 50, "size_pct": 50}')
        f, s = st.get("from_pct"), st.get("size_pct")
        if not (_num(f) and FROM_RANGE[0] <= f <= FROM_RANGE[1]):
            raise ValueError(f"from_pct (when the step starts, as a % of your total loss limit used) must be "
                             f"{FROM_RANGE[0]:g} to {FROM_RANGE[1]:g} (got {f!r})")
        if not (_num(s) and lo <= s <= hi):
            raise ValueError(f"size_pct for {mode} must be {lo:g} to {hi:g}, a % of the usual risk per trade "
                             f"(got {s!r})")
        out.append({"from_pct": float(f), "size_pct": float(s)})
    for a, b in zip(out, out[1:]):
        if b["from_pct"] <= a["from_pct"]:
            raise ValueError("each step must start later than the one before (from_pct going up)")
        if mode == "smaller" and b["size_pct"] > a["size_pct"]:
            raise ValueError("for smaller, a later step may not risk more than the one before")
        if mode == "bigger" and b["size_pct"] < a["size_pct"]:
            raise ValueError("for bigger, a later step may not risk less than the one before")
    return {"mode": mode, "steps": out}


def factor_at(rule: Dict, used_share: float) -> float:
    """The share of the usual risk at ``used_share`` (0..1) of the loss limit used."""
    f = 1.0
    for st in rule["steps"]:
        if used_share * 100 >= st["from_pct"] - 1e-9:
            f = st["size_pct"] / 100
    return f


def unreadable_factor(rule: Dict) -> float:
    """When a limit exists but the loss cannot be read now: the smallest size of a smaller rule,
    and never more than the usual size."""
    if rule["mode"] == "smaller":
        return min(st["size_pct"] for st in rule["steps"]) / 100
    return 1.0


def loosening_reason(old: Dict, new: Dict) -> Optional[str]:
    """None when ``new`` risks the same or less than ``old`` at every loss level, and when the loss
    cannot be read; else one plain sentence."""
    marks = {0.0, 1.0} | {st["from_pct"] / 100 for r in (old, new) for st in r["steps"]}
    for p in sorted(marks):
        a, b = factor_at(old, p), factor_at(new, p)
        if b <= a + 1e-9:
            continue
        if old["mode"] != new["mode"]:
            return f"moving from {old['mode']} to {new['mode']} lets your agent risk more per trade while losing"
        return (f"from {p * 100:g}% of the loss limit used, your agent would risk {b * 100:g}% of the usual size "
                f"instead of {a * 100:g}%")
    if unreadable_factor(new) > unreadable_factor(old) + 1e-9:
        return "when the loss cannot be read, your agent would risk more than now"
    return None


def describe(rule: Dict) -> str:
    """One plain sentence for the rule."""
    if rule["mode"] == OFF:
        return "Off: your agent risks the usual amount per trade whatever the account has lost."
    parts = [f"from {st['from_pct']:g}% of your total loss limit used, {st['size_pct']:g}% of the usual risk per trade"
             for st in rule["steps"]]
    return (f"{rule['mode'].capitalize()}: {'; '.join(parts)}. The usual size again when the loss is under the "
            f"first mark.")


# ---------------------------------------------------------------- storage

def load() -> Dict:
    """The rule in force: ``{"rule", "is_default", "set_by", "set_at", "problem"}``. Never raises.
    No file: off. A file that is there but cannot be read: somebody chose something, so it is
    smaller, as shipped, and ``problem`` says so."""
    p = state.home() / FILE
    base = {"rule": validate({"mode": OFF}), "is_default": True, "set_by": None, "set_at": None, "problem": None}
    try:
        text = p.read_text()
    except FileNotFoundError:
        return base
    except (OSError, UnicodeDecodeError):
        text = ""
    try:
        raw = json.loads(text)
        rule = validate(raw)
    except ValueError:
        return {**base, "rule": validate({"mode": "smaller"}), "is_default": False,
                "problem": f"{FILE} cannot be read, so your agent uses smaller (from 50% of the loss limit used, "
                           f"half the usual risk) until you set it again on the dashboard page (Connections, Your limits)"}
    return {"rule": rule, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def status(loaded: Optional[Dict] = None) -> Dict:
    """What the command line, the limits output and the page show."""
    ld = loaded or load()
    rule = ld["rule"]
    return {"mode": rule["mode"], "on": rule["mode"] != OFF, "steps": rule["steps"], "is_default": ld["is_default"],
            "chosen_by_you": ld.get("set_by") == USER_SOURCE, "set_by": ld.get("set_by"), "set_at": ld.get("set_at"),
            "problem": ld.get("problem"), "says": ld.get("problem") or describe(rule),
            "warning": WARNING if rule["mode"] == "bigger" else None, "applies_to": APPLIES,
            "choices": {"modes": list(MODES), "max_steps": MAX_STEPS, "from_pct": list(FROM_RANGE),
                        "size_pct_smaller": list(SMALLER_RANGE), "size_pct_bigger": list(BIGGER_RANGE),
                        "defaults": DEFAULT_STEPS}}


def needs_page(new: Dict, loaded: Optional[Dict] = None) -> Optional[str]:
    """Why ``new`` (a clean rule) is the user's own step on the page, or None when anyone may set it."""
    old = loaded or load()
    if old["problem"]:
        return f"the size rule in force cannot be read, so a stricter one cannot be told from a looser one; {PAGE_ONLY}"
    why = loosening_reason(old["rule"], new)
    return f"{why}; {PAGE_ONLY}" if why else None


def set_rule(new_rule: Dict, source: str, page: bool = False, confirm_bigger: bool = False,
             tags: Optional[Dict] = None) -> Dict:
    """Write the rule. ``page``: the user on the dashboard page, the only one who may loosen it.
    Bigger needs ``confirm_bigger`` as well. Raises ValueError and writes nothing on a refusal. Read,
    judged and written as one step, so of two changes at once none is judged by an older rule. An
    entry never waits for it: ``load`` takes no lock. Journalled as ``size_rule_set``."""
    rule = validate(new_rule)
    from . import trader   # late: trader imports this module
    with state.exclusive(FILE):
        old = load()
        why = needs_page(rule, old)
        if why and not page:
            raise ValueError(why)
        if why and rule["mode"] == "bigger" and not confirm_bigger:   # a smaller "bigger" needs none
            raise ValueError(f"bigger needs an explicit confirm (confirm_bigger). {WARNING}")
        state.write_json(FILE, {**rule, "set_by": source, "set_at": int(time.time())})
        trader._journal("size_rule_set", old=old["rule"], new=rule, says=describe(rule),
                        **{**(tags or {}), "source": source})
    return status()


# ---------------------------------------------------------------- measuring and applying

def measure(lim: Dict, ctx: Dict) -> Dict:
    """How much of the total loss limit one connection has used. ``lim`` holds the limit in force
    for it (``risk.with_account_floor``); ``ctx`` its ``account_loss`` and ``venue_loss_room``."""
    floor = lim.get("max_total_loss_usd")
    if not _num(floor) or abs(floor) <= 0:
        return {"known": False, "no_limit": True, "why": "no total loss limit is set"}
    total, lost = abs(float(floor)), ctx.get("account_loss")
    if not _num(lost):
        # a fixed sentence only: the venue's own error text can echo a key
        return {"known": False, "no_limit": False, "why": "the loss on this account cannot be read right now"}
    room = risk.loss_room({"account_loss": lost, "venue_loss_room": ctx.get("venue_loss_room")
                           if _num(ctx.get("venue_loss_room")) else None}, {"max_total_loss_usd": total}, None)
    share = lambda x: max(0.0, min(1.0, x))  # noqa: E731
    used = share(1 - room["room_usd"] / total)
    return {"known": True, "no_limit": False, "used_share": used, "lost_share": share(lost / total),
            "binds": room["room_binds"]}


def _factor(rule: Dict, m: Dict) -> Dict:
    """``{"factor", "used_pct", "why"}`` for a measure ``m``."""
    if m.get("no_limit"):
        return {"factor": 1.0, "used_pct": None, "why": f"{m['why']}, so there is nothing to measure against"}
    if not m["known"]:
        f = unreadable_factor(rule)
        return {"factor": f, "used_pct": None,
                "why": f"{m['why']}, so " + (f"the smallest size of your rule ({f * 100:g}%) is used" if f < 1 else
                                             "the usual size is used, never the bigger one")}
    share = m["lost_share"] if rule["mode"] == "bigger" else m["used_share"]
    pct = round(share * 100, 1)
    return {"factor": factor_at(rule, share), "used_pct": pct,
            "why": f"{pct:g}% of your total loss limit is used"}


def apply(rule: Dict, risk_usd: float, m: Dict, caps: Optional[Dict[str, float]] = None) -> Optional[Dict]:
    """The step's record for one new entry (``size_steps.run``), or None when it is below the first
    mark. ``risk_usd`` is the risk without this rule; ``caps`` are the hard ceilings a bigger size
    may not pass, ``{words: usd}``."""
    got = _factor(rule, m)
    f, why = got["factor"], got["why"]
    if f == 1.0 and m["known"]:
        return None
    out, held = risk_usd * f, None
    if f > 1:
        for words, cap in (caps or {}).items():
            if cap < out:
                out, held = max(cap, risk_usd), words
    changed = abs(out - risk_usd) > 1e-9
    says = f"{NAME} ({rule['mode']}): {why}. "
    if changed:
        says += f"This trade risks at most {_usd(out)} instead of {_usd(risk_usd)}" + (f", held at {held}." if held else ".")
    else:
        says += (f"This trade stays at {_usd(risk_usd)}: {held} leaves no room for more." if held else
                 f"This trade risks the usual {_usd(risk_usd)}.")
    return {"name": NAME, "mode": rule["mode"], "size_pct": round(f * 100, 1), "used_pct": got["used_pct"],
            "from_usd": round(risk_usd, 2), "risk_usd": out, "changed": changed, "held_by": held, "says": says}


def now_for(floors: Dict, loaded: Optional[Dict] = None) -> Dict:
    """Where the rule stands on each connection, from ``Trader.floors()`` (already read, so this
    asks no venue): the share used and the size of a new entry, both in percent. Empty while it is off."""
    rule = (loaded or load())["rule"]
    if rule["mode"] == OFF:
        return {}
    weighed = False
    if rule["mode"] == "bigger":
        from . import weights
        ld = weights.load()
        weighed = bool(ld["problem"] or ld["setting"]["on"])
    out = {}
    for name, f in (floors or {}).items():
        got = _factor(rule, measure(f, f))
        size = round(got["factor"] * 100, 1)
        why = got["why"][0].upper() + got["why"][1:]
        out[name] = {"used_pct": got["used_pct"], "size_pct": size,
                     "says": f"{why}. A new trade risks {size:g}% of the usual amount."}
        if weighed and size > 100:   # as Trader._size_while_losing holds it
            out[name]["held_by_weight"] = True
            out[name]["says"] += " Strategy weights are on, so a strategy at 100% or less stays at its weight."
    return out
