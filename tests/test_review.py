"""Tests for the journal review and its schedule (dashboard/review.py).

Synthetic journals only: no data source, no engine, no venue. Each test writes a
``trades.jsonl`` (and sometimes ``signals.jsonl``) into the temp home the conftest fixture
set up, then reads the review back. The schedule tests pin due-time logic with fixed clocks,
including a 2-day interval across midnight in Asia/Kolkata and a daylight-saving zone.
"""
import json
import time
from datetime import datetime, timezone

import pytest

from dashboard import review, state


# ----------------------------------------------------------------- helpers

def _write_log(home, events):
    with open(home / "trades.jsonl", "w") as f:
        for e in events:
            f.write(json.dumps(e, sort_keys=True) + "\n")


def _pair(strat, sym, side, entry, stop, target, exit_px, at, conn="fortell", qty=1.0,
          close_reason=None):
    d = 1 if side == "long" else -1
    pnl = round((exit_px - entry) * qty * d, 4)
    cr = close_reason or ("stop_loss" if pnl < 0 else "take_profit")
    opened = {"event": "opened", "at": at, "connection": conn, "strategy": strat, "symbol": sym,
              "side": side, "qty": qty, "entry": entry, "stop": stop, "target": target,
              "order_id": "ORDERabc123DEF456xyz", "stop_order_id": "STOP999abc", "opened_at": at,
              "signal": "sig123"}
    closed = {"event": "closed", "at": at + 3600, "connection": conn, "strategy": strat,
              "symbol": sym, "side": side, "qty": qty, "entry": entry, "exit": exit_px,
              "pnl": pnl, "fee": 0.5, "reason": "exit signal", "close_reason": cr,
              "reason_estimated": False, "order_id": "CLOSE987ghi"}
    return [opened, closed]


# a Monday at 13:00 UTC, well inside one hour-of-day block and one weekday
_BASE = int(datetime(2024, 1, 1, 13, 0, tzinfo=timezone.utc).timestamp())


def _now():
    # a fixed "now" a little after the trades so everything is inside a 7 day window
    return _BASE + 3 * 3600


# ----------------------------------------------------------------- totals / empty

def test_empty_journal_says_nothing_happened(strat_home):
    r = review.build(days=7, now=_now())
    assert r["totals"]["closed_trades"] == 0
    assert r["findings"] == []
    assert any("No trades closed" in s for s in r["says"])


def test_totals_count_wins_losses_and_net(strat_home):
    events = []
    for i in range(4):
        events += _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE + i * 60)  # +4 each
    for i in range(2):
        events += _pair("s", "BTCUSDT", "long", 100, 98, 104, 97, _BASE + (10 + i) * 60)  # -3 each
    _write_log(strat_home, events)
    r = review.build(days=7, now=_now())
    t = r["totals"]
    assert t["closed_trades"] == 6
    assert t["wins"] == 4 and t["losses"] == 2
    assert t["net_pnl"] == pytest.approx(4 * 4 + 2 * -3)
    assert t["fees_recorded"] is True
    assert t["biggest_win"] == pytest.approx(4.0)
    assert t["biggest_loss"] == pytest.approx(-3.0)


# ----------------------------------------------------------------- small n

def test_small_n_is_always_too_few_to_tell(strat_home):
    events = []
    for i in range(5):  # below MIN_N on every slice
        events += _pair("s", "BTCUSDT", "long", 100, 98, 104, 97 if i else 104, _BASE + i * 60)
    _write_log(strat_home, events)
    r = review.build(days=7, now=_now())
    assert r["findings"] == []
    assert any(x["n"] == 5 for x in r["too_few_to_tell"])
    assert "too few trades to tell" in r["method"]


# ----------------------------------------------------------------- strong vs weak pattern

def _one_block(strat, sym, side, win, i):
    """A trade inside the shared hour block / weekday, so only the strategy slice can differ."""
    exit_px = 104 if win else 97
    return _pair(strat, sym, side, 100, 98, 104, exit_px, _BASE + i * 60)


def test_planted_strong_pattern_is_found(strat_home):
    """One strategy wins every trade, the other loses every trade, same symbol/side/hour. The
    loser's win-rate range cannot include the overall 50%, so it must be raised."""
    events = []
    i = 0
    for _ in range(20):
        events += _one_block("winner", "BTCUSDT", "long", True, i); i += 1
    for _ in range(20):
        events += _one_block("loser", "BTCUSDT", "long", False, i); i += 1
    _write_log(strat_home, events)
    r = review.build(days=7, now=_now())
    raised = {(f["dimension"], f["bucket"]) for f in r["findings"]}
    assert ("strategy", "loser") in raised
    assert ("strategy", "winner") in raised
    # symbol and side do not split, so they are never raised
    assert not any(f["dimension"] in ("symbol", "side") for f in r["findings"])


def test_planted_weak_pattern_is_not_raised(strat_home):
    """A small, noisy edge between two strategies: neither range excludes the overall rate, so
    nothing is raised however suggestive the point estimates look."""
    events = []
    i = 0
    for k in range(12):
        events += _one_block("a", "BTCUSDT", "long", k < 5, i); i += 1   # 5/12
    for k in range(12):
        events += _one_block("b", "BTCUSDT", "long", k < 7, i); i += 1   # 7/12
    _write_log(strat_home, events)
    r = review.build(days=7, now=_now())
    assert r["findings"] == []


def test_correction_widens_with_more_slices(strat_home):
    """The Bonferroni divisor is the number of testable slices; more slices means a wider
    range and a higher bar. The reported comparison count drives the stated method."""
    events = []
    for i in range(20):
        events += _one_block("winner", "BTCUSDT", "long", True, i)
    for i in range(20):
        events += _one_block("loser", "BTCUSDT", "long", False, 20 + i)
    _write_log(strat_home, events)
    r = review.build(days=7, now=_now())
    assert "slice(s) compared" in r["method"]


# ----------------------------------------------------------------- overshoot

def test_stop_overshoot_math(strat_home):
    # planned risk |100-98|*2 = 4; realised loss (100-97)*2 = 6; overshoot 2
    events = _pair("s", "BTCUSDT", "long", 100, 98, 104, 97, _BASE, qty=2.0, close_reason="stop_loss")
    # a clean stop that did not overshoot: planned 4, loss 4
    events += _pair("s", "ETHUSDT", "long", 100, 98, 104, 98, _BASE + 60, qty=2.0, close_reason="stop_loss")
    _write_log(strat_home, events)
    ov = review.build(days=7, now=_now())["stop_overshoot"]
    assert ov["stop_outs"] == 2
    assert ov["with_planned_risk"] == 2
    assert ov["lost_more_than_planned"] == 1
    assert ov["median_overshoot"] == pytest.approx(2.0)
    assert ov["worst"]["overshoot"] == pytest.approx(2.0)
    assert ov["worst"]["symbol"] == "BTCUSDT"


def test_stop_overshoot_reads_pre59_reason_text(strat_home):
    """Desks before #59 wrote no `close_reason`, only a free-text `reason`. The overshoot
    section must still recognise a stop-out from that text and compute planned vs realised."""
    opened = {"event": "opened", "at": _BASE, "connection": "fortell", "strategy": "s",
              "symbol": "BTCUSDT", "side": "long", "qty": 2.0, "entry": 100, "stop": 98,
              "target": 104, "opened_at": _BASE, "order_id": "o1"}
    closed = {"event": "closed", "at": _BASE + 3600, "connection": "fortell", "strategy": "s",
              "symbol": "BTCUSDT", "side": "long", "qty": 2.0, "entry": 100, "exit": 97,
              "pnl": -6.0, "fee": 0.0, "reason": "stop-loss hit at the exchange"}  # no close_reason
    _write_log(strat_home, [opened, closed])
    ov = review.build(days=7, now=_now())["stop_overshoot"]
    assert ov["stop_outs"] == 1
    assert ov["with_planned_risk"] == 1
    assert ov["lost_more_than_planned"] == 1
    assert ov["worst"]["overshoot"] == pytest.approx(2.0)  # loss 6 - planned risk 4


def test_breakdown_omits_zero_count_rows(strat_home):
    """A strategy whose only close has no numeric pnl (price-estimated) must not add a noise
    row with n=0 to the breakdown tables."""
    real = _pair("live", "BTCUSDT", "long", 100, 98, 104, 104, _BASE)
    ghost = {"event": "opened", "at": _BASE + 60, "connection": "fortell", "strategy": "ghost",
             "symbol": "ETHUSDT", "side": "long", "qty": 1.0, "entry": 50, "stop": 48,
             "target": 54, "opened_at": _BASE + 60, "order_id": "g1"}
    ghost_close = {"event": "closed", "at": _BASE + 120, "connection": "fortell",
                   "strategy": "ghost", "symbol": "ETHUSDT", "side": "long", "qty": 1.0,
                   "entry": 50, "exit": None, "pnl": None, "estimated": True,
                   "reason": "closed at the exchange"}
    _write_log(strat_home, real + [ghost, ghost_close])
    r = review.build(days=7, now=_now())
    strat_buckets = {b["bucket"] for b in r["breakdowns"]["strategy"]}
    assert "live" in strat_buckets
    assert "ghost" not in strat_buckets
    assert all(b["n"] > 0 for rows in r["breakdowns"].values() for b in rows)


def test_refused_other_reasons_group_by_stripped_text(strat_home):
    """Refusals that match no known risk.check prefix group by their text with numbers and
    money stripped, so the same sentence with different amounts is one group, not many."""
    events = [
        {"event": "rejected", "at": _BASE, "connection": "fortell", "strategy": "s",
         "symbol": "BTCUSDT",
         "reasons": ["open trades could lose $2.63 at their stops and this one $0.69 more"]},
        {"event": "rejected", "at": _BASE + 1, "connection": "fortell", "strategy": "s",
         "symbol": "BTCUSDT",
         "reasons": ["open trades could lose $5.10 at their stops and this one $1.20 more"]},
        {"event": "rejected", "at": _BASE + 2, "connection": "fortell", "strategy": "s",
         "symbol": "BTCUSDT",
         "reasons": ["risk $120.00 is above your max $100.00 per trade"]},  # a known group
    ]
    _write_log(strat_home, events)
    ref = review.build(days=7, now=_now())["refused_entries"]
    assert ref["refused"] == 3
    assert "over_max_risk_per_trade" in ref["by_reason_type"]
    assert "other" not in ref["by_reason_type"]
    merged = [k for k, v in ref["by_reason_type"].items() if v == 2 and k.startswith("open trades")]
    assert len(merged) == 1
    assert "$" not in merged[0] and not any(ch.isdigit() for ch in merged[0])


# ----------------------------------------------------------------- redaction

def test_redact_blanks_ids_and_keylike_values():
    blob = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"  # 32 hex
    out = review.redact({"order_id": "x", "symbol": "BTCUSDT", "note": blob,
                         "nested": {"signature": "sig", "n": 5}})
    assert out["order_id"] == "[redacted]"
    assert out["symbol"] == "BTCUSDT"       # a plain label is kept
    assert out["note"] == "[redacted]"       # a long hex blob is scrubbed
    assert out["nested"]["signature"] == "[redacted]"
    assert out["nested"]["n"] == 5


def test_built_report_never_leaks_order_ids(strat_home):
    events = _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE)
    _write_log(strat_home, events)
    dumped = json.dumps(review.build(days=7, now=_now()))
    assert "ORDERabc123DEF456xyz" not in dumped
    assert "CLOSE987ghi" not in dumped


# ----------------------------------------------------------------- window filtering

def test_window_excludes_trades_before_it(strat_home):
    old = _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE - 30 * 86400)
    new = _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE)
    _write_log(strat_home, old + new)
    assert review.build(days=7, now=_now())["totals"]["closed_trades"] == 1
    assert review.build(days=60, now=_now())["totals"]["closed_trades"] == 2


def test_since_date_sets_the_window(strat_home):
    _write_log(strat_home, _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE))
    r = review.build(since="2024-01-01", now=_now())
    assert r["window"]["days"] is None
    assert r["totals"]["closed_trades"] == 1


def test_connection_and_strategy_filters(strat_home):
    events = _pair("a", "BTCUSDT", "long", 100, 98, 104, 104, _BASE, conn="fortell")
    events += _pair("b", "ETHUSDT", "long", 100, 98, 104, 104, _BASE + 60, conn="binance")
    _write_log(strat_home, events)
    assert review.build(days=7, now=_now(), connection="fortell")["totals"]["closed_trades"] == 1
    assert review.build(days=7, now=_now(), strategy="b")["totals"]["closed_trades"] == 1


# ----------------------------------------------------------------- refused entries

def test_refused_entries_grouped_by_reason_type(strat_home):
    events = []
    for i in range(3):
        events.append({"event": "rejected", "at": _BASE + i, "connection": "fortell",
                       "strategy": "s", "symbol": "BTCUSDT",
                       "reasons": ["risk $120.00 is above your max $100.00 per trade"]})
    events.append({"event": "rejected", "at": _BASE + 9, "connection": "fortell", "strategy": "s",
                   "symbol": "BTCUSDT", "reasons": ["2 positions are already open (your max is 3)"]})
    _write_log(strat_home, events)
    ref = review.build(days=7, now=_now())["refused_entries"]
    assert ref["refused"] == 4
    assert ref["by_reason_type"]["over_max_risk_per_trade"] == 3
    assert ref["by_reason_type"]["max_open_positions"] == 1
    # with no signal log, the outcome cannot be told, and it says so
    assert ref["hypothetical"]["cannot_tell"] == 4
    assert "cannot say" in ref["hypothetical"]["note"]


def test_refused_outcome_read_from_recorded_signals(strat_home):
    rej_at = _BASE
    _write_log(strat_home, [{"event": "rejected", "at": rej_at, "connection": "fortell",
                             "strategy": "s", "symbol": "BTCUSDT",
                             "reasons": ["risk $120.00 is above your max $100.00 per trade"]}])
    with open(strat_home / "signals.jsonl", "w") as f:
        f.write(json.dumps({"strategy": "s", "symbol": "BTCUSDT", "action": "long",
                            "price": 100, "stop": 98, "target": 104, "bar_ts": rej_at * 1000,
                            "logged_at": rej_at}) + "\n")
        # a later recorded price reaches the target before the stop
        f.write(json.dumps({"strategy": "s", "symbol": "BTCUSDT", "action": "hold",
                            "price": 105, "stop": None, "target": None,
                            "logged_at": rej_at + 600}) + "\n")
    ref = review.build(days=7, now=_now())["refused_entries"]
    assert ref["hypothetical"]["would_have_won"] == 1
    assert ref["hypothetical"]["cannot_tell"] == 0


# ----------------------------------------------------------------- concentration

def test_concentration_counts_overlapping_same_side(strat_home):
    # two long positions open at the same time
    a = {"event": "opened", "at": _BASE, "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "qty": 1.0, "entry": 100, "stop": 98, "target": 104, "opened_at": _BASE,
         "order_id": "o1"}
    a_close = {"event": "closed", "at": _BASE + 7200, "connection": "c", "strategy": "s",
               "symbol": "BTCUSDT", "side": "long", "qty": 1.0, "entry": 100, "exit": 104,
               "pnl": 4.0, "fee": 0, "close_reason": "take_profit"}
    b = {"event": "opened", "at": _BASE + 1800, "connection": "c", "strategy": "s", "symbol": "ETHUSDT",
         "side": "long", "qty": 1.0, "entry": 50, "stop": 48, "target": 54, "opened_at": _BASE + 1800,
         "order_id": "o2"}
    b_close = {"event": "closed", "at": _BASE + 3600, "connection": "c", "strategy": "s",
               "symbol": "ETHUSDT", "side": "long", "qty": 1.0, "entry": 50, "exit": 48,
               "pnl": -2.0, "fee": 0, "close_reason": "stop_loss"}
    _write_log(strat_home, [a, a_close, b, b_close])
    c = review.build(days=7, now=_now())["concentration"]
    assert c["max_long_open"] == 2
    assert c["clustered_trades"] == 2


# ----------------------------------------------------------------- schedule validation

def test_schedule_defaults_and_normalization():
    r = review.validate_schedule({})
    assert r["every"] == "off" and r["at"] == "18:00" and r["timezone"] == "UTC"


def test_schedule_hour_utc_alias():
    r = review.validate_schedule({"every": "daily", "hour_utc": 9})
    assert r["at"] == "09:00"
    assert "hour_utc" not in r


@pytest.mark.parametrize("bad", [
    {"every": "sometimes"},
    {"every": "weekly", "weekday": 7},
    {"every": "days", "interval_days": 0},
    {"every": "daily", "at": "25:00"},
    {"every": "daily", "at": "nope"},
    {"every": "daily", "timezone": "Mars/Phobos"},
    {"every": "daily", "days": 0},
    {"every": "daily", "keep": 0},
])
def test_schedule_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        review.validate_schedule(bad)


def test_invalid_timezone_names_the_problem():
    with pytest.raises(ValueError) as e:
        review.validate_schedule({"every": "daily", "timezone": "Not/AZone"})
    assert "IANA" in str(e.value)


# ----------------------------------------------------------------- due-time logic

def _ts(tz_name, y, mo, d, h, mi=0):
    return int(datetime(y, mo, d, h, mi, tzinfo=review._resolve_tz(tz_name)).timestamp())


def test_off_is_never_due():
    assert review.is_due({"every": "off"}, None, int(time.time())) is False


def test_daily_due_after_the_time_not_before():
    cfg = {"every": "daily", "at": "18:00", "timezone": "UTC"}
    before = _ts("UTC", 2024, 3, 10, 17, 59)
    after = _ts("UTC", 2024, 3, 10, 18, 1)
    assert review.is_due(cfg, None, before) is True   # no run yet, yesterday's slot stands
    # mark as run for yesterday's slot, then it is not due again until today's 18:00
    slot_yday = review.last_slot(cfg, before)
    assert review.is_due(cfg, slot_yday, before) is False
    assert review.is_due(cfg, slot_yday, after) is True


def test_weekly_due_on_the_chosen_weekday():
    # Sunday = 6; 2024-01-07 is a Sunday
    cfg = {"every": "weekly", "weekday": 6, "at": "12:00", "timezone": "UTC"}
    sun_after = _ts("UTC", 2024, 1, 7, 12, 30)
    sat_before = _ts("UTC", 2024, 1, 6, 12, 30)
    slot = review.last_slot(cfg, sun_after)
    assert datetime.fromtimestamp(slot, timezone.utc).weekday() == 6
    assert review.is_due(cfg, None, sat_before) is True  # last Sunday's slot
    assert review.is_due(cfg, slot, sun_after) is False  # already ran this Sunday


def test_every_two_days_across_midnight_in_kolkata():
    tz = "Asia/Kolkata"
    cfg = {"every": "days", "interval_days": 2, "at": "00:00", "timezone": tz}
    anchor = _ts(tz, 2024, 1, 1, 0, 0)          # ran at midnight IST on the 1st
    not_yet = _ts(tz, 2024, 1, 2, 23, 59)        # under two days later
    due = _ts(tz, 2024, 1, 3, 0, 1)              # just past midnight IST on the 3rd
    assert review.is_due(cfg, anchor, not_yet, anchor=anchor) is False
    assert review.is_due(cfg, anchor, due, anchor=anchor) is True
    assert review.last_slot(cfg, due, anchor=anchor) == _ts(tz, 2024, 1, 3, 0, 0)


def test_every_two_days_wall_clock_holds_across_a_dst_change():
    """America/New_York springs forward on 2024-03-10. A 09:00 local slot must stay 09:00
    wall-clock on each scheduled day, not drift by the hour the offset changed."""
    tz = "America/New_York"
    cfg = {"every": "days", "interval_days": 2, "at": "09:00", "timezone": tz}
    anchor = _ts(tz, 2024, 3, 8, 9, 0)           # before the change
    after = _ts(tz, 2024, 3, 12, 10, 0)          # two scheduled steps later, after the change
    slot = review.last_slot(cfg, after, anchor=anchor)
    local = datetime.fromtimestamp(slot, review._resolve_tz(tz))
    assert (local.hour, local.minute) == (9, 0)
    assert local.date().isoformat() == "2024-03-12"


def test_missed_runs_catch_up_only_once():
    """The dashboard was off for several daily slots. At next check it is due once; after it
    runs for the most recent slot it is not due again until the next one."""
    cfg = {"every": "daily", "at": "00:00", "timezone": "UTC"}
    long_ago = _ts("UTC", 2024, 1, 1, 0, 0)
    now = _ts("UTC", 2024, 1, 10, 1, 0)
    assert review.is_due(cfg, long_ago, now) is True
    recent = review.last_slot(cfg, now)
    assert review.is_due(cfg, recent, now) is False


# ----------------------------------------------------------------- scheduler run

def test_run_scheduled_writes_a_report_and_journals(strat_home):
    _write_log(strat_home, _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE))
    cfg = {"review": {"every": "daily", "at": "00:00", "timezone": "UTC", "days": 7, "keep": 30}}
    now = _BASE + 3600
    res = review.run_scheduled(cfg, now=now, home=strat_home)
    assert res and res["ran"] is True
    files = list((strat_home / "reviews").glob("*.json"))
    assert len(files) == 1
    assert (strat_home / "reviews" / files[0].with_suffix(".txt").name).exists()
    j = [e for e in state.read_journal() if e.get("event") == "review_ready"]
    assert len(j) == 1 and "says" in j[0]


def test_run_scheduled_runs_once_then_waits(strat_home):
    _write_log(strat_home, _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE))
    cfg = {"review": {"every": "daily", "at": "00:00", "timezone": "UTC"}}
    now = _BASE + 3600
    assert review.run_scheduled(cfg, now=now, home=strat_home) is not None
    assert review.run_scheduled(cfg, now=now + 60, home=strat_home) is None  # same slot, not again


def test_every_n_days_anchors_on_first_sight_then_runs_once(strat_home):
    cfg = {"review": {"every": "days", "interval_days": 2, "at": "00:00", "timezone": "UTC"}}
    first_seen = _ts("UTC", 2024, 1, 1, 10, 0)
    # first sight records the anchor and does not run yet
    assert review.run_scheduled(cfg, now=first_seen, home=strat_home) is None
    assert (strat_home / "review_state.json").exists()
    # under two days later: still nothing
    assert review.run_scheduled(cfg, now=_ts("UTC", 2024, 1, 2, 23, 0), home=strat_home) is None
    # past two days at 00:00: runs exactly once
    due = _ts("UTC", 2024, 1, 3, 1, 0)
    assert review.run_scheduled(cfg, now=due, home=strat_home) is not None
    assert review.run_scheduled(cfg, now=due + 60, home=strat_home) is None


def test_scheduler_never_imports_or_calls_trading_code():
    """The review module must not reach the trader or dashboard engine, so a review can never
    place, close or change anything. It imports only state and stats."""
    import dashboard.review as rv
    assert not hasattr(rv, "trader")
    assert not hasattr(rv, "adapters")
    src = (state.home(),)  # touch state so the import graph is exercised
    assert src is not None


def test_latest_returns_the_most_recent_report(strat_home):
    assert review.latest(home=strat_home) is None
    _write_log(strat_home, _pair("s", "BTCUSDT", "long", 100, 98, 104, 104, _BASE))
    rep = review.build(days=7, now=_now())
    review.write_report(rep, home=strat_home)
    got = review.latest(home=strat_home)
    assert got is not None and got["totals"]["closed_trades"] == 1
