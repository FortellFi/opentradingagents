"""Client order IDs and lost replies, offline: fake exchanges, no network, no keys.

When an order request times out or its connection drops, the order may still have reached
the venue. These tests pin what the adapters do then: ask the venue for the order's own ID
before deciding, carry on (stop placed) when it is there, fail as before when it clearly is
not, fail loudly without guessing when the venue cannot be asked, and never send it twice.
A clear refusal is never looked up.
"""
import re
import socket
import types
import urllib.error

import pytest

from dashboard.adapters import (AdapterError, NoFillError, ProtectionError, UnknownOrderError,
                                build, ccxt_connector, imperial, jupiter_perps as J, orders)


# ---- CCXT's error classes, matched by name as the adapter does --------------------------

BaseError = type("BaseError", (Exception,), {})
ExchangeError = type("ExchangeError", (BaseError,), {})
InvalidOrder = type("InvalidOrder", (ExchangeError,), {})
OrderNotFound = type("OrderNotFound", (InvalidOrder,), {})
InsufficientFunds = type("InsufficientFunds", (ExchangeError,), {})
NotSupported = type("NotSupported", (ExchangeError,), {})
OperationFailed = type("OperationFailed", (BaseError,), {})
NetworkError = type("NetworkError", (OperationFailed,), {})
RequestTimeout = type("RequestTimeout", (NetworkError,), {})


MARKET = {"symbol": "BTC/USDT:USDT", "base": "BTC", "quote": "USDT", "type": "swap", "swap": True,
          "contractSize": 1.0, "limits": {"amount": {"min": 0.001}}, "precision": {}}


class FakeExchange:
    """What CCXTAdapter uses of a CCXT exchange. ``fail[kind]`` is raised when an order of
    that kind is sent; ``lands[kind]`` says whether the exchange took it before the error."""

    def __init__(self, cfg):
        self.name, self.urls, self.calls = "FakeEx", {}, []
        self.markets, self.pos, self.book = {MARKET["symbol"]: MARKET}, None, {}
        self.fail, self.lands = {}, {}
        self.lookup_error = None        # raised by every lookup
        self.by_client_id = True        # fetch_order accepts clientOrderId
        self.positions_down = False     # position reads fail once an entry was sent

    def load_markets(self):
        return self.markets

    def amount_to_precision(self, symbol, amount):
        return f"{amount:.3f}"

    def price_to_precision(self, symbol, price):
        return f"{price:.1f}"

    def fetch_ticker(self, symbol):
        return {"last": 50_000.0}

    def fetch_positions(self, symbols):
        if self.positions_down and any(c[0] == "create_order" for c in self.calls):
            raise RequestTimeout("positions: timed out")
        return [self.pos] if self.pos else []

    def set_margin_mode(self, *a):
        pass

    def set_leverage(self, *a):
        pass

    def cancel_all_orders(self, symbol, params=None):
        pass

    def cancel_order(self, oid, symbol, params=None):
        for o in self.book.values():
            if o["id"] == oid:
                o["status"] = "canceled"

    def fetch_open_orders(self, symbol, params=None):
        self.calls.append(("fetch_open_orders", params))
        if self.lookup_error:
            raise self.lookup_error
        return [o for o in self.book.values() if o["status"] == "open"]

    def fetch_closed_orders(self, symbol):
        self.calls.append(("fetch_closed_orders",))
        if self.lookup_error:
            raise self.lookup_error
        return [o for o in self.book.values() if o["status"] == "closed"]

    @staticmethod
    def kind(params):
        if params.get("timeInForce") == "IOC":
            return "entry"
        if params.get("stopLossPrice"):
            return "stop"
        return "target" if params.get("takeProfitPrice") else "close"

    def create_order(self, symbol, type_, side, amount, price=None, params=None):
        params = params or {}
        kind = self.kind(params)
        self.calls.append(("create_order", kind, params))
        err = self.fail.get(kind)
        if err is not None and not self.lands.get(kind):
            raise err
        cid = params["clientOrderId"]
        order = {"id": f"x{len(self.book) + 1}", "clientOrderId": cid, "status": "closed",
                 "filled": float(amount), "average": 50_010.0}
        if kind == "entry":
            self.pos = {"symbol": symbol, "contracts": float(amount), "side": "long" if side == "buy" else "short",
                        "entryPrice": 50_010.0}
        elif kind == "close":
            self.pos = None
        else:
            order.update(status="open", filled=0.0, average=None)
        self.book[cid] = order
        if err is not None:
            raise err           # taken by the exchange, but the reply is lost
        return dict(order)

    def fetch_order(self, oid, symbol, params=None):
        params = params or {}
        self.calls.append(("fetch_order", oid, params))
        if self.lookup_error:
            raise self.lookup_error
        cid = params.get("clientOrderId")
        if cid is None:
            return next(dict(o) for o in self.book.values() if o["id"] == oid)
        if not self.by_client_id:
            raise NotSupported("fetchOrder() by clientOrderId is not supported")
        if cid not in self.book:
            raise OrderNotFound(f"order {cid} not found")
        return dict(self.book[cid])


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(orders, "LOOKUP_WAIT", 0)
    monkeypatch.setattr(ccxt_connector, "_import_ccxt", lambda: types.SimpleNamespace(fakeex=FakeExchange))


def ccxt_adapter():
    return build({"kind": "ccxt", "exchange": "fakeex"}, {})


def sent(ad, kind):
    return [c for c in ad.ex.calls if c[0] == "create_order" and c[1] == kind]


def lookups(ad):
    """Every read of orders made after the first order went out."""
    calls = ad.ex.calls
    first = next((i for i, c in enumerate(calls) if c[0] == "create_order"), len(calls))
    return [c for c in calls[first:] if c[0] in ("fetch_order", "fetch_open_orders", "fetch_closed_orders")]


def open_long(ad, target=None):
    return ad.open("BTCUSDT", "long", 0.01, 49_000.0, target, 2, "isolated")


# ---- the IDs ---------------------------------------------------------------------------

def test_every_order_carries_a_fresh_client_id_of_ours():
    ad = ccxt_adapter()
    res = open_long(ad, target=52_000.0)
    assert not lookups(ad)                       # the happy path asks nothing more than before
    ad.close("BTCUSDT")
    ids = [c[2]["clientOrderId"] for c in ad.ex.calls if c[0] == "create_order"]
    assert [c[1] for c in ad.ex.calls if c[0] == "create_order"] == ["entry", "stop", "target", "close"]
    assert len(set(ids)) == 4
    for cid in ids:     # letters and digits, starts with a letter, fits every venue's limit
        assert re.fullmatch(r"ota[0-9a-f]{21}", cid)
    assert res["stop_order_id"] and res["target_order_id"]


def test_hyperliquid_ids_are_128_bit_hex():
    assert re.fullmatch(r"0x6f7461[0-9a-f]{26}", orders.hex_client_id())
    assert orders.hex_client_id() != orders.hex_client_id()


# ---- a lost entry reply ------------------------------------------------------------------

def test_lost_entry_reply_but_the_order_exists_is_placed_and_gets_its_stop():
    ad = ccxt_adapter()
    ad.ex.fail["entry"], ad.ex.lands["entry"] = RequestTimeout("read timed out"), True
    res = open_long(ad)
    entry = sent(ad, "entry")
    assert len(entry) == 1                                       # never sent twice
    assert ("fetch_order", None, {"clientOrderId": entry[0][2]["clientOrderId"]}) in ad.ex.calls
    assert len(sent(ad, "stop")) == 1 and res["stop_order_id"]
    assert res["qty"] == pytest.approx(0.01) and res["order_id"] == "x1"


def test_lost_entry_reply_and_no_such_order_is_a_failure_as_before():
    ad = ccxt_adapter()
    ad.ex.fail["entry"] = RequestTimeout("read timed out")
    with pytest.raises(AdapterError, match="read timed out") as e:
        open_long(ad)
    assert not isinstance(e.value, (NoFillError, UnknownOrderError))  # NoFillError would be retried
    assert len(sent(ad, "entry")) == 1 and not sent(ad, "stop")
    assert len([c for c in ad.ex.calls if c[0] == "fetch_order"]) == orders.LOOKUPS


def test_lost_entry_reply_and_the_lookup_fails_too_is_unknown_never_a_guess():
    ad = ccxt_adapter()
    ad.ex.fail["entry"], ad.ex.lands["entry"] = RequestTimeout("read timed out"), True
    ad.ex.lookup_error, ad.ex.positions_down = RequestTimeout("still down"), True
    with pytest.raises(UnknownOrderError, match="may be live, with no stop"):
        open_long(ad)
    assert len(sent(ad, "entry")) == 1 and not sent(ad, "stop")


def test_a_position_that_appeared_counts_even_when_the_order_cannot_be_found():
    ad = ccxt_adapter()
    ad.ex.fail["entry"], ad.ex.lands["entry"] = RequestTimeout("read timed out"), True
    ad.ex.lookup_error = NetworkError("order lookups are down")
    res = open_long(ad)
    assert len(sent(ad, "entry")) == 1 and len(sent(ad, "stop")) == 1
    assert res["qty"] == pytest.approx(0.01)


def test_without_lookup_by_client_id_the_recent_orders_are_searched():
    ad = ccxt_adapter()
    ad.ex.by_client_id = False
    ad.ex.fail["entry"], ad.ex.lands["entry"] = RequestTimeout("read timed out"), True
    # already long, so a position after the timeout proves nothing: the order list must
    ad.ex.pos = {"symbol": MARKET["symbol"], "contracts": 0.01, "side": "long", "entryPrice": 49_000.0}
    res = open_long(ad)
    assert ("fetch_closed_orders",) in ad.ex.calls and res["stop_order_id"]


def test_a_clear_refusal_is_not_looked_up():
    ad = ccxt_adapter()
    ad.ex.fail["entry"] = InsufficientFunds("margin is insufficient")
    with pytest.raises(AdapterError, match="margin is insufficient") as e:
        open_long(ad)
    assert not isinstance(e.value, UnknownOrderError)
    assert not lookups(ad) and len(sent(ad, "entry")) == 1


# ---- a lost stop reply -------------------------------------------------------------------

def test_lost_stop_reply_but_the_stop_exists_keeps_the_position():
    ad = ccxt_adapter()
    ad.ex.fail["stop"], ad.ex.lands["stop"] = RequestTimeout("read timed out"), True
    res = open_long(ad)
    assert len(sent(ad, "stop")) == 1 and not sent(ad, "close") and ad.ex.pos
    assert res["stop_order_id"] == "x2"


def test_lost_stop_reply_that_cannot_be_checked_closes_the_position():
    ad = ccxt_adapter()
    ad.ex.fail["stop"] = RequestTimeout("read timed out")
    ad.ex.lookup_error = RequestTimeout("still down")     # the close itself still goes through
    with pytest.raises(ProtectionError, match="position was closed"):
        open_long(ad)
    assert len(sent(ad, "stop")) == 1 and len(sent(ad, "close")) == 1 and ad.ex.pos is None


# ---- what counts as a lost reply ---------------------------------------------------------

@pytest.mark.parametrize("err,lost", [
    (RequestTimeout("timed out"), True),
    (NetworkError("connection reset"), True),
    (InsufficientFunds("margin"), False),
    (OrderNotFound("no such order"), False),
    (TimeoutError("timed out"), True),
    (socket.timeout("timed out"), True),
    (ConnectionResetError("reset by peer"), True),
    (ConnectionRefusedError("refused"), False),
    (urllib.error.URLError(socket.gaierror("no such host")), False),
    (urllib.error.URLError(TimeoutError("timed out")), True),
    (urllib.error.HTTPError("u", 504, "Gateway Timeout", {}, None), True),
    (urllib.error.HTTPError("u", 400, "Bad Request", {}, None), False),
    (ValueError("bad number"), False),
], ids=[
    # Explicit ids: pytest builds one from the value otherwise, and on Python 3.9
    # urllib.error.HTTPError still inherits tempfile._TemporaryFileWrapper, whose
    # __getattr__ raises KeyError('file') when pytest reads __name__ off it.
    "RequestTimeout", "NetworkError", "InsufficientFunds", "OrderNotFound",
    "TimeoutError", "socket.timeout", "ConnectionResetError", "ConnectionRefusedError",
    "URLError-gaierror", "URLError-timeout", "HTTPError-504", "HTTPError-400",
    "ValueError",
])
def test_ambiguous(err, lost):
    assert orders.ambiguous(err) is lost
    wrapped = AdapterError("placing the entry order failed")
    wrapped.__cause__ = err
    assert orders.ambiguous(wrapped) is lost


# ---- Imperial: no client order ID in its API, so the position is the lookup -------------

WALLET = imperial.b58encode(bytes([1]) * 32)
IMP_POSITION = {"asset": "BTC", "side": "long", "status": "open", "profileIndex": 0,
                "sizeTokenAmount": "0.01", "entryPrice": "50000"}


class ImperialVenue:
    """A stand-in for Imperial's ``_request``. ``entry`` is "ok", "lost" (taken, reply lost),
    "dropped" (not taken, reply lost) or "refused"; ``reads_down`` fails position reads."""

    def __init__(self, entry="ok"):
        self.entry, self.reads_down, self.open_pos, self.calls = entry, False, False, []

    def __call__(self, method, path, params=None, body=None, auth=True):
        self.calls.append((path, body))
        if path == "/armada/markets":
            return [{"symbol": "BTC", "markPrice": 50000.0, "maxLeverage": 50.0}]
        if path == "/positions":
            if self.reads_down and self.entry != "ok":
                raise orders.mark(AdapterError("Imperial GET /positions failed: timed out"), TimeoutError())
            return {"dataList": [IMP_POSITION] if self.open_pos else []}
        if path == "/orders":
            return {"dataList": []}
        if path == "/mobile/orders" and body["action"] == imperial.ACTION_INCREASE:
            if self.entry == "refused":
                raise AdapterError("Imperial POST /mobile/orders failed (400): insufficient collateral")
            if self.entry in ("ok", "lost"):
                self.open_pos = True
            if self.entry != "ok":
                raise orders.mark(AdapterError("Imperial POST /mobile/orders failed: timed out"), TimeoutError())
        return {"success": True, "orderPda": "PDA"}


@pytest.fixture
def imp(monkeypatch):
    monkeypatch.setattr(imperial, "Signer", lambda seed, public=None: types.SimpleNamespace(public=bytes([9]) * 32))
    monkeypatch.setattr(imperial.time, "sleep", lambda *_: None)

    def make(entry):
        key = "[" + ",".join(["0"] * 64) + "]"        # 64 zeros: content ignored by the fake signer
        a = imperial.Adapter({"kind": "imperial", "profile": 0}, {"api_key": WALLET, "secret": key})
        a._request = ImperialVenue(entry)
        return a
    return make


def imp_entries(a):
    return [b for p, b in a._request.calls if p == "/mobile/orders" and b["action"] == imperial.ACTION_INCREASE]


def test_imperial_lost_entry_reply_with_a_position_is_placed_and_gets_its_stop(imp):
    a = imp("lost")
    res = a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    stops = [b for p, b in a._request.calls if p == "/mobile/orders" and b["orderType"] == imperial.ORDER_STOP_LIMIT]
    assert len(imp_entries(a)) == 1 and len(stops) == 1 and res["stop_order_id"]


def test_imperial_lost_entry_reply_without_a_position_is_a_failure_not_a_retry(imp):
    a = imp("dropped")
    with pytest.raises(AdapterError, match="timed out") as e:
        a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    assert not isinstance(e.value, (NoFillError, UnknownOrderError)) and len(imp_entries(a)) == 1


def test_imperial_lost_entry_reply_and_no_position_read_is_unknown(imp):
    a = imp("lost")
    a._request.reads_down = True
    with pytest.raises(UnknownOrderError):
        a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    assert len(imp_entries(a)) == 1


def test_imperial_clear_refusal_is_not_looked_up(imp):
    a = imp("refused")
    with pytest.raises(AdapterError, match="insufficient collateral"):
        a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    after = [p for p, _ in a._request.calls][[p for p, _ in a._request.calls].index("/mobile/orders"):]
    assert "/positions" not in after


def test_imperial_transport_marks_a_timeout_as_ambiguous(monkeypatch, imp):
    a = imp("ok")
    del a._request
    monkeypatch.setattr(a, "_token", lambda: "session")

    def timeout(*_a, **_k):
        raise TimeoutError("The read operation timed out")
    monkeypatch.setattr(imperial.urllib.request, "urlopen", timeout)
    with pytest.raises(AdapterError) as e:
        a._request("POST", "/mobile/orders", body={})
    assert orders.ambiguous(e.value)


# ---- Jupiter: the transaction signature is the ID, fixed before sending -----------------

SOL_POSITION = {"asset": "SOL", "side": "long", "positionPubkey": "P", "sizeTokenAmount": "1",
                "tpslRequests": [{"requestType": "sl", "positionRequestPubkey": "SL"}]}


@pytest.fixture
def jup(monkeypatch):
    from dashboard.adapters import phoenix as px

    class Signer:
        def __init__(self, seed, public=None):
            self.public = public if public is not None else bytes(32)
    monkeypatch.setattr(J, "Signer", Signer)
    seed, pub = bytes(range(32)), bytes(range(32, 64))
    a = build({"kind": "jupiter_perps"}, {"api_key": px.b58encode(pub), "secret": px.b58encode(seed + pub)})
    a._sleep = lambda *_: None
    for name, fn in {"_verify_custodies": lambda: None, "_mark": lambda s: 150.0,
                     "_require_funds": lambda *x: None,
                     "_api": lambda *x, **k: {"serializedTxBase64": "AA=="}}.items():
        setattr(a, name, fn)
    a.found = None
    a._find = lambda s: a.found if a.sent else None
    a.sent = 0

    def lost_send(action, tx, want):
        a.sent += 1
        err = AdapterError("Solana did not confirm transaction in time; it may still land")
        err.ambiguous = True
        raise err
    a._send = lost_send
    return a


def test_jupiter_unconfirmed_entry_that_landed_carries_on(jup):
    jup.found = SOL_POSITION
    res = jup.open("SOL", "long", 1.0, 140.0, None, 2, "isolated")
    assert jup.sent == 1 and res["stop_order_id"] == "SL"


def test_jupiter_unconfirmed_entry_with_no_position_is_unknown_never_a_no_fill(jup):
    with pytest.raises(UnknownOrderError):
        jup.open("SOL", "long", 1.0, 140.0, None, 2, "isolated")
    assert jup.sent == 1


def test_jupiter_confirm_reads_again_after_a_failed_read(monkeypatch):
    a = types.SimpleNamespace(_sleep=lambda *_: None)
    answers = iter([AdapterError("Solana RPC getSignatureStatuses failed: timed out"),
                    {"value": [{"confirmationStatus": "confirmed"}]}])

    def rpc(method, params):
        x = next(answers)
        if isinstance(x, Exception):
            raise x
        return x
    a._rpc = rpc
    assert J.Adapter._confirm(a, "SIG", 10) is True


def test_jupiter_confirm_that_never_answers_is_ambiguous(monkeypatch):
    monkeypatch.setattr(J, "CONFIRM_POLLS", 2)

    def down(method, params):
        raise AdapterError("Solana RPC failed: timed out")
    a = types.SimpleNamespace(_sleep=lambda *_: None, _rpc=down)
    with pytest.raises(AdapterError) as e:
        J.Adapter._confirm(a, "SIG", 10)
    assert orders.ambiguous(e.value)


def test_ambiguous_survives_an_exception_whose_getattr_raises():
    """Python 3.9's urllib.error.HTTPError inherits tempfile._TemporaryFileWrapper, whose
    __getattr__ raises KeyError (not AttributeError) for an unknown name -- so getattr(e,
    "ambiguous", None) raised instead of returning the default, and a 504 from a venue blew
    up the lost-reply path instead of being treated as ambiguous. Pinned with a stand-in so
    the guard holds on every Python, not only the one the CI job happens to run."""
    class Hostile(urllib.error.HTTPError):
        def __getattr__(self, name):            # what 3.9's tempfile wrapper does
            raise KeyError("file")

    assert orders.ambiguous(Hostile("u", 504, "Gateway Timeout", {}, None)) is True
    assert orders.ambiguous(Hostile("u", 400, "Bad Request", {}, None)) is False
    # and an explicitly marked error is still read off the instance
    assert orders.ambiguous(orders.mark(ValueError("x"), Hostile("u", 504, "GT", {}, None))) is True
