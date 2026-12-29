"""The order book check and a signal that first closes a position (``Trader.handle_signal``): the close
goes out before the book is read, once and under the same rules as with the check off, and the entry
then goes through the whole path again. A change of the strategy's setting during the read wins over
the read. With the check off nothing differs.

Made-up data only: a made-up book source, a demo-exchange fake connection, a sample strategy."""
import threading
import time

import pytest

from dashboard import adapters, book_check, deployments, entry_retry, orderbook, signals, state, trader
from dashboard.adapters import fake

SRC, CONN, H4 = "made-up-book", "demo-exchange", 4 * 3_600_000
KEY = f"{CONN}:ZEPH"
AUTO = {"connection": CONN, "mode": "auto"}
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
LONG_ONLY = {**RISK, "allow_short": False}


@pytest.fixture
def t(strat_home, monkeypatch):
    fake.reset(balance=10_000, prices={"ZEPH": 100.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    deploy()
    monkeypatch.setattr(fake.FakeAdapter, "BOOK_SOURCE", SRC, raising=False)
    tr.reads = []       # what was held at each read of the book, and whether the engine's lock was
    tr.during = None    # what happens elsewhere while the book is read

    def reader(market, **kw):
        tr.reads.append((sorted(tr.positions()), tr.lock._is_owned()))
        if tr.during:
            tr.during()
        return {"bids": [[99.99, 1e6]], "asks": [[100.01, 1e6]], "session": "always"}
    orderbook.register(SRC, reader)
    yield tr
    with orderbook._LOCK:
        orderbook._READERS.pop(SRC, None)


def deploy(approval="auto", **k):
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": "ZEPH", "mode": "live",
                                           "venue": CONN, "approval": approval, **k}])


def sig(action="long", age_s=0.0, strategy="sample-trend", **k):
    stop, target = (95.0, 120.0) if action == "long" else (105.0, 80.0)
    return {**signals.make(strategy, "0.1.0", "ZEPH", H4, "4h", int((time.time() - age_s) * 1000) - H4, action,
                           100.0, stop, target, "t"), **k}


def held(tr, mode="off", **k):
    """A long opened with the check off, then the check set to ``mode``."""
    assert tr.handle_signal(sig(age_s=60, **k), AUTO, RISK)["event"] == "opened"
    if mode != "off":
        book_check.set_rule({"mode": mode}, source="dashboard", page=True)
    fake.BOOK["orders"].clear()


def sent():
    return [o[0] for o in fake.BOOK["orders"] if o[0] in ("open", "close")]


def rows(*events):
    return [r for r in trader._journal_rows()[0] if not events or r["event"] in events]


def plain(r):
    """A journal row without what differs from one run to the next: times and made-up order ids."""
    return {k: v for k, v in r.items() if k not in ("at", "opened_at", "closed_at", "timing", "delay", "order_id",
                                                    "stop_order_id", "book_check", "duration_s", "signal", "next_try")}


@pytest.mark.parametrize("mode", ["watch", "block"])
def test_a_reversal_closes_before_the_book_is_read_and_only_once(t, mode):
    held(t, mode)
    ev = t.handle_signal(sig("short"), AUTO, RISK)
    assert ev["event"] == "opened" and ev["side"] == "short" and ev["book_check"]["would"] == "pass"
    assert sent() == ["close", "open"] and len(rows("closed")) == 1
    assert t.reads == [([], False)]   # one read, with nothing held any more and no lock held


@pytest.mark.parametrize("mode", ["watch", "block"])
def test_a_slow_read_does_not_hold_the_close_of_its_own_reversal(t, mode):
    held(t, mode)
    t.during = lambda: time.sleep(1.0)
    th = threading.Thread(target=t.handle_signal, args=(sig("short"), AUTO, RISK))
    th.start()
    time.sleep(0.4)
    assert sent() == ["close"] and th.is_alive()   # closed at once; the entry still waits for its read
    th.join()
    assert sent() == ["close", "open"]


def test_a_short_the_strategy_may_not_take_closes_and_reads_nothing(t):
    held(t, "block")
    ev = t.handle_signal(sig("short"), AUTO, LONG_ONLY)
    assert ev["event"] == "closed" and "it does not short" in ev["reason"]
    assert sent() == ["close"] and t.reads == []


def fresh_records():
    for f in (trader.JOURNAL, trader.POSITIONS, entry_retry.FILE, book_check.FILE):
        if (state.home() / f).exists():
            (state.home() / f).unlink()


def _same_as_off(t, mode, before, signal, risk=RISK):
    """Run one signal with the check off and then on, over the same position: what comes back, what is
    sent and what is written must be equal. Returns the answer."""
    out = []
    for m in ("off", mode):
        fake.reset(balance=10_000, prices={"ZEPH": 100.0})
        fresh_records()
        held(t, m)
        before()
        ev = t.handle_signal(dict(signal), AUTO, risk)
        out.append((ev and plain(ev), sent(), [plain(r) for r in rows() if r["event"] != "book_check_set"],
                    sorted(t.positions())))
    assert out[0] == out[1]
    return ev


@pytest.mark.parametrize("mode", ["watch", "block"])
def test_every_refusal_before_the_entry_is_the_one_of_today_and_reads_nothing(t, mode, monkeypatch):
    other = _same_as_off(t, mode, lambda: None, sig("short", strategy="box-fade"))
    assert other["event"] == "rejected" and "already has a position from sample-trend" in other["reasons"][0]
    assert _same_as_off(t, mode, lambda: None, sig("long")) is None          # already in it
    mark = lambda: state.write_json(trader.POSITIONS, {KEY: {**t.positions()[KEY], "fingerprint": "v1"}})
    assert _same_as_off(t, mode, mark, sig("short", fingerprint="v2")) is None   # another version's position

    def refuse():
        def no(self, *a, **k):
            raise adapters.AdapterError("the venue refused the close")
        monkeypatch.setattr(fake.FakeAdapter, "close", no)
    kept = _same_as_off(t, mode, refuse, sig("short"))
    assert kept["event"] != "closed" and sent() == [] and list(t.positions()) == [KEY]   # still open: no entry
    assert t.reads == []


@pytest.mark.parametrize("what,word", [("kill", "kill switch"), ("stop", "stopped"), ("expired", "expired"),
                                       ("taken", "already has a position from box-fade")])
def test_what_happens_during_the_read_stops_the_entry(t, what, word):
    held(t, "watch")
    s = sig("short")

    def during():
        if what == "kill":
            t.kill(True)
        elif what == "stop":
            t.set_stop_entries(True)
        elif what == "expired":
            s["expires_at"] = time.time() - 1
        else:
            state.write_json(trader.POSITIONS, {KEY: {"connection": CONN, "symbol": "ZEPH", "strategy": "box-fade",
                                                      "side": "long", "qty": 1.0, "entry": 100.0, "stop": 95.0}})
    t.during = during
    ev = t.handle_signal(s, AUTO, RISK)
    assert ev["event"] in ("rejected", "skipped") and word in str(ev.get("reasons") or ev.get("reason"))
    assert sent() == ["close"] and len(t.reads) == 1


def test_the_entry_record_still_allows_each_signal_one_entry(t):
    held(t, "block")
    s = sig("short")
    t.during = lambda: entry_retry.begin(s, CONN)   # another caller took this signal meanwhile
    assert t.handle_signal(dict(s), AUTO, RISK) is None
    assert sent() == ["close"] and entry_retry.get(entry_retry.record_id(s, CONN))["state"] == "trying"


class Stopped(BaseException):
    """The program ends at this point."""


def test_a_stop_between_the_close_and_the_entry_leaves_what_it_leaves_today(t, monkeypatch):
    def stopped(*a, **k):
        raise Stopped()
    left = {}
    for mode in ("off", "block"):
        fake.reset(balance=10_000, prices={"ZEPH": 100.0})
        fresh_records()
        held(t, mode)
        with monkeypatch.context() as mp:
            if mode == "off":   # today: between the close and the entry's record
                mp.setattr(entry_retry, "begin", stopped)
            else:               # now: also while the book is read
                t.during = stopped
            with pytest.raises(Stopped):
                t.handle_signal(sig("short"), AUTO, RISK)
        t.during = None
        left[mode] = (t.positions(), sent(), [plain(r) for r in rows() if r["event"] != "book_check_set"],
                      [r["state"] for r in entry_retry.status()])
        assert not t._book_looks
        # and the next run takes the entry, as it would today
        assert trader.Trader(state.load_config()).handle_signal(sig("short"), AUTO, RISK)["event"] == "opened"
        assert sent() == ["close", "open"]
    assert left["off"] == left["block"] and left["off"][0] == {}


def test_off_takes_the_one_path_it_always_took(t, monkeypatch):
    calls = []
    real = trader.Trader._handle_signal
    monkeypatch.setattr(trader.Trader, "_handle_signal", lambda self, *a, **k: calls.append((a, k)) or real(self, *a, **k))
    monkeypatch.setattr(orderbook, "read", lambda *a, **k: pytest.fail("off reads nothing"))
    held(t)
    s = sig("short")
    assert t.handle_signal(s, AUTO, RISK)["event"] == "opened"
    assert calls[1:] == [((s, AUTO, RISK, None), {})] and sent() == ["close", "open"]


@pytest.mark.parametrize("change,word", [
    (lambda: deploy("off"), "changed from Auto to Off while the order book was read"),
    (lambda: deploy("ask"), "changed from Auto to Ask while the order book was read"),
    (lambda: state.write_json("deployments.json", []), "removed from this connection while the order book was read"),
    (lambda: deploy(fingerprint="v2"), "another version while the order book was read"),
    (lambda: (state.home() / "deployments.json").write_text("{not json"), "could not be read after the order book")])
@pytest.mark.parametrize("reversal", [False, True])
def test_a_setting_changed_during_the_read_sends_nothing_and_never_holds_the_close(t, change, word, reversal):
    if reversal:
        held(t, "watch", fingerprint="v1")
    else:
        book_check.set_rule({"mode": "watch"}, source="dashboard", page=True)
    t.during = change
    ev = t.handle_signal(sig("short", fingerprint="v1"), AUTO, RISK)
    assert ev["event"] == "skipped" and word in ev["reason"] and "nothing was sent" in ev["reason"]
    assert sent() == (["close"] if reversal else []) and not t.positions() and len(t.reads) == 1
    assert rows("skipped")[-1]["reason"] == ev["reason"]


@pytest.mark.parametrize("reversal", [False, True])
def test_a_rule_that_switched_it_off_during_the_read_is_named(t, reversal):
    if reversal:
        held(t, "watch")
    else:
        book_check.set_rule({"mode": "watch"}, source="dashboard", page=True)
    t.during = lambda: deploy("off", switched_off={"reason": "3 losses in a row", "at": int(time.time())})
    ev = t.handle_signal(sig("short"), {**AUTO, "deployed": True}, RISK)
    assert ev["event"] == "skipped" and ev["reason"] == "switched off by your rule: 3 losses in a row"
    assert sent() == (["close"] if reversal else []) and rows("skipped")[-1]["reason"] == ev["reason"]


def test_an_exit_is_never_held_back_by_the_setting(t):
    held(t, "block")
    (state.home() / "deployments.json").write_text("{not json")
    assert t.handle_signal(sig("exit"), AUTO, RISK)["event"] == "closed" and t.reads == []


def test_a_setting_that_did_not_change_and_a_signal_with_no_deployment_still_enter(t):
    book_check.set_rule({"mode": "block"}, source="dashboard", page=True)
    deploy(fingerprint="v1")
    assert t.handle_signal(sig("long", fingerprint="v1"), AUTO, RISK)["event"] == "opened"
    t.handle_signal(sig("exit"), AUTO, RISK)
    state.write_json("deployments.json", [])   # the trader driven directly, by a script: no setting to change
    assert t.handle_signal(sig("long", age_s=30), AUTO, RISK)["event"] == "opened"


@pytest.mark.parametrize("path", ["auto", "approval"])
def test_a_limit_tightened_during_the_read_sizes_the_entry(t, path):
    book_check.set_rule({"mode": "watch"}, source="dashboard", page=True)
    state.set_limit("max_risk_per_trade_usd", 50.0)
    t.during = lambda: state.set_limit("max_risk_per_trade_usd", 5.0)
    if path == "auto":
        ev = t.handle_signal(sig(), AUTO, RISK)
    else:
        ev = t.decide(t.handle_signal(sig(), {**AUTO, "mode": "ask"}, RISK)["id"], True)
    assert ev["event"] == "opened" and len(t.reads) == 1
    assert ev["qty"] * 5.0 <= 5.0 + 1e-9   # the stop is 5 away: at most $5 of risk
