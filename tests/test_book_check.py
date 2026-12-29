"""The order book check (dashboard/book_check.py, dashboard/orderbook.py): off is today's order and
today's requests, watch never holds an entry back, block refuses with one plain sentence in dollars,
exits never wait for a book read, the look happens with no lock held, an unreadable, stale or
crossed book is recognised, an automatic entry gets one look and never a second, and loosening
needs the page.

Made-up data only: a made-up book source, a demo-exchange fake connection, a sample strategy."""
import copy
import json
import threading
import time

import pytest

from dashboard import book_check, book_record, orderbook, practice, signals, state, trader, whatif
from dashboard.adapters import fake

SRC = "made-up-book"
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 10.0, "allow_short": True}
AUTO = {"connection": "demo-exchange", "mode": "auto"}
PRICE = 100.0


@pytest.fixture(autouse=True)
def never_the_real_home(strat_home):
    import os
    real_home, allowed = state.home, os.path.realpath(str(strat_home))
    mp = pytest.MonkeyPatch()

    def guarded():
        p = real_home()
        if not os.path.realpath(str(p)).startswith(allowed):
            raise AssertionError(f"a test reached the app home outside its own folder: {p}")
        return p
    mp.setattr(state, "home", guarded)
    yield
    mp.undo()


def deep(mid=PRICE, levels=50, size=1000.0, tick=0.01):
    """A made-up deep book: plenty within a few bps of the middle."""
    return {"bids": [[mid - tick * (i + 0.5), size] for i in range(levels)],
            "asks": [[mid + tick * (i + 0.5), size] for i in range(levels)], "seq": 1, "session": "always"}


def thin(mid=PRICE):
    """A made-up thin book: a few dollars near the middle, the rest far away."""
    return {"bids": [[mid - 0.05, 0.2], [mid - 2.0, 5.0], [mid - 5.0, 100.0]],
            "asks": [[mid + 0.05, 0.2], [mid + 2.0, 5.0], [mid + 5.0, 100.0]], "seq": 1, "session": "always"}


class Reader:
    """A made-up book source that counts its reads and notes whether the engine's lock was held."""

    def __init__(self, tr=None):
        self.books = []
        self.calls = 0
        self.lock_held = []
        self.tr = tr
        self.delay = 0.0
        self.error = None

    def __call__(self, market, timeout_s=2.0, keep_tokens=0.0, **kw):
        self.kw = kw
        self.calls += 1
        if self.tr is not None:
            self.lock_held.append(self.tr.lock._is_owned())
        if self.delay:
            time.sleep(self.delay)
        if self.error is not None:
            raise self.error
        b = self.books.pop(0) if len(self.books) > 1 else self.books[0]
        return dict(b)


@pytest.fixture
def t(strat_home, monkeypatch):
    state.set_limit("max_notional_usd", 100_000.0)
    state.set_limit("max_daily_loss_usd", 5_000.0)
    fake.reset(balance=10_000, prices={"SAMPLEUSDT": PRICE})
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True, "leverage": 10},
                      {"api_key": "k", "secret": "s"})
    rd = Reader(tr)
    rd.books = [deep()]
    orderbook.register(SRC, rd)
    monkeypatch.setattr(fake.FakeAdapter, "BOOK_SOURCE", SRC, raising=False)
    yield tr, rd
    with orderbook._LOCK:
        orderbook._READERS.pop(SRC, None)


def sig(action="long", stop=98.0, target=104.0, symbol="SAMPLEUSDT", strategy="sample-trend", ago=30):
    bar_ts = (int(time.time()) - ago) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, PRICE, stop, target, "test")


def choose(**change):
    """The person's own choice on the page."""
    return book_check.set_rule(change, source="dashboard", page=True)


def journal():
    p = state.home() / trader.JOURNAL
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def events(name):
    return [r for r in journal() if r.get("event") == name]


# ---------------------------------------------------------------- the numbers

def test_walk_cost_depth_on_a_made_up_book():
    bk = orderbook.normalize([[99.9, 1.0], [99.0, 2.0]], [[100.1, 1.0], [101.0, 2.0]])
    assert orderbook.mid(bk) == 100.0
    assert round(orderbook.spread_bps(bk), 6) == 20.0
    m = orderbook.measure(bk, "long", 2.0, band_bps=50)
    # one at 100.1 and one at 101.0: average 100.55, 0.55 over the middle for 2 units
    assert round(m["avg_price"], 6) == 100.55 and round(m["cost_usd"], 6) == 1.1
    assert m["depth_usd"] == 100.1 and m["short_qty"] == 0.0
    s = orderbook.measure(bk, "short", 5.0)
    assert round(s["short_qty"], 9) == 2.0 and s["side_usd"] == round(99.9 + 198.0, 2)
    b = orderbook.bands(bk)
    assert b["ask_10"] == 100.1 * 1.0 and b["ask_200"] == round(100.1 + 202.0, 2)


def test_untrusted_levels_are_cleaned_and_bounded():
    bk = orderbook.normalize([[99, 1], ["x", 1], [float("nan"), 1], [98, -1], [97, float("inf")], "junk",
                              [0, 5]], [[101, 1]] + [[101 + i, 1] for i in range(1, 3000)])
    assert bk["bids"] == [(99.0, 1.0)]
    assert len(bk["asks"]) == orderbook.MAX_LEVELS and bk["asks"][0] == (101.0, 1.0)
    with pytest.raises(orderbook.BookUnreadable, match="not a list"):
        orderbook.normalize({"a": 1}, [])


def test_crossed_and_empty_books_are_unreadable_and_one_empty_side_is_kept():
    with pytest.raises(orderbook.BookUnreadable, match="crossed"):
        orderbook.normalize([[101, 1]], [[100, 1]])
    with pytest.raises(orderbook.BookUnreadable, match="crossed"):
        orderbook.normalize([[100, 1]], [[100, 1]])
    with pytest.raises(orderbook.BookUnreadable, match="empty on both sides"):
        orderbook.normalize([], [])
    one = orderbook.normalize([[99, 1]], [])
    assert one["asks"] == [] and orderbook.mid(one) is None


# ---------------------------------------------------------------- settings

def test_default_is_off_and_says_it_is_not_chosen(strat_home):
    st = book_check.status()
    assert st["mode"] == "off" and st["is_default"] is True and "not yet chosen" in st["says"]
    assert set(st["why"]) >= set(book_check.LIMITS) | {"mode", "unreadable"}
    assert "not applied in backtests" in st["backtest"]


def test_an_agent_may_only_tighten_and_the_page_may_loosen(strat_home):
    agent = dict(source="cli", page=False)
    st = book_check.set_rule({"mode": "watch"}, **agent)
    assert st["mode"] == "watch"
    st = book_check.set_rule({"mode": "block", "max_cost_bps": 10.0, "min_depth_multiple": 5.0}, **agent)
    assert st["mode"] == "block"
    for change, word in (({"mode": "watch"}, "loosens"), ({"mode": "off"}, "loosens"),
                         ({"max_cost_bps": 30.0}, "max_cost_bps"), ({"min_depth_multiple": 2.0}, "min_depth"),
                         ({"unreadable": "allow"}, "cannot be read"),
                         ({"spread_multiple": 5.0}, "spread_multiple"), ({"depth_band_bps": 100}, "depth_band")):
        with pytest.raises(ValueError, match=word):
            book_check.set_rule(change, **agent)
    assert book_check.load()["rule"]["max_cost_bps"] == 10.0   # nothing written on a refusal
    book_check.set_rule({"max_cost_usd": 0.5}, **agent)        # adding a fixed limit tightens
    with pytest.raises(ValueError, match="removing your fixed cost limit"):
        book_check.set_rule({"max_cost_usd": None}, **agent)
    st = choose(mode="off", max_cost_bps=40.0, max_cost_usd=None)
    assert st["mode"] == "off" and st["chosen_by_you"] is True
    hist = book_check.history()
    assert len(hist) == 4 and hist[-1]["source"] == "dashboard" and hist[0]["new"]["mode"] == "watch"


@pytest.mark.parametrize("first,second,want", [
    # two that tighten at once: neither is lost
    ({"max_cost_bps": 10.0}, {"mode": "block"}, {"max_cost_bps": 10.0, "mode": "block"}),
    # stricter than the setting it read, looser than the one now in force: refused, not written
    ({"max_cost_bps": 15.0}, {"max_cost_bps": 5.0}, {"max_cost_bps": 5.0, "mode": "watch"})])
def test_two_changes_at_once_never_lose_a_tightening_or_slip_a_loosening_past(strat_home, monkeypatch, first, second, want):
    choose(mode="watch")
    real, other, said = book_check.loosening_reason, [], []

    def set_it(change):
        try:
            book_check.set_rule(change, source="cli", page=False)
        except ValueError as e:
            said.append(str(e))

    def slow(old, new):   # the other caller comes in while the first one is between its read and its write
        why = real(old, new)
        if not other:
            other.append(threading.Thread(target=set_it, args=(second,)))
            other[0].start()
            other[0].join(0.5)
        return why
    monkeypatch.setattr(book_check, "loosening_reason", slow)
    set_it(first)
    other[0].join()
    rule = book_check.load()["rule"]
    assert {k: rule[k] for k in want} == want, (rule, said)


def test_bad_values_are_refused_with_the_next_step(strat_home):
    for change in ({"mode": "loud"}, {"max_cost_bps": 0}, {"max_cost_bps": float("nan")}, {"timeout_s": 60},
                   {"depth_band_bps": 33}, {"unreadable": "maybe"}, {"colour": 1}, {"max_cost_bps": True}):
        with pytest.raises(ValueError):
            choose(**change)


def test_a_file_that_cannot_be_read_means_block_and_says_so(strat_home):
    (strat_home / book_check.FILE).write_text("{not json")
    ld = book_check.load()
    assert ld["rule"]["mode"] == "block" and "could not be read" in ld["problem"]
    with pytest.raises(ValueError, match="cannot be read"):
        book_check.set_rule({"max_cost_bps": 5.0}, source="cli", page=False)


# ---------------------------------------------------------------- off is today's order and requests

def _run_entry_and_exit(tr, pair):
    ev = tr.handle_signal(dict(pair[0]), AUTO, RISK)
    assert ev["event"] == "opened", ev
    tr.handle_signal(dict(pair[1]), AUTO, RISK)
    rows = [{k: v for k, v in r.items() if k not in ("at", "opened_at", "closed_at", "ts", "order_id",
                                                     "duration_s", "held_s", "timing", "delay", "chain", "chain_unsure")}
            for r in journal() if r.get("event") in ("opened", "closed")]
    return ev, rows, copy.deepcopy(fake.BOOK["orders"])


def test_off_sends_the_same_orders_and_makes_no_request(t, monkeypatch):
    tr, rd = t
    pair = (sig(), sig(action="exit"))   # the very same signals for both runs
    ev, rows, orders = _run_entry_and_exit(tr, pair)
    assert rd.calls == 0 and "book_check" not in ev and all("book_check" not in r for r in rows)
    # the same run with the whole book check taken out of the engine: identical orders and rows
    (state.home() / trader.JOURNAL).unlink()
    fake.reset(balance=10_000, prices={"SAMPLEUSDT": PRICE})
    tr2 = trader.Trader(state.load_config())
    monkeypatch.setattr(trader.Trader, "_book_look", lambda *a, **k: None)
    monkeypatch.setattr(trader.Trader, "_book_judge", lambda *a, **k: None)
    _ev2, rows2, orders2 = _run_entry_and_exit(tr2, pair)
    assert [o[0] for o in orders] == ["open", "close"] and len(rows) == 2
    assert orders2 == orders and rows2 == rows


def test_off_chosen_on_the_page_is_the_same_as_no_file(t):
    tr, rd = t
    choose(mode="watch")
    choose(mode="off")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and "book_check" not in ev and rd.calls == 0


# ---------------------------------------------------------------- watch and block

def test_watch_never_blocks_and_keeps_expected_cost_beside_the_real_one(t):
    tr, rd = t
    rd.books = [thin()]
    choose(mode="watch")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and rd.calls == 1
    bc = ev["book_check"]
    assert bc["would"] == "refuse" and bc["mode"] == "watch" and bc["expected_cost_usd"] > 0
    assert bc["real_cost_usd"] is not None and bc["mid"] == PRICE
    assert any("would have refused it" in w for w in ev["warnings"])
    assert tr.positions()["demo-exchange:SAMPLEUSDT"]["book_check"]["expected_cost_usd"] == bc["expected_cost_usd"]


def test_block_refuses_with_one_sentence_in_dollars_and_sends_nothing(t):
    tr, rd = t
    rd.books = [thin()]
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and not tr.positions() and not fake.BOOK["orders"]
    why = ev["reasons"][0]
    assert why.startswith("the order book check refused this entry: ")
    assert "filling $" in why and "would cost about $" in why and "more than your limit of $" in why
    assert "\u2014" not in why and "\u00b7" not in why
    assert ev["book_check"]["would"] == "refuse" and ev["book_check"]["problems"]
    assert whatif.reason_group(why) == "book_check"
    assert rd.calls == 1


def test_block_passes_a_deep_book_and_records_its_numbers(t):
    tr, rd = t
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and ev["book_check"]["would"] == "pass"
    assert not any("order book check" in w for w in ev["warnings"])


def test_cost_is_compared_with_the_trades_own_risk(t):
    tr, rd = t
    # a book that costs 2 bps: under 20 bps of the order, but over a tenth of a very tight stop
    rd.books = [{"bids": [[99.99, 1e6]], "asks": [[100.02, 1e6]], "session": "always"}]
    choose(mode="block")
    ev = tr.handle_signal(sig(stop=99.98, target=100.5), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert "% of the $" in ev["reasons"][0] and "this trade risks" in ev["reasons"][0]


def test_an_empty_side_is_too_thin_for_an_order_on_that_side(t):
    tr, rd = t
    rd.books = [{"bids": [[99.9, 10.0]], "asks": [], "session": "always"}]
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and "ask side of SAMPLEUSDT holds only $0.00" in ev["reasons"][0]


def test_a_closed_market_is_said_and_its_numbers_still_count(t):
    tr, rd = t
    rd.books = [{**deep(), "session": "closed"}]
    choose(mode="watch")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["book_check"]["session"] == "closed" and "outside its trading hours" in ev["book_check"]["says"]


def test_no_order_book_for_this_venue_changes_nothing(t, monkeypatch):
    tr, rd = t
    monkeypatch.setattr(fake.FakeAdapter, "BOOK_SOURCE", None, raising=False)
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and "book_check" not in ev and rd.calls == 0
    j = book_check.judge(book_check.look(tr.adapter("demo-exchange"), "SAMPLEUSDT"), {"side": "long", "qty": 1})
    assert j["action"] == "none" and j["says"].startswith("no order book for this venue")


# ---------------------------------------------------------------- the spread and the recorded history

def _spread_verdict(now_bps, usual_bps=None, rows=30, session="always", at="always", **rule):
    """What block says about a deep book with this spread, with ``rows`` recorded snapshots of its usual one."""
    if usual_bps is not None:
        t0 = int(time.time() * 1000)
        for i in range(rows):
            book_record._write(SRC, "ZEPH", {"known_ms": t0 - i * 3_600_000, "session": session,
                                             "spread_bps": usual_bps})
    half = PRICE * now_bps / 2e4
    bk = {**orderbook.normalize([[PRICE - half, 1e6]], [[PRICE + half, 1e6]]), "session": at}
    lk = {"rule": book_check.validate({"mode": "block", "max_cost_bps": 500, "max_cost_share_of_risk": 1.0,
                                       "depth_band_bps": 200, **rule}),
          "symbol": "ZEPH", "at": time.monotonic(), "src": (SRC, "ZEPH"), "book": bk, "error": None}
    j = book_check.judge(lk, {"side": "long", "qty": 1.0, "price": PRICE, "risk_usd": 100.0})
    return j["action"], j["says"]


def test_with_no_history_the_users_own_limit_counts(strat_home):
    assert _spread_verdict(49)[0] == "pass"
    action, says = _spread_verdict(51)
    assert action == "refuse" and "more than your limit of 50 bps" in says


def test_recorded_history_makes_the_spread_limit_tighter(strat_home):
    action, says = _spread_verdict(20, usual_bps=4)
    assert action == "refuse" and "more than 3 times its usual 4.0 bps" in says
    assert _spread_verdict(11)[0] == "pass"      # under three times its usual width


def test_recorded_history_never_makes_the_spread_limit_wider(strat_home):
    action, says = _spread_verdict(80, usual_bps=40)   # three times its usual 40 bps would be 120
    assert action == "refuse" and "more than your limit of 50 bps" in says
    assert _spread_verdict(4, max_spread_bps=2.0)[0] == "refuse"   # also under the 5 bps that is never called wide


def test_too_little_history_or_another_kind_of_session_is_not_its_usual_width(strat_home):
    assert _spread_verdict(20, usual_bps=4, rows=book_check.USUAL_MIN_SNAPSHOTS - 1)[0] == "pass"
    assert _spread_verdict(20, usual_bps=4, session="open", at="closed")[0] == "pass"


# ---------------------------------------------------------------- unreadable, stale, too old

@pytest.mark.parametrize("err", [orderbook.BookUnreadable("the book read timed out after 2 s"),
                                 orderbook.RateLimited("the venue has rate-limited us until 14:05", None),
                                 ValueError("connection reset")])
def test_unreadable_in_block_refuses_by_default_and_says_why(t, err):
    tr, rd = t
    rd.error = err
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and "could not be read" in ev["reasons"][0]
    assert rd.calls == 1


def test_unreadable_with_allow_or_in_watch_goes_ahead_with_a_note(t):
    tr, rd = t
    rd.error = orderbook.BookUnreadable("the book read timed out after 2 s")
    choose(mode="block", unreadable="allow")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and ev["book_check"]["unreadable"]
    assert any("could not read the book" in w for w in ev["warnings"])
    tr.handle_signal(sig(action="exit"), AUTO, RISK)
    choose(mode="watch")
    ev = tr.handle_signal(sig(ago=20), AUTO, RISK)
    assert ev["event"] == "opened" and ev["book_check"]["unreadable"]


def test_a_stale_book_is_never_used(t):
    tr, rd = t
    rd.books = [{**deep(), "stale": True, "stale_why": "the book has not changed slot in 90 s"}]
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and "looks stale" in ev["reasons"][0]


def test_a_crossed_book_from_the_source_is_unreadable(t):
    tr, rd = t
    rd.books = [{"bids": [[101.0, 5.0]], "asks": [[100.0, 5.0]]}]
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and "crossed" in ev["reasons"][0]


def test_a_look_too_old_by_the_time_the_order_is_ready_is_not_used(t, monkeypatch):
    tr, rd = t
    choose(mode="block")
    lk = book_check.look(tr.adapter("demo-exchange"), "SAMPLEUSDT")
    lk["at"] -= book_check.MAX_AGE_S + 1
    j = book_check.judge(lk, {"side": "long", "qty": 1.0, "risk_usd": 2.0})
    assert j["action"] == "refuse" and "s old by the time the order was ready" in j["says"]


# ---------------------------------------------------------------- one look, never a retry

def test_a_refused_entry_is_looked_at_once_and_never_waits(t, monkeypatch):
    tr, rd = t
    rd.books = [thin(), deep()]
    monkeypatch.setattr(trader.time, "sleep", lambda s: pytest.fail("a refused entry never waits for another look"))
    choose(mode="block")
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and rd.calls == 1 and len(events("rejected")) == 1
    assert not tr.positions() and not tr._book_looks


def test_switched_on_after_the_look_counts_as_not_read_and_never_reads_under_the_lock(t, monkeypatch):
    tr, rd = t
    choose(mode="block")
    monkeypatch.setattr(trader.Trader, "_book_look", lambda *a, **k: None)   # it was off when it looked
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and "not read before the order was ready" in ev["reasons"][0]
    assert rd.calls == 0


# ---------------------------------------------------------------- exits and the lock

def test_the_look_is_taken_with_no_lock_held(t):
    tr, rd = t
    choose(mode="block")
    tr.handle_signal(sig(), AUTO, RISK)
    assert rd.lock_held == [False]


def test_exits_never_read_the_book_and_never_wait_for_it(t):
    tr, rd = t
    choose(mode="block", unreadable="refuse")
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    calls = rd.calls
    rd.error = orderbook.BookUnreadable("the book read timed out after 2 s")
    ev = tr.handle_signal(sig(action="exit"), AUTO, RISK)
    assert ev["event"] == "closed" and rd.calls == calls     # an exit reads nothing
    assert tr.handle_signal(sig(ago=20), AUTO, RISK)["event"] == "rejected"   # an entry is still checked
    tr.handle_signal(sig(action="exit"), AUTO, RISK)


def test_a_slow_book_read_does_not_hold_a_close_waiting(t):
    tr, rd = t
    choose(mode="watch")
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    # a second connection's entry with a slow read, while the first position closes
    tr.add_connection("demo-two", {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    rd.delay = 1.5
    th = threading.Thread(target=tr.handle_signal, args=(sig(symbol="OTHERUSDT"), {"connection": "demo-two",
                                                                                 "mode": "auto"}, RISK))
    fake.BOOK["prices"]["OTHERUSDT"] = PRICE
    th.start()
    time.sleep(0.2)   # the read is under way
    t0 = time.monotonic()
    ev = tr._close("demo-exchange:SAMPLEUSDT", "exit signal")
    took = time.monotonic() - t0
    th.join()
    assert ev["event"] == "closed" and took < 1.0


@pytest.mark.parametrize("switch,word", [("kill", "kill switch"), ("stop", "stopped")])
def test_a_switch_thrown_during_a_slow_read_acts_at_once_and_refuses_the_entry(t, switch, word):
    tr, rd = t
    choose(mode="watch")   # also in the mode that never holds an entry back
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    fake.BOOK["prices"]["OTHERUSDT"] = PRICE
    rd.delay, got = 1.0, []
    th = threading.Thread(target=lambda: got.append(tr.handle_signal(sig(symbol="OTHERUSDT"), AUTO, RISK)))
    th.start()
    time.sleep(0.2)   # the read is under way
    t0 = time.monotonic()
    tr.kill(True) if switch == "kill" else tr.set_stop_entries(True)
    took = time.monotonic() - t0
    assert took < 0.6 and th.is_alive()
    assert (switch == "kill") == (not tr.positions())   # the kill switch closed the open one meanwhile
    th.join()
    assert got[0]["event"] == "rejected" and word in " ".join(got[0]["reasons"])
    assert [o[1] for o in fake.BOOK["orders"] if o[0] == "open"] == ["SAMPLEUSDT"]


def test_a_reconcile_round_never_waits_for_a_slow_read(t):
    tr, rd = t
    choose(mode="block")
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    fake.BOOK["prices"]["OTHERUSDT"] = PRICE
    rd.delay = 1.0
    th = threading.Thread(target=tr.handle_signal, args=(sig(symbol="OTHERUSDT"), AUTO, RISK))
    th.start()
    time.sleep(0.2)
    t0 = time.monotonic()
    tr.reconcile()
    tr.check_switch_off()
    assert time.monotonic() - t0 < 0.6 and th.is_alive()
    th.join()


def test_two_connections_each_get_their_own_look(t, monkeypatch):
    tr, rd = t
    tr.add_connection("demo-two", {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    a, b = tr.adapter("demo-exchange"), tr.adapter("demo-two")
    which = {id(a): "THIN", id(b): "DEEP"}
    monkeypatch.setattr(orderbook, "for_adapter", lambda ad, sym: (SRC, which[id(ad)]))
    books = {"THIN": thin(), "DEEP": deep()}
    orderbook.register(SRC, lambda m, timeout_s=2.0, keep_tokens=0.0, **kw: dict(books[m]))
    choose(mode="block")
    one = sig()
    ev_a = tr.handle_signal(one, AUTO, RISK)
    ev_b = tr.handle_signal(one, {"connection": "demo-two", "mode": "auto"}, RISK)
    assert ev_a["event"] == "rejected" and ev_b["event"] == "opened"
    assert ev_b["book_check"]["market"] == "DEEP" and not tr._book_looks


# ---------------------------------------------------------------- approvals and the practice run

def test_an_approval_reads_nothing_until_approved_then_once(t, monkeypatch):
    tr, rd = t
    rd.books = [thin()]
    monkeypatch.setattr(trader.time, "sleep", lambda s: pytest.fail("an approval never waits"))
    choose(mode="block")
    a = tr.handle_signal(sig(), {"connection": "demo-exchange", "mode": "ask"}, RISK)
    assert a["status"] == "pending" and rd.calls == 0
    res = tr.decide(a["id"], True)
    assert res["event"] == "rejected" and "order book check" in res["reasons"][0]
    assert rd.calls == 1 and rd.lock_held == [False] and not tr.positions()


def test_an_approval_with_a_good_book_opens_and_a_skip_reads_nothing(t):
    tr, rd = t
    choose(mode="block")
    a = tr.handle_signal(sig(), {"connection": "demo-exchange", "mode": "ask"}, RISK)
    assert tr.decide(a["id"], True)["event"] == "opened" and rd.calls == 1
    tr.handle_signal(sig(action="exit"), AUTO, RISK)
    b = tr.handle_signal(sig(ago=20), {"connection": "demo-exchange", "mode": "ask"}, RISK)
    tr.decide(b["id"], False)
    assert rd.calls == 1


def test_practice_shows_the_same_check_and_sends_nothing(t):
    tr, rd = t
    rd.books = [thin()]
    choose(mode="block")
    order = tr._size(sig(), {"connection": "demo-exchange"}, RISK, ad=practice.ReadOnlyAdapter(tr.adapter("demo-exchange")))
    row = practice._book_row(practice.ReadOnlyAdapter(tr.adapter("demo-exchange")), "SAMPLEUSDT", order)
    assert row["ok"] is False and "would cost about $" in row["says"] and not fake.BOOK["orders"]
    choose(mode="off")
    assert practice._book_row(practice.ReadOnlyAdapter(tr.adapter("demo-exchange")), "SAMPLEUSDT", order) is None


# ---------------------------------------------------------------- the page, the link, the CLI, backtests

def test_api_without_the_page_only_tightens(api, strat_home):
    code, res = api("/api/book-check", {"mode": "block"}, page=False)
    assert code == 200 and res["book_check"]["mode"] == "block" and res["book_check"]["set_by"] == "script"
    for looser in ({"mode": "off"}, {"mode": "watch"}, {"max_cost_bps": 30}, {"unreadable": "allow"}):
        code, res = api("/api/book-check", looser, page=False)
        assert code == 403 and "dashboard page" in res["error"]
    assert book_check.load()["rule"]["mode"] == "block"
    code, res = api("/api/book-check", {"mode": "off"})
    assert code == 200 and res["book_check"]["chosen_by_you"] is True
    code, res = api("/api/book-check")
    assert code == 200 and res["book_check"]["mode"] == "off" and len(res["history"]) == 2
    assert res["refused_recently"] == []


def test_cli_book_check_refuses_loosening_and_shows_now(strat_home, capsys, t):
    from dashboard import cli
    cli.main(["book-check", "--mode", "watch"])
    out = json.loads(capsys.readouterr().out)
    assert out["book_check"]["mode"] == "watch" and out["says"].startswith("Saved.")
    with pytest.raises(SystemExit):
        cli.main(["book-check", "--mode", "off"])
    assert "dashboard page" in json.loads(capsys.readouterr().out)["error"]
    cli.main(["book-check", "--now", "--symbol", "SAMPLE", "--source", SRC, "--order-usd", "35", "--risk-usd", "1"])
    out = json.loads(capsys.readouterr().out)
    assert out["now"]["action"] in ("note", "pass") and out["now"]["detail"]["notional_usd"] == 35.0


def test_cli_book_shows_cost_to_buy_and_sell(strat_home, capsys, t):
    from dashboard import cli
    cli.main(["book", "SAMPLE", "--source", SRC, "--order-usd", "35", "--order-usd", "500"])
    out = json.loads(capsys.readouterr().out)
    assert [o["order_usd"] for o in out["orders"]] == [35.0, 500.0]
    assert out["orders"][0]["buy"]["cost_usd"] >= 0 and "filling $35 would cost about" in out["says"]
    assert out["bid_10"] > 0 and out["session"] == "always"


def test_backtest_note_only_when_the_check_is_on(strat_home):
    from dashboard import cli
    res = {}
    cli._book_not_applied(res)
    assert res == {}
    choose(mode="watch")
    cli._book_not_applied(res, says := [])
    assert res["book_check"]["applied"] is False and says == [book_check.BACKTEST_NOTE]


def test_what_if_groups_these_refusals():
    groups = dict(whatif._REASON_GROUPS)
    assert groups[book_check.PHRASE] == "book_check"
    first = [p for p, _g in whatif._REASON_GROUPS]
    assert first.index(book_check.PHRASE) < first.index("minimum") < first.index("notional")


def test_api_names_which_connected_venues_have_a_book(api, strat_home, monkeypatch):
    from dashboard import trader as trader_mod
    monkeypatch.setattr(trader_mod.Trader, "connections", lambda self: {
        "with-book": {"kind": "fortell"}, "no-book": {"kind": "ccxt", "exchange": "binance"}, "odd": {"kind": "??"}})
    code, res = api("/api/book-check")
    assert code == 200
    assert {v["name"]: v["has_book"] for v in res["venues"]} == {"with-book": True, "no-book": False, "odd": False}
    assert "usual_order_usd" in res
