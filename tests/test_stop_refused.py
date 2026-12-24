"""The stop-loss is refused and the emergency close fails too.

No adapter may then say the position was closed: it raises ProtectionError with
``still_open`` (what filled). The engine keeps the position on its books, marks it for
closing with the usual retry, counts its risk as unmeasured, and says plainly that it is
open without a stop. Fakes only, no network."""
import time
from decimal import Decimal

import pytest

from dashboard import adapters, risk, secrets, signals, state, trader
from dashboard.adapters import bullet, fake, imperial, jupiter_perps, pacifica, phoenix
from dashboard.adapters.ccxt_connector import CCXTAdapter

U = "BTC/USDT:USDT"
MKT = {"symbol": U, "swap": True, "contractSize": 1.0, "quote": "USDT", "limits": {"amount": {"min": 0.001}}}


class NetworkError(Exception):
    pass


class RequestTimeout(NetworkError):
    pass


class ExchangeError(Exception):
    pass


class InvalidOrder(ExchangeError):
    pass


class FakeEx:
    """Enough of a CCXT exchange for the order path. ``reads`` is what each fetch_positions
    returns, in turn (the last repeats); an Exception in it is raised."""

    def __init__(self, reply=None, send_error=None, fetch=None, reads=([],), stop_error=None, close_error=None):
        self.reply, self.send_error, self.fetch, self.stop_error = reply, send_error, fetch, stop_error
        self.close_error = close_error
        self.reads, self.n_reads, self.orders, self.cancelled = list(reads), 0, [], []

    def amount_to_precision(self, u, x):
        return f"{int(float(x) * 1000) / 1000:.3f}"

    def price_to_precision(self, u, x):
        return f"{x:.2f}"

    def fetch_ticker(self, u):
        return {"last": 100.0}

    def set_margin_mode(self, *a):
        pass

    def set_leverage(self, *a):
        pass

    def cancel_all_orders(self, u, params=None):
        self.cancelled.append(params)

    def fetch_open_orders(self, u, params=None):
        return []

    def cancel_order(self, oid, u, params=None):
        self.cancelled.append(oid)

    def fetch_positions(self, syms):
        r = self.reads[min(self.n_reads, len(self.reads) - 1)]
        self.n_reads += 1
        if isinstance(r, Exception):
            raise r
        return [dict(p) for p in r]

    def fetch_order(self, oid, u):
        if isinstance(self.fetch, Exception) or self.fetch is None:
            raise self.fetch or ExchangeError("order not found")
        return dict(self.fetch)

    def create_order(self, u, type_, side, amount, price=None, params=None):
        params = dict(params or {})
        self.orders.append({"type": type_, "side": side, "amount": float(amount), "params": params})
        if type_ == "limit":
            if self.send_error:
                raise self.send_error
            return dict(self.reply)
        if "stopLossPrice" in params:
            if self.stop_error:
                raise self.stop_error
            return {"id": "sl1"}
        if "takeProfitPrice" in params:
            return {"id": "tp1"}
        if self.close_error:
            raise self.close_error
        return {"id": "c1", "average": 99.0}


def _ccxt(ex):
    a = CCXTAdapter.__new__(CCXTAdapter)
    a.connection, a.secret, a.label, a.ex = {"exchange": "fakex"}, {}, "Fakex", ex
    a._loaded, a._protection = True, {}
    a._market = lambda s: dict(MKT)
    return a


def _pos(contracts, side="long", entry=100.0):
    return [{"symbol": U, "contracts": contracts, "side": side, "entryPrice": entry}]


REFUSED = adapters.AdapterError("the venue refused the close")


def _no_close(a):
    def close(symbol, *args, **kw):
        raise REFUSED
    a.close = close


# ---------------------------------------------------------------- every adapter

def test_ccxt_stop_refused_and_close_failed_says_open_without_a_stop():
    ex = FakeEx(reply={"id": "o1", "filled": 20, "status": "closed", "average": 100.5}, reads=[[], _pos(20)],
                stop_error=InvalidOrder("stop price invalid"), close_error=InvalidOrder("reduce only rejected"))
    with pytest.raises(adapters.ProtectionError) as e:
        _ccxt(ex).open("BTCUSDT", "long", 20, 95.0, None, 1, "isolated")
    assert "OPEN WITHOUT A STOP" in str(e.value) and "was closed" not in str(e.value)
    assert e.value.still_open == {"qty": 20.0, "price": 100.5, "order_id": "o1"}


def test_ccxt_stop_refused_and_close_worked_still_says_closed():
    ex = FakeEx(reply={"id": "o1", "filled": 20, "status": "closed", "average": 100.5},
                reads=[[], _pos(20), []], stop_error=InvalidOrder("stop price invalid"))
    with pytest.raises(adapters.ProtectionError) as e:
        _ccxt(ex).open("BTCUSDT", "long", 20, 95.0, None, 1, "isolated")
    assert e.value.still_open is None and "was closed" in str(e.value)


def test_imperial_stop_refused_and_close_failed(monkeypatch):
    a = imperial.Adapter.__new__(imperial.Adapter)
    a.label = "Imperial"
    a._market = lambda s: {"maxLeverage": 5}
    a.price = lambda s: 100.0
    a._order = lambda body: {"success": True}
    a._settle = lambda s, want_open: {"side": "long", "qty": 2.0, "entry": 100.2, "positionPda": "pda1"}
    a._place_stop = lambda *args, **kw: (_ for _ in ()).throw(adapters.AdapterError("stop refused"))
    _no_close(a)
    with pytest.raises(adapters.ProtectionError) as e:
        a.open("SOLUSDT", "long", 2.0, 95.0, None, 1, "isolated")
    assert "OPEN WITHOUT A STOP" in str(e.value) and "closed again" not in str(e.value)
    assert e.value.still_open == {"qty": 2.0, "price": 100.2, "order_id": "pda1"}


def test_bullet_no_stop_and_close_failed(monkeypatch):
    a = bullet.Adapter.__new__(bullet.Adapter)
    a.label = "Bullet"
    a.price = lambda s: 100.0
    a._round_price = lambda s, p: p
    a._order_payload = lambda s, orders: b""
    a._submit = lambda payload, what: {"status": "success"}
    a._settle = lambda s, want_open: {"side": "long", "qty": 2.0, "entry": 100.1}
    monkeypatch.setattr(bullet, "_stop_leg", lambda *args: None)
    _no_close(a)
    with pytest.raises(adapters.ProtectionError) as e:
        a.open("SOLUSDT", "long", 2.0, 95.0, None, 1, "isolated")
    assert "OPEN WITHOUT A STOP" in str(e.value) and e.value.still_open["qty"] == 2.0


def test_pacifica_stop_refused_and_close_failed():
    a = pacifica.Adapter.__new__(pacifica.Adapter)
    a.label = "Pacifica"
    a._market = lambda s: {"tick_size": Decimal("0.01"), "lot_size": Decimal("0.01")}
    a._signed_post = lambda *args, **kw: (_ for _ in ()).throw(adapters.AdapterError("stop refused"))
    a._has_stop = lambda s, long: False
    _no_close(a)
    with pytest.raises(adapters.ProtectionError) as e:
        a._place_stop("SOLUSDT", True, 95.0, {"qty": 2.0, "price": 100.0, "order_id": "c1"})
    assert e.value.still_open == {"qty": 2.0, "price": 100.0, "order_id": "c1"}


def test_phoenix_stop_refused_and_close_failed():
    a = phoenix.Adapter.__new__(phoenix.Adapter)
    a.label = "Phoenix"
    a._market = lambda s: {}
    a._who = lambda: {}
    a._send = lambda *args, **kw: (_ for _ in ()).throw(adapters.AdapterError("stop refused"))
    a._find = lambda s, *args: None
    _no_close(a)
    with pytest.raises(adapters.ProtectionError) as e:
        a._place_stop("SOLUSDT", {"sub": 1, "row": {"basePositionLots": 20}}, True, 95.0,
                      {"qty": 2.0, "price": 100.0, "order_id": "tx1"})
    assert e.value.still_open == {"qty": 2.0, "price": 100.0, "order_id": "tx1"}


def test_jupiter_stop_refused_and_close_failed():
    a = jupiter_perps.Adapter.__new__(jupiter_perps.Adapter)
    a.label = "Jupiter Perps"
    a.wallet = "w"
    a._find = lambda s: {"positionPubkey": "p1", "tpslRequests": []}
    a._api = lambda *args, **kw: (_ for _ in ()).throw(adapters.AdapterError("stop refused"))
    _no_close(a)
    with pytest.raises(adapters.ProtectionError) as e:
        a._place_stop("SOLUSDT", jupiter_perps.LONG, 95.0, {"qty": 2.0, "price": 100.0, "order_id": "tx1"})
    assert e.value.still_open == {"qty": 2.0, "price": 100.0, "order_id": "tx1"}


# ---------------------------------------------------------------- the engine

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture
def t(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def _sig(symbol="BTCUSDT", price=60_000.0, stop=59_400.0):
    return signals.make("s1", "1", symbol, 3_600_000, "1h", int(time.time() * 1000) - 3_600_000,
                        "long", price, stop, None, "test")


@pytest.fixture
def unprotected(monkeypatch):
    """The venue fills the entry, refuses the stop, and refuses the emergency close too."""
    def open_(self, symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct=0.2):
        fake.BOOK["positions"][symbol] = {"side": side, "qty": qty, "entry": 60_010.0,
                                          "liquidation": None, "unrealized_pnl": 0.0}
        raise adapters.ProtectionError("stop refused, and closing failed: OPEN WITHOUT A STOP",
                                       still_open={"qty": qty, "price": 60_010.0, "order_id": "o9"})
    monkeypatch.setattr(fake.FakeAdapter, "open", open_)


def test_the_engine_keeps_it_marks_it_for_closing_and_says_so(t, unprotected):
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "open_unprotected" and "OPEN WITHOUT A STOP" in ev["message"]
    pos = t.positions()["test:BTCUSDT"]
    assert pos["unprotected"] and pos["entry"] == 60_010.0 and pos["order_id"] == "o9"
    assert pos["stop_order_id"] is None
    assert pos["pending_close"]["attempts"] == 1 and pos["pending_close"]["next_try"] > time.time()
    assert any(r["event"] == "failed" and r.get("action") == "close" for r in trader.journal(10))


def test_the_retry_closes_it_even_after_a_restart(t, unprotected, monkeypatch):
    t.handle_signal(_sig(), AUTO, RISK)
    later = time.time() + 20
    monkeypatch.setattr(trader.time, "time", lambda: later)
    again = trader.Trader(state.load_config())            # the dashboard restarted in between
    again.reconcile()
    assert again.positions() == {} and "BTCUSDT" not in fake.BOOK["positions"]
    assert trader.journal(1)[0]["event"] == "closed"


def test_the_kill_switch_closes_it(t, unprotected):
    t.handle_signal(_sig(), AUTO, RISK)
    out = t.kill(True)
    assert len(out["closed"]) == 1 and t.positions() == {}


def test_its_risk_is_unmeasured_so_no_new_entry_counts_on_its_stop(t, unprotected):
    t.handle_signal(_sig(), AUTO, RISK)
    assert risk.exposure(t.positions().values())["open_risk_unmeasured"] == ["BTCUSDT"]
    ev = t.handle_signal(_sig("ETHUSDT", 3_000.0, 2_970.0), AUTO, RISK)
    assert ev["event"] == "rejected" and any("cannot be measured" in r for r in ev["reasons"])


def test_a_stop_refused_whose_close_worked_is_still_a_plain_failure(t, monkeypatch):
    def open_(self, *args, **kw):
        raise adapters.ProtectionError("stop refused; the position was closed")
    monkeypatch.setattr(fake.FakeAdapter, "open", open_)
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "failed" and ev["protection"] and t.positions() == {}


def test_it_is_never_booked_above_what_was_asked(t, monkeypatch):
    def open_(self, symbol, side, qty, *args, **kw):
        raise adapters.ProtectionError("stop refused, and closing failed: OPEN WITHOUT A STOP",
                                       still_open={"qty": qty + 7.0, "price": 60_010.0, "order_id": "o9"})
    monkeypatch.setattr(fake.FakeAdapter, "open", open_)
    t.handle_signal(_sig(), AUTO, RISK)
    pos = t.positions()["test:BTCUSDT"]
    assert pos["unprotected"] and pos["qty"] < 1.0


def test_the_close_keeps_failing_and_the_warning_does_not_claim_a_stop(t, unprotected, monkeypatch):
    t.handle_signal(_sig(), AUTO, RISK)
    monkeypatch.setattr(fake.FakeAdapter, "close", lambda self, symbol: (_ for _ in ()).throw(REFUSED))
    for _ in range(6):
        t._close("test:BTCUSDT", "retry")
    row = next(r for r in trader.journal(50) if r["event"] == "close_failed")
    said = row["message"]
    assert row["unprotected"] is True and "NO stop-loss" in said and "stays at the exchange" not in said


# ---------------------------------------------------------------- the page

def test_the_alerts_name_it_in_red_and_a_failed_close_is_not_a_failed_order():
    from pathlib import Path
    js = (Path(trader.__file__).parent / "static" / "alerts.js").read_text()
    assert 'open_unprotected: ["refused", "Open without a stop", "k-down"]' in js
    assert '"open_unprotected"' in js.split("const ALERTED", 1)[1].split("\n", 1)[0]
    assert 'e.action === "close" ? `Close failed' in js
