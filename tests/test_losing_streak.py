"""Offline tests for the normal-losing-streak report (dashboard/losing_streak.py).

Nothing here touches a venue or the network: the Monte Carlo is pure and the seed is fixed,
so every number below is exact for this implementation and the suite is deterministic.
"""
import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import losing_streak as ls


def _mix(n, seed=1):
    """A sequence of about 45% losses with no long run, for a plausible pool."""
    rng = random.Random(seed)
    return [-1.0 if rng.random() < 0.45 else 1.0 for _ in range(n)]


# --------------------------------------------------------------- counting runs

def test_longest_and_current_run_and_zero_is_neither():
    seq = [-1.0, -1.0, 1.0, -1.0, -1.0, -1.0, 1.0]
    assert ls.longest_losing_run(seq) == 3
    assert ls.current_losing_run(seq) == 0            # ends on a win
    assert ls.current_losing_run([1.0, -1.0, -1.0]) == 2
    # A trade that closes at exactly zero is neither a win nor a loss: it ends a losing run.
    assert ls.longest_losing_run([-1.0, 0.0, -1.0]) == 1
    assert ls.current_losing_run([-1.0, -1.0, 0.0]) == 0


# --------------------------------------------------------------- the plain draw vs the coin formula

def _schilling_mean(q, n):
    base = 1.0 / q
    return math.log(n * (1 - q), base) + 0.5772156649 / math.log(base) - 0.5


def test_plain_matches_the_coin_flip_formula():
    for q, pool in [(0.5, [-1.0, 1.0]),
                    (0.3, [-1.0] * 3 + [1.0] * 7),
                    (0.6, [-1.0] * 3 + [1.0] * 2)]:
        losses = [r < 0 for r in pool]
        runs = ls._plain_runs(losses, 100, 20000, random.Random(ls.SEED))
        mean = sum(runs) / len(runs)
        assert abs(mean - _schilling_mean(q, 100)) < 0.6, (q, mean, _schilling_mean(q, 100))


# --------------------------------------------------------------- plain vs block on clustering

def test_block_resample_is_longer_when_wins_and_losses_cluster():
    clustered = ([-1.0] * 5 + [1.0] * 5) * 4
    p = ls.project(clustered, n_trades=100, paths=4000)
    assert p["block"]["extreme"] > p["plain"]["extreme"]
    assert p["typical"] == max(p["plain"]["typical"], p["block"]["typical"])
    assert p["extreme"] == max(p["plain"]["extreme"], p["block"]["extreme"])


def test_determinism_with_seed():
    pool = _mix(40)
    assert ls.project(pool, n_trades=50) == ls.project(pool, n_trades=50)
    a = ls.streak_report(r_multiples=pool, source="backtest", risk_per_trade_usd=5.0)
    b = ls.streak_report(r_multiples=pool, source="backtest", risk_per_trade_usd=5.0)
    assert a == b


# --------------------------------------------------------------- choosing the pool

def test_choose_pool_fallback_order_and_minimum():
    live = _mix(25, 1)
    paper = _mix(25, 2)
    backtest = _mix(25, 3)
    assert ls.choose_pool(live, paper, backtest)["source"] == "live"
    assert ls.choose_pool([], paper, backtest)["source"] == "paper"
    assert ls.choose_pool([], [], backtest)["source"] == "backtest"
    # Fewer than the minimum (20) in a source falls through to the next.
    assert ls.choose_pool(_mix(12), paper, backtest)["source"] == "paper"
    assert ls.choose_pool([], [], _mix(10))["source"] is None


def test_the_current_run_is_left_out_of_what_is_normal():
    # 30 plausible trades ending on a win, then a 15-loss run the strategy is on now.
    thirty = _mix(30, 7)
    if thirty[-1] < 0:
        thirty[-1] = 1.0
    with_streak = thirty + [-1.0] * 15
    a = ls.choose_pool([], with_streak, [], current_source="paper")
    b = ls.choose_pool([], thirty, [], current_source="paper")
    assert a["source"] == "paper" and a["r"] == thirty        # the 15 ongoing losses are dropped
    assert a["r"] == b["r"]                                    # so the normal figure cannot change
    ra = ls.streak_report(r_multiples=a["r"], source="paper", current_run=15, current_source="paper",
                          worst_seen=a["worst_seen"])
    assert ra["past_normal"] is True                          # 15 in a row is past normal
    rb = ls.streak_report(r_multiples=b["r"], source="paper", current_run=0, current_source="paper",
                          worst_seen=b["worst_seen"])
    assert ra["normal_up_to"] == rb["normal_up_to"]           # same trades without the 15: same normal


def _closes(symbol, at_results, strategy="sample-trend"):
    """Live journal rows, $10 at risk each: one open and one close per ``(second, R)``."""
    rows = []
    for at, r in at_results:
        base = {"connection": "demo-exchange", "strategy": strategy, "symbol": symbol, "side": "long",
                "entry": 100.0, "qty": 1.0}
        rows += [{**base, "event": "opened", "at": at - 5, "stop": 90.0},
                 {**base, "event": "closed", "at": at, "pnl": 10.0 * r}]
    return rows


def _read(monkeypatch, rows, symbol=None, runs=(), **kw):
    from dashboard import state, trader
    monkeypatch.setattr(trader, "journal", lambda n: sorted(rows, key=lambda e: -e["at"]))   # newest first
    monkeypatch.setattr(state, "read_runs", lambda name: list(runs))
    return ls.for_strategy("sample-trend", symbol, {"limits": {}}, **{"include_paper": False, **kw})


MARKETS = ("ZEPHUSDT", "NODEUSDT", "GLIDUSDT")


def test_three_markets_with_four_fresh_losses_each_have_lost_twelve(monkeypatch):
    """Time order: ZEPH, NODE, GLID, ZEPH, NODE, GLID ... First 10 results each, a loss then a win
    in turn (30 in all, so no market ends on a loss), then 4 losses each: 12 losses in a row."""
    rows = []
    for k, m in enumerate(MARKETS):
        before = [(1000 + 100 * i + k * 10, -1.0 if i % 2 == 0 else 1.0) for i in range(10)]
        rows += _closes(m, before + [(5000 + 100 * i + k * 10, -1.0) for i in range(4)])
    rep = _read(monkeypatch, rows)
    assert rep["current_run"] == 12 and rep["current_source"] == "live"
    assert rep["current_market"] is None and rep["current_markets"] == 3
    # the pool is the same trades in the same order, less those 12: LLLWWW five times
    assert rep["source"] == "live" and rep["trades_used"] == 30 and rep["worst_seen"] == 12
    assert rep["past_normal"] is True
    assert "It has lost 12 in a row now (live, all 3 markets together), more than normal." in rep["says"]
    # one market by itself is counted by itself
    one = _read(monkeypatch, rows, "NODEUSDT")
    assert one["current_run"] == 4 and one["current_market"] == "NODEUSDT"


def test_a_win_on_another_market_ends_the_run(monkeypatch):
    # ZEPH lost its last 4, but NODE won between the 3rd and the 4th: the strategy has lost 1 in a row.
    rows = _closes("ZEPHUSDT", [(100, -1.0), (200, -1.0), (300, -1.0), (500, -1.0)]) + _closes("NODEUSDT", [(400, 1.0)])
    assert _read(monkeypatch, rows)["current_run"] == 1
    assert _read(monkeypatch, rows, "ZEPHUSDT")["current_run"] == 4


def test_the_worst_run_seen_does_not_join_markets_that_did_not_follow_each_other(monkeypatch):
    # Each market lost 3, then won, at different times. Market after market that would read as a
    # longer run where one ends and the next begins; in time order it is never more than 3.
    rows = []
    for k, m in enumerate(MARKETS):
        rows += _closes(m, [(1000 * k + 10 * i, 1.0 if i < 5 else -1.0) for i in range(8)])
    rows += _closes("ZEPHUSDT", [(990, 1.0)]) + _closes("GLIDUSDT", [(2990, 1.0)])
    assert _read(monkeypatch, rows)["worst_seen"] == 3


def test_paper_and_pooled_backtests_are_counted_in_time_order_too(monkeypatch):
    from dashboard import deployments, paper
    def trade(at, r, m):
        return {"r": r, "exit_ts": at, "exit_reason": "stop", "symbol": m}
    tracks = {m: [trade(100 * i + k, 1.0, m) for i in range(8)] + [trade(5000 + 100 * i + k, -1.0, m) for i in range(4)]
              for k, m in enumerate(MARKETS)}
    monkeypatch.setattr(deployments, "for_strategy", lambda s: [{"symbol": m, "mode": "paper"} for m in MARKETS])
    monkeypatch.setattr(paper, "track", lambda s, m, cfg, with_trades: {"closed": tracks[m]})
    rep = _read(monkeypatch, [], include_paper=True)
    assert rep["current_run"] == 12 and rep["current_source"] == "paper" and rep["trades_used"] == 24
    # a pooled backtest saved market after market: a loss last on one and first on the next are not a run
    run = {"n": 1, "symbols": list(MARKETS), "verdict": "pass", "trades": [
        trade(10_000 * i + k, -1.0 if i in (0, 9) else 1.0, m) for k, m in enumerate(MARKETS) for i in range(10)]}
    rep = _read(monkeypatch, [], runs=[run])
    assert rep["source"] == "backtest" and rep["worst_seen"] == 3        # the three first, or the three last


def test_current_run_from_live_then_paper():
    live, paper = [1.0, -1.0, -1.0], [-1.0]
    assert ls._current(live, paper) == (2, "live")
    assert ls._current([], paper) == (1, "paper")       # no live at all: paper gives it
    assert ls._current([1.0], paper) == (0, "live")     # live is not on a losing run: that is the answer
    assert ls._current([], []) == (None, None)


# --------------------------------------------------------------- the report

def test_not_enough_trades_says_so_with_the_count():
    rep = ls.streak_report(r_multiples=_mix(8), source="backtest", risk_per_trade_usd=5.0,
                           trades_available=8)
    assert rep["ok"] is False and "8 of 20" in rep["says"]
    none = ls.streak_report(r_multiples=[], source=None, risk_per_trade_usd=5.0)
    assert none["ok"] is False


def test_report_numbers_and_cost():
    pool = _mix(60, 5)
    rep = ls.streak_report(r_multiples=pool, source="backtest", risk_per_trade_usd=5.0)
    assert rep["ok"] is True and set(rep["horizons"]) == {"50", "100"}
    nloss = sum(1 for r in pool if r < 0)
    avg = sum(abs(r) for r in pool if r < 0) / nloss
    assert rep["avg_loss_r"] == round(avg, 2)
    assert rep["cost_usd"] == round(rep["normal_up_to"] * avg * 5.0, 2)
    assert "$5.00 limit a trade" in rep["says"]


def test_cost_flags_reaching_the_floor():
    pool = _mix(40, 9)
    near = ls.streak_report(r_multiples=pool, source="live", risk_per_trade_usd=5.0,
                            room_left_usd=5.0, current_run=2, current_source="live")
    assert near["reaches_floor"] is True and "reach the" in near["says"]
    far = ls.streak_report(r_multiples=pool, source="live", risk_per_trade_usd=5.0,
                           room_left_usd=100000.0, current_run=2)
    assert far["reaches_floor"] is False and far["current_run"] == 2


def test_no_risk_limit_still_reports_the_streak():
    rep = ls.streak_report(r_multiples=_mix(40, 3), source="backtest", risk_per_trade_usd=None)
    assert rep["ok"] is True and rep["cost_usd"] is None
    assert "typical" in rep["says"].lower() and "risk-per-trade limit" in rep["says"]


def test_the_sentence_says_the_run_now_and_whether_it_is_normal():
    pool = _mix(60, 5)
    kw = dict(r_multiples=pool, source="backtest", risk_per_trade_usd=5.0, current_source="live")
    past = ls.streak_report(**kw, current_run=40, current_market="ZEPHUSDT")
    assert past["past_normal"] is True
    assert "It has lost 40 in a row now (live, ZEPHUSDT), more than normal. Nothing was switched off." in past["says"]
    ok = ls.streak_report(**kw, current_run=2, current_market="ZEPHUSDT")
    assert ok["past_normal"] is False and "which is normal" in ok["says"]
    # too few trades to know what is normal: the run is still said
    few = ls.streak_report(r_multiples=[], source=None, trades_available=4, current_run=4,
                           current_source="live", current_market="ZEPHUSDT")
    assert few["ok"] is False and "4 of 20" in few["says"] and "lost 4 in a row now" in few["says"]


def test_the_backtest_used_is_the_one_of_this_market(monkeypatch):
    from dashboard import state
    def trades(rs):
        return [{"r": r, "exit_reason": "stop"} for r in rs]
    monkeypatch.setattr(state, "read_runs", lambda name: [
        {"n": 1, "symbols": ["ZEPHUSDT"], "verdict": "pass", "trades": trades([1.0, -1.0] * 15)},
        {"n": 2, "symbols": ["FERNUSDT"], "verdict": "pass", "trades": trades([-1.0] * 9 + [1.0] + [1.0, -1.0] * 10)}])
    rep = ls.for_strategy("sample-trend", "ZEPHUSDT", {"limits": {}}, include_paper=False)
    assert rep["source"] == "backtest" and rep["trades_used"] == 30 and rep["worst_seen"] == 1


# --------------------------------------------------------------- the row on the live page

@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_live_row_says_the_run_is_over_all_markets(monkeypatch):
    rows = []
    for k, m in enumerate(MARKETS):
        rows += _closes(m, [(1000 + 100 * i + k * 10, -1.0 if i % 2 == 0 else 1.0) for i in range(10)]
                        + [(5000 + 100 * i + k * 10, -1.0) for i in range(4)])
    src = (Path(__file__).resolve().parents[1] / "dashboard/static/detail.js").read_text()
    fn = src[src.index("function streakHover"):src.index("export {streakRow}")]
    def row(k):
        js = ("const isNum=v=>typeof v==='number'&&isFinite(v),esc=s=>String(s),fmtUsd=v=>'$'+v;"
              f"{fn};console.log(streakRow({json.dumps(k)}, true))")
        return subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    rep = _read(monkeypatch, rows)
    assert f"12 in a row now over all 3 markets, normal is up to {rep['normal_up_to']}<" in row(rep)
    assert "4 now, too few trades" in row(_read(monkeypatch, rows, "ZEPHUSDT"))
    assert "12 now over all 3 markets, too few trades" in row(_read(monkeypatch, [
        r for r in rows if r["at"] > 4000]))
