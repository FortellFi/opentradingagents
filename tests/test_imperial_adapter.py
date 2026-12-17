"""Offline tests for the Imperial adapter: symbol mapping, sizing, the delegate connect/sign
flow, order building, the stop direction, and the safety guarantees (owner key refused, no
deposit/withdraw/delegate endpoint is ever called). No network, no real keys.

The ed25519 signer is replaced with a fake so no signing library is installed and no real key is
needed; the connect MESSAGE it is asked to sign is still checked byte for byte.
"""
import time

import pytest

from dashboard.adapters import imperial
from dashboard.adapters import AdapterError, NoFillError, ProtectionError

# Two distinct Solana-looking addresses (32 bytes of base58).
WALLET = imperial.b58encode(bytes([1]) * 32)        # the owner's main wallet
DELEGATE_RAW = bytes([9]) * 32
DELEGATE = imperial.b58encode(DELEGATE_RAW)          # the registered delegate's pubkey
KEY64 = "[" + ",".join(["0"] * 64) + "]"             # a 64-number secret key (content ignored by the fake)

MARKET = {"symbol": "BTC", "markPrice": 50000.0, "indexPrice": 50000.0, "lastTradePrice": 50000.0,
          "priceDecimals": 2, "sizeDecimals": 4, "minBaseAmount": 0.002, "minQuoteAmount": 10.0,
          "maxLeverage": 50.0}
POSITION = {"asset": "BTC", "side": "long", "status": "open", "profileIndex": 0,
            "sizeTokenAmount": "0.01", "entryPrice": "50000", "liquidationPrice": "45000",
            "pnlUsd": "1.0", "collateralUsd": "5.0"}


class FakeSigner:
    """Records what it is asked to sign; its public key is the delegate pubkey."""
    signed = []

    def __init__(self, seed, public=None):
        self.public = DELEGATE_RAW

    def sign(self, message):
        FakeSigner.signed.append(message)
        return b"\x07" * 64


class Rec:
    """A stand-in for ``_request`` that records every call and fakes the venue's replies."""

    def __init__(self):
        self.calls = []
        self.open_pos = False
        self.fail_stop = False

    def __call__(self, method, path, params=None, body=None, auth=True):
        self.calls.append({"method": method, "path": path, "params": params, "body": body})
        if path == "/mobile/connect":
            return {"code": "CODE"}
        if path == "/mobile/exchange":
            return {"jwt": "JWT", "expiresAt": time.time() + 300}
        if path == "/armada/markets":
            return [MARKET]
        if path == "/mobile/balances":
            return {"profiles": [{"profileIndex": 0, "usdc": 100_000000}]}
        if path == "/positions":
            return {"dataList": [POSITION] if self.open_pos else []}
        if path == "/orders":
            return {"dataList": []}
        if path == "/mobile/orders":
            action, otype = body.get("action"), body.get("orderType")
            if self.fail_stop and action == imperial.ACTION_DECREASE and otype == imperial.ORDER_STOP_LIMIT:
                raise AdapterError("venue refused the stop")
            if action == imperial.ACTION_INCREASE:
                self.open_pos = True
            if action == imperial.ACTION_DECREASE and otype == imperial.ORDER_MARKET:
                self.open_pos = False
            return {"success": True, "orderPda": "ORDERPDA", "positionPda": "POSPDA", "signature": "SIG"}
        if path == "/mobile/orders/cancel":
            return {"success": True}
        return {}


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(imperial.time, "sleep", lambda *_: None)
    FakeSigner.signed = []


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setattr(imperial, "Signer", FakeSigner)
    a = imperial.Adapter({"kind": "imperial", "profile": 0}, {"api_key": WALLET, "secret": KEY64})
    rec = Rec()
    monkeypatch.setattr(a, "_request", rec)
    return a, rec


# ----------------------------------------------------------------- symbols and sizing

def test_symbol_strips_only_the_quote_currency():
    assert imperial.imperial_symbol("BTCUSDT") == "BTC"
    assert imperial.imperial_symbol("ethusdc") == "ETH"
    assert imperial.imperial_symbol("XAU") == "XAU"
    assert imperial.imperial_symbol("AAPL") == "AAPL"
    assert imperial.imperial_symbol("1000PEPE") == "1000PEPE"
    assert imperial.imperial_symbol("USDT") == "USDT"           # never strip to nothing


def test_round_qty_rounds_down_to_the_size_step(adapter):
    a, _ = adapter
    assert a.round_qty("BTCUSDT", 0.012345) == pytest.approx(0.0123)   # 4 decimals


def test_round_qty_is_zero_below_the_minimums(adapter):
    a, _ = adapter
    assert a.round_qty("BTCUSDT", 0.001) == 0.0        # under minBaseAmount 0.002
    # 0.0002 BTC at 50k = $10 exactly meets minQuoteAmount, but it is under minBaseAmount too
    assert a.round_qty("BTCUSDT", 0.0001) == 0.0


# ----------------------------------------------------------------- keys and safety

def test_owner_key_is_refused_because_it_can_withdraw(monkeypatch):
    monkeypatch.setattr(imperial, "Signer", FakeSigner)
    # the owner wallet IS the delegate pubkey -> refused
    with pytest.raises(AdapterError, match="withdraw"):
        imperial.Adapter({}, {"api_key": DELEGATE, "secret": KEY64})


def test_missing_trading_key_is_refused(monkeypatch):
    monkeypatch.setattr(imperial, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="trading key"):
        imperial.Adapter({}, {"api_key": WALLET})


def test_profile_must_be_in_range(monkeypatch):
    monkeypatch.setattr(imperial, "Signer", FakeSigner)
    with pytest.raises(AdapterError, match="profile"):
        imperial.Adapter({"profile": 9}, {"api_key": WALLET, "secret": KEY64})


def test_the_key_never_leaves_the_signer(adapter):
    a, _ = adapter
    assert a.secret == {"api_key": WALLET}             # only the public wallet is kept
    assert KEY64 not in str(a.__dict__)


# ----------------------------------------------------------------- the delegate connect flow

def test_connect_signs_the_documented_delegate_message(adapter):
    a, rec = adapter
    token = a._token()
    assert token == "JWT"
    assert len(FakeSigner.signed) == 1
    msg = FakeSigner.signed[0].decode()
    assert msg.startswith(f"imperial:delegate-connect:{WALLET}:{DELEGATE}:")
    nonce = msg.rsplit(":", 1)[1]
    assert nonce.isdigit() and len(nonce) <= 13
    connect = next(c for c in rec.calls if c["path"] == "/mobile/connect")
    assert connect["body"]["delegate"] == DELEGATE and connect["body"]["wallet"] == WALLET
    assert connect["body"]["message"] == msg


def test_jwt_is_cached_until_it_nears_expiry(adapter):
    a, rec = adapter
    a._token()
    a._token()
    assert sum(1 for c in rec.calls if c["path"] == "/mobile/exchange") == 1


# ----------------------------------------------------------------- orders

def test_open_builds_a_market_increase_and_places_the_stop(adapter):
    a, rec = adapter
    out = a.open("BTCUSDT", "long", 0.01, 45000.0, 55000.0, 5, "isolated", max_slippage_pct=0.2)
    orders = [c["body"] for c in rec.calls if c["path"] == "/mobile/orders"]
    entry = orders[0]
    assert entry["action"] == imperial.ACTION_INCREASE and entry["orderType"] == imperial.ORDER_MARKET
    assert entry["side"] == imperial.SIDE_LONG
    assert entry["sizeUsd"] == 500_000000           # 0.01 * 50000 * 1e6
    assert entry["collateralAmount"] == 100_000000  # full margin at 5x
    assert entry["marketPrice"] == 50000_000000     # micro-USD
    assert entry["slippageBps"] == 20
    assert entry["underwriter"] == imperial.ARMADA and entry["wallet"] == WALLET
    stop = orders[1]
    assert stop["action"] == imperial.ACTION_DECREASE and stop["orderType"] == imperial.ORDER_STOP_LIMIT
    assert stop["closeBps"] == imperial.FULL_CLOSE_BPS
    assert stop["triggerCondition"] == imperial.TRIGGER_BELOW   # long stop triggers as price falls
    assert stop["triggerPrice"] == 45000 * 1_000_000_000        # oracle 1e9 scale
    assert out["qty"] == pytest.approx(0.01) and out["stop_order_id"]


def test_short_stop_and_long_take_profit_trigger_upward(adapter):
    a, _ = adapter
    assert a._place_stop("BTCUSDT", long=False, trigger=55000.0, qty=0.01)["success"]
    # direction is asserted on the body the recorder captured
    calls = a._request.calls
    short_stop = calls[-1]["body"]
    assert short_stop["triggerCondition"] == imperial.TRIGGER_ABOVE      # short stop: price rises
    a._place_stop("BTCUSDT", long=True, trigger=55000.0, qty=0.01, take_profit=True)
    tp = a._request.calls[-1]["body"]
    assert tp["triggerCondition"] == imperial.TRIGGER_ABOVE              # long take-profit: price rises


def test_a_failed_stop_closes_the_position_and_raises_protection(adapter):
    a, rec = adapter
    rec.fail_stop = True
    with pytest.raises(ProtectionError, match="could not place the stop"):
        a.open("BTCUSDT", "long", 0.01, 45000.0, None, 5, "isolated")
    closes = [c["body"] for c in rec.calls if c["path"] == "/mobile/orders"
              and c["body"].get("action") == imperial.ACTION_DECREASE
              and c["body"].get("orderType") == imperial.ORDER_MARKET]
    assert closes and closes[0]["closeBps"] == imperial.FULL_CLOSE_BPS


def test_close_sends_a_full_market_decrease(adapter):
    a, rec = adapter
    rec.open_pos = True
    out = a.close("BTCUSDT")
    body = next(c["body"] for c in rec.calls if c["path"] == "/mobile/orders")
    assert body["action"] == imperial.ACTION_DECREASE and body["orderType"] == imperial.ORDER_MARKET
    assert body["closeBps"] == imperial.FULL_CLOSE_BPS
    assert out["qty"] == pytest.approx(0.01)


def test_position_is_parsed_from_the_lifecycle(adapter):
    a, rec = adapter
    rec.open_pos = True
    pos = a.position("BTCUSDT")
    assert pos["side"] == "long" and pos["qty"] == pytest.approx(0.01)
    assert pos["entry"] == pytest.approx(50000) and pos["liquidation"] == pytest.approx(45000)


def test_no_position_returns_none(adapter):
    a, rec = adapter
    rec.open_pos = False
    assert a.position("BTCUSDT") is None


# ----------------------------------------------------------------- the money-safety guarantee

def test_imperial_connection_defaults_its_prices_to_phoenix():
    # Imperial has no public candles; its markets ARE Phoenix markets, so a strategy trading on
    # Imperial is judged on Phoenix prices.
    from dashboard import dashboard
    assert dashboard.VENUE_SOURCE["imperial"] == "phoenix"
    assert dashboard.conn_source({"kind": "imperial"}) == "phoenix"


def test_the_adapter_never_touches_a_deposit_withdraw_or_delegate_endpoint(adapter):
    a, rec = adapter
    a.check()
    a.open("BTCUSDT", "long", 0.01, 45000.0, 55000.0, 5, "isolated")
    rec.open_pos = True
    a.close("BTCUSDT")
    forbidden = ("deposit", "withdraw", "signer-delegate", "cosign")
    touched = [c["path"] for c in rec.calls if any(w in c["path"] for w in forbidden)]
    assert touched == [], f"adapter must never call a fund-moving endpoint, but it called {touched}"


# ----------------------------------------------------------------- a close never drops the stop

class RestingStop(Rec):
    """A position with a stop resting at Imperial; the market close "fill"s, is "refuse"d, or
    is taken with "none" of it filled."""

    def __init__(self, outcome):
        super().__init__()
        self.outcome, self.open_pos, self.log = outcome, True, []

    def __call__(self, method, path, params=None, body=None, auth=True):
        if path == "/orders":
            return {"dataList": [] if "cancel" in self.log else
                    [{"orderPda": "STOPPDA", "asset": "BTC", "profileIndex": 0}]}
        if path == "/mobile/orders/cancel":
            self.log.append("cancel")
        if (path == "/mobile/orders" and body.get("action") == imperial.ACTION_DECREASE
                and body.get("orderType") == imperial.ORDER_MARKET):
            self.log.append("close")
            if self.outcome == "refuse":
                raise AdapterError("Imperial refused the close (503)")
            if self.outcome == "none":
                return {"success": True, "positionPda": "POSPDA"}
        return super().__call__(method, path, params, body, auth)


@pytest.mark.parametrize("outcome", ["refuse", "none"])
def test_a_close_that_does_not_flatten_keeps_the_stop(adapter, monkeypatch, outcome):
    """Imperial's close cancelled the stop without checking the close had filled."""
    a, _ = adapter
    rec = RestingStop(outcome)
    monkeypatch.setattr(a, "_request", rec)
    with pytest.raises(AdapterError):
        a.close("BTCUSDT")
    assert rec.log == ["close"], "the stop was cancelled although the position is still open"


def test_a_close_cancels_the_stop_only_once_flat(adapter, monkeypatch):
    a, _ = adapter
    rec = RestingStop("fill")
    monkeypatch.setattr(a, "_request", rec)
    out = a.close("BTCUSDT")
    assert rec.log == ["close", "cancel"] and out["qty"] == pytest.approx(0.01)
