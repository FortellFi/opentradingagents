"""Offline tests for the normal-losing-streak report (dashboard/losing_streak.py).

Nothing here touches a venue or the network: the Monte Carlo is pure and the seed is fixed,
so every number below is exact for this implementation and the suite is deterministic.
"""
import math
import random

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


def test_current_run_from_live_then_paper_and_names_the_market():
    live = {"BTCUSDT": [1.0, -1.0, -1.0], "ETHUSDT": [1.0, -1.0, -1.0, -1.0, -1.0]}
    paper = {"SOLUSDT": [-1.0, -1.0]}
    # no symbol: the longest current live run wins, and its market is named
    run, src, mkt = ls._current(live, paper, None)
    assert (run, src, mkt) == (4, "live", "ETHUSDT")
    # a symbol pins the market, even a shorter run
    assert ls._current(live, paper, "BTCUSDT") == (2, "live", "BTCUSDT")
    # no live at all: paper gives it
    assert ls._current({}, paper, None) == (2, "paper", "SOLUSDT")
    assert ls._current({}, {}, None) == (None, None, None)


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
