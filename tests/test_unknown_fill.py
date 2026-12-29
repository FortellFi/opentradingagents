"""A missed fill read must never place the order again.

NoFillError means the venue said plainly that nothing filled; only then is an entry retried.
A lost reply, a POST that timed out, or an order the venue took while the account read shows
nothing yet is an UNKNOWN outcome (``UnknownOrderError``): never retried, recorded as a
provisional position so reconcile, exits and the kill switch cover it, and resolved on later
reads without booking any P&L. Fakes only, no network."""
import io
import json
import socket
import time
import urllib.error

import pytest

from dashboard import adapters, secrets, signals, state, trader
from dashboard.adapters import fake, fortell

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


# ---------------------------------------------------------------- the Fortell adapter

MKT = {"marketId": "PHOENIX-PERP-BTC", "symbol": "BTC", "markUsd": 46700.0, "lotUsd": 4.67,
       "minOrderUsd": 4.67, "maxLeverage": 5, "tradable": True, "fresh": True}
FILLED = {"marketId": "PHOENIX-PERP-BTC", "side": "short", "entryUsd": 46668.0, "baseQty": 0.0002}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(fortell.time, "sleep", lambda s: None)
    from dashboard.adapters import bullet
    monkeypatch.setattr(bullet.time, "sleep", lambda s: None)


def _adapter(monkeypatch, reply, reads):
    """``reply``: what POST /perps/open returns (or an exception to raise). ``reads``: what
    each account read shows, one list of positions per read (the last one repeats)."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    seen = {"posts": 0, "reads": 0}
    reads = list(reads)

    def call(method, path, params=None, body=None):
        if method == "POST":
            seen["posts"] += 1
            a._account_cache = None
            if isinstance(reply, Exception):
                raise reply
            return reply
        if path == "/perps/positions":
            i = min(seen["reads"], len(reads) - 1)
            seen["reads"] += 1
            return {"challenge": {"equityUsd": 100.0, "positions": list(reads[i]),
                                  "stopAndTakeOrders": [{"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss",
                                                         "status": "active", "orderId": "s1"}]}}
        return {}
    monkeypatch.setattr(a, "_call", call)
    monkeypatch.setattr(a, "_foreign_open", lambda s: False)   # no other agent in this market
    a.seen = seen
    return a


def test_no_position_after_a_plain_reply_is_unknown_not_a_nofill(monkeypatch):
    a = _adapter(monkeypatch, {"ok": True}, [[]])
    with pytest.raises(adapters.UnknownOrderError) as e:
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert not isinstance(e.value, adapters.NoFillError)
    assert a.seen["posts"] == 1 and a.seen["reads"] >= 2     # read again, each time from the venue


def test_a_fill_that_shows_on_a_later_read_is_a_fill(monkeypatch):
    a = _adapter(monkeypatch, {"ok": True}, [[], [FILLED]])
    res = a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert res["price"] == 46668.0 and res["qty"] == 0.0002 and a.seen["posts"] == 1


def test_an_unknown_reason_is_not_a_nofill(monkeypatch):
    a = _adapter(monkeypatch, {"reason": "something_new"}, [[]])
    with pytest.raises(adapters.UnknownOrderError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_a_named_refusal_is_still_a_nofill(monkeypatch):
    a = _adapter(monkeypatch, {"reason": "slippage"}, [[]])
    with pytest.raises(adapters.NoFillError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert a.seen["reads"] == 0


def test_an_account_read_that_fails_after_the_order_is_unknown(monkeypatch):
    a = _adapter(monkeypatch, {"ok": True}, [[]])
    real = a._call

    def call(method, path, params=None, body=None):
        if method == "GET":
            raise adapters.AdapterError("Fortell GET /perps/positions failed: timed out")
        return real(method, path, params, body)
    monkeypatch.setattr(a, "_call", call)
    with pytest.raises(adapters.UnknownOrderError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_a_stop_read_that_fails_after_a_fill_does_not_lose_the_fill(monkeypatch):
    a = _adapter(monkeypatch, {"ok": True}, [[FILLED]])
    monkeypatch.setattr(a, "_protection", lambda s, k: (_ for _ in ()).throw(adapters.AdapterError("x")))
    res = a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert res["qty"] == 0.0002 and any("stop" in w for w in res["warnings"])


def _urlopen_raising(exc):
    def urlopen(req, timeout=None):
        if req.get_method() == "GET":
            return io.BytesIO(json.dumps({"challenge": {"equityUsd": 100.0, "positions": []}}).encode())
        raise exc
    return urlopen


def _http_error(code, body):
    return urllib.error.HTTPError("https://api.fortell.finance/v1/agent/perps/open", code, "x", {},
                                  io.BytesIO(json.dumps(body).encode()))


@pytest.mark.parametrize("exc", [socket.timeout("timed out"),
                                 urllib.error.URLError(ConnectionResetError("connection reset")),
                                 ConnectionResetError("reset by peer")])
def test_a_post_that_times_out_or_loses_its_reply_is_unknown(monkeypatch, exc):
    monkeypatch.setattr("urllib.request.urlopen", _urlopen_raising(exc))
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    with pytest.raises(adapters.UnknownOrderError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_a_post_with_an_unreadable_reply_is_unknown(monkeypatch):
    def urlopen(req, timeout=None):
        if req.get_method() == "GET":
            return io.BytesIO(json.dumps({"challenge": {"equityUsd": 100.0, "positions": []}}).encode())
        return io.BytesIO(b"<html>bad gateway")
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    with pytest.raises(adapters.UnknownOrderError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_a_post_that_gets_a_5xx_is_unknown(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", _urlopen_raising(_http_error(502, {"error": "upstream"})))
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    with pytest.raises(adapters.UnknownOrderError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_a_422_price_moved_keeps_its_behaviour(monkeypatch):
    """A named refusal in an HTTP error: a plain AdapterError, which the engine journals as
    failed and never retries, exactly as before. Not a NoFill, not unknown."""
    monkeypatch.setattr("urllib.request.urlopen", _urlopen_raising(
        _http_error(422, {"error": {"code": "price_moved", "message": "the price moved"}})))
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    with pytest.raises(adapters.AdapterError) as e:
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert type(e.value) is adapters.AdapterError and "422" in str(e.value)


def test_a_failed_read_is_never_unknown(monkeypatch):
    def urlopen(req, timeout=None):
        raise socket.timeout("timed out")
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    with pytest.raises(adapters.AdapterError) as e:
        a._call("GET", "/perps/positions")
    assert type(e.value) is adapters.AdapterError


# ---------------------------------------------------------------- the engine

@pytest.fixture
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture(params=[False, True], ids=["no-deal-list", "lists-deals"])
def t(no_keychain, monkeypatch, request):
    """Every rule here holds on both kinds of venue: an order that never filled has no closed
    deal, so a venue that lists its deals must not keep it on the books waiting for one."""
    monkeypatch.setattr(fake.FakeAdapter, "LISTS_DEALS", request.param, raising=False)
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


@pytest.fixture
def unknown(monkeypatch):
    """The venue takes the order but the reply is lost. ``fills`` says whether it really
    filled (a position appears in the book) or not."""
    state_ = {"calls": 0, "fills": False}

    def open_(self, symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct=0.2):
        state_["calls"] += 1
        if state_["fills"]:
            fake.BOOK["positions"][symbol] = {"side": side, "qty": qty * 0.98, "entry": 60_123.0,
                                              "liquidation": None, "unrealized_pnl": 0.0}
            fake.BOOK["orders"].append(("stop", symbol, stop))
        raise adapters.UnknownOrderError("the entry's reply was lost (timed out)", order_id="ota-abc")
    monkeypatch.setattr(fake.FakeAdapter, "open", open_)
    return state_


def sig(action="long", symbol="BTCUSDT", strategy="s1"):
    px = fake.BOOK["prices"][symbol]
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", (int(time.time()) - 30) * 1000,
                        action, px, px * 0.99, px * 1.02, "test")


def later(t, seconds=61.0):
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for miss in t._missing.values():
        miss["last_at"] -= seconds
        miss["since"] -= seconds


def named(ev):
    return [e for e in trader.journal(1000) if e["event"] == ev]


def test_an_unknown_outcome_is_never_retried_and_is_recorded(t, unknown):
    s = sig()                       # built once: its id holds the time, so a second one can differ
    ev = t.handle_signal(s, AUTO, RISK)
    assert unknown["calls"] == 1                                 # nofill_retries is 2: not used
    assert ev["event"] == "open_unknown"
    pos = t.positions()["test:BTCUSDT"]
    assert pos["provisional"] and pos["stop"] == pytest.approx(59_400.0) and pos["target"] == pytest.approx(61_200.0)
    assert pos["signal"] == s["id"] and pos["order_id"] == "ota-abc"
    assert named("nofill") == [] and named("opened") == []


def test_the_same_signal_again_does_not_place_a_second_order(t, unknown):
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    t.handle_signal(s, AUTO, RISK)
    assert unknown["calls"] == 1


def test_a_provisional_position_counts_against_the_limits(t, unknown):
    t.cfg["limits"]["max_open_positions"] = 1
    state.set_limit("max_open_positions", 1)
    t.handle_signal(sig(), AUTO, RISK)
    ev = t.handle_signal(sig(symbol="ETHUSDT", strategy="s2"), AUTO, RISK)
    assert ev["event"] == "rejected" and any("positions are already open" in r for r in ev["reasons"])
    ctx = t._ctx("test")
    assert ctx["open_risk_usd"] > 0 and ctx["orders_last_hour"] == 1


def test_reconcile_confirms_a_fill_with_the_real_entry_and_qty(t, unknown):
    unknown["fills"] = True
    t.handle_signal(sig(), AUTO, RISK)
    t.reconcile()
    pos = t.positions()["test:BTCUSDT"]
    assert "provisional" not in pos
    assert pos["entry"] == 60_123.0 and pos["qty"] == pytest.approx(fake.BOOK["positions"]["BTCUSDT"]["qty"])
    assert len(named("open_confirmed")) == 1 and named("closed") == []


def test_reconcile_drops_one_that_never_filled_after_two_reads_and_books_nothing(t, unknown):
    t.handle_signal(sig(), AUTO, RISK)
    t.reconcile()
    assert "test:BTCUSDT" in t.positions()                       # one read is not enough
    later(t)
    t.reconcile()
    assert t.positions() == {}
    assert len(named("open_not_filled")) == 1 and named("closed") == []


def test_the_kill_switch_covers_a_provisional_position(t, unknown):
    unknown["fills"] = True
    t.handle_signal(sig(), AUTO, RISK)
    t.kill(True)
    assert t.positions() == {} and "BTCUSDT" not in fake.BOOK["positions"]
    closed = named("closed")
    assert len(closed) == 1 and closed[0]["entry"] == 60_123.0      # the real entry, not the guess


def test_closing_a_provisional_that_never_filled_books_no_pnl(t, unknown):
    t.handle_signal(sig(), AUTO, RISK)
    t.kill(True)
    later(t)
    t.reconcile()            # if the close's own read was not enough to call it gone, this is
    assert t.positions() == {}
    assert named("closed") == [] and len(named("open_not_filled")) == 1


def test_a_nofill_is_still_retried(t, monkeypatch):
    calls = []

    def nofill(self, *a, **k):
        calls.append(1)
        raise adapters.NoFillError("the price moved past your slippage limit (slippage)")
    monkeypatch.setattr(fake.FakeAdapter, "open", nofill)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert len(calls) == 3 and ev["event"] == "skipped" and t.positions() == {}


def test_a_plain_refusal_is_failed_and_never_retried(t, monkeypatch):
    calls = []

    def refused(self, *a, **k):
        calls.append(1)
        raise adapters.AdapterError('POST /perps/open failed (422): {"error":{"code":"price_moved"}}')
    monkeypatch.setattr(fake.FakeAdapter, "open", refused)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert len(calls) == 1 and ev["event"] == "failed" and t.positions() == {}


def test_exits_and_trailing_leave_a_provisional_alone_until_it_is_known(t, unknown):
    t.handle_signal(sig(), AUTO, RISK)
    key, pos = "test:BTCUSDT", t.positions()["test:BTCUSDT"]
    assert t._trail(key, pos, [{"ts": 0, "close": 70_000.0}], "1m", {"trailing_stop": {"after_r": 0.1}}) is None


def test_an_exit_signal_closes_a_provisional_that_filled_at_its_real_entry(t, unknown):
    unknown["fills"] = True
    t.handle_signal(sig(), AUTO, RISK)
    ev = t.handle_signal(sig("exit"), AUTO, RISK)
    assert ev["event"] == "closed" and ev["entry"] == 60_123.0 and "BTCUSDT" not in fake.BOOK["positions"]


# ---------------------------------------------------------------- the other adapters

def _bare(cls, **attrs):
    a = cls.__new__(cls)
    a.connection, a.label = {}, "test venue"
    for k, v in attrs.items():
        setattr(a, k, v)
    return a


def _lost(msg="timed out"):
    from dashboard.adapters import orders
    return orders.mark(adapters.AdapterError(msg), socket.timeout(msg))


@pytest.fixture
def bullet_ad(monkeypatch):
    from decimal import Decimal

    from dashboard.adapters import bullet
    a = _bare(bullet.Adapter)
    monkeypatch.setattr(a, "price", lambda s: 100.0)
    monkeypatch.setattr(a, "_round_price", lambda s, p: Decimal(str(round(float(p), 2))))
    monkeypatch.setattr(a, "_order_payload", lambda s, o: b"payload")
    a.sent = []
    return a


@pytest.mark.parametrize("how", ["taken", "lost"])
def test_bullet_an_order_with_no_position_showing_is_unknown(monkeypatch, bullet_ad, how):
    def submit(payload, what):
        bullet_ad.sent.append(what)
        if how == "lost":
            raise _lost()
        return {"status": "success"}
    monkeypatch.setattr(bullet_ad, "_submit", submit)
    monkeypatch.setattr(bullet_ad, "_settle", lambda s, want_open: None)
    with pytest.raises(adapters.UnknownOrderError):
        bullet_ad.open("BTCUSDT", "long", 0.1, 95.0, None, 1, "isolated")
    assert bullet_ad.sent == ["entry"]


def test_bullet_a_position_read_that_fails_after_the_order_is_unknown(monkeypatch, bullet_ad):
    monkeypatch.setattr(bullet_ad, "_submit", lambda p, w: {"status": "success"})

    def down(s, want_open):
        raise adapters.AdapterError("GET /fapi/v2/positionRisk failed: timed out")
    monkeypatch.setattr(bullet_ad, "_settle", down)
    with pytest.raises(adapters.UnknownOrderError):
        bullet_ad.open("BTCUSDT", "long", 0.1, 95.0, None, 1, "isolated")


def test_bullet_a_refusal_is_still_a_nofill(monkeypatch, bullet_ad):
    def refuse(payload, what):
        raise adapters.AdapterError("Bullet refused the entry: insufficient margin")
    monkeypatch.setattr(bullet_ad, "_submit", refuse)
    with pytest.raises(adapters.NoFillError):
        bullet_ad.open("BTCUSDT", "long", 0.1, 95.0, None, 1, "isolated")


def test_bullet_a_5xx_is_marked_as_a_lost_reply(monkeypatch):
    from dashboard.adapters import bullet, orders
    a = _bare(bullet.Adapter)

    def urlopen(req, timeout=None):
        raise urllib.error.HTTPError("https://x", 503, "x", {}, io.BytesIO(b"busy"))
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    with pytest.raises(adapters.AdapterError) as e:
        a._post("/tx/submit", {"body": "x"})
    assert orders.ambiguous(e.value)


def test_imperial_an_order_taken_with_no_position_showing_is_unknown(monkeypatch):
    from dashboard.adapters import imperial
    a = _bare(imperial.Adapter, wallet="W", profile=0)
    monkeypatch.setattr(a, "_market", lambda s: {"maxLeverage": 5})
    monkeypatch.setattr(a, "price", lambda s: 100.0)
    sent = []
    monkeypatch.setattr(a, "_order", lambda body: sent.append(body) or {"success": True})
    monkeypatch.setattr(a, "_settle", lambda s, want_open: None)
    with pytest.raises(adapters.UnknownOrderError):
        a.open("SOLUSDT", "long", 1.0, 95.0, None, 1, "isolated")
    assert len(sent) == 1


def test_jupiter_a_landed_request_no_keeper_filled_yet_is_unknown(monkeypatch):
    from dashboard.adapters import jupiter_perps as jp
    a = _bare(jp.Adapter, wallet="W")
    monkeypatch.setattr(a, "_verify_custodies", lambda: None)
    monkeypatch.setattr(a, "_find", lambda s: None)
    monkeypatch.setattr(a, "_mark", lambda s: 100.0)
    monkeypatch.setattr(a, "_require_funds", lambda *x: None)
    monkeypatch.setattr(a, "_api", lambda *x, **k: {"serializedTxBase64": "AA=="})
    sent = []
    monkeypatch.setattr(a, "_send", lambda action, ser, want: sent.append(action) or ("sig1", True))
    monkeypatch.setattr(a, "_await_fill", lambda s, want_open: None)
    with pytest.raises(adapters.UnknownOrderError) as e:
        a.open("SOLUSDT", "long", 1.0, 95.0, None, 2, "isolated")
    assert sent == ["entry"] and e.value.order_id == "sig1"


def _ccxt(monkeypatch, order, fetched=None, position=None):
    from dashboard.adapters import ccxt_connector

    class Ex:
        def amount_to_precision(self, s, a):
            return f"{a:.3f}"

        def price_to_precision(self, s, p):
            return f"{p:.1f}"

        def fetch_order(self, oid, s, params=None):
            if fetched is None:
                raise RuntimeError("cannot read the order")
            return dict(fetched)

    a = _bare(ccxt_connector.CCXTAdapter, ex=Ex())
    monkeypatch.setattr(a, "_market", lambda s: {"symbol": "BTC/USDT:USDT", "contractSize": 1})
    monkeypatch.setattr(a, "position", lambda s: position)
    monkeypatch.setattr(a, "cleanup", lambda s: 0)
    monkeypatch.setattr(a, "_set_margin", lambda *x: [])
    monkeypatch.setattr(a, "price", lambda s: 50_000.0)
    monkeypatch.setattr(a, "_entry", lambda *x, **k: dict(order))
    return a


def test_ccxt_an_entry_whose_order_record_cannot_be_read_is_unknown(monkeypatch):
    a = _ccxt(monkeypatch, {"id": "x1", "clientOrderId": "ota1", "status": "open", "filled": None})
    with pytest.raises(adapters.UnknownOrderError) as e:
        a.open("BTCUSDT", "long", 0.01, 49_000.0, None, 1, "isolated")
    assert e.value.order_id == "ota1"


def test_ccxt_a_finished_order_that_filled_nothing_is_still_a_nofill(monkeypatch):
    a = _ccxt(monkeypatch, {"id": "x1", "status": "canceled", "filled": 0.0})
    with pytest.raises(adapters.NoFillError):
        a.open("BTCUSDT", "long", 0.01, 49_000.0, None, 1, "isolated")


# ---------------------------------------------------------------- with the paths that landed beside it

def test_a_provisional_position_records_its_timeframe_for_missed_exits(t, unknown):
    t.handle_signal(sig(), AUTO, RISK)
    pos = t.positions()["test:BTCUSDT"]
    assert pos["timeframe"] == "1m"
    sim, why = trader.missed_exit(pos, "s1", "BTCUSDT", "1m", [1, 2], [])
    assert sim is None and "not confirmed" in why                # never caught up while unknown


def test_the_kill_switch_reports_an_unseen_provisional_as_still_open(t, unknown):
    t.handle_signal(sig(), AUTO, RISK)
    res = t.kill(True)
    assert res["closed"] == [] and [e["symbol"] for e in res["failed"]] == ["BTCUSDT"]
    assert t.positions()["test:BTCUSDT"]["pending_close"]       # kept, with its stop, until settled


def test_a_close_that_finds_a_protected_provisional_gone_cancels_its_leftovers(t, unknown, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["orders"].append(("stop", "BTCUSDT", 59_400.0))   # the venue took the stop, not the entry
    monkeypatch.setattr(fake.FakeAdapter, "protection_active",
                        lambda ad, s: any(o[0] in ("stop", "target") and o[1] == s for o in fake.BOOK["orders"]),
                        raising=False)
    t.reconcile()                                                # one miss, its stop still active
    later(t, trader.MISS_PROTECTED_MAX_SECONDS + 1)
    t.handle_signal(sig("exit"), AUTO, RISK)                     # the close path reaches the timeout
    assert t.positions() == {} and named("closed") == []
    assert [e["reason"] for e in named("open_not_filled")] == ["not at the venue"]   # the close's path
    assert not [o for o in fake.BOOK["orders"] if o[1] == "BTCUSDT" and o[0] in ("stop", "target")]
