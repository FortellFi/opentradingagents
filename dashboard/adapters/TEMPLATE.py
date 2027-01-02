"""Template for a LOCAL adapter: connect opentradingagents to a broker CCXT does not cover.

1. Copy this file to ~/.opentradingagents/adapters/<name>.py  (it stays on your machine).
2. Fill in the methods using your broker's official API or SDK.
3. In the dashboard: Connections -> Connect on any venue -> More -> Your own -> <name>.
Your keys stay on your computer (the macOS Keychain, or a file in your user folder on Windows and
Linux) and are passed to __init__ as ``secret``.
"""
from dashboard.adapters import BaseAdapter, ProtectionError  # noqa: F401


class Adapter(BaseAdapter):
    label = "My broker"

    def check(self):
        # e.g. call the broker's account endpoint with self.secret["api_key"]
        return {"ok": True, "balance": 0.0, "currency": "USD"}

    def balance(self, symbol):
        raise NotImplementedError

    def price(self, symbol):
        raise NotImplementedError

    def position(self, symbol):
        raise NotImplementedError  # return None or {"side","qty","entry","liquidation","unrealized_pnl"}

    def round_qty(self, symbol, qty):
        raise NotImplementedError

    def free_margin(self, symbol):
        raise NotImplementedError  # margin still available for new positions

    # Optional: max_notional(symbol, free, leverage, max_slippage_pct) -> the largest position
    # value free margin can open. The default keeps 5% back; override it if your broker's rule
    # (fees, reserves) is known exactly.

    def exit_fills(self, symbol, side, since_ms):
        return None  # optional: {"price", "qty", "fee"} of the fills that closed the position

    def open(self, symbol, side, qty, stop, target, leverage, margin_mode, max_slippage_pct=0.2):
        # 1. entry that fills only within max_slippage_pct of the current price (else NoFillError)
        # 2. stop-loss order AT THE BROKER (reduce-only) for the filled qty  3. optional target
        # If the stop fails: close the position, then raise ProtectionError(...)
        # Optional: when the broker surely placed nothing, say so, and the engine tries the entry again
        # later or asks you instead of dropping it. Put what comes before the order under
        # ``with before_send():``; for a named refusal, ``raise not_placed(AdapterError("..."))``.
        raise NotImplementedError

    def cleanup(self, symbol):
        # cancel ALL open orders for symbol, including stop/target (conditional) orders; return count
        raise NotImplementedError

    def close(self, symbol):
        # close at market (reduce-only), confirm the position is gone (then self.confirm_closed(symbol)
        # for one more fresh read), ONLY THEN cleanup(symbol). If the close is refused or leaves the
        # position open, raise AdapterError and keep the stop. If the read before the close does not
        # show the position, return {} and cancel NOTHING: the engine confirms it gone first.
        raise NotImplementedError

    # Optional: move_stop(symbol, side, price, stop_order_id=None) -> {"stop_order_id", "warnings"}
    # moves the stop AT THE BROKER, for strategies with a trailing stop. Place the new stop before
    # cancelling the old one; raise AdapterError if it could not be moved. Leave it out and a
    # strategy that trails its stop is refused on this adapter.
