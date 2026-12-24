"""Bullet (https://bullet.xyz) perps, traded from your own Bullet account on Solana.

Bullet is the successor of Zeta Markets: a Solana "network extension" -- a sequenced rollup on
Solana mainnet-beta. It is on a GATED mainnet, so you need an access code to open an account
before any of this works. Markets are perpetual futures (BTC-USD, ETH-USD, SOL-USD, ...).

An order is a signed Bullet transaction, not a plain REST call and not a Solana transaction. The
transport is CEX-like (a Binance-FAPI-compatible REST API on the sequencer), but each order is
assembled here, Borsh-serialized, ed25519-signed and submitted to ``POST /tx/submit``. The byte
layout is built and proven in ``bullet_tx`` against the venue's own ``bullet-exchange-interface``
crate, so nothing opaque is ever signed: this adapter only ever assembles a "place orders" or a
"cancel" call, which have no field that could move money out.

Keys. The safest credential Bullet offers is a DELEGATE: a separate ed25519 keypair you register
on your account; the docs say "delegates can only trade -- they cannot deposit or withdraw", and
"if the delegate key is compromised, your main wallet remains untouched". This adapter signs with
the delegate key and refuses the main wallet's own key.

One-time setup, done outside this app:
  1. Open a Bullet account (needs an access code) and deposit USDC from your main wallet.
  2. Generate a fresh ed25519 keypair (the delegate) and register its public key as a delegate on
     your account (Bullet app, or the SDK's DelegateUser action, signed by the main wallet).
Then connect here with: Wallet address = your main wallet's public address, and Trading key =
the DELEGATE wallet's secret key. What is left: the delegate key can still place bad trades.

Reads (balance, positions, orders, prices) are public, queried by your main wallet's address -- no
API key. The delegate key is used only to sign the transactions this adapter submits.

Signing is ed25519; this reuses Phoenix's signer (``cryptography`` installed on first use into the
same private folder as CCXT). No new dependency, and no key material is logged.

Symbols: ``BTCUSDT``/``BTCUSDC``/``BTC`` all mean Bullet's ``BTC-USD``.

UNVERIFIED: no live order could be placed from here (no real money, no keys, gated mainnet), so
open / stop / close are assembled and signed exactly per the venue's own types and tested offline
byte for byte, but no real fill confirmed them. Place one small manual trade before trusting them
unattended -- especially the attached stop-loss (an on-position take-profit/stop-loss trigger),
whose fill is the sequencer's responsibility.
"""
import base64
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_DOWN, Decimal
from typing import Dict, List, Optional

from dashboard.adapters import AdapterError, BaseAdapter, NoFillError, ProtectionError, UnknownOrderError, orders
from dashboard.adapters import bullet_tx as btx
from dashboard.adapters.phoenix import Signer, address, b58decode, b58encode, parse_key, short

BASE = "https://tradingapi.bullet.xyz"
QUOTES = ("USDT", "USDC", "USD", "PERP")
DEFAULT_MAX_FEE = 10_000_000      # the SDK's own example value for a transaction's max fee
STOP_BAND_PCT = Decimal(5)        # a triggered stop fills within this much of its trigger price
CLOSE_SLIPPAGE_PCT = 5.0          # getting out matters more than the price
SETTLE_POLLS = 10


def bullet_symbol(symbol: str) -> str:
    """BTCUSDT -> BTC-USD, ethusdc -> ETH-USD, SOL -> SOL-USD. Bullet quotes perps in -USD."""
    s = symbol.upper().strip()
    if "-" in s:
        return s
    for q in QUOTES:
        if len(s) > len(q) and s.endswith(q):
            s = s[: -len(q)]
            break
    return f"{s}-USD"


def _dec(v) -> Decimal:
    return Decimal(str(v))


def _num(row: Dict, *keys, default=None):
    for k in keys:
        v = row.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                pass
    return default


class Adapter(BaseAdapter):
    label = "Bullet"

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.wallet = address((secret.get("api_key") or "").strip())      # the owner's main wallet
        if not (secret.get("secret") or "").strip():
            raise AdapterError("Bullet needs the trading key: the secret key of the delegate "
                               "wallet you registered on your account")
        signer = Signer(*parse_key(secret["secret"]))
        self.delegate = b58encode(signer.public)
        if self.delegate == self.wallet:
            raise AdapterError("that is your main wallet's key, which can withdraw. Register a "
                               "separate delegate wallet on your Bullet account and use its key "
                               "here (a delegate can trade but cannot withdraw)")
        self._signer = signer
        self._owner_bytes = b58decode(self.wallet)
        self.sub_account: Optional[int] = connection.get("sub_account")
        self.max_fee = int(connection.get("max_fee") or DEFAULT_MAX_FEE)
        self.secret = {"api_key": self.wallet}     # the key stays inside the signer, nowhere else
        self._markets: Dict[str, Dict] = {}
        self._chain_hash: Optional[bytes] = None
        self._info_at = 0.0

    # ------------------------------------------------------------------ transport

    def _get(self, path: str, params: Optional[Dict] = None) -> Dict:
        url = BASE + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, headers={"User-Agent": "opentradingagents/0.1"})
        return self._send(req, f"GET {path}")

    def _post(self, path: str, body: Dict) -> Dict:
        req = urllib.request.Request(BASE + path, method="POST",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "opentradingagents/0.1"})
        return self._send(req, f"POST {path}")

    def _send(self, req, what: str):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            detail = (e.read() or b"").decode(errors="replace")[:300]
            # marked so an order whose reply was lost (a 5xx) is never read as refused
            raise orders.mark(AdapterError(f"Bullet {what} failed ({e.code}): {detail}"), e) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise orders.mark(AdapterError(f"Bullet {what} failed: {getattr(e, 'reason', e)}"), e) from None

    # ------------------------------------------------------------------ exchange info

    def _info(self) -> None:
        if self._markets and time.time() - self._info_at < 60:
            return
        info = self._get("/fapi/v1/exchangeInfo")
        ch = str(info.get("chainHash") or "").replace("0x", "")
        try:
            chain = bytes.fromhex(ch)
        except ValueError:
            chain = b""
        if len(chain) != 32:
            raise AdapterError("Bullet did not return a 32-byte chain hash; cannot sign safely")
        markets = {}
        for m in info.get("symbols") or []:
            sym = m.get("symbol")
            if sym:
                markets[sym] = m
        if not markets:
            raise AdapterError("Bullet returned no markets")
        self._chain_hash, self._markets, self._info_at = chain, markets, time.time()

    def _market(self, symbol: str) -> Dict:
        self._info()
        name = bullet_symbol(symbol)
        m = self._markets.get(name)
        if not m:
            known = ", ".join(sorted(self._markets)[:8])
            raise AdapterError(f"{symbol} is not a Bullet market ({name}). Known markets start: "
                               f"{known}, ... ({len(self._markets)} in total)")
        return m

    def _filter(self, m: Dict, kind: str) -> Dict:
        for f in m.get("filters") or []:
            if f.get("filterType") == kind:
                return f
        return {}

    def _chain(self) -> bytes:
        self._info()
        assert self._chain_hash is not None
        return self._chain_hash

    # ------------------------------------------------------------------ account / reads

    def check(self) -> Dict:
        acct = self._account()
        equity = _num(acct, "totalMarginBalance", "totalWalletBalance", "equity", default=0.0)
        return {"ok": True, "balance": equity, "currency": "USD",
                "account": f"Bullet · {short(self.wallet)} (delegate {short(self.delegate)})"}

    def _account(self) -> Dict:
        res = self._get("/fapi/v3/account", {"address": self.wallet})
        if not isinstance(res, dict):
            raise AdapterError(f"no Bullet account for wallet {short(self.wallet)}")
        return res

    def balance(self, symbol: str) -> float:
        """The account's margin balance (wallet plus unrealised P&L). Raises when the reply has
        none: never the wallet balance alone (it leaves out open losses) and never 0."""
        v = _num(self._account(), "totalMarginBalance", "equity")
        if v is None or not math.isfinite(v):
            raise AdapterError("the account reply has no readable totalMarginBalance, so the balance is unknown")
        return v

    def free_margin(self, symbol: str) -> float:
        acct = self._account()
        free = _num(acct, "availableBalance", "maxWithdrawAmount")
        return max(free if free is not None else self.balance(symbol), 0.0)

    def market(self, symbol: str) -> Optional[Dict]:
        m = self._market(symbol)
        lot = self._filter(m, "LOT_SIZE")
        price_f = self._filter(m, "PRICE_FILTER")
        return {"base": m.get("baseAsset"), "quote": "USD", "kind": "perp",
                "tick": _num(price_f, "tickSize"),
                "lot": _num(lot, "stepSize"),
                "min_notional": None,
                "max_leverage": _num(m, "maxLeverage")}

    def price(self, symbol: str) -> float:
        name = bullet_symbol(symbol)
        res = self._get("/fapi/v1/ticker/price", {"symbol": name})
        if isinstance(res, list):
            res = next((r for r in res if r.get("symbol") == name), {})
        px = _num(res or {}, "price", "markPrice")
        if px is None or px <= 0:
            raise AdapterError(f"{symbol} has no Bullet price right now")
        return px

    # ------------------------------------------------------------------ sizing

    def round_qty(self, symbol: str, qty: float) -> float:
        m = self._market(symbol)
        lot = self._filter(m, "LOT_SIZE")
        step = _dec(lot.get("stepSize") or "0")
        min_qty = _dec(lot.get("minQty") or "0")
        if step <= 0:
            return float(qty)
        rounded = (_dec(qty) / step).to_integral_value(ROUND_DOWN) * step
        return 0.0 if rounded < min_qty else float(rounded)

    def _round_price(self, symbol: str, price: Decimal) -> Decimal:
        tick = _dec(self._filter(self._market(symbol), "PRICE_FILTER").get("tickSize") or "0")
        if tick <= 0:
            return price
        return (price / tick).to_integral_value(ROUND_DOWN) * tick

    # ------------------------------------------------------------------ positions

    def position(self, symbol: str) -> Optional[Dict]:
        name = bullet_symbol(symbol)
        res = self._get("/fapi/v2/positionRisk", {"address": self.wallet, "symbol": name})
        rows = res if isinstance(res, list) else (res or {}).get("positions") or []
        row = next((r for r in rows if r.get("symbol") == name), None)
        if not row:
            return None
        amt = _num(row, "positionAmt", "positionAmount", default=0.0) or 0.0
        if amt == 0:
            return None
        entry = _num(row, "entryPrice", default=0.0) or 0.0
        liq = _num(row, "liquidationPrice")
        return {"side": "long" if amt > 0 else "short", "qty": abs(amt), "entry": entry,
                "liquidation": liq if liq and liq > 0 else None,
                "unrealized_pnl": _num(row, "unRealizedProfit", "unrealizedPnl", default=0.0) or 0.0}

    # ------------------------------------------------------------------ signing + submit

    def _submit(self, payload: bytes, what: str) -> Dict:
        """Sign an assembled signing payload with the delegate key and submit the wire bytes."""
        signature = self._signer.sign(payload)
        wire = btx.wire_from_payload(payload, self._signer.public, signature)
        res = self._post("/tx/submit", {"body": base64.b64encode(wire).decode()})
        status = res.get("status")
        bad = isinstance(status, str) and status.lower() not in ("success", "ok", "processed", "included")
        if res.get("error") or bad:
            raise AdapterError(f"Bullet refused the {what}: {res.get('error') or status}")
        return res

    def _order_payload(self, symbol: str, orders: List[bytes]) -> bytes:
        m = self._market(symbol)
        return btx.place_orders_payload(
            self._chain(), market_id=int(m["marketId"]), orders=orders, replace=False,
            sub_account_index=self.sub_account, window_nonce=int(time.time() * 1000),
            max_fee=self.max_fee, address_override=self._owner_bytes)

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        long = side == "long"
        mark = _dec(self.price(symbol))
        band = _dec(max_slippage_pct) / 100
        limit = self._round_price(symbol, mark * (1 + band) if long else mark * (1 - band))
        sl = _stop_leg(symbol, long, _dec(stop), self._round_price)
        tp = _target_leg(symbol, long, _dec(target), self._round_price) if target is not None else None
        order = btx.new_order(limit, _dec(qty), btx.SIDE_BID if long else btx.SIDE_ASK,
                              btx.OT_IOC, reduce_only=False,
                              tpsl=btx.pending_tpsl(tp=tp, sl=sl, dynamic_size=True))
        lost = None
        try:
            self._submit(self._order_payload(symbol, [order]), "entry")
        except AdapterError as e:
            if not orders.ambiguous(e):
                raise NoFillError(str(e)) from None   # the venue's own refusal: nothing was placed
            lost = e   # sent, reply lost: the position read below settles it
        # The account is what counts. A read that does not show the position (yet), or that
        # fails, is not the venue saying nothing filled: that would send the order again.
        try:
            pos = self._settle(symbol, want_open=True)
        except AdapterError as e:
            raise UnknownOrderError(f"Bullet: the entry was sent{f' (reply lost: {lost})' if lost else ''} "
                                    f"but the position could not be read ({e}). It may be live: it was "
                                    f"not sent again") from e
        if pos is None or pos["qty"] <= 0:
            raise UnknownOrderError(f"Bullet: the entry was sent{f' (reply lost: {lost})' if lost else ''} "
                                    f"but the account does not show a position yet. Whether it filled is "
                                    f"unknown: it was not sent again")
        if sl is None:
            # the entry carried no stop: do not leave a bare position
            try:
                self.close(symbol)
            except Exception as ce:  # noqa: BLE001 - never report a close that did not happen
                raise ProtectionError(f"no stop-loss could be attached, and closing failed ({ce}): the "
                                      f"position is OPEN WITHOUT A STOP. Close it on Bullet",
                                      still_open={"qty": pos["qty"], "price": pos["entry"],
                                                  "order_id": f"bullet:{bullet_symbol(symbol)}"}) from None
            raise ProtectionError("no stop-loss could be attached, so the position was closed")
        warnings: List[str] = []
        if not self._has_stop(symbol):
            warnings.append("Bullet shows no resting stop-loss yet; the exchange places it after "
                            "the fill, so check it on the app")
        return {"order_id": f"bullet:{bullet_symbol(symbol)}", "price": pos["entry"],
                "qty": pos["qty"], "stop_order_id": "bullet-attached",
                "target_order_id": "bullet-attached" if target is not None else None,
                "warnings": warnings}

    def _has_stop(self, symbol: str) -> bool:
        name = bullet_symbol(symbol)
        res = self._get("/fapi/v1/openOrders", {"address": self.wallet, "symbol": name})
        rows = res if isinstance(res, list) else (res or {}).get("orders") or []
        return any(str(o.get("type", "")).upper().startswith("STOP")
                   or o.get("reduceOnly") or o.get("closePosition") for o in rows)

    def _settle(self, symbol: str, want_open: bool) -> Optional[Dict]:
        pos = None
        for i in range(SETTLE_POLLS):
            pos = self.position(symbol)
            if (pos is not None) == want_open:
                return pos
            if i < SETTLE_POLLS - 1:
                time.sleep(1.0)
        return pos

    def cleanup(self, symbol: str) -> int:
        """Cancel every open order for THIS market only, by id, so the stops and targets of other
        open positions on the same sub-account are never touched. Never an account-wide cancel."""
        name = bullet_symbol(symbol)
        m = self._market(symbol)
        res = self._get("/fapi/v1/openOrders", {"address": self.wallet, "symbol": name})
        rows = res if isinstance(res, list) else (res or {}).get("orders") or []
        cancels = []
        for o in rows:
            if o.get("symbol") not in (None, name):   # defend against an unfiltered reply
                continue
            oid, coid = o.get("orderId"), o.get("clientOrderId")
            if oid is not None:
                cancels.append(btx.cancel_order_arg(order_id=int(oid)))
            elif coid is not None:
                cancels.append(btx.cancel_order_arg(coid=int(coid)))
        if not cancels:
            return 0
        payload = btx.cancel_orders_payload(
            self._chain(), market_id=int(m["marketId"]), cancels=cancels,
            sub_account_index=self.sub_account, window_nonce=int(time.time() * 1000),
            max_fee=self.max_fee, address_override=self._owner_bytes)
        self._submit(payload, "cancel")
        return len(cancels)

    def close(self, symbol: str) -> Dict:
        pos = self.position(symbol)
        if pos is None:
            return {}   # one read: the engine confirms it gone before anything is cancelled
        long = pos["side"] == "long"
        mark = _dec(self.price(symbol))
        band = _dec(CLOSE_SLIPPAGE_PCT) / 100
        # to close a long we SELL (Ask) with a low limit; to close a short we BUY (Bid) with a high one
        limit = self._round_price(symbol, mark * (1 - band) if long else mark * (1 + band))
        order = btx.new_order(limit, _dec(pos["qty"]), btx.SIDE_ASK if long else btx.SIDE_BID,
                              btx.OT_IOC, reduce_only=True)
        self._submit(self._order_payload(symbol, [order]), "close")
        if self._settle(symbol, want_open=False) is not None:  # IOC: it can fill nothing
            raise AdapterError(f"the close of {bullet_symbol(symbol)} did not fill; it is still open on "
                               f"Bullet and its stop-loss was kept")
        self.confirm_closed(symbol)
        self.cleanup(symbol)
        return {"order_id": f"bullet-close:{bullet_symbol(symbol)}", "price": float(mark),
                "qty": pos["qty"]}


def _stop_leg(symbol: str, long: bool, stop: Decimal, round_price):
    """A stop-loss leg: trigger at ``stop``; once triggered it fills within ``STOP_BAND_PCT`` on
    the side that closes the position (a long sells lower, a short buys higher)."""
    band = STOP_BAND_PCT / 100
    exec_price = round_price(symbol, stop * (1 - band) if long else stop * (1 + band))
    return btx.tpsl_leg(order_price=exec_price, trigger_price=round_price(symbol, stop),
                        order_type=btx.OT_IOC, price_condition=btx.TPC_MARK)


def _target_leg(symbol: str, long: bool, target: Decimal, round_price):
    band = STOP_BAND_PCT / 100
    exec_price = round_price(symbol, target * (1 - band) if long else target * (1 + band))
    return btx.tpsl_leg(order_price=exec_price, trigger_price=round_price(symbol, target),
                        order_type=btx.OT_IOC, price_condition=btx.TPC_MARK)
