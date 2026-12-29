"""Do strategy weights help? The rule of dashboard/weights.py on made-up trades, beside every strategy
at the usual size and every strategy at one lower size.

    python tools/weights_sim.py            # about 15 seconds; the same numbers every time

Six strategies trade 180 days, about 0.7 trades a day each, winning 1.5R or losing 1R, with a known
edge. $10 at risk per trade. "Pass" is the share of runs that make $150 before losing $100. "Lower"
is everyone at the average weight the rule ended up using, so it shows what is only less risk.
"""
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard import weights  # noqa: E402

RISK, TARGET, LOSS, DAYS, STRATEGIES, RATE = 10.0, 150.0, 100.0, 180, 6, 0.7
CASES = [
    ("All equal, +0.05R", lambda s, day: 0.05),
    ("One +0.30R, five -0.10R", lambda s, day: 0.30 if s == 0 else -0.10),
    ("One -0.30R, five +0.10R", lambda s, day: -0.30 if s == 0 else 0.10),
    ("One fades +0.30R to -0.30R, five +0.05R",
     lambda s, day: 0.30 - 0.60 * min(1, max(0, (day - 30) / 90)) if s == 0 else 0.05),
    ("All poor, -0.05R", lambda s, day: -0.05),
]


def trades(edge, rng):
    out = []
    for s in range(STRATEGIES):
        t = 0.0
        while True:
            t = max(t, out[-1]["close_at"] / weights.DAY if out and out[-1]["s"] == s else 0.0) + rng.expovariate(RATE)
            if t > DAYS:
                break
            e = edge(s, t)
            r = (1.5 if rng.random() < (1 + e) / 2.5 else -1.0) + rng.gauss(0, 0.15)
            out.append({"s": s, "open_at": t * weights.DAY, "close_at": (t + rng.uniform(0.1, 1.0)) * weights.DAY,
                        "r": r, "edge": e})
    return out


def weighted(ts):
    """Each trade with the weight in force when it opened."""
    group, end, out = [(t["close_at"], t["r"]) for t in ts], (DAYS + 2) * weights.DAY, []
    for s in range(STRATEGIES):
        own = [t for t in ts if t["s"] == s]
        moves = weights.replay(own, group, 0, end)["moves"]
        for t in own:
            out.append((t, next((m["to"] for m in reversed(moves) if m["at"] <= t["open_at"]), 1.0)))
    return out


def score(pairs):
    total = peak = drop = 0.0
    passed = None
    for t, w in sorted(pairs, key=lambda x: x[0]["close_at"]):
        total += RISK * w * t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
        if passed is None and (total >= TARGET or total <= -LOSS):
            passed = total > 0
    return total, drop, bool(passed)


def main(runs=300, seed=7):
    show = lambda xs: (f"{statistics.mean(x[0] for x in xs):+.0f} / {statistics.mean(x[1] for x in xs):.0f} / "  # noqa: E731
                       f"{100 * sum(x[2] for x in xs) / len(xs):.0f}%")
    print("| Case | Usual: profit $ / worst drop $ / pass | With weights | Lower, same average | Good trades shrunk |")
    print("|---|---|---|---|---|")
    for name, edge in CASES:
        rng, usual, rule, lower, avg, good = random.Random(seed), [], [], [], [], [0, 0]
        for _ in range(runs):
            pairs = weighted(trades(edge, rng))
            mean = statistics.mean(w for _, w in pairs)
            avg.append(mean)
            usual.append(score([(t, 1.0) for t, _ in pairs]))
            rule.append(score(pairs))
            lower.append(score([(t, mean) for t, _ in pairs]))
            good[0] += sum(1 for t, w in pairs if t["edge"] > 0 and w < 0.999)
            good[1] += sum(1 for t, _ in pairs if t["edge"] > 0)
        shrunk = f"{100 * good[0] / good[1]:.0f}%" if good[1] else "none are good"
        print(f"| {name} | {show(usual)} | {show(rule)} (average {100 * statistics.mean(avg):.0f}%) | {show(lower)} "
              f"| {shrunk} |")


if __name__ == "__main__":
    main()
