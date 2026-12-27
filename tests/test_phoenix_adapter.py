"""The Phoenix adapter, against a fake Phoenix API and a fake Solana RPC (no network, no key).

The fake keeps one trader account. Each transaction the adapter sends changes it the way
Phoenix would, so every test reads the account back just as the adapter does.
"""
import base64
import json
import urllib.error

import pytest

from dashboard import dashboard
from dashboard.adapters import NATIVE_EXCHANGES, AdapterError, NoFillError, ProtectionError, build
from dashboard.adapters import phoenix as px

SEED, PUB = bytes(range(32)), bytes(range(32, 64))
TRADER = px.b58encode(PUB)
WALLET = px.b58encode(b"\x01" * 32)
KEY_TEXT = px.b58encode(SEED + PUB)                     # what a wallet export looks like
PROGRAM = px.PHOENIX_PROGRAM
MARKET_ACCT = px.b58encode(b"\x03" * 32)
OTHER_MARKET = px.b58encode(b"\x04" * 32)
ASSET = 2
# Program addresses, worked out once with Solana's find_program_address and written down here,
# so these tests do not lean on the adapter's own derivation (tested on its own further down).
SPLINE = "HrLTqKuPcKwcwjgA4nkHKhDPhgDeuxZWc8Zukjyfjbe9"      # ["spline", market]
PARENT = "5odgPeixtpPBCiA1fDhnFuncxYT6YEBBiqW8NAvii1QN"      # ["trader", wallet, [0, 0]]
CHILD = "FiiHqJDQZkEL8DodXccNmCoz55ras9dAyzauhQQ7YUjE"       # ["trader", wallet, [0, 1]]
CHILD2 = "3bHSKxUKNnvZrT2SmqP5FNtsAmgAYY7QF7XWJ3ZRjU2E"      # ["trader", wallet, [0, 2]]
STRANGER = "AxZ4SzYwKYanGzT5bDUQHUtJmk2Ls4Y1mT5dBC3E2hkD"    # someone else's subaccount 1
STOPS = "FdD7wW6jHakv7iPvZrhFYP2Y9CPeT4CafeYPVNY6nrSA"       # ["stoploss", CHILD, asset 2]
CONDS = "FLDqzqwTcBU15bf4V48XZNfww9HKSM1RV8xEYEyqmE1d"       # ["conditional_orders", CHILD]
LOG, CONFIG = "GdxfTLSsdSY37G6fZoYtdGDSfgFnbT2EmRpuePZxWShS", "2zskx2iyCvb6Stg7RBZkt1f6MrF4dpYtMG3yMvKwqtUZ"
SYSTEM = "11111111111111111111111111111111"
PERP = px.b58encode(bytes([10]) * 32)
GTI = "HCrPXLByGqRh2szQi3gj7oRdRVBNi1gccAyn4CQCT3HK"           # ["global_trader_index", 0u16]
GTI1 = "4UswZSTcY6CGu6tTLFzjG95CZqm2hp39US22uViiW5ob"          # ["global_trader_index", 1u16]
ATB = "2U32rSzzrQS3eVmGHsnbw5kcqKF3wQXpHGd3hMq5YJok"           # ["active_trader_buffer", 0u16]


def orderbook_header(symbol=b"SOL", asset=ASSET, decimals=2):
    """The first 56 bytes of a Phoenix orderbook account (Rise SDK orderbook/header.rs)."""
    import hashlib
    return (hashlib.sha256(b"account:orderbook").digest()[:8] + bytes([0, decimals & 0xFF]) + bytes(22)
            + asset.to_bytes(4, "little") + bytes(4) + symbol.ljust(16, b"\0"))


def global_config(perp=PERP):
    import hashlib
    return hashlib.sha256(b"account:global_configuration").digest()[:8] + bytes(352) + px.b58decode(perp)
SOL = {"symbol": "SOL", "marketStatus": "active", "tickSize": 100, "baseLotsDecimals": 2,
       "takerFee": 0.00035, "leverageTiers": [{"maxLeverage": 25.0}], "metadata": {"assetClass": "crypto"},
       "assetId": ASSET, "marketPubkey": MARKET_ACCT, "splinePubkey": SPLINE}


class FakeSigner:
    signed = []

    def __init__(self, seed, public=None):
        self.public = public if public is not None else bytes(32)

    def sign(self, message):
        FakeSigner.signed.append(message)
        return b"\x07" * 64


CU_PRICE = {"programId": px.COMPUTE_BUDGET, "keys": [], "data": [3] + list((5000).to_bytes(8, "little"))}


# ------------------------------------------------ Phoenix instructions, laid out as the Rise SDK does

def u64(n):
    return n.to_bytes(8, "little")


def _a(key, signer=False, writable=False):
    return {"pubkey": key, "isSigner": signer, "isWritable": writable}


def _ix(name, keys, args=b""):
    head = [_a(PROGRAM), _a(LOG), _a(CONFIG, writable=True)]
    return {"programId": PROGRAM, "keys": head + keys, "data": list(px.discriminator(name) + args)}


ME = _a(TRADER, signer=True)
ARENAS = [_a(PERP, writable=True), _a(GTI, writable=True), _a(GTI1, writable=True), _a(ATB, writable=True)]


def register(sub=1):
    return _ix("register_trader", [_a(TRADER, True, True), _a(WALLET), _a(CHILD, writable=True), _a(SYSTEM)],
               (1).to_bytes(4, "little") + bytes(4) + bytes([0, sub]))


def sync():
    return _ix("sync_parent_to_child", [ME, _a(PARENT), _a(CHILD, writable=True), _a(GTI, writable=True)])


def realloc(acct=CHILD):
    return _ix("realloc_trader", [_a(TRADER, True, True), _a(WALLET), _a(acct, writable=True), _a(SYSTEM)])


def transfer(amount):
    return _ix("transfer_collateral", [ME, _a(PARENT, writable=True), _a(CHILD, writable=True)] + ARENAS, u64(amount))


def order(side, ticks, lots, reduce_only=False, acct=CHILD):
    packet = (bytes([2, side, 1]) + u64(ticks) + u64(lots) + b"\0" + u64(0) + u64(0) + b"\0" + b"\0"
              + bytes(16) + b"\0" + bytes([128 if reduce_only else 0, 0]))
    return _ix("place_market_order", [ME, _a(acct, writable=True)] + ARENAS
               + [_a(MARKET_ACCT, writable=True), _a(SPLINE, writable=True)], packet)


def sweeps():
    keys = [ME, _a(CHILD, writable=True), _a(PARENT, writable=True)] + ARENAS
    return [_ix("transfer_collateral_child_to_parent", keys), _ix("transfer_native_sol_from_child_to_parent", keys)]


def stop(trigger, execution, side, direction, kind=0):
    return _ix("place_stop_loss", [_a(TRADER, True, True), _a(CHILD, writable=True)] + ARENAS
               + [_a(MARKET_ACCT, writable=True), _a(SPLINE, writable=True), ME, _a(STOPS, writable=True), _a(SYSTEM)],
               u64(trigger) + u64(execution) + u64(0) + bytes([side, direction, kind]))


def trigger(direction, side, kind, at, execution):
    return b"\1" + bytes([direction, side, kind]) + u64(at) + u64(execution)


def conditional(greater, less, percent=100):
    return _ix("place_position_conditional_order",
               [_a(TRADER, True, True), _a(CHILD, writable=True)] + ARENAS
               + [_a(MARKET_ACCT, writable=True), _a(SPLINE, writable=True), ME, _a(CONDS, writable=True), _a(SYSTEM)],
               ASSET.to_bytes(4, "little") + (greater or b"\0") + (less or b"\0") + b"\0" + bytes([1, percent]))


def create_conditionals():
    return _ix("create_conditional_orders_account",
               [_a(TRADER, True, True), _a(WALLET), _a(CHILD), _a(CONDS, writable=True), _a(SYSTEM)], bytes([8]))


def cancel_stop(direction):
    return _ix("cancel_stop_loss", [_a(TRADER, writable=True), _a(CHILD), ME, _a(STOPS, writable=True), _a(SYSTEM)],
               bytes([direction]))


def cancel_conditional(index):
    return _ix("cancel_conditional_order", [_a(CHILD, writable=True), ME, _a(MARKET_ACCT, writable=True),
                                            _a(CONDS, writable=True)], bytes([index, 1, 0]))


def legs(long, sl, tp, style):
    """The stop (and target) Phoenix attaches, honestly: SL executes within 10% (Phoenix's
    default), TP as a limit at its trigger."""
    close = 1 if long else 0
    out = []
    t_sl = px.to_ticks(sl, SOL)
    ex_sl = t_sl - t_sl // 20 if long else t_sl + t_sl // 20
    sl_leg = (1 if long else 0, close, 0, t_sl, ex_sl)                # direction, side, kind, trigger, exec
    tp_leg = None
    if tp:
        t_tp = px.to_ticks(tp, SOL)
        tp_leg = (0 if long else 1, close, 1, t_tp, t_tp)
    if style == "legacy":
        out.append(stop(sl_leg[3], sl_leg[4], close, sl_leg[0]))
        if tp_leg:
            out.append(stop(tp_leg[3], tp_leg[4], close, tp_leg[0], kind=1))
    else:
        by_dir = {leg[0]: trigger(*leg) for leg in (sl_leg, tp_leg) if leg}
        out += [create_conditionals(), conditional(by_dir.get(0), by_dir.get(1))]
    return out


def built_by_phoenix(path, body, style):
    """What Phoenix's API returns for each builder (compute budget first, as it does)."""
    if path == "/v1/ix/place-isolated-market-order":
        side = 0 if body["side"] == "bid" else 1
        if body.get("isReduceOnly"):
            return [CU_PRICE, order(side, body["maxPriceInTicks"], body["numBaseLots"], reduce_only=True)] + sweeps()
        tpsl = body.get("tpSl") or {}
        return ([CU_PRICE, register(), sync(), realloc(), transfer(body["transferAmount"]),
                 order(side, body["maxPriceInTicks"], body["numBaseLots"])]
                + legs(side == 0, tpsl["stopLossTriggerPrice"], tpsl.get("takeProfitTriggerPrice"), style)
                + sweeps())
    if path == "/v1/ix/place-stop-loss-order":
        return [CU_PRICE] + legs(body["side"] == "bid", body["stopLossTriggerPrice"], None, "legacy")
    if path == "/v1/ix/cancel-stop-loss-order":
        return [CU_PRICE, cancel_stop(1 if body["executionDirection"] == "less_than" else 0)]
    if path == "/v1/ix/cancel-conditional-order":
        return [CU_PRICE, cancel_conditional(body["conditionalOrderIndex"])]
    raise AssertionError(path)


def _money(v):
    return {"value": int(round(v * 1e6)), "decimals": 6, "ui": f"{v:.6f}"}


def _cross(collateral=1000.0):
    return {"subaccountIndex": 0, "positions": [], "triggers": [],
            "margin": {"portfolioValue": _money(collateral), "withdrawableQuoteCollateral": _money(collateral),
                       "positions": {}}}


class Venue:
    """Phoenix and Solana as the adapter sees them."""

    def __init__(self):
        self.mark = 100.0
        self.subs = [_cross()]
        self.fills = []
        self.built = []          # (path, body) of every transaction Phoenix was asked to build
        self.sent = []           # raw transactions the RPC received
        self.pending = None
        self.entry_stop = True   # does the entry's attached stop make it onto the account
        self.stop_ok = True      # does a stop-loss placed on its own succeed
        self.close_ok = True
        self.refuse_entry = False
        self.lag = 0             # account reads that still show the old state after a fill
        self.extra_signer = None
        self.sol = 1_000_000_000
        self.tamper = None       # (instructions, path) -> what a compromised API would send instead
        self.style = "legacy"    # the entry's stop as place_stop_loss legs, or "conditional"
        self.chain = {CONFIG: global_config(), MARKET_ACCT: orderbook_header()}   # Phoenix accounts on Solana

    # -------------------------------------------------- Phoenix API
    def api(self, method, path, params=None, body=None):
        if path.startswith("/v1/view/exchange/market/"):
            assert path.endswith("/SOL"), path
            return dict(SOL)
        if path.endswith("/mark-price"):
            return {"markPrice": {"price": self.mark}}
        if path.startswith("/v1/trader/state/"):
            assert path.endswith(WALLET)
            if self.lag and self.sent:
                self.lag -= 1
                return {"snapshot": {"capabilities": {"state": "active"}, "subaccounts": self._before}}
            return {"snapshot": {"capabilities": {"state": "active"}, "subaccounts": json.loads(json.dumps(self.subs))}}
        if path.endswith("/trades-history"):
            return {"data": list(self.fills)}
        assert method == "POST" and path.startswith("/v1/ix/"), path
        self.built.append((path, body))
        self.pending = (path, body)
        ixs = built_by_phoenix(path, body, self.style)
        if self.extra_signer:
            for ix in ixs[1:]:
                ix["keys"].append(_a(self.extra_signer, signer=True))
        return self.tamper(ixs, path) if self.tamper else ixs

    # -------------------------------------------------- Solana RPC
    def rpc(self, method, params):
        if method == "getLatestBlockhash":
            return {"value": {"blockhash": px.b58encode(b"\x05" * 32), "lastValidBlockHeight": 100}}
        if method == "sendTransaction":
            self.sent.append(base64.b64decode(params[0]))
            self._before = json.loads(json.dumps(self.subs))
            self._apply(*self.pending)
            return "sig"
        if method == "getSignatureStatuses":
            return {"value": [{"confirmationStatus": "confirmed", "err": None}]}
        if method == "getBlockHeight":
            return 50
        if method == "getBalance":
            return {"value": self.sol}
        if method == "getAccountInfo":
            data = self.chain.get(params[0])
            cut = params[1]["dataSlice"]
            return {"value": None if data is None else {
                "owner": PROGRAM, "data": [base64.b64encode(data[cut["offset"]:cut["offset"] + cut["length"]]).decode(),
                                           "base64"]}}
        raise AssertionError(method)

    def _iso(self):
        return next((s for s in self.subs if s["subaccountIndex"] == 1), None)

    def _apply(self, path, body):
        if path == "/v1/ix/place-isolated-market-order" and not body.get("isReduceOnly"):
            if self.refuse_entry:
                raise px.Refused("Transaction simulation failed: custom program error: 0x1771")
            lots = body["numBaseLots"] * (1 if body["side"] == "bid" else -1)
            close_side = "ask" if lots > 0 else "bid"
            row = {"symbol": "SOL", "basePositionLots": str(lots), "entryPriceUsd": str(self.mark),
                   "stopLossTriggers": [], "takeProfitTriggers": []}
            if self.entry_stop:
                row["stopLossTriggers"] = [{"status": "active", "stopLossId": "7",
                                            "trigger": {"side": close_side, "kind": "ioc"}}]
                if (body.get("tpSl") or {}).get("takeProfitTriggerPrice"):
                    row["takeProfitTriggers"] = [{"status": "active", "takeProfitId": "8",
                                                  "trigger": {"side": close_side, "kind": "ioc"}}]
            self.subs.append({"subaccountIndex": 1, "positions": [row], "triggers": [],
                              "margin": {"portfolioValue": _money(20.0),
                                         "positions": {"SOL": {"liquidationPrice": {"value": 905000, "decimals": 4,
                                                                                     "ui": "90.5000"}}}}})
        elif path == "/v1/ix/place-isolated-market-order":
            if not self.close_ok:
                raise px.Refused("Transaction simulation failed: custom program error: 0x1772")
            iso = self._iso()
            row = iso["positions"].pop()          # its stop and target legs outlive it until cancelled
            iso["triggers"].append({"symbol": "SOL", "stopLossTriggers": row["stopLossTriggers"],
                                    "takeProfitTriggers": row["takeProfitTriggers"]})
            self.fills.append({"signature": px.b58encode(b"\x07" * 64), "marketSymbol": "SOL",
                               "timestamp": "2026-12-11T15:00:00Z", "baseLotsBefore": "0.5",
                               "baseLotsDelta": "-0.5", "price": "99.5", "fees": "0.02"})
        elif path == "/v1/ix/place-stop-loss-order":
            if not self.stop_ok:
                raise px.Refused("Transaction simulation failed: custom program error: 0x1773")
            row = self._iso()["positions"][0]
            row["stopLossTriggers"] = [{"status": "active", "stopLossId": "9", "trigger": {"side": "ask"}}]
        elif path == "/v1/ix/cancel-stop-loss-order":
            for sub in self.subs:
                if sub["subaccountIndex"] != body["traderSubaccountIndex"]:
                    continue
                for row in sub["positions"] + sub["triggers"]:
                    for f in ("stopLossTriggers", "takeProfitTriggers"):
                        row[f] = [t for t in row.get(f) or []
                                  if px._direction("sl" if f == "stopLossTriggers" else "tp",
                                                   t["trigger"]["side"]) != body["executionDirection"]]
        elif path == "/v1/ix/cancel-conditional-order":
            for sub in self.subs:
                for row in sub["positions"] + sub["triggers"]:
                    for f in ("conditionalStopLossTriggers", "conditionalTakeProfitTriggers"):
                        row[f] = [t for t in row.get(f) or []
                                  if int(t.get("conditionalStopLossId") or t.get("conditionalTakeProfitId"))
                                  != body["conditionalOrderIndex"]]
        else:
            raise AssertionError(path)


@pytest.fixture
def venue(monkeypatch):
    monkeypatch.setattr(px, "Signer", FakeSigner)
    FakeSigner.signed = []
    v = Venue()
    return v


@pytest.fixture
def ad(venue):
    a = px.Adapter({"kind": "phoenix"}, {"api_key": WALLET, "secret": KEY_TEXT})
    a._api, a._rpc, a._sleep = venue.api, venue.rpc, lambda s: None
    return a


def paths(venue):
    return [p for p, _ in venue.built]


# ---------------------------------------------------------------- symbols and units

def test_strategy_symbols_map_to_phoenix_markets(ad, venue):
    seen = []
    ad._api = lambda m, p, params=None, body=None: seen.append(p) or dict(SOL, symbol=p.rsplit("/", 1)[1])
    for s in ("SOLUSDT", "SOLUSDC", "kPEPE", "EURUSD", "AAPL"):
        ad._market(s)
    assert seen == ["/v1/view/exchange/market/" + m for m in ("SOL", "kPEPE", "EURUSD", "AAPL")]  # SOLUSDC is cached


def test_prices_and_sizes_convert_like_the_rise_sdk():
    assert px.to_ticks(56.74, SOL) == 5674                       # SOL ticks are 1 cent
    assert px.from_ticks(5674, SOL) == pytest.approx(56.74)
    assert px.to_ticks(100.205, SOL) == 10020 and px.to_ticks(100.205, SOL, up=True) == 10021
    pepe = {"tickSize": 100, "baseLotsDecimals": -2}             # a lot is 100 tokens here
    assert px.to_ticks(0.0123, pepe) == 12300
    assert px.to_lots(250, pepe) == 2 and px.from_lots(2, pepe) == 200
    assert px.to_lots(0.4999, SOL) == 49                         # always down: never more than asked


def test_round_qty_is_whole_lots_and_zero_under_one(ad):
    assert ad.round_qty("SOLUSDT", 0.567) == pytest.approx(0.56)
    assert ad.round_qty("SOLUSDT", 0.009) == 0.0


def test_market_describes_lots_ticks_and_leverage(ad):
    assert ad.market("SOL") == {"base": "SOL", "quote": "USDC", "kind": "perp", "tick": 0.01,
                                "lot": 0.01, "max_leverage": 25.0}


# ---------------------------------------------------------------- keys

def test_the_main_wallet_key_is_refused_because_it_can_withdraw(venue):
    with pytest.raises(AdapterError, match="main wallet"):
        px.Adapter({}, {"api_key": TRADER, "secret": KEY_TEXT})


def test_a_bad_key_is_rejected_without_quoting_it(venue):
    for junk in ("sk-NOT-A-KEY-0OIl", "[1, 2, 3]", px.b58encode(b"\x09" * 50)):
        with pytest.raises(AdapterError) as e:
            px.Adapter({}, {"api_key": WALLET, "secret": junk})
        assert junk not in str(e.value) and "trading key" in str(e.value)
        assert e.value.__cause__ is None and junk not in repr(e.value.__context__)


def test_the_wallet_address_must_be_a_solana_address(venue):
    with pytest.raises(AdapterError, match="not a Solana address"):
        px.Adapter({}, {"api_key": "0xabc", "secret": KEY_TEXT})


def test_the_key_is_kept_only_inside_the_signer(ad):
    assert KEY_TEXT not in repr(vars(ad)) and KEY_TEXT not in repr(ad.secret)
    assert ad.trader == TRADER


def test_an_rpc_address_holding_an_api_key_never_shows_in_an_error(venue, monkeypatch):
    a = px.Adapter({}, {"api_key": WALLET, "secret": KEY_TEXT,
                        "password": "https://rpc.example/?api-key=SECRET42"})

    def down(req, timeout=None):
        raise urllib.error.URLError(f"cannot reach {req.full_url}")
    monkeypatch.setattr("urllib.request.urlopen", down)
    with pytest.raises(AdapterError) as e:
        a._rpc("getBalance", [TRADER])
    assert "SECRET42" not in str(e.value) and "Solana RPC getBalance failed" in str(e.value)


def test_the_rpc_must_be_https(venue):
    with pytest.raises(AdapterError, match="https"):
        px.Adapter({}, {"api_key": WALLET, "secret": KEY_TEXT, "password": "http://rpc.example"})


# ---------------------------------------------------------------- account

def test_check_reads_equity_and_wants_sol_for_fees(ad, venue):
    venue.subs.append({"subaccountIndex": 1, "positions": [], "margin": {"portfolioValue": _money(25.5)}})
    r = ad.check()
    assert r["ok"] and r["balance"] == pytest.approx(1025.5) and r["currency"] == "USDC"
    assert WALLET not in r["account"] and px.short(WALLET) in r["account"]
    venue.sol = 1_000_000                                         # 0.001 SOL
    with pytest.raises(AdapterError, match="network fees"):
        ad.check()


def test_a_wallet_with_no_phoenix_account_says_so(ad):
    ad._api = lambda *a, **k: {"snapshot": {"capabilities": {"state": "uninitialized"}, "subaccounts": []}}
    with pytest.raises(AdapterError, match="no Phoenix trader account"):
        ad.balance("SOL")


def test_free_margin_is_what_the_cross_account_can_move(ad, venue):
    venue.subs[0]["margin"]["withdrawableQuoteCollateral"] = _money(640.0)
    assert ad.free_margin("SOL") == pytest.approx(640.0)


# ---------------------------------------------------------------- open

def test_open_long_sends_an_isolated_market_order_capped_at_the_slippage_with_its_stop(ad, venue):
    r = ad.open("SOLUSDT", "long", 0.5, stop=95.0, target=110.0, leverage=5, margin_mode="isolated",
                max_slippage_pct=0.2)
    assert paths(venue) == ["/v1/ix/place-isolated-market-order"]        # stop rode along: one transaction
    body = venue.built[0][1]
    assert body["side"] == "bid" and body["numBaseLots"] == 50 and body["symbol"] == "SOL"
    assert body["maxPriceInTicks"] == px.to_ticks(100.2, SOL)             # worst price a buy may pay
    assert body["tpSl"] == {"stopLossTriggerPrice": 95.0, "takeProfitTriggerPrice": 110.0}
    assert body["authority"] == WALLET and body["positionAuthority"] == TRADER and body["feePayer"] == TRADER
    assert 10.02 * 1e6 < body["transferAmount"] < 11.1 * 1e6      # notional / leverage, plus 10% and fees
    assert "targetLeverage" not in body                            # it would add a withdraw-type instruction
    assert r["price"] == 100.0 and r["qty"] == pytest.approx(0.5)
    assert r["stop_order_id"] == "7" and r["target_order_id"] == "8" and r["warnings"] == []
    assert r["order_id"] == px.b58encode(b"\x07" * 64)


def test_a_short_entry_may_sell_no_lower_than_the_slippage_allows(ad, venue):
    ad.open("SOL", "short", 0.5, stop=105.0, target=None, leverage=1, margin_mode="isolated",
            max_slippage_pct=0.5)
    body = venue.built[0][1]
    assert body["side"] == "ask" and body["maxPriceInTicks"] == px.to_ticks(99.5, SOL, up=True)
    assert "takeProfitTriggerPrice" not in body["tpSl"]


def test_the_transaction_is_signed_by_the_trading_key_alone(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    tx = venue.sent[0]
    assert tx[0] == 1 and tx[1:65] == b"\x07" * 64                       # one signature
    msg = tx[65:]
    assert msg[:2] == bytes([1, 0])            # one signer, the fee payer, and it is writable
    assert msg[4:36] == PUB                                               # fee payer first


def test_a_send_whose_reply_is_lost_is_still_followed_to_the_chain(ad, venue):
    rpc = venue.rpc

    def flaky(method, params):
        out = rpc(method, params)
        if method == "sendTransaction":
            raise AdapterError("Solana RPC sendTransaction failed: timed out")   # after it was sent
        return out
    ad._rpc = flaky
    r = ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert r["qty"] == pytest.approx(0.5)


def test_an_entry_whose_blockhash_expired_unsent_is_no_fill(ad, venue):
    rpc = venue.rpc

    def dropped(method, params):
        if method == "sendTransaction":
            return "sig"                      # accepted, then dropped: it never lands
        if method == "getSignatureStatuses":
            return {"value": [None]}
        if method == "getBlockHeight":
            return 101                        # past lastValidBlockHeight 100: it never can
        return rpc(method, params)
    ad._rpc = dropped
    with pytest.raises(NoFillError):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")


def test_nothing_filled_is_no_fill(ad, venue):
    venue.refuse_entry = True
    with pytest.raises(NoFillError, match="0x1771"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")


def test_a_slow_account_view_is_waited_for_not_called_no_fill(ad, venue):
    venue.lag = 3                                    # the fill lands, the API shows it 3 reads later
    r = ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert r["qty"] == pytest.approx(0.5)


def test_a_landed_entry_the_account_never_shows_is_unknown_never_a_nofill(ad, venue):
    """It executed on chain; an account view that has not caught up is not "nothing filled",
    which the engine would retry with a second order."""
    from dashboard.adapters import UnknownOrderError
    venue.lag = 10_000
    with pytest.raises(UnknownOrderError) as e:
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert not isinstance(e.value, NoFillError) and e.value.order_id
    assert paths(venue).count("/v1/ix/place-isolated-market-order") == 1


def test_an_existing_position_is_never_added_to(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    with pytest.raises(AdapterError, match="already a Phoenix position"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")


def test_a_missing_stop_is_placed_on_its_own(ad, venue):
    venue.entry_stop = False
    r = ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert paths(venue) == ["/v1/ix/place-isolated-market-order", "/v1/ix/place-stop-loss-order"]
    sl = venue.built[1][1]
    assert sl["stopLossTriggerPrice"] == 95.0 and sl["traderSubaccountIndex"] == 1 and sl["isIsolated"]
    assert r["stop_order_id"] == "9"


def test_if_the_stop_cannot_be_placed_the_position_is_closed_and_it_says_so(ad, venue):
    venue.entry_stop, venue.stop_ok = False, False
    with pytest.raises(ProtectionError, match="the position was closed"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    close = venue.built[2][1]
    assert close["isReduceOnly"] and close["side"] == "ask" and close["numBaseLots"] == 50
    assert ad.position("SOL") is None


def test_if_closing_fails_too_it_shouts_that_the_position_is_unprotected(ad, venue):
    venue.entry_stop, venue.stop_ok, venue.close_ok = False, False, False
    with pytest.raises(ProtectionError, match="OPEN WITHOUT A STOP"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")


def test_an_order_needing_the_main_wallet_is_never_sent(ad, venue):
    venue.extra_signer = WALLET
    with pytest.raises(AdapterError, match="position authority"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert venue.sent == []


def test_leverage_above_the_market_cap_is_capped_and_cross_is_flagged(ad, venue):
    r = ad.open("SOL", "long", 0.5, 95.0, None, 50, "cross")
    assert venue.built[0][1]["transferAmount"] < 2.3 * 1e6        # funded for 25x, not 50x... nor 1x
    assert any("capped at 25x" in w for w in r["warnings"]) and any("isolated" in w for w in r["warnings"])


# ---------------------------------------------------------------- positions, close, cleanup

def test_position_reads_side_size_entry_and_liquidation(ad, venue):
    ad.open("SOL", "short", 0.5, 105.0, None, 1, "isolated")
    venue.mark = 98.0
    p = ad.position("SOLUSDT")
    assert p["side"] == "short" and p["qty"] == pytest.approx(0.5) and p["entry"] == 100.0
    assert p["liquidation"] == pytest.approx(90.5) and p["unrealized_pnl"] == pytest.approx(1.0)


def test_position_carries_resting_trigger_legs_from_the_same_read(ad, venue):
    """The stop/take trigger legs already in the subaccount position() reads ride along on
    position()["orders"] (no extra venue call), each carrying the venue's trigger id."""
    ad.open("SOL", "long", 0.5, 95.0, 110.0, 1, "isolated")      # a stop and a take profit
    p = ad.position("SOLUSDT")
    kinds = {o["kind"] for o in p["orders"]}
    ids = {o["order_id"] for o in p["orders"]}
    assert "stop" in kinds and "take_profit" in kinds
    assert "7" in ids and "8" in ids


def test_malformed_legs_never_change_the_position(ad, venue, monkeypatch):
    """The trigger legs are display only. If reading them raises, position() still returns the money
    fields and simply leaves "orders" off. No legs -> "orders" == [] (the venue lists none). A NaN
    trigger becomes None; the leg is kept."""
    ad.open("SOL", "long", 0.5, 95.0, 110.0, 1, "isolated")
    base = ad.position("SOLUSDT")
    money = {f: base[f] for f in ("side", "qty", "entry", "liquidation", "unrealized_pnl")}

    def boom(symbol, sub):
        raise RuntimeError("could not decode the subaccount")
    monkeypatch.setattr(ad, "_legs", boom)
    pos = ad.position("SOLUSDT")
    assert "orders" not in pos
    assert {f: pos[f] for f in money} == money

    monkeypatch.setattr(ad, "_legs", lambda symbol, sub: [])
    empty = ad.position("SOLUSDT")
    assert empty["orders"] == []

    monkeypatch.setattr(ad, "_legs", lambda symbol, sub: [
        {"kind": "sl", "id": "s9", "trigger": float("nan")},
        {"kind": "tp", "id": "t9", "trigger": 110.0}])
    pos2 = ad.position("SOLUSDT")
    assert [o["kind"] for o in pos2["orders"]] == ["stop", "take_profit"]
    assert pos2["orders"][0]["trigger"] is None and pos2["orders"][1]["trigger"] == 110.0


def test_close_sells_the_whole_position_reduce_only_then_clears_its_stops(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, 110.0, 1, "isolated")
    r = ad.close("SOL")
    close, *cancels = [b for p, b in venue.built[1:]]
    assert close["isReduceOnly"] and close["side"] == "ask" and close["numBaseLots"] == 50
    assert close["maxPriceInTicks"] == px.to_ticks(95.0, SOL, up=True)     # 5% under the mark at worst
    assert sorted(c["executionDirection"] for c in cancels) == ["greater_than", "less_than"]
    assert r == {"order_id": px.b58encode(b"\x07" * 64), "price": 99.5, "qty": pytest.approx(0.5)}


def test_close_with_nothing_open_returns_nothing(ad, venue):
    assert ad.close("SOL") == {}
    assert venue.sent == []


def test_a_close_that_does_not_fill_keeps_the_stop(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    venue.close_ok = False
    with pytest.raises(AdapterError):
        ad.close("SOL")
    assert "/v1/ix/cancel-stop-loss-order" not in paths(venue)


def test_cleanup_cancels_every_stop_and_target_leg_and_counts_them(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, 110.0, 1, "isolated")
    assert ad.cleanup("SOL") == 2
    for _, body in venue.built[1:]:
        assert body["traderSubaccountIndex"] == 1 and body["isIsolated"] and body["positionAuthority"] == TRADER
    assert ad.cleanup("SOL") == 0


def test_exit_fills_add_up_the_fills_that_closed_the_side(ad, venue):
    def fill(at, before, delta, price, fees):
        return {"timestamp": at, "baseLotsBefore": before, "baseLotsDelta": delta, "price": price, "fees": fees}
    venue.fills = [fill("2026-12-11T14:00:00Z", "0", "1", "100", "0.03"),          # the entry, before `since`
                   fill("2026-12-11T15:00:00Z", "1", "-0.4", "110", "0.01"),
                   fill("2026-12-11T15:01:00Z", "0.6", "-0.6", "105", "0.02")]
    since = px._ms("2026-12-11T14:30:00Z")
    assert ad.exit_fills("SOL", "long", since) == {"price": pytest.approx(107.0), "qty": pytest.approx(1.0),
                                                   "fee": pytest.approx(0.03)}
    assert ad.exit_fills("SOL", "short", since) is None


# ---------------------------------------------------------------- wiring

def test_phoenix_is_a_native_exchange_and_trades_on_its_own_prices(venue):
    assert any(e["id"] == "phoenix" and e["kind"] == "phoenix" and e["testnet"] is False for e in NATIVE_EXCHANGES)
    assert isinstance(build({"kind": "phoenix"}, {"api_key": WALLET, "secret": KEY_TEXT}), px.Adapter)
    assert dashboard.VENUE_SOURCE["phoenix"] == "phoenix"


# ---------------------------------------------------------------- the pieces underneath

def test_base58_keeps_leading_zeros():
    assert px.b58encode(b"\0\0\x01") == "112"
    assert px.b58decode("112") == b"\0\0\x01"
    assert px.b58decode(TRADER) == PUB


def test_a_message_orders_accounts_by_signer_then_writable():
    ro_signer, w, ro = (px.b58encode(bytes([i]) * 32) for i in (4, 5, 6))
    ix = {"programId": ro, "data": [1, 2],
          "keys": [{"pubkey": w, "isSigner": False, "isWritable": True},
                   {"pubkey": ro_signer, "isSigner": True, "isWritable": False}]}
    msg = px.compile_message(TRADER, [ix], px.b58encode(b"\x05" * 32))
    assert msg[:3] == bytes([2, 1, 1])                 # 2 signers, 1 of them read-only, 1 read-only other
    assert msg[3] == 4
    keys = [msg[4 + 32 * i: 36 + 32 * i] for i in range(4)]
    assert keys == [PUB, bytes([4]) * 32, bytes([5]) * 32, bytes([6]) * 32]
    rest = msg[4 + 128 + 32:]
    assert rest == bytes([1, 3, 2, 2, 1, 2, 1, 2])     # 1 ix: program 3, accounts [2, 1], data [1, 2]


def test_compact_lengths_follow_solanas_encoding():
    assert px.compact_u16(0x7F) == b"\x7f" and px.compact_u16(0x80) == b"\x80\x01"
    assert px.compact_u16(0x3FFF) == b"\xff\x7f"


def test_real_ed25519_matches_rfc8032_when_the_library_is_present():
    pytest.importorskip("cryptography")
    seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    pub = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    s = px.Signer(seed, pub)
    assert s.sign(b"").hex().startswith("e5564300c360ac729086e2cc806e828a")
    with pytest.raises(AdapterError, match="damaged"):
        px.Signer(seed, b"\0" * 32)


# ---------------------------------------------------------------- only what the action needs is signed

SYSTEM = "11111111111111111111111111111111"


def _refused(ad, venue, tamper, match, action="entry"):
    venue.tamper = tamper
    with pytest.raises(AdapterError, match=match):
        if action == "entry":
            ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
        else:
            ad.cleanup("SOL")
    assert FakeSigner.signed == [] and venue.sent == []          # nothing signed, nothing sent


def test_a_transfer_out_of_the_trading_wallet_is_never_signed(ad, venue):
    steal = {"programId": SYSTEM, "data": [2, 0, 0, 0] + [0] * 8,
             "keys": [{"pubkey": TRADER, "isSigner": True, "isWritable": True},
                      {"pubkey": MARKET_ACCT, "isSigner": False, "isWritable": True}]}
    _refused(ad, venue, lambda ixs, p: ixs + [steal], "program 1111…1111, which is not Phoenix")


def test_a_phoenix_withdrawal_slipped_into_an_entry_is_refused(ad, venue):
    def add(ixs, p):
        return ixs + [dict(ixs[-1], data=list(px.discriminator("withdraw_funds")))]
    _refused(ad, venue, add, "withdraw_funds")


def test_a_cancel_must_only_cancel(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, 110.0, 1, "isolated")
    FakeSigner.signed, venue.sent = [], []

    def swap(ixs, p):
        return [dict(ix, data=list(px.discriminator("place_market_order"))) if ix["programId"] == PROGRAM else ix
                for ix in ixs]
    _refused(ad, venue, swap, "place_market_order", action="cancel")


def test_an_entry_without_its_order_is_refused(ad, venue):
    _refused(ad, venue, lambda ixs, p: ixs[:3], "does not contain place_market_order")


def test_more_instructions_than_an_order_ever_needs_are_refused(ad, venue):
    _refused(ad, venue, lambda ixs, p: ixs + [ixs[2]] * 10, "more than the 14")


def test_a_priority_fee_above_the_cap_is_refused(ad, venue):
    greedy = {"programId": px.COMPUTE_BUDGET, "keys": [], "data": [3] + list((10 ** 9).to_bytes(8, "little"))}
    _refused(ad, venue, lambda ixs, p: [greedy] + ixs[1:], "priority fee")


def test_discriminators_match_a_real_mainnet_transaction():
    # first 8 data bytes of the Phoenix instructions in a mainnet isolated market order
    assert px.discriminator("place_market_order").hex() == "5a76c0fcc0632791"
    assert px.discriminator("transfer_collateral").hex() == "9da33f1bf248fb61"


# ---------------------------------------------------------------- each instruction does exactly what was asked
#
# A compromised or buggy builder that returns ALLOWED instructions with different arguments:
# another side, size, price limit, market or trader account, an extra signer or instruction.

def _edit(name, fn, nth=0):
    """A tamper that changes the ``nth`` instruction called ``name`` with ``fn(ix)``."""
    def tamper(ixs, path):
        hits = [ix for ix in ixs if bytes(ix["data"][:8]) == px.discriminator(name)]
        assert len(hits) > nth, f"{name} not built for {path}"
        fn(hits[nth])
        return ixs
    return tamper


def _poke(at, value):
    """Overwrite data bytes from ``at`` (``value`` is bytes)."""
    def fn(ix):
        i = at % len(ix["data"])
        ix["data"][i:i + len(value)] = list(value)
    return fn


def _key(i, pubkey, signer=False):
    def fn(ix):
        ix["keys"][i] = _a(pubkey, signer=signer, writable=ix["keys"][i]["isWritable"])
    return fn


def _add(make):
    return lambda ixs, path: ixs + [make()]


def _extra_signer_slot(ix):
    ix["keys"].append(_a(TRADER, signer=True))      # the trading key, signing in a role nobody asked for


# place_market_order data: [8] kind, [9] side, [10] price tag, [11:19] price, [19:27] lots, [63] flags
ORDER_SIDE, ORDER_PRICE, ORDER_LOTS, ORDER_FLAGS = 9, 11, 19, 63
# place_stop_loss data: [8:16] trigger, [16:24] execution, [24:32] size, [32] side, [33] direction
STOP_TRIGGER, STOP_EXEC, STOP_SIZE, STOP_SIDE, STOP_DIR = 8, 16, 24, 32, 33

ENTRY_TAMPERS = {
    "side": (_edit("place_market_order", lambda ix: ix["data"].__setitem__(ORDER_SIDE, 1)), "opposite"),
    "size": (_edit("place_market_order", _poke(ORDER_LOTS, u64(5000))), "5000 lots"),
    "price": (_edit("place_market_order", _poke(ORDER_PRICE, u64(px.to_ticks(150.0, SOL)))), "price limit"),
    "no price limit": (_edit("place_market_order", lambda ix: ix["data"].__setitem__(slice(10, 19), [0])),
                       "price limit|data bytes"),
    "market": (_edit("place_market_order", _key(-2, OTHER_MARKET)), "SOL market"),
    "spline": (_edit("place_market_order", _key(-1, OTHER_MARKET)), "SOL spline"),
    "someone else's account": (_edit("place_market_order", _key(4, STRANGER)), "AxZ4…2hkD, not your subaccount 1"),
    "someone else's account, everywhere": (lambda ixs, p: json.loads(json.dumps(ixs).replace(CHILD, STRANGER)),
                                            "not one of your isolated"),
    "another of your accounts": (_edit("place_market_order", _key(4, CHILD2)), "not your subaccount 1"),
    "trader key as the account": (_edit("place_market_order", _key(4, TRADER, signer=True)), "signature"),
    "extra signer": (_edit("place_market_order", _extra_signer_slot), "does not belong|signature in a place"),
    "extra order": (lambda ixs, p: ixs + [order(0, 10020, 50)], "more times"),
    "reduce-only entry": (_edit("place_market_order", lambda ix: ix["data"].__setitem__(ORDER_FLAGS, 128)),
                          "reduce-only"),
    "trailing byte": (_edit("place_market_order", lambda ix: ix["data"].append(0)), "more than its layout"),
    "short data": (_edit("place_market_order", lambda ix: ix["data"].pop()), "fewer data bytes"),
    "bigger transfer": (_edit("transfer_collateral", _poke(8, u64(500 * 10 ** 6))), "quote lots"),
    "transfer out of the child": (_edit("transfer_collateral", _key(4, CHILD)), "collateral comes from"),
    "sweep to another account": (_edit("transfer_collateral_child_to_parent", _key(5, CHILD2)), "parent"),
    "register with settings": (_edit("register_trader", _poke(12, (1).to_bytes(4, "little"))), "settings"),
    "stop moved": (_edit("place_stop_loss", _poke(STOP_TRIGGER, u64(px.to_ticks(80.0, SOL)))), "not the stop-loss"),
    "stop that buys": (_edit("place_stop_loss", lambda ix: ix["data"].__setitem__(STOP_SIDE, 0)), "adding to"),
    "stop that never fills": (_edit("place_stop_loss", _poke(STOP_EXEC, u64(px.to_ticks(120.0, SOL)))),
                              "execute at"),
    "stop for half": (_edit("place_stop_loss", _poke(STOP_SIZE, u64(25))), "whole position"),
    "stop on another market": (_edit("place_stop_loss", _key(-5, OTHER_MARKET)), "SOL market"),
    "stop account of another": (_edit("place_stop_loss", _key(-2, CONDS)), "stop-loss account"),
    "target not asked for": (lambda ixs, p: ixs[:-2] + [stop(12000, 12000, 1, 0, 1)] + ixs[-2:], "did not ask"),
}


@pytest.mark.parametrize("case", sorted(ENTRY_TAMPERS))
def test_an_entry_doing_anything_but_what_was_asked_is_never_signed(ad, venue, case):
    tamper, match = ENTRY_TAMPERS[case]
    _refused(ad, venue, tamper, match)


def test_an_entry_with_the_wallet_as_a_second_signer_is_never_signed(ad, venue):
    _refused(ad, venue, _edit("place_market_order", lambda ix: ix["keys"].append(_a(WALLET, signer=True))),
             "position authority")


def test_an_unknown_instruction_in_an_entry_is_never_signed(ad, venue):
    _refused(ad, venue, _add(lambda: _ix("place_limit_order", [ME])), "never needs")


def test_an_entry_with_conditional_stops_is_checked_the_same_way(ad, venue):
    venue.style = "conditional"
    r = ad.open("SOL", "long", 0.5, stop=95.0, target=110.0, leverage=1, margin_mode="isolated")
    assert r["qty"] == pytest.approx(0.5) and len(venue.sent) == 1
    FakeSigner.signed, venue.sent, venue.subs = [], [], [_cross()]
    venue.style = "conditional"
    # no target this time, so: [8:12] asset, [12] no greater leg, [13] less tag, then the stop leg
    # [14] direction, [15] side, [16] kind, [17:25] trigger, [25:33] execution: move its trigger
    _refused(ad, venue, _edit("place_position_conditional_order", _poke(17, u64(1))), "not the stop-loss")


@pytest.mark.parametrize("case,fn,match", [
    ("half the position", _poke(-1, bytes([50])), "whole position"),
    ("another asset", _poke(8, (7).to_bytes(4, "little")), "asset 7"),
    ("conditional account of another", _key(-2, STOPS), "conditional-orders account"),
])
def test_a_tampered_conditional_stop_is_never_signed(ad, venue, case, fn, match):
    venue.style = "conditional"
    _refused(ad, venue, _edit("place_position_conditional_order", fn), match)


def _open_then(ad, venue, target=110.0):
    ad.open("SOL", "long", 0.5, 95.0, target, 1, "isolated")
    FakeSigner.signed, venue.sent = [], []


CLOSE_TAMPERS = {
    "side": (_edit("place_market_order", lambda ix: ix["data"].__setitem__(ORDER_SIDE, 0)), "opposite"),
    "size": (_edit("place_market_order", _poke(ORDER_LOTS, u64(500))), "500 lots"),
    "price": (_edit("place_market_order", _poke(ORDER_PRICE, u64(1))), "price limit"),
    "market": (_edit("place_market_order", _key(-2, OTHER_MARKET)), "SOL market"),
    "trader account": (_edit("place_market_order", _key(4, CHILD2)), "not your subaccount 1"),
    "not reduce-only": (_edit("place_market_order", lambda ix: ix["data"].__setitem__(ORDER_FLAGS, 0)),
                        "not reduce-only"),
    "extra signer": (_edit("place_market_order", _extra_signer_slot), "does not belong|signature in a place"),
    "extra order": (lambda ixs, p: ixs + [order(1, 9500, 50, reduce_only=True)], "more times"),
    "collateral moved in": (_add(lambda: transfer(1)), "at most 0"),
    "a stop added": (_add(lambda: stop(9000, 8500, 1, 1)), "did not ask"),
}


@pytest.mark.parametrize("case", sorted(CLOSE_TAMPERS))
def test_a_close_doing_anything_but_what_was_asked_is_never_signed(ad, venue, case):
    _open_then(ad, venue)
    tamper, match = CLOSE_TAMPERS[case]
    venue.tamper = tamper
    with pytest.raises(AdapterError, match=match):
        ad.close("SOL")
    assert FakeSigner.signed == [] and venue.sent == []
    assert ad.position("SOL") is not None                         # still open, its stop still on


STOP_TAMPERS = {
    "trigger": (_poke(STOP_TRIGGER, u64(9000)), "not the stop-loss"),
    "side": (lambda ix: ix["data"].__setitem__(STOP_SIDE, 0), "adding to"),
    "direction (a target instead)": (lambda ix: ix["data"].__setitem__(STOP_DIR, 0), "did not ask"),
    "size": (_poke(STOP_SIZE, u64(10)), "whole position"),
    "market": (_key(-5, OTHER_MARKET), "SOL market"),
    "trader account": (_key(4, STRANGER), "not your subaccount 1"),
    "extra signer": (_extra_signer_slot, "does not belong|signature in a place"),
}


@pytest.mark.parametrize("case", sorted(STOP_TAMPERS) + ["extra stop"])
def test_a_stop_loss_doing_anything_but_what_was_asked_is_never_signed(ad, venue, case):
    venue.entry_stop = False                       # the entry's stop did not stick: it is placed alone
    if case == "extra stop":
        venue.tamper = lambda ixs, p: ixs + [ixs[-1]] if p.endswith("place-stop-loss-order") else ixs
        match = "second stop-loss"
    else:
        fn, match = STOP_TAMPERS[case]
        edit = _edit("place_stop_loss", fn)
        venue.tamper = lambda ixs, p: edit(ixs, p) if p.endswith("place-stop-loss-order") else ixs
    with pytest.raises(ProtectionError, match="the position was closed") as e:
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert "refused to sign the stop-loss" in str(e.value)
    import re
    assert re.search(match, str(e.value))
    # the entry and the protective close were signed; the tampered stop never was
    assert paths(venue) == ["/v1/ix/place-isolated-market-order", "/v1/ix/place-stop-loss-order",
                            "/v1/ix/place-isolated-market-order"] and len(venue.sent) == 2


CANCEL_TAMPERS = {
    "the other leg": (_edit("cancel_stop_loss", lambda ix: ix["data"].__setitem__(8, 1 - ix["data"][8])),
                      "another leg"),
    "trader account": (_edit("cancel_stop_loss", _key(4, STRANGER)), "not your subaccount 1"),
    "stop account": (_edit("cancel_stop_loss", _key(6, CONDS)), "stop-loss account"),
    "funder": (_edit("cancel_stop_loss", _key(3, STRANGER)), "not yours"),
    "extra signer": (_edit("cancel_stop_loss", _extra_signer_slot), "9 accounts, not the 8"),
    "extra cancel": (lambda ixs, p: ixs + [cancel_stop(0), ], "more times"),
}


@pytest.mark.parametrize("case", sorted(CANCEL_TAMPERS))
def test_a_cancel_doing_anything_but_what_was_asked_is_never_signed(ad, venue, case):
    _open_then(ad, venue)
    tamper, match = CANCEL_TAMPERS[case]
    _refused(ad, venue, tamper, match, action="cancel")


def _with_conditional_leg(ad, venue):
    _open_then(ad, venue, target=None)
    row = venue._iso()["positions"][0]
    row["stopLossTriggers"] = []
    row["conditionalStopLossTriggers"] = [{"status": "active", "conditionalStopLossId": "3",
                                           "trigger": {"side": "ask"}}]


def test_a_conditional_leg_is_cancelled_after_its_checks(ad, venue):
    _with_conditional_leg(ad, venue)
    assert ad.cleanup("SOL") == 1 and len(venue.sent) == 1


@pytest.mark.parametrize("case,fn,match", [
    ("another order", _poke(8, bytes([4])), "order 4, not 3"),
    ("both legs", _poke(9, bytes([1, 1])), "both legs"),
    ("market", _key(5, OTHER_MARKET), "SOL market"),
    ("trader account", _key(3, CHILD2), "not your subaccount 1"),
    ("extra signer", _extra_signer_slot, "8 accounts, not the 7"),
    ("signer moved", _key(5, TRADER, signer=True), "signature in a place"),
])
def test_a_tampered_conditional_cancel_is_never_signed(ad, venue, case, fn, match):
    _with_conditional_leg(ad, venue)
    _refused(ad, venue, _edit("cancel_conditional_order", fn), match, action="cancel")


def test_a_market_whose_accounts_phoenix_does_not_give_cannot_be_traded(ad, venue):
    api = venue.api

    def bare(method, path, params=None, body=None):
        out = api(method, path, params, body)
        if path.startswith("/v1/view/exchange/market/"):
            out.pop("marketPubkey")
        return out
    ad._api = bare
    with pytest.raises(AdapterError, match="which accounts are the SOL market"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert FakeSigner.signed == [] and venue.sent == []


def test_market_details_that_disagree_are_refused(ad, venue):
    api = venue.api
    ad._api = lambda m, p, params=None, body=None: (
        dict(api(m, p, params, body), splinePubkey=OTHER_MARKET) if p.startswith("/v1/view/exchange/market/")
        else api(m, p, params, body))
    with pytest.raises(AdapterError, match="do not agree"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert venue.sent == []


# ---------------------------------------------------------------- layouts and addresses, from their sources

def test_program_addresses_match_solanas_own_vectors_and_phoenixs_log_authority():
    # solana-program's create_program_address tests (pubkey.rs)
    loader = "BPFLoaderUpgradeab1e11111111111111111111111"
    seed_key = px.b58decode("SeedPubey1111111111111111111111111111111111")
    assert px.create_program_address([b"", b"\x01"], loader) == "BwqrghZA2htAcqq8dzP1WDAhTXYTYWj7CHxF5j7TDBAe"
    assert px.create_program_address(["☉".encode(), b"\x00"], loader) == "13yWmRpaTR4r5nAktwLqMpRNr28tnVUZw26rTvPSSB19"
    assert px.create_program_address([b"Talking", b"Squirrels"], loader) == "2fnQrngrQT4SeLcdToJAD96phoEjNL2man2kfRLCASVk"
    assert px.create_program_address([seed_key, b"\x01"], loader) == "976ymqVnfE32QFe6NfGDctSvVa36LWnvYxhU6G2232YL"
    # Phoenix's log authority is the program address of ["log"] (Rise SDK constants.rs)
    assert px.pda((b"log",)) == px.LOG_AUTHORITY
    assert px.trader_pda(WALLET, 0) == PARENT and px.trader_pda(WALLET, 1) == CHILD
    assert px.spline_pda(MARKET_ACCT) == SPLINE and px.stop_loss_pda(CHILD, ASSET) == STOPS
    assert px.conditional_orders_pda(CHILD) == CONDS


#: Byte fixtures from the Rise SDK (rise-public, instructions.json): what its builders emit.
SDK_FIXTURES = {
    "PlaceMarketOrder": "5a76c0fcc063279102010064000000000000000000000000000000000000000000000000000000000000"
                        "000000000000000000000000000000",
    "PlaceStopLoss": "ec2ea442eb5ca289e803000000000000e7030000000000000000000000000000010100",
    "PlacePositionConditionalOrder": "416c53814cc15c8f0000000001000100e803000000000000e70300000000000000016400"
                                     "00000000000000",
    "CancelStopLoss": "78c90a660c096f7e00",
    "CancelConditionalOrder": "52681933f83642b8010100",
    "CreateConditionalOrdersAccount": "c906703de70f39f820",
    "RegisterTrader": "4bf3e0a70105332001000000000000000000",
    "SyncParentToChild": "af89d90beb279613",
    "TransferCollateral": "9da33f1bf248fb610100000000000000",
    "TransferCollateralChildToParent": "3364b1738b87f78b",
}


def test_the_decoders_read_the_rise_sdks_own_instruction_bytes():
    d = {k: px.decode(bytes.fromhex(v)) for k, v in SDK_FIXTURES.items()}
    name, o = d["PlaceMarketOrder"]
    assert name == "place_market_order" and (o["side"], o["price"], o["lots"], o["flags"]) == (1, None, 100, 0)
    name, s = d["PlaceStopLoss"]
    assert (s["trigger"], s["execution"], s["size"], s["side"], s["direction"], s["kind"]) == (1000, 999, 0, 1, 1, 0)
    name, c = d["PlacePositionConditionalOrder"]
    assert c["asset"] == 0 and c["less"] is None and (c["lots"], c["percent"]) == (100, None)
    assert c["greater"] == {"direction": 0, "side": 1, "kind": 0, "trigger": 1000, "execution": 999}
    assert d["CancelStopLoss"][1] == {"direction": 0}
    assert d["CancelConditionalOrder"][1] == {"index": 1, "first": True, "second": False}
    assert d["CreateConditionalOrdersAccount"][1] == {"capacity": 32}
    assert d["RegisterTrader"][1] == {"max_positions": 1, "preferences": 0, "pda_index": 0, "subaccount": 0}
    assert d["TransferCollateral"][1] == {"amount": 1}
    assert d["SyncParentToChild"][1] == {} and d["TransferCollateralChildToParent"][1] == {}


def test_an_instruction_kind_without_a_checked_layout_is_never_signed():
    with pytest.raises(px._Bad):
        px.decode(px.discriminator("transfer_spot_from_child_to_parent"))
    assert "transfer_spot_from_child_to_parent" not in px.ACTIONS["entry"][0]


# ---------------------------------------------------------------- review follow-up: exact layouts

def _insert(at, pubkey):
    def fn(ix):
        ix["keys"].insert(at, _a(pubkey, writable=True))
    return fn


MIDDLE_TAMPERS = {
    "order, account slipped among the arenas": ("place_market_order", _insert(7, STRANGER)),
    "order, account slipped before the market": ("place_market_order", _insert(-2, STRANGER)),
    "order, an arena listed twice": ("place_market_order", _insert(6, GTI)),
    "order, arenas out of order": ("place_market_order", _insert(-2, GTI)),
    "order, another perp asset map": ("place_market_order", _key(5, STRANGER)),
    "stop, account slipped among the arenas": ("place_stop_loss", _insert(8, STRANGER)),
    "stop, account slipped before the market": ("place_stop_loss", _insert(-5, STRANGER)),
    "transfer, a trailing permission account": ("transfer_collateral", lambda ix: ix["keys"].append(_a(STRANGER))),
    "sync, a trailing account": ("sync_parent_to_child", lambda ix: ix["keys"].append(_a(STRANGER))),
    "sweep, account slipped among the arenas": ("transfer_collateral_child_to_parent", _insert(8, STRANGER)),
}


@pytest.mark.parametrize("case", sorted(MIDDLE_TAMPERS))
def test_an_account_the_layout_does_not_name_is_never_signed(ad, venue, case):
    name, fn = MIDDLE_TAMPERS[case]
    _refused(ad, venue, _edit(name, fn), "does not belong|out of their layout|perp asset map|accounts, not the")


def test_a_conditional_stop_with_an_account_slipped_in_is_never_signed(ad, venue):
    venue.style = "conditional"
    _refused(ad, venue, _edit("place_position_conditional_order", _insert(7, STRANGER)), "does not belong")


# ---------------------------------------------------------------- review follow-up: the market, from Solana

MARKET_CASES = [
    ("another symbol", orderbook_header(symbol=b"ETH"), "disagree"),
    ("another asset id", orderbook_header(asset=9), "disagree"),
    ("another lot size", orderbook_header(decimals=4), "disagree"),
    ("not an orderbook", global_config(), "not show"),
    ("no such account", None, "not show"),
]


@pytest.mark.parametrize("case,account,match", MARKET_CASES, ids=[c[0] for c in MARKET_CASES])
def test_a_market_solana_does_not_confirm_is_never_traded(ad, venue, case, account, match):
    venue.chain[MARKET_ACCT] = account
    _refused(ad, venue, lambda ixs, p: ixs, match)


def test_the_perp_asset_map_comes_from_solana_not_the_api(ad, venue):
    venue.chain[px.GLOBAL_CONFIG] = global_config(perp=STRANGER)       # Solana names another map
    _refused(ad, venue, lambda ixs, p: ixs, "perp asset map")


# ---------------------------------------------------------------- review follow-up: the entry's subaccount

def _sub1(**extra):
    return {"subaccountIndex": 1, "positions": [], "triggers": [],
            "margin": {"portfolioValue": _money(5.0)}, **extra}


@pytest.mark.parametrize("case,sub", [
    ("a position in another market", _sub1(positions=[{"symbol": "ETH", "basePositionLots": "-3"}])),
    ("a stop left in another market", _sub1(triggers=[{"symbol": "ETH", "stopLossTriggers": [
        {"status": "active", "stopLossId": "4", "trigger": {"side": "bid"}}]}])),
    ("a conditional order left", _sub1(triggers=[{"symbol": "BTC", "conditionalTakeProfitTriggers": [
        {"status": "active", "conditionalTakeProfitId": "2", "trigger": {"side": "ask"}}]}])),
])
def test_an_entry_into_a_subaccount_already_in_use_is_never_signed(ad, venue, case, sub):
    venue.subs.append(sub)              # Phoenix's builder still picks subaccount 1 for the new position
    _refused(ad, venue, lambda ixs, p: ixs, "subaccount 1, which already holds")


def test_an_entry_may_reuse_an_empty_subaccount_but_not_register_it_again(ad, venue):
    venue.subs.append(_sub1(triggers=[{"symbol": "ETH", "stopLossTriggers": [
        {"status": "cancelled", "stopLossId": "4", "trigger": {"side": "bid"}}]}]))
    _refused(ad, venue, lambda ixs, p: ixs, "already exists")          # register_trader for subaccount 1
    venue.subs = [_cross(), _sub1()]
    venue.tamper = lambda ixs, p: [ix for ix in ixs
                                   if bytes(ix["data"][:8]) != px.discriminator("register_trader")]
    venue.subs[1]["positions"] = []
    r = ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert r["qty"] == pytest.approx(0.5) and len(venue.sent) == 1


def test_an_entry_is_not_built_when_the_account_cannot_be_read(ad, venue):
    api = venue.api

    def down(method, path, params=None, body=None):
        if path.startswith("/v1/trader/state/"):
            raise AdapterError("Phoenix /v1/trader/state failed: timed out")
        return api(method, path, params, body)
    ad._api = down
    with pytest.raises(AdapterError, match="timed out"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert venue.built == [] and venue.sent == []


def test_market_details_are_compared_with_solana_on_every_order(ad, venue):
    ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    ad.close("SOL")
    FakeSigner.signed, venue.sent = [], []
    reads = []
    rpc = venue.rpc
    venue_rpc = lambda method, params: reads.append(method) or rpc(method, params)   # noqa: E731
    ad._rpc = venue_rpc
    api = venue.api
    ad._api = lambda m, p, params=None, body=None: (
        dict(api(m, p, params, body), baseLotsDecimals=3) if p.startswith("/v1/view/exchange/market/")
        else api(m, p, params, body))
    ad._markets.clear()                             # the API now says another lot size for SOL
    with pytest.raises(AdapterError, match="disagree"):
        ad.open("SOL", "long", 0.5, 95.0, None, 1, "isolated")
    assert venue.sent == [] and FakeSigner.signed == []
    assert "getAccountInfo" not in reads            # compared with what Solana said before, not re-read
