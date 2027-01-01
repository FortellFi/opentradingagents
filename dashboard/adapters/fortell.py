"""Fortell (https://fortell.finance) as an exchange: Phoenix perps on an evaluation or funded account.


Symbols: opentradingagents symbols map to Fortell market ids by stripping the quote currency,
so BTCUSDT -> PHOENIX-PERP-BTC and AAPL -> PHOENIX-PERP-AAPL.

Sizes: Fortell trades whole LOTS worth `lotUsd` each, so quantities are rounded in USD
notional, not in base units. `minOrderUsd` is one lot.

ponytail: stdlib urllib, no SDK. Ledger comes from the connection ("challenge" = paper).
"""
import hashlib
import json
import math
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Optional

from dashboard import ratelimit
from dashboard.adapters import (AdapterError, BaseAdapter, NoFillError, UnknownOrderError, before_send,
                                clean_orders, not_placed, orders)
from dashboard.adapters.orders import PREFIX
from dashboard.risk import mark_of

BASE = "https://api.fortell.finance/v1/agent"
#: One back-off record is shared with the data provider (``providers/fortell.py``) under
#: this name, so a 429 on either path stops Fortell calls everywhere until the quota resets.
VENUE = "fortell"
RETRY_AFTER_FIELDS = ("retryAfterSeconds",)
#: Fortell refuses an order outright with one of these, and nothing fills.
REFUSALS = {"slippage": "the price moved past your slippage limit",
            "margin_short": "not enough free margin",
            "leverage_above_max": "leverage above this market's maximum",
            "post_above_max": "size above the most this order may post"}
NO_CHALLENGE_CODE = "no_challenge"
QUOTES = ("USDT", "USDC", "USD", "PERP")
#: The label this app sends with every order. Fortell echoes it back on each trade as
#: ``openTag`` (the order that opened the position) and ``closeTag`` (the order that closed
#: it), and that is the only way to tell this app's positions from another agent's on the
#: same account: Fortell keeps ONE position per market per account, whoever opened it.
TAG = "opentradingagents"
#: Every clientOrderId this app makes starts with this. Fortell may put the channel in front
#: of it ("mcp:ota-..."), so it is matched after the last colon.
CLIENT_PREFIX = PREFIX + "-"


def ours(client_order_id) -> bool:
    """Whether a clientOrderId is one this app made ("ota-..." or "mcp:ota-...")."""
    return str(client_order_id or "").rsplit(":", 1)[-1].startswith(CLIENT_PREFIX)


def market_id(symbol: str) -> str:
    s = symbol.upper().replace("PHOENIX-PERP-", "")
    for q in QUOTES:
        if len(s) > len(q) and s.endswith(q):
            s = s[: -len(q)]
            break
    return f"PHOENIX-PERP-{s}"


def close_account(row: Dict):
    """Fortell's record of one closing deal in the engine's words: (close_reason, closed_by_app,
    closed_by). See ``adapters.CLOSE_REASONS``. (None, None, None) when it cannot tell.

    ``closedByActor`` says what closed it: ``protection`` (a stop or take on Fortell),
    ``system`` (auto-close or the max-loss rail), ``agent`` (an API key: ours or another
    agent's) or ``trader`` (a person in the Fortell app). A close is ours when its
    clientOrderId is one of ours ("mcp:ota-...") or it carries our ``closeTag``; a stop or take
    is ours when it carries our tag (the stop placed with our entry does), and someone else's
    when it carries another label (a trailing stop another agent moved: "ladder_trail")."""
    actor = str(row.get("closedByActor") or "").lower()
    reason = str(row.get("reason") or "").lower()
    said = str(row.get("closedBy") or "")
    tag = row.get("closeTag")
    words = f"{reason} {said.lower()} {str(tag or '').lower()}"
    if actor == "protection" or (not actor and reason in ("stop", "take", "take_profit", "trail")):
        if "trail" in words:
            kind = "trailing_stop"
        elif "take" in words or "target" in words or "profit" in words:
            kind = "take_profit"
        else:
            kind = "stop_loss"
        mine = None if not tag else tag == TAG
        who = None if mine is not False else f"{said or kind.replace('_', ' ')} set by {tag}"
        return kind, mine, who
    if actor == "system" or any(w in reason for w in ("liquid", "auto", "max_loss", "maxloss")):
        return "system", False, said or "auto-close"
    if actor in ("agent", "trader") or reason == "trader":
        if ours(row.get("clientOrderId")) or tag == TAG:
            return "app", True, None
        if tag:
            return "elsewhere", False, str(tag)
        return "elsewhere", False, "another agent" if actor == "agent" else "by hand in the Fortell app"
    return None, None, None


def _num(row: Dict, *keys, default=None):
    """First present numeric field: Fortell suffixes prices/amounts with Usd."""
    for k in keys:
        v = row.get(k)
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                pass
    return default


#: Order statuses that mean the order is finished, so it is not a resting stop/take to show.
_DONE_STATUS = {"cancelled", "canceled", "filled", "closed", "triggered", "done", "expired",
                "rejected", "complete", "completed"}


def _equity(acct: Dict) -> Optional[float]:
    """The account's equity, or None when the reply has no readable ``equityUsd``. Never the
    starting capital and never 0 in its place: the loss floor is measured from this number, so
    a missing field must neither hide a loss nor read as the whole account lost."""
    v = _num(acct, "equityUsd")
    return v if v is not None and math.isfinite(v) else None


#: Fortell's ceiling for slippageBps on /perps/open and /perps/close. It refuses anything above
#: with 400 invalid_arguments ("Number must be less than or equal to 300 at slippageBps") -- and a
#: refused close leaves the position open, including the kill switch's closes. Getting out at the
#: widest allowed band is still the point of a close.
MAX_SLIPPAGE_BPS = 300
#: After a close order, the account is read up to this many times, CLOSE_SETTLE_WAIT seconds
#: apart, until the position no longer shows; then one more read must agree before the stop
#: and target are cancelled.
CLOSE_SETTLE_READS = 5
CLOSE_SETTLE_WAIT = 1.0
#: After an entry whose reply is not a named refusal (or was lost), the account is read this
#: many times, each a new read, OPEN_CONFIRM_WAIT seconds apart, before the fill is called unknown.
OPEN_CONFIRM_READS = 3
OPEN_CONFIRM_WAIT = 1.0


#: What an error of ours carries when a rate limit is the reason (see ``_named``).
RATE_LIMITED = {"code": "rate_limited", "retry": True}


class Adapter(BaseAdapter):
    label = "Fortell"
    LISTS_DEALS = True   # GET /perps/trades has one row per closing deal
    #: Fortell trades Phoenix perps, so an order here fills against Phoenix's book (the book
    #: check, ``orderbook.py``): PHOENIX-PERP-BTC is Phoenix's BTC.
    BOOK_SOURCE = "phoenix"
    # Stops, targets and the auto-close run on Fortell's server, so a position needs no
    # 15-second watch from here; every read counts against the key's daily budget (6,000
    # calls a day on evaluations), and a 15-second check alone would spend ~5,800 of it.
    reconcile_every = 60.0
    ACCOUNT_TTL = 5.0  # one /perps/positions read serves every position checked in a round
    OWNER_RETRY = 600.0  # when Fortell cannot say who opened a position, ask again this often

    @classmethod
    def book_market(cls, symbol: str) -> str:
        """The market the order itself is sent to (``market_id``), without its prefix and in its
        upper case. The book reader then finds Phoenix's own spelling for it (kPEPE) only when
        exactly one Phoenix market matches; otherwise there is no book for it, never another one."""
        return market_id(symbol)[len("PHOENIX-PERP-"):]

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.key = (secret.get("api_key") or secret.get("secret") or "").strip()
        if not self.key:
            raise AdapterError("Fortell needs your fk_live_... key in the API key field")
        self.ledger = connection.get("ledger") or "challenge"
        if self.ledger == "funded":
            # funded orders are UNSIGNED builds the owner signs in their wallet (scope
            # funded-build), so no unattended strategy can place them. Evaluation only.
            raise AdapterError("Fortell funded accounts need you to sign each order in your "
                               "wallet, so they cannot be traded automatically. Use the evaluation.")
        self._markets: Dict[str, Dict] = {}
        self._markets_at = 0.0
        self._account_cache: Optional[Dict] = None
        self._account_at = 0.0
        self._owner_cache: Dict[tuple, tuple] = {}   # open position -> (opened by us?, when asked)
        self._progress_memo: Optional[Dict] = None   # the last /progress read, for account_identity
        self._progress_at = 0.0

    # ------------------------------------------------------------------ transport

    def _call(self, method: str, path: str, params: Optional[Dict] = None, body: Optional[Dict] = None) -> Dict:
        # Honour a rate-limit the data provider or an earlier call already hit: fail fast
        # without a network call so a blocked key is never hammered on every endpoint. A
        # trader path then degrades normally -- an order becomes a failed/rejected event and
        # reconcile keeps the position to retry once the block lifts.
        until = ratelimit.blocked_until(VENUE)
        if until:
            busy = AdapterError(f"Fortell has rate-limited this key until {ratelimit.until_text(until)}; "
                                f"not calling it until then")
            busy.passing, busy.said = True, RATE_LIMITED   # no call was made, so there is no cause to go by
            raise busy
        if method != "GET":  # an order moved the account: the next read must be fresh
            self._account_cache = None
        url = f"{BASE}{path}"
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "User-Agent": "opentradingagents/0.1",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = e.read() or b""
            if e.code == 429:
                secs = ratelimit.retry_after_seconds(raw, getattr(e, "headers", None), RETRY_AFTER_FIELDS)
                if secs:
                    until = ratelimit.record(VENUE, secs)
                    raise AdapterError(f"Fortell has rate-limited this key until "
                                       f"{ratelimit.until_text(until)}; not calling it until then") from e
            err = AdapterError(f"Fortell {method} {path} failed ({e.code}): {raw.decode()[:400]}")
            err.said = _named(raw)
            raise err from e
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            raise AdapterError(f"Fortell {method} {path} failed: {e}") from e
        err = out.get("error")
        if err:
            if isinstance(err, dict) and err.get("code") == "api_key_scope":
                e = AdapterError(f"your Fortell key is missing the {err.get('needs')} scope "
                                 f"(make a new key on fortell.finance with it enabled)")
            else:
                e = AdapterError(f"Fortell {path}: {err}")
            e.said = _named(out)
            raise e
        return out

    PLAIN_CODES = {
        NO_CHALLENGE_CODE: "No active account on Fortell. Start a new one there.",
        "api_key_scope": "Your Fortell key lacks a permission it needs. Make a new key with it.",
        "unavailable": "Fortell had a problem on its side and could not take the order.",
        "ledger_required": "Fortell needed the account named on this order. Nothing was placed.",
        "invalid_arguments": "Fortell did not accept a value in this request.",
        "price_moved": "The price moved before Fortell could fill it.",
        "tier_limit": "This size needs more margin than the account has.",
        "position_conflict": "Fortell already holds the other side of this market. Close it first.",
        **{k: f"Fortell refused the order: {v}." for k, v in REFUSALS.items()},
    }

    @classmethod
    def plain_error(cls, status, code, body, method=None, path=None):
        if code == "entries_stopped":
            # the answer to the open itself refuses that order; any other request says only the pause
            placed = " No order was placed." if method == "POST" and str(path or "").startswith("/perps/open") else ""
            return "Fortell paused new positions." + placed
        if code == "rate_limited":
            return None
        return cls.PLAIN_CODES.get(code) if code else None

    def _market(self, symbol: str) -> Dict:
        """One market's row.

        ``detail: "full"`` is required, not preferred: the compact answer is a
        columns/rows table carrying no marketId, lotUsd, fresh or reason, every one of
        which this adapter reads.
        """
        mid = market_id(symbol)
        if time.time() - self._markets_at > 20 or mid not in self._markets:
            res = self._call("GET", "/perps/markets", {"ledger": self.ledger, "detail": "full"})
            rows = res.get("markets")
            if not isinstance(rows, list):
                # Never let an unfamiliar shape become "this market does not exist": that
                # reads like a typo in the symbol and hides an API change for hours.
                raise AdapterError(f"Fortell /perps/markets did not return a market list "
                                   f"(it sent: {', '.join(sorted(res))}). The API shape may "
                                   f"have changed; this adapter needs detail=full.")
            self._markets = {m["marketId"]: m for m in rows if m.get("marketId")}
            self._markets_at = time.time()
        m = self._markets.get(mid)
        if not m:
            known = ", ".join(sorted(self._markets)[:6])
            raise AdapterError(f"{symbol} is not a Fortell market ({mid}). Known markets "
                               f"start: {known}, ... ({len(self._markets)} in total)")
        return m

    def _account(self) -> Dict:
        """The ledger's account block from /perps/positions (equity, margin room, open positions)."""
        if self._account_cache is not None and time.time() - self._account_at <= self.ACCOUNT_TTL:
            return self._account_cache
        res = self._call("GET", "/perps/positions", {"ledger": self.ledger})
        acct = res.get(self.ledger) or res.get("challenge") or res.get("funded") or {}
        if not acct:
            raise AdapterError(f"no Fortell {self.ledger} account on this key")
        self._account_cache, self._account_at = acct, time.time()
        return acct

    # ------------------------------------------------------------------ account

    def check(self) -> Dict:
        who = self._call("GET", "/whoami")
        scopes = who.get("scopes") or []
        if "trade-evaluation" not in scopes:
            raise AdapterError("this Fortell key can only read. Make one with the trade-evaluation "
                               f"scope to place orders (this key has: {', '.join(scopes) or 'read'}).")
        acct = self._account()
        equity = _equity(acct)   # None when unreadable: then no floor baseline is recorded
        # The account label, size and id come straight out of the account block this check
        # already read -- no extra endpoint -- so the dashboard can show "Eval $100 · #9XYV".
        label = "Evaluation" if self.ledger == "challenge" else f"{self.ledger} account".title()
        return {"ok": True, "balance": equity, "currency": "USD",
                "account": f"{self.ledger} · {who.get('name') or who.get('keyId') or 'key'}",
                "account_label": label,
                "capital_usd": _num(acct, "capitalUsd", "startingCapitalUsd"),
                "account_id": acct.get("accountId") or acct.get("name"),
                "scopes": who.get("scopes")}

    def balance(self, symbol: str) -> float:
        equity = _equity(self._account())
        if equity is None:
            raise AdapterError("the account reply has no readable equityUsd, so the balance is unknown")
        return equity

    def free_margin(self, symbol: str) -> float:
        acct = self._account()
        lim = acct.get("limits") or {}
        room = _num(lim, "openMarginRoomUsd")
        per_pos = _num(lim, "maxMarginPerPositionUsd")
        # openMarginRoomUsd is a LIMIT on margin (the evaluation's size), not the cash behind it:
        # after a loss it still says 100 while the account holds 99.84, and a position sized to
        # the limit is refused ("margin_short"). Whatever is smallest bites first.
        equity = _num(acct, "equityUsd")
        cash = equity - _num(acct, "marginInUseUsd", default=0.0) if equity is not None else None
        caps = [c for c in (room, cash, per_pos) if c is not None]
        return max(min(caps), 0.0) if caps else 0.0

    def max_notional(self, symbol: str, free: float, leverage: float, max_slippage_pct: float) -> float:
        """Fortell's own rule, so the account is not left 5% under-used: at the fill price, the
        margin posted must cover the position (value / leverage) plus the taker fee, and nothing
        else is held back. Sized at the worst fill the slippage limit allows, so a fill at the
        edge of it still fits. Without a published fee, the generic reserve applies."""
        m = self._market(symbol)
        fee_bps = _num(m, "takerFeeBps")
        if fee_bps is None:
            return super().max_notional(symbol, free, leverage, max_slippage_pct)
        lev = min(float(leverage), float(m.get("maxLeverage") or 1))  # what open() will send
        worst = 1 + max(float(max_slippage_pct), 0.0) / 100
        return max(free, 0.0) / (1 / lev + fee_bps / 1e4) / worst

    #: Fortell's "family" in our vocabulary.
    KINDS = {"crypto": "perp", "equity": "stock", "commodity": "commodity", "fx": "fx"}

    def market(self, symbol: str) -> Optional[Dict]:
        m = self._market(symbol)
        price, lot_usd = float(m["markUsd"]), float(m["lotUsd"])
        return {"base": m["symbol"], "quote": "USDC",
                "kind": self.KINDS.get(m.get("family"), "perp"),
                "lot": lot_usd / price if price else None,   # a lot is priced in USD, not base units
                "min_notional": _num(m, "minOrderUsd"),
                "max_leverage": _num(m, "maxLeverage")}

    def loss_room(self) -> Optional[float]:
        """Fortell closes the account at its drawdown rail: this is what is left of it."""
        return _num(self._account(), "lossRoomUsd")

    def account_summary(self, symbol: Optional[str] = None) -> Optional[Dict]:
        """The full account-aware card for a Fortell evaluation, read from the same account
        block the rest of this adapter uses -- no extra endpoint. Fortell exposes the
        account's size (``capitalUsd``), what it is worth now (``equityUsd``), the drawdown
        room left before it is closed (``lossRoomUsd``) and its per-position margin ceiling
        (``maxMarginPerPositionUsd``), which is the largest position the venue itself
        allows. The evaluation's goal lives elsewhere, in ``/progress``: the profit target
        (``criteria.profit.targetUsd``), how far is left (``levels.toTargetUsd``), when it
        ends (``challenge.endsAt``) and the pass rules (``rules.pass``). That read is
        best-effort: without it the card still shows the account, just not the goal."""
        acct = self._account()
        prog = self._progress()
        crit, levels = prog.get("criteria") or {}, prog.get("levels") or {}
        ends_at = _num(prog.get("challenge") or {}, "endsAt")
        lim = acct.get("limits") or {}
        equity = _equity(acct)
        capital = _num(acct, "capitalUsd", "startingCapitalUsd")
        per_pos = _num(lim, "maxMarginPerPositionUsd") or _num(acct, "maxMarginPerPositionUsd")
        days_left = round(max(0.0, (ends_at - time.time()) / 86400), 1) if ends_at else None
        rules = (prog.get("rules") or {}).get("pass")
        name = acct.get("name") or acct.get("accountId")
        label = f"{self.ledger} evaluation" if self.ledger == "challenge" else f"{self.ledger} account"
        if name:
            label = f"{label} ({name})"
        return {"label": label,
                "equity_usd": equity,
                "capital_usd": capital,
                "loss_room_usd": _num(acct, "lossRoomUsd"),
                "max_notional_usd": per_pos,
                "max_open_margin_usd": _num(lim, "maxOpenMarginUsd") or _num(acct, "maxOpenMarginUsd"),
                "auto_close_at_margin_pct": _num(acct, "autoCloseAtMarginPct"),
                "days_left": days_left,
                "profit_target_usd": _num(crit.get("profit") or {}, "targetUsd"),
                "to_target_usd": _num(levels, "toTargetUsd"),
                "pass_rules": [str(r) for r in rules] if isinstance(rules, list) else None,
                "drawdown_mode": (prog.get("maxLoss") or {}).get("mode"),
                "active": True,
                "currency": "USD"}

    def _progress(self) -> Dict:
        """The evaluation's goal and rules. Never fatal: an older key or a venue hiccup
        just leaves the goal off the card."""
        try:
            res = self._call("GET", "/progress", {"ledger": self.ledger})
        except Exception:  # noqa: BLE001
            return {}
        res = res if isinstance(res, dict) else {}
        self._progress_memo, self._progress_at = res, time.time()
        return res

    #: How long the last /progress read is used for the account's state. It is read with the
    #: account card (about once a minute); nothing here reads it again.
    PROGRESS_MEMO_SECONDS = 180.0
    #: Fortell's words for an account that is over, and what the page says for each.
    _ENDED = {"passed": ("it passed", "Passed"), "pass": ("it passed", "Passed"),
              "funded": ("it passed and moved on", "Passed"),
              "failed": ("it reached the venue's loss limit", "Did not pass"),
              "breached": ("it reached the venue's loss limit", "Did not pass"),
              "liquidated": ("it reached the venue's loss limit", "Did not pass"),
              "expired": ("its time ran out", None), "ended": ("it ended", None),
              "closed": ("it was closed", None), "completed": ("it ended", None)}
    _ACTIVE = ("active", "open", "running", "live", "in_progress", "ongoing")

    def account_identity(self) -> Optional[Dict]:
        """Which Fortell account this key trades, from the account block every read already
        fetches (``/perps/positions``, cached a few seconds) and the last ``/progress`` read made
        for the account card. No call is made for this alone, beyond the cached account read.
        An unfamiliar status word says nothing (None), never "ended". ``as_of``: when the older
        of the replies it is built from was read, so one reply looked at twice is one read."""
        acct = self._account()
        prog = self._progress_memo if (self._progress_memo is not None and
                                       time.time() - self._progress_at <= self.PROGRESS_MEMO_SECONDS) else {}
        ch = prog.get("challenge") if isinstance(prog.get("challenge"), dict) else {}
        vid = acct.get("accountId") or ch.get("accountId") or ch.get("id")
        status = str(ch.get("status") or acct.get("status") or ch.get("state") or "").strip().lower()
        ends_at = _num(ch, "endsAt")
        started = None
        for src in (ch, acct):
            for k in ("startedAt", "startsAt", "createdAt", "openedAt"):
                v = _num(src, k)
                if v:
                    started = v
                    break
            if started:
                break
        if ends_at and ends_at > 1e12:
            ends_at /= 1000
        if started and started > 1e12:
            started /= 1000
        st, reason, result = None, None, None
        if status in self._ENDED:
            st = "ended"
            reason, result = self._ENDED[status]
        elif status in self._ACTIVE:
            st = "active"
        if acct.get("active") is False and st is None:
            st, reason = "ended", "the venue marks it as no longer active"
        if st != "ended" and ends_at and time.time() > ends_at:
            st, reason = "ended", "its time ran out"
        return {"id": str(vid) if vid else None, "state": st, "reason": reason, "result": result,
                "as_of": self._progress_at if ch else self._account_at,
                "started_at": started, "ends_at": ends_at,
                "size_usd": _num(acct, "capitalUsd", "startingCapitalUsd"), "currency": "USD"}

    def account_identity_now(self) -> Optional[Dict]:
        """``account_identity`` with the account block and ``/progress`` both read again now. A
        failed ``/progress`` is a failed read, except on a key that never had it (403 or 404, and
        no reply before): there the account block alone marks an end, so alone it may take it back.
        "ended" in either reply wins. With no status word in any of them, an end still ahead or an
        account marked active says it runs; an unfamiliar word says nothing."""
        self.forget_cached_reads()
        acct = self._account()
        try:
            prog = self._call("GET", "/progress", {"ledger": self.ledger})
            self._progress_memo, self._progress_at = prog if isinstance(prog, dict) else {}, time.time()
        except AdapterError as e:
            if self._progress_memo is not None or getattr(e.__cause__, "code", None) not in (403, 404):
                raise
        ident = self.account_identity()
        ch = (self._progress_memo or {}).get("challenge")
        ch = ch if isinstance(ch, dict) else {}
        words = [str(w).strip().lower() for w in (ch.get("status"), ch.get("state"), acct.get("status")) if w]
        if acct.get("active") is False or any(w in self._ENDED for w in words):
            ident["state"] = "ended"
        elif ident["state"] is None and not words and (
                acct.get("active") is True or (ident["ends_at"] or 0) > time.time()):
            ident["state"] = "active"
        return ident

    def price(self, symbol: str) -> float:
        m = self._market(symbol)
        if not m.get("tradable") or not m.get("fresh", True):
            raise AdapterError(f"{symbol} is not tradable right now: {m.get('reason') or 'stale price'}")
        return float(m["markUsd"])

    # ------------------------------------------------------------------ sizing

    def round_qty(self, symbol: str, qty: float) -> float:
        m = self._market(symbol)
        price, lot_usd = float(m["markUsd"]), float(m["lotUsd"])
        min_usd = float(m.get("minOrderUsd") or lot_usd)
        lots = int(qty * price / lot_usd)  # whole lots, rounded down
        notional = lots * lot_usd
        return 0.0 if notional < min_usd else notional / price

    # ------------------------------------------------------------------ positions

    def _open_rows(self, symbol: str):
        mid = market_id(symbol)
        return [p for p in self._account().get("positions") or [] if p.get("marketId") == mid]

    def _opened_by_us(self, row: Dict) -> Optional[bool]:
        """Whether this app opened an open position: True, False, or None when Fortell does
        not say.

        The open position's own row is used when it carries ``openTag``. When it does not,
        the trade list (``/perps/positions?closed=``) is asked: it ends with an open-at-end
        row (``state: "open"``) that does carry it. That costs one read per position, so the
        answer is kept for as long as the position stays the same (market, side, entry)."""
        if "openTag" in row:
            return row.get("openTag") == TAG
        if ours(row.get("clientOrderId")):
            return True
        mid, side = row.get("marketId"), str(row.get("side", "")).lower()
        key = (mid, side, _num(row, "entryUsd", "entryPriceUsd", "entry"), row.get("openedAt"))
        known = self._owner_cache.get(key)
        if known and (known[0] is not None or time.time() - known[1] < self.OWNER_RETRY):
            return known[0]
        verdict: Optional[bool] = None
        try:
            since = _num(row, "openedAt")
            rows = self._trades({"market": mid, "from": int(since) if since else None, "limit": 20})
            opened = [r for r in rows if r.get("state") == "open" and r.get("marketId") == mid
                      and str(r.get("side", "")).lower() == side and "openTag" in r]
            if opened:
                verdict = opened[-1].get("openTag") == TAG
        except AdapterError:
            pass
        self._owner_cache[key] = (verdict, time.time())   # "unknown" is asked again, but not every round
        return verdict

    def _trades(self, closed: Dict):
        """Fortell's trade list: one row per deal, plus an open-at-end row (state: open)."""
        res = self._call("GET", "/perps/positions", {
            "ledger": self.ledger, "closed": json.dumps({k: v for k, v in closed.items() if v is not None})})
        rows = res.get("trades")
        if rows is None:  # older shape: keyed by ledger
            acct = res.get(self.ledger) or res.get("challenge") or {}
            rows = acct.get("closed") or []
        return [r for r in rows if isinstance(r, dict)]

    def position(self, symbol: str) -> Optional[Dict]:
        """This app's open position in ``symbol``, or None.

        A position another agent opened on the same account (``openTag`` is not ours) is
        not this app's and is never returned: counting it made the app manage, limit and
        later "close" someone else's trade. When Fortell does not say who opened it, the
        position is kept as ours (``opened_by_us: None``), which is how it behaved before:
        dropping a real position of ours would leave it with no one watching it."""
        for row in self._open_rows(symbol):
            by_us = self._opened_by_us(row)
            if by_us is False:
                continue
            out = self._position_from_row(symbol, row)
            out["opened_by_us"] = by_us
            # resting stop/take orders for this market, from the account read we just did. Display
            # only: wrapped so a malformed blob can never make position() fail or change a field.
            # Set (even to an empty list) only when the reply carried stopAndTakeOrders and no other
            # agent shares the market; left off otherwise, so the dashboard uses our own record and
            # never claims an empty read means "no stop at the venue".
            try:
                acct = self._account()
                if "stopAndTakeOrders" in acct and not self._foreign_open(symbol):
                    cleaned = clean_orders(self._resting_orders(symbol))
                    if cleaned is not None:
                        out["orders"] = cleaned
            except Exception:
                out.pop("orders", None)
            return out
        return None

    def foreign_positions(self) -> list:
        """Positions open on this account that this app did not open (another agent's, or
        one opened by hand in the Fortell app). Only positions Fortell marks as not ours are
        listed; one it says nothing about is left out."""
        out = []
        for row in self._account().get("positions") or []:
            if not row.get("marketId") or self._opened_by_us(row) is not False:
                continue
            mid = row["marketId"]
            out.append({"symbol": mid.replace("PHOENIX-PERP-", ""), "market": mid,
                        "side": str(row.get("side", "")).lower(),
                        "entry": _num(row, "entryUsd", "entryPriceUsd", "entry"),
                        "size_usd": _num(row, "sizeUsd", "notionalUsd"),
                        "opened_at": _num(row, "openedAt"),
                        "open_tag": row.get("openTag")})
        return out

    def _position_from_row(self, symbol: str, row: Dict) -> Dict:
        entry = _num(row, "entryUsd", "entryPriceUsd", "entry", default=0.0)
        qty = _num(row, "baseQty", "qty", "sizeBase")
        if qty is None:  # size is in lots / USD notional on Fortell
            notional = _num(row, "sizeUsd", "notionalUsd")
            if notional is None:
                lots = _num(row, "lots", default=0.0)
                notional = lots * float(self._market(symbol)["lotUsd"])
            qty = notional / entry if entry else 0.0
        return {"side": str(row.get("side", "")).lower(), "qty": abs(qty), "entry": entry,
                "liquidation": _num(row, "autoClosePriceUsd"),
                "unrealized_pnl": _num(row, "unrealizedPnlUsd", "pnlUsd", default=0.0)}

    def open_mark(self, symbol: str, side: str) -> Optional[float]:
        """From the kept account read only, while ``balance`` would still be answered from it. The
        row gives the position's value now (``sizeUsd``) and its open P&L, so its size is its value
        at entry over the entry price, and the price now is its value over that size."""
        acct = self._account_cache
        if acct is None or time.time() - self._account_at > self.ACCOUNT_TTL:
            return None
        mid, rows = market_id(symbol), acct.get("positions")
        found = [p for p in rows if isinstance(p, dict) and p.get("marketId") == mid] if isinstance(rows, list) else []
        if len(found) != 1 or str(found[0].get("side", "")).lower() != side:
            return None
        row, d = found[0], 1 if side == "long" else -1
        entry, pnl = _num(row, "entryUsd", "entryPriceUsd", "entry"), _num(row, "unrealizedPnlUsd", "pnlUsd")
        qty, value = _num(row, "baseQty", "qty", "sizeBase"), _num(row, "sizeUsd", "notionalUsd")
        if not entry or entry <= 0 or pnl is None:
            return None
        if not qty and value:
            qty = (value - d * pnl) / entry
        return mark_of({"side": side, "entry": entry, "qty": abs(qty) if qty else None, "unrealized_pnl": pnl})


    def exit_fills(self, symbol: str, side: str, since_ms: int) -> Optional[Dict]:
        """Fortell's own record of the deals that closed THIS APP'S ``side`` since ``since_ms``.

        The reply is ``{"trades": [...]}``, one row per deal (a partial close is its own
        row). ``exitUsd`` already includes spread and slippage, so the only cost on top of
        the price move is ``feeUsd`` plus ``fundingUsd``; ``netPnlUsd`` is after both and is
        what the evaluation counts, so it is passed through as ``pnl``.

        Only deals on positions this app opened (``openTag``) are added up: another agent's
        trades in the same market and direction once went into our exit price and profit.
        Fortell's own account of the close comes back too, from the last deal: ``reason``
        ("stop", "trader", ...), ``closed_by_venue`` ("stop loss", "you", ...), ``closed_by_actor``
        (trader = the Fortell app, agent = an API key, protection = a stop or take, system =
        auto-close or max loss), ``close_tag`` and ``client_order_id`` of the closing order,
        and ``opened_by_us`` (None when the rows carry no ``openTag`` at all). From these come
        the engine's ``close_reason``, ``closed_by_app`` and ``closed_by`` (``close_account``)."""
        mid = market_id(symbol)
        since = int(since_ms / 1000)
        rows = self._trades({"market": mid, "from": since, "limit": 20})
        rows = [r for r in rows
                if r.get("marketId") == mid and str(r.get("side", "")).lower() == side
                and r.get("state", "closed") == "closed"
                and (_num(r, "closedAt", default=since) or since) >= since
                and ("openTag" not in r or r.get("openTag") == TAG)]
        qty = notional = fee = net = 0.0
        has_net = bool(rows)
        for r in rows:
            px = _num(r, "exitUsd", "exitPriceUsd", "exit")
            if not px:
                return None  # a deal without a price: do not invent one
            q = _num(r, "size", "baseQty", "qty")
            if q is None:
                q = _num(r, "lots", default=0.0) * float(self._market(symbol)["lotUsd"]) / px
            q = abs(q)
            qty += q
            notional += q * px
            fee -= _num(r, "feeUsd", default=0.0) + _num(r, "fundingUsd", default=0.0)
            n = _num(r, "netPnlUsd")
            if n is None:
                has_net = False
            else:
                net += n
        if qty <= 0:
            return None
        out = {"price": notional / qty, "qty": qty, "fee": round(fee, 6)}
        if has_net:
            out["pnl"] = round(net, 6)
        last = max(rows, key=lambda r: _num(r, "closedAt", default=0.0) or 0.0)
        out.update({"reason": last.get("reason"), "closed_by_venue": last.get("closedBy"),
                    "closed_by_actor": last.get("closedByActor"), "close_tag": last.get("closeTag"),
                    "client_order_id": last.get("clientOrderId"),
                    "opened_by_us": (last.get("openTag") == TAG) if "openTag" in last else None})
        kind, by_app, who = close_account(last)
        if kind:
            out.update({"close_reason": kind, "closed_by_app": by_app})
            if who:
                out["closed_by"] = who
        return out

    # ------------------------------------------------------------------ orders

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        with before_send():
            m = self._market(symbol)
            if self._foreign_open(symbol):
                # Fortell keeps one position per market per account: an order here would add to
                # (or cut) the other agent's position and move its stop, not open one of ours.
                raise AdapterError(f"another agent's position is open in {m['marketId']} on this account; "
                                   f"Fortell keeps one position per market, so this app will not trade it")
        lev = min(float(leverage), float(m.get("maxLeverage") or 1))  # 2x on stocks, 5x on crypto
        body = {
            "marketId": m["marketId"],
            "side": side,
            "baseQty": qty,
            "leverage": lev,
            "stopLoss": stop,                      # placed WITH the entry, server-side
            "slippageBps": max(5, min(MAX_SLIPPAGE_BPS, int(round(max_slippage_pct * 100)))),
            "clientOrderId": _client_id(symbol, side, qty, stop),
            "tag": TAG,
        }
        if target is not None:
            body["takeProfit"] = target
        body["ledger"] = self.ledger   # Fortell requires it on every order and never picks one
        cid = body["clientOrderId"]
        try:
            res = self._call("POST", "/perps/open", body=body)
        except AdapterError as e:
            # A timeout, a dropped connection, a 5xx or an unreadable reply may still have
            # opened the position (``orders.ambiguous``): the account settles it, and if it
            # does not show it yet the outcome is unknown, never "not placed".
            if not orders.ambiguous(e):
                _mark_refusal(e)
                raise
            if self._read_fill(symbol) is None:
                raise UnknownOrderError(f"Fortell: the entry's reply was lost ({e}) and the account does "
                                        f"not show the position yet. It may be live: it was not sent again",
                                        order_id=cid) from e
            res = {}

        # Never decide "nothing filled" from a field name we guessed. Fortell refuses with
        # a named reason and fills nothing; only that is a NoFillError (retried). Anything else
        # is confirmed by reading the position back, which is the only account of what is
        # really open. Guessing here once left a live position the engine did not know it
        # had: no stop of ours, no reconcile, and the kill switch could not close it. And a
        # read that misses a fill is not "nothing filled": that once sent the order again.
        refusal = str(res.get("reason") or res.get("refused") or "").lower()
        if refusal in REFUSALS:
            raise NoFillError(f"{REFUSALS[refusal]} ({refusal})")
        pos = self._read_fill(symbol)
        if pos is None:
            said = res.get("message") or refusal or "no position showed in the account afterwards"
            raise UnknownOrderError(f"Fortell took the entry but whether it filled is unknown ({said}); "
                                    f"it was not sent again", order_id=cid)
        price, filled = pos["entry"], pos["qty"]
        warnings = list(res.get("warnings") or [])
        wanted_lots, got_lots = _num(res, "requestedLots"), _num(res, "filledLots")
        if wanted_lots and got_lots and got_lots < wanted_lots:
            warnings.append(f"part fill: {got_lots:g} of {wanted_lots:g} lots")
        if lev < float(leverage):
            warnings.append(f"leverage capped at {lev}x by Fortell for {symbol}")
        try:
            stop_seen = self._protection(symbol, "stop_loss")
        except AdapterError as e:   # the fill is real: never lose it over a failed read
            stop_seen = True
            warnings.append(f"could not read back the stop-loss after the fill ({e})")
        if not stop_seen:
            # the open is atomic, so a missing stop means Fortell did not take it: say so
            # rather than trust the reply's shape
            warnings.append("Fortell has no stop-loss on this position; its auto-close level still applies")
        try:
            fault = self.stop_fault(symbol, {"side": side, "entry": price, "stop": stop, "qty": min(abs(filled), qty)})
        except Exception:  # noqa: BLE001 - the fill is real: never lose it over a comparison
            fault = None
        if fault:
            warnings.append(f"the stop-loss on this position is not the one that was sent: {fault}. "
                            f"Check it on Fortell; its auto-close level still applies")
        return {"order_id": res.get("orderId") or res.get("tradeId") or body["clientOrderId"],
                "price": price, "qty": abs(filled),
                "stop_order_id": res.get("stopLossOrderId") or "fortell-attached",
                "target_order_id": res.get("takeProfitOrderId"), "warnings": warnings}

    def _read_fill(self, symbol: str) -> Optional[Dict]:
        """The position an entry opened, read from the venue again (never the cached reply)
        up to OPEN_CONFIRM_READS times. None when no read showed it, or the reads failed."""
        for i in range(OPEN_CONFIRM_READS):
            if i:
                time.sleep(OPEN_CONFIRM_WAIT)
            self.forget_cached_reads()
            try:
                pos = self.position(symbol)
            except AdapterError:
                continue
            if pos is not None and pos["qty"] > 0:
                return pos
        return None

    def _protection(self, symbol: str, kind: str) -> Optional[Dict]:
        """An active stop or take on this market, read back from the account."""
        mid = market_id(symbol)
        for o in self._account().get("stopAndTakeOrders") or []:
            if o.get("marketId") == mid and o.get("kind") == kind and o.get("status") == "active":
                return o
        return None

    #: How far a stop may sit beyond the one meant: this share of the distance the trade was planned
    #: with, and never less than the second number as a share of the price (a venue's price step).
    STOP_OFF = (0.05, 0.0002)
    #: The size a stop covers may differ this much from the position's (rounding, a size worked out
    #: from a value in USD).
    SIZE_OFF = 0.02

    def stop_fault(self, symbol: str, own: Dict) -> Optional[str]:
        """See BaseAdapter. From the kept account read only. Of the market's active stop rows, one
        that is right is enough, and several may share the size. A row is wrong when its trigger is
        further from the entry than meant, when it is a closer one the price is already past (then it is
        no stop for this side), or when it buys for a long or sells for a short. Fortell's docs do not say
        whether "long" and "short" on a row mean the position or the order, so those words decide nothing.
        Fortell leaves most fields of a row empty; an empty one is never held against it. A row whose
        status or kind is not known may be ours on its way: then nothing is a fault."""
        rows = (self._account_cache or {}).get("stopAndTakeOrders")
        side, stop, qty = own.get("side"), _num(own, "stop"), _num(own, "qty")
        if not isinstance(rows, list) or side not in ("long", "short") or stop is None:
            return None
        mid, d = market_id(symbol), 1 if side == "long" else -1
        entry, first = _num(own, "entry"), _num(own, "initial_stop", "stop")
        mark = self.open_mark(symbol, side)
        off = max(self.STOP_OFF[1] * stop, self.STOP_OFF[0] * abs(entry - first) if entry else 0.0)
        wrong, covered, sized = None, 0.0, True
        for o in rows:
            if not isinstance(o, dict) or not isinstance(o.get("marketId"), str):
                return None
            if o["marketId"] != mid or str(o.get("status")).lower() in _DONE_STATUS:
                continue
            if o.get("status") != "active" or o.get("kind") not in ("stop_loss", "take_profit"):
                return None
            if o["kind"] != "stop_loss":
                continue
            at, size = _num(o, "triggerPrice", "triggerUsd"), _num(o, "sizeBase", "baseQty", "qty")
            way = str(o.get("side") or "").lower()
            if way == ("buy" if side == "long" else "sell"):
                wrong = f"it would {way}, which does not close a {side}"
            elif at is not None and (stop - at) * d > off:
                wrong = f"it triggers at {at:g}, not at {stop:g}"
            elif at is not None and mark is not None and (at - stop) * d > off and (at - mark) * d > off:
                wrong = f"it triggers at {at:g}, which the price of {mark:g} is already past"
            elif size is None or size <= 0:
                sized = False   # right as far as it says, and no size given: it covers the position
            else:
                covered += abs(size)
        if not sized or (covered and (qty is None or covered >= qty * (1 - self.SIZE_OFF))):
            return None
        return f"it covers {covered:g} of {qty:g}" if covered else wrong

    def _resting_orders(self, symbol: str) -> Optional[list]:
        """The stop and take-profit orders Fortell lists for this market, read from the SAME cached
        account blob ``position()`` already fetched (no extra venue call). Raw-shaped for
        ``clean_orders``: {"kind", "trigger", "qty", "order_id", "status"}. Every order the market
        lists is kept with its status word, except clearly finished ones (cancelled, filled,
        triggered); the dashboard reads the status and never calls one active on its own."""
        mid = market_id(symbol)
        out = []
        for o in self._account().get("stopAndTakeOrders") or []:
            if not isinstance(o, dict):
                return None   # unreadable row: the whole list counts as unknown (see clean_orders)
            if o.get("marketId") != mid:
                continue
            status = o.get("status")
            if isinstance(status, str) and status.lower() in _DONE_STATUS:
                continue
            raw = o.get("kind")
            kind = ("take_profit" if raw == "take_profit" else "stop" if raw == "stop_loss"
                    else str(raw) if raw is not None else None)
            out.append({"kind": kind, "trigger": _num(o, "triggerPrice", "triggerUsd", "price"),
                        "qty": _num(o, "sizeBase", "baseQty", "qty"),
                        "order_id": o.get("orderId"), "status": status})
        return out

    def protection_active(self, symbol: str) -> Optional[bool]:
        """Whether a stop or take is still active in this market (see BaseAdapter). Fortell
        keeps them per market, not per position, so while another agent's position is open
        here they may be theirs: then this cannot tell and says None. Any active order in the
        market's stopAndTakeOrders counts, whatever its kind."""
        if self._foreign_open(symbol):
            return None
        mid = market_id(symbol)
        return any(o.get("marketId") == mid and o.get("status") == "active"
                   for o in self._account().get("stopAndTakeOrders") or [])

    def forget_cached_reads(self) -> None:
        """The next read of the account asks Fortell again instead of reusing the last one."""
        self._account_cache = None

    def _foreign_open(self, symbol: str) -> bool:
        """Whether another agent's position is open in this market right now."""
        return any(self._opened_by_us(r) is False for r in self._open_rows(symbol))

    def move_stop(self, symbol: str, side: str, price: float,
                  stop_order_id: Optional[str] = None) -> Dict:
        """Move the position's stop-loss on Fortell's server, for a trailing stop.

        ``POST /perps/protection`` with ``action: "set"`` sets a stop, "again to change it", and
        on an evaluation ``orderId`` names the stop to move, so this is one call that never
        leaves the position without a stop. The active stop is read from the account rather
        than trusted from what the engine remembers. With no active stop at all (it was
        cancelled at the venue) the same call places one at ``price``, which restores the
        protection rather than failing on it. The stop is read back afterwards: a position
        that has no stop after the call is an error the engine reports."""
        mid = market_id(symbol)
        current = self._protection(symbol, "stop_loss")
        body = {"action": "set", "kind": "stop_loss", "marketId": mid, "triggerPrice": price,
                "ledger": self.ledger}
        warnings = []
        if current is not None and current.get("orderId"):
            body["orderId"] = current["orderId"]
        else:
            warnings.append("Fortell had no active stop-loss on this position; a new one was placed")
        self._call("POST", "/perps/protection", body=body)
        moved = self._protection(symbol, "stop_loss")
        if moved is None:
            raise AdapterError(f"Fortell shows no stop-loss on {symbol} after moving it to {price}; "
                               f"check the position on Fortell")
        return {"stop_order_id": moved.get("orderId") or body.get("orderId"), "warnings": warnings}

    def cleanup(self, symbol: str) -> int:
        """Cancel the stop and take left in this market once our position is gone. Never while
        someone else's position is open there: those orders protect THEIR position."""
        mid = market_id(symbol)
        if self._foreign_open(symbol):
            return 0
        acct = self._account()
        n = 0
        for o in acct.get("stopAndTakeOrders") or []:
            if o.get("marketId") != mid:
                continue
            self._call("POST", "/perps/protection", body={
                "action": "cancel", "kind": o.get("kind"), "marketId": mid, "orderId": o.get("orderId"),
                "ledger": self.ledger})
            n += 1
        return n

    def close(self, symbol: str) -> Dict:
        """Close this app's position in ``symbol``. Another agent's position in the same market
        is never closed: there is nothing of ours to close, so the answer is {}. One read that
        does not show it is only that: nothing is cancelled here, the engine confirms it gone.
        After the close order the position must leave the account, and one more read agree,
        before its stop and target are cancelled; until then it raises and the stop stays."""
        if self.position(symbol) is None:
            return {}
        body = {"marketId": market_id(symbol), "fraction": 1, "ledger": self.ledger,
                "slippageBps": MAX_SLIPPAGE_BPS, "tag": TAG,
                "clientOrderId": _client_id(symbol, "close", time.time() // 60, 0)}
        try:
            res = self._call("POST", "/perps/close", body=body)
        except AdapterError as e:
            # The label is a nicety (Fortell shows it back as closeTag); a close is not. If
            # Fortell ever refuses the field, close without it rather than leave it open.
            msg = str(e).lower()
            if not re.search(r"\btag\b", msg) or not re.search(r"400|invalid|unrecognized", msg):
                raise
            body.pop("tag")
            res = self._call("POST", "/perps/close", body=body)
        # What the reply calls a refusal is only a hint: a close that worked may carry a reason
        # too. The account decides; a refusal hint is not waited on, it is checked once.
        refused = _refusal(res)
        left = True
        for i in range(CLOSE_SETTLE_READS):
            if i:
                time.sleep(CLOSE_SETTLE_WAIT)
            self.forget_cached_reads()
            if self.position(symbol) is None:
                left = False
                break
            if refused:
                raise AdapterError(f"Fortell refused the close of {symbol} ({refused}); it is still open "
                                   f"and its stop-loss was kept")
        if left:
            raise AdapterError(f"the close of {symbol} has not shown in the account yet; it is still open "
                               f"and its stop-loss was kept")
        self.confirm_closed(symbol)
        self.cleanup(symbol)
        return {"order_id": res.get("orderId") or res.get("tradeId"),
                "price": _num(res, "exitUsd", "exitPriceUsd", "price"),
                "qty": _num(res, "baseQty", "qty", default=0.0)}


def _refusal(res: Dict) -> Optional[str]:
    """Why a 200 reply to an order may be a refusal, or None: a named ``reason`` or
    ``refused``, an explicit ``ok: false``, or a rejected status. Only a hint: the account read
    after it decides."""
    named = res.get("reason") or res.get("refused")
    if named:
        return str(named)
    if res.get("ok") is False:
        return str(res.get("message") or "ok: false")
    status = str(res.get("status") or "").lower()
    if status in ("rejected", "refused", "failed", "cancelled", "canceled"):
        return status
    return None


def _named(body) -> Dict:
    """The ``code`` and ``retry`` Fortell gave in an error answer (bytes or already read), {} when
    it named none. Both shapes it uses: {"code": ...} and {"error": {"code": ...}}."""
    if isinstance(body, (bytes, bytearray)):
        try:
            body = json.loads(body)
        except ValueError:
            return {}
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        body = body["error"]
    code = body.get("code") if isinstance(body, dict) else None
    return {"code": code, "retry": body.get("retry") is True} if isinstance(code, str) and code else {}


def _mark_refusal(e: AdapterError) -> None:
    """Mark a failed entry as surely not placed (``adapters.not_placed``) when Fortell's answer
    proves it, and leave every other failure unmarked ("not known"):

    * the connection was never made, or this adapter made no call (a rate limit still running);
    * the key or the rate limit stopped the request at the door (401, 403, 429);
    * Fortell named the reason it refused this order. ``unavailable`` is a fault on its side,
      safe to send again when it also says ``"retry": true``; any other name is for a person.

    Not proof: 408 and 409, or a name that says it has the order already (it may be this very
    one), and a 4xx with no name in it."""
    said, cause = getattr(e, "said", None) or {}, e.__cause__
    status = cause.code if isinstance(cause, urllib.error.HTTPError) else None
    code = said.get("code")
    if status in (408, 409) or (code and re.search("duplicate|idempoten|already", code)):
        return
    if code:
        not_placed(e, code == "rate_limited" or (code == "unavailable" and said["retry"]))
    elif status in (401, 403, 429) or isinstance(getattr(cause, "reason", cause),
                                                 (ConnectionRefusedError, socket.gaierror)):
        not_placed(e)


def _client_id(symbol: str, side: str, qty: float, stop: float) -> str:
    """Deterministic, so a retry after a lost response cannot open twice.
    ponytail: same inputs reuse the id; add a signal id here if the engine ever retries."""
    raw = f"{symbol}|{side}|{qty:.8f}|{stop:.8f}"
    return CLIENT_PREFIX + hashlib.sha1(raw.encode()).hexdigest()[:20]
