"""How alike two builds of one strategy behave: the entries, the exits and the time in the same position.

Two builds are made from the same words (``second_build``). Each runs alone over the same candles with the same
engine, exits and settings, and here only its positions are compared, never what they made. ``compare`` is pure:
no file, no price, no clock, the same answer for the same input.

**Two shares decide**, the weaker one of them:

* **entries**: entries on the same candle, market and side, of all entries of both;
* **time**: candles on which both hold the same side, of all candles on which one of them holds one.

An entry one candle apart is counted apart (``later``, ``earlier``) and never as the same: a rule that acts one
candle late is a fault of its own. Exits are counted beside it and show in the time: a build without its exit
stays in the market alone.

**Beside chance.** Two rules that are in the market often agree now and then whatever they are. So the trades of
the second build are also moved along the same prices to random places, ``DRAWS`` times: the usual share is
``chance``, and what is above it decides.

**Where the limits come from**: ``tools/second_build_check.py`` puts faithful and unfaithful second versions of
sample rules through these very functions (its table: ``tools/second_build_check.json``). On four sets of made-up
prices every faithful one was at 0.96 or more, every one with a fault at 0.85 or less, and another fair reading of
the words mostly in between. On three more sets, made after the limits were chosen, 26 of 27 faithful ones came out as the
same and 116 of 117 faults as different; the other two came out as "mostly the same". A fault that shows on few candles only
is not seen here.
"""
import random
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

SAME, MOSTLY, DIFFER, TOO_FEW = "same", "mostly", "differ", "too_few"
VERDICTS = {SAME: "Both builds do the same", MOSTLY: "Mostly the same",
            DIFFER: "They differ: the words leave room, or the code does something else",
            TOO_FEW: "Too few entries to tell"}
SAME_MIN, MOSTLY_MIN = 0.95, 0.86    # of what is above chance
MIN_ENTRIES = 20                     # of the build that has more of them: fewer say nothing
DRAWS, SEED = 60, 7
FIRST = 5                            # differences shown
AT_OPEN = ("signal", "stop_gap")     # exits at the open: that candle was not held any more. Every other one was

Span = Tuple[int, int, Dict]         # the first candle held, the one after the last, the trade


def positions(candles: Sequence[Dict], trades: Sequence[Dict]) -> Dict:
    """What ``compare`` needs of one market after ``backtest.run``: when it was in which position, and no result."""
    return {"ts": [c["ts"] for c in candles],
            "trades": [{"side": t["side"], "entry_ts": t["entry_ts"], "exit_ts": t["exit_ts"], "inside": t["exit_reason"] not in AT_OPEN,
                        "open": t["exit_reason"] == "end"} for t in trades]}


def _spans(run: Dict) -> List[Span]:
    at = {ts: i for i, ts in enumerate(run["ts"])}
    return [(at[t["entry_ts"]], max(at[t["exit_ts"]] + (1 if t["inside"] else 0), at[t["entry_ts"]] + 1), t) for t in run["trades"]]


def _held(spans: Sequence[Span]) -> Dict[int, Dict]:
    return {k: t for i, j, t in spans for k in range(i, j)}


def _pairs(a: Sequence[Span], b: Sequence[Span], apart: int) -> List[Tuple[int, int]]:
    """Which entry of ``a`` is which of ``b``: the same side, ``apart`` candles later in ``b``."""
    where = {(i, t["side"]): k for k, (i, _, t) in enumerate(b)}
    got = ((n, where.get((i + apart, t["side"]))) for n, (i, _, t) in enumerate(a))
    return [(n, k) for n, k in got if k is not None]


def _count(a: Sequence[Span], b: Sequence[Span]) -> Dict[str, Any]:
    pairs = {0: _pairs(a, b, 0), 1: [], -1: []}
    used_a, used_b = {n for n, _ in pairs[0]}, {k for _, k in pairs[0]}
    for apart in (1, -1):
        for n, k in _pairs(a, b, apart):
            if n not in used_a and k not in used_b:
                pairs[apart].append((n, k))
                used_a.add(n)
                used_b.add(k)
    return {"same": pairs[0], "later": pairs[1], "earlier": pairs[-1], "only_a": [n for n in range(len(a)) if n not in used_a],
            "only_b": [k for k in range(len(b)) if k not in used_b]}


def _overlap(a: Sequence[Span], b: Sequence[Span]) -> Tuple[int, int]:
    x, y = _held(a), _held(b)
    return sum(k in y and y[k]["side"] == t["side"] for k, t in x.items()), len(x.keys() | y.keys())


def _share(part: float, whole: float) -> float:
    return part / whole if whole else 0.0


def _chance(runs: Sequence[Tuple[List[Span], List[Span], int]], entries: int) -> Tuple[float, float]:
    """The two shares of rules that have nothing to do with each other but make these trades: the middle of the draws."""
    rng, e, t = random.Random(SEED), [], []
    for _ in range(DRAWS):
        same = both = either = 0
        for a, b, n in runs:
            by = rng.randrange(n)
            moved = [((i + by) % n, min((i + by) % n + j - i, n), x) for i, j, x in b]
            same += len(_pairs(a, moved, 0))
            x, y = _overlap(a, moved)
            both, either = both + x, either + y
        e.append(_share(2 * same, entries))
        t.append(_share(both, either))
    return sorted(e)[DRAWS // 2], sorted(t)[DRAWS // 2]


# ------------------------------------------------------------------ the differences, in words

def when(ts: int, step: int) -> str:
    """The candle: its day, and its hour (UTC) when there are several a day."""
    at = time.gmtime(ts / 1000)
    return time.strftime("%Y-%m-%d" if step >= 86_400_000 else "%Y-%m-%d %H:%M UTC", at)


_DID = {"long": "bought", "short": "sold short"}


def _difference(kind: str, market: str, step: int, a: Optional[Dict], b: Optional[Dict], held: Optional[Dict] = None) -> Dict:
    """One difference. ``held``: the trade the build that did not enter had at that moment."""
    at = min(t["entry_ts"] for t in (a, b) if t)

    def left(t: Dict) -> str:
        return "is still in it" if t["open"] else f"left at {when(t['exit_ts'], step)}"
    if kind == "exit":
        says = f"Both {_DID[a['side']]}. The strategy {left(a)}, the second build {left(b)}."
    elif kind in ("later", "earlier"):
        says = f"The strategy {_DID[a['side']]}, the second build did so one candle {kind}."
    elif kind == "other_side":
        says = f"The strategy {_DID[a['side']]}, the second build {_DID[b['side']]}."
    else:
        did, other = ("The strategy", "the second build") if a else ("The second build", "the strategy")
        idle = f"was in a {held['side']} trade since {when(held['entry_ts'], step)}" if held else "stayed out"
        says = f"{did} {_DID[(a or b)['side']]}, {other} {idle}."

    def did_(t: Optional[Dict]) -> Optional[Dict]:
        return t and {"side": t["side"], "entry_ts": t["entry_ts"], "exit_ts": None if t["open"] else t["exit_ts"]}
    return {"kind": kind, "market": market, "at": at, "when": when(at, step), "says": says, "strategy": did_(a), "second": did_(b)}


def _some(rows: List[Dict]) -> List[Dict]:
    """The first of each kind, then the first of all, in the order of time."""
    rows = sorted(rows, key=lambda d: (d["at"], d["market"]))
    seen: set = set()
    first = [d for d in rows if not (d["kind"] in seen or seen.add(d["kind"]))]
    return sorted([*first, *(d for d in rows if d not in first)][:FIRST], key=lambda d: (d["at"], d["market"]))


# ------------------------------------------------------------------ the answer

def compare(a: Dict[str, Dict], b: Dict[str, Dict]) -> Dict:
    """``a`` the strategy and ``b`` its second build, both ``{market: positions(...)}`` on the same candles."""
    n = {k: 0 for k in ("strategy", "second", "same", "later", "earlier")}
    out = {"compared": 0, "same": 0, "near": 0}
    both = either = 0
    diffs: List[Dict] = []
    runs = []
    for market in a:
        ts = a[market]["ts"]
        if b[market]["ts"] != ts:
            raise ValueError("the two builds ran on other candles")
        step = min((y - x for x, y in zip(ts, ts[1:])), default=0)
        x, y = _spans(a[market]), _spans(b[market])
        runs.append((x, y, len(ts)))
        c, (p, q) = _count(x, y), _overlap(x, y)
        both, either = both + p, either + q
        n["strategy"] += len(x)
        n["second"] += len(y)
        for kind in ("same", "later", "earlier"):
            n[kind] += len(c[kind])
            for i, j in c[kind]:
                t, u, off = x[i][2], y[j][2], abs(x[i][1] - y[j][1])
                if kind != "same":
                    diffs.append(_difference(kind, market, step, t, u))
                if t["open"] and u["open"]:
                    continue            # neither has an exit yet
                out["compared"] += 1
                out["same"] += off == 0
                out["near"] += off == 1
                if off and kind == "same":
                    diffs.append(_difference("exit", market, step, t, u))
        here, there = _held(x), _held(y)
        at = {y[k][0]: k for k in c["only_b"]}
        for i in c["only_a"]:
            k = at.pop(x[i][0], None)
            diffs.append(_difference("other_side", market, step, x[i][2], y[k][2]) if k is not None else
                         _difference("only_strategy", market, step, x[i][2], None, there.get(x[i][0])))
        diffs += [_difference("only_second", market, step, None, y[k][2], here.get(y[k][0])) for k in at.values()]
    total = n["strategy"] + n["second"]
    share = {"entries": _share(2 * n["same"], total), "time": _share(both, either)}
    chance = dict(zip(("entries", "time"), _chance(runs, total)))
    above = {k: max(0.0, (share[k] - chance[k]) / (1 - chance[k])) if chance[k] < 1 else 0.0 for k in share}
    weak = min(above, key=lambda k: above[k])
    enough = max(n["strategy"], n["second"]) >= MIN_ENTRIES
    state = TOO_FEW if not enough else SAME if above[weak] >= SAME_MIN else MOSTLY if above[weak] >= MOSTLY_MIN else DIFFER

    def pct(v: float) -> int:
        return int(100 * v)             # down, so 100 is only said when every one is the same
    near = n["later"] + n["earlier"]
    return {"state": state, "verdict": VERDICTS[state], "enough": enough, "decides": weak, "above_chance": round(above[weak], 3),
            "match_pct": pct(share[weak]), "chance_pct": pct(chance[weak]),
            "entries": {**n, "only_strategy": n["strategy"] - n["same"] - near, "only_second": n["second"] - n["same"] - near,
                        "pct": pct(share["entries"]), "near_pct": pct(_share(2 * near, total)), "chance_pct": pct(chance["entries"])},
            "exits": {**out, "pct": pct(_share(out["same"], out["compared"])) if out["compared"] else None},
            "time": {"both": both, "either": either, "pct": pct(share["time"]), "chance_pct": pct(chance["time"])},
            "differences": _some(diffs), "difference_count": len(diffs), "says": _says(state, n, near)}


def _says(state: str, n: Dict, near: int) -> str:
    """One or two plain sentences with the numbers."""
    if not n["strategy"] + n["second"]:
        return "Neither build entered once on these candles, so there is nothing to compare."
    a, b = n["strategy"], n["second"]
    if state == TOO_FEW:
        return f"Only {max(a, b)} entries on these candles, and {MIN_ENTRIES} are needed to tell."
    text = f"The strategy entered {a} times and the second build {b} times. {n['same']} of these are on the same candle and side"
    if near:
        word = "later" if not n["earlier"] else "earlier" if not n["later"] else "apart"
        text += f", {near} more are one candle {word}"
    return text + "."
