"""Offline tests for dashboard/recent.py: the last 7 and 30 days beside the tested result.

No data source and no engine run. The windowing, the kind choice, the one "worse" check
(against the test's own trades), the honest-little-data states and every damaged-row path are pure given
their inputs, so these pin exact numbers. ``now`` is injected so the windows are deterministic.
"""
import random

import pytest

from dashboard import recent

NOW = 1_700_000_000.0
DAY = 86_400.0


def pt(days_ago, pnl, r=0.0):
    """A cleaned paper/real trade as recent.build expects: ts in seconds."""
    return {"ts": NOW - days_ago * DAY, "pnl": pnl, "r": r}


def raw_paper(days_ago, pnl, r=0.0, reason="target"):
    """A closed paper trade as the engine returns it: exit_ts in milliseconds."""
    return {"exit_ts": int((NOW - days_ago * DAY) * 1000), "pnl": pnl, "r": r, "exit_reason": reason}


TESTED = {"win_rate": 0.55, "avg_r": 0.30, "return_pct": 48.0, "trades": 40,
          "from_ts": int((NOW - 730 * DAY) * 1000), "to_ts": int(NOW * 1000)}


# --------------------------------------------------------------- paper windows

def test_paper_window_counts_only_trades_inside_it():
    paper = [pt(2, 120, 1.2), pt(5, -50, -0.5), pt(20, 80, 0.8)]
    out = recent.build(paper, 60.0, None, None, TESTED, now=NOW)
    w7, w30 = out["windows"]
    assert (w7["days"], w7["kind"], w7["trades"]) == (7, "paper", 2)
    assert w7["return_pct"] == pytest.approx(0.7)
    assert w7["wins"] == 1 and w30["trades"] == 3
    assert w30["return_pct"] == pytest.approx(1.5)
    assert out["kind_available"] == "paper"
    assert "On paper, last 7 days: 2 trades" in w7["says"]
    assert "10,000" in w7["basis"]


# --------------------------------------------------------------- real wins over paper

def test_real_wins_over_paper_when_live():
    paper = [pt(1, 500, 5.0), pt(10, 500, 5.0)]
    live = [pt(1, 30, 0.4), pt(3, -10, -0.2)]
    out = recent.build(paper, 60.0, live, 20.0, TESTED, now=NOW)
    for w in out["windows"]:
        assert w["kind"] == "real" and w["return_pct"] is None
    w7 = out["windows"][0]
    assert w7["net_pnl"] == pytest.approx(20.0) and w7["avg_r"] == pytest.approx(0.1)
    assert out["kind_available"] == "real" and "Live, last 7 days" in w7["says"]


def test_live_with_no_closed_trade_reads_as_live_not_paper():
    """A strategy that is live but has closed nothing reads as live ('no trades' or 'running'),
    never the paper number. live_run_days is set, so the kind is real even with no live trades."""
    paper = [pt(1, 100, 1.0)]
    out = recent.build(paper, 60.0, [], 40.0, TESTED, now=NOW)
    for w in out["windows"]:
        assert w["kind"] == "real" and w["status"] == "no_trades"
    out2 = recent.build(paper, 60.0, [], 3.0, TESTED, now=NOW)
    assert out2["windows"][0]["status"] == "too_young"
    assert "Live 3 days" in out2["windows"][0]["says"]


# ----------------------------------------------------- the paper side and the live side (Desk steps)

def test_paper_side_always_shows_paper_even_when_live():
    """The Desk Paper step shows paper always; the Live step shows live. So build carries both: a
    live strategy's paper side still reads from paper, and each side names its own kind."""
    paper = [pt(1, 500, 5.0), pt(10, 500, 5.0)]
    live = [pt(1, 30, 0.4), pt(3, -10, -0.2)]
    out = recent.build(paper, 60.0, live, 20.0, TESTED, now=NOW)
    # top level and the live side are real (real still wins for the strategy/detail pages)
    assert out["kind_available"] == "real" and out["live"]["kind_available"] == "real"
    assert out["live"]["windows"][0]["kind"] == "real"
    # the paper side is paper, with the paper trades, regardless of the strategy being live
    assert out["paper"]["kind_available"] == "paper"
    w7 = out["paper"]["windows"][0]
    assert w7["kind"] == "paper" and w7["trades"] == 1 and "On paper" in w7["says"]


def test_a_switched_off_row_with_a_real_trade_in_the_window_still_shows_live():
    """A row can be off yet have closed a real trade recently; that result is real and shows on the
    live side, with the run length starting at the oldest such trade."""
    paper = [pt(2, 40, 0.4)]
    live = [pt(1, 25, 0.5), pt(3, -5, -0.1)]
    out = recent.build(paper, 60.0, live, None, TESTED, now=NOW)   # live_run_days None: no ask/auto row
    assert out["live"]["kind_available"] == "real" and out["kind_available"] == "real"
    assert out["live"]["windows"][0]["net_pnl"] == pytest.approx(20.0)
    # a real trade only OUTSIDE the longest window does not revive the live side
    stale = recent.build(paper, 60.0, [pt(45, 25, 0.5)], None, TESTED, now=NOW)
    assert stale["kind_available"] == "paper" and stale["live"]["kind_available"] is None


# --------------------------------------------------------------- honest little data

def test_running_n_days_when_younger_than_window():
    out = recent.build([], 3.0, None, None, None, now=NOW)
    for w in out["windows"]:
        assert w["status"] == "too_young" and "3 days" in w["says"]


def test_no_trades_when_old_enough_but_quiet():
    out = recent.build([], 90.0, None, None, None, now=NOW)
    for w in out["windows"]:
        assert w["status"] == "no_trades" and w["return_pct"] is None


def test_covers_days_said_beside_the_number():
    """A run younger than 30 days but with trades says the window covers only that many days."""
    paper = [pt(1, 50, 0.5), pt(8, 30, 0.3)]
    out = recent.build(paper, 12.0, None, None, TESTED, now=NOW)
    w30 = out["windows"][1]
    assert w30["run_short"] is True and w30["covers_days"] == pytest.approx(12.0)
    assert "covers only the 12 days" in w30["says"]


def test_not_running_has_no_recent():
    out = recent.build([], None, None, None, None, now=NOW)
    assert out["kind_available"] is None
    assert all(w["status"] == "none" for w in out["windows"])


# --------------------------------------------------------------- the mark: against the test's own trades

STEADY = [0.5] * 24 + [-0.4] * 16                 # wins 60%, +0.14R a trade
SELDOM = [5.0] * 10 + [-1.0] * 40                 # wins 20%, +0.2R a trade: long runs of losses are normal


def judged(rs, tested_rs, pnl=10.0):
    window = [pt(i * 0.3, r * pnl, r) for i, r in enumerate(rs)]
    return recent.build(window, 60.0, None, None, {"win_rate": 0.5, "rs": tested_rs}, now=NOW)


def test_the_mark_catches_grown_losses_at_an_unchanged_win_rate():
    out = judged([0.5] * 6 + [-2.0] * 4, STEADY)      # still wins 60%, but the losses are five times as big
    w = out["windows"][0]
    assert w["worse"] is True and "Worse than the test led to expect" in w["says"]
    assert out["says"].startswith("Watch this one")


def test_a_strategy_that_wins_seldom_and_big_is_not_marked_for_a_normal_run_of_losses():
    w = judged([-1.0] * 9, SELDOM)["windows"][0]       # 9 losses in a row: about 1 in 8 at a 20% win rate
    assert w["worse"] is False and "this much bad luck is normal" in w["says"]
    assert judged([-1.0] * 9, STEADY)["windows"][0]["worse"] is True


def test_a_window_that_makes_money_is_not_marked_because_a_tiny_test_never_lost():
    out = judged([1.0, 1.0, 1.0, -0.4, 0.8, 1.0, -0.2, 1.0, 0.9], [1.0] * 8)      # the test: 8 trades, all won
    w = out["windows"][0]
    assert w["worse"] is False and w["verdict"] == "cannot_judge" and "too few trades to compare with (8" in w["says"]
    assert "within" not in out["says"]


def test_too_few_recent_trades_are_never_judged():
    w = judged([-3.0] * 7, STEADY)["windows"][0]
    assert w["worse"] is False and w["verdict"] == "cannot_judge" and "Too few trades to compare" in w["says"]
    w = recent.build([pt(i, -10, -1.0) for i in range(7)], 40.0, None, None, None, now=NOW)["windows"][0]
    assert w["worse"] is False and "No tested trades" in w["says"]


@pytest.mark.parametrize("tested_rs", [STEADY, SELDOM])
@pytest.mark.parametrize("n", [8, 14, 25])
def test_false_alarms_stay_near_1_in_100(tested_rs, n):
    rng = random.Random(7)
    low = recent._low(tuple(tested_rs), n)
    marked = sum(sum(rng.choices(tested_rs, k=n)) / n < low - 1e-9 for _ in range(4000)) / 4000
    assert marked <= 0.02
    assert recent._low(tuple(tested_rs), n) == low       # the same answer every time


def test_the_new_block_never_takes_the_name_the_card_uses_for_its_trades():
    """The Paper cards read ``recent`` as a list of trades: a block under that name broke the whole step."""
    from pathlib import Path
    js = (Path(recent.__file__).parent / "static" / "desk-v3.js").read_text()
    assert "recent: t.recent || []" in js and "t.last_days" in js
    for f in ("paper.py", "cli.py", "strategy_page.py"):
        src = (Path(recent.__file__).parent / f).read_text()
        assert '"last_days"' in src and '["recent"]' not in src and '"recent": recent_block' not in src


# --------------------------------------------------------------- the tested row

def test_tested_row_names_the_period_and_count():
    out = recent.build([pt(1, 30, 0.3)], 40.0, None, None, TESTED, now=NOW)
    t = out["tested"]
    assert t["period_days"] == pytest.approx(730.0)
    assert "2.0 years" in t["period_says"]
    assert "48.0% over 2.0 years" in t["says"] and "40 trades" in t["says"]
    assert "not 7 or 30 days" in t["says"]


def test_no_tested_row_without_a_run():
    assert recent.build([pt(1, 30, 0.3)], 40.0, None, None, None, now=NOW)["tested"] is None


# --------------------------------------------------------------- edges and damaged rows

def test_boundary_trade_lands_in_the_window():
    on_edge = {"ts": NOW - 7 * DAY, "pnl": 10, "r": 1.0}
    just_out = {"ts": NOW - 7 * DAY - 1, "pnl": 10, "r": 1.0}
    out = recent.build([on_edge, just_out], 60.0, None, None, None, now=NOW)
    assert out["windows"][0]["trades"] == 1


def test_clean_paper_drops_damaged_rows_and_the_open_trade():
    rows = [
        raw_paper(1, 40, 0.4),                                            # good
        {"pnl": 10, "r": 1.0, "exit_reason": "target"},                   # no time
        {"exit_ts": "oops", "pnl": 10, "r": 1.0, "exit_reason": "stop"},  # text time
        {"exit_ts": int(NOW * 1000), "pnl": None, "r": 0.0, "exit_reason": "stop"},
        {"exit_ts": int(NOW * 1000), "pnl": float("nan"), "r": 0.0, "exit_reason": "stop"},
        {"exit_ts": int(NOW * 1000), "pnl": 5, "r": 0.5, "exit_reason": "end"},  # open trade
    ]
    clean = recent._clean_paper(rows)
    assert len(clean) == 1 and clean[0]["pnl"] == 40.0


def test_damaged_rows_never_reach_the_count_or_win_rate():
    rows = [raw_paper(1, 40, 0.4),
            {"exit_ts": "oops", "pnl": 10, "r": 1.0, "exit_reason": "stop"},
            {"exit_ts": int((NOW - 1 * DAY) * 1000), "pnl": float("nan"), "r": 0.0, "exit_reason": "stop"}]
    out = recent.build(recent._clean_paper(rows), 30.0, None, None, None, now=NOW)
    w7 = out["windows"][0]
    assert w7["trades"] == 1 and w7["wins"] == 1 and w7["return_pct"] == pytest.approx(0.4)


def test_clean_live_drops_bad_trips_and_reads_r():
    class Trip:
        def __init__(self, **k):
            self.closed_at = k.get("closed_at"); self.pnl = k.get("pnl")
            self.entry = k.get("entry"); self.initial_stop = k.get("initial_stop"); self.qty = k.get("qty")
    good = Trip(closed_at=NOW - DAY, pnl=12.0, entry=100.0, initial_stop=90.0, qty=1.0)
    bad_time = Trip(closed_at="x", pnl=5.0, entry=100.0, initial_stop=90.0, qty=1.0)
    bad_pnl = Trip(closed_at=NOW, pnl=None, entry=100.0, initial_stop=90.0, qty=1.0)
    clean = recent._clean_live([good, bad_time, bad_pnl])
    assert len(clean) == 1 and clean[0]["pnl"] == 12.0 and clean[0]["r"] == pytest.approx(1.2)


# --------------------------------------------------------------- live run length

def test_live_run_days_uses_the_deployment_start_not_the_oldest_trade():
    """Run length comes from the live deployment's own start on the account trading now, never
    from a trade. A deployment tagged with an account other than the one trading now is skipped."""
    data = {"connections": {"demo-exchange": {"current": "acct-2"}},
            "accounts": {"acct-2": {"connection": "demo-exchange"}}, "changes": []}
    live = [{"venue": "demo-exchange", "account": "acct-2", "since": int(NOW - 40 * DAY), "approval": "ask"}]
    # the live run is the deployment's own start (40 days), not an older or newer trade
    assert recent._live_run_days(live, "ZEPHUSDT", data, NOW) == pytest.approx(40.0, abs=0.02)
    live2 = [{"venue": "demo-exchange", "account": "acct-2", "since": int(NOW - 4 * DAY), "approval": "auto"}]
    assert recent._live_run_days(live2, "ZEPHUSDT", data, NOW) == pytest.approx(4.0, abs=0.02)
    # a deployment tagged with an account that is not the one trading now does not count
    other = [{"venue": "demo-exchange", "account": "acct-1", "since": int(NOW - 7 * DAY), "approval": "ask"}]
    assert recent._live_run_days(other, "ZEPHUSDT", data, NOW) is None
    assert recent._live_run_days([], "ZEPHUSDT", data, NOW) is None


def test_a_switched_off_live_row_is_not_live():
    """A live row whose approval is off does not make the recent view read as live: without an
    ask/auto row and without a real trade, _live_run_days is None (so the caller shows paper)."""
    data = {"connections": {}, "accounts": {}, "changes": []}
    off = [{"venue": "demo-exchange", "account": "acct-2", "since": int(NOW - 40 * DAY), "approval": "off"}]
    assert recent._live_run_days(off, "ZEPHUSDT", data, NOW) is None
    # one ask row beside the off one still counts, from its own start
    mixed = off + [{"venue": "demo-exchange", "account": "acct-2", "since": int(NOW - 5 * DAY), "approval": "ask"}]
    assert recent._live_run_days(mixed, "ZEPHUSDT", data, NOW) == pytest.approx(5.0, abs=0.01)


# --------------------------------------------------------------- gather orchestration

def test_for_strategy_prefers_live(monkeypatch):
    from dashboard import deployments
    monkeypatch.setattr(deployments, "summary", lambda: [
        {"strategy": "sample-trend", "symbol": "ZEPHUSDT", "live": [{"venue": "demo-exchange", "since": int(NOW - 30 * DAY)}]}])
    ctx = {("sample-trend", "ZEPHUSDT"): {"tested": {"win_rate": 0.5, "avg_r": 0.2},
                                          "live_clean": [pt(1, 15, 0.3), pt(2, -5, -0.1)],
                                          "live_run_days": 30.0, "now": NOW}}
    monkeypatch.setattr(recent, "ctx_all", lambda rows, cfg, now=None: ctx)
    track = {"days": 50.0, "closed": [raw_paper(1, 999, 9.0)]}
    out = recent.for_strategy("sample-trend", "ZEPHUSDT", {}, paper_track=track, now=NOW)
    assert out["kind_available"] == "real"
    assert out["windows"][0]["net_pnl"] == pytest.approx(10.0)
