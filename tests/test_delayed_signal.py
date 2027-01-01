"""A signal checked too long after its candle closed, while the app was awake, opens no trade
(``Trader._skip_delayed``, ``late_signal.delay_limit``). Only that one: every other trade opens as usual, and
every close goes out. Made-up names only.

The clock here is the computer's own two: ``time.time``, which goes on in a sleep and can be set, and
``time.monotonic``, which stands still in a sleep."""
import os
import threading
import time
from types import SimpleNamespace

import pytest

from dashboard import adapters, book_check, data, deployments, entry_retry, late_signal, signals, state, trader, whatif
from dashboard import dashboard as dash
from dashboard.adapters import fake
from test_book_close_first import deploy, t  # noqa: F401 - imported fixture
from test_entry_retry import count_opens, fail_reads
from test_trailing import RULES, _closes

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
CONN = "demo-exchange"
AUTO, ASK = {"connection": CONN, "mode": "auto"}, {"connection": CONN, "mode": "ask"}
KEY = f"{CONN}:ZEPH"
LIMITS = {"1m": 120, "3m": 120, "5m": 120, "15m": 120, "20m": 120, "30m": 180, "45m": 270, "1h": 300, "2h": 300,
          "4h": 300, "1d": 300, "1w": 300}


class Clock:
    """The computer's clocks, moved on by hand. ``runs``: awake, with the app's beats; without them it is busy."""
    def __init__(self, monkeypatch):
        self.wall = self.awake = 0.0
        real, mono = time.time, time.monotonic
        monkeypatch.setattr(time, "time", lambda: real() + self.wall)
        monkeypatch.setattr(time, "monotonic", lambda: mono() + self.awake)

    def runs(self, s, beats=True):
        while s > 0:
            step = min(s, late_signal.BEAT_SECONDS) if beats else s
            self.wall += step
            self.awake += step
            s -= step
            if beats:
                late_signal.beat()

    def jumps(self, s):
        """Asleep for ``s``, or set by as much: nothing in the app can tell the two apart."""
        self.wall += s


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


@pytest.fixture
def desk(t, clock):  # noqa: F811
    """The app, started ten minutes ago and awake since; the strategy on Auto from before that."""
    late_signal.mark_run()
    clock.runs(600)
    return t


def closes(action="long", tf="4h", strategy="sample-trend", symbol="ZEPH"):
    """The signal of a candle that closes at this moment."""
    ms = data.timeframe_ms(tf)
    stop, target = (95.0, 120.0) if action == "long" else (105.0, 80.0)
    return signals.make(strategy, "0.1.0", symbol, ms, tf, int(time.time() * 1000) - ms, action, 100.0, stop, target, "t")


def orders(kind="open"):
    return [o for o in fake.BOOK["orders"] if o[0] == kind]


def says(mins):
    return f"this signal was checked {mins} min after its candle closed, so it may be old"


# ------------------------------------------------------------------ the limit

@pytest.mark.parametrize("tf", LIMITS)
def test_each_timeframe_just_under_and_just_over(desk, clock, tf):
    limit = late_signal.delay_limit(data.timeframe_ms(tf) / 1000)
    assert limit == LIMITS[tf]
    under, over = closes(tf=tf), closes(tf=tf, strategy="box-fade")
    deploy_two("box-fade", "ZEPH")
    clock.runs(limit - 3)
    if tf == "1m":        # it expired a minute after its close, before the limit
        assert "expired" in desk.handle_signal(under, AUTO, RISK)["reason"] and not orders()
        return
    assert desk.handle_signal(under, AUTO, RISK)["event"] == "opened"
    desk.handle_signal(closes("flat"), AUTO, RISK)          # the market is free again
    clock.runs(6)
    ev = desk.handle_signal(over, AUTO, RISK)
    assert ev["event"] == "skipped" and ev["reason"] == says(int(limit // 60)) and len(orders()) == 1


def test_the_limit_leaves_room_for_a_normal_check_and_one_failed_read():
    assert late_signal.DELAYED_AFTER[0] >= 90 and late_signal.DELAYED_AFTER[0] >= 2 * dash.POLL_BACKOFF_BASE


def deploy_two(strategy, symbol):
    state.write_json("deployments.json", [
        {"strategy": s, "symbol": m, "mode": "live", "venue": CONN, "approval": "auto"}
        for s, m in (("sample-trend", "ZEPH"), (strategy, symbol))])


# ------------------------------------------------------------------ only that one trade

@pytest.mark.parametrize("delayed_first", [True, False])
def test_the_delayed_one_is_skipped_and_the_fresh_one_opens_at_the_same_moment(desk, clock, delayed_first):
    fake.BOOK["prices"]["NODE"] = 100.0
    deploy_two("box-fade", "NODE")
    old = closes()
    clock.runs(960)
    new = closes(strategy="box-fade", symbol="NODE")
    got = {s["strategy"]: desk.handle_signal(s, AUTO, RISK) for s in ((old, new) if delayed_first else (new, old))}
    assert got["box-fade"]["event"] == "opened" and got["sample-trend"]["event"] == "skipped"
    assert got["sample-trend"]["reason"] == says(16)
    assert [o[1] for o in orders()] == ["NODE"] and list(desk.positions()) == [f"{CONN}:NODE"]


def test_it_is_skipped_for_good_and_the_next_signal_trades(desk, clock):
    s = closes()
    clock.runs(400)
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(6)
    (row,) = [r for r in trader.journal() if r["event"] == "skipped"]
    assert row["reason"] == says(6) and row["delayed_signal"] is True and row["symbol"] == "ZEPH" and row["connection"] == CONN
    assert entry_retry.get(entry_retry.record_id(s, CONN))["state"] == "done"
    assert desk.handle_signal(s, AUTO, RISK) is None and not desk.approvals()
    assert desk.run_entry_retries(now=time.time() + 1000, background=False) == 0 and not orders()
    assert desk.handle_signal(closes(), AUTO, RISK)["event"] == "opened"


def test_a_venue_that_fails_meanwhile_leaves_no_retry_that_opens_it_later(desk, clock, monkeypatch):
    """A busy computer often cannot read the venue either: skipped first, so nothing waits to be tried again."""
    told = []
    desk.publish = lambda ev, body: told.append((ev, body.get("reason")))
    reads = fail_reads(monkeypatch, n=99)
    s = closes()
    clock.runs(400)
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(6) and told == [("trade", says(6))]
    assert reads == [0]
    assert entry_retry.get(entry_retry.record_id(s, CONN))["state"] == "done"


def test_the_what_if_page_counts_it_under_its_own_name():
    assert whatif.reason_group(says(6)) == "delayed_signal" and dict(whatif.RULE_LABELS)["delayed_signal"]


def test_on_ask_a_delayed_signal_is_skipped_too(desk, clock):
    deploy("ask")
    s = closes()
    clock.runs(400)
    assert desk.handle_signal(s, ASK, RISK)["reason"] == says(6) and not desk.approvals()
    assert desk.handle_signal(closes(), ASK, RISK)["status"] == "pending"


# ------------------------------------------------------------------ what stays as it was

def missed(clock, how):
    """A signal whose candle closed while the app was off, or asleep, now half an hour old."""
    if how == "off":
        s = closes()
        clock.runs(1800, beats=False)
        late_signal.mark_run()                   # the app starts
    elif how == "off, found ten minutes after the start":
        s = closes()
        clock.runs(1200, beats=False)
        late_signal.mark_run()
        clock.runs(600)
    elif how == "closed in a sleep":
        clock.jumps(1800)
        s = closes()
        clock.jumps(1800)
    elif how == "asleep right after it closed":
        s = closes()
        clock.runs(10, beats=False)
        clock.jumps(1790)
    else:                                        # woken, and handled only later
        s = closes()
        clock.jumps(1200)
        clock.runs(600)
    return s


@pytest.mark.parametrize("choice", ["enter", "ask", "skip"])
@pytest.mark.parametrize("how", ["off", "off, found ten minutes after the start", "closed in a sleep",
                                 "asleep right after it closed", "ten minutes after waking"])
def test_missed_while_off_or_asleep_follows_the_users_choice(desk, clock, how, choice):
    late_signal.set_choice(choice, source="dashboard", page=True)
    s = missed(clock, how)
    ev = desk.handle_signal(s, AUTO, RISK)
    if choice == "enter":
        assert ev["event"] == "opened"
    elif choice == "ask":
        assert ev["status"] == "pending" and ev["asked_kind"] == "late"
        assert desk.decide(ev["id"], True)["event"] == "opened"
    else:
        assert ev["event"] == "skipped" and "your late signal setting skipped it" in ev["reason"]


def test_a_sleep_is_seen_after_the_app_ran_for_hours(desk, clock):
    clock.runs(3 * 3600)
    s = closes()
    clock.jumps(1800)
    assert desk.handle_signal(s, AUTO, RISK)["event"] == "opened"


def test_a_retry_of_an_order_that_was_on_time_still_goes(desk, clock, monkeypatch):
    opens = count_opens(monkeypatch)
    fail_reads(monkeypatch, n=3)
    s = closes()
    clock.runs(60)
    assert desk.handle_signal(s, AUTO, RISK)["event"] == "failed"
    for wait in entry_retry.WAITS:               # 1, 3 and 8 minutes: the last is far past the limit
        assert not orders()
        clock.runs(wait + 1)
        assert desk.run_entry_retries(background=False) == 1
    assert len(opens) == 1 and desk.positions()[KEY]["signal"] == s["id"]
    assert late_signal.awake_age(entry_retry.signal_time(s)) > 700


def test_an_approval_pressed_later_still_opens(desk, clock):
    deploy("ask")
    s = closes()
    clock.runs(60)
    a = desk.handle_signal(s, ASK, RISK)
    clock.runs(1800)
    assert desk.decide(a["id"], True)["event"] == "opened"


@pytest.mark.parametrize("change", ["taken live", "from Off to Auto", "from Ask to Auto", "on already"])
def test_switched_on_in_the_middle_of_a_candle(desk, clock, strategy_factory, change):
    strategy_factory(name="sample-trend")
    state.write_json("deployments.json", [])
    deployments.send_to_paper("sample-trend", "ZEPH")

    def go(mode):
        dash.set_trade_settings("sample-trend", "ZEPH", CONN, mode, source="dashboard")
    if change != "taken live":
        go("ask" if change == "from Ask to Auto" else "auto")
    if change == "from Off to Auto":
        go("off")
    clock.runs(600)
    s = closes(tf="1h")
    clock.runs(900)
    if change != "on already":
        go("auto")
    ev = desk.handle_signal(s, {**AUTO, "deployed": True}, RISK)
    if change == "on already":
        assert ev["event"] == "skipped" and ev["reason"] == says(15)
    else:
        assert ev["event"] == "opened"


# ------------------------------------------------------------------ once more, right before the order

def wait_at_a_price_read(monkeypatch, wait):
    """``wait()`` once, while the price is read: after the door, before the order is sent."""
    real, todo = fake.FakeAdapter.price, [wait]
    monkeypatch.setattr(fake.FakeAdapter, "price", lambda ad, symbol: (todo and todo.pop()(), real(ad, symbol))[1])


def test_a_long_wait_after_the_door_counts(desk, clock, monkeypatch):
    s = closes()
    clock.runs(60)
    wait_at_a_price_read(monkeypatch, lambda: clock.runs(280))
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(5)
    assert not orders() and not desk.positions()
    assert entry_retry.get(entry_retry.record_id(s, CONN))["state"] == "done"


def test_an_approved_trade_is_not_asked_again_there(desk, clock, monkeypatch):
    deploy("ask")
    a = desk.handle_signal(closes(), ASK, RISK)
    wait_at_a_price_read(monkeypatch, lambda: clock.runs(400))
    assert desk.decide(a["id"], True)["event"] == "opened"


def test_the_wait_for_the_engine_counts(desk, clock):
    out, s = [], closes()
    with desk.lock:
        th = threading.Thread(target=lambda: out.append(desk.handle_signal(s, AUTO, RISK)))
        th.start()
        clock.runs(400)
    th.join(10)
    assert out[0]["reason"] == says(6) and not orders()


def test_a_missed_fill_is_not_tried_again_once_it_is_old(desk, clock, monkeypatch):
    def no_fill(*a, **k):
        clock.runs(400)
        raise adapters.NoFillError("nothing filled within the allowed slippage")
    monkeypatch.setattr(fake.FakeAdapter, "open", no_fill)
    assert desk.handle_signal(closes(), AUTO, RISK)["reason"] == says(6) and not desk.positions()


# ------------------------------------------------------------------ closes, exits and stops always go out

@pytest.mark.parametrize("book", ["off", "watch"])
def test_a_delayed_reversal_closes_and_only_the_new_side_is_skipped(desk, clock, book):
    assert desk.handle_signal(closes(), AUTO, RISK)["event"] == "opened"
    if book != "off":
        book_check.set_rule({"mode": book}, source="dashboard", page=True)
    clock.runs(100)
    s = closes("short")
    clock.runs(960)
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(16)
    assert len(orders()) == 1 and len(orders("close")) == 1 and not desk.positions()
    assert next(r for r in trader.journal() if r["event"] == "closed")["reason"] == "reversed by a new signal"


@pytest.mark.parametrize("settings,action,risk", [
    (AUTO, "flat", RISK), (ASK, "flat", RISK), ({**AUTO, "mode": "off"}, "flat", RISK),
    (AUTO, "short", {**RISK, "allow_short": False})])
def test_every_close_goes_out_however_late(desk, clock, settings, action, risk):
    assert desk.handle_signal(closes(), AUTO, RISK)["event"] == "opened"
    clock.runs(100)
    s = closes(action)
    clock.runs(3600)
    assert desk.handle_signal(s, settings, risk)["event"] == "closed" and not desk.positions()


def test_a_stop_is_moved_however_late(desk, clock):
    assert desk.handle_signal(closes(), AUTO, RISK)["event"] == "opened"
    bars = _closes(desk.positions()[KEY], 100.0, 107.0)
    clock.runs(3600)
    (ev,) = desk.manage_exits("sample-trend", "ZEPH", CONN, bars, "1h", RULES)
    assert ev["event"] == "stop_moved" and desk.positions()[KEY]["stop"] == 104.5


# ------------------------------------------------------------------ the clock

@pytest.mark.parametrize("jump", [3600.0, -3600.0, 8 * 3600.0 - 700, -86_400.0])
@pytest.mark.parametrize("beat", [False, True])
def test_a_clock_that_is_set_skips_nothing(desk, clock, jump, beat):
    s = closes(tf="1d")
    clock.runs(60)
    clock.jumps(jump)
    if beat:
        late_signal.beat()
    assert (late_signal.awake_age(entry_retry.signal_time(s)) or 0) <= 0      # not known, or not yet closed
    assert desk.handle_signal(s, AUTO, RISK)["event"] == "opened"


def test_after_a_clock_was_set_the_rule_works_on(desk, clock):
    clock.jumps(-3600)
    clock.runs(100)
    s = closes()
    clock.runs(400)
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(6)


def test_a_clock_set_while_the_order_is_prepared_skips_nothing(desk, clock, monkeypatch):
    wait_at_a_price_read(monkeypatch, lambda: clock.jumps(1800))
    assert desk.handle_signal(closes(), AUTO, RISK)["event"] == "opened"


@pytest.mark.parametrize("choice", ["enter", "ask"])
@pytest.mark.parametrize("beat", [False, True])
def test_a_computer_too_busy_to_beat_was_awake_all_the_same(desk, clock, choice, beat):
    """16 minutes without a beat, the computer on: no sleep, so the signal is delayed, not missed."""
    late_signal.set_choice(choice, source="dashboard", page=True)
    s = closes()
    clock.runs(960, beats=False)
    if beat:
        late_signal.beat()
    assert desk.handle_signal(s, AUTO, RISK)["reason"] == says(16) and not desk.approvals()


def test_where_the_time_awake_goes_on_in_a_sleep_a_gap_counts_as_one(desk, clock, monkeypatch):
    monkeypatch.setattr(late_signal, "os", SimpleNamespace(name="nt", getpid=os.getpid))
    s = closes()
    clock.runs(1800, beats=False)                # Windows: asleep, and both clocks went on
    assert desk.handle_signal(s, AUTO, RISK)["event"] == "opened"


@pytest.mark.parametrize("run", [None, "{ broken", "another process", {}, []])
def test_a_run_that_is_not_known_skips_nothing(desk, clock, run):
    p = state.home() / late_signal.RUN_FILE
    if run == "another process":
        run = {**state.read_json(late_signal.RUN_FILE, {}), "pid": -1}
    p.unlink()
    if isinstance(run, str):
        p.write_text(run)
    elif run is not None:
        state.write_json(late_signal.RUN_FILE, run)
    s = closes()
    clock.runs(960, beats=False)
    assert desk.handle_signal(s, AUTO, RISK)["event"] == "opened"
