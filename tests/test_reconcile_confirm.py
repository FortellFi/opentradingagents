"""Reconcile books a position closed only when the venue's reads confirm it is gone.

Seen live: one venue read showed several open positions as missing while the user closed
others by hand. Two of them were still open, with their stop and target still active, but the
engine booked them closed at guessed prices and stopped managing them. These tests pin the
fix: two fresh reads in a row must miss a position, a live stop or target keeps it open, and a
close away from both levels is not labelled as a stop or a target hit. Fakes only, no network.
"""
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import fake, fortell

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
def events():
    return []


@pytest.fixture
def t(events):
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config(), publish=lambda e, p: events.append((e, p)))
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", ago=30):
    # entry 60,000, stop 59,400 (600 away), target 61,200
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, 59_400.0, 61_200.0, "test")


def later(t, seconds=61.0):
    """As if the next reconcile round came ``seconds`` later."""
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for miss in t._missing.values():
        miss["last_at"] -= seconds
        miss["since"] -= seconds


def closed_events():
    return [e for e in trader.journal(1000) if e["event"] == "closed"]


def opened(t):
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened"
    return ev


# ---- two reads in a row

def test_one_missing_read_does_not_close(t):
    opened(t)
    fake.BOOK["positions"].clear()          # one read does not show it
    out = t.reconcile()
    assert "test:BTCUSDT" in t.positions()
    assert closed_events() == []
    assert out[0]["symbol"] == "BTCUSDT" and out[0]["missing_at_venue"] is True
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", []), "its stop and target must stay at the venue"
    assert any(o[0] == "stop" for o in fake.BOOK["orders"])


def test_two_missing_reads_in_a_row_close(t):
    opened(t)
    fake.BOOK["positions"].clear()
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    t.reconcile()
    later(t)
    assert t.reconcile() == []
    assert t.positions() == {}
    closes = closed_events()
    assert len(closes) == 1 and closes[0]["reason"] == "stop-loss hit at the exchange"
    assert "BTCUSDT" in fake.BOOK.get("cleanups", [])
    assert t._missing == {}


def test_a_second_read_too_soon_does_not_confirm(t, monkeypatch):
    """The confirming read must be a separate read, at least MISS_CONFIRM_SECONDS later."""
    opened(t)
    monkeypatch.setitem(t.cfg["execution"], "reconcile_seconds", 0.001)   # due every round
    fake.BOOK["positions"].clear()
    t.reconcile()
    time.sleep(0.01)
    t.reconcile()                          # due again, but only milliseconds after the miss
    assert "test:BTCUSDT" in t.positions() and closed_events() == []
    later(t, trader.MISS_CONFIRM_SECONDS)
    t.reconcile()
    assert t.positions() == {} and len(closed_events()) == 1


def test_seen_again_resets_the_count(t):
    opened(t)
    held = fake.BOOK["positions"].pop("BTCUSDT")
    t.reconcile()                          # miss 1
    fake.BOOK["positions"]["BTCUSDT"] = held
    later(t)
    t.reconcile()                          # seen again: the miss was a bad read
    assert "test:BTCUSDT" not in t._missing
    fake.BOOK["positions"].clear()
    later(t)
    t.reconcile()                          # a new first miss, not a second one
    assert "test:BTCUSDT" in t.positions() and closed_events() == []
    later(t)
    t.reconcile()
    assert t.positions() == {} and len(closed_events()) == 1


def test_the_confirming_read_is_fresh(t, monkeypatch):
    """An adapter that caches its account read is told to drop it before the read that could
    confirm a miss, and only then: a normal round keeps its cache."""
    opened(t)
    ad = t.adapter("test")
    order = []
    real_position = ad.position
    monkeypatch.setattr(ad, "forget_cached_reads", lambda: order.append("forget"))
    monkeypatch.setattr(ad, "position", lambda s: (order.append("read"), real_position(s))[1])
    t.reconcile()
    assert order == ["read"]
    fake.BOOK["positions"].clear()
    later(t)
    t.reconcile()                          # miss 1: nothing pending before it, cache kept
    assert order == ["read", "read"]
    later(t)
    t.reconcile()                          # the confirming read: fresh
    assert order == ["read", "read", "forget", "read"]
    assert t.positions() == {}


def test_a_position_missing_once_is_still_managed(t):
    """Until a miss is confirmed the position is still on the books: an exit signal and the
    kill switch still act on it."""
    opened(t)
    held = fake.BOOK["positions"].pop("BTCUSDT")
    t.reconcile()
    fake.BOOK["positions"]["BTCUSDT"] = held   # it was open all along
    res = t.kill(True)
    assert len(res["closed"]) == 1 and res["closed"][0]["reason"] == "kill switch"
    assert t.positions() == {} and t._missing == {}


def test_a_miss_does_not_carry_over_to_a_new_position(t):
    opened(t)
    fake.BOOK["positions"].clear()
    t.reconcile()                              # miss 1 of the first position
    later(t, trader.MISS_CONFIRM_SECONDS)
    t.handle_signal(sig("flat"), AUTO, RISK)  # its exit signal's read is miss 2: closed
    opened_again = t.handle_signal(sig(ago=20), AUTO, RISK)
    assert opened_again["event"] == "opened"
    fake.BOOK["positions"].clear()
    later(t)
    t.reconcile()                              # miss 1 of the new position, not miss 2
    assert "test:BTCUSDT" in t.positions()


# ---- a live stop or target keeps it open

def test_missing_but_protected_does_not_close_and_warns_once(t, events, monkeypatch):
    opened(t)
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: True, raising=False)
    fake.BOOK["positions"].clear()
    for _ in range(4):
        out = t.reconcile()
        later(t)
    assert "test:BTCUSDT" in t.positions() and closed_events() == []
    assert out[0]["missing_at_venue"] is True
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", [])
    warns = [e for e in trader.journal(1000) if e["event"] == "missing_but_protected"]
    assert len(warns) == 1 and warns[0]["symbol"] == "BTCUSDT"
    assert "still active" in warns[0]["message"]
    assert [p["event"] for e, p in events if e == "trade"].count("missing_but_protected") == 1


def test_misses_while_protected_still_count_once_protection_is_gone(t, monkeypatch):
    """Misses while a stop or target is live are still misses in a row: once it is gone, the
    next miss confirms the close, it does not start a new count."""
    opened(t)
    live = {"on": True}
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: live["on"], raising=False)
    fake.BOOK["positions"].clear()
    t.reconcile()
    later(t)
    t.reconcile()
    assert "test:BTCUSDT" in t.positions()
    assert t._missing["test:BTCUSDT"]["reads"] == 2
    live["on"] = False                     # the user cancelled them too: really gone
    later(t)
    t.reconcile()
    assert t.positions() == {} and len(closed_events()) == 1


def _protected(monkeypatch):
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: True, raising=False)


def test_a_protected_miss_under_the_bound_stays_open(t, monkeypatch):
    opened(t)
    _protected(monkeypatch)
    fake.BOOK["positions"].clear()
    t.reconcile()
    later(t, trader.MISS_PROTECTED_MAX_SECONDS - 30)
    t.reconcile()
    assert "test:BTCUSDT" in t.positions() and closed_events() == []
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", [])
    assert [e for e in trader.journal(1000) if e["event"] == "closed_after_missing"] == []


def test_protected_misses_past_the_bound_close_and_cancel_the_leftovers(t, events, monkeypatch):
    """A venue that leaves the sibling order live after a stop fills would otherwise keep the
    position open forever: past the bound it is booked closed and the leftover is cancelled."""
    opened(t)
    _protected(monkeypatch)
    fake.BOOK["positions"].clear()
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    t.reconcile()
    for _ in range(10):                    # ten rounds a minute apart: 600 s missing
        later(t)
        t.reconcile()
    assert t.positions() == {}
    closes = closed_events()
    assert len(closes) == 1 and closes[0]["reason"] == "stop-loss hit at the exchange"
    assert "BTCUSDT" in fake.BOOK["cleanups"]
    assert not any(o[0] in ("stop", "target") and o[1] == "BTCUSDT" for o in fake.BOOK["orders"])
    note = [e for e in trader.journal(1000) if e["event"] == "closed_after_missing"]
    assert len(note) == 1 and note[0]["symbol"] == "BTCUSDT"
    assert note[0]["missing_seconds"] >= trader.MISS_PROTECTED_MAX_SECONDS
    assert "leftover orders were cancelled" in note[0]["message"]
    published = [p["event"] for e, p in events if e == "trade"]
    assert published.index("closed") < published.index("closed_after_missing")
    assert t._missing == {}


def test_seen_again_restarts_the_protected_clock(t, monkeypatch):
    opened(t)
    _protected(monkeypatch)
    held = fake.BOOK["positions"].pop("BTCUSDT")
    t.reconcile()
    later(t, trader.MISS_PROTECTED_MAX_SECONDS - 60)
    t.reconcile()                          # 540 s missing
    fake.BOOK["positions"]["BTCUSDT"] = held
    later(t)
    t.reconcile()                          # seen again: everything starts over
    assert "test:BTCUSDT" not in t._missing
    fake.BOOK["positions"].clear()
    later(t)
    t.reconcile()
    later(t, trader.MISS_PROTECTED_MAX_SECONDS - 60)
    t.reconcile()                          # 540 s into a new episode, not 1,200 s
    assert "test:BTCUSDT" in t.positions() and closed_events() == []
    later(t, 120)
    t.reconcile()                          # 660 s into it: past the bound
    assert t.positions() == {} and len(closed_events()) == 1


def test_an_adapter_that_cannot_tell_falls_back_to_two_reads(t, monkeypatch):
    def broken(ad, s):
        raise RuntimeError("no idea")
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", broken, raising=False)
    opened(t)
    fake.BOOK["positions"].clear()
    t.reconcile()
    assert "test:BTCUSDT" in t.positions()
    later(t)
    t.reconcile()
    assert t.positions() == {}


# ---- honest labels

def _close_by_venue(t, fills=None, price=None):
    opened(t)
    fake.BOOK["positions"].clear()
    if fills:
        fake.BOOK["exit_fills"]["BTCUSDT"] = fills
    if price:
        fake.BOOK["prices"]["BTCUSDT"] = price
    t.reconcile()
    later(t)
    t.reconcile()
    closes = closed_events()
    assert len(closes) == 1
    return closes[0]


def test_a_mid_range_exit_is_closed_at_the_exchange(t):
    """Closed by hand on the venue at 59,700: half way to the stop, nowhere near the target."""
    ev = _close_by_venue(t, fills={"price": 59_700.0, "qty": 0.083, "fee": 0.0})
    assert ev["reason"] == "closed at the exchange" and ev["estimated"] is False


def test_a_mid_range_estimate_is_closed_at_the_exchange(t):
    ev = _close_by_venue(t, price=60_400.0)
    assert ev["reason"] == "closed at the exchange" and ev["estimated"] is True


def test_an_exit_near_the_target_is_a_target_hit(t):
    ev = _close_by_venue(t, fills={"price": 61_150.0, "qty": 0.083, "fee": 0.0})
    assert ev["reason"] == "target hit at the exchange"


def test_a_stop_filled_with_slippage_is_still_a_stop_hit(t):
    ev = _close_by_venue(t, fills={"price": 59_300.0, "qty": 0.083, "fee": 0.0})
    assert ev["reason"] == "stop-loss hit at the exchange"


@pytest.mark.parametrize("px,why", [
    (59_400.0 + 0.25 * 600, "stop-loss hit at the exchange"),       # on the edge of the tolerance
    (59_400.0 + 0.25 * 600 + 1, "closed at the exchange"),
    (61_200.0 - 0.25 * 600 - 1, "closed at the exchange"),
    (None, "closed at the exchange"),
])
def test_the_label_tolerance(px, why):
    pos = {"side": "long", "entry": 60_000.0, "stop": 59_400.0, "target": 61_200.0}
    assert trader._close_reason(pos, None, px)[0] == why


def test_no_target_and_far_from_the_stop():
    pos = {"side": "long", "entry": 60_000.0, "stop": 59_400.0, "target": None}
    # on the loss side, away from the stop: no label is guessed
    assert trader._close_reason(pos, None, 59_700.0)[0] == "closed at the exchange"
    # near the stop: the stop
    assert trader._close_reason(pos, None, 59_450.0)[0] == "stop-loss hit at the exchange"
    # in profit with no target: main's rule (a stop-loss never fills on the profit side, so
    # it is the take-profit, marked estimated) decides this case
    why, fields = trader._close_reason(pos, None, 60_900.0)
    assert why == "target hit at the exchange"
    assert fields == {"close_reason": "take_profit", "reason_estimated": True}


# ---- the Fortell adapter

TAG = "opentradingagents"


def _fortell(monkeypatch, positions=(), stops=()):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    calls = []

    def fake_call(method, path, params=None, body=None):
        calls.append((method, path))
        if path == "/perps/positions":
            return {"challenge": {"equityUsd": 100.0, "positions": list(positions),
                                  "stopAndTakeOrders": list(stops)}}
        return {"ok": True}

    monkeypatch.setattr(a, "_call", fake_call)
    a.calls = calls
    return a


STOP = {"marketId": "PHOENIX-PERP-ARM", "kind": "stop_loss", "orderId": "s1", "status": "active"}
TAKE = {"marketId": "PHOENIX-PERP-ARM", "kind": "take_profit", "orderId": "t1", "status": "active"}
THEIRS = {"marketId": "PHOENIX-PERP-ARM", "side": "long", "entryUsd": 165.1, "sizeUsd": 80.0,
          "openedAt": 1797401000, "openTag": "another_agent"}


def test_fortell_reports_a_live_stop_or_take(monkeypatch):
    assert _fortell(monkeypatch, stops=[STOP]).protection_active("ARMUSDT") is True
    assert _fortell(monkeypatch, stops=[TAKE]).protection_active("ARMUSDT") is True


def test_fortell_reports_no_protection(monkeypatch):
    done = {**STOP, "status": "cancelled"}
    other = {**STOP, "marketId": "PHOENIX-PERP-SOL"}
    assert _fortell(monkeypatch, stops=[done, other]).protection_active("ARMUSDT") is False


def test_fortell_cannot_tell_while_another_agents_position_is_open(monkeypatch):
    """Fortell keeps stops per market: with someone else's position there, they may be theirs."""
    assert _fortell(monkeypatch, positions=[THEIRS], stops=[STOP]).protection_active("ARMUSDT") is None


def test_fortell_forgetting_its_cache_makes_the_next_read_new(monkeypatch):
    a = _fortell(monkeypatch)
    a._account()
    a._account()
    assert a.calls.count(("GET", "/perps/positions")) == 1      # cached for ACCOUNT_TTL
    a.forget_cached_reads()
    a._account()
    assert a.calls.count(("GET", "/perps/positions")) == 2
