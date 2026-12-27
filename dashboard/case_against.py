"""The case against an idea, written down before it is tested.

An agent that is asked for a strategy finds reasons it will work. The case against is the other
half: the strongest reasons it will not, and the result that would prove it wrong, put into
strategy.md before the first backtest:

    ## The case against

    - Everyone can see this level, so the move may be over before the candle closes.
    - Costs: it trades 40 times a month for a small gain each time.

    **Wrong if:** it makes less than buying and holding, or most of the profit is one month.

    **Answer:** build

It is a note, never a rule. Nothing here changes a verdict or stops a run. A backtest reads
``Wrong if`` back beside the result, and says so when it was written or changed after the first
test, because a goal moved after seeing the numbers proves nothing.
"""
import re
from typing import Dict, List, Optional

ANSWERS = ("build", "cannot tell yet", "skip")

_HEAD = re.compile(r"^#{2,4}\s+(?:the\s+)?case against\b.*$", re.I | re.M)
_NEXT = re.compile(r"^#{1,4}\s", re.M)
_FIELD = re.compile(r"^\*{0,2}(wrong if|answer)\s*:?\*{0,2}\s*:?\s*(.*)$", re.I)
_BULLET = re.compile(r"^\s{0,3}(?:[-*]|\d+[.)])\s+(.*)$")


def read(text: str) -> Optional[Dict]:
    """``{"points": [...], "wrong_if": str or None, "answer": str or None}`` from a strategy.md,
    or None when it has no such section or the section says nothing."""
    m = _HEAD.search(text or "")
    if not m:
        return None
    body = text[m.end():]
    nxt = _NEXT.search(body)
    points: List[str] = []
    fields: Dict[str, str] = {}
    into = None   # what a wrapped line belongs to: "point", a field name, or nothing
    for line in (body[:nxt.start()] if nxt else body).splitlines():
        s = line.strip()
        f, b = _FIELD.match(s), _BULLET.match(line)
        if not s:
            into = None
        elif f:
            into = f.group(1).lower()
            fields[into] = f.group(2).strip()
        elif b:
            into = "point"
            points.append(b.group(1).strip())
        elif into == "point":
            points[-1] += " " + s
        elif into:
            fields[into] = (fields[into] + " " + s).strip()
    answer = fields.get("answer", "").strip(" .*").lower().replace("can't", "cannot").replace("can not", "cannot")
    # "..." is the empty template, not an answer
    points = [p for p in points if p.strip(" .")]
    wrong_if = fields.get("wrong if", "").strip()
    out = {"points": points, "wrong_if": wrong_if if wrong_if.strip(" .") else None,
           "answer": answer if answer in ANSWERS else None}
    return out if points or out["wrong_if"] else None


def _same(a: Optional[str], b: Optional[str]) -> bool:
    return " ".join((a or "").lower().split()) == " ".join((b or "").lower().split())


def timing(case: Optional[Dict], runs: List[Dict]) -> Optional[str]:
    """When ``Wrong if`` was written, against the saved runs (oldest first): "before" the first
    test, "after" it, or "changed" since. None without a ``Wrong if``."""
    if not (case or {}).get("wrong_if"):
        return None
    if not runs:
        return "before"
    first = runs[0].get("wrong_if")
    if not first:
        return "after"
    return "before" if _same(first, case["wrong_if"]) else "changed"


def says(case: Optional[Dict], when: Optional[str]) -> Optional[str]:
    """The sentence a backtest prints beside its result, or None without a ``Wrong if``."""
    if not when:
        return None
    lead = {"before": "Before the first test you wrote that this idea is wrong if:",
            "after": "Written after the first test, so it proves less. This idea is wrong if:",
            "changed": "Changed after the first test, so it proves less. This idea is wrong if:"}[when]
    text = case["wrong_if"]
    return f"{lead} {text}{'' if text.endswith(('.', '!', '?')) else '.'} Check it against these numbers."
