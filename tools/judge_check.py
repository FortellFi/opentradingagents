#!/usr/bin/env python3
"""Tests the judge of Auto ideas (``dashboard/idea_judge.py``): how often does it let a rule without an edge
through, and how often does it miss one that has an edge?

It makes some hundred rules at a realistic pace, runs each through the very functions the app uses
(``run_market``, ``together``, ``judge``: first test, then the sealed part), and counts. Two kinds of prices:

* **walk**: random walks, six markets at a time, half of them loosely and half closely tied together;
* **real**: real 4-hour candles from the local price cache, cut into two-day blocks and put together again in
  random order, the same blocks for all markets, every second block upside down. That keeps the size of moves,
  the fat tails and how markets move together, and removes any trend a rule could live from.

Rules enter on random moments (each market alone, or all at once on the same side, the worst case for counting
trades), on breakouts, or against them. **An edge is planted** by letting a rule know the better side in a share
of its trades, just large enough for the wanted average after costs. "no edge" is a coin flip that pays its
costs; "0.00R" is a rule that earns exactly its costs, the hardest kind of nothing.

    python3 tools/judge_check.py                      the table, with the thresholds in force
    python3 tools/judge_check.py --write              and save it as tools/judge_check.json
    python3 tools/judge_check.py --choose             which thresholds would do, from the same runs

It never downloads and never writes to the app's home. ``--cache`` is a folder of candle files (read only).
"""
import argparse
import json
import math
import multiprocessing
import os
import random
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENTRADINGAGENTS_HOME", tempfile.mkdtemp(prefix="opentradingagents-judge-"))

from dashboard import backtest, data, idea_judge, spec  # noqa: E402

BARS, BAR_MS, MARKETS = 5000, 4 * 3_600_000, 6
NOW = 1_780_000_000                              # any fixed moment: the prices are made up
COST = {"fee_bps": 7.5, "slippage_bps": 3.0}
EDGES = (None, 0.0, 0.05, 0.10, 0.15, 0.25)      # None: a coin flip that pays its costs
KINDS = ("alone", "together", "breakout", "fade")
#: The account every rule is judged for: make $200 before losing $100, at $8 a trade, three trades at once.
GOAL = {"make_usd": 200.0, "left_to_make": 200.0, "lose_usd": 100.0, "left_to_lose": 100.0, "risk_usd": 8.0, "max_open": 3}
TABLE = ROOT / "tools" / "judge_check.json"


# ---------------------------------------------------------------- prices

def _candle(ts, o, moves):
    path = [o]
    for m in moves:
        path.append(path[-1] * math.exp(m))
    return {"ts": ts, "open": o, "high": max(path), "low": min(path), "close": path[-1], "volume": 1.0}


def walk(rng, tied):
    """Six random walks. ``tied`` is how closely their moves follow one common one."""
    a, b, steps = math.sqrt(tied), math.sqrt(1 - tied), 4
    out = [[] for _ in range(MARKETS)]
    last, vol = [100.0] * MARKETS, 1.0
    start = NOW * 1000 // BAR_MS * BAR_MS - BARS * BAR_MS
    for i in range(BARS):
        vol = math.exp(0.97 * math.log(vol) + rng.gauss(0, 0.1))       # calm and wild times take turns
        size = 0.013 * vol / math.sqrt(steps)
        common = [rng.gauss(0, 1) for _ in range(steps)]
        for m in range(MARKETS):
            c = _candle(start + i * BAR_MS, last[m], [size * (a * x + b * rng.gauss(0, 1)) for x in common])
            out[m].append(c)
            last[m] = c["close"]
    return {f"WALK{m}": cs for m, cs in enumerate(out)}


def cached(folder):
    """The 4-hour candles in the cache, cut to the times all kept markets have."""
    got = {}
    for p in sorted(Path(folder).glob("binance-*-4h.csv")) if folder else []:
        cs = data.read_csv(p)
        if len(cs) >= 4900:
            got[p.name.split("-")[1]] = {c["ts"]: c for c in cs[-BARS:]}
    if len(got) < MARKETS:
        return {}
    times = sorted(set.intersection(*(set(v) for v in got.values())))
    return {k: [v[t] for t in times] for k, v in got.items()}


def resampled(rng, real, block=12):
    names = rng.sample(sorted(real), MARKETS)
    n = len(real[names[0]])
    start = NOW * 1000 // BAR_MS * BAR_MS - BARS * BAR_MS
    out, last = {k: [] for k in names}, dict.fromkeys(names, 100.0)
    while len(out[names[0]]) < BARS:
        at, flip = rng.randrange(1, n - block), rng.random() < 0.5
        for k in names:
            for c, before in zip(real[k][at:at + block], real[k][at - 1:]):
                rel = [math.log(c[x] / before["close"]) for x in ("open", "high", "low", "close")]
                if flip:
                    rel = [-rel[0], -rel[2], -rel[1], -rel[3]]
                o, h, lo, cl = (last[k] * math.exp(x) for x in rel)
                out[k].append({"ts": start + len(out[k]) * BAR_MS, "open": o, "high": h, "low": lo, "close": cl, "volume": 1.0})
                last[k] = cl
    return {k: v[:BARS] for k, v in out.items()}


# ---------------------------------------------------------------- rules

class Rule(spec.Strategy):
    """A strategy whose signals are worked out beforehand, so the engine is the only thing that runs."""
    signals = {}

    def generate(self, window, position="flat", params=None):
        got = self.signals.get(window[-1]["ts"]) if position == "flat" else None      # one trade at a time
        return got or {"action": "hold", "stop": None, "target": None, "reason": ""}


def _coin(*key):
    return zlib.crc32(repr(key).encode()) / 2 ** 32


def _bar_exit(side, stop, target, bar):
    """The price a trade ends at inside ``bar``, as ``backtest.run`` ends it: the open after a gap, the stop before the target."""
    d = 1 if side == "long" else -1
    if (bar["open"] - stop) * d <= 0 or (bar["open"] - target) * d >= 0:
        return bar["open"]
    if (bar["low"] if d == 1 else bar["high"]) * d <= stop * d:
        return stop
    return target if (bar["high"] if d == 1 else bar["low"]) * d >= target * d else None


def _outcome(cs, i, side, dist, target_r, hold):
    """What a trade signalled at the close of candle ``i`` would make, in R after costs. Only for planting."""
    d = 1 if side == "long" else -1
    entry = cs[i + 1]["open"]
    stop, target = entry - d * dist, entry + d * target_r * dist
    price = cs[min(i + hold, len(cs) - 1)]["close"]
    for c in cs[i + 1:i + 1 + hold]:
        hit = _bar_exit(side, stop, target, c)
        if hit is not None:
            price = hit
            break
    return ((price - entry) * d - entry * 2 * (COST["fee_bps"] + COST["slippage_bps"]) / 1e4) / dist


class Maker:
    """One rule: when it enters, and what each side would have made there. ``strategy(edge)`` plants an edge."""

    def __init__(self, rng, history, kind):
        self.id, self.kind, self.history = rng.random(), kind, history
        self.stop, self.target, self.hold = rng.uniform(1.5, 3.0), rng.uniform(1.0, 3.0), rng.randrange(6, 43)
        pace, look = rng.uniform(0.012, 0.05), rng.randrange(40, 160)
        self.signals = {}                        # market -> [(i, own side, long R, short R, stop distance)]
        for sym, cs in history.items():
            rows, atr = [], None
            for i in range(1, len(cs) - 1):
                c, before = cs[i], cs[i - 1]["close"]
                tr = max(c["high"], before) - min(c["low"], before)
                atr = tr if atr is None else atr + (tr - atr) / 14
                if i < 160:
                    continue
                side = None
                if kind in ("alone", "together"):
                    key = (self.id, i, sym if kind == "alone" else "")
                    if _coin("when", *key) < pace:
                        side = "long" if _coin("side", *key) < 0.5 else "short"
                else:
                    if c["close"] > before and c["close"] > max(x["high"] for x in cs[i - look:i]):
                        side = "long"
                    elif c["close"] < before and c["close"] < min(x["low"] for x in cs[i - look:i]):
                        side = "short"
                    if side and kind == "fade":
                        side = "short" if side == "long" else "long"
                if side:
                    dist = self.stop * atr
                    rows.append((i, side, *(_outcome(cs, i, s, dist, self.target, self.hold) for s in ("long", "short")), dist))
            self.signals[sym] = rows
        best, base, n = 0.0, 0.0, 0
        self.better = {}
        moments = {}
        for sym, rows in self.signals.items():
            for i, _, up, down, _ in rows:
                moments.setdefault(i if kind != "alone" else (sym, i), []).append((up, down))
        for k, xs in moments.items():
            up, down = sum(x[0] for x in xs), sum(x[1] for x in xs)
            self.better[k] = "long" if up > down else "short"
            best, base, n = best + max(up, down), base + (up + down) / 2, n + len(xs)
        self.best, self.base = best / max(n, 1), base / max(n, 1)

    def strategies(self, edge):
        knows = 0.0 if edge is None else min(1.0, max(0.0, (edge - self.base) / (self.best - self.base)))
        for sym, cs in self.history.items():
            s = Rule(name="rule", path=Path("."), version="", description="", author="", license="", mode="", markets=[sym],
                     timeframe="4h", lookback=2, data=None, params={}, exits={"time_limit": self.hold},
                     risk={"risk_per_trade_pct": 1.0, "max_leverage": 5.0, "allow_short": True})
            s.signals = {}
            for i, side, _, _, dist in self.signals[sym]:
                k = i if self.kind != "alone" else (sym, i)
                if _coin("knows", self.id, k) < knows:
                    side = self.better[k]
                d = 1 if side == "long" else -1
                price = cs[i]["close"]
                s.signals[cs[i]["ts"]] = {"action": side, "stop": price - d * dist, "target": price + d * self.target * dist, "reason": ""}
            yield sym, s, cs


def tested(maker, edge, cut, sealed):
    runs = {sym: idea_judge.run_market(s, cs, cut, sealed, COST) for sym, s, cs in maker.strategies(edge)}
    return idea_judge.together(runs, sealed=sealed, sealed_from=cut)


# ---------------------------------------------------------------- the count

SCENES = ("walk, loosely tied", "walk, closely tied", "real")
_real = {}


def history_of(seed):
    rng = random.Random(seed)
    scene = SCENES[seed % (3 if _real else 2)]
    prices = resampled(rng, _real) if scene == "real" else walk(rng, 0.1 if scene == SCENES[0] else 0.7)
    return rng, scene, prices


def one(job):
    """Every rule on one made-up history, each without and with every planted edge."""
    seed, rules, paths = job
    rng, scene, prices = history_of(seed)
    cut, rows = idea_judge.sealed_from(NOW), []
    for k in range(rules):
        maker = Maker(rng, prices, KINDS[k % len(KINDS)])
        for edge in EDGES:
            first = idea_judge.judge(tested(maker, edge, cut, False), GOAL, None, paths)
            last = idea_judge.judge(tested(maker, edge, cut, True), GOAL, None, paths)
            se = [(v["avg_r"] - v["avg_r_low"]) / z if v["avg_r_low"] is not None else None
                  for v, z in ((first, idea_judge.Z_FIRST), (last, idea_judge.Z_SEALED))]
            rows.append({
                "scene": scene, "kind": maker.kind, "edge": edge, "cause": first["cause"], "sealed": last["sealed"],
                "avg": first["avg_r"], "t": first["avg_r"] / se[0] if se[0] else None, "trades": first["trades"],
                "separate": first["independent_trades"], "drop_r": first["drop_r"],
                "others": all(m["ok"] for m in first["measures"] if m["key"] != "avg_r_low") and first["avg_r"] > 0,
                "goal": (first["goal"] or {}).get("with_idea"),
                "sealed_avg": last["avg_r"], "sealed_t": last["avg_r"] / se[1] if se[1] else None,
                "sealed_separate": last["independent_trades"]})
    return rows


def _share(xs, ok):
    return round(100 * sum(1 for x in xs if ok(x)) / len(xs), 1) if xs else None


def word(edge):
    return "no edge, pays its costs" if edge is None else f"{edge:.2f}R after costs"


def table(rows):
    out = []
    for edge in EDGES:
        xs = [r for r in rows if r["edge"] == edge]
        out.append({"rule": word(edge), "rules": len(xs), "really_made_r": round(sum(r["avg"] for r in xs) / len(xs), 3),
                    "candidate_pct": _share(xs, lambda r: not r["cause"]),
                    "passes_both_pct": _share(xs, lambda r: not r["cause"] and r["sealed"] == "held"),
                    "sealed_too_few_pct": _share(xs, lambda r: not r["cause"] and r["sealed"] == "too_few"),
                    "drop_over_room_pct": _share(xs, lambda r: r["drop_r"] * GOAL["risk_usd"] > GOAL["left_to_lose"]),
                    "causes": {c: _share(xs, lambda r, c=c: r["cause"] == c) for c in sorted({r["cause"] for r in xs if r["cause"]})}})
    return out


def by(rows, key):
    """The same two counts per kind of price or rule, for the rules without an edge and the 0.10R ones."""
    return {v: {word(e): [_share(xs, lambda r: not r["cause"]), _share(xs, lambda r: not r["cause"] and r["sealed"] == "held")]
                for e in (None, 0.0, 0.10) for xs in [[r for r in rows if r[key] == v and r["edge"] == e]]}
            for v in sorted({r[key] for r in rows})}


def choose(rows, aim=2.0):
    """Every pair of thresholds that keeps rules without an edge at ``aim`` in 100 or less, most real edge first."""
    out = []
    for z1 in [x / 4 for x in range(0, 11)]:
        for z2 in [x / 4 for x in range(0, 7)]:
            def both(r):
                return r["others"] and (r["t"] or 0) > z1 and r["sealed_avg"] > 0 and (r["sealed_t"] or 0) > z2
            got = [_share([r for r in rows if r["edge"] == e], both) for e in EDGES]
            if max(got[0], got[1]) <= aim:
                out.append({"first": z1, "sealed": z2, **{word(e): g for e, g in zip(EDGES, got)}})
    return sorted(out, key=lambda x: -(x[word(0.10)] + x[word(0.15)]))[:12]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--histories", type=int, default=36, help="made-up price histories (default 36)")
    ap.add_argument("--rules", type=int, default=12, help="rules on each (default 12)")
    ap.add_argument("--paths", type=int, default=200, help="futures per goal question (the app uses more)")
    ap.add_argument("--jobs", type=int, default=2, choices=(1, 2, 3), help="processes (default 2), all at low priority")
    ap.add_argument("--cache", default=str(Path.home() / ".opentradingagents" / "cache"), help="folder of candle files, only read")
    ap.add_argument("--seed", type=int, default=1000, help="where the made-up histories start (the thresholds were chosen on 0)")
    ap.add_argument("--choose", action="store_true")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    began = time.time()
    try:
        os.nice(15)                      # never in the way of a dashboard on the same computer
    except (AttributeError, OSError):
        pass
    _real.update(cached(a.cache))
    jobs = [(s, a.rules, a.paths) for s in range(a.seed, a.seed + a.histories)]
    try:
        ctx = multiprocessing.get_context("fork")       # the prices are shared, not read again
    except ValueError:                                  # Windows
        ctx, a.jobs = None, 1
    if a.jobs == 1:
        rows = [r for j in jobs for r in one(j)]
    else:
        with ctx.Pool(a.jobs) as pool:
            rows = [r for part in pool.imap_unordered(one, jobs) for r in part]
    n = a.histories * a.rules
    out = {"thresholds": {k: getattr(idea_judge, k) for k in ("Z_FIRST", "Z_SEALED", "MIN_SEPARATE", "MIN_SEALED", "EDGE_SPREAD")},
           "rules": n, "seed": a.seed, "markets": MARKETS, "candles": BARS, "account": GOAL, "costs": COST, "real_prices": bool(_real),
           "usual": {k: sorted(r[k] for r in rows)[len(rows) // 2] for k in ("trades", "separate", "sealed_separate")},
           "usual_worst_drop_r": {word(e): sorted(r["drop_r"] for r in rows if r["edge"] == e)[n // 2] for e in EDGES},
           "table": table(rows), "by_prices": by(rows, "scene"), "by_entry": by(rows, "kind"), "seconds": round(time.time() - began)}
    if not _real:
        out["note"] = "No candle files there, so only random walks were used."
    if a.write:
        TABLE.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    if a.choose:
        out["choose"] = choose(rows)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
