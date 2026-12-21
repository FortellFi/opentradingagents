"""The Pacifica adapter, with no network and no real signing key.

A fake signer stands in for ed25519 (so no ``cryptography`` install), and a fake Pacifica
API serves one account with an in-memory position and order book. The security-critical
checks are the focus: the main wallet's own key is refused, and the single signing
chokepoint will sign only orders and cancels -- never a withdraw or transfer.
"""
import json

import pytest

from dashboard.adapters import AdapterError, NoFillError, ProtectionError, UnknownOrderError, build
from dashboard.adapters import pacifica as pf
from dashboard.adapters.phoenix import b58encode

SEED, PUB = bytes(range(32)), bytes(range(32, 64))
AGENT = b58encode(PUB)                          # the agent key's public address
WALLET = b58encode(b"\x01" * 32)                # the main account wallet, different from the agent
KEY_TEXT = b58encode(SEED + PUB)                # what a wallet exports (64 bytes base58)

INFO = [{"symbol": "BTC", "tick_size": "1", "lot_size": "0.001", "min_order_size": "10",
         "max_order_size": "5000000", "max_leverage": 50, "isolated_only": False,
         "instrument_type": "perpetual", "base_asset": "BTC"}]
PRICES = [{"symbol": "BTC", "mark": "50000", "oracle": "50000", "mid": "50000"}]


class FakeSigner:
    def __init__(self, seed, public=None):
        self.public = public if public is not None else bytes(32)

    def sign(self, message):
        FakeSigner.last = message
        return b"\x07" * 64


class FakeAPI:
    """A tiny Pacifica: one account, one symbol, an in-memory position and order list."""

    def __init__(self, attach_stop=True):
        self.positions = []
        self.orders = []
        self.posts = []
        self.attach_stop = attach_stop

    def __call__(self, method, path, params=None, body=None):
        if method == "GET":
            if path == "/api/v1/info":
                return {"success": True, "data": INFO}
            if path == "/api/v1/info/prices":
                return {"success": True, "data": PRICES}
            if path == "/api/v1/account":
                return {"success": True, "data": {"account_equity": "1000", "balance": "1000",
                                                  "available_to_spend": "900"}}
            if path == "/api/v1/positions":
                return {"success": True, "data": list(self.positions)}
            if path == "/api/v1/orders":
                return {"success": True, "data": list(self.orders)}
            if path == "/api/v1/trades/history":
                return {"success": True, "data": []}
            raise AssertionError(f"unexpected GET {path}")
        self.posts.append({"path": path, "body": body})
        if path == "/api/v1/orders/create_market":
            if body.get("reduce_only"):
                self.positions = [p for p in self.positions if p["symbol"] != body["symbol"]]
            else:
                long = body["side"] == "bid"
                self.positions.append({"symbol": body["symbol"], "side": body["side"],
                                       "amount": body["amount"], "entry_price": "50000",
                                       "liquidation_price": "40000"})
                if self.attach_stop and body.get("stop_loss"):
                    self.orders.append({"symbol": body["symbol"], "order_type": "stop_loss_market",
                                        "reduce_only": True, "side": "ask" if long else "bid",
                                        "order_id": 900, "stop_price": body["stop_loss"]["stop_price"]})
            return {"order_id": 1}
        if path == "/api/v1/orders/stop/create":
            self.orders.append({"symbol": body["symbol"], "order_type": "stop_market",
                                "reduce_only": True, "side": body["side"], "order_id": 901,
                                "stop_price": body["stop_order"]["stop_price"]})
            return {"order_id": 901}
        if path == "/api/v1/orders/cancel_all":
            n = sum(1 for o in self.orders
                    if o["symbol"] == body["symbol"] and "stop" not in o["order_type"])
            self.orders = [o for o in self.orders
                           if not (o["symbol"] == body["symbol"] and "stop" not in o["order_type"])]
            return {"cancelled_count": n}
        if path == "/api/v1/orders/stop/cancel":
            self.orders = [o for o in self.orders if o.get("order_id") != body.get("order_id")]
            return {"success": True}
        raise AssertionError(f"unexpected POST {path}")


def make(monkeypatch, account=WALLET, key=KEY_TEXT, attach_stop=True):
    monkeypatch.setattr(pf, "Signer", FakeSigner)
    a = pf.Adapter({"kind": "pacifica"}, {"api_key": account, "secret": key})
    a._sleep = lambda s: None
    a._api = FakeAPI(attach_stop=attach_stop)
    return a


# ---------------------------------------------------------------- keys and the signing chokepoint

def test_the_main_wallet_key_is_refused(monkeypatch):
    monkeypatch.setattr(pf, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="main wallet"):
        pf.Adapter({"kind": "pacifica"}, {"api_key": AGENT, "secret": KEY_TEXT})   # account == agent


def test_a_missing_agent_key_is_refused(monkeypatch):
    monkeypatch.setattr(pf, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="API Agent Key"):
        pf.Adapter({"kind": "pacifica"}, {"api_key": WALLET, "secret": ""})


def test_signing_refuses_a_withdraw_or_transfer(monkeypatch):
    a = make(monkeypatch)
    for op, path in (("withdraw", "/api/v1/account/withdraw"),
                     ("transfer_funds", "/api/v1/account/subaccount/transfer"),
                     ("create_api_key", "/api/v1/account/api_keys/create")):
        with pytest.raises(AdapterError, match="only ever signs orders and cancels"):
            a._signed_post(op, path, {"amount": "1"}, "x")
    assert a._api.posts == []        # nothing ever reached the network


def test_a_signed_order_body_is_flat_and_carries_the_agent(monkeypatch):
    a = make(monkeypatch)
    a._signed_post("cancel_all_orders", "/api/v1/orders/cancel_all",
                   {"all_symbols": False, "exclude_reduce_only": False, "symbol": "BTC"}, "cancel")
    body = a._api.posts[-1]["body"]
    assert body["account"] == WALLET and body["agent_wallet"] == AGENT
    assert set(body) >= {"signature", "timestamp", "expiry_window", "symbol", "all_symbols"}
    assert "data" not in body        # the operation fields are flattened, not nested


def test_the_signed_message_is_sorted_compact_json(monkeypatch):
    make(monkeypatch)
    msg = {"timestamp": 1, "expiry_window": 2, "type": "create_market_order",
           "data": {"side": "bid", "amount": "1", "symbol": "BTC"}}
    raw = pf._canonical(msg).decode()
    assert raw == ('{"data":{"amount":"1","side":"bid","symbol":"BTC"},'
                   '"expiry_window":2,"timestamp":1,"type":"create_market_order"}')
    assert json.loads(raw) == msg    # same content, only reordered


# ---------------------------------------------------------------- sizing and symbols

def test_round_qty_floors_to_a_lot_and_honours_the_minimum(monkeypatch):
    a = make(monkeypatch)
    assert a.round_qty("BTCUSDT", 0.0123) == 0.012        # lot 0.001
    assert a.round_qty("BTCUSDT", 0.0001) == 0.0          # below one lot
    # min_order_size is 10 USD at 50000 -> 0.0002 BTC; 0.001 lot clears it, a sub-lot does not


def test_market_describes_the_symbol(monkeypatch):
    a = make(monkeypatch)
    m = a.market("BTCUSDT")
    assert m["base"] == "BTC" and m["kind"] == "perp" and m["tick"] == 1.0 and m["lot"] == 0.001
    assert m["min_notional"] == 10.0 and m["max_leverage"] == 50.0


def test_price_reads_the_shared_mark(monkeypatch):
    a = make(monkeypatch)
    assert a.price("BTCUSDT") == 50000.0


# ---------------------------------------------------------------- orders

def test_open_sends_a_market_order_with_an_attached_stop(monkeypatch):
    a = make(monkeypatch, attach_stop=True)
    res = a.open("BTCUSDT", "long", 0.01, stop=48000, target=52000, leverage=5,
                 margin_mode="isolated", max_slippage_pct=0.3)
    entry = next(p for p in a._api.posts if p["path"].endswith("create_market"))["body"]
    assert entry["side"] == "bid" and entry["amount"] == "0.01" and entry["reduce_only"] is False
    assert entry["stop_loss"]["stop_price"] == "48000" and entry["take_profit"]["stop_price"] == "52000"
    assert res["qty"] == 0.01 and res["price"] == 50000.0
    # the stop came with the entry, so no separate stop order was needed
    assert not any(p["path"].endswith("stop/create") for p in a._api.posts)


def test_open_places_a_standalone_stop_when_the_entry_did_not_carry_one(monkeypatch):
    a = make(monkeypatch, attach_stop=False)
    a.open("BTCUSDT", "long", 0.01, stop=48000, target=None, leverage=5,
           margin_mode="isolated", max_slippage_pct=0.3)
    assert any(p["path"].endswith("stop/create") for p in a._api.posts)
    assert a._has_stop("BTCUSDT", long=True)


def test_open_closes_the_position_if_no_stop_can_be_placed(monkeypatch):
    a = make(monkeypatch, attach_stop=False)
    # make stop/create a no-op so the stop never appears
    real = a._api

    def no_stop(method, path, params=None, body=None):
        if path.endswith("stop/create"):
            real.posts.append({"path": path, "body": body})
            return {"order_id": 0}          # accepted but nothing rests
        return real(method, path, params, body)
    a._api = no_stop
    with pytest.raises(ProtectionError, match="position was closed"):
        a.open("BTCUSDT", "long", 0.01, stop=48000, target=None, leverage=5,
               margin_mode="isolated", max_slippage_pct=0.3)
    assert real.positions == []             # the unprotected position was closed


def test_an_order_taken_with_no_position_showing_is_unknown_never_a_nofill(monkeypatch):
    """An acknowledged order with no position in the account view (yet) is not the venue
    saying nothing filled: a NoFill here was retried with a new order. Unknown, never retried."""
    a = make(monkeypatch)

    def no_fill(method, path, params=None, body=None):
        if path.endswith("create_market"):
            return {"order_id": 1}          # order acknowledged but no position results
        return FakeAPI()(method, path, params, body)
    a._api = no_fill
    with pytest.raises(UnknownOrderError) as e:
        a.open("BTCUSDT", "long", 0.01, stop=48000, target=None, leverage=5,
               margin_mode="isolated", max_slippage_pct=0.3)
    assert not isinstance(e.value, NoFillError) and e.value.order_id


def test_open_refuses_to_add_to_an_existing_position(monkeypatch):
    a = make(monkeypatch)
    a._api.positions.append({"symbol": "BTC", "side": "bid", "amount": "0.01",
                             "entry_price": "50000", "liquidation_price": "40000"})
    with pytest.raises(AdapterError, match="already a Pacifica position"):
        a.open("BTCUSDT", "long", 0.01, stop=48000, target=None, leverage=5,
               margin_mode="isolated")


def test_close_sends_a_reduce_only_opposite_order_and_cleans_up(monkeypatch):
    a = make(monkeypatch)
    a._api.positions.append({"symbol": "BTC", "side": "bid", "amount": "0.01",
                             "entry_price": "50000", "liquidation_price": "40000"})
    a._api.orders.append({"symbol": "BTC", "order_type": "stop_market", "reduce_only": True,
                          "side": "ask", "order_id": 901, "stop_price": "48000"})
    out = a.close("BTCUSDT")
    closing = next(p for p in a._api.posts if p["path"].endswith("create_market"))["body"]
    assert closing["side"] == "ask" and closing["reduce_only"] is True and closing["amount"] == "0.01"
    assert a._api.positions == [] and a._api.orders == []    # stop cancelled on cleanup
    assert out["qty"] == 0.01


def test_registered_in_build_and_native_exchanges():
    from dashboard.adapters import NATIVE_EXCHANGES

    class _S(FakeSigner):
        pass
    import dashboard.adapters.pacifica as mod
    old = mod.Signer
    mod.Signer = FakeSigner
    try:
        a = build({"kind": "pacifica"}, {"api_key": WALLET, "secret": KEY_TEXT})
        assert isinstance(a, mod.Adapter)
    finally:
        mod.Signer = old
    assert any(e["id"] == "pacifica" and e["kind"] == "pacifica" for e in NATIVE_EXCHANGES)
