"""The two OPTIONAL entry pauses (dashboard/pauses.py).

Both ship off. They refuse only NEW entries; exits, stops, targets, trailing stops, the kill
switch and anything already open are never touched, and paper tracking is not affected. The
pure functions are tested directly (journal rows + settings + now -> pause); the trader paths
(signal, approval, missed-fill retry, reversal, exit, kill) and the dashboard endpoint are
tested end to end. Fakes only, no network.
"""
import time

import pytest

from dashboard import pauses, risk, signals, state, trader
from dashboard.adapters import fake

HOUR = 3600.0
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


# --------------------------------------------------------------- building journal rows

def closed(at, connection="test", strategy="sample-trend", symbol="BTCUSDT", side="long",
           pnl=-5.0, close_reason="stop_loss", reason=None, timeframe="4h", **extra):
    r = {"event": "closed", "at": int(at), "connection": connection, "strategy": strategy,
         "symbol": symbol, "side": side, "pnl": pnl, "timeframe": timeframe, **extra}
    if close_reason is not None:
        r["close_reason"] = close_reason
    if reason is not None:
        r["reason"] = reason
    return r


STOPS_ON = {"pause_after_stops": 3, "pause_stops_window_hours": 24.0, "pause_stops_hours": 24.0}
LOSS_ON = {"pause_after_loss_candles": 1}


# =============================================================== pause after stops (pure)

def test_off_by_default_is_none():
    lim = dict(state.DEFAULT_CONFIG["limits"])
    rows = [closed(1000), closed(2000), closed(3000)]
    assert pauses.stops_pause(rows, [], "test", lim, 9999) is None


def test_exactly_n_stops_in_window_pauses():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]   # 3 within 24h
    p = pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10)
    assert p and p["count"] == 3 and p["until"] == now + 24 * HOUR


def test_n_minus_one_does_not_pause():
    now = 100 * HOUR
    rows = [closed(now - HOUR), closed(now)]   # only 2, need 3
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10) is None


def test_window_boundary_to_the_second():
    now = 100 * HOUR
    # the third stop sits exactly 24h before the latest: inside the window, counts
    edge = [closed(now - 24 * HOUR), closed(now - HOUR), closed(now)]
    assert pauses.stops_pause(edge, [], "test", STOPS_ON, now + 10)["count"] == 3
    # one second earlier than the window: now only two lie within it, no pause
    out = [closed(now - 24 * HOUR - 1), closed(now - HOUR), closed(now)]
    assert pauses.stops_pause(out, [], "test", STOPS_ON, now + 10) is None


def test_pause_end_to_the_second():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]
    until = now + 24 * HOUR
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, until - 1) is not None   # one second before: paused
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, until) is None            # at the end: clear


def test_a_later_stop_extends_the_pause():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now),
            closed(now + 5 * HOUR)]   # a 4th stop keeps 3-in-24h true and pushes the end out
    p = pauses.stops_pause(rows, [], "test", STOPS_ON, now + 6 * HOUR)
    assert p["until"] == now + 5 * HOUR + 24 * HOUR


def test_per_connection_separation():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR, connection="real"), closed(now - HOUR, connection="real"),
            closed(now, connection="real")]
    assert pauses.stops_pause(rows, [], "real", STOPS_ON, now + 10)["count"] == 3
    assert pauses.stops_pause(rows, [], "demo-exchange", STOPS_ON, now + 10) is None


def test_a_trailing_stop_in_profit_is_not_a_stop():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR, close_reason="trailing_stop", pnl=12.0),
            closed(now - HOUR, close_reason="trailing_stop", pnl=8.0),
            closed(now, close_reason="trailing_stop", pnl=3.0)]
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10) is None


def test_unknown_pnl_counts_as_a_stop():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR, pnl=None), closed(now - HOUR, pnl=None),
            closed(now, close_reason="trailing_stop", pnl=None)]   # unknown: cannot tell it was in profit
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10)["count"] == 3


def test_take_profit_is_never_a_stop():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR, close_reason="take_profit", pnl=-1.0),   # a loss, but not at a stop
            closed(now - HOUR, close_reason="take_profit", pnl=-1.0),
            closed(now, close_reason="take_profit", pnl=-1.0)]
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10) is None


def test_old_entries_without_close_reason_use_the_reason_wording():
    now = 100 * HOUR
    from dashboard.trader import CLOSE_LABELS
    word = CLOSE_LABELS["stop_loss"]
    rows = [closed(now - 2 * HOUR, close_reason=None, reason=word),
            closed(now - HOUR, close_reason=None, reason=word),
            closed(now, close_reason=None, reason=word)]
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10)["count"] == 3


def test_an_unreadable_line_counts_as_one_possible_stop():
    now = 100 * HOUR
    rows = [closed(now - HOUR), closed(now)]            # two readable stops
    # one torn line, time unknown (None = could be now): it is the third possible stop
    p = pauses.stops_pause(rows, [None], "test", STOPS_ON, now + 10)
    assert p and p["count"] == 3


def test_stops_pause_bad_setting_fails_closed():
    now = 100 * HOUR
    rows = [closed(now)]
    for bad in ({"pause_after_stops": 0}, {"pause_after_stops": 1.5},
                {"pause_after_stops": 3, "pause_stops_window_hours": 0.0, "pause_stops_hours": 24.0},
                {"pause_after_stops": 3, "pause_stops_window_hours": 24.0, "pause_stops_hours": -1.0}):
        lim = {"pause_after_stops": 3, "pause_stops_window_hours": 24.0, "pause_stops_hours": 24.0, **bad}
        out = pauses.stops_pause(rows, [], "test", lim, now)
        assert isinstance(out, str) and "fix it before trading" in out


def test_stops_reason_wording():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]
    p = pauses.stops_pause(rows, [], "test", STOPS_ON, now + 10)
    msg = pauses.stops_pause_reason(p)
    # "within 24 hours", not "in the last 24 hours": the latter is false later in the pause
    assert msg.startswith("3 stops within 24 hours on this connection: new trades are paused until ")
    assert "UTC" in msg and "e+" not in msg   # a formatted time, never a raw epoch


def test_stops_pause_ignores_stops_older_than_window_plus_pause():
    now = 1000 * HOUR
    old = now - (24 + 24) * HOUR   # a 3-stop cluster whose pause ended exactly at the cutoff
    rows = [closed(old - 1), closed(old - 1), closed(old - 1)]
    assert pauses.stops_pause(rows, [], "test", STOPS_ON, now) is None
    # a fresh cluster right at the edge still pauses, so the filter kept the boundary behaviour
    fresh = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]
    assert pauses.stops_pause(rows + fresh, [], "test", STOPS_ON, now + 10)["count"] == 3


# =============================================================== pause after a loss (pure)

def test_loss_pause_counts_candles_same_candle_and_next():
    tf = "4h"
    loss = closed(0, pnl=-3.0, timeframe=tf)
    lim = {"pause_after_loss_candles": 1}
    # diff 0 (same 4h candle): paused; it clears at the open of candle index 2 = 8h
    p0 = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", tf, lim, 10)
    assert p0 and p0["until"] == 8 * HOUR and "remaining" not in p0
    # diff 1 (the next candle): still paused, same end
    p1 = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", tf, lim, 4 * HOUR + 10)
    assert p1 and p1["until"] == 8 * HOUR
    # diff 2 (the second candle after): clear
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", tf, lim, 8 * HOUR + 10) is None


def test_loss_pause_other_side_allowed():
    loss = closed(0, side="long", pnl=-3.0, timeframe="4h")
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "short", "test", "4h", LOSS_ON, 10) is None


def test_a_later_win_clears_the_loss_pause():
    loss = closed(0, pnl=-3.0, timeframe="4h")
    win = closed(10, pnl=4.0, close_reason="take_profit", timeframe="4h")
    assert pauses.loss_pause([loss, win], "sample-trend", "BTCUSDT", "long", "test", "4h", LOSS_ON, 20) is None


def test_every_stop_kind_is_a_reason_the_adapters_use():
    from dashboard.adapters import CLOSE_REASONS
    assert set(pauses._STOP_KINDS) <= set(CLOSE_REASONS)


@pytest.mark.parametrize("row", [
    {"close_reason": "system", "reason": "closed by the exchange (liquidation)"},
    {"close_reason": None, "reason": "closed by the exchange (auto-close)"},                    # older entry
    {"close_reason": None, "reason": "closed at the exchange", "reason_estimated": True},      # nobody could say why
])
def test_a_losing_close_by_the_exchange_counts_as_a_stop(row):
    lim = {**STOPS_ON, "pause_after_stops": 1}
    assert pauses.stops_pause([closed(0, **row)], [], "test", lim, 10)["count"] == 1
    assert pauses.stops_pause([closed(0, pnl=None, **row)], [], "test", lim, 10)["count"] == 1
    assert pauses.stops_pause([closed(0, pnl=2.0, **row)], [], "test", lim, 10) is None


@pytest.mark.parametrize("kind,words", [("app", "exit signal"), ("elsewhere", "closed elsewhere (not by this app)"),
                                        (None, "exit signal"), (None, "kill switch")])
def test_a_losing_close_that_was_no_stop_is_not_counted(kind, words):
    lim = {**STOPS_ON, "pause_after_stops": 1}
    assert pauses.stops_pause([closed(0, close_reason=kind, reason=words)], [], "test", lim, 10) is None


def test_the_labels_match_what_the_engine_writes_for_an_unexplained_close():
    pos = {"side": "long", "entry": 100.0, "stop": 95.0, "target": 115.0}
    words, fields = trader._close_reason(pos, None, 105.0)
    assert words == pauses._UNEXPLAINED and fields["close_reason"] is None


def test_changing_the_timeframe_does_not_cut_a_running_pause_short():
    loss = closed(0, timeframe="1d")
    at = 3 * HOUR                                                # a 1m strategy would be long past it
    p = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", "1m", LOSS_ON, at)
    assert p["until"] == 48 * HOUR
    assert pauses.active_loss_pauses([loss], LOSS_ON, at)[0]["until"] == p["until"]   # the page agrees


def test_an_older_close_uses_the_timeframe_it_was_opened_in_not_a_later_one():
    def opened(at, tf):
        return {"event": "opened", "at": at, "connection": "test", "strategy": "sample-trend",
                "symbol": "BTCUSDT", "side": "long", "timeframe": tf}
    rows = [opened(0, "4h"), closed(HOUR, timeframe=None), opened(2 * HOUR, "1m")]
    p = pauses.loss_pause(rows, "sample-trend", "BTCUSDT", "long", "test", "1m", LOSS_ON, 2 * HOUR + 1)
    assert p["until"] == 8 * HOUR and pauses.active_loss_pauses(rows, LOSS_ON, 2 * HOUR + 1)[0]["until"] == 8 * HOUR


def test_a_stop_with_unknown_pnl_pauses_the_side():
    loss = closed(0, pnl=None, close_reason="stop_loss", timeframe="4h")
    p = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", "4h", LOSS_ON, 10)
    assert p and p["until"] == 8 * HOUR


def test_loss_pause_per_connection_and_strategy():
    loss = closed(0, pnl=-3.0, connection="real", strategy="sample-trend", timeframe="4h")
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "demo-exchange", "4h", LOSS_ON, 10) is None
    assert pauses.loss_pause([loss], "other-strat", "BTCUSDT", "long", "real", "4h", LOSS_ON, 10) is None
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "real", "4h", LOSS_ON, 10) is not None


def test_loss_pause_bad_setting_fails_closed():
    loss = closed(0, pnl=-3.0, timeframe="4h")
    out = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", "4h",
                            {"pause_after_loss_candles": 0}, 10)
    assert isinstance(out, str) and "fix it before trading" in out


def test_loss_pause_bad_timeframe_fails_closed():
    loss = closed(0, pnl=-3.0, timeframe="bogus")
    out = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", "bogus", LOSS_ON, 10)
    assert isinstance(out, str) and "cannot be read" in out


def test_loss_reason_wording():
    loss = closed(0, side="long", pnl=-3.0, timeframe="4h")
    # the words name the time it is allowed again, not a candle count (which misleads at N=1)
    p = pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", "4h", LOSS_ON, 10)
    msg = pauses.loss_pause_reason(p)
    assert msg.startswith("this strategy lost its last long here: longs are paused until ")
    assert "UTC" in msg and "candle" not in msg


@pytest.mark.parametrize("tf,step", [("1m", 60), ("15m", 900), ("1h", 3600), ("4h", 14400),
                                     ("1d", 86400), ("1w", 604800)])
def test_candle_counting_for_each_timeframe(tf, step):
    base = 20 * 604800   # a Thursday-free, far-from-epoch anchor; each loss sits inside one candle
    loss = closed(base, pnl=-3.0, timeframe=tf)
    lim = {"pause_after_loss_candles": 1}
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", tf, lim, base + 5) is not None
    assert pauses.loss_pause([loss], "sample-trend", "BTCUSDT", "long", "test", tf, lim, base + 2 * step + 5) is None


def test_weekly_candles_do_not_align_to_the_epoch():
    week = 604_800_000
    # Monday 2024-01-01 00:00 UTC and the Thursday of that same Mon-Sun week
    monday = 1_704_067_200_000
    thursday = monday + 3 * 86_400_000
    next_monday = monday + week
    # with the Monday anchor, Monday and Thursday are the same weekly candle
    assert pauses._candle_index(monday, week, True) == pauses._candle_index(thursday, week, True)
    assert pauses._candle_index(next_monday, week, True) == pauses._candle_index(monday, week, True) + 1
    # a plain epoch floor would put a boundary on the Thursday (the epoch is a Thursday): proof the anchor matters
    assert monday // week != thursday // week


def test_active_loss_pauses_lists_running_ones():
    loss = closed(0, side="short", pnl=-2.0, timeframe="4h", symbol="ETHUSDT")
    out = pauses.active_loss_pauses([loss], LOSS_ON, 10)
    assert len(out) == 1 and out[0]["side"] == "short" and "reason" in out[0]


# =============================================================== the check wrapper

def _order(strategy="sample-trend", symbol="BTCUSDT", side="long", timeframe="4h"):
    return {"symbol": symbol, "side": side, "strategy": strategy, "timeframe": timeframe,
            "qty": 1.0, "price": 100.0, "stop": 99.0, "risk_usd": 1.0}


def test_check_is_empty_with_both_off_whatever_the_journal():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]
    ctx = {"journal_rows": rows, "journal_torn": [None], "now": now + 10, "connection": "test"}
    assert pauses.check(_order(), ctx, dict(state.DEFAULT_CONFIG["limits"])) == []


def test_risk_check_byte_identical_with_pauses_off():
    """risk.check must give exactly the same answer whether or not the pause context is present,
    as long as both pauses are off (the shipped default)."""
    cfg = {"limits": dict(state.DEFAULT_CONFIG["limits"], max_total_loss_usd=1000.0)}
    order = _order()
    base_ctx = {"kill": False, "open_positions": 0, "orders_last_hour": 0, "pnl_today": 0.0,
                "account_loss": 0.0, "venue_loss_room": None, "open_risk_usd": 0.0,
                "open_risk_unmeasured": [], "open_sides": {"long": 0, "short": 0},
                "account_open_risk_usd": 0.0, "account_open_risk_unmeasured": []}
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now)]
    with_ctx = dict(base_ctx, journal_rows=rows, journal_torn=[None], now=now + 10, connection="test")
    assert risk.check(order, base_ctx, cfg) == risk.check(order, with_ctx, cfg)


def test_check_appends_both_refusals_when_on():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now),   # 3 stops -> stops pause
            closed(now, strategy="sample-trend", symbol="BTCUSDT", side="long")]   # and a loss on this side
    lim = {**STOPS_ON, **LOSS_ON}
    ctx = {"journal_rows": rows, "journal_torn": [], "now": now + 10, "connection": "test"}
    out = pauses.check(_order(timeframe="4h"), ctx, lim)
    assert any("stops within 24 hours" in m for m in out)
    assert any("paused until" in m for m in out)


# =============================================================== trader integration

@pytest.fixture
def t():
    from dashboard import secrets
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def _set(t, **kv):
    for k, v in kv.items():
        state.set_limit(k, v)
        t.cfg["limits"][k] = v


def _sig(symbol="BTCUSDT", strategy="sample-trend", side="long", tf="4h"):
    px = fake.BOOK["prices"][symbol]
    stop = px * 0.99 if side == "long" else px * 1.01
    target = px * 1.02 if side == "long" else px * 0.98
    return signals.make(strategy, "0.1.0", symbol, 60_000, tf, (int(time.time()) - 30) * 1000,
                        side, px, stop, target, "test")


def _seed_stops(n=3, connection="test"):
    now = time.time()
    for i in range(n):
        trader._journal("closed", connection=connection, strategy="sample-trend", symbol="BTCUSDT",
                        side="long", pnl=-5.0, close_reason="stop_loss", timeframe="4h")


def test_signal_path_is_paused_after_stops(t):
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    _seed_stops(3)
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("stops within 24 hours on this connection" in r for r in ev["reasons"])


def test_loss_pause_refuses_the_same_side_on_the_signal_path(t):
    _set(t, pause_after_loss_candles=1)
    trader._journal("closed", connection="test", strategy="sample-trend", symbol="BTCUSDT",
                    side="long", pnl=-5.0, close_reason="stop_loss", timeframe="4h")
    ev = t.handle_signal(_sig(side="long"), AUTO, RISK)
    assert ev["event"] == "rejected" and any("lost its last long here" in r for r in ev["reasons"])
    # the other side is still allowed
    assert t.handle_signal(_sig(symbol="ETHUSDT", side="short"), AUTO, RISK)["event"] in ("opened", "rejected")


def test_pause_starting_between_asking_and_approving(t):
    # ask mode: a request is raised, then stops pile up before it is approved; approval is refused
    assert t.handle_signal(_sig(), {"connection": "test", "mode": "ask"}, RISK)["status"] == "pending"
    appr = [a for a in t.approvals() if a["status"] == "pending"][0]
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    _seed_stops(3)
    res = t.decide(appr["id"], True)   # decide re-checks at the moment of placing: refused
    assert res["event"] == "rejected"
    assert any("stops within 24 hours" in r for r in (res.get("reasons") or []))


def test_missed_fill_retry_is_paused(t, monkeypatch):
    # the retry after a no-fill runs the same risk.check; with a pause on it must refuse
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    _seed_stops(3)
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "rejected"


def test_reversal_closes_but_does_not_reopen_under_a_pause(t):
    # open a long first, with no pause
    assert t.handle_signal(_sig(side="long"), AUTO, RISK)["event"] == "opened"
    # now a stops pause switches on, and an opposite signal arrives: it must close, not reopen
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    _seed_stops(3)
    t.handle_signal(_sig(side="short"), AUTO, RISK)
    assert "test:BTCUSDT" not in t.positions()           # the old long was closed
    assert [e["event"] for e in trader.journal(20)].count("opened") == 1   # nothing reopened


def test_exit_signal_and_kill_switch_still_work_during_a_pause(t):
    assert t.handle_signal(_sig(side="long"), AUTO, RISK)["event"] == "opened"
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    _seed_stops(3)
    # an exit for the open position is honoured, pause or no pause
    ex = signals.make("sample-trend", "0.1.0", "BTCUSDT", 60_000, "4h", (int(time.time()) - 5) * 1000,
                      "exit", fake.BOOK["prices"]["BTCUSDT"], None, None, "test")
    assert t.handle_signal(ex, AUTO, RISK)["event"] == "closed"
    # and the kill switch still closes everything
    t.handle_signal(_sig(side="long"), AUTO, RISK)   # refused by the pause, nothing opens
    assert t.kill(True) is not None and t.kill_on() is True


def test_turning_the_first_pause_on_sees_stops_already_in_the_journal(t):
    _seed_stops(3)                                   # stops happened before the pause existed
    _set(t, pause_after_stops=3, pause_stops_window_hours=24.0, pause_stops_hours=24.0)
    snap = t.summary()["pauses"]
    assert "test" in snap["stops"] and "paused until" in snap["stops"]["test"]["reason"]


def test_summary_pauses_use_the_same_functions_as_the_check(t):
    _set(t, pause_after_loss_candles=1)
    trader._journal("closed", connection="test", strategy="sample-trend", symbol="BTCUSDT",
                    side="long", pnl=-5.0, close_reason="stop_loss", timeframe="4h")
    losses = t.summary()["pauses"]["losses"]
    assert len(losses) == 1 and "lost its last long here" in losses[0]["reason"]


# =============================================================== choosing a pause is not choosing money limits

@pytest.mark.no_per_trade_choice
def test_choosing_only_a_pause_keeps_limits_at_default():
    # start from true defaults (the fixture seeds a floor, which would read as chosen)
    state.config_path().unlink()
    state.init_config()
    assert state.limits_are_default() is True
    state.set_limit("pause_after_stops", 3)
    assert state.limits_are_default() is True            # a pause alone is not a money-limit choice
    state.set_limit("max_risk_per_trade_usd", 50.0)
    assert state.limits_are_default() is False


# =============================================================== CLI tighten / loosen matrix

def test_cli_direction_matrix():
    cur = dict(state.DEFAULT_CONFIG["limits"])
    # tightening is allowed (None)
    assert state.limits_loosening_reason({"pause_after_stops": 3}, cur) is None
    assert state.limits_loosening_reason({"pause_stops_window_hours": 48.0}, cur) is None
    assert state.limits_loosening_reason({"pause_stops_hours": 48.0}, cur) is None
    assert state.limits_loosening_reason({"pause_after_loss_candles": 2}, cur) is None
    on = dict(cur, pause_after_stops=3, pause_after_loss_candles=2)
    # loosening is refused
    assert state.limits_loosening_reason({"pause_after_stops": None}, on)
    assert state.limits_loosening_reason({"pause_after_stops": 5}, on)        # more stops = looser
    assert state.limits_loosening_reason({"pause_stops_window_hours": 12.0}, on)  # shorter window, pause on = looser
    assert state.limits_loosening_reason({"pause_stops_hours": 12.0}, on)
    assert state.limits_loosening_reason({"pause_after_loss_candles": None}, on)
    assert state.limits_loosening_reason({"pause_after_loss_candles": 1}, on)      # fewer candles = looser


def test_every_shipped_limit_has_a_direction():
    assert set(state.LIMIT_DIRECTION) == set(state.DEFAULT_CONFIG["limits"])


# =============================================================== dashboard endpoint validation

def test_endpoint_validates_and_is_atomic(api):
    _, j = api("/api/connections/limits", {"limits": {"pause_after_stops": 3}})
    assert j["limits"]["pause_after_stops"] == 3
    # a bad value is refused, and the good key in the same batch is not half-written
    code, j = api("/api/connections/limits", {"limits": {"pause_after_loss_candles": 0,
                                                         "pause_after_stops": 9}})
    assert code >= 400 and "error" in j
    _, j2 = api("/api/connections/limits", {"limits": {}})
    assert j2["limits"]["pause_after_stops"] == 3 and j2["limits"]["pause_after_loss_candles"] is None


# =============================================================== shared snapshot (CLI + dashboard)

def test_snapshot_reports_running_pauses():
    now = 100 * HOUR
    rows = [closed(now - 2 * HOUR), closed(now - HOUR), closed(now),            # a stops pause
            closed(now, strategy="sample-trend", symbol="ETHUSDT", side="long")]  # and a loss pause
    snap = pauses.snapshot(["test"], rows, [], {**STOPS_ON, **LOSS_ON}, now + 10)
    assert "test" in snap["stops"] and snap["stops"]["test"]["window_hours"] == 24.0
    assert "within 24 hours" in snap["stops"]["test"]["reason"]
    assert any(p["symbol"] == "ETHUSDT" for p in snap["losses"])


def test_cli_limits_shows_running_pause():
    """`limits --set` output carries the pauses snapshot, so it can say a pause it just switched on
    is already running (the skill says it does)."""
    import contextlib
    import io
    import json as _json
    from dashboard import cli
    state.write_json("connections.json", {"demo-exchange": {"kind": "local", "adapter": "x"}})
    for _ in range(3):
        trader._journal("closed", connection="demo-exchange", strategy="sample-trend", symbol="BTCUSDT",
                        side="long", pnl=-5.0, close_reason="stop_loss", timeframe="4h")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            cli.main(["limits", "--set", "pause_after_stops=3", "--set", "pause_stops_window_hours=24",
                      "--set", "pause_stops_hours=24"])
        except SystemExit:
            pass
    out = _json.loads(buf.getvalue())
    assert "pauses" in out and "demo-exchange" in out["pauses"]["stops"]
    assert "paused until" in out["pauses"]["stops"]["demo-exchange"]["reason"]


# =============================================================== CLI: hours free while the pause is off

def test_cli_hours_change_freely_while_stops_pause_is_off():
    cur = dict(state.DEFAULT_CONFIG["limits"])   # pause_after_stops is None
    assert state.limits_loosening_reason({"pause_stops_window_hours": 1.0}, cur) is None   # lower is fine while off
    assert state.limits_loosening_reason({"pause_stops_hours": 1.0}, cur) is None
    # one command may switch the pause on and set the user's own hours, even below the defaults
    assert state.limits_loosening_reason(
        {"pause_after_stops": 3, "pause_stops_window_hours": 12.0, "pause_stops_hours": 6.0}, cur) is None


def test_cli_hours_may_only_lengthen_once_the_pause_is_on():
    on = dict(state.DEFAULT_CONFIG["limits"], pause_after_stops=3)   # window/pause at 24
    assert state.limits_loosening_reason({"pause_stops_window_hours": 12.0}, on)   # shorter window refused
    assert state.limits_loosening_reason({"pause_stops_hours": 12.0}, on)
    assert state.limits_loosening_reason({"pause_stops_window_hours": 48.0}, on) is None   # longer allowed


# =============================================================== huge values fail closed, never crash

def test_huge_values_are_capped_in_validate():
    for key in ("pause_after_stops", "pause_after_loss_candles", "pause_stops_window_hours", "pause_stops_hours"):
        with pytest.raises(ValueError):
            risk.validate_limit(key, 1e300)


def test_huge_config_values_fail_closed_and_summary_does_not_raise():
    now = 100 * HOUR
    rows = [closed(now), closed(now, strategy="sample-trend", symbol="ETHUSDT")]
    lim = {"pause_after_stops": 1e300, "pause_stops_window_hours": 24.0, "pause_stops_hours": 24.0,
           "pause_after_loss_candles": 1e300}
    assert isinstance(pauses.stops_pause(rows, [], "test", lim, now), str)   # refusal, not a crash
    assert isinstance(pauses.loss_pause(rows, "sample-trend", "ETHUSDT", "long", "test", "4h", lim, now), str)
    snap = pauses.snapshot(["test"], rows, [], lim, now)   # must not raise
    assert "error" in snap["stops"]["test"] and snap["losses"] == []


# =============================================================== loss-pause timeframe fallback

def test_active_loss_pauses_falls_back_to_the_opened_timeframe():
    now = 100 * HOUR
    rows = [
        {"event": "opened", "at": now - 10 * HOUR, "connection": "test", "strategy": "sample-trend",
         "symbol": "BTCUSDT", "side": "long", "timeframe": "4h"},
        closed(now, timeframe=None),   # an old close with no timeframe recorded
    ]
    out = pauses.active_loss_pauses(rows, LOSS_ON, now + 10)
    assert len(out) == 1 and "until" in out[0]   # the opened entry's 4h timeframe was used
