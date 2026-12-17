"""Every connection is checked as the dashboard starts, and the page can say when each was
last checked, or why it could not be (issue #55). No network: the fake exchange."""
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import AdapterError, fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long"):
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000, action,
                        60_000.0, 59_400.0, 61_200.0, "test")


@pytest.fixture
def reads(monkeypatch):
    """Count the venue reads: position() and foreign_positions()."""
    n = {"position": 0, "foreign": 0}
    real = fake.FakeAdapter.position

    def position(ad, symbol):
        n["position"] += 1
        return real(ad, symbol)

    def foreign(ad):
        n["foreign"] += 1
        return fake.BOOK.get("foreign", [])   # this venue can list them; none by default

    monkeypatch.setattr(fake.FakeAdapter, "position", position)
    monkeypatch.setattr(fake.FakeAdapter, "foreign_positions", foreign)
    return n


def test_the_first_round_checks_every_connection_without_waiting_for_its_pace(t, reads):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    t.add_connection("idle", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t.reconcile()
    checks = t.checks()
    assert checks["test"]["ok"] is True and checks["test"]["checked_at"] >= int(time.time()) - 2
    assert checks["test"]["positions"] == 1
    # the connection with nothing of ours open is read too, for what else is on the account
    assert checks["idle"]["ok"] is True and checks["idle"]["checked_at"]
    assert reads["position"] == 1 and reads["foreign"] == 2


def test_an_idle_connection_is_not_read_every_round(t, reads):
    t.reconcile()
    t.reconcile()
    assert reads["foreign"] == 1          # the next read waits out IDLE_CHECK_EVERY
    t._checked_at["test"] -= trader.IDLE_CHECK_EVERY
    t.reconcile()
    assert reads["foreign"] == 2


def test_a_check_that_fails_says_why_and_keeps_the_last_good_time(t, monkeypatch):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    t.reconcile()
    good = t.checks()["test"]["checked_at"]

    def down(ad, symbol):
        raise AdapterError("Fortell has rate-limited this key until 14:05; not calling it until then")

    monkeypatch.setattr(fake.FakeAdapter, "position", down)
    t._checked_at.clear()
    t.reconcile()
    ck = t.checks()["test"]
    assert ck["ok"] is False and "rate-limited" in ck["error"]
    assert ck["checked_at"] == good and ck["failed_at"] >= good
    assert "test:BTCUSDT" in t.positions()        # a failed read never drops the position


def test_the_cli_reads_the_last_dashboards_checks_and_says_when_they_are_old(t):
    """`opentradingagents trading` runs in its own process: it has checked nothing itself, so
    it shows what the dashboard last saw, and flags it when nothing has checked for a while."""
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    t.reconcile()
    other = trader.Trader(state.load_config())
    ck = other.summary()["checks"]["test"]
    assert ck["ok"] is True and ck["stale"] is False
    saved = state.read_json(trader.CHECKS, {})
    saved["test"]["checked_at"] -= 3600
    state.write_json(trader.CHECKS, saved)
    assert trader.Trader(state.load_config()).checks()["test"]["stale"] is True


def test_a_connection_never_checked_says_so(t):
    ck = t.checks()["test"]
    assert ck["checked_at"] is None and "only checked while the dashboard runs" in ck["note"]


def test_positions_opened_elsewhere_are_surfaced_and_journalled_once(t, reads):
    fake.BOOK["foreign"] = [{"symbol": "ARM", "side": "long", "entry": 165.1}]
    t.reconcile()
    t._checked_at.clear()
    t.reconcile()
    assert t.checks()["test"]["foreign"] == [{"symbol": "ARM", "side": "long", "entry": 165.1}]
    evs = [e for e in trader.journal() if e["event"] == "foreign_positions"]
    assert len(evs) == 1 and evs[0]["connection"] == "test"
    assert evs[0]["reason"] == "positions opened elsewhere on this account"


def test_a_venue_that_cannot_list_other_positions_is_not_read_when_idle(t):
    """The default adapter cannot tell who opened a position (foreign_positions is None):
    with nothing of ours open, nothing is read, and the page says so instead of a time."""
    t.reconcile()
    ck = t.checks()["test"]
    assert ck["ok"] is True and ck["checked_at"] is None and ck["foreign"] is None
    assert ck["note"] == "nothing of this app's is open here"
