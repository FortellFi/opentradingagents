"""Signal-to-order delay: the marks the live engine writes, and the summary over them."""
import time

import pytest

from dashboard import adapters, leadtime, secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", stop=59_400.0, target=61_200.0, bar_ts=None, symbol="BTCUSDT", strategy="s1"):
    # a candle that has already closed (close one timeframe after bar_ts, so ~30 s ago) but whose
    # signal has not expired yet (expiry two timeframes after bar_ts, ~30 s from now)
    bar_ts = bar_ts or (int(time.time()) - 90) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")


# ---------------------------------------------------------------- the marks the engine writes

def test_candle_close_is_midway_between_bar_open_and_expiry():
    s = sig()
    # expires_at = bar_ts + 2 * timeframe, so the close of the signal candle is one timeframe in
    assert signals.candle_close(s) == pytest.approx(s["bar_ts"] / 1000 + 60)
    assert signals.candle_close({}) is None   # a row with no marks never crashes it


def test_auto_entry_records_machine_and_exchange_but_no_person_wait(t):
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened"
    tm = ev["timing"]
    assert tm["candle_close"] and tm["decided"]
    assert tm["place_s"] >= 0 and tm["venue_s"] >= 0 and tm["retries"] == 0
    assert "wait_asked" not in tm   # no person was asked
    b = leadtime.buckets(ev)
    assert b["machine"] is not None and b["exchange"] is not None
    assert b["waiting"] is None     # an automated entry never books "waiting for you"


def test_the_price_move_is_measured_from_the_signal_not_from_just_before_the_send(t):
    fake.BOOK["prices"]["BTCUSDT"] = 60_060.0   # moved 0.1% up between the candle close and the order
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["timing"]["signal_price"] == 60_000.0
    assert ev["expected_price"] == pytest.approx(60_060.0)
    b = leadtime.buckets(ev)
    assert b["move_pct"] == pytest.approx(0.1) and b["against"] is True


def test_damaged_marks_read_as_unknown_and_never_raise():
    for bad in ("x", None, float("nan"), float("inf"), [], True):
        row = {"event": "opened", "side": "long", "entry": 1.0, "strategy": "s1", "symbol": "ZEPH",
               "timing": {k: bad for k in ("candle_close", "decided", "place_s", "venue_s", "retries", "signal_price")}}
        b = leadtime.buckets(row)
        assert b["total"] is None and b["move_pct"] is None and b["retries"] == 0
        assert leadtime.summary([row])["overall"]["trades"] == 1


def test_ask_entry_keeps_the_person_wait_out_of_the_machine(t):
    # a candle that closed a moment ago, so the machine leg is small and the 20 s is clearly the person
    a = t.handle_signal(sig(bar_ts=(int(time.time()) - 60) * 1000), {"connection": "test", "mode": "ask"}, RISK)
    # the person took 20 s to answer: push the request's "asked" mark back to prove the wait shows
    all_ = state.read_json(trader.APPROVALS, {})
    all_[a["id"]]["created_at"] -= 20
    state.write_json(trader.APPROVALS, all_)
    ev = t.decide(a["id"], True)
    assert ev["event"] == "opened"
    tm = ev["timing"]
    assert tm["wait_asked"] and tm["wait_given"]
    b = leadtime.buckets(ev)
    assert b["waiting"] == pytest.approx(20, abs=1)
    assert b["machine"] is not None and b["machine"] < 5   # the wait is not folded into it


def test_retry_keeps_the_filled_order_time_and_the_number_of_tries(t):
    ad = t.adapter("test")
    real_open = ad.open
    calls = {"n": 0}

    def flaky_open(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise adapters.NoFillError("nothing filled within the allowed slippage")
        return real_open(*a, **k)

    ad.open = flaky_open
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened"
    assert ev["timing"]["retries"] == 1          # one try beyond the one that filled
    assert ev["timing"]["venue_s"] is not None    # the filled order's own round trip


def test_failed_order_has_no_timing_and_is_left_out_of_the_summary(t):
    ad = t.adapter("test")

    def dead_open(*a, **k):
        raise adapters.AdapterError("the venue is down")

    ad.open = dead_open
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "failed" and "timing" not in ev
    assert leadtime.summary(trader._journal_rows()[0])["overall"]["trades"] == 0


def test_exit_signal_close_records_timing(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "closed"
    assert ev["timing"]["venue_s"] is not None
    b = leadtime.buckets(ev)
    assert b["kind"] == "exit" and b["exchange"] is not None and b["move_pct"] is None


# ---------------------------------------------------------------- the summary over the marks

def _entry(strategy="s1", symbol="BTCUSDT", machine=(1.0, 0.2), venue=0.5, expected=60000.0, entry=60030.0,
           side="long", wait=None):
    candle, place = machine
    tm = {"candle_close": 1000.0, "decided": 1000.0 + candle, "place_s": place, "venue_s": venue, "retries": 0}
    if wait is not None:
        tm["wait_asked"], tm["wait_given"] = 2000.0, 2000.0 + wait
    return {"event": "opened", "strategy": strategy, "symbol": symbol, "side": side,
            "expected_price": expected, "entry": entry, "timing": {**tm, "signal_price": expected}}


def test_old_rows_without_timing_still_work():
    old = {"event": "opened", "strategy": "s1", "symbol": "BTCUSDT", "entry": 1.0}
    assert leadtime.buckets(old) is None
    s = leadtime.summary([old, _entry()])
    assert s["overall"]["trades"] == 1   # the old row is simply not counted, nothing crashes


def test_clock_that_jumps_back_reads_unknown_never_negative():
    row = _entry()
    row["timing"]["decided"] = 900.0   # earlier than the candle close: the wall clock went back
    b = leadtime.buckets(row)
    assert b["machine"] is None         # unknown, not a negative duration
    assert b["total"] is None


def test_price_move_direction_against_and_for():
    assert leadtime.buckets(_entry(entry=60030.0))["against"] is True            # long, filled higher
    assert leadtime.buckets(_entry(entry=59970.0))["against"] is False           # long, filled lower
    short = leadtime.buckets(_entry(side="short", entry=59970.0))
    assert short["against"] is True                                              # short, filled lower


def test_too_few_trades_says_so_but_many_give_numbers():
    few = leadtime.summary([_entry() for _ in range(3)])
    assert few["overall"]["too_few"] and "too few" in few["says"]
    many = leadtime.summary([_entry() for _ in range(8)])
    assert not many["overall"]["too_few"]
    assert many["overall"]["the_exchange"]["median"] == pytest.approx(0.5)
    assert many["overall"]["your_computer"]["median"] == pytest.approx(1.2)   # candle 1.0 + place 0.2
    assert "signal to fill" in many["says"]


def test_summary_splits_per_strategy_and_market_and_filters():
    rows = [_entry(strategy="a", symbol="BTCUSDT") for _ in range(6)]
    rows += [_entry(strategy="b", symbol="ETHUSDT", venue=2.0) for _ in range(6)]
    s = leadtime.summary(rows)
    assert set(s["by_market"]) == {"a / BTCUSDT", "b / ETHUSDT"}
    assert s["overall"]["trades"] == 12
    only_b = leadtime.summary(rows, strategy="b", symbol="ethusdt")
    assert only_b["overall"]["trades"] == 6
    assert only_b["overall"]["the_exchange"]["median"] == pytest.approx(2.0)


def test_waiting_only_counts_rows_that_had_an_approval():
    rows = [_entry() for _ in range(4)] + [_entry(wait=15.0) for _ in range(4)]
    s = leadtime.summary(rows)
    assert s["overall"]["waiting_for_you"]["n"] == 4        # only the four with an approval
    assert s["overall"]["waiting_for_you"]["median"] == pytest.approx(15.0)
