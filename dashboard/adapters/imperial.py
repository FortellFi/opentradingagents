"""Imperial (https://www.imperial.trade) perps, traded from your own Imperial account on Solana.

Imperial is a self-custodial perpetuals exchange on Solana (USDC collateral, 300+ markets:
crypto, US equities and indices, commodities, FX). Unlike Phoenix, an Imperial ORDER is NOT a
Solana transaction: orders are placed over a REST API (``POST /api/v1/mobile/orders``) that is
authenticated with a short-lived JWT. So this adapter is a REST adapter, like Fortell, not a
transaction-signing one like Phoenix.

Keys. The safest credential Imperial offers is a SIGNER DELEGATE: a separate keypair the owner
registers on-chain against their account, which "can only trade -- it cannot deposit or
withdraw" (docs: developers/api, trading/deposits-and-withdrawals). Withdrawals are a separate
Solana transaction that only the OWNER wallet can sign, and the funds can only ever go to the
owner, so a stolen delegate key cannot move collateral out. This adapter uses the delegate key
and refuses the owner's own key.

One-time setup, done outside this app, from the owner's main wallet:
  1. Open an Imperial account and deposit some USDC (any deposit creates the account).
  2. Generate a fresh keypair (the delegate) and register its public key as the account's
     signer delegate (Imperial app, or ``POST /signer-delegate/build-tx`` + ``cosign-tx``,
     signed by the main wallet).
Then connect here with: Wallet address = your main wallet's public address, and Trading key =
the DELEGATE wallet's secret key. What is left: the delegate key can still place bad trades.

How an order travels. The delegate key signs ONE short plaintext message
(``imperial:delegate-connect:{wallet}:{delegate}:{nonce}``) to prove it holds the registered
delegate; ``POST /mobile/connect`` returns a one-time code, ``POST /mobile/exchange`` returns a
JWT (``wallet`` claim = the owner). Every order is then a plain authenticated REST call carrying
the owner wallet; no Solana transaction is built or signed here, so there is nothing to withdraw
with and nothing to vet instruction-by-instruction. The one thing signed, the connect message,
is not a transaction and moves no funds. This adapter never calls a deposit, withdraw or
delegate-management endpoint.

Signing the connect message is ed25519, which the standard library lacks; this reuses Phoenix's
``cryptography`` signer, installed on first use into the same private folder as CCXT. No key
material is logged; the delegate key lives only inside the signer.

Symbols: ``BTCUSDT``/``BTCUSDC``/``BTC`` all mean Imperial's ``BTC``; ``XAU`` and ``AAPL`` are
names of their own. Sizes are in the base asset; the adapter converts to Imperial's USD-notional
fixed-point fields.

UNVERIFIED: no live order could be placed from here (no real money, no keys), so the open / stop
/ close request shapes are built to Imperial's documented API but have not been confirmed against
a real fill. Confirm the stop-loss leg on one tiny manual trade before trusting it unattended.
"""
import http.client
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_DOWN, Decimal
from typing import Dict, List, Optional

from dashboard.adapters import AdapterError, BaseAdapter, NoFillError, ProtectionError, UnknownOrderError, orders
# Reuse Phoenix's audited base58 + ed25519 signer: no second copy of the signing code and no
# new dependency (it installs `cryptography` on first use into CCXT's private folder).
from dashboard.adapters.phoenix import Signer, address, b58encode, parse_key, short

API = "https://api.imperial.trade/api/v1"
ARMADA = 7                       # the live execution venue ("underwriter"); others are retired
USD_1E6 = Decimal(1_000_000)     # USDC and USD-notional fixed point: 1_000_000 = $1
ORACLE_1E9 = Decimal(1_000_000_000)   # trigger prices are in oracle scale (1e9)
QUOTES = ("USDT", "USDC", "USD", "PERP")
JWT_SKEW = 30                    # refresh the JWT this many seconds before it expires
CLOSE_SLIPPAGE_BPS = 500         # getting out matters more than the price
#: Named order fields (Imperial's documented enums).
ACTION_INCREASE, ACTION_DECREASE = 0, 1
ORDER_MARKET, ORDER_STOP_LIMIT = 0, 2
SIDE_LONG, SIDE_SHORT = 0, 1
TRIGGER_ABOVE, TRIGGER_BELOW = 0, 1
FULL_CLOSE_BPS = 10_000
#: Positions whose status is one of these are no longer open.
_CLOSED = {"closed", "liquidated", "cancelled", "canceled", "settled"}


def imperial_symbol(symbol: str) -> str:
    """BTCUSDT -> BTC, ethusdc -> ETH, XAU -> XAU, AAPL -> AAPL. Never strips to nothing."""
    s = symbol.upper().strip()
    for q in QUOTES:
        if len(s) > len(q) and s.endswith(q):
            return s[: -len(q)]
    return s


def _dec(v) -> Decimal:
    return Decimal(str(v))


def _num(row: Dict, *keys, default=None):
    """First present numeric field; Imperial sends many amounts as decimal strings."""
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
    label = "Imperial"

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.wallet = address((secret.get("api_key") or "").strip())      # the owner's main wallet
        if not (secret.get("secret") or "").strip():
            raise AdapterError("Imperial needs the trading key: the secret key of the wallet you "
                               "registered as your account's signer delegate")
        signer = Signer(*parse_key(secret["secret"]))
        self.delegate = b58encode(signer.public)
        if self.delegate == self.wallet:
            raise AdapterError("that is your main wallet's key, which can withdraw. Register a "
                               "separate delegate wallet on your Imperial account and use its key "
                               "here (a delegate can trade but cannot withdraw)")
        self._signer = signer
        self.profile = int(connection.get("profile") or 0)
        if not 0 <= self.profile <= 5:
            raise AdapterError("Imperial sub-account (profile) must be 0-5")
        self.secret = {"api_key": self.wallet}     # the key stays inside the signer, nowhere else
        self._jwt: Optional[str] = None
        self._jwt_exp = 0.0
        self._markets: Dict[str, Dict] = {}
        self._markets_at = 0.0

    # ------------------------------------------------------------------ transport

    def _request(self, method: str, path: str, params: Optional[Dict] = None,
                 body: Optional[Dict] = None, auth: bool = True) -> Dict:
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        headers = {"Content-Type": "application/json", "User-Agent": "opentradingagents/0.1"}
        if auth:
            headers["Authorization"] = f"Bearer {self._token()}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read() or b"null") or {}
        except urllib.error.HTTPError as e:
            detail = (e.read() or b"").decode(errors="replace")[:300]
            raise orders.mark(AdapterError(f"Imperial {method} {path} failed ({e.code}): {detail}"), e) from None
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
            raise orders.mark(AdapterError(f"Imperial {method} {path} failed: {getattr(e, 'reason', e)}"),
                              e) from None

    def _token(self) -> str:
        """A fresh JWT, proving we hold the registered delegate key. Cached until it expires.

        The only place the delegate key signs anything: a short plaintext message with a current
        timestamp as its single-use nonce. It is not a Solana transaction and authorises no
        transfer -- just that this key may trade the owner's account over the API."""
        if self._jwt and time.time() < self._jwt_exp - JWT_SKEW:
            return self._jwt
        nonce = str(int(time.time() * 1000))                 # digits only, <=13, must be current
        message = f"imperial:delegate-connect:{self.wallet}:{self.delegate}:{nonce}"
        signature = b58encode(self._signer.sign(message.encode()))
        res = self._request("POST", "/mobile/connect", body={
            "wallet": self.wallet, "delegate": self.delegate,
            "message": message, "signature": signature}, auth=False)
        code = res.get("code")
        if not code:
            raise AdapterError("Imperial did not accept this delegate key. Check that it is "
                               f"registered as the signer delegate for wallet {short(self.wallet)}")
        res = self._request("POST", "/mobile/exchange", body={"code": code}, auth=False)
        jwt, exp = res.get("jwt"), res.get("expiresAt")
        if not jwt:
            raise AdapterError("Imperial did not return a session token for this delegate key")
        self._jwt, self._jwt_exp = jwt, float(exp or (time.time() + 300))
        return self._jwt

    # ------------------------------------------------------------------ reads

    def _all_markets(self) -> Dict[str, Dict]:
        if time.time() - self._markets_at > 20 or not self._markets:
            rows = self._request("GET", "/armada/markets", auth=False)
            if not isinstance(rows, list):
                raise AdapterError("Imperial /armada/markets did not return a market list; the "
                                   "API shape may have changed")
            self._markets = {str(m["symbol"]): m for m in rows if m.get("symbol")}
            self._markets_at = time.time()
        return self._markets

    def _market(self, symbol: str) -> Dict:
        name = imperial_symbol(symbol)
        m = self._all_markets().get(name)
        if not m:
            known = ", ".join(sorted(self._all_markets())[:8])
            raise AdapterError(f"{symbol} is not an Imperial market ({name}). Known markets "
                               f"start: {known}, ... ({len(self._all_markets())} in total)")
        return m

    def _positions(self) -> List[Dict]:
        res = self._request("GET", "/positions",
                            {"walletAddress": self.wallet, "underwriter": ARMADA})
        rows = res.get("dataList") if isinstance(res, dict) else None
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def _open_positions(self, symbol: Optional[str] = None) -> List[Dict]:
        name = imperial_symbol(symbol) if symbol else None
        out = []
        for r in self._positions():
            if str(r.get("status", "")).lower() in _CLOSED or r.get("closedAt"):
                continue
            if r.get("profileIndex") not in (None, self.profile):
                continue
            if name is not None and str(r.get("asset")) != name:
                continue
            out.append(r)
        return out

    def _profile_usdc(self) -> float:
        """Free USDC sitting in this sub-account (not tied up in a position)."""
        res = self._request("GET", "/mobile/balances")
        for p in res.get("profiles") or []:
            if p.get("profileIndex") == self.profile:
                v = _num(p, "usdc")
                if v is None or not math.isfinite(v):
                    raise AdapterError(f"the balances reply has no readable usdc for profile {self.profile}")
                return v / float(USD_1E6)
        raise AdapterError(f"the balances reply has no profile {self.profile}, so its balance is unknown")

    # ------------------------------------------------------------------ account

    def check(self) -> Dict:
        self._token()     # verifies the delegate key is registered and accepted
        equity = self.balance("")
        return {"ok": True, "balance": equity, "currency": "USD",
                "account": f"Imperial profile {self.profile} · {short(self.wallet)}"}

    def balance(self, symbol: str) -> float:
        """Equity for this sub-account: free USDC plus the collateral and open PnL of its
        open positions."""
        equity = self._profile_usdc()
        for p in self._open_positions():
            # a position whose collateral or P&L is missing cannot be valued: never as 0, which
            # would read as a loss of it
            col, pnl = _num(p, "collateralUsd", "marginUsd"), _num(p, "pnlUsd", "netCashPnlUsd")
            if col is None or pnl is None or not (math.isfinite(col) and math.isfinite(pnl)):
                raise AdapterError(f"an open {p.get('asset') or ''} position has no readable collateral "
                                   f"or P&L, so the balance is unknown")
            equity += col + pnl
        return equity

    def free_margin(self, symbol: str) -> float:
        return max(self._profile_usdc(), 0.0)

    KINDS = {"crypto": "perp", "equity": "stock", "commodity": "commodity", "fx": "fx"}

    def market(self, symbol: str) -> Optional[Dict]:
        m = self._market(symbol)
        return {"base": str(m["symbol"]), "quote": "USDC", "kind": "perp",
                "tick": 10 ** -int(m.get("priceDecimals", 2)),
                "lot": 10 ** -int(m.get("sizeDecimals", 4)),
                "min_notional": _num(m, "minQuoteAmount"),
                "max_leverage": _num(m, "maxLeverage", "crossMaxLeverage")}

    def price(self, symbol: str) -> float:
        m = self._market(symbol)
        px = _num(m, "markPrice", "indexPrice", "lastTradePrice")
        if px is None or px <= 0:
            raise AdapterError(f"{symbol} has no Imperial mark price right now")
        return px

    # ------------------------------------------------------------------ sizing

    def round_qty(self, symbol: str, qty: float) -> float:
        m = self._market(symbol)
        decimals = int(m.get("sizeDecimals", 4))
        step = Decimal(10) ** -decimals
        rounded = (_dec(qty) / step).to_integral_value(ROUND_DOWN) * step
        q = float(rounded)
        price = self.price(symbol)
        min_base = _num(m, "minBaseAmount", default=0.0) or 0.0
        min_quote = _num(m, "minQuoteAmount", default=0.0) or 0.0
        if q < min_base or q * price < min_quote:
            return 0.0
        return q

    # ------------------------------------------------------------------ positions

    def position(self, symbol: str) -> Optional[Dict]:
        rows = self._open_positions(symbol)
        if not rows:
            return None
        p = rows[0]
        side = "long" if str(p.get("side", "")).lower().startswith("l") else "short"
        qty = _num(p, "sizeTokenAmount", default=None)
        entry = _num(p, "entryPrice", default=0.0) or 0.0
        if qty is None:
            notional = _num(p, "sizeUsd", default=0.0) or 0.0
            qty = notional / entry if entry else 0.0
        liq = _num(p, "liquidationPrice")
        return {"side": side, "qty": abs(qty), "entry": entry,
                "liquidation": liq if liq and liq > 0 else None,
                "unrealized_pnl": _num(p, "pnlUsd", "netCashPnlUsd", default=0.0) or 0.0}

    # ------------------------------------------------------------------ orders

    def _order(self, body: Dict) -> Dict:
        body = {"wallet": self.wallet, "profileIndex": self.profile,
                "underwriter": ARMADA, "priority": 0, **body}
        res = self._request("POST", "/mobile/orders", body=body)
        if not res.get("success"):
            raise AdapterError(res.get("error") or res.get("errorCode")
                               or "Imperial refused the order")
        return res

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        m = self._market(symbol)
        long = side == "long"
        price = self.price(symbol)
        lev = min(float(leverage), float(m.get("maxLeverage") or 1))
        size_usd = int((_dec(qty) * _dec(price) * USD_1E6).to_integral_value(ROUND_DOWN))
        if size_usd <= 0:
            raise NoFillError("the order rounds to zero size")
        collateral = int((_dec(size_usd) / _dec(lev)).to_integral_value(ROUND_DOWN))
        slippage_bps = max(1, min(5000, int(round(max_slippage_pct * 100))))
        entry = {
            "action": ACTION_INCREASE, "orderType": ORDER_MARKET,
            "side": SIDE_LONG if long else SIDE_SHORT,
            "symbol": imperial_symbol(symbol),
            "sizeUsd": size_usd, "collateralAmount": collateral,
            "marketPrice": int((_dec(price) * USD_1E6).to_integral_value()),
            "slippageBps": slippage_bps,
            "triggerCondition": TRIGGER_ABOVE, "triggerPrice": 0,
            "leverage": lev,
        }
        # Imperial's order API takes no client order ID, so a lost reply is settled by the
        # position below, which is read back after every entry anyway. Never sent twice.
        lost = None
        try:
            self._order(entry)
        except AdapterError as e:
            if not orders.ambiguous(e):
                raise
            lost = e
        # A market order either fills or it does not; read the position back as the source of
        # truth rather than trusting a reply field (see the Fortell adapter for why).
        try:
            pos = self._settle(symbol, want_open=True)
        except AdapterError as e:
            if lost is None:
                raise
            raise orders.unknown("Imperial: placing the entry order", lost, e) from lost
        if pos is None or pos["qty"] <= 0:
            if lost is not None:
                raise lost          # no position appeared: not placed, the error stands
            # The venue took the order and no position shows yet. That is not the venue saying
            # nothing filled: a slow account view would send the order again (there is no
            # client order ID to dedupe on). Unknown, never retried; the engine tracks it until
            # the account settles it.
            raise UnknownOrderError("Imperial took the entry but the account does not show a position "
                                    "yet. Whether it filled is unknown: it was not sent again")
        warnings: List[str] = []
        if lev < float(leverage):
            warnings.append(f"leverage capped at {lev:g}x by Imperial for {symbol}")
        stop_id = None
        try:
            stop_res = self._place_stop(symbol, long, stop, pos["qty"])
            stop_id = stop_res.get("orderPda") or "imperial-stop"
        except AdapterError as e:
            # The stop could not be placed: close the position we just opened, then say so. A
            # lost reply counts as not placed too: the close cancels a stop that did land.
            try:
                self.close(symbol)
            except Exception as ce:  # noqa: BLE001 - never report a close that did not happen
                raise ProtectionError(f"opened but could not place the stop-loss ({e}), and closing failed "
                                      f"({ce}): the position is OPEN WITHOUT A STOP. Close it on Imperial",
                                      still_open={"qty": pos["qty"], "price": pos["entry"],
                                                  "order_id": pos.get("positionPda")}) from None
            raise ProtectionError(f"opened but could not place the stop-loss, so the position "
                                  f"was closed again: {e}") from None
        target_id = None
        if target is not None:
            try:
                tp = self._place_stop(symbol, long, target, pos["qty"], take_profit=True)
                target_id = tp.get("orderPda")
            except AdapterError as e:
                warnings.append(f"take-profit not placed: {e}")
        return {"order_id": pos.get("positionPda") or "imperial", "price": pos["entry"],
                "qty": pos["qty"], "stop_order_id": stop_id, "target_order_id": target_id,
                "warnings": warnings}

    def _place_stop(self, symbol: str, long: bool, trigger: float, qty: float,
                    take_profit: bool = False) -> Dict:
        """A reduce-only close order on the venue: full-size decrease that triggers at ``trigger``.

        A stop-loss on a long triggers when price falls (Below); a take-profit on a long when it
        rises (Above); shorts are the mirror."""
        falls = (not take_profit) == long   # long stop / short take-profit trigger as price falls
        price = self.price(symbol)
        return self._order({
            "action": ACTION_DECREASE, "orderType": ORDER_STOP_LIMIT,
            "side": SIDE_LONG if long else SIDE_SHORT,
            "symbol": imperial_symbol(symbol),
            "closeBps": FULL_CLOSE_BPS,
            "triggerPrice": int((_dec(trigger) * ORACLE_1E9).to_integral_value()),
            "triggerCondition": TRIGGER_BELOW if falls else TRIGGER_ABOVE,
            "marketPrice": int((_dec(price) * USD_1E6).to_integral_value()),
            "slippageBps": CLOSE_SLIPPAGE_BPS,
            "sizeUsd": 0,
        })

    def _settle(self, symbol: str, want_open: bool) -> Optional[Dict]:
        """Imperial's position view trails the fill by a moment; wait for it to catch up."""
        pos = None
        for i in range(10):
            pos = self.position(symbol)
            if (pos is not None) == want_open:
                return pos
            if i < 9:
                time.sleep(1.0)
        return pos

    def cleanup(self, symbol: str) -> int:
        """Cancel every resting order (stops and targets) for this market/sub-account."""
        res = self._request("GET", "/orders", {"walletAddress": self.wallet})
        rows = res.get("dataList") if isinstance(res, dict) else None
        name = imperial_symbol(symbol)
        n = 0
        for o in rows or []:
            if not isinstance(o, dict):
                continue
            pda = o.get("orderPda")
            if not pda or str(o.get("asset")) != name:
                continue
            if o.get("profileIndex") not in (None, self.profile):
                continue
            self._request("POST", "/mobile/orders/cancel", body={
                "wallet": self.wallet, "profileIndex": self.profile,
                "orderPda": pda, "cascadeChildren": True})
            n += 1
        return n

    def close(self, symbol: str) -> Dict:
        pos = self.position(symbol)
        if pos is None:
            return {}   # one read: the engine confirms it gone before anything is cancelled
        long = pos["side"] == "long"
        price = self.price(symbol)
        try:
            res = self._order({
                "action": ACTION_DECREASE, "orderType": ORDER_MARKET,
                "side": SIDE_LONG if long else SIDE_SHORT,
                "symbol": imperial_symbol(symbol),
                "closeBps": FULL_CLOSE_BPS,
                "marketPrice": int((_dec(price) * USD_1E6).to_integral_value()),
                "slippageBps": CLOSE_SLIPPAGE_BPS,
                "triggerCondition": TRIGGER_ABOVE, "triggerPrice": 0, "sizeUsd": 0,
            })
        except AdapterError as e:
            # A lost reply: closed if the position is gone, otherwise the error stands
            if not orders.ambiguous(e) or self._settle(symbol, want_open=False) is not None:
                raise
            res = {}
        else:
            if self._settle(symbol, want_open=False) is not None:  # never cancel the stop of an open position
                raise AdapterError(f"the close of {imperial_symbol(symbol)} did not fill; it is still open on "
                                   f"Imperial and its stop-loss was kept")
        self.confirm_closed(symbol)
        self.cleanup(symbol)
        return {"order_id": res.get("positionPda") or res.get("signature") or "imperial-close",
                "price": price, "qty": pos["qty"]}
