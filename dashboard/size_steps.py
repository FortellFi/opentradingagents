"""The user's own settings that change how much one new entry risks, applied in one fixed order.

A setting is one step: a method of ``Trader`` named in ``Trader.SIZE_STEPS``. It is given the
risk in dollars that the step before it left, and hands on the risk the next one starts from; the
first one gets what the order would really risk, after the caps on its value. The order of that
tuple is the order they apply in.

The rules, the same for every step:

* It runs in ``Trader._size``, the one place a signal becomes an order: auto, ask and the approval
  card, a retry, and the practice run. Exits, stops, targets and open positions never come here.
* A step that changes nothing returns None. With every setting off the order is exactly the order
  made without this file, and nothing extra is read.
* After the last step the risk is held to ``max_risk_per_trade_usd`` again, and ``risk.check``
  then checks every hard limit as always. No step can lift one.
* A size that a step made smaller than the venue's minimum is refused, never rounded up.
"""
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

#: On the order: one record per step that had something to say, in the order they applied.
KEY = "size_steps"


def run(steps: Sequence[Callable], risk_usd: float, ceiling_usd: float) -> Tuple[List[Dict], float]:
    """Play ``steps`` on ``risk_usd``. Returns their records and the risk left at the end.

    A record is ``{"name", "risk_usd", "says", ...}``; ``risk_usd`` is what it hands on, not
    rounded. ``ceiling_usd`` is the most any trade may risk. Raises ValueError when a step gives
    something that is not an amount: nothing is placed on a size nobody can state."""
    records: List[Dict] = []
    left = float(risk_usd)
    for step in steps:
        rec = step(left)
        if rec is None:
            continue
        out = rec.get("risk_usd")
        if not isinstance(out, (int, float)) or isinstance(out, bool) or not math.isfinite(out) or out < 0:
            raise ValueError(f"{rec.get('name') or 'a size setting'} gave {out!r} as the risk of this trade, "
                             f"not an amount, so nothing is placed")
        records.append(rec)
        left = float(out)
    return records, min(left, max(0.0, float(ceiling_usd))) if records else left


def below_minimum(records: Sequence[Dict]) -> str:
    """Why an order that the usual size would place is refused after these steps."""
    names = " and ".join(str(r.get("name")) for r in records if r.get("changed")) or "your size settings"
    return (f"{names} made this trade smaller than the venue's minimum order, so it is refused; it is never "
            f"rounded up past the risk you chose")


def note(order: Dict) -> Optional[str]:
    """Why this order's size differs from the usual one, in plain words, first step first."""
    return " Then: ".join(r["says"] for r in order.get(KEY) or [] if r.get("says")) or None


def kept(order: Dict) -> Dict:
    """What a position, its journal line and the approval card keep of it: nothing when no step
    changed anything."""
    says = note(order)
    return {"size_note": says} if says else {}


def refusals(order: Dict) -> List[str]:
    """For ``risk.check``: the reason, when a step left less than the venue's minimum order."""
    return [r["below_minimum"] for r in order.get(KEY) or [] if r.get("below_minimum")]
