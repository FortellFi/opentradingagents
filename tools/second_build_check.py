#!/usr/bin/env python3
"""Tests the comparison of two builds (``dashboard/build_compare.py``): can it tell a faithful second build from one that
does something else?

Every sample below is a rule with its code. For each, second versions are written by hand: faithful ones (the same rule
in other code, or a difference that hardly matters), another fair reading of the same words, and unfaithful ones, each
with one fault that a real build could have, or another rule altogether. All go through the app's own engine and the very functions the app uses, on made-up prices.

    python3 tools/second_build_check.py               the table
    python3 tools/second_build_check.py --write       and save it as tools/second_build_check.json

It never downloads, asks no model and never writes to the app's home.
"""
import argparse
import json
import multiprocessing
import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("OPENTRADINGAGENTS_HOME", tempfile.mkdtemp(prefix="opentradingagents-second-"))

import judge_check  # noqa: E402
from dashboard import backtest, build_compare, spec  # noqa: E402

TABLE = ROOT / "tools" / "second_build_check.json"
BARS, MARKETS = 3000, 3
HEAD = "from dashboard.indicators import atr_active, closes, crossed_above, crossed_below, ema, highest, lowest, rsi, sma, stdev, volumes\n"

CROSS = '''
def generate(candles, params, position):
    if len(candles) < params["slow"] + 5:
        return {"action": "hold"}
    price = closes(candles)
    fast, slow = ema(price, params["fast"]), ema(price, params["slow"])
    width = atr_active(candles, 14)[-1]
    if position == "long":
        return {"action": "flat"} if fast[-1] < slow[-1] else {"action": "hold"}
    if crossed_above(fast, slow):
        return {"action": "long", "stop": price[-1] - params["stop_atr"] * width}
    return {"action": "hold"}
'''
CROSS_2 = '''
def average(values, n):
    k, out = 2 / (n + 1), sum(values[:n]) / n
    before = out
    for v in values[n:]:
        before, out = out, out + k * (v - out)
    return before, out

def generate(candles, params, position):
    values = [c["close"] for c in candles]
    if len(values) <= params["slow"] + 4:
        return {"action": "hold"}
    f0, f1 = average(values, params["fast"])
    s0, s1 = average(values, params["slow"])
    if position == "long" and s1 > f1:
        return {"action": "flat"}
    if position == "flat" and f0 <= s0 and f1 > s1:
        return {"action": "long", "stop": candles[-1]["close"] - atr_active(candles, 14)[-1] * params["stop_atr"]}
    return {"action": "hold"}
'''
BREAK = '''
def generate(candles, params, position):
    n = params["days"]
    if len(candles) < n + 20:
        return {"action": "hold"}
    now, before = candles[-1]["close"], candles[-n - 1:-1]
    top, bottom = max(c["high"] for c in before), min(c["low"] for c in before)
    short = candles[-params["out"] - 1:-1]
    width = atr_active(candles, 14)[-1]
    if position == "long":
        return {"action": "flat"} if now < min(c["low"] for c in short) else {"action": "hold"}
    if position == "short":
        return {"action": "flat"} if now > max(c["high"] for c in short) else {"action": "hold"}
    size = [c["volume"] for c in candles[-21:-1]]
    if candles[-1]["volume"] < sum(size) / len(size):
        return {"action": "hold"}
    if now > top:
        return {"action": "long", "stop": now - params["stop_atr"] * width}
    if now < bottom:
        return {"action": "short", "stop": now + params["stop_atr"] * width}
    return {"action": "hold"}
'''
BREAK_2 = '''
def generate(candles, params, position):
    if len(candles) < params["days"] + 20:
        return {"action": "hold"}
    highs, lows = [c["high"] for c in candles], [c["low"] for c in candles]
    last = candles[-1]
    if position != "flat":
        k = params["out"]
        left = last["close"] < lowest(lows, k)[-2] if position == "long" else last["close"] > highest(highs, k)[-2]
        return {"action": "flat"} if left else {"action": "hold"}
    busy = last["volume"] >= sma(volumes(candles), 20)[-2]
    gap = params["stop_atr"] * atr_active(candles, 14)[-1]
    if busy and last["close"] > highest(highs, params["days"])[-2]:
        return {"action": "long", "stop": last["close"] - gap}
    if busy and last["close"] < lowest(lows, params["days"])[-2]:
        return {"action": "short", "stop": last["close"] + gap}
    return {"action": "hold"}
'''
DIP = '''
def generate(candles, params, position):
    if len(candles) < params["trend"] + 5:
        return {"action": "hold"}
    price = closes(candles)
    r, line = rsi(price, params["length"])[-1], sma(price, params["trend"])[-1]
    if position == "long":
        return {"action": "flat"} if r > params["leave"] else {"action": "hold"}
    if price[-1] > line and r < params["buy"]:
        return {"action": "long", "stop": price[-1] - params["stop_atr"] * atr_active(candles, 14)[-1]}
    return {"action": "hold"}
'''
DIP_2 = '''
def generate(candles, params, position):
    last, n = candles[-1]["close"], params["trend"]
    if len(candles) < n + 5:
        return {"action": "hold"}
    strength = rsi([c["close"] for c in candles], params["length"])[-1]
    if position == "long" and strength > params["leave"]:
        return {"action": "flat"}
    mean = sum(c["close"] for c in candles[-n:]) / n
    if position != "long" and strength < params["buy"] and mean < last:
        return {"action": "long", "stop": last - atr_active(candles, 14)[-1] * params["stop_atr"]}
    return {"action": "hold"}
'''
BAND = '''
def generate(candles, params, position):
    n = params["length"]
    if len(candles) < n + 20:
        return {"action": "hold"}
    price = closes(candles)
    middle, spread = sma(price, n)[-1], stdev(price, n)[-1]
    width = atr_active(candles, 14)[-1]
    if position == "long":
        return {"action": "flat"} if price[-1] >= middle else {"action": "hold"}
    if position == "short":
        return {"action": "flat"} if price[-1] <= middle else {"action": "hold"}
    if price[-1] < middle - params["wide"] * spread:
        return {"action": "long", "stop": price[-1] - params["stop_atr"] * width}
    if price[-1] > middle + params["wide"] * spread:
        return {"action": "short", "stop": price[-1] + params["stop_atr"] * width}
    return {"action": "hold"}
'''
BAND_2 = '''
def generate(candles, params, position):
    n = params["length"]
    if len(candles) < n + 20:
        return {"action": "hold"}
    part = [c["close"] for c in candles[-n:]]
    mean = sum(part) / n
    dev = (sum((x - mean) ** 2 for x in part) / n) ** 0.5
    last = part[-1]
    if (position == "long" and last >= mean) or (position == "short" and last <= mean):
        return {"action": "flat"}
    if position != "flat" or not dev:
        return {"action": "hold"}
    far, gap = (last - mean) / dev, params["stop_atr"] * atr_active(candles, 14)[-1]
    if far < -params["wide"]:
        return {"action": "long", "stop": last - gap}
    if far > params["wide"]:
        return {"action": "short", "stop": last + gap}
    return {"action": "hold"}
'''
LATE = "def generate(candles, params, position):\n    candles = candles[:-1]"
FAIR, READ, FAULT = "faithful", "another reading", "unfaithful"
#: words, params, code, other code for the same, then the versions: (what, kind, replacements in the first code)
SAMPLES = {
    "average cross": (CROSS, {"fast": 12, "slow": 36, "stop_atr": 2.5}, CROSS_2, [
        ("a longer average of the range for the stop", FAIR, [("candles, 14", "candles, 20")]),
        ("at or above, not above", FAIR, [("fast[-1] < slow[-1]", "fast[-1] <= slow[-1]")]),
        ("the cross the wrong way round", FAULT, [("crossed_above(", "crossed_below(")]),
        ("everything one candle late", FAULT, [("def generate(candles, params, position):", LATE)]),
        ("enters whenever above, not at the cross", FAULT, [("crossed_above(fast, slow)", "fast[-1] > slow[-1]")]),
        ("the exit is missing", FAULT, [('return {"action": "flat"} if fast[-1] < slow[-1] else {"action": "hold"}', 'return {"action": "hold"}')]),
        ("simple averages instead", FAULT, [("ema(price, params[\"fast\"]), ema(price", "sma(price, params[\"fast\"]), sma(price")]),
        ("a fast average of 18, not 12", FAULT, [('params["fast"])', '18)')]),
        ("a stop at half the distance", FAULT, [('params["stop_atr"] * width', 'params["stop_atr"] / 2 * width')])]),
    "busy breakout, both sides": (BREAK, {"days": 20, "out": 10, "stop_atr": 2.5}, BREAK_2, [
        ("a longer average of the range for the stop", FAIR, [("candles, 14", "candles, 20")]),
        ("this candle in the average volume too", READ, [("candles[-21:-1]", "candles[-20:]")]),
        ("buys and sells the wrong way round", FAULT, [('now > top', 'now < bottom - 0'), ('if now < bottom:', 'if now > top:')]),
        ("everything one candle late", FAULT, [("def generate(candles, params, position):", LATE)]),
        ("the volume filter is forgotten", FAULT, [('candles[-1]["volume"] < sum(size) / len(size)', "False")]),
        ("the exit is missing", FAULT, [('if now < min(c["low"] for c in short)', "if False"), ('if now > max(c["high"] for c in short)', "if False")]),
        ("30 candles, not 20", FAULT, [('n = params["days"]', "n = 30")]),
        ("closes instead of highs and lows", FAULT, [('max(c["high"] for c in before), min(c["low"] for c in before)', 'max(c["close"] for c in before), min(c["close"] for c in before)')]),
        ("never sells short", FAULT, [("if now < bottom:", "if False:")])]),
    "buy the dip in a rise": (DIP, {"trend": 100, "length": 5, "buy": 30, "leave": 60, "stop_atr": 3.0}, DIP_2, [
        ("a longer average of the range for the stop", FAIR, [("candles, 14", "candles, 20")]),
        ("the average as an exponential one", READ, [("sma(price", "ema(price")]),
        ("the trend filter the wrong way round", FAULT, [("price[-1] > line", "price[-1] < line")]),
        ("everything one candle late", FAULT, [("def generate(candles, params, position):", LATE)]),
        ("the trend filter is forgotten", FAULT, [("price[-1] > line and ", "")]),
        ("the exit is missing", FAULT, [('if r > params["leave"]', "if False")]),
        ("strength over 14 candles, not 5", FAULT, [('params["length"]', "14")]),
        ("strength over 7 candles, not 5", FAULT, [('params["length"]', "7")]),
        ("leaves at 50, not 60", FAULT, [('params["leave"]', "50")])]),
    "fade the bands, both sides": (BAND, {"length": 20, "wide": 2.0, "stop_atr": 2.5}, BAND_2, [
        ("a longer average of the range for the stop", FAIR, [("candles, 14", "candles, 20")]),
        ("the other formula of the spread", READ, [("stdev(price, n)[-1]", "stdev(price, n)[-1] * (20 / 19) ** 0.5")]),
        ("buys and sells the wrong way round", FAULT, [("price[-1] < middle - params", "price[-1] > middle + params"), ("if price[-1] > middle + params[\"wide\"] * spread:\n        return {\"action\": \"short\"", "if price[-1] < middle - params[\"wide\"] * spread:\n        return {\"action\": \"short\"")]),
        ("everything one candle late", FAULT, [("def generate(candles, params, position):", LATE)]),
        ("the exit is missing", FAULT, [("if price[-1] >= middle", "if False"), ("if price[-1] <= middle", "if False")]),
        ("30 candles, not 20", FAULT, [('n = params["length"]', "n = 30")]),
        ("bands 2.5 wide, not 2", FAULT, [('params["wide"]', "2.5")]),
        ("never sells short", FAULT, [("if price[-1] > middle + params", "if False and price[-1] > middle + params")])]),
}


def versions(name):
    """``(what, kind, code)`` for every second version of one sample, its own code first."""
    code, _, other, more = SAMPLES[name]
    out = [("the same rule, other code", FAIR, other)]
    for what, kind, changes in more:
        new = code
        for old, by in changes:
            if old not in new:
                raise ValueError(f"{name}, {what}: {old!r} is not in the code")
            new = new.replace(old, by)
        out.append((what, kind, new))
    return out


class Sample(spec.Strategy):
    built = True


def strategy(name, code, params):
    space = {}
    exec(HEAD + code, space)  # noqa: S102 - the samples of this file
    return Sample(name=name.replace(" ", "-"), path=ROOT, version="1", description="", author="", license="", mode="algo", markets=[],
                         timeframe="4h", lookback=140, data=None, params=params, risk=dict(spec.DEFAULT_RISK), _generate=space["generate"])


def prices(seed=11):
    rng = random.Random(seed)
    got = judge_check.walk(rng, 0.4)
    out = {}
    for m in sorted(got)[:MARKETS]:
        cs = got[m][:BARS]
        out[m] = [{**c, "volume": round(rng.lognormvariate(0, 0.6), 4)} for c in cs]
    return out


def ran(s, markets):
    out = {}
    for m, cs in markets.items():
        out[m] = build_compare.positions(cs, backtest.run(s, cs, wf_blocks=0, oos_fraction=0.0)["trades"])
    return out


def limits():
    return {"same": build_compare.SAME_MIN, "mostly": build_compare.MOSTLY_MIN, "entries": build_compare.MIN_ENTRIES}


def row(name, what, kind, c):
    e = c["entries"]
    return {"sample": name, "version": what, "kind": kind, "entries": f"{e['strategy']}/{e['second']}", "same_pct": e["pct"], "near_pct": e["near_pct"],
            "exits_pct": c["exits"]["pct"], "time_pct": c["time"]["pct"], "chance_pct": c["chance_pct"], "decides": c["decides"],
            "above_chance": c["above_chance"], "state": c["state"]}


def _sample(job):
    name, seed = job
    code, params, _, _ = SAMPLES[name]
    markets = prices(seed)
    first = ran(strategy(name, code, params), markets)
    rows = [row(name, what, kind, build_compare.compare(first, ran(strategy(name, c, params), markets))) for what, kind, c in versions(name)]
    others = {n: ran(strategy(n, SAMPLES[n][0], SAMPLES[n][1]), markets) for n in SAMPLES if n != name}
    return rows + [row(name, f"another rule: {n}", FAULT, build_compare.compare(first, r)) for n, r in others.items()]


def table(seeds=(11, 12, 13, 14), workers=1):
    jobs = [(n, s) for s in seeds for n in SAMPLES]
    if workers == 1:
        return [r for job in jobs for r in _sample(job)]
    with multiprocessing.Pool(workers) as pool:
        return [r for rows in pool.map(_sample, jobs, chunksize=1) for r in rows]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--write", action="store_true")
    a.add_argument("--workers", type=int, default=1)
    a.add_argument("--seeds", type=int, nargs="+", default=[11, 12, 13, 14], help="other made-up prices")
    args = a.parse_args()
    rows = table(seeds=args.seeds, workers=args.workers)
    print(f"{'sample':27}{'second version':44}{'kind':17}{'entries':>9}{'same':>6}{'near':>6}{'exits':>6}{'time':>6}{'chance':>8}{'above':>7}  verdict")
    for r in rows:
        print(f"{r['sample']:27}{r['version']:44}{r['kind']:17}{r['entries']:>9}{r['same_pct']:>6}{r['near_pct']:>6}{str(r['exits_pct']):>6}"
              f"{r['time_pct']:>6}{r['chance_pct']:>8}{r['above_chance']:>7.2f}  {r['state']}")
    if args.write:
        TABLE.write_text(json.dumps({"seeds": args.seeds, "limits": limits(), "rows": rows}, indent=1) + "\n")
