#!/usr/bin/env python3
"""Tests the two checks of an entry on made-up markets where the answer is known: "After the entry" (``dashboard/after_entry.py``)
and "If you enter late" (``dashboard/late_entry.py``). How often is each answer right, wrong, or "cannot tell"?

The prices are random walks in steps of five minutes, put together to 1-hour candles. A trade risks 3% of the price, about what such a
market moves in a day. After each entry the price gets a push that is known: how much, and over how long. The trades then go through the
very functions the app uses (``backtest.run``, ``after_entry.look`` and ``judge``, ``late_entry.check``), with costs.

    python3 tools/entry_check.py                the table, with the rules in force
    python3 tools/entry_check.py --write        and save it as tools/entry_check.json

It reads no prices and no home folder.
"""
import argparse
import json
import math
import os
import random
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENTRADINGAGENTS_HOME", tempfile.mkdtemp(prefix="opentradingagents-entry-"))

from dashboard import after_entry, late_entry  # noqa: E402

TABLE = ROOT / "tools" / "entry_check.json"
M5, H = 300_000, 3_600_000
T0 = 1_699_920_000_000 // H * H
COST = {"fee_bps": 5.0, "slippage_bps": 3.0}
STEP = 0.0060 / math.sqrt(12)          # 0.6% an hour, some 3% a day
STOP = 0.03
COUNTS = (12, 30, 100, 300)


class Rule:
    """Enters at planned candles, leaves after ``hold`` candles or at the stop."""
    name, version, params, exits, is_universe, timeframe, lookback = "sample-rule", "0", {}, {}, False, "1h", 1
    risk = {"risk_per_trade_pct": 1.0, "max_leverage": 100.0, "allow_short": True}

    def __init__(self, plan, hold):
        self.plan, self.exits = plan, {"time_limit": hold}

    def generate(self, window, position="flat", params=None):
        side = self.plan.get(window[-1]["ts"]) if position == "flat" else None
        if not side:
            return {"action": "hold", "stop": None, "target": None, "reason": ""}
        return {"action": side, "stop": window[-1]["close"] * (1 - STOP if side == "long" else 1 + STOP), "target": None, "reason": ""}


def market(rng, n, pushes, hold, gap, drift=0.0, sides=("long", "short"), shared=None):
    """``n`` entries at least ``gap`` candles apart. ``pushes``: [(result for each $1 risked, from minute, to minute)] after each entry.
    ``shared``: (entries, noise) of another market whose moves and entry times this one has too. ``(candles, small, plan, noise)``."""
    entries, i = [], 60
    for _ in range(n):
        i += gap + rng.randrange(gap // 3)
        entries.append((i, rng.choice(sides)))
    entries = shared[0] if shared else entries
    steps = (entries[-1][0] + hold + 40) * 12
    noise = shared[1] if shared else [rng.gauss(0, STEP) for _ in range(steps)]
    push = [drift / 288] * steps
    for i, side in entries:                      # decided at the close of candle i, entered at the open of i + 1
        for much, a, b in pushes:
            each = much * STOP * (1 if side == "long" else -1) / ((b - a) / 5)
            for k in range((i + 1) * 12 + a // 5, (i + 1) * 12 + b // 5):
                push[k] += each
    price, small, candles = 100.0, [], []
    for k in range(steps):
        o, price = price, price * (1 + noise[k] + push[k])
        room = abs(rng.gauss(0, STEP / 2)) * o
        small.append({"ts": T0 + k * M5, "open": o, "high": max(o, price) + room, "low": min(o, price) - room, "close": price, "volume": 1.0})
    candles = join(small, 12)
    return candles, small, {candles[i]["ts"]: side for i, side in entries}, (entries, noise)


def join(small, k):
    return [{"ts": g[0]["ts"], "open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"],
             "volume": 1.0} for g in (small[i:i + k] for i in range(0, len(small) - k + 1, k))]


# ---------------------------------------------------------------- after the entry

DAY = 1440
AFTER = [   # name, pushes, hold, gap, more, the right answer, and another that is not wrong
    ("no edge", [], 24, 40, {}, "weak_entry"),
    ("no edge, long only in a market that rises 1% a day", [], 24, 40, {"drift": 0.01, "sides": ("long",)}, "weak_entry"),
    ("no edge, six markets that share one move", [], 24, 40, {"together": 6}, "weak_entry"),
    ("the price goes $0.30 against it at once", [(-0.30, 0, 360)], 24, 40, {}, "weak_entry"),
    ("nothing in the first day, $0.60 in the two after it", [(0.60, DAY, 3 * DAY)], 72, 84, {}, "cannot_tell", "both_work"),
    ("$0.25 in the first day, the exit keeps it", [(0.25, 0, DAY)], 24, 40, {}, "both_work"),
    ("$0.50 in the first day, the exit keeps it", [(0.50, 0, DAY)], 24, 40, {}, "both_work"),
    ("$0.25 in the first day, the exit waits until it is lost", [(0.25, 0, DAY), (-0.60, DAY, 2 * DAY)], 48, 60, {}, "bad_exit"),
    ("$0.50 in the first day, the exit waits until it is lost", [(0.50, 0, DAY), (-1.00, DAY, 2 * DAY)], 48, 60, {}, "bad_exit"),
]


def after_one(rng, n, pushes, hold, gap, more):
    return after_whole(rng, n, pushes, hold, gap, more)["verdict"]


def after_whole(rng, n, pushes, hold, gap, more):
    from dashboard import backtest, pooled
    more = dict(more)
    together, rows, returns, shared = more.pop("together", 1), [], {}, None
    for m in range(together):
        candles, _, plan, noise = market(rng, max(1, n // together), pushes, hold, gap, shared=shared, **more)
        shared = noise
        trades = backtest.run(Rule(plan, hold), candles, wf_blocks=0, oos_fraction=0.0, **COST)["trades"]
        es = after_entry.paper_entries({"strategy": "sample-rule", "symbol": f"M{m}", "timeframe": "1h", "since": 0, "closed": trades,
                                        "slippage_bps": COST["slippage_bps"]})
        rows += after_entry._measure(es, candles, candles[-1]["ts"] + H).values()
        returns[f"M{m}"] = pooled._daily_returns(candles)
    return after_entry.judge(rows, returns)


# ---------------------------------------------------------------- if you enter late

LATE = [   # name, pushes, right answer one candle late, right answer 15 minutes late
    ("no edge", [], "cannot_tell", "cannot_tell"),
    ("$0.40 over the first day", [(0.40, 0, DAY)], "keeps_most", "keeps_most"),
    ("$0.40 over the first three hours", [(0.40, 0, 180)], "half", "keeps_most"),
    ("$0.40 in the first hour", [(0.40, 0, 60)], "gone", None),        # 15 minutes late some 70% is left: either answer would do
    ("$0.40 in the first ten minutes", [(0.40, 0, 10)], "gone", "gone"),
    ("$0.60 over the first day", [(0.60, 0, DAY)], "keeps_most", "keeps_most"),
    ("$0.60 over the first three hours", [(0.60, 0, 180)], "half", "keeps_most"),
    ("$0.60 in the first ten minutes", [(0.60, 0, 10)], "gone", "gone"),
]


def late_one(rng, n, pushes):
    candles, small, plan, _ = market(rng, n, pushes, 24, 40)
    got = late_entry.check(Rule(plan, 24), {"M0": {"candles": candles, "engine": dict(COST)}}, {}, "made-up", max_seconds=600,
                           small=lambda src, sym, minutes, *_: (join(small, minutes // 5), None))
    by = {r["key"]: r["verdict"] for r in got["rows"]}
    return by["candle"], by["15m"]


def share(c, right, fine=None):
    n = sum(c.values())
    c = c + Counter({right: c.pop(fine, 0)}) if fine else c
    return {"right": round(100 * c[right] / n), "cannot_tell": round(100 * c["cannot_tell"] / n) if right != "cannot_tell" else 0,
            "wrong": round(100 * (n - c[right] - (c["cannot_tell"] if right != "cannot_tell" else 0)) / n), "answers": dict(c)}


def rules():
    """The numbers the answers hang on. The table is only true for these."""
    return {**{f"after_entry.{k}": getattr(after_entry, k) for k in ("Z_TWO", "WORTH", "LEAST_DAYS", "LEAST_CANDLES")},
            **{f"late_entry.{k}": getattr(late_entry, k) for k in ("MOST", "GONE", "NOT_MOST", "NOT_GONE", "Z_FIRST", "MIN_SEPARATE")}}


def table(tries, counts=COUNTS, seed=1):
    out = {"tries": tries, "rules": rules(), "after_entry": [], "late_entry": []}
    for name, pushes, hold, gap, more, right, *fine in AFTER:
        row = {"market": name, "right_answer": right, "by_trades": {}}
        for n in counts:
            rng = random.Random(f"{seed} {name} {n}")
            row["by_trades"][str(n)] = share(Counter(after_one(rng, n, pushes, hold, gap, more) for _ in range(tries)), right, *fine)
        out["after_entry"].append(row)
        print(line(row), flush=True)
    for name, pushes, *rights in LATE:
        rows = [{"market": name, "late": late, "right_answer": r, "by_trades": {}} for late, r in zip(("one candle", "15 minutes"), rights) if r]
        for n in counts:
            rng = random.Random(f"{seed} {name} {n}")
            got = [late_one(rng, n, pushes) for _ in range(tries)]
            for i, row in enumerate(rows):
                row["by_trades"][str(n)] = share(Counter(g[i] for g in got), row["right_answer"])
        out["late_entry"] += rows
        for row in rows:
            print(line(row), flush=True)
    return out


def line(row):
    cells = "  ".join(f"{n:>3}: {c['right']:3}/{c['cannot_tell']:3}/{c['wrong']:3}" for n, c in row["by_trades"].items())
    return f"{(row['market'] + (', ' + row['late'] + ' late' if row.get('late') else ''))[:72]:72} {row['right_answer']:11} {cells}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tries", type=int, default=200)
    ap.add_argument("--write", action="store_true", help="save the table as tools/entry_check.json")
    a = ap.parse_args(argv)
    print("percent right / cannot tell / wrong, by the number of trades")
    got = table(a.tries)
    if a.write:
        TABLE.write_text(json.dumps(got, indent=1) + "\n")


if __name__ == "__main__":
    main()
