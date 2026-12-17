"""Offline tests for the Bullet adapter: symbol mapping, sizing, owner-key refusal, and -- by
pinning the clock and the signer -- that open / close / cleanup submit EXACTLY the bytes an
independent rebuild with ``bullet_tx`` produces. Also that every transaction the adapter ever
signs is a place-orders or cancel call, never anything that could move funds. No network, no keys.
"""
import base64
from decimal import Decimal

import pytest

from dashboard.adapters import AdapterError, NoFillError, bullet, bullet_tx as btx

WALLET = bullet.b58encode(bytes([1]) * 32)
DELEGATE_RAW = bytes([9]) * 32
DELEGATE = bullet.b58encode(DELEGATE_RAW)
KEY64 = "[" + ",".join(["0"] * 64) + "]"
CHAIN = bytes([0x11] * 32)
FIXED_TIME = 1_700_000_000.0
NONCE = int(FIXED_TIME * 1000)
SIG = b"\x07" * 64

def _mkt(market_id, sym, base):
    return {"marketId": market_id, "symbol": sym, "baseAsset": base, "status": "TRADING",
            "maxLeverage": 50,
            "filters": [{"filterType": "PRICE_FILTER", "tickSize": "1"},
                        {"filterType": "LOT_SIZE", "stepSize": "0.0001", "minQty": "0.0001"}]}


EXCHANGE_INFO = {
    "chainHash": "0x" + "11" * 32,
    "symbols": [_mkt(1, "BTC-USD", "BTC"), _mkt(2, "ETH-USD", "ETH")],
}


class FakeSigner:
    def __init__(self, seed, public=None):
        self.public = DELEGATE_RAW

    def sign(self, message):
        return SIG


class Net:
    """Captures every HTTP call and fakes the venue's replies."""

    def __init__(self):
        self.gets = []
        self.posts = []
        self.open_pos = False
        self.orders = None   # None = default (one BTC-USD stop with an id); else {symbol: [orders]}
        self.close_fills = True   # a reduce-only IOC close fills; False = it fills nothing
        self.refuse_close = False  # the venue errors on the close

    def get(self, path, params=None):
        self.gets.append((path, params))
        if path == "/fapi/v1/exchangeInfo":
            return EXCHANGE_INFO
        if path == "/fapi/v1/ticker/price":
            return {"symbol": (params or {}).get("symbol"), "price": "50000"}
        if path == "/fapi/v3/account":
            return {"totalMarginBalance": "1000", "availableBalance": "900"}
        if path == "/fapi/v2/positionRisk":
            sym = (params or {}).get("symbol", "BTC-USD")
            return [{"symbol": sym, "positionAmt": "0.01", "entryPrice": "50000",
                     "liquidationPrice": "45000", "unRealizedProfit": "1"}] if self.open_pos else []
        if path == "/fapi/v1/openOrders":
            sym = (params or {}).get("symbol")
            if self.orders is not None:
                return self.orders.get(sym, [])
            return [{"symbol": sym, "orderId": 999, "type": "STOP_MARKET", "reduceOnly": True}]
        return {}

    def post(self, path, body):
        if path == "/tx/submit" and self.open_pos and _is_ioc_close(body):
            if self.refuse_close:
                raise AdapterError("Bullet refused the close (503)")
            self.open_pos = not self.close_fills
        self.posts.append((path, body))
        if path.endswith("positionRisk") or path == "/fapi/v1/exchangeInfo":
            pass
        return {"status": "success", "id": "TXHASH"}


def _is_ioc_close(body):
    """Whether a submitted transaction is a reduce-only immediate-or-cancel order (a close)."""
    wire = base64.b64decode(body["body"])
    off = 1 + 64 + 32
    if wire[off:off + 3] != bytes([btx.RUNTIME_EXCHANGE, btx.CALL_USER, btx.USER_PLACE_ORDERS]):
        return False
    o = off + 9   # price(16) size(16) side(1) order_type(1) reduce_only(1)
    return wire[o + 33] == btx.OT_IOC and wire[o + 34] == 1


def _is_cancel(post):
    return base64.b64decode(post[1]["body"])[1 + 64 + 32 + 2] == btx.USER_CANCEL_ORDERS


@pytest.fixture(autouse=True)
def _pin(monkeypatch):
    monkeypatch.setattr(bullet, "Signer", FakeSigner)
    monkeypatch.setattr(bullet.time, "time", lambda: FIXED_TIME)
    monkeypatch.setattr(bullet.time, "sleep", lambda *_: None)


@pytest.fixture
def adapter(monkeypatch):
    a = bullet.Adapter({"kind": "bullet"}, {"api_key": WALLET, "secret": KEY64})
    net = Net()
    monkeypatch.setattr(a, "_get", net.get)
    monkeypatch.setattr(a, "_post", net.post)
    return a, net


# ---------------------------------------------------------------- symbols / sizing / keys

def test_symbol_maps_to_dash_usd():
    assert bullet.bullet_symbol("BTCUSDT") == "BTC-USD"
    assert bullet.bullet_symbol("sol") == "SOL-USD"
    assert bullet.bullet_symbol("ETH-USD") == "ETH-USD"


def test_round_qty_uses_lot_step_and_min(adapter):
    a, _ = adapter
    assert a.round_qty("BTCUSDT", 0.012345) == pytest.approx(0.0123)
    assert a.round_qty("BTCUSDT", 0.00005) == 0.0          # below minQty


def test_owner_key_is_refused(monkeypatch):
    monkeypatch.setattr(bullet, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="withdraw"):
        bullet.Adapter({}, {"api_key": DELEGATE, "secret": KEY64})   # delegate == owner


def test_missing_key_is_refused(monkeypatch):
    monkeypatch.setattr(bullet, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="trading key"):
        bullet.Adapter({}, {"api_key": WALLET})


def test_key_never_leaves_the_signer(adapter):
    a, _ = adapter
    assert a.secret == {"api_key": WALLET}


# ---------------------------------------------------------------- open: exact signed bytes

def _owner_bytes():
    return bullet.b58decode(WALLET)


def test_open_submits_exactly_the_rebuilt_place_orders_bytes(adapter):
    a, net = adapter
    net.open_pos = True   # position shows up right after submit
    out = a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated", max_slippage_pct=0.2)
    # rebuild the expected payload independently, mirroring the adapter's tick rounding (tick=1,
    # so every price rounds down to an integer Decimal)
    limit = Decimal("50100")                                    # round_down(50000 * 1.002)
    sl = btx.tpsl_leg(order_price=Decimal("42750"),             # round_down(45000 * 0.95)
                      trigger_price=Decimal("45000"), order_type=btx.OT_IOC,
                      price_condition=btx.TPC_MARK)
    order = btx.new_order(limit, Decimal("0.01"), btx.SIDE_BID, btx.OT_IOC, reduce_only=False,
                          tpsl=btx.pending_tpsl(tp=None, sl=sl, dynamic_size=True))
    payload = btx.place_orders_payload(CHAIN, market_id=1, orders=[order], replace=False,
                                       sub_account_index=None, window_nonce=NONCE,
                                       max_fee=bullet.DEFAULT_MAX_FEE,
                                       address_override=_owner_bytes())
    expected = btx.wire_from_payload(payload, DELEGATE_RAW, SIG)
    submitted = base64.b64decode(net.posts[0][1]["body"])
    assert net.posts[0][0] == "/tx/submit"
    assert submitted == expected
    assert out["qty"] == pytest.approx(0.01)


def test_open_without_stop_closes_and_raises(adapter, monkeypatch):
    a, net = adapter
    net.open_pos = True
    # force the stop leg to be absent by patching the leg builder to None
    monkeypatch.setattr(bullet, "_stop_leg", lambda *a, **k: None)
    from dashboard.adapters import ProtectionError
    with pytest.raises(ProtectionError):
        a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    # a reduce-only close was submitted
    assert len(net.posts) >= 2


def test_close_submits_a_reduce_only_opposite_order(adapter):
    a, net = adapter
    net.open_pos = True
    a.close("BTCUSDT")
    submitted = base64.b64decode(net.posts[0][1]["body"])
    # decode: 0x00 + sig(64) + pubkey(32) + 07 00 14 <market u16> <vec len u32> then order
    off = 1 + 64 + 32
    assert submitted[off:off + 3] == bytes([btx.RUNTIME_EXCHANGE, btx.CALL_USER, btx.USER_PLACE_ORDERS])
    # order fields begin after action(1) + market_id(2) + vec_len(4) = off+9
    o = off + 9
    # price(16) size(16) side(1) order_type(1) reduce_only(1)
    side = submitted[o + 32]
    reduce_only = submitted[o + 34]
    assert side == btx.SIDE_ASK and reduce_only == 1     # closing a long sells, reduce-only


@pytest.mark.parametrize("what", ["refused", "unfilled"])
def test_a_close_that_does_not_flatten_keeps_the_stop(adapter, what):
    """Bullet's close is IOC and can fill nothing; it cancelled the stop without checking."""
    a, net = adapter
    net.open_pos = True
    net.refuse_close = what == "refused"
    net.close_fills = False
    with pytest.raises(AdapterError):
        a.close("BTCUSDT")
    assert not any(_is_cancel(p) for p in net.posts), "the stop was cancelled although the position is open"
    assert net.open_pos


def test_a_close_cancels_the_stop_only_once_flat(adapter):
    a, net = adapter
    net.open_pos = True
    a.close("BTCUSDT")
    assert [_is_cancel(p) for p in net.posts] == [False, True]   # the close, then the cancel
    assert not net.open_pos


# ---------------------------------------------------------------- cleanup is market-scoped

def test_cleanup_cancels_only_this_markets_orders(adapter):
    a, net = adapter
    # a stop rests on BTC-USD (market 1) and another on ETH-USD (market 2)
    net.orders = {
        "BTC-USD": [{"symbol": "BTC-USD", "orderId": 111, "type": "STOP_MARKET", "reduceOnly": True}],
        "ETH-USD": [{"symbol": "ETH-USD", "orderId": 222, "type": "STOP_MARKET", "reduceOnly": True}],
    }
    n = a.cleanup("BTCUSDT")
    assert n == 1
    # exactly one transaction, a per-market CancelOrders for BTC-USD only
    assert len(net.posts) == 1 and net.posts[0][0] == "/tx/submit"
    wire = base64.b64decode(net.posts[0][1]["body"])
    payload = btx.cancel_orders_payload(
        CHAIN, market_id=1, cancels=[btx.cancel_order_arg(order_id=111)],
        sub_account_index=None, window_nonce=NONCE, max_fee=bullet.DEFAULT_MAX_FEE,
        address_override=_owner_bytes())
    assert wire == btx.wire_from_payload(payload, DELEGATE_RAW, SIG)
    # it is a CancelOrders (22) call, and B's order id never appears in the signed bytes
    assert wire[1 + 64 + 32 + 2] == btx.USER_CANCEL_ORDERS
    assert (111).to_bytes(8, "little") in wire
    assert (222).to_bytes(8, "little") not in wire
    # the ETH market was never queried or cancelled
    assert all(p[1].get("symbol") != "ETH-USD" for p in net.gets if p[0] == "/fapi/v1/openOrders")


def test_cleanup_with_no_orders_submits_nothing(adapter):
    a, net = adapter
    net.orders = {"BTC-USD": []}
    assert a.cleanup("BTCUSDT") == 0
    assert net.posts == []


# ---------------------------------------------------------------- money-safety guarantee

def test_every_signed_transaction_is_only_place_or_cancel(adapter):
    a, net = adapter
    net.open_pos = True
    a.open("BTCUSDT", "long", 0.01, 45000.0, 55000.0, 5, "isolated")
    a.close("BTCUSDT")
    a.cleanup("BTCUSDT")
    # only per-market place and cancel; NEVER the account-wide cancel-all (it would wipe other
    # positions' stops)
    allowed = {btx.USER_PLACE_ORDERS, btx.USER_CANCEL_ORDERS}
    for path, body in net.posts:
        assert path == "/tx/submit"
        wire = base64.b64decode(body["body"])
        assert wire[0] == 0 and wire[1 + 64 + 32] == btx.RUNTIME_EXCHANGE
        assert wire[1 + 64 + 32 + 1] == btx.CALL_USER
        action = wire[1 + 64 + 32 + 2]
        assert action in allowed, f"signed a {action} call, which is not per-market place/cancel"
        assert action != btx.USER_CANCEL_ALL_ORDERS
    # and no fund-moving endpoint was ever read or posted
    forbidden = ("deposit", "withdraw", "delegate", "transfer")
    for path, _ in net.gets + net.posts:
        assert not any(w in path for w in forbidden)
