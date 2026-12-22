"""A position that is still open is never booked closed only because the venue's reads stop
showing it. A fault-injection run did that: a few account reads in a row listed no position and
no stop, the app booked the position closed at an estimate, and it stayed open at the venue with
nothing tracking it.

On a venue that lists its closed deals (``LISTS_DEALS``) a miss is booked only once its deal is
listed. Until then it stays on the books, shown as missing, and the user is told once. After
MISS_PROTECTED_MAX_SECONDS it is booked as an estimate, and that is said. Fakes only, no network."""
import time

import pytest

from dashboard import signals, state, trader
from dashboard.adapters import AdapterError, fake

KEY = "test:BTCUSDT"


@pytest.fixture
def t(monkeypatch):
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    monkeypatch.setattr(fake.FakeAdapter, "LISTS_DEALS", True, raising=False)
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: False, raising=False)
    calls, real = [], fake.FakeAdapter.exit_fills

    def counted(ad, symbol, side, since_ms):
        calls.append(symbol)
        got = real(ad, symbol, side, since_ms)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(fake.FakeAdapter, "exit_fills", counted)
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    sig = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                       "long", 60_000.0, 59_400.0, 61_200.0, "test")
    assert tr.handle_signal(sig, {"connection": "test", "mode": "auto"}, {"risk_per_trade_pct": 1.0})["event"] == "opened"
    tr.calls = calls
    return tr


def gone():
    """The reads stop showing it: a read that is wrong, or a real close."""
    fake.BOOK["positions"].pop("BTCUSDT", None)


def rounds(t, n, gap=61):
    for _ in range(n):
        for c in list(t._checked_at):
            t._checked_at[c] -= gap
        for m in t._missing.values():
            m["last_at"] -= gap
            m["since"] -= gap
        t.reconcile()


def rows(name):
    return [e for e in trader.journal(500) if e["event"] == name]


def qty():
    return rows("opened")[0]["qty"]


def deal(share=1.0, **kw):
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": qty() * share, "fee": 2.0, "pnl": -51.0, **kw}


def test_a_position_that_shows_reads_no_closed_deals(t):
    rounds(t, 3)
    assert t.calls == [] and KEY in t.positions()


def test_no_deal_listed_keeps_it_open_and_says_so_once(t):
    gone()
    rounds(t, 4)
    assert KEY in t.positions() and rows("closed") == []
    assert len(rows("missing_no_close_shown")) == 1
    for c in list(t._checked_at):
        t._checked_at[c] -= 61
    shown = [p for p in t.reconcile() if p.get("symbol") == "BTCUSDT"]
    assert shown and shown[0].get("missing_at_venue")


def test_a_list_that_cannot_be_read_is_not_proof(t):
    gone()
    fake.BOOK["exit_fills"]["BTCUSDT"] = AdapterError("closed trades read failed")
    rounds(t, 4)
    assert KEY in t.positions() and rows("closed") == []


def test_a_part_taken_off_earlier_is_not_the_close_of_the_rest(t):
    gone()
    deal(share=0.5)
    rounds(t, 4)
    assert KEY in t.positions() and rows("closed") == []


def test_a_late_deal_is_booked_once_with_the_venues_figure_and_one_read(t):
    gone()
    rounds(t, 3)
    assert rows("closed") == []
    deal()
    before = len(t.calls)
    rounds(t, 3)
    closed = rows("closed")
    assert len(closed) == 1 and closed[0]["pnl"] == -51.0 and closed[0]["estimated"] is False
    assert KEY not in t.positions() and len(t.calls) == before + 1


def test_a_position_that_shows_again_is_simply_kept(t):
    was = dict(fake.BOOK["positions"]["BTCUSDT"])
    gone()
    rounds(t, 3)
    fake.BOOK["positions"]["BTCUSDT"] = was
    rounds(t, 2)
    assert KEY in t.positions() and t._missing == {} and rows("closed") == []


def test_after_the_wait_it_is_booked_as_an_estimate_and_said_so(t):
    gone()
    rounds(t, 12)
    closed = rows("closed")
    assert len(closed) == 1 and closed[0]["estimated"] is True and KEY not in t.positions()
    said = rows("closed_without_proof")
    assert len(said) == 1 and "Check on the venue" in said[0]["message"]


def test_a_venue_that_cannot_list_deals_books_the_miss_as_before(t, monkeypatch):
    monkeypatch.setattr(fake.FakeAdapter, "LISTS_DEALS", False, raising=False)
    gone()
    rounds(t, 3)
    assert KEY not in t.positions() and len(rows("closed")) == 1


def test_the_kill_switch_books_nothing_without_a_deal_and_closes_it_when_it_shows_again(t):
    was = dict(fake.BOOK["positions"]["BTCUSDT"])
    gone()
    out = t.kill(True)
    rounds(t, 3)
    assert out["closed"] == [] and KEY in t.positions() and rows("closed") == []
    fake.BOOK["positions"]["BTCUSDT"] = was
    rounds(t, 1)
    p = state.read_json(trader.POSITIONS, {})
    p[KEY]["pending_close"]["next_try"] = 0
    state.write_json(trader.POSITIONS, p)
    rounds(t, 1)
    assert "BTCUSDT" not in fake.BOOK["positions"] and KEY not in t.positions()
    assert len(rows("closed")) == 1
