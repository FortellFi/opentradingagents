"""Why a position closed: the venue's own record first, a marked guess only without one
(issue #55). No network: the fake exchange and Fortell rows of the real shape, ids redacted."""
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import CLOSE_REASONS, fake
from dashboard.adapters import fortell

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


def sig(action="long", stop=59_400.0, target=61_200.0):
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000, action,
                        60_000.0, stop, target, "test")


def later(t, seconds=61.0):
    """As if the next reconcile round came ``seconds`` later."""
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for miss in t._missing.values():
        miss["last_at"] -= seconds


def reconcile_twice(t):
    """A position the venue no longer shows is booked closed only on the second read, a
    round later, that misses it (``trader.MISS_CONFIRM_READS``)."""
    t.reconcile()
    later(t)
    t.reconcile()


def _closed_by_venue(t, fills=None, price=None, target=61_200.0):
    t.handle_signal(sig(target=target), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["positions"].clear()
    if price is not None:
        fake.BOOK["prices"]["BTCUSDT"] = price
    if fills is not None:
        fake.BOOK["exit_fills"]["BTCUSDT"] = fills
    reconcile_twice(t)
    return [e for e in trader.journal() if e["event"] == "closed"][0]


# ---- the engine, any venue

def test_a_take_profit_without_a_target_on_the_position_is_not_a_stop_loss(t):
    """The known mislabel: with no target on the position, every close the venue made read
    "stop-loss hit at the exchange", including one well in profit."""
    ev = _closed_by_venue(t, price=61_500.0, target=None)
    assert ev["reason"] == "target hit at the exchange"
    assert ev["close_reason"] == "take_profit" and ev["reason_estimated"] is True


def test_a_loss_without_a_target_is_still_the_stop(t):
    ev = _closed_by_venue(t, price=59_350.0, target=None)
    assert ev["close_reason"] == "stop_loss" and ev["reason_estimated"] is True


def test_without_a_venue_reason_the_guess_is_marked_estimated(t):
    ev = _closed_by_venue(t, price=59_300.0)
    assert ev["reason"] == "stop-loss hit at the exchange" and ev["reason_estimated"] is True


def test_the_venues_reason_wins_over_the_price_guess(t):
    """Near the stop by price, but the venue says its take-profit closed it."""
    ev = _closed_by_venue(t, fills={"price": 59_420.0, "qty": 0.083, "fee": 0.1,
                                    "close_reason": "take_profit", "closed_by_app": True})
    assert ev["reason"] == "target hit at the exchange"
    assert ev["close_reason"] == "take_profit" and ev["reason_estimated"] is False
    assert not ev.get("closed_elsewhere")


def test_a_close_by_someone_else_reads_closed_elsewhere(t):
    ev = _closed_by_venue(t, fills={"price": 60_100.0, "qty": 0.083, "fee": 0.1,
                                    "close_reason": "elsewhere", "closed_by_app": False,
                                    "closed_by": "another agent"})
    assert ev["reason"] == "closed elsewhere (another agent)"
    assert ev["closed_elsewhere"] is True and ev["closed_by"] == "another agent"


def test_a_stop_someone_else_moved_is_closed_elsewhere_not_our_stop_loss(t):
    """Issue #55 (2): another agent's trailing stop closed our ARM long in profit, and the app
    said "stop-loss hit at the exchange"."""
    ev = _closed_by_venue(t, fills={"price": 60_700.0, "qty": 0.083, "fee": 0.1,
                                    "close_reason": "trailing_stop", "closed_by_app": False,
                                    "closed_by": "stop loss set by ladder_trail"})
    assert ev["reason"] == "closed elsewhere (stop loss set by ladder_trail)"
    assert ev["close_reason"] == "trailing_stop" and ev["closed_elsewhere"] is True


def test_the_venue_closing_it_names_the_rail(t):
    ev = _closed_by_venue(t, fills={"price": 59_000.0, "qty": 0.083, "fee": 0.1,
                                    "close_reason": "system", "closed_by_app": False, "closed_by": "max loss"})
    assert ev["reason"] == "closed by the exchange (max loss)" and not ev.get("closed_elsewhere")


def test_an_unknown_reason_word_falls_back_to_the_marked_guess(t):
    ev = _closed_by_venue(t, price=59_300.0, fills={"price": 59_300.0, "qty": 0.083, "fee": 0.0,
                                                    "close_reason": "gremlins"})
    assert ev["close_reason"] == "stop_loss" and ev["reason_estimated"] is True


def test_our_own_close_is_the_apps(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["close_reason"] == "app" and ev["reason_estimated"] is False


def test_a_close_records_which_fees_its_result_already_has(t):
    """A result the engine works out has the exit fee when the venue's fills gave one, else none; the
    venue's own result has them all. ``live_check`` compares with a backtest by it."""
    fills = {"price": 60_600.0, "qty": 0.083, "fee": 2.0}
    ev = _closed_by_venue(t, fills=fills)
    assert ev["pnl_fees"] == "exit" and ev["pnl"] == round((60_600.0 - ev["entry"]) * ev["qty"] - 2.0, 4)


def test_the_venues_own_result_has_every_fee(t):
    ev = _closed_by_venue(t, fills={"price": 60_600.0, "qty": 0.083, "fee": 2.0, "pnl": 45.0})
    assert ev["pnl"] == 45.0 and ev["pnl_fees"] == "all"


def test_our_own_close_at_a_price_has_no_fee_in_its_result(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["pnl_fees"] == "none" and ev["fee"] == 0.0


# ---- Fortell's record, mapped

TAG = "opentradingagents"
BASE = {"marketId": "PHOENIX-PERP-DOGE", "side": "long", "state": "closed", "size": 984, "entryUsd": 0.043665,
        "exitUsd": 0.042884, "openedAt": 1797426019, "closedAt": 1797433832, "netPnlUsd": -0.798313,
        "feeUsd": -0.029809, "fundingUsd": 0, "partial": False, "final": True, "openTag": TAG}


def row(**kw):
    r = dict(BASE, tradeId="EV-XXXX-54559")
    r.update(kw)
    return r


@pytest.mark.parametrize("fields, expected", [
    # our own stop, placed with our entry (real row)
    ({"reason": "stop", "closedBy": "stop loss", "closedByActor": "protection",
      "clientOrderId": "protection:<uuid>:55381", "closeTag": TAG}, ("stop_loss", True, None)),
    # this app's own close (real row: Fortell puts "mcp:" before our clientOrderId)
    ({"reason": "trader", "closedBy": "you", "closedByActor": "agent",
      "clientOrderId": "mcp:ota-943d6fc5e35ba42d6fdf", "closeTag": None}, ("app", True, None)),
    # another agent's trailing stop moved ours (issue #55's ARM trade)
    ({"reason": "stop", "closedBy": "stop loss", "closedByActor": "protection",
      "clientOrderId": "protection:<uuid>:1", "closeTag": "ladder_trail"},
     ("trailing_stop", False, "stop loss set by ladder_trail")),
    # another agent closed it
    ({"reason": "trader", "closedBy": "you", "closedByActor": "agent",
      "clientOrderId": "mcp:ladder-77", "closeTag": None}, ("elsewhere", False, "another agent")),
    ({"reason": "trader", "closedBy": "you", "closedByActor": "agent",
      "clientOrderId": "mcp:x", "closeTag": "ladder_exit"}, ("elsewhere", False, "ladder_exit")),
    # a person in the Fortell app
    ({"reason": "trader", "closedBy": "you", "closedByActor": "trader",
      "clientOrderId": None, "closeTag": None}, ("elsewhere", False, "by hand in the Fortell app")),
    # the evaluation's own rail
    ({"reason": "max_loss", "closedBy": "max loss", "closedByActor": "system",
      "clientOrderId": None, "closeTag": None}, ("system", False, "max loss")),
    # a take-profit
    ({"reason": "take", "closedBy": "take profit", "closedByActor": "protection",
      "clientOrderId": "protection:<uuid>:2", "closeTag": TAG}, ("take_profit", True, None)),
    # nothing to go on
    ({"reason": None, "closedBy": None, "closedByActor": None}, (None, None, None)),
])
def test_fortells_close_record_maps_to_the_engines_words(fields, expected):
    assert fortell.close_account(row(**fields)) == expected
    assert expected[0] is None or expected[0] in CLOSE_REASONS


def test_fortell_close_record_reaches_the_journal(t, monkeypatch):
    """End to end: Fortell reports a trailing stop another agent set; the journal says so,
    with Fortell's own net result."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    trades = [row(reason="stop", closedBy="stop loss", closedByActor="protection",
                  clientOrderId="protection:<uuid>:1", closeTag="ladder_trail",
                  marketId="PHOENIX-PERP-BTC", exitUsd=60_700.0, size=0.083, netPnlUsd=4.9,
                  closedAt=int(time.time()) + 5)]

    def fake_call(method, path, params=None, body=None):
        if path == "/perps/positions" and "closed" in (params or {}):
            return {"trades": trades}
        return {"challenge": {"positions": [], "stopAndTakeOrders": []}}

    monkeypatch.setattr(a, "_call", fake_call)
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    monkeypatch.setattr(t, "adapter", lambda name: a)
    reconcile_twice(t)
    ev = [e for e in trader.journal() if e["event"] == "closed"][0]
    assert ev["reason"] == "closed elsewhere (stop loss set by ladder_trail)"
    assert ev["exit"] == pytest.approx(60_700.0) and ev["pnl"] == pytest.approx(4.9)
    assert ev["reason_estimated"] is False and ev["estimated"] is False
