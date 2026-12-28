"""An in-memory exchange used by the tests (and handy for trying the flow without keys)."""
import time
from typing import Dict, Optional

from . import BaseAdapter, ProtectionError

BOOK: Dict[str, Dict] = {}  # shared across instances: {"prices": {}, "positions": {}, "orders": [], "balance": x}


def reset(balance: float = 10_000.0, prices: Optional[Dict[str, float]] = None, fail_stop: bool = False) -> Dict:
    BOOK.clear()
    BOOK.update({"balance": balance, "prices": dict(prices or {}), "positions": {}, "orders": [],
                 "fail_stop": fail_stop, "fill_slippage_pct": 0.0, "exit_fills": {}})
    return BOOK


def _live_price(symbol: str) -> float:
    import json
    import urllib.request
    url = f"https://data-api.binance.vision/api/v3/ticker/price?symbol={symbol}"
    with urllib.request.urlopen(url, timeout=10) as r:
        return float(json.loads(r.read())["price"])


class FakeAdapter(BaseAdapter):
    """Pretend exchange: fills at the live Binance price when no test price is set."""
    label = "fake exchange"

    def __init__(self, connection, secret):
        super().__init__(connection, secret)
        if not BOOK:
            reset()

    def market(self, symbol):
        return BOOK.get("markets", {}).get(symbol.upper())

    def liquidation_terms(self, symbol, side, entry, leverage, margin_mode):
        # a test sets BOOK["liquidation_terms"][symbol]; a callable can also raise, as a venue can
        t = BOOK.get("liquidation_terms", {}).get(symbol.upper())
        return t(symbol, side, entry, leverage, margin_mode) if callable(t) else t

    def check(self):
        return {"ok": True, "balance": BOOK["balance"], "currency": "USDT"}

    def balance(self, symbol):
        return BOOK["balance"]

    def free_margin(self, symbol):
        used = sum(p["qty"] * p["entry"] for p in BOOK["positions"].values())
        return BOOK["balance"] - used

    def exit_fills(self, symbol, side, since_ms):
        return BOOK["exit_fills"].get(symbol)

    def journey(self, *a, **k):
        """A test journey, so the optional post-Live hook has something to exercise. Set
        ``BOOK["journey"]`` to a list to return it, to the string "boom" to raise (the reader
        must survive that), or leave it unset for the default of no extra steps."""
        j = BOOK.get("journey")
        if j == "boom":
            from . import AdapterError
            raise AdapterError("the venue refused the journey read")
        return j

    def price(self, symbol):
        return BOOK["prices"].get(symbol) or _live_price(symbol)

    def position(self, symbol):
        return BOOK["positions"].get(symbol)

    def round_qty(self, symbol, qty):
        step = BOOK.get("min_qty", 0.001)
        q = int(qty / step) * step
        return q if q >= step else 0.0

    def open(self, symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct=0.2):
        from . import NoFillError
        if BOOK.get("fill_slippage_pct", 0) > max_slippage_pct:
            raise NoFillError("nothing filled within the allowed slippage")
        if qty * self.price(symbol) > self.free_margin(symbol) * leverage + 1e-6:
            from . import AdapterError
            raise AdapterError('{"code":-2019,"msg":"Margin is insufficient."}')
        p = self.price(symbol)
        BOOK["positions"][symbol] = {"side": side, "qty": qty, "entry": p,
                                     "liquidation": BOOK.get("venue_liquidation", {}).get(symbol), "unrealized_pnl": 0.0}
        BOOK["orders"].append(("open", symbol, side, qty))
        if BOOK.get("fail_stop"):
            self.close(symbol)
            raise ProtectionError("exchange rejected the stop order; position closed")
        BOOK["orders"].append(("stop", symbol, stop))
        return {"order_id": f"o{len(BOOK['orders'])}", "price": p, "qty": qty, "stop_order_id": "s1",
                "target_order_id": "t1" if target else None, "warnings": []}

    def move_stop(self, symbol, side, price, stop_order_id=None):
        from . import AdapterError
        if BOOK.get("fail_move_stop"):
            raise AdapterError("the venue refused to move the stop")
        if symbol not in BOOK["positions"]:
            raise AdapterError(f"no open {symbol} position to move the stop of")
        BOOK["orders"] = [o for o in BOOK["orders"] if not (o[0] == "stop" and o[1] == symbol)]
        BOOK["orders"].append(("stop", symbol, price))
        BOOK.setdefault("moves", []).append((symbol, side, price, stop_order_id))
        return {"stop_order_id": f"s{len(BOOK['moves']) + 1}", "warnings": []}

    def cleanup(self, symbol):
        before = len(BOOK["orders"])
        BOOK["orders"] = [o for o in BOOK["orders"] if not (o[0] in ("stop", "target") and o[1] == symbol)]
        BOOK.setdefault("cleanups", []).append(symbol)
        return before - len(BOOK["orders"])

    def close(self, symbol):
        pos = BOOK["positions"].pop(symbol, None)
        if not pos:
            return {}   # nothing seen: the engine confirms it gone before anything is cancelled
        self.cleanup(symbol)
        BOOK["orders"].append(("close", symbol, pos["qty"]))
        return {"order_id": f"c{len(BOOK['orders'])}", "price": self.price(symbol), "qty": pos["qty"]}


class FakeAccountsAdapter(FakeAdapter):
    """The fake exchange with an account that can change, end, flap or fail to read, for the
    account lifecycle tests: ``BOOK["identity"]`` is what ``account_identity`` returns, and an
    Exception there is raised."""
    label = "fake accounts exchange"

    def open(self, symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct=0.2):
        res = super().open(symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct)
        if "identity_after_open" in BOOK:   # the venue moved between the send and the fill
            BOOK["identity"] = BOOK.pop("identity_after_open")
        return res

    def account_identity(self):
        ident = BOOK.get("identity")
        if isinstance(ident, Exception):
            raise ident
        return {"as_of": time.time(), **ident} if isinstance(ident, dict) else None   # it answers when asked
