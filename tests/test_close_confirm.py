"""A close never trusts one empty position read, and never cancels protection early.

Seen live: one routine read did not show a position that was still open. close() took that
read as "nothing to close", cancelled the position's stop and returned {}, which the engine
booked as closed. Now an adapter's close() cancels nothing on an empty read; the engine counts
it as one miss in reconcile's own two-read check (``_confirm_missing``) and books the close,
and cancels the leftovers, only once it is confirmed gone. After a close order, an adapter
cancels the stop only when one more fresh read agrees (``BaseAdapter.confirm_closed``). Fakes
only, no network."""
import time

import pytest

from dashboard import adapters, secrets, signals, state, trader
from dashboard.adapters import BaseAdapter, fake, fortell

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}
ROW = {"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0, "baseQty": 0.001}
STOP = {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "s1", "status": "active"}


@pytest.fixture(autouse=True)
def no_waits(monkeypatch):
    slept = []
    monkeypatch.setattr(BaseAdapter, "_absence_sleep", lambda self, s: slept.append(s))
    monkeypatch.setattr(fortell.time, "sleep", lambda s: slept.append(s))
    return slept


# ---------------------------------------------------------------- the engine

@pytest.fixture
def t(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", ago=30):
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, 59_400.0, 61_200.0, "test")


def later(t, seconds=61.0):
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for miss in t._missing.values():
        miss["last_at"] -= seconds
        miss["since"] -= seconds


def named(ev):
    return [e for e in trader.journal(1000) if e["event"] == ev]


def test_an_exit_on_one_empty_read_keeps_the_position_and_its_stop(t):
    t.handle_signal(sig(), AUTO, RISK)
    held = fake.BOOK["positions"].pop("BTCUSDT")             # one read misses it
    ev = t.handle_signal(sig("flat"), AUTO, RISK)
    assert ev["event"] != "closed" and named("closed") == []
    pos = t.positions()["test:BTCUSDT"]
    assert pos["pending_close"]["reason"] == "exit signal"     # the exit is tried again
    assert "BTCUSDT" not in fake.BOOK.get("cleanups", [])     # its stop was not cancelled
    fake.BOOK["positions"]["BTCUSDT"] = held                  # it was open all along
    later(t)
    t.reconcile()                                             # the read sees it: the miss is void
    assert "test:BTCUSDT" not in t._missing
    book = t.positions()                                      # its next try is due
    book["test:BTCUSDT"]["pending_close"]["next_try"] = 0
    state.write_json(trader.POSITIONS, book)
    later(t)
    t.reconcile()                                             # the retried exit closes it for real
    closed = named("closed")
    assert t.positions() == {} and len(closed) == 1 and closed[0]["reason"] == "exit signal"


def test_an_exit_on_a_position_that_is_really_gone_is_booked_after_the_second_read(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"].pop("BTCUSDT")
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": 0.083, "fee": 0.0}
    t.handle_signal(sig("flat"), AUTO, RISK)
    closes_sent = sum(1 for o in fake.BOOK["orders"] if o[0] == "close")
    later(t)
    t.reconcile()
    closed = named("closed")
    assert t.positions() == {} and len(closed) == 1 and closed[0]["exit"] == 59_400.0
    assert closed[0]["reason"] == "stop-loss hit at the exchange"
    assert "BTCUSDT" in fake.BOOK["cleanups"]                 # leftovers cancelled once confirmed
    assert sum(1 for o in fake.BOOK["orders"] if o[0] == "close") == closes_sent


def test_a_stop_still_active_keeps_it_open_on_the_close_path_too(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    monkeypatch.setattr(fake.FakeAdapter, "protection_active", lambda ad, s: True, raising=False)
    fake.BOOK["positions"].pop("BTCUSDT")
    t.handle_signal(sig("flat"), AUTO, RISK)
    later(t, trader.MISS_CONFIRM_SECONDS)
    t.reconcile()
    assert "test:BTCUSDT" in t.positions() and named("closed") == []


def test_the_kill_switch_never_cancels_a_stop_on_one_empty_read(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"].pop("BTCUSDT")
    t.kill(True)
    assert "test:BTCUSDT" in t.positions() and "BTCUSDT" not in fake.BOOK.get("cleanups", [])


# ---------------------------------------------------------------- the adapters

def _fortell(monkeypatch, reads, stops=(STOP,), close_reply=None):
    """``reads``: the positions each account read shows, in order (the last one repeats)."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    log = {"gets": 0, "posts": []}
    reads = list(reads)

    def call(method, path, params=None, body=None):
        if method == "POST":
            log["posts"].append(path)
            a._account_cache = None
            if path == "/perps/close":
                return close_reply if close_reply is not None else {"orderId": "c1", "exitUsd": 50100.0}
            return {"ok": True}
        i = min(log["gets"], len(reads) - 1)
        log["gets"] += 1
        return {"challenge": {"equityUsd": 100.0, "positions": list(reads[i]),
                              "stopAndTakeOrders": list(stops)}}
    monkeypatch.setattr(a, "_call", call)
    a.log = log
    return a


def test_an_empty_read_cancels_nothing(monkeypatch):
    a = _fortell(monkeypatch, [[]])
    assert a.close("BTCUSDT") == {}
    assert a.log["posts"] == []                               # no close, no protection cancel


def test_still_open_after_the_close_order_keeps_the_stop(monkeypatch):
    a = _fortell(monkeypatch, [[ROW]])
    with pytest.raises(adapters.AdapterError, match="still"):
        a.close("BTCUSDT")
    assert "/perps/protection" not in a.log["posts"]


def test_gone_once_then_back_after_the_close_keeps_the_stop(monkeypatch, no_waits):
    a = _fortell(monkeypatch, [[ROW], [ROW], [], [ROW]])
    with pytest.raises(adapters.AdapterError):
        a.close("BTCUSDT")
    assert "/perps/protection" not in a.log["posts"] and BaseAdapter.ABSENT_GAP_SECONDS in no_waits


def test_a_reason_in_the_reply_of_a_close_that_worked_is_not_a_refusal(monkeypatch):
    """The account decides, not the wording: the position is gone on two reads, so it closed."""
    a = _fortell(monkeypatch, [[ROW], []], close_reply={"orderId": "c1", "exitUsd": 50100.0, "reason": "closed"})
    res = a.close("BTCUSDT")
    assert res["order_id"] == "c1" and res["price"] == 50100.0


@pytest.mark.parametrize("reply", [{"reason": "slippage"}, {"refused": "price_moved"}, {"ok": False},
                                   {"status": "rejected"}])
def test_a_refusal_inside_a_200_reply_is_a_refusal(monkeypatch, reply):
    a = _fortell(monkeypatch, [[ROW]], close_reply=reply)
    with pytest.raises(adapters.AdapterError, match="refused"):
        a.close("BTCUSDT")
    assert "/perps/protection" not in a.log["posts"]


def test_a_close_that_is_gone_on_two_reads_cancels_the_leftovers(monkeypatch):
    a = _fortell(monkeypatch, [[ROW], []])
    res = a.close("BTCUSDT")
    assert res["order_id"] == "c1" and res["price"] == 50100.0
    assert a.log["posts"] == ["/perps/close", "/perps/protection"]


def _classes():
    from dashboard.adapters import bullet, ccxt_connector, hyperliquid, imperial, jupiter_perps, pacifica, phoenix
    return [ccxt_connector.CCXTAdapter, hyperliquid.HyperliquidAdapter, pacifica.Adapter, imperial.Adapter,
            bullet.Adapter, jupiter_perps.Adapter, phoenix.Adapter, fortell.Adapter]


def _bare(monkeypatch, cls, reads):
    a = cls.__new__(cls)
    a.connection, a.secret, a.label = {}, {}, cls.label
    log = {"reads": 0, "forgot": 0, "cleanups": 0}
    reads = list(reads)

    def read(*args, **kw):
        i = min(log["reads"], len(reads) - 1)
        log["reads"] += 1
        return reads[i]
    for name in ("position", "_find"):
        if hasattr(cls, name):
            monkeypatch.setattr(a, name, read, raising=False)
    monkeypatch.setattr(a, "forget_cached_reads", lambda: log.__setitem__("forgot", log["forgot"] + 1))
    monkeypatch.setattr(a, "cleanup", lambda s: log.__setitem__("cleanups", log["cleanups"] + 1) or 0)
    monkeypatch.setattr(a, "_verify_custodies", lambda: None, raising=False)
    monkeypatch.setattr(a, "_market", lambda s: {"symbol": "BTC/USDT:USDT"}, raising=False)
    a.log = log
    return a


@pytest.mark.parametrize("cls", _classes(), ids=lambda c: c.__module__.rsplit(".", 1)[-1])
def test_no_adapter_cancels_anything_on_one_empty_read(monkeypatch, cls):
    a = _bare(monkeypatch, cls, [None])
    assert a.close("BTCUSDT") == {}
    assert a.log["cleanups"] == 0


def test_confirm_closed_takes_a_new_read_after_a_gap(monkeypatch, no_waits):
    a = _bare(monkeypatch, fortell.Adapter, [None])
    a.confirm_closed("BTCUSDT")
    assert a.log["forgot"] == 1 and a.log["reads"] == 1 and no_waits == [BaseAdapter.ABSENT_GAP_SECONDS]


def test_confirm_closed_raises_when_it_shows_again_or_cannot_be_read(monkeypatch):
    a = _bare(monkeypatch, fortell.Adapter, [{"side": "long", "qty": 1.0}])
    with pytest.raises(adapters.AdapterError, match="still shows"):
        a.confirm_closed("BTCUSDT")

    def broken():
        raise adapters.AdapterError("timed out")
    with pytest.raises(adapters.AdapterError, match="could not be read"):
        a.confirm_closed("BTCUSDT", broken)


def test_ccxt_close_confirms_before_cancelling(monkeypatch):
    """The CCXT close: the order fills, the position is gone on the adapter's wait, and the
    stop is cancelled only after one more fresh read agrees."""
    from dashboard.adapters import ccxt_connector

    class Ex:
        def amount_to_precision(self, s, a):
            return f"{a:.3f}"

    a = _bare(monkeypatch, ccxt_connector.CCXTAdapter, [{"side": "long", "qty": 1.0}, None, {"side": "long", "qty": 1.0}])
    a.ex = Ex()
    monkeypatch.setattr(a, "_contracts", lambda m, q: q)
    monkeypatch.setattr(a, "_order", lambda *x, **k: {"id": "c1", "average": 50_000.0})
    monkeypatch.setattr(ccxt_connector.time, "sleep", lambda s: None)
    with pytest.raises(adapters.AdapterError, match="still shows"):
        a.close("BTCUSDT")
    assert a.log["cleanups"] == 0
