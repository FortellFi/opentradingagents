"""The adapter standard: how opentradingagents talks to any exchange or broker.

opentradingagents ships ONE adapter, a thin wrapper over CCXT (``ccxt_connector``), which covers
the futures markets of ~60 crypto exchanges. For anything else, write a local adapter:
drop ``~/.opentradingagents/adapters/<name>.py`` defining ``class Adapter(BaseAdapter)``. See
``adapters/TEMPLATE.py`` in the repo.

Symbols are opentradingagents symbols such as ``BTCUSDT``. Quantities are in the base asset
(BTC), never in exchange contracts; the adapter converts.
"""
import importlib.util
import math
import re
import time
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional

from .. import state


#: Venues we talk to directly, shown in the dashboard next to the CCXT exchanges.
NATIVE_EXCHANGES = [{
    "id": "fortell", "kind": "fortell", "name": "Fortell",
    "testnet": True, "fixed_testnet": True, "no_secret": True,
    "practice": "evaluation", "practice_name": "Evaluation",
    "practice_keys_url": "https://fortell.finance/developers/authentication",
    "stop_orders": True, "needs_password": False,
    "note": "Paper evaluation account with real Phoenix fills. Funded accounts need you to "
            "sign every order in your wallet, so they cannot be traded automatically.",
}, {
    "id": "phoenix", "kind": "phoenix", "name": "Phoenix",
    "testnet": False, "fixed_testnet": True, "no_secret": False,
    "practice": None, "practice_name": None,
    "stop_orders": True, "needs_password": False,
    "note": "Real money, your own Phoenix account on Solana. Trades with a separate trading "
            "wallet set as the account's position authority, which cannot withdraw.",
}, {
    "id": "pacifica", "kind": "pacifica", "name": "Pacifica",
    "testnet": False, "fixed_testnet": True, "no_secret": False,
    "practice": None, "practice_name": None,
    "stop_orders": True, "needs_password": False,
    "note": "Real money, your own Pacifica account on Solana. Trades with an API Agent Key. "
            "Unlike Phoenix, a Pacifica agent key can also withdraw, so turn on withdrawal 2FA "
            "and keep only trading funds in the account.",
}, {
    "id": "imperial", "kind": "imperial", "name": "Imperial",
    "testnet": False, "fixed_testnet": True, "no_secret": False,
    "practice": None, "practice_name": None,
    "stop_orders": True, "needs_password": False,
    "note": "Real money, your own Imperial perps account on Solana. Trades with a signer-delegate "
            "key, registered on your account, which can trade but cannot withdraw.",
}, {
    "id": "bullet", "kind": "bullet", "name": "Bullet",
    "testnet": False, "fixed_testnet": True, "no_secret": False,
    "practice": None, "practice_name": None,
    "stop_orders": True, "needs_password": False,
    "note": "Real money, your own Bullet account on Solana (gated mainnet: needs an access code). "
            "Trades with a delegate key, registered on your account, which can trade but cannot "
            "withdraw.",
}, {
    "id": "jupiter-perps", "kind": "jupiter_perps", "name": "Jupiter Perps",
    "testnet": False, "fixed_testnet": True, "no_secret": False,
    "practice": None, "practice_name": None,
    "stop_orders": True, "needs_password": False,
    "note": "Real money, a dedicated trading wallet on Solana (SOL, ETH, BTC perps). Jupiter has "
            "no withdraw-proof key, so this wallet should hold only money you will trade here. "
            "Stops are keeper-run and best-effort, not guaranteed.",
}]


#: The states a journey step may be in, mirroring the main path's own words.
JOURNEY_STATES = ("done", "now", "next", "blocked")
#: Caps on what an adapter (or a catalog entry) may hand back for the optional post-Live steps
#: and goal chips. The core draws only what the venue returns, so these keep a buggy or hostile
#: adapter from bloating a page or smuggling a control character into it.
_JOURNEY_MAX_STEPS = 8
_GOALS_MAX = 6


def _clean_str(v: Any, cap: int) -> str:
    """A short, single-line, printable string: control characters dropped, trimmed, capped."""
    s = "" if v is None else str(v)
    s = "".join(ch for ch in s if ch >= " " or ch == " ")
    return s[:cap].strip()


def sanitize_journey(value: Any) -> Optional[List[Dict]]:
    """Validate and cap what ``BaseAdapter.journey`` returned. Returns a clean list of steps, or
    ``None`` when there is nothing usable -- a bad value hides the extra steps and nothing else,
    so a broken adapter can never take the page down with it. Each kept step is
    ``{"id","name","state","says"}`` with safe, capped strings and a known state."""
    if not isinstance(value, list):
        return None
    out = []
    for raw in value[:_JOURNEY_MAX_STEPS]:
        if not isinstance(raw, dict):
            continue
        name = _clean_str(raw.get("name"), 60)
        if not name:
            continue
        state_ = raw.get("state")
        out.append({
            "id": _clean_str(raw.get("id"), 40) or name.lower().replace(" ", "-")[:40],
            "name": name,
            "state": state_ if state_ in JOURNEY_STATES else "next",
            "says": _clean_str(raw.get("says"), 160),
        })
    return out or None


def sanitize_goals(value: Any) -> Optional[List[Dict]]:
    """Validate and cap an exchange catalog entry's optional ``goals`` chips. Returns a clean
    list of ``{"label","example","kind"}`` or ``None``. ``kind`` is kept only when it is one of
    ``state.GOAL_KINDS``; the example text is treated as data and capped like a typed goal."""
    if not isinstance(value, list):
        return None
    out = []
    for raw in value[:_GOALS_MAX]:
        if not isinstance(raw, dict):
            continue
        label = _clean_str(raw.get("label"), 48)
        example = _clean_str(raw.get("example"), state.GOAL_MAX_LEN)
        if not (label and example):
            continue
        kind = raw.get("kind")
        out.append({"label": label, "example": example,
                    "kind": kind if kind in state.GOAL_KINDS else None})
    return out or None


def catalog_goals_for_kind(kind: Any) -> Optional[List[Dict]]:
    """The optional goal chips a native exchange's catalog entry carries, sanitised. These fill
    the goal box with venue-specific examples when that exchange is picked or connected. No real
    venue populates ``goals`` yet; a later change will, which is why this reads a per-entry key
    rather than hard-coding anything."""
    for e in NATIVE_EXCHANGES:
        if e.get("kind") == kind:
            return sanitize_goals(e.get("goals"))
    return None


class AdapterError(RuntimeError):
    pass


class NoFillError(AdapterError):
    """The venue said plainly that nothing filled: no position was opened. The engine retries
    it with a new order, so never raise it on a guess: an account read that shows nothing yet,
    or a send whose reply was lost, is not the venue saying nothing filled. Raise
    ``UnknownOrderError`` for those."""


def not_placed(e: AdapterError, passing: Optional[bool] = None) -> AdapterError:
    """Mark ``e``, a failed entry, as CERTAIN to have placed no order, and return it: the venue
    answered this very order with a named refusal, or ``open`` failed before it sent anything
    (``before_send``). Only then does the engine try the entry again or ask the user
    (dashboard/entry_retry.py). An error without the mark means "not known": the order might have
    gone through, and the engine never sends it again. So never mark on a guess: a lost reply that
    later lookups deny is not certain.

    ``passing``: True when the venue's own answer says the fault goes away on its own (try again),
    False when a person should decide (ask), None to go by what caused it."""
    e.not_placed = True
    if passing is not None:
        e.passing = passing
    return e


def surely_not_placed(e: BaseException) -> bool:
    return getattr(e, "__dict__", {}).get("not_placed") is True


@contextmanager
def before_send() -> Iterator[None]:
    """Around what ``open`` does before its entry order goes out: whatever fails in here surely
    placed nothing."""
    try:
        yield
    except AdapterError as e:
        not_placed(e)
        raise
    except Exception as e:  # noqa: BLE001 - a library's own error
        raise not_placed(AdapterError(str(e) or type(e).__name__)) from e


class ProtectionError(AdapterError):
    """The stop-loss could not be placed, so the adapter tried to close the position. When
    that close worked, ``still_open`` is None. When it failed too, the position is OPEN WITHOUT
    A STOP and ``still_open`` says what filled: {"qty", "price", "order_id"}. The engine then
    keeps it on its books, marked for closing, and tells the user plainly."""

    def __init__(self, message: str, still_open: Optional[Dict] = None):
        super().__init__(message)
        self.still_open = still_open


#: Why a position closed, in words every venue maps its own record to (``exit_fills``):
#: a stop-loss, a take-profit or a trailing stop fired on the venue; this app closed it;
#: the venue itself closed it (liquidation, an auto-close or a loss rail); or it was closed
#: somewhere else (by hand, or by another agent on the same account).
CLOSE_REASONS = ("stop_loss", "take_profit", "trailing_stop", "app", "system", "elsewhere")
class UnknownOrderError(AdapterError):
    """An order was sent and whether it was carried out is unknown: its reply was lost and the
    venue could not be asked, or the account read afterwards did not show the position yet. It
    may be live (an entry: perhaps with no stop). Never retried. For an entry the engine books
    a provisional position that reconcile, exits and the kill switch cover until the venue
    settles it. ``order_id`` is the client order ID it was sent with, when there is one."""

    def __init__(self, message: str = "", order_id: Optional[str] = None):
        super().__init__(message)
        self.order_id = order_id


def _finite(v: Any) -> Optional[float]:
    """``float(v)`` when it is a real finite number, else None. Never raises."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def clean_orders(entries: Any) -> Optional[List[Dict]]:
    """Normalise a venue's resting stop/take-profit orders for ``position()["orders"]``.

    DISPLAY ONLY. The ``"orders"`` key feeds the dashboard, never the money logic (reconcile and
    the loss floor read ``position()`` for ``side``/``qty``/``entry``/``stop``, not this). So this
    must never raise and never touch any other field: an adapter builds a plain list of
    ``{"kind","trigger","qty","order_id","status"}`` dicts from data its read already has, wraps the
    build in ``try/except`` so a malformed blob simply leaves the key off, and passes the list here.

    Returns a cleaned list, keeping every entry the venue listed:
    - an entry that is not a dict makes the whole list unknown (``None``): it could be the stop, and
      dropping it would let the page say that the venue holds none;
    - a bad number (missing, NaN, infinite, not a number) becomes ``None`` on that field, the
      entry is kept, so a stop is never silently dropped for one odd value;
    - ``kind``/``order_id``/``status`` are coerced to ``str`` or left ``None``; an unknown status
      word is passed through unchanged for the dashboard to label, never called active here.

    Returns ``None`` when ``entries`` is not a list or holds a row that cannot be read, so the caller can leave ``"orders"`` off,
    which the dashboard reads as "we do not know, use our own record"."""
    if not isinstance(entries, list):
        return None
    out: List[Dict] = []
    for e in entries:
        if not isinstance(e, dict):
            return None   # a row we cannot read could be the stop: say "we do not know", not "no stop"
        kind = e.get("kind")
        status = e.get("status")
        oid = e.get("order_id")
        out.append({
            "kind": str(kind) if kind is not None else None,
            "trigger": _finite(e.get("trigger")),
            "qty": _finite(e.get("qty")),
            "order_id": str(oid) if oid is not None else None,
            "status": str(status) if status is not None else None,
        })
    return out


class BaseAdapter:
    #: shown in the dashboard
    label = "adapter"
    #: Whether the account holds several currencies, so ``balance("")`` must be told which one
    #: the loss floor's baseline was measured in (``baseline_currency`` on the connection).
    BALANCE_NEEDS_CURRENCY = False
    #: seconds between checks that an open position is still open (its stop or target may
    #: have fired). A venue that runs stops on its own server and counts every call against
    #: a budget can ask for less often; the user's ``execution.reconcile_seconds`` overrides.
    reconcile_every = 15.0
    #: After a close order the adapter saw the position gone: one more fresh read, this many
    #: seconds later, must agree before any stop or target is cancelled (``confirm_closed``).
    ABSENT_GAP_SECONDS = 2.0
    #: True when ``exit_fills`` lists every deal that closed a position soon after it closes.
    #: Then a position the reads stop showing is booked closed only once its deal is listed, or
    #: after ``MISS_PROTECTED_MAX_SECONDS`` (``Trader._confirm_missing``).
    LISTS_DEALS = False
    #: The price source whose order book this adapter's orders fill against (``orderbook.py``),
    #: or None: then the book check says there is no order book for this venue and changes
    #: nothing. ``book_market`` maps a symbol to that source's own market name.
    BOOK_SOURCE: Optional[str] = None

    @classmethod
    def book_market(cls, symbol: str) -> str:
        """The market name ``BOOK_SOURCE`` uses for ``symbol`` (no network, no keys)."""
        return str(symbol or "")

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        self.connection = connection
        self.secret = secret

    # ---- account
    def check(self) -> Dict:
        """Verify the keys work. Return {"ok": True, "balance": float, "currency": "USDT", ...}."""
        raise NotImplementedError

    def balance(self, symbol: str) -> float:
        """Account equity (total) for ``symbol``'s quote currency. Used for risk per trade."""
        raise NotImplementedError

    def free_margin(self, symbol: str) -> float:
        """Margin still free for new positions. Caps position size. Defaults to balance()."""
        return self.balance(symbol)

    def max_notional(self, symbol: str, free: float, leverage: float, max_slippage_pct: float) -> float:
        """The largest position value, in the quote currency at today's price, that ``free``
        margin can open at ``leverage``. Caps position size before rounding.

        Most exchanges do not publish what they hold back for fees and their own margin
        buffers, so the default keeps 5% in reserve. A venue whose rule is known overrides
        this with the exact figure, so the account is not left 5% under-used."""
        return max(free, 0.0) * leverage * 0.95

    def market(self, symbol: str) -> Optional[Dict]:
        """What this symbol IS on this venue, as a plain dict; None when unknown.
        {"base","quote","kind","tick","lot","min_notional","max_leverage","expires_at"}
        ``kind`` is one of markets.KINDS - it decides whether leverage and a margin mode
        even apply. See ``markets.from_dict``."""
        return None

    def liquidation_terms(self, symbol: str, side: str, entry: float, leverage: float,
                          margin_mode: str) -> Optional[Dict]:
        """What this venue can tell about where a NEW position would be liquidated, before it
        is opened, so an entry whose stop would come after the liquidation is refused
        (``dashboard/liquidation.py``). OPTIONAL: None (the default) means this adapter cannot
        tell, and the entry is then checked on the formula alone, or not checked at all.

        Return one of, from data the adapter already reads (never a guessed venue rule):
          {"liquidation": price}               the venue's own figure for this entry
          {"maintenance_margin_rate": 0.005}   a fraction of the position value, for this
                                               market and this size; add a closing fee to it
        with an optional "source" in plain words. A venue's figure must not be farther from
        the entry than the real one: when in doubt, return None."""
        return None

    def loss_room(self) -> Optional[float]:
        """How much more this account may lose before the EXCHANGE closes it and stops it
        trading (a prop-firm drawdown rail, a margin floor). None when there is no such
        line, which is the normal case on a plain exchange account."""
        return None

    def account_summary(self, symbol: Optional[str] = None) -> Optional[Dict]:
        """A plain description of the account this connection trades, for the dashboard to
        suggest limits from after a connection succeeds: how big it is, how much it may
        still lose, any per-position ceiling the venue imposes, and how long it has left.

        OPTIONAL. The generic default here reads only what every adapter already
        exposes -- the balance and, if there is one, the loss room -- and leaves the rest
        None. That is the "suggestion" building block other venues get. A venue that knows
        more about its accounts (a prop evaluation with a drawdown rail and a per-position
        cap) overrides this and fills those fields in.

        Returns one dict, or None when even the balance cannot be read::

            {"label": str,                 # what to call this account to the user
             "equity_usd": float | None,   # what it is worth now
             "capital_usd": float | None,  # its starting/headline size, if different
             "loss_room_usd": float | None,# what the VENUE closes it at (None = no such line)
             "max_notional_usd": float|None,# the venue's own per-position ceiling, if any
             "days_left": float | None,    # days remaining, for a timed evaluation
             "active": bool,
             # optional, for an evaluation with a goal:
             "profit_target_usd": float,   # profit that passes it
             "to_target_usd": float,       # how much of that is still to make
             "pass_rules": [str],          # the venue's own wording of every pass rule
             "drawdown_mode": str,         # e.g. "trailing": the loss line follows the peak               # whether it can trade right now
             "currency": str}
        """
        try:
            equity = self.balance(symbol or "")
        except Exception:  # noqa: BLE001 - a venue that cannot answer just gets no card
            return None
        if not isinstance(equity, (int, float)):
            return None
        return {"label": self.label, "equity_usd": float(equity), "capital_usd": None,
                "loss_room_usd": self.loss_room(), "max_notional_usd": None,
                "days_left": None, "active": True, "currency": "USD"}

    def accounts(self, symbol: Optional[str] = None) -> List[Dict]:
        """Every account reachable on this connection, the one to trade first. Most venues
        expose exactly one, so the default wraps ``account_summary``. A venue whose API can
        list several overrides this; the dashboard then asks which one to use. Never invent
        an endpoint: a venue that cannot list several just returns its single active one."""
        one = self.account_summary(symbol)
        return [one] if one else []

    @classmethod
    def plain_error(cls, status: Optional[int], code: Optional[str], body: Optional[Dict],
                    method: Optional[str] = None, path: Optional[str] = None) -> Optional[str]:
        """OPTIONAL. One short plain sentence for this venue's own error ``code`` (from the JSON
        ``body`` of a refused ``method`` ``path`` with HTTP ``status``), or None to leave it to
        the general rules (``dashboard/plain_words.py``). Keep the numbers that matter, and say
        an order was or was not placed only when this answer, to that order's own request, says
        so. Called with no keys and no network: a pure mapping."""
        return None

    def account_identity(self) -> Optional[Dict]:
        """OPTIONAL. Which account this connection trades right now, from a read the adapter
        already makes (never a new call just for this)::

            {"id": str | None,          # the venue's own account id; None = not said this time
             "state": "active" | "ended" | None,
             "reason": str | None,      # why it ended, in the venue's plain words
             "result": str | None,      # a short result label the venue gives, if any
             "started_at": seconds | None, "ends_at": seconds | None,
             "size_usd": float | None, "currency": str | None,
             "as_of": seconds}          # time.time() when the reply the state came from was read,
                                        # not rounded; the same reply never counts as two reads

        ``state`` counts only with an ``as_of``: without one it could be a kept reply, so it neither
        ends an account nor takes an end back. An adapter that says "ended" must also say "active"
        while the account runs (here or in ``account_identity_now``), or an end marked by mistake
        cannot be undone.
        Raise on a failed read: an error is never read as a new account. An adapter without
        this method has one lasting account per connection (the default, None)."""
        return None

    def account_identity_now(self) -> Optional[Dict]:
        """``account_identity`` from replies read during this call, for the user taking back an end
        that was wrong. Raise when any read it needs fails. The default forgets the kept reads and
        asks again; an adapter that keeps a reply ``forget_cached_reads`` does not drop overrides
        it. (One that does not is refused by its old ``as_of``.)"""
        self.forget_cached_reads()
        return self.account_identity()

    def exit_fills(self, symbol: str, side: str, since_ms: int) -> Optional[Dict]:
        """Actual fills that closed a ``side`` position since ``since_ms``:
        {"price": average, "qty": total, "fee": total fees in quote} or None if unknown.
        A venue that reports its own net result may add "pnl" (after fees and funding);
        the engine then records that instead of recomputing it from the prices.

        A venue that records WHY a position closed may add, so the engine never has to guess
        it from the exit price:
          "close_reason"  - one of ``CLOSE_REASONS``
          "closed_by_app" - True when this app's own order, stop or target closed it; False
                            when something else did (another agent, a person, a stop someone
                            else set or moved); absent or None when the venue cannot say
          "closed_by"     - who or what closed it, in plain words, for the journal
                            ("another agent", "trailing stop set by ladder_trail")"""
        return None

    def journey(self) -> Optional[List[Dict]]:
        """OPTIONAL. The extra steps THIS account has after Live, when it has a journey of its
        own beyond trading. The core knows nothing about any of it: it just draws, under this
        venue's name and after the Live step, whatever the adapter returns. What the steps are is
        entirely the venue's business, so OTA's own code names none of them.

        Return ``None`` (the default) when there is no such journey, or a short list of steps.
        A made-up example, an account that unlocks a reward once it reaches a target::

            [{"id": "target", "name": "Reach the target", "state": "now",
              "says": "one plain line about where this account stands"}]

        ``state`` is one of ``JOURNEY_STATES`` (done, now, next, blocked). It is read in the same
        gentle, cached account read as the balance (see ``live_accounts``), never from ``next``
        or a page load, so it must not be expensive beyond that one call. What it returns is
        validated and capped (``sanitize_journey``); a bad or raising adapter hides the extra
        steps and nothing else. Do not implement it for a real venue yet -- a later change will."""
        return None

    def foreign_positions(self) -> Optional[List[Dict]]:
        """Positions open on this account that this app did NOT open (another agent's, or one
        opened by hand), as [{"symbol", "side", "entry", "size_usd", ...}]. Optional: a venue
        whose records cannot tell who opened a position returns None (the default), and the
        dashboard then says nothing about them rather than guess."""
        return None

    def price(self, symbol: str) -> float:
        raise NotImplementedError

    # ---- positions
    def position(self, symbol: str) -> Optional[Dict]:
        """Open position or None: {"side", "qty", "entry", "liquidation", "unrealized_pnl"}.

        An adapter may also add an optional ``"orders"`` list of the venue's resting stop/take-profit
        orders for this position, BUT only when it can fill it from data the same read already fetched
        (no extra venue call). Each entry is {"kind": "stop"|"take_profit", "trigger": float|None,
        "qty": float|None, "order_id": str|None, "status": str|None}. Build it through
        ``clean_orders`` and inside ``try/except`` so a malformed read never makes ``position()``
        fail (it is display only; reconcile and the loss floor never read it).

        The key is a claim about the venue, so its presence matters: SET ``"orders"`` (even to an
        empty list) only when the read actually told us this venue's resting orders for the market,
        empty included; the dashboard then shows "at the venue" and, with no stop in the list,
        "No stop seen at the venue". LEAVE IT OFF when the read did not carry them (another agent
        shares the market, the field was absent, anything raised); the dashboard then falls back to
        our own recorded stop/target, labelled as our record, not as read from the venue."""
        raise NotImplementedError

    def open_mark(self, symbol: str, side: str) -> Optional[float]:
        """The price the account values its open ``side`` position in ``symbol`` at, out of the same
        account read ``balance`` was just answered from. Only for an adapter that keeps that read
        and whose ``balance`` includes open P&L. NEVER a venue call. None (the default): no such
        read is here now; the engine then uses the stricter of the figures it has."""
        return None

    def stop_fault(self, symbol: str, own: Dict) -> Optional[str]:
        """Why the stop-loss listed on the market does not protect ``own`` (the engine's record: side,
        entry, stop, initial_stop, qty), in words, or None: it does, none is listed, or the venue does
        not say enough to tell. Only what the venue states plainly counts, a stop closer than meant is
        no fault, and the venue's rounding is allowed for. Out of the account read already made, NEVER
        another venue call. None (the default): not compared."""
        return None

    def protection_active(self, symbol: str) -> Optional[bool]:
        """Whether a stop or target order of ours is still active at the venue for ``symbol``.

        True: one is live, so a position the venue's read did not show is most likely still
        open (a venue cancels a position's stop and target when it closes). False: none is live.
        None (the default): this adapter cannot tell. Reconcile uses it as a second check
        before it books a position as closed; None leaves only the two-read check."""
        return None

    def forget_cached_reads(self) -> None:
        """Drop any account read this adapter keeps to save calls, so the next read asks the
        venue again. Reconcile calls it before the read that confirms a position is gone.
        Adapters that cache nothing need not override it."""
        return None

    def round_qty(self, symbol: str, qty: float) -> float:
        """Round down to what the market accepts; 0.0 if below the minimum order size."""
        raise NotImplementedError

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        """Entry that fills only within ``max_slippage_pct`` of the current price (raise NoFillError
        if nothing fills), plus reduce-only stop (and target) ON THE EXCHANGE for the filled qty.

        Returns {"order_id", "price", "qty", "stop_order_id", "target_order_id", "warnings": [...]}.
        If the stop cannot be placed the adapter must close the position and raise ProtectionError,
        with ``still_open`` set when that close failed too (never a "closed" it did not see).
        When it is certain that no order was placed, say so (``not_placed``): the engine then
        tries again later or asks the user, instead of dropping the entry.
        """
        raise NotImplementedError

    def cleanup(self, symbol: str) -> int:
        """Cancel EVERY open order for ``symbol`` (normal and conditional/stop orders) and
        return how many were cancelled. Called after a position closes for any reason, so no
        stop or target is ever left behind to hit a future position."""
        raise NotImplementedError

    def close(self, symbol: str) -> Dict:
        """Close the position at market, then cancel this symbol's open orders. In this order:
        (1) send the reduce-only close, (2) confirm the position is gone, (3) only then
        ``cleanup()``. A close that is refused, or leaves the position open, raises AdapterError
        with the stop still resting at the venue: the engine retries the close, and the position
        is never left open without its stop.
        Returns {"order_id", "price", "qty"}, or {} when the read before the close did not show
        the position. Then do NOT cancel anything: one read can miss a position that is still
        open, and the engine confirms it gone with its own reads (two in a row, no stop or
        target still active) before it books the close and cancels the leftover orders.
        Before ``cleanup()`` after a close order, call ``confirm_closed``."""
        raise NotImplementedError

    def _absence_sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def confirm_closed(self, symbol: str, read: Optional[Callable[[], Any]] = None) -> None:
        """After a close order, once the adapter's own wait saw the position gone: one more
        fresh read (``forget_cached_reads`` first), ``ABSENT_GAP_SECONDS`` later, must agree
        before any stop or target is cancelled. Raises AdapterError if it shows again or the
        read fails, so the stop is kept and the engine tries the close again. ``read``
        defaults to ``position(symbol)``; an adapter may pass its own raw read."""
        read = read or (lambda: self.position(symbol))
        self._absence_sleep(self.ABSENT_GAP_SECONDS)
        self.forget_cached_reads()
        try:
            still = read()
        except Exception as e:  # noqa: BLE001 - cannot tell: keep the stop, try again
            raise AdapterError(f"{self.label}: {symbol} could not be read again after the close ({e}); "
                               f"its stop-loss was kept and the close will be tried again") from e
        if still is not None:
            raise AdapterError(f"{self.label}: {symbol} still shows in the account after the close; its "
                               f"stop-loss was kept and the close will be tried again")

    # ---- optional capabilities
    def move_stop(self, symbol: str, side: str, price: float,
                  stop_order_id: Optional[str] = None) -> Dict:
        """OPTIONAL. Move the stop-loss of the open ``side`` position on ``symbol`` to ``price``
        ON THE EXCHANGE, for a trailing stop. ``stop_order_id`` is the stop the engine knows of.

        Returns {"stop_order_id": the stop now in force, "warnings": [...]}. Raise AdapterError
        when it could not be moved: the engine then keeps the old stop, journals the failure
        and tries again at the next bar. Never leave the position with no stop: place the new
        stop before cancelling the old one, or move it in one call where the venue can.

        A venue that cannot do this leaves it out. A strategy that trails its stop is then
        refused when it is sent to trade there (see ``can_move_stop``)."""
        raise AdapterError(f"{self.label} cannot move a stop on the exchange")


def local_adapters() -> List[str]:
    d = state.home() / "adapters"
    return sorted(p.stem for p in d.glob("*.py")) if d.exists() else []


def mixed_up(connection: Dict, secret: Dict[str, str]) -> Optional[str]:
    """Why a NEW connection's parts do not belong together, or None. One connection is one venue, or
    one adapter of the user's own. A request that names parts of two would send keys typed for one to
    the other, so it is refused before a key is used or stored. Never says a key's value."""
    kind = connection.get("kind", "ccxt")
    exchange, adapter, dex = (connection.get(k) or None for k in ("exchange", "adapter", "dex"))
    native = {e["id"]: e["kind"] for e in NATIVE_EXCHANGES}
    if kind == "local":
        if not adapter:
            return "it names no adapter of yours"
        if exchange or dex:
            return f"it names your own adapter {str(adapter)[:40]!r} and also the venue {str(exchange or dex)[:40]!r}"
        return None
    if adapter:
        return f"it names your own adapter {str(adapter)[:40]!r} and also the built-in venue {str(exchange or kind)[:40]!r}"
    if exchange is not None and not isinstance(exchange, str):
        return "its exchange is not a name"
    if kind in native.values() and exchange and native.get(exchange) != kind:
        return f"it names two venues, {str(kind)[:40]!r} and {exchange[:40]!r}"
    if kind == "ccxt" and exchange in native:
        return f"{exchange!r} is not reached through exchange support (ccxt)"
    if dex and not (kind == "ccxt" and exchange == "hyperliquid"):
        return f"it names a Hyperliquid market list ({str(dex)[:40]!r}) for {str(exchange or kind)[:40]!r}"
    if kind in native.values() and (secret.get("wallet_address") or secret.get("private_key")):
        return f"it carries another venue's wallet key for {str(kind)[:40]!r}"
    return None


def build(connection: Dict, secret: Dict[str, str]) -> BaseAdapter:
    # the keys this adapter calls with (a connect test passes them straight from the form) are
    # hidden from any text that comes back from its calls, wherever that text is shown or stored
    from .. import secrets as _secrets
    _secrets._remember(secret)
    return adapter_class(connection)(connection, secret)


def can_move_stop(connection: Dict) -> bool:
    """Whether this connection's adapter can move a stop on the exchange (``move_stop``).
    Read from the adapter's class, so it needs no keys and makes no call to the venue."""
    return getattr(adapter_class(connection), "move_stop", None) is not BaseAdapter.move_stop


def needs_baseline_currency(connection: Dict) -> bool:
    """Whether this connection's loss can only be measured with a recorded baseline currency.
    Read from the adapter's class: no keys, no call to the venue, never raises."""
    try:
        return bool(getattr(adapter_class(connection), "BALANCE_NEEDS_CURRENCY", False))
    except Exception:  # noqa: BLE001 - a connection whose adapter cannot be found: not this
        return False


def adapter_class(connection: Dict) -> type:
    """The adapter class a connection is built with."""
    kind = connection.get("kind", "ccxt")
    if kind == "ccxt":
        if connection.get("exchange") == "hyperliquid":  # wallet keys, one dex per connection
            from .hyperliquid import HyperliquidAdapter
            return HyperliquidAdapter
        from .ccxt_connector import CCXTAdapter
        return CCXTAdapter
    if kind == "local":
        # The file is run as code, so its name is a plain name and the file sits directly in the
        # adapters folder: no path separators, no "..", no link pointing somewhere else.
        name = connection.get("adapter")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise AdapterError("a local adapter's name may only have letters, numbers, - and _")
        folder = (state.home() / "adapters").resolve()
        path = state.home() / "adapters" / f"{name}.py"
        if not path.exists():
            raise AdapterError(f"local adapter {path} not found")
        if path.resolve().parent != folder:
            raise AdapterError(f"local adapter {name!r} must be a file in {folder}, not a link out of it")
        spec = importlib.util.spec_from_file_location(f"opentradingagents_local_{connection['adapter']}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, "Adapter", None)
        if not (isinstance(cls, type) and issubclass(cls, BaseAdapter)):
            raise AdapterError(f"{path} must define class Adapter(BaseAdapter)")
        return cls
    if kind == "fortell":
        from .fortell import Adapter as FortellAdapter
        return FortellAdapter
    if kind == "phoenix":
        from .phoenix import Adapter as PhoenixAdapter
        return PhoenixAdapter
    if kind == "pacifica":
        from .pacifica import Adapter as PacificaAdapter
        return PacificaAdapter
    if kind == "imperial":
        from .imperial import Adapter as ImperialAdapter
        return ImperialAdapter
    if kind == "bullet":
        from .bullet import Adapter as BulletAdapter
        return BulletAdapter
    if kind == "jupiter_perps":
        from .jupiter_perps import Adapter as JupiterPerpsAdapter
        return JupiterPerpsAdapter
    if kind == "fake":  # used by the tests only
        from .fake import FakeAdapter
        return FakeAdapter
    if kind == "fake_accounts":  # used by the tests only: a fake whose account can change
        from .fake import FakeAccountsAdapter
        return FakeAccountsAdapter
    raise AdapterError(f"unknown adapter kind {kind!r}")
