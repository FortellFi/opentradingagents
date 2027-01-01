"""The read before an entry at a busy candle close (reqbudget.py priority and reserve,
providers/phoenix.py ENTRY_RESERVE and PRIORITY_PER_MIN): six entry reads and 29 candle reads in
the same second all get through, the entry reads first and within their limit, never more requests
than the bucket allows, candle reads not starved; off keeps no reserve; a budget that stays busy is
"cannot be read", never a venue outage; a failed entry keeps its book check.

No network: a made-up Phoenix answers at once. Time is scaled: the bucket runs 40 times faster
than the real one (20 a second, burst 5), so the real 10 s budget wait is 0.25 s here."""
import io
import json
import threading
import time

import pytest

from dashboard import book_check, orderbook, reqbudget, state, trader
from dashboard.adapters import AdapterError, fake
from dashboard.providers import phoenix

SCALE = 40.0
RATE = phoenix.RATE_PER_SEC * SCALE        # 20 a second
BURST = phoenix.RATE_BURST                 # 5, as live


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def fast_venue(strat_home, monkeypatch):
    for d in (phoenix._slot_ref, phoenix._last_book, phoenix._sessions, phoenix._names):
        d.clear()
    phoenix._prio_counter.reset()
    grants = []
    bucket = reqbudget.TokenBucket(RATE, BURST)
    monkeypatch.setattr(phoenix, "_bucket", bucket)
    real_record = phoenix._counter.record

    def record():
        grants.append(time.monotonic())
        real_record()
    monkeypatch.setattr(phoenix._counter, "record", record)

    def urlopen(req, timeout=None):
        url = req.full_url
        if "/view/orderbook/" in url:
            name = url.rsplit("/", 1)[1]
            return Resp(json.dumps({"slot": 9, "symbol": name, "bids": [[99.9, 10.0]],
                                    "asks": [[100.1, 10.0]]}).encode())
        if "/candles/" in url:
            return Resp(b"[]")
        import urllib.error
        raise urllib.error.HTTPError(url, 404, "x", {}, io.BytesIO(b'{"error":"market_calendar_not_configured"}'))
    monkeypatch.setattr(phoenix.urllib.request, "urlopen", urlopen)
    return bucket, grants


def test_six_entries_and_29_candle_reads_at_one_close(fast_venue):
    bucket, grants = fast_venue
    phoenix.set_entry_reserve(True)
    assert bucket.reserve == phoenix.ENTRY_RESERVE == 2.0
    # the 6 sessions' calendars are known already, so each entry read is one request
    for i in range(6):
        phoenix._sessions[f"E{i}"] = {"session": "always", "change_ms": None, "until_ms": 2 ** 62}
    start = threading.Event()
    waits, errors, candles_done = {}, [], []

    def candle(i):
        start.wait()
        phoenix._fetch(phoenix.URL + f"C{i}?timeframe=1h")
        candles_done.append(i)

    def entry(i):
        start.wait()
        t0 = time.monotonic()
        try:
            orderbook.read("phoenix", f"E{i}", timeout_s=2.0 / SCALE, priority=True,
                           budget_wait_s=book_check.BUDGET_WAIT_S / SCALE)
            waits[i] = time.monotonic() - t0
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    ths = [threading.Thread(target=candle, args=(i,)) for i in range(29)] + \
          [threading.Thread(target=entry, args=(i,)) for i in range(6)]
    for th in ths:
        th.start()
    t0 = time.monotonic()
    start.set()
    for th in ths:
        th.join(timeout=10)
    assert not errors and len(waits) == 6, errors
    # each entry read inside the (scaled) budget wait: two from the reserve, the rest one per refill
    # (and a moment for a slow computer to wake the thread: 0.05 s here is 2 s of the real 10)
    assert max(waits.values()) <= book_check.BUDGET_WAIT_S / SCALE + 0.05
    assert sorted(waits.values())[1] < 1.0 / RATE      # the reserve: two at once
    assert len(candles_done) == 29                     # candle reads all got through too
    # never more requests than the bucket allows at any moment (its burst plus its rate)
    for k, at in enumerate(sorted(grants), start=1):
        assert k <= BURST + RATE * (at - t0) + 1.0
    phoenix.set_entry_reserve(False)


def test_while_a_priority_read_waits_a_candle_read_takes_nothing():
    now = [0.0]
    b = reqbudget.TokenBucket(1.0, 5.0, clock=lambda: now[0], sleep=lambda s: None)
    for _ in range(5):
        b.acquire()
    b._prio_waiting = 1
    now[0] = 1.0                                       # one token back
    got = []
    th = threading.Thread(target=lambda: (b.acquire(), got.append(1)), daemon=True)
    th.start()
    time.sleep(0.05)
    assert not got                                     # it waits behind the priority read
    assert b.try_acquire(1, priority=True)
    b._prio_waiting = 0
    now[0] = 2.0
    th.join(timeout=2)
    assert got == [1]


def test_reserve_off_is_the_old_bucket_exactly():
    a, b = (reqbudget.TokenBucket(0.5, 5.0, clock=lambda: 0.0, sleep=lambda s: None) for _ in range(2))
    b.reserve = 0.0
    taken = [a.try_acquire(1), b.try_acquire(1)]
    for _ in range(4):
        a.acquire()
        b.acquire()
    assert taken == [True, True] and a.tokens() == b.tokens() == 0.0
    r = reqbudget.TokenBucket(0.5, 5.0, clock=lambda: 0.0, sleep=lambda s: None)
    r.reserve = 2.0
    assert [r.try_acquire(1) for _ in range(4)] == [True, True, True, False]   # plain reads leave 2
    assert r.try_acquire(1, priority=True) and r.try_acquire(1, priority=True)


def test_priority_is_capped_so_candle_reads_are_not_starved(fast_venue, monkeypatch):
    monkeypatch.setattr(phoenix, "PRIORITY_PER_MIN", 2)
    seen = []
    real = phoenix._bucket.try_acquire
    monkeypatch.setattr(phoenix._bucket, "try_acquire",
                        lambda n=1, max_wait=0.0, keep=0.0, priority=False: (seen.append(priority),
                                                                              real(n, max_wait, keep, priority))[1])
    for i in range(3):
        phoenix._sessions[f"P{i}"] = {"session": "always", "change_ms": None, "until_ms": 2 ** 62}
        orderbook.read("phoenix", f"P{i}", priority=True, budget_wait_s=1.0)
    assert seen == [True, True, False]                 # past the cap a book read waits in line


def test_off_keeps_no_reserve_and_on_keeps_it(strat_home, monkeypatch):
    b = reqbudget.TokenBucket(0.5, 5.0)
    monkeypatch.setattr(phoenix, "_bucket", b)
    book_check.load()
    assert b.reserve == 0.0
    book_check.set_rule({"mode": "watch"}, source="cli", page=False)
    assert b.reserve == phoenix.ENTRY_RESERVE
    book_check.set_rule({"mode": "off"}, source="dashboard", page=True)
    book_check.load()
    assert b.reserve == 0.0


# ---------------------------------------------------------------- in the trader

SRC = "made-up-budget"
AUTO = {"connection": "demo-exchange", "mode": "auto"}
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 10.0, "allow_short": True}


@pytest.fixture
def tr(strat_home, monkeypatch):
    state.set_limit("max_notional_usd", 100_000.0)
    fake.reset(balance=10_000, prices={"SAMPLEUSDT": 100.0})
    t = trader.Trader(state.load_config())
    t.add_connection("demo-exchange", {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    monkeypatch.setattr(fake.FakeAdapter, "BOOK_SOURCE", SRC, raising=False)
    yield t
    with orderbook._LOCK:
        orderbook._READERS.pop(SRC, None)


def sig():
    from dashboard import signals
    return signals.make("sample-trend", "0.1.0", "SAMPLEUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                        "long", 100.0, 98.0, 104.0, "test")


def test_the_entry_read_asks_for_priority_and_the_budget_wait(tr):
    asked = []

    def reader(m, timeout_s=2.0, keep_tokens=0.0, **kw):
        asked.append(kw)
        return {"bids": [[99.99, 1e6]], "asks": [[100.01, 1e6]], "session": "always"}
    orderbook.register(SRC, reader)
    book_check.set_rule({"mode": "block"}, source="cli", page=False)
    assert tr.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    assert asked == [{"priority": True, "budget_wait_s": book_check.BUDGET_WAIT_S}]


@pytest.mark.parametrize("unreadable,event", [("refuse", "rejected"), ("allow", "opened")])
def test_a_budget_still_busy_after_the_wait_follows_the_cannot_be_read_choice(tr, unreadable, event):
    def busy(m, **kw):
        raise orderbook.BudgetBusy("the shared request budget is busy with trading reads right now")
    orderbook.register(SRC, busy)
    book_check.set_rule({"mode": "block", "unreadable": unreadable}, source="dashboard", page=True)
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == event
    text = " ".join(ev.get("reasons") or ev.get("warnings") or [])
    assert "could not" in text and "budget is busy" in text


def test_a_failed_entry_keeps_its_book_check(tr, monkeypatch):
    orderbook.register(SRC, lambda m, **kw: {"bids": [[99.99, 1e6]], "asks": [[100.01, 1e6]], "session": "always"})
    book_check.set_rule({"mode": "watch"}, source="cli", page=False)

    def refused(self, *a, **k):
        raise AdapterError("the venue answered 500: internal server error")
    monkeypatch.setattr(fake.FakeAdapter, "open", refused)
    ev = tr.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "failed" and ev["book_check"]["would"] == "pass"
    assert ev["book_check"]["expected_cost_usd"] is not None and ev["book_check"]["mid"] == 100.0
