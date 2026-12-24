"""Pacifica (https://pacifica.fi) perps, traded from your own Pacifica account on Solana.

How it signs. Pacifica does not sign a Solana transaction per order. Each action is a small
JSON message -- ``{timestamp, expiry_window, type, data}`` -- whose keys are sorted at every
level, dumped to compact JSON, and signed with an ed25519 key; the base58 signature plus the
operation fields are POSTed to Pacifica's REST API (docs: api/signing/implementation). So the
key here signs the adapter's OWN messages, not instructions built by the API, and the one
safety that matters is which messages it is ever allowed to sign.

Keys -- READ THIS. Pacifica lets you create an "API Agent Key" (an *agent wallet*) that signs
on your account's behalf (https://app.pacifica.fi/apikey). This adapter requires one and
REFUSES your main wallet's own key (it compares the key's public address to the account's and
stops if they match). But unlike Phoenix's position authority or a Hyperliquid API wallet, a
Pacifica agent key is NOT limited to trading: Pacifica's own docs say a withdrawal "needs a
proof, including withdrawals that an agent wallet signs". So an agent key stolen from this
computer COULD move funds out of your Pacifica account. Two things reduce that risk and you
should do both: keep only what you are willing to trade in the Pacifica account, and turn on
withdrawal two-factor auth in Pacifica (a stolen key then cannot withdraw without your code).

What this adapter signs. It builds every message itself and will only ever sign an order or a
cancel: ``create_market_order``, ``create_stop_order``, ``set_position_tpsl``, ``cancel_order``,
``cancel_all_orders`` and ``cancel_stop_order``. The single signing chokepoint refuses any
other operation type -- ``withdraw``, ``transfer_funds``, ``create_api_key`` and the rest --
before a byte is signed, so no bug or bad input can make it sign a money move.

Leverage is NOT set per order here (that would need an account-settings signature this adapter
does not make): a position uses whatever leverage you have set for the symbol on Pacifica, and
``open`` says so in a warning.

Symbols: ``BTCUSDT`` and ``BTCUSDC`` mean Pacifica's ``BTC``; names are case sensitive.

Signing is ed25519, which the standard library lacks, so the same ``cryptography`` install the
Phoenix adapter and CCXT use (into a private folder, on first use) is reused here.
"""
import math
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Dict, List, Optional

from dashboard import ratelimit
from dashboard.adapters import AdapterError, BaseAdapter, NoFillError, ProtectionError, UnknownOrderError, orders
# One base58 / signing toolkit, shared with the Phoenix adapter (no second copy to keep right).
from dashboard.adapters.phoenix import Signer, address, b58encode, parse_key, short
from dashboard.providers.pacifica import market as pacifica_symbol

API = "https://api.pacifica.fi"
VENUE = "pacifica"                 # shared back-off record with the price provider
DEFAULT_EXPIRY_MS = 30_000         # Pacifica's own default signature lifetime
MARKETS_TTL = 60.0                 # one /info read serves every market for a minute
PRICES_TTL = 5.0                   # one /info/prices read serves every pair's live price
CLOSE_SLIPPAGE_PCT = 5.0           # getting out matters more than the price
TRIGGER = "mark_price"             # trigger stops/targets on the mark price, not a single trade
SETTLE_POLLS = 10                  # Pacifica confirms a market order after ~200ms
DEFAULT_COOLDOWN = 60.0

#: The only operation types this adapter will ever sign. Everything else -- especially
#: ``withdraw`` and ``transfer_funds`` -- is refused at the signing chokepoint below.
ALLOWED_OPS = {"create_market_order", "create_stop_order", "set_position_tpsl",
               "cancel_order", "cancel_all_orders", "cancel_stop_order"}

_CLIENT_NS = uuid.UUID("0a51c1fa-0000-4000-8000-000000000001")   # fixed, so retries reuse an id


def _dec(v) -> Decimal:
    return Decimal(str(v))


def _step(value, step, up: bool = False) -> Decimal:
    """Round ``value`` to a whole multiple of ``step`` (a tick or a lot); down by default."""
    v, s = _dec(value), _dec(step)
    if s <= 0:
        return v
    q = (v / s).to_integral_value(ROUND_CEILING if up else ROUND_FLOOR)
    return q * s


def _fmt(value) -> str:
    """A plain decimal string (never scientific), the form Pacifica's API expects."""
    return format(_dec(value).normalize(), "f")


def _sort(v):
    """Pacifica signs keys sorted alphabetically at every level (docs: signing/implementation)."""
    if isinstance(v, dict):
        return {k: _sort(v[k]) for k in sorted(v)}
    if isinstance(v, list):
        return [_sort(x) for x in v]
    return v


def _canonical(message: Dict) -> bytes:
    import json
    return json.dumps(_sort(message), separators=(",", ":")).encode("utf-8")


def _client_id(*parts) -> str:
    return str(uuid.uuid5(_CLIENT_NS, "|".join(str(p) for p in parts)))


class Adapter(BaseAdapter):
    label = "Pacifica"

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.account = address((secret.get("api_key") or "").strip())      # your main wallet address
        if not (secret.get("secret") or "").strip():
            raise AdapterError("Pacifica needs the private key of an API Agent Key (an 'agent wallet'): "
                               "create one at https://app.pacifica.fi/apikey")
        signer = Signer(*parse_key(secret["secret"]))
        self.agent = b58encode(signer.public)
        if self.agent == self.account:
            raise AdapterError("that is your main wallet's own key, which can also withdraw. Create a "
                               "separate API Agent Key at https://app.pacifica.fi/apikey and use its "
                               "private key here")
        self._signer = signer
        self.secret = {"api_key": self.account}      # the key lives in the signer, nowhere else
        self._markets: Dict[str, Dict] = {}
        self._markets_at = 0.0
        self._prices: Dict[str, Dict] = {}
        self._prices_at = 0.0
        self._sleep = time.sleep

    # ------------------------------------------------------------------ transport

    def _api(self, method: str, path: str, params: Optional[Dict] = None, body: Optional[Dict] = None):
        import json
        until = ratelimit.blocked_until(VENUE)
        if until:
            raise AdapterError(f"Pacifica has rate-limited this IP until {ratelimit.until_text(until)}; "
                               f"not calling it until then")
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Content-Type": "application/json", "User-Agent": "opentradingagents/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            raw = e.read() or b""
            if e.code == 429:
                secs = ratelimit.retry_after_seconds(raw, getattr(e, "headers", None)) or DEFAULT_COOLDOWN
                until = ratelimit.record(VENUE, secs)
                raise AdapterError(f"Pacifica has rate-limited this IP until {ratelimit.until_text(until)}; "
                                   f"not calling it until then") from None
            detail = raw.decode(errors="replace")[:300]
            # marked so an order whose reply was lost (a 5xx) is never read as refused
            raise orders.mark(AdapterError(f"Pacifica {method} {path} failed ({e.code}): {detail}"), e) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise orders.mark(AdapterError(f"Pacifica {method} {path} failed: {getattr(e, 'reason', e)}"), e) from None
        if isinstance(out, dict) and out.get("error"):
            raise AdapterError(f"Pacifica {path}: {out.get('error')} (code {out.get('code')})")
        return out

    def _signed_post(self, op_type: str, path: str, data: Dict, what: str):
        """The ONE place a Pacifica message is signed. It refuses any operation type that is
        not an order or a cancel, so a withdraw or transfer can never be signed from here."""
        if op_type not in ALLOWED_OPS:
            raise AdapterError(f"refused to sign a {op_type!r} operation: this adapter only ever signs "
                               f"orders and cancels, never account changes or money moves. Nothing was sent")
        ts = int(time.time() * 1000)
        message = {"timestamp": ts, "expiry_window": DEFAULT_EXPIRY_MS, "type": op_type, "data": data}
        signature = b58encode(self._signer.sign(_canonical(message)))
        body = {"account": self.account, "agent_wallet": self.agent, "signature": signature,
                "timestamp": ts, "expiry_window": DEFAULT_EXPIRY_MS, **data}
        return self._api("POST", path, body=body)

    # ------------------------------------------------------------------ reads

    def _market(self, symbol: str) -> Dict:
        name = pacifica_symbol(symbol)
        if time.time() - self._markets_at > MARKETS_TTL or name not in self._markets:
            res = self._api("GET", "/api/v1/info")
            rows = res.get("data") if isinstance(res, dict) else None
            if not isinstance(rows, list):
                raise AdapterError("Pacifica /api/v1/info did not return a market list; the API shape "
                                   "may have changed")
            self._markets = {m["symbol"]: m for m in rows if m.get("symbol")}
            self._markets_at = time.time()
        m = self._markets.get(name)
        if not m:
            known = ", ".join(sorted(self._markets)[:8])
            raise AdapterError(f"{symbol} is not a Pacifica market ({name}). Known markets start: {known}")
        return m

    def _price_all(self) -> Dict[str, Dict]:
        if time.time() - self._prices_at > PRICES_TTL or not self._prices:
            res = self._api("GET", "/api/v1/info/prices")
            rows = res.get("data") if isinstance(res, dict) else None
            self._prices = {r["symbol"]: r for r in (rows or []) if r.get("symbol")}
            self._prices_at = time.time()
        return self._prices

    def _account(self) -> Dict:
        res = self._api("GET", "/api/v1/account", {"account": self.account})
        data = res.get("data") if isinstance(res, dict) else None
        if not isinstance(data, dict):
            raise AdapterError(f"no Pacifica account for wallet {short(self.account)}. Open one and "
                               f"deposit on pacifica.fi first")
        return data

    def _positions(self) -> List[Dict]:
        res = self._api("GET", "/api/v1/positions", {"account": self.account})
        return (res.get("data") if isinstance(res, dict) else None) or []

    def _open_orders(self, symbol: str) -> List[Dict]:
        name = pacifica_symbol(symbol)
        res = self._api("GET", "/api/v1/orders", {"account": self.account})
        return [o for o in ((res.get("data") if isinstance(res, dict) else None) or [])
                if o.get("symbol") == name]

    def _num(self, row: Dict, *keys) -> Optional[float]:
        for k in keys:
            v = row.get(k)
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, str):
                try:
                    return float(v)
                except ValueError:
                    pass
        return None

    # ------------------------------------------------------------------ account

    def check(self) -> Dict:
        acct = self._account()
        equity = self._num(acct, "account_equity", "balance") or 0.0
        return {"ok": True, "balance": equity, "currency": "USDC",
                "account": f"wallet {short(self.account)} · agent key {short(self.agent)}",
                "warning": "a Pacifica agent key can also withdraw; turn on withdrawal 2FA and keep "
                           "only trading funds in this account"}

    def balance(self, symbol: str) -> float:
        """The account's equity. Raises when the reply has none: never the plain balance (it
        leaves out open P&L) and never 0."""
        v = self._num(self._account(), "account_equity")
        if v is None or not math.isfinite(v):
            raise AdapterError("the account reply has no readable account_equity, so the balance is unknown")
        return v

    def free_margin(self, symbol: str) -> float:
        return max(self._num(self._account(), "available_to_spend") or 0.0, 0.0)

    def market(self, symbol: str) -> Optional[Dict]:
        m = self._market(symbol)
        return {"base": m.get("symbol"), "quote": "USDC", "kind": "perp",
                "tick": self._num(m, "tick_size"), "lot": self._num(m, "lot_size"),
                "min_notional": self._num(m, "min_order_size"),
                "max_leverage": self._num(m, "max_leverage")}

    def price(self, symbol: str) -> float:
        name = pacifica_symbol(symbol)
        r = self._price_all().get(name)
        px = (r or {}).get("mark")
        if px is None:
            raise AdapterError(f"Pacifica has no mark price for {name} right now")
        return float(px)

    # ------------------------------------------------------------------ sizing

    def round_qty(self, symbol: str, qty: float) -> float:
        m = self._market(symbol)
        q = _step(max(qty, 0.0), m["lot_size"])
        if q <= 0:
            return 0.0
        min_usd = self._num(m, "min_order_size") or 0.0
        try:
            if float(q) * self.price(symbol) < min_usd:
                return 0.0
        except AdapterError:
            pass                                      # price unknown: let the venue judge the minimum
        return float(q)

    # ------------------------------------------------------------------ positions

    def _find(self, symbol: str, positions: Optional[List[Dict]] = None) -> Optional[Dict]:
        name = pacifica_symbol(symbol)
        for p in (positions if positions is not None else self._positions()):
            if p.get("symbol") == name and (self._num(p, "amount") or 0.0) != 0.0:
                return p
        return None

    def position(self, symbol: str) -> Optional[Dict]:
        p = self._find(symbol)
        if p is None:
            return None
        qty = abs(self._num(p, "amount") or 0.0)
        entry = self._num(p, "entry_price") or 0.0
        side = "long" if str(p.get("side")) == "bid" else "short"
        liq = self._num(p, "liquidation_price")
        try:
            pnl = (self.price(symbol) - entry) * qty * (1 if side == "long" else -1)
        except AdapterError:
            pnl = 0.0
        return {"side": side, "qty": qty, "entry": entry,
                "liquidation": liq if liq and liq > 0 else None, "unrealized_pnl": pnl}

    def exit_fills(self, symbol: str, side: str, since_ms: int) -> Optional[Dict]:
        """Pacifica's own record of the fills that CLOSED a ``side`` position since ``since_ms``.
        Pacifica reports a per-fill ``pnl`` (after fees and funding), so that is passed through."""
        name = pacifica_symbol(symbol)
        res = self._api("GET", "/api/v1/trades/history",
                        {"account": self.account, "symbol": name, "start_time": int(since_ms), "limit": 100})
        rows = (res.get("data") if isinstance(res, dict) else None) or []
        want = "close_long" if side == "long" else "close_short"
        qty = notional = fee = net = 0.0
        has_net = False
        for r in rows:
            if str(r.get("side")) != want:
                continue
            px = self._num(r, "entry_price", "price")
            q = self._num(r, "amount")
            if px is None or q is None:
                continue
            q = abs(q)
            qty += q
            notional += q * px
            fee += self._num(r, "fee") or 0.0
            n = self._num(r, "pnl")
            if n is not None:
                net += n
                has_net = True
        if qty <= 0:
            return None
        out = {"price": notional / qty, "qty": qty, "fee": round(fee, 6)}
        if has_net:
            out["pnl"] = round(net, 6)
        return out

    # ------------------------------------------------------------------ orders

    def _settle(self, symbol: str, want_open: bool) -> Optional[Dict]:
        """Wait for Pacifica's position view to catch up with a market order (~200ms)."""
        p = None
        for i in range(SETTLE_POLLS):
            p = self._find(symbol)
            if (p is not None) == want_open:
                return p
            if i < SETTLE_POLLS - 1:
                self._sleep(0.3)
        return p

    def _has_stop(self, symbol: str, long: bool) -> bool:
        """A reduce-only stop order resting on the venue that would close THIS position."""
        close_side = "ask" if long else "bid"
        for o in self._open_orders(symbol):
            otype = str(o.get("order_type") or "")
            if "stop" in otype and o.get("reduce_only") and str(o.get("side")) == close_side:
                return True
        return False

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        m = self._market(symbol)
        name = pacifica_symbol(symbol)
        if self._find(symbol) is not None:
            raise AdapterError(f"there is already a Pacifica position in {name}; close it first so this "
                               f"one is not added to it")
        amount = _step(qty, m["lot_size"])
        if amount <= 0:
            raise NoFillError(f"{qty} is less than one Pacifica lot of {name}")
        long = side == "long"
        slip = max(0.01, float(max_slippage_pct))
        data = {"symbol": name, "amount": _fmt(amount), "side": "bid" if long else "ask",
                "slippage_percent": _fmt(slip), "reduce_only": False,
                "client_order_id": _client_id("open", name, side, _fmt(amount), _fmt(stop)),
                "stop_loss": {"stop_price": _fmt(_step(stop, m["tick_size"])), "trigger_price_type": TRIGGER}}
        if target is not None:
            data["take_profit"] = {"stop_price": _fmt(_step(target, m["tick_size"])),
                                   "trigger_price_type": TRIGGER}
        lost = None
        try:
            self._signed_post("create_market_order", "/api/v1/orders/create_market", data, "entry")
        except AdapterError as e:
            if not orders.ambiguous(e):
                raise                 # the venue refused it: nothing was placed
            lost = e                  # sent, reply lost: the position read below settles it
        # The account is what counts, never the reply: confirm the position by reading it back.
        # A read that does not show it (yet), or fails, is not the venue saying nothing filled:
        # that would send the order again. Unknown, never retried; the engine tracks it.
        try:
            p = self._settle(symbol, want_open=True)
        except AdapterError as e:
            raise UnknownOrderError(f"Pacifica: the {name} entry was sent{f' (reply lost: {lost})' if lost else ''} "
                                    f"but the position could not be read ({e}). It may be live: it was not "
                                    f"sent again", order_id=data["client_order_id"]) from e
        if p is None:
            raise UnknownOrderError(f"Pacifica: the {name} entry was sent{f' (reply lost: {lost})' if lost else ''} "
                                    f"but the account does not show a position yet. Whether it filled is "
                                    f"unknown: it was not sent again", order_id=data["client_order_id"])
        pos = self.position(symbol)
        warnings = ["Pacifica uses the leverage you set for this market; it is not set per order here"]
        if margin_mode == "cross" and m.get("isolated_only"):
            warnings.append(f"{name} is isolated-only on Pacifica")
        got = _step(pos["qty"], m["lot_size"])
        if got < amount:
            warnings.append(f"part fill: {float(got):g} of {float(amount):g}")
        if not self._has_stop(symbol, long):
            self._place_stop(symbol, long, stop, {"qty": pos["qty"], "price": pos["entry"],   # raises
                                                  "order_id": data["client_order_id"]})  # if not placed
        # the take-profit is best-effort (it rides on the entry); the stop is the one that must be there
        return {"order_id": data["client_order_id"], "price": pos["entry"], "qty": pos["qty"],
                "stop_order_id": f"pacifica-sl-{name}",
                "target_order_id": f"pacifica-tp-{name}" if target is not None else None,
                "warnings": warnings}

    def _place_stop(self, symbol: str, long: bool, stop: float, filled: Optional[Dict] = None) -> None:
        """Place the stop alone if the entry did not carry it. If it still cannot be placed,
        close the position: it must never stay open without a stop on the venue. ``filled``
        (qty, price, order_id) is what the error carries if that close fails too."""
        m = self._market(symbol)
        name = pacifica_symbol(symbol)
        err = None
        try:
            data = {"symbol": name, "side": "ask" if long else "bid", "reduce_only": True,
                    "stop_order": {"stop_price": _fmt(_step(stop, m["tick_size"])),
                                   "trigger_price_type": TRIGGER,
                                   "client_order_id": _client_id("stop", name, _fmt(stop))}}
            self._signed_post("create_stop_order", "/api/v1/orders/stop/create", data, "stop-loss")
        except AdapterError as e:
            err = e
        for i in range(1 if err else SETTLE_POLLS):
            if self._has_stop(symbol, long):
                return
            if i < SETTLE_POLLS - 1 and not err:
                self._sleep(0.3)
        why = f" ({err})" if err else ""
        try:
            self.close(symbol)
        except Exception as e:  # noqa: BLE001 - never report a close that did not happen
            raise ProtectionError(f"Pacifica did not take the stop-loss{why}, and closing failed ({e}): the "
                                  f"position is OPEN WITHOUT A STOP. Close it on pacifica.fi",
                                  still_open=filled or {}) from None
        raise ProtectionError(f"Pacifica did not take the stop-loss{why}; the position was closed")

    def cleanup(self, symbol: str) -> int:
        """Cancel every resting order on this symbol, including stop orders, so no stop or
        target is left behind to hit a future position."""
        name = pacifica_symbol(symbol)
        n = 0
        # resting (non-stop) orders in one call
        res = self._signed_post("cancel_all_orders", "/api/v1/orders/cancel_all",
                                {"all_symbols": False, "exclude_reduce_only": False, "symbol": name}, "cancel")
        n += int((res or {}).get("cancelled_count") or 0) if isinstance(res, dict) else 0
        # stop orders may be counted apart from ordinary orders: cancel each by id as well
        for o in self._open_orders(symbol):
            if "stop" in str(o.get("order_type") or "") and o.get("order_id") is not None:
                try:
                    self._signed_post("cancel_stop_order", "/api/v1/orders/stop/cancel",
                                      {"symbol": name, "order_id": o["order_id"]}, "cancel")
                    n += 1
                except AdapterError:
                    pass                               # already gone, or cancelled by cancel_all above
        return n

    def close(self, symbol: str) -> Dict:
        p = self._find(symbol)
        if p is None:
            return {}   # one read: the engine confirms it gone before anything is cancelled
        m = self._market(symbol)
        name = pacifica_symbol(symbol)
        long = str(p.get("side")) == "bid"
        amount = _step(abs(self._num(p, "amount") or 0.0), m["lot_size"])
        data = {"symbol": name, "amount": _fmt(amount), "side": "ask" if long else "bid",
                "slippage_percent": _fmt(CLOSE_SLIPPAGE_PCT), "reduce_only": True,
                "client_order_id": _client_id("close", name, int(time.time() // 60))}
        self._signed_post("create_market_order", "/api/v1/orders/create_market", data, "close")
        if self._settle(symbol, want_open=False) is not None:
            raise AdapterError(f"the close of {name} did not fully fill; it is still open on Pacifica")
        self.confirm_closed(symbol, lambda: self._find(symbol))
        self.cleanup(symbol)
        return {"order_id": data["client_order_id"], "price": self.price(symbol), "qty": float(amount)}
