"""The reconcile thread against the signal threads.

``Trader.reconcile`` runs on its own thread (``dashboard.reconcile_loop``) while each signal is
handled on another. These tests pause reconcile inside its network read of the venue, do
something on the signal side, then let reconcile finish, so each race happens every run.
"""
import threading
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", stop=59_400.0, target=61_200.0, symbol="BTCUSDT", ago=30):
    return signals.make("s1", "0.1.0", symbol, 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, stop, target, "test")


def eth_sig():
    return signals.make("s1", "0.1.0", "ETHUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                        "long", 3_000.0, 2_970.0, 3_060.0, "test")


def first_miss(t):
    """A reconcile round that does not see BTC at the venue, a while ago: the round below is
    then the second read in a row to miss it, the one that books the close."""
    t.reconcile()
    for c in list(t._checked_at):
        t._checked_at[c] -= 61
    for miss in t._missing.values():
        miss["last_at"] -= 61


def closed_events():
    return [e for e in trader.journal(1000) if e["event"] == "closed"]


class PausedRead:
    """Make reconcile's venue read of ``symbol`` wait until the test releases it: a slow network
    read. It answers with what the venue holds when the reply arrives, or, with ``stale=True``,
    with what it held when the request went out."""

    def __init__(self, monkeypatch, symbol="BTCUSDT", stale=False):
        self.reading, self.go = threading.Event(), threading.Event()
        self.symbol, self.armed = symbol, True
        real = fake.FakeAdapter.position

        def position(ad, sym):
            seen = real(ad, sym)
            if sym == self.symbol and self.armed and threading.current_thread().name == "reconcile":
                self.armed = False
                self.reading.set()
                assert self.go.wait(10), "test never released the paused read"
                if not stale:
                    seen = real(ad, sym)
            return seen

        monkeypatch.setattr(fake.FakeAdapter, "position", position)

    def start(self, tr):
        self.out = {}
        th = threading.Thread(target=lambda: self.out.setdefault("r", tr.reconcile()), name="reconcile")
        th.start()
        assert self.reading.wait(10), "reconcile never read the venue"
        return th

    def finish(self, th):
        self.go.set()
        th.join(10)
        assert not th.is_alive()
        return self.out.get("r")


def test_exit_signal_during_a_reconcile_pass_is_journalled_once(t, monkeypatch):
    """Seen live: "closed DELL exit signal" then "closed DELL stop-loss hit at the exchange".
    Reconcile held a copy of the position from before the exit signal closed it, then found it
    gone at the venue and journalled a second close with a guessed reason."""
    t.handle_signal(sig(), AUTO, RISK)
    paused = PausedRead(monkeypatch)
    th = paused.start(t)                                   # reconcile has its copy and is reading
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), AUTO, RISK)          # the exit signal closes it meanwhile
    assert ev["event"] == "closed" and ev["reason"] == "exit signal"
    paused.finish(th)
    closes = closed_events()
    assert len(closes) == 1, closes
    assert closes[0]["reason"] == "exit signal" and closes[0]["pnl"] == pytest.approx(0.083 * 600)
    assert t.positions() == {}


def test_a_position_opened_during_a_reconcile_pass_is_kept(t, monkeypatch):
    """Reconcile wrote back its stale copy of positions.json, erasing a position opened while
    it was reading the venue: open at the exchange, tracked by nothing."""
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"].pop("BTCUSDT")                  # BTC's stop fired at the venue
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    first_miss(t)
    paused = PausedRead(monkeypatch)
    th = paused.start(t)
    ev = t.handle_signal(eth_sig(), AUTO, RISK)            # a new ETH position opens meanwhile
    assert ev["event"] == "opened"
    paused.finish(th)
    assert "test:ETHUSDT" in t.positions(), "the ETH position was dropped from positions.json"
    assert "test:BTCUSDT" not in t.positions()
    assert [e["symbol"] for e in closed_events()] == ["BTCUSDT"]


def test_a_stale_read_never_closes_the_position_that_replaced_it(t, monkeypatch):
    """Reconcile read "flat" for the old long; before it acted, a reversal signal closed that
    long and opened a short on the same market. The stale read must not erase the short, journal
    the long twice, or cancel the short's stop."""
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"].pop("BTCUSDT")                  # the long's stop fired at the venue
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    first_miss(t)
    paused = PausedRead(monkeypatch, stale=True)
    th = paused.start(t)                                   # reconcile read None for the long
    fake.BOOK["exit_fills"] = {}
    short = t.handle_signal(sig("short", stop=60_600.0, target=58_800.0, ago=20), AUTO, RISK)
    assert short["event"] == "opened" and short["side"] == "short"
    paused.finish(th)
    held = t.positions().get("test:BTCUSDT")
    assert held and held["side"] == "short" and held["order_id"] == short["order_id"]
    assert ("stop", "BTCUSDT", 60_600.0) in fake.BOOK["orders"], "the short's stop was cancelled"
    assert len(closed_events()) == 1


def test_exit_signal_after_the_venue_already_closed_records_the_real_fill(t):
    """Seen live: "closed DELL exit signal pnl None" -- the stop had already fired, the venue
    had nothing to close, and the journal got no exit price and no result. The close is recorded
    once, from the venue's own fill, with the reason that actually closed it. One read that does
    not show the position is not enough to call it closed (and cancel its stop): the second,
    fresh read confirms it."""
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"].pop("BTCUSDT")
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.5, "pnl": -50.3}
    ev = t.handle_signal(sig("flat"), AUTO, RISK)
    assert ev["event"] != "closed" and "test:BTCUSDT" in t.positions()
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", [])       # nothing cancelled on one read
    for miss in t._missing.values():                            # the next round, a while later
        miss["last_at"] -= trader.MISS_CONFIRM_SECONDS
    t._checked_at.clear()
    t.reconcile()
    closed = closed_events()
    assert len(closed) == 1
    assert closed[0]["exit"] == 59_400.0 and closed[0]["pnl"] == -50.3
    assert closed[0]["reason"] == "stop-loss hit at the exchange"
    t._checked_at.clear()
    t.reconcile()
    assert len(closed_events()) == 1
    assert t.positions() == {}


def test_a_close_without_a_price_reads_the_fill_from_the_venue(t, monkeypatch):
    """Seen live: "closed ... exit None pnl None" -- the venue took the close but its reply had
    no price. The fill is then read the way reconcile reads one."""
    t.handle_signal(sig(), AUTO, RISK)
    real_close = fake.FakeAdapter.close

    def close(ad, symbol):
        res = real_close(ad, symbol)
        return {**res, "price": None}

    monkeypatch.setattr(fake.FakeAdapter, "close", close)
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 60_500.0, "qty": 0.083, "fee": 1.0}
    ev = t.handle_signal(sig("flat"), AUTO, RISK)
    assert ev["event"] == "closed" and ev["reason"] == "exit signal"
    assert ev["exit"] == 60_500.0 and ev["pnl"] == pytest.approx(0.083 * 500 - 1.0)
    assert ev["estimated"] is False


def test_kill_switch_and_reconcile_journal_one_close(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    held = fake.BOOK["positions"].pop("BTCUSDT")       # one bad read missed it...
    first_miss(t)
    fake.BOOK["positions"]["BTCUSDT"] = held             # ...it is still open at the venue
    paused = PausedRead(monkeypatch)
    th = paused.start(t)
    res = t.kill(True)
    assert len(res["closed"]) == 1
    paused.finish(th)
    assert len(closed_events()) == 1 and t.positions() == {}
