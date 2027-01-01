"""Turns opentradingagents signals into exchange orders through an adapter (CCXT or local).

Per active strategy the user picks a connection and a mode:
  off  - signals only, never touches the exchange (default)
  ask  - every ENTRY waits for Approve/Skip in the dashboard; it expires with the signal
  auto - entries are placed immediately
Exits of positions opentradingagents opened are always placed immediately (ask and auto); the
stop-loss sits on the exchange from the moment the position opens.

Files in ~/.opentradingagents: connections.json (no keys), positions.json (what opentradingagents opened),
approvals.json, trades.jsonl (append-only journal), kill.json, day_equity.json.
"""
import json
import math
import threading
import time
from contextlib import contextmanager
from functools import partial
from typing import Callable, Dict, List, Optional, Tuple

try:
    import fcntl   # one writer at a time across processes: the CLI and the dashboard are separate
except ImportError:  # pragma: no cover - not on this platform
    fcntl = None  # type: ignore

from . import (accounts, adapters, book_check, certs, entry_retry, events, exits, kept, late_signal, liquidation, logchain, markets,
               orderbook, pauses, risk, secrets, signals, size_rule, size_steps, state, switchoff, weights)

CONNECTIONS, POSITIONS, APPROVALS, JOURNAL = "connections.json", "positions.json", "approvals.json", "trades.jsonl"
CHECKS = "checks.json"   # per connection: when its positions were last read at the venue, and how it went
# The "stop new trades" switch (account-wide): open nothing new, but keep every open position
# running with its stop, target, trailing stop, time limit and exit signals. A separate file, like
# kill.json, so the CLI and the dashboard (separate processes) read the same state after a restart.
STOP_ENTRIES = "stop_entries.json"
#: Records the last self-resume so a passed end time is journalled once, without rewriting the
#: switch (which a concurrent new stop could otherwise overwrite).
STOP_ENTRIES_RESUMED = "stop_entries_resumed.json"
#: A duration for the switch must be a real length between these bounds. Anything else is refused,
#: so a bad value can never quietly shorten the stop to nothing.
STOP_ENTRIES_MIN_SECONDS = 60
STOP_ENTRIES_MAX_SECONDS = 30 * 86_400
_STOP_ENTRIES_MUTEX = threading.RLock()   # reentrant: a read inside a write must never self-deadlock


def _fmt_utc(ts) -> str:
    """A user-facing UTC time with its date, as the rest of the app writes times."""
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(round(ts))))


@contextmanager
def _stop_entries_lock():
    """Hold while the switch is read and written, so a flip and a self-resume cannot cross, across
    processes as well as threads (the CLI and the dashboard are separate)."""
    with _STOP_ENTRIES_MUTEX:
        try:
            f = open(state.home() / (STOP_ENTRIES + ".lock"), "a")
        except OSError:   # a full disk may not take even an empty file: the lock in this process stands
            f = None
        try:
            if fcntl and f:
                fcntl.flock(f, fcntl.LOCK_EX)
            yield
        finally:
            if f:
                f.close()   # closing the file lets the lock go
#: A connection with nothing of ours open is still read (for positions opened elsewhere on the
#: account), but no more often than this: every read counts against a metered key.
IDLE_CHECK_EVERY = 300.0
MODES = ("off", "ask", "auto")
# A close the venue refuses (a 5xx, a rate limit, a refusal on slippage) is tried again by
# reconcile: after these many seconds (the reconcile loop ticks every 15 s), six attempts in
# about three minutes. Then a loud "close_failed", and a retry every CLOSE_RETRY_SLOW seconds
# for as long as the position is open. The record is never dropped; its stop stays at the venue.
CLOSE_RETRY_DELAYS = (15, 15, 30, 60, 60)
CLOSE_RETRY_SLOW = 120
# On a venue that lists its closed deals, the deals since a position opened must cover at least
# this share of it to prove it closed: a part taken off earlier is not the close of the rest.
DEAL_COVERS = 0.9
# A venue read that does not show an open position is not enough to book it closed: one read
# can miss positions that are still open (seen live while the user closed other positions by
# hand). Reconcile books the close only after MISS_CONFIRM_READS reads in a row miss it, each
# a fresh read at least MISS_CONFIRM_SECONDS after the one before.
MISS_CONFIRM_READS = 2
MISS_CONFIRM_SECONDS = 5.0
# While the venue still reports a stop or target of a missing position active, it is kept open,
# but not forever: a venue may leave the sibling order live after a stop or target fills. Once
# the position has been missing for this long without a break, it is booked closed anyway and
# its leftover orders are cancelled.
MISS_PROTECTED_MAX_SECONDS = 600.0
# Misses count as one run only while the reads go on: when more than this many seconds (or three
# of the connection's reconcile intervals, if longer) pass between two reads that miss it (the
# computer slept, the venue or the network was down), the count and the clock above start over.
MISS_GAP_SECONDS = 120.0
# A close the venue made is labelled a stop or a target hit only when its exit price is within
# this fraction of the entry-to-stop distance of that level; otherwise "closed at the exchange".
LABEL_TOLERANCE = 0.25
# The daily loss (limits.max_daily_loss_usd) is what each account is worth now against what it
# was worth when the UTC day began, so fees, funding and open trades count, not only closed
# trades. Kept here per connection: {"day", "start", "start_at", "last", "last_at"}.
DAY_EQUITY = "day_equity.json"
DAY_EQUITY_SAVE_SECONDS = 60.0   # an unchanged reading is written again only this often
#: What a position keeps of its entry's liquidation check (``liquidation.check``).
LIQ_KEPT = ("state", "basis", "liquidation", "leverage", "margin_mode", "buffer_pct", "stop_distance_pct",
            "liquidation_distance_pct", "max_leverage", "show", "says", "why")

# The loss floor (limits.max_total_loss_usd). When a connection's measured loss reaches it,
# reconcile closes every position this app opened there and latches the connection: no new
# entry until the user raises the floor or re-measures the account in the dashboard. A close
# on bad data costs money too, so it needs FLOOR_CONFIRM_READS reads in a row at or past the
# floor, each a new venue read at least FLOOR_CONFIRM_SECONDS after the one before (longer
# than any adapter keeps a cached reply), with finite numbers and a known baseline. A read
# that fails, or that is not a finite number above zero, never counts and restarts the count.
FLOOR_LATCH = "floor_latch.json"
FLOOR_CONFIRM_READS = 2
FLOOR_CONFIRM_SECONDS = 15.0
FLOOR_REASON = "loss floor reached"


def _finite(x) -> bool:
    try:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    except OverflowError:   # a whole number too long for a float
        return False


#: Said wherever a position held for the user's answer (``account_ask``) is not closed. It may be
#: the user's own trade, so no close is ever sent for it, not even by the kill switch.
HELD_NOT_COVERED = ("Stop all trading does not cover this position, because the app cannot tell whether it is "
                    "the one it opened. Say on the dashboard whether it is this app's, or close it on the venue")


class TradeError(RuntimeError):
    pass


#: The simulated exit that is the strategy's own decision, and the only one caught up when the
#: live engine missed it. Not caught up: a simulated stop, stop gap or target (the venue runs
#: the real stop and target on its own prices), a trailing stop (the live trail is a stop at
#: the venue too: ``manage_exits`` moves it from the best close since entry, and the venue
#: fills it), and a time limit (``manage_exits`` counts bars from the live position's own
#: open and closes it at the limit, also after a sleep).
SIGNAL_EXIT = "signal"


def missed_exit(pos: Dict, strategy: str, symbol: str, timeframe: str, candle_ts: List[int],
                sim_trades: List[Dict], now_side: Optional[str] = None) -> Tuple[Optional[Dict], str]:
    """Whether the live position ``pos`` came from a trade that the strategy's simulated
    history shows has since ended by an exit SIGNAL, and so should be closed now. Returns
    (that simulated trade, why) or (None, why not). Strict, because a wrong close costs money:

    * same strategy and market, the position's own timeframe when it was recorded, its fill
      confirmed (not provisional);
    * its entry signal (``pos["signal"]``: ``strategy:symbol:bar_ts:enter_side``) names a bar
      in ``candle_ts``, and the simulated trade on the same side filled on the very next candle
      (where the simulation fills a signal), exactly one such trade;
    * that trade ended by an exit signal (``SIGNAL_EXIT``), on a bar later than its entry;
    * the strategy is not on the same side again now (``now_side``: the side of its open or
      about to fill simulated trade). Then the position is what the strategy wants today, and
      its next exit signal closes it: closing it here would only pay the costs twice.

    Anything else, including a simulated stop, target, trailing stop or time limit, an open
    simulated trade, a missing or malformed signal id, or an entry older than the history, is
    (None, reason)."""
    if pos.get("strategy") != strategy:
        return None, "another strategy's position"
    if str(pos.get("symbol") or "").upper() != symbol.upper():
        return None, "another market"
    if pos.get("provisional"):
        return None, "its fill is not confirmed yet"
    if pos.get("timeframe") and pos["timeframe"] != timeframe:
        return None, f"opened on {pos['timeframe']}, the strategy now runs on {timeframe}"
    side = pos.get("side")
    sid = pos.get("signal")
    if side not in ("long", "short") or not isinstance(sid, str):
        return None, "no entry signal on record"
    prefix, _, rest = sid.rpartition(":")
    head, _, bar = prefix.rpartition(":")
    if head != f"{strategy}:{symbol}" or rest != f"enter_{side}":
        return None, f"entry signal {sid!r} does not match this strategy, market and side"
    try:
        bar_ts = int(bar)
    except ValueError:
        return None, f"entry signal {sid!r} has no bar time"
    ts = sorted(int(x) for x in candle_ts)
    try:
        i = ts.index(bar_ts)
    except ValueError:
        return None, "its entry bar is not in the strategy's history"
    if i + 1 >= len(ts):
        return None, "its entry has not filled in the strategy's history yet"
    fill_ts = ts[i + 1]
    same = [t for t in sim_trades or [] if t.get("entry_ts") == fill_ts and t.get("side") == side]
    if len(same) != 1:
        return None, ("no closed simulated trade from that entry (it may still be open there, or the "
                      "simulation never took it)" if not same
                      else "more than one simulated trade from that entry")
    t = same[0]
    if t.get("exit_reason") != SIGNAL_EXIT:
        return None, ("its simulated trade is still open" if t.get("exit_reason") == "end"
                      else f"its simulated trade ended by {t.get('exit_reason')}, which is not caught up here")
    exit_ts = t.get("exit_ts")
    if not (isinstance(exit_ts, (int, float)) and not isinstance(exit_ts, bool) and exit_ts > fill_ts):
        return None, "the simulated exit is not after the entry"
    if now_side == side:
        return None, f"the strategy left that trade but is {side} again now; its next exit closes this position"
    return t, "the trade it came from ended by an exit signal the live engine missed"


def _trade_changed(row: Dict, since: int) -> bool:
    """Whether a live trade was started, switched on or off, set to ask or auto, or moved to another
    version at or after ``since`` (whole seconds: the same second counts as after)."""
    switched = row.get("locked_at") if row.get("lock_origin") == "switch" else 0
    return max(float(x or 0) for x in (row.get("since"), row.get("changed_at"), switched)) >= since


def opened_before_close(pos: Dict, bar_ts: int, tf_ms: int) -> bool:
    """Whether the candle ``bar_ts`` closed after ``pos`` opened, so an exit may be decided on it.
    Both its open time and the candle its entry signal was made on must be older; without a
    readable open time the answer is no."""
    opened = pos.get("opened_at")
    if not _finite(opened) or bar_ts + tf_ms <= opened * 1000:
        return False
    try:
        return bar_ts > int(str(pos.get("signal") or "").split(":")[-2])
    except (IndexError, ValueError):   # a position found at the venue has no signal on record
        return True


#: Journal fields that can hold text a venue sent back.
_VENUE_TEXT = ("error", "reason", "reasons", "detail", "warnings", "message", "note", "account_loss_error")


def _private_text(obj):
    """``obj`` with the venue text in it hidden at any depth (positions, approvals): text only."""
    from .plain_words import hide_text_fields
    return hide_text_fields(obj, _VENUE_TEXT)


def _err_text(err: BaseException) -> str:
    """An error's text as kept on the books, with anything key-like hidden."""
    from .plain_words import hide
    return hide(str(err))


def _other_version(pos: Dict, sig: Dict) -> bool:
    """True when both the position (or the live row) and the signal carry a version id and they differ. A signal of
    a row that follows the files (the lock is off) acts on any version, as before versions were kept."""
    if sig.get("any_version"):
        return False
    a, b = pos.get("fingerprint"), sig.get("fingerprint")
    return bool(a and b and a != b)


def _off_by_rule(row: Dict) -> str:
    """The user's own switch-off rule and its reason, said the same way wherever it stops an entry."""
    return f"switched off by your rule: {(row.get('switched_off') or {}).get('reason') or 'it fired'}"


def _journal(event: str, **fields) -> Dict:
    """Append one entry, linked to the one before it (logchain.py). On a full disk it is kept in memory
    and written later (kept.py): no line of this log, and nothing about its link, may stop a close."""
    if fields.get("connection") and "account" not in fields:
        # which account on the connection this is about (accounts.py); none for a connection
        # whose account is not known yet, and then the row is attributed when it is read
        k = accounts.key_for(fields["connection"])
        if k:
            fields["account"] = k
    elif "account" in fields and fields["account"] is None:
        fields.pop("account")
    # the text a venue sent back (an error, a reason, a detail, a warning) may echo a key: it is
    # hidden before it is written, so no key ever lands in the journal. Ids, prices and symbols stay.
    from .plain_words import hide_text_fields
    fields = hide_text_fields(fields, _VENUE_TEXT)
    entry = {"at": int(time.time()), "event": event, **fields}
    kept.line(state.home() / JOURNAL, entry, lambda p, e: logchain.append(p, e, default=str))
    return entry


def _journal_rows() -> Tuple[List[Dict], List[Optional[int]]]:
    """Every readable entry, oldest first, and for each line that cannot be read (cut off by a
    crash, or not an entry) the time of the next readable entry: the latest it can have been
    written (None when it is after the last one, so it may be from now). Unreadable lines are
    skipped, never fatal."""
    p = state.home() / JOURNAL
    unsaved = kept.lines(p)   # only in memory yet: they count like the rest
    if not p.exists():
        return unsaved, []
    rows: List[Dict] = []
    torn: List[Optional[int]] = []
    waiting = 0   # unreadable lines not yet followed by a readable entry
    for line in p.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            r = None
        if isinstance(r, dict) and isinstance(r.get("event"), str) and _finite(r.get("at")):
            rows.append(logchain.plain(r))
            torn += [int(r["at"])] * waiting
            waiting = 0
        else:
            waiting += 1
    if unsaved:
        return rows + unsaved, torn + [int(unsaved[0]["at"])] * waiting
    return rows, torn + [None] * waiting


def journal(limit: int = 100) -> List[Dict]:
    """The newest ``limit`` readable entries, newest first. Lines that cannot be read are
    skipped (``Trader._ctx`` counts them, reports them once and keeps the limits safe)."""
    return _journal_rows()[0][-limit:][::-1]


def _timing_marks(sig: Dict, decided_mono: float, wait_asked=None, wait_given=None, decided=None) -> Dict:
    """The wall marks for a trade's delay (candle close and when the decision was made), the
    signal's own price, plus a private monotonic start (``_decided_mono``) the order path measures
    its in-process legs from. ``decided`` is the moment the signal reached the trader; without it,
    the signal's own ``created_at`` (whole seconds).
    Recording these must never be able to fail or slow an order, so it only reads the signal."""
    m = {"candle_close": signals.candle_close(sig), "decided": sig.get("created_at") if decided is None else decided,
         # what the backtest fills at; the position's expected_price is the price just before the send
         "signal_price": sig.get("ref_price"), "_decided_mono": decided_mono}
    if wait_asked is not None:
        m["wait_asked"] = wait_asked
    if wait_given is not None:
        m["wait_given"] = wait_given
    return m


def _timing_public(tmg: Optional[Dict], place_s, venue_s, retries: int) -> Optional[Dict]:
    """The timing dict to write on a journal row: the wall marks, the two in-process legs (a
    number of seconds, never a raw clock reading) and the retry count. Private keys (``_``) are
    dropped so no monotonic reading is ever stored. ``None`` in, ``None`` out."""
    if tmg is None:
        return None
    out = {k: v for k, v in tmg.items() if not k.startswith("_")}
    out["place_s"] = round(place_s, 4) if place_s is not None else None
    out["venue_s"] = round(venue_s, 4) if venue_s is not None else None
    out["retries"] = int(retries)
    return out


def expire_pending_for(strategy: str, symbol: str, connection: str, reason: str) -> int:
    """Cancel every still-pending approval for this exact strategy, symbol and connection, so a
    connection being removed from an entry cannot have a request approved onto it afterwards.
    Returns how many were cancelled. ``Trader.decide`` re-checks the same thing at the moment of
    placing, so this is the tidy, user-visible half of the guard, not its only line of defence."""
    symbol = (symbol or "").upper()
    all_ = state.read_json(APPROVALS, {})
    cancelled = 0
    for a in all_.values():
        sig = a.get("signal") or {}
        if (a.get("status") == "pending" and a.get("connection") == connection
                and sig.get("strategy") == strategy and (sig.get("symbol") or "").upper() == symbol):
            a["status"] = "expired"
            a["decided_at"] = int(time.time())
            a["reason"] = reason
            cancelled += 1
    if cancelled:
        state.write_json(APPROVALS, _private_text(all_))
        _journal("approvals_cancelled", strategy=strategy, symbol=symbol, connection=connection,
                 count=cancelled, reason=reason)
    return cancelled


#: What the journal says for each of ``adapters.CLOSE_REASONS`` when the venue closed it.
CLOSE_LABELS = {"stop_loss": "stop-loss hit at the exchange", "take_profit": "target hit at the exchange",
                "trailing_stop": "trailing stop hit at the exchange", "app": "closed by this app",
                "system": "closed by the exchange", "elsewhere": "closed elsewhere"}


def _close_reason(pos: Dict, fills: Optional[Dict], exit_px: Optional[float]):
    """Why a position the venue reports closed was closed: (words, journal fields).

    The venue's own record wins (``exit_fills`` -> ``close_reason``). A close by anything
    other than this app reads "closed elsewhere (<who>)", including a stop or target someone
    else set or moved. Only when the venue says nothing is the reason guessed from where the
    exit price landed, and the entry says so (``reason_estimated: true``)."""
    fills = fills or {}
    kind, by_app, who = fills.get("close_reason"), fills.get("closed_by_app"), fills.get("closed_by")
    if kind in adapters.CLOSE_REASONS:
        fields = {"close_reason": kind, "reason_estimated": False}
        if who:
            fields["closed_by"] = who
        if kind == "elsewhere" or (by_app is False and kind != "system"):
            fields["closed_elsewhere"] = True
            return f"closed elsewhere ({who or 'not by this app'})", fields
        if kind == "system" and who:
            return f"{CLOSE_LABELS[kind]} ({who})", fields
        return CLOSE_LABELS[kind], fields
    unknown = "closed at the exchange", {"close_reason": None, "reason_estimated": True}
    if exit_px is None:
        return unknown
    # A guess from the exit price. A stop or a target hit only when the price is near that
    # level (LABEL_TOLERANCE of the entry-to-stop distance), the nearer of the two. The
    # distance is the one at entry (``initial_stop``): a trailed stop may sit near the entry.
    # A trailed stop is still the stop that fired, but it reads as the trailing stop (#54).
    tol = LABEL_TOLERANCE * abs(float(pos["entry"]) - float(pos.get("initial_stop") or pos["stop"]))
    to_stop = abs(exit_px - pos["stop"])
    to_target = abs(exit_px - pos["target"]) if pos.get("target") else float("inf")
    if min(to_stop, to_target) <= tol:
        if to_stop <= to_target:
            kind = "trailing_stop" if pos.get("trailed") else "stop_loss"
        else:
            kind = "take_profit"
        return CLOSE_LABELS[kind], {"close_reason": kind, "reason_estimated": True}
    # With no target on the position, a stop-loss never fills on the profit side of the
    # entry, so a close in profit is the take-profit (it used to read "stop-loss hit" for
    # every profitable close without a target). A *trailed* stop is moved into profit on
    # purpose, so for it the line is the trailed stop, not the entry.
    d = 1 if pos["side"] == "long" else -1
    ref = pos["stop"] if pos.get("trailed") else pos["entry"]
    if not pos.get("target") and (exit_px - ref) * d > 0:
        return CLOSE_LABELS["take_profit"], {"close_reason": "take_profit", "reason_estimated": True}
    # Anywhere else (closed by hand on the venue, a liquidation, or an estimate from a price
    # that has moved on): no label is guessed.
    return unknown


#: ``_handle_signal``'s answer when only the entry is left to do and the caller asked to stop there.
_ENTRY_IS_NEXT: Dict = {"event": "entry_is_next"}


class Trader:
    def __init__(self, cfg: Dict, publish: Callable[[str, Dict], None] = lambda e, p: None):
        self.cfg = cfg
        self.publish = publish
        self.lock = threading.RLock()
        self._adapters: Dict[str, adapters.BaseAdapter] = {}
        self._checked_at: Dict[str, float] = {}   # connection -> when reconcile last read it
        self._checks: Dict[str, Dict] = {}         # connection -> the status of that read (``checks``)
        self._live: Dict[str, Optional[Dict]] = {}  # position key -> what that read said
        self._exit_bar: Dict[str, int] = {}  # position key -> last closed bar its exits were checked on
        self._missing: Dict[str, Dict] = {}  # position key -> reads in a row that did not show it
        self._floor_hits: Dict[str, Dict] = {}  # connection -> reads in a row at or past the floor
        # (signal id, connection) -> the book check's look, put here before the lock by
        # handle_signal and decide, used by _open (book_check.py)
        self._book_looks: Dict[Tuple[str, str], Dict] = {}

    def _refresh_config(self) -> None:
        """Re-read the hard limits (and execution) from config.yaml so a change the user just
        made with ``opentradingagents limits --set`` or in the dashboard takes effect on the
        very next order, not only after a restart. ``self.cfg`` is the same dict object the
        dashboard's ``Live`` holds, so we update its ``limits``/``execution`` keys in place
        and both see the fresh values. config.yaml is tiny, so this is cheap to do per signal.

        Fail closed: a broken or half-written config file must never crash the engine or
        loosen a limit. On any read error we keep the last good values that are already on
        ``self.cfg`` -- never the shipped defaults, which could be looser than what the user
        chose."""
        try:
            path = state.config_path()
            user = state.yaml.safe_load(path.read_text()) if path.exists() else None
            fresh = state.load_config()
        except Exception:
            return  # keep the last good limits; a bad file never loosens or crashes
        if path.exists() and not (isinstance(user, dict) and isinstance(user.get("limits"), dict)):
            # An empty or cut-off file parses without error but has no limits in it, and
            # load_config would then fill in the shipped defaults ($100 a trade). Keep what
            # was being enforced instead.
            return
        for section in ("limits", "execution"):
            if isinstance(fresh.get(section), dict):
                self.cfg[section] = fresh[section]

    # ------------------------------------------------------------ connections
    def connections(self) -> Dict[str, Dict]:
        return state.read_json(CONNECTIONS, {})

    def add_connection(self, name: str, conn: Dict, secret: Dict[str, str], source: Optional[str] = None) -> Dict:
        name = name.strip()
        if not secrets.name_ok(name):
            raise TradeError("give the connection a simple name (letters, numbers, spaces, - or _)")
        why = adapters.mixed_up(conn, secret)   # before any key is used: keys go only where they were typed for
        if why:
            raise TradeError(f"this request mixes two connections: {why}. No key was used or saved. Reload the "
                             f"dashboard page, choose one venue or one adapter, and type its keys again")
        dex = conn.get("dex")   # which of a venue's markets this connection trades (Hyperliquid's HIP-3 dexes)
        conn = {"kind": conn.get("kind", "ccxt"), "exchange": conn.get("exchange"), "adapter": conn.get("adapter"),
                "testnet": bool(conn.get("testnet", True)), "leverage": float(conn.get("leverage") or 1),
                "margin_mode": conn.get("margin_mode") or "isolated", "added_at": int(time.time())}
        if dex:
            conn["dex"] = str(dex)
        if conn["leverage"] < 1 or conn["leverage"] > 125:
            raise TradeError("leverage must be between 1 and 125")
        try:
            result = adapters.build(conn, secret).check()  # test BEFORE saving anything
        except adapters.AdapterError as e:
            hint = ""
            if not conn["testnet"] and any(w in str(e).lower() for w in ("api-key", "apikey", "api key", "invalid key",
                                                                          "-2008", "-2014", "-2015", "10003")):
                hint = (" If these are Demo Trading or testnet keys, switch 'practice with fake money' on: "
                        "practice keys only work on the practice servers.")
            raise TradeError(f"{e}.{hint}") from e
        if isinstance(result.get("balance"), (int, float)):
            conn["baseline_equity"] = float(result["balance"])   # the floor is measured from here
            conn["baseline_at"] = int(time.time())
            if result.get("currency"):   # and later reads of it in this currency only
                conn["baseline_currency"] = str(result["currency"])
        # What the connect check already read about the account, saved so the Connections tree
        # and step 4 can label it ("Eval $100 · #9XYV") without ever calling the venue again.
        self._store_account_label(conn, result)
        secrets.save(name, secret)
        self._reset_day(name, result.get("balance"))
        all_ = self.connections()
        all_[name] = conn
        state.write_json(CONNECTIONS, all_)
        self._adapters.pop(name, None)
        # connecting again measures a new baseline in the dashboard: a floor reached before is
        # measured from the old one, so it no longer applies
        self.release_floor(name, "the connection was added again in the dashboard, with a new baseline")
        # the account the keys check read; added again on another account than the one on
        # record, it is held until the user decides
        try:
            accounts.on_added(name, result, conn)
        except Exception as e:  # noqa: BLE001 - the connection is saved; the next good read fixes the record
            _journal("failed", connection=name, action="accounts", error=str(e))
        self._take_over_goal(name)
        _journal("connection_added", connection=name, exchange=conn["exchange"] or conn["adapter"],
                 testnet=conn["testnet"], **({"source": source} if source else {}))
        try:
            self.apply_account_changes()
        except Exception:  # noqa: BLE001 - done again on the next reconcile round
            pass
        return {"ok": True, "connection": name, **result}

    @staticmethod
    def _take_over_goal(connection: str) -> None:
        """How much to make, asked before there was an account, goes to the first one connected (goals.py). It touches no limit,
        and never the connecting or the read it comes with."""
        try:
            from . import goals
            goals.take_over(connection, "onboarding")
        except Exception:  # noqa: BLE001 - it waits, and is tried again after the next good read
            pass

    def remove_connection(self, name: str, source: Optional[str] = None) -> None:
        # an unknown name touches nothing: it may never reach the key store, which builds a path from it
        if name not in self.connections():
            raise TradeError(f"no connection called {name!r}")
        if any(p["connection"] == name for p in self.positions().values()):
            raise TradeError("close the positions on this connection first (or use the kill switch)")
        all_ = self.connections()
        all_.pop(name, None)
        state.write_json(CONNECTIONS, all_)
        secrets.delete(name)
        self._adapters.pop(name, None)
        self._reset_day(name, None)
        accounts.on_removed(name)
        self.release_floor(name, "the connection was removed in the dashboard")
        _journal("connection_removed", connection=name, **({"source": source} if source else {}))

    def adapter(self, name: str) -> adapters.BaseAdapter:
        if name not in self._adapters:
            conn = self.connections().get(name)
            if not conn:
                raise TradeError(f"no connection called {name!r}")
            secret = secrets.load(name)
            if secret is None:
                raise TradeError(f"the keys for {name!r} are missing from the keychain; reconnect it")
            self._adapters[name] = adapters.build(conn, secret)
        return self._adapters[name]

    @staticmethod
    def _store_account_label(conn: Dict, result: Dict) -> None:
        """Copy the account label fields a ``check()`` reported onto the saved connection.
        Only the label, size and id -- never the floor baseline, which is set once at connect
        time so a later Test cannot quietly re-measure it and mask a loss."""
        for k in ("account_label", "capital_usd", "account_id"):
            if result.get(k) is not None:
                conn[k] = result[k]

    def test_connection(self, name: str) -> Dict:
        """Re-check the keys and refresh the stored account label (size, id, label) from what
        the check read. A user-initiated single call; it never touches the floor baseline."""
        res = self.adapter(name).check()
        all_ = self.connections()
        conn = all_.get(name)
        if conn is not None:
            before = {k: conn.get(k) for k in ("account_label", "capital_usd", "account_id")}
            self._store_account_label(conn, res)
            if {k: conn.get(k) for k in before} != before:
                state.write_json(CONNECTIONS, all_)
        return res

    # ------------------------------------------------------------ state
    def positions(self) -> Dict[str, Dict]:
        return state.read_json(POSITIONS, {})

    def _save_positions(self, p: Dict, hold: bool = False) -> None:
        """On a full disk the records are kept in memory and everything goes on (kept.py)."""
        state.write_json_or_keep(POSITIONS, _private_text(p), hold)

    def approvals(self, pending_only: bool = True) -> List[Dict]:
        now = time.time()
        all_ = state.read_json(APPROVALS, {})
        changed = False
        for a in all_.values():
            if a["status"] == "pending" and now > a["expires_at"]:
                a["status"] = "expired"
                changed = True
        if changed:
            state.write_json_or_keep(APPROVALS, _private_text(all_))
        rows = sorted(all_.values(), key=lambda a: -a["created_at"])
        return [a for a in rows if a["status"] == "pending"] if pending_only else rows[:50]

    def kill_on(self) -> bool:
        return bool(state.read_json("kill.json", {}).get("on"))

    # --------------------------------------------------- stop new trades
    def _stop_entries_raw(self) -> Dict:
        """The switch file as it is on disk. A file that cannot be read, or is not an object,
        fails safe to ON: new trades are stopped, with a plain message, until it is cleared."""
        try:
            d = state.read_json(STOP_ENTRIES, {})
        except (ValueError, OSError):
            d = None
        if not isinstance(d, dict):
            return {"on": True, "until": None, "corrupt": True,
                    "message": "the stop-new-trades setting could not be read, so new trades are stopped to be "
                               "safe. Press Allow new trades in the dashboard to clear it."}
        return d

    @staticmethod
    def _effective(raw: Dict, now: float) -> Tuple[bool, Optional[int]]:
        """Resolve a switch record to (on, until) with no side effect: a passed end reads as off."""
        if not isinstance(raw, dict) or not raw.get("on"):
            return False, None
        until = raw.get("until")
        until = int(until) if _finite(until) else None
        if until is not None and now >= until:
            return False, None
        return True, until

    def stop_entries_state(self) -> Dict:
        """Whether new entries are stopped right now. Read fresh every time, because the CLI and
        the dashboard are separate processes: a flip in one is seen by the other, and it survives
        a restart. A passed end time already means off; it is journalled once, without rewriting the
        switch (so a new stop written at the same moment is never overwritten).
        Returns {"on", "until", "corrupt"?, "message"?}."""
        d = self._stop_entries_raw()
        if d.get("corrupt"):
            return {"on": True, "until": None, "corrupt": True, "message": d["message"]}
        on, until = self._effective(d, time.time())
        if bool(d.get("on")) and not on and _finite(d.get("until")):
            self._announce_resume(int(d["until"]))   # the end just passed: say so once (not under a lock here)
        return {"on": on, "until": until}

    def entries_stopped(self) -> bool:
        return bool(self.stop_entries_state().get("on"))

    def _announce_resume(self, until: int) -> None:
        """A set end time has passed, so entries are on again. Say so in the journal exactly once
        for that end, keyed by the end itself in a marker file. The switch is NOT rewritten here: a
        passed end already reads as off, and rewriting could clobber a fresh stop another process
        just wrote. The marker and the journal line are written under the cross-process lock."""
        with _stop_entries_lock():
            try:
                marker = state.read_json(STOP_ENTRIES_RESUMED, {})
            except (ValueError, OSError):
                marker = {}
            if isinstance(marker, dict) and marker.get("until") == until:
                return
            # only if the switch really still carries this passed end (not a newer stop)
            raw = self._stop_entries_raw()
            if not (raw.get("on") and raw.get("until") == until):
                return
            state.write_json_or_keep(STOP_ENTRIES_RESUMED, {"until": until, "at": int(time.time())})
            ev = _journal("stop_entries", on=False, source="schedule", until=until,
                          reason="the time you set passed, so new trades can open again")
        self.publish("trade", ev)

    def set_stop_entries(self, on: bool, duration_s: Optional[float] = None,
                         source: str = "user", model: str = "", link_full: bool = False) -> Dict:
        """Turn the stop-new-trades switch on or off. It never touches exits, stops, reconcile, the
        kill switch or the loss floor: every open position keeps running.

        ``duration_s`` sets an end after which entries resume on their own (only when turning on;
        None means until switched off). Turning on NEVER makes an existing stop end sooner: a shorter
        or earlier end is refused and the later end is kept (so a tiny duration can never be used to
        allow new trades without the explicit resume). Turning off needs ``source`` "dashboard":
        lifting the stop is the user's step, never the CLI's. Over the remote link (``source``
        "remote") it also needs ``link_full``: the remote handler says so only for a browser that has
        full control unlocked with the passphrase. Who flipped it is journalled.
        Returns {"stop_entries", "until", "kept"}."""
        if not on and source != switchoff.USER_SOURCE and not (source == "remote" and link_full):
            raise TradeError("allowing new trades is the user's step: press Allow new trades in the dashboard")
        now = int(time.time())
        if on and duration_s is not None:
            d = float(duration_s)
            if not math.isfinite(d) or d < STOP_ENTRIES_MIN_SECONDS or d > STOP_ENTRIES_MAX_SECONDS:
                raise TradeError(f"a stop-new-trades duration must be between {STOP_ENTRIES_MIN_SECONDS} seconds "
                                 f"and {STOP_ENTRIES_MAX_SECONDS // 86400} days")
            new_until: Optional[int] = now + int(d)
        else:
            new_until = None
        with _stop_entries_lock():
            raw = self._stop_entries_raw()
            # a file that cannot be read already stops new trades with no end, so a short stop must not end it
            cur_on, cur_until = (True, None) if raw.get("corrupt") else self._effective(raw, now)
            cur = {"on": cur_on, "until": cur_until}   # effective: a passed end reads as off, no side effect
            kept = False
            if on and cur["on"]:
                cur_until = cur["until"]
                if cur_until is None:
                    # already open-ended: any end is sooner, so keep open-ended
                    kept = new_until is not None
                    new_until = None
                elif new_until is None or new_until > cur_until:
                    pass   # extending (to open-ended, or later): allow
                else:
                    kept = True   # shorter or equal: keep the later end
                    new_until = cur_until
            changed = bool(raw.get("corrupt")) or not (on and cur["on"] and cur["until"] == new_until)
            rec = {"on": bool(on), "at": now}
            if new_until is not None:
                rec["until"] = new_until
            (state.write_json_or_keep if on else state.write_json)(STOP_ENTRIES, rec)
            if on:
                # a fresh stop starts a fresh self-resume; forget the last announced end
                state.write_json_or_keep(STOP_ENTRIES_RESUMED, {})
            ev = None
            if changed:
                fields = {"on": bool(on), "source": source}
                if new_until is not None:
                    fields["until"] = new_until
                if model:
                    fields["model"] = model
                ev = _journal("stop_entries", **fields)
        if ev is not None:
            self.publish("trade", ev)
        return {"stop_entries": bool(on), "until": new_until, "kept": kept}

    def account_state(self, connection: str, ad=None) -> Dict:
        """What this connection has lost since it was added, and how close the exchange's
        own floor is. Both None when they cannot be read: the gate then says so. When the loss
        cannot be measured (no baseline, or the balance read failed or was not a finite
        number), ``account_loss_error`` says why, so a set floor refuses the entry instead of
        letting it through unmeasured.

        ``ad`` lets a practice run read through a read-only wrapper; the default builds the
        real adapter. This method only reads, so it is safe on either."""
        conn = self.connections().get(connection) or {}
        base = self.floor_baseline(conn)
        out = {"account_loss": None, "venue_loss_room": None, "baseline_equity": conn.get("baseline_equity"),
               "equity": None, "account_loss_error": None}
        try:
            ad = ad if ad is not None else self.adapter(connection)
        except (adapters.AdapterError, TradeError, KeyError) as e:
            out["account_loss_error"] = str(e)
            return out
        try:
            out["venue_loss_room"] = ad.loss_room()
        except (adapters.AdapterError, TradeError, KeyError):
            pass
        # one balance read serves both: the daily loss notes the equity (``equity``) even with
        # no baseline, the floor measures the loss from it
        try:
            equity = ad.balance("")
            unread = None if _finite(equity) else f"the balance read back {equity!r}, not an amount"
        except (adapters.AdapterError, TradeError, KeyError, NotImplementedError) as e:
            unread = f"the balance could not be read ({e})"
        if unread is None:
            out["equity"] = float(equity)
        waits = accounts.unmeasured(connection)
        if waits:   # the start on record is another account's
            out["account_loss_error"] = waits
            return out
        if base is None:
            out["account_loss_error"] = ("no starting balance was recorded for it" if conn.get("baseline_equity") is None
                                         else "its recorded starting balance is not an amount above zero")
            return out
        if unread is not None:
            out["account_loss_error"] = unread
            return out
        out["account_loss"] = round(base - float(equity), 6)
        return out

    def _day_rows(self) -> Dict[str, Dict]:
        try:
            rows = state.read_json(DAY_EQUITY, {})
        except ValueError:   # cut off mid-write: closed trades still count, and it is written afresh
            return {}
        return {k: r for k, r in rows.items() if isinstance(r, dict) and _finite(r.get("start"))
                and _finite(r.get("last")) and _finite(r.get("last_at"))} if isinstance(rows, dict) else {}

    def _note_equity(self, connection: str, equity, now: Optional[float] = None) -> None:
        """Remember an equity reading for the daily loss. The day starts from the reading closest
        to 00:00 UTC: the last one before it or the first one after it, so a loss overnight while
        this was not running still counts. An unreadable number is ignored."""
        if not (_finite(equity) and equity > 0):
            return
        now = time.time() if now is None else now
        day = risk.utc_day_start(now)
        with self.lock:
            rows = self._day_rows()
            row = rows.get(connection)
            if row is None or row.get("day") != day:
                start, start_at = float(equity), now
                if row is not None and 0 <= day - row["last_at"] <= now - day:
                    start, start_at = row["last"], row["last_at"]
                row = {"day": day, "start": start, "start_at": start_at}
            elif row["last"] == equity and now - row["last_at"] < DAY_EQUITY_SAVE_SECONDS:
                return
            rows[connection] = {**row, "last": float(equity), "last_at": now}
            state.write_json_or_keep(DAY_EQUITY, rows)

    def _reset_day(self, connection: str, equity) -> None:
        """Start the day again from ``equity`` (None: forget it). Only when the user connects,
        removes or re-measures an account in the dashboard, since money moved in or out is not a
        profit or a loss. Trades closed today still count."""
        with self.lock:
            rows = self._day_rows()
            had = rows.pop(connection, None)
            if had is not None:
                state.write_json(DAY_EQUITY, rows)
            self._note_equity(connection, equity)

    def today(self, rows: Optional[List[Dict]] = None, torn: Optional[List[Optional[int]]] = None) -> Dict:
        """Today's result (UTC) as the daily loss limit counts it, from what is already on disk.

        Per connection it is the worse of two: the trades closed today, and how far the account
        has moved since the day began. The second includes fees, funding and open trades. The
        first still holds when the account cannot be read, or a deposit hides a loss.
        A journal line that cannot be read and may be from today could be a closed trade. Its
        loss is then still counted by any account whose movement today is known; ``uncounted``
        is True when one connection's is not, so ``risk.check`` refuses entries rather than
        count less than was lost.
        Returns {"pnl", "from_account", "connections": {name: {"pnl", "closed", "account"}},
        "unreadable", "uncounted"}."""
        day = risk.utc_day_start()
        closed: Dict[str, float] = {}
        if rows is None:
            rows, torn = _journal_rows()
        for r in rows:
            if r["event"] == "closed" and r["at"] >= day:
                name = r.get("connection") or ""
                pnl = r.get("pnl")   # one that is not a number is unknown, like None: never summed
                closed[name] = closed.get(name, 0.0) + (pnl if _finite(pnl) else 0)
        moved = {k: round(r["last"] - r["start"], 6) for k, r in self._day_rows().items() if r.get("day") == day}
        out = {}
        for name in sorted(set(closed) | set(moved)):
            c, m = closed.get(name, 0.0), moved.get(name)
            out[name] = {"pnl": round(c if m is None else min(c, m), 6), "closed": round(c, 6), "account": m}
        unreadable = sum(1 for at in torn or [] if at is None or at >= day)   # may be from today
        return {"pnl": round(sum(r["pnl"] for r in out.values()), 6), "connections": out,
                "from_account": any(r["account"] is not None and r["account"] < r["closed"] for r in out.values()),
                "unreadable": unreadable,
                "uncounted": bool(unreadable) and any(moved.get(n) is None for n in self.connections())}

    def _ctx(self, connection: Optional[str] = None) -> Dict:
        rows, torn = _journal_rows()
        self._report_unreadable(rows, torn)
        acct = self.account_state(connection) if connection else {}
        if connection:
            self._note_equity(connection, acct.get("equity"))
        return self._ctx_from(connection, acct, rows, torn)

    def practice_ctx(self, connection: str, ad) -> Dict:
        """The same ctx ``risk.check`` reads for a real entry, but built WITHOUT the two side
        effects ``_ctx`` has: it never records today's equity (``_note_equity``) and never
        journals an unreadable-lines notice (``_report_unreadable``). It reads the account
        through ``ad``, a read-only wrapper, so a practice run changes nothing on disk or at
        the venue. The dict is assembled by the very same ``_ctx_from`` the live path uses, so
        the two cannot drift."""
        rows, torn = _journal_rows()
        return self._ctx_from(connection, self.account_state(connection, ad=ad), rows, torn)

    def _room_risk(self, connection: Optional[str], held: Dict[str, Dict]) -> Dict:
        """What the positions open on ``connection`` still take from its room (``risk.room_exposure``).
        Call it right after ``account_state``: the price of each position is taken from the same
        account read as the equity when the adapter keeps one (``open_mark``, never a venue call),
        else from the last position check, which can only make the figure stricter."""
        rows = []
        for key, pos in held.items():
            if pos.get("connection") != connection:
                continue
            mark = None
            try:
                mark = self.adapter(connection).open_mark(pos["symbol"], pos["side"])
            except Exception:  # noqa: BLE001 - no price from that read: the last one seen, or the entry
                pass
            same = mark is not None
            if not same:
                mark = risk.mark_of(self._live.get(key))
            rows.append((pos, mark, same))
        return risk.room_exposure(rows)

    def _ctx_from(self, connection: Optional[str], acct: Dict, rows: List[Dict],
                  torn: List[Optional[int]]) -> Dict:
        today = self.today(rows, torn)
        hour = time.time() - 3600
        book = self.positions()
        held = list(book.values())
        return {"kill": self.kill_on(), "stop_entries": self.stop_entries_state(),
                "open_positions": len(held), **risk.exposure(held),
                # the account on this connection: held after it ended or changed (fail closed), and
                # the loss floor the user set for it when it started (tightens the shared one only)
                "account_block": (accounts.entry_block(connection) or self._unsure_block(connection, held))
                                 if connection else None,
                "account_floor_usd": accounts.floor_for(connection) if connection else None,
                # the journal, now and connection the entry pauses are worked out from (risk.check)
                "connection": connection, "now": time.time(), "journal_rows": rows, "journal_torn": torn,
                # the user's event pause (events.py), read from its local file: never the network
                "event_rule": events.load_rule()["rule"],
                # the floors are per account, so the room check counts this connection's stops only
                **self._room_risk(connection, book),
                "account_loss": acct.get("account_loss"), "venue_loss_room": acct.get("venue_loss_room"),
                "account_loss_error": acct.get("account_loss_error"),
                "floor_latched": self.floor_latches().get(connection) if connection else None,
                "pnl_today": today["pnl"], "pnl_today_from_account": today["from_account"],
                "pnl_today_uncounted": today["uncounted"],
                # an entry whose fill is unknown may be a real order: it counts too. An unreadable
                # line that may be from the last hour counts as one order: never fewer
                "orders_last_hour": sum(1 for r in rows if r["event"] in ("opened", "open_unknown")
                                        and r["at"] >= hour)
                                    + sum(1 for at in torn if at is None or at >= hour)}

    def _report_unreadable(self, rows: List[Dict], torn: List[Optional[int]]) -> None:
        """Say once that journal lines could not be read: a new entry only when the count
        differs from the one last reported (so not on every check, and not again after a
        restart for the same lines)."""
        if not torn:
            return
        last = next((r for r in reversed(rows) if r["event"] == "journal_unreadable"), None)
        if last and last.get("count") == len(torn):
            return
        self.publish("trade", _journal(
            "journal_unreadable", count=len(torn),
            message=f"{len(torn)} line{'s' if len(torn) != 1 else ''} of the trade journal could not be read "
                    f"(cut off, most likely by a crash while it was written) and {'are' if len(torn) != 1 else 'is'} "
                    f"skipped. The daily loss and orders per hour count {'them' if len(torn) != 1 else 'it'} on "
                    f"the safe side."))

    # ------------------------------------------------------------ signals
    def entry_conflict(self, connection: str, symbol: str, strategy: str, want: str):
        """How a position already open on ``connection:symbol`` blocks or changes a NEW entry,
        in the engine's own words. Shared by ``handle_signal`` and a practice run so the two
        cannot drift. Returns ``(kind, message)``:

        * ``"other"``  another strategy holds this market: the entry is refused.
        * ``"same"``   this strategy already holds this side: nothing new is opened.
        * ``"flip"``   this strategy holds the opposite side: it would close first, then enter.
        * ``(None, None)``  the market is free.
        """
        pos = self.positions().get(f"{connection}:{symbol}")
        if not pos:
            return None, None
        if pos["strategy"] != strategy:
            return "other", f"{symbol} already has a position from {pos['strategy']}"
        if pos["side"] == want:
            return "same", (f"{symbol} already has a {pos['side']} open from this strategy, so a "
                            f"second one was not opened")
        return "flip", f"{symbol} has a {pos['side']} open from this strategy; a new signal would close it first"

    def handle_signal(self, sig: Dict, settings: Optional[Dict], strategy_risk: Dict,
                      _retry: Optional[Dict] = None) -> Optional[Dict]:
        """Called once per NEW signal. settings = {"connection", "mode": off|ask|auto}.
        ``_retry``: the claimed record of an entry that failed before (entry_retry.py).

        With the book check on (book_check.py), an automatic entry's order book is read here,
        BEFORE the engine's lock, so a slow read never holds an exit, a stop or a close waiting. A
        signal that first closes a position (a reversal, a short the strategy may not take) closes
        it before the read; the entry then goes through the whole path again. Off reads nothing and
        this is exactly the call it always was. A refused entry is not looked at again."""
        if (settings or {}).get("mode") == "auto" and settings.get("connection") and sig.get("action") != "exit" \
                and book_check.load()["rule"]["mode"] != "off" \
                and f"{settings['connection']}:{sig['symbol']}" in self.positions():
            ev = self._handle_signal(sig, settings, strategy_risk, _retry, before_entry=True)
            if ev is not _ENTRY_IS_NEXT:
                return ev
        look = self._book_look(sig, settings) if (settings or {}).get("mode") == "auto" else None
        if look is None:
            return self._handle_signal(sig, settings, strategy_risk, _retry)
        key = (sig["id"], settings["connection"])
        self._book_looks[key] = look
        try:
            return self._handle_signal(sig, settings, strategy_risk, _retry)
        finally:
            self._book_looks.pop(key, None)

    def _book_look(self, sig: Dict, settings: Optional[Dict]) -> Optional[Dict]:
        """The book check's one read for a NEW entry, taken with no lock held. None (nothing read)
        when the check is off, for an exit, or when the connection cannot be built."""
        if not settings or not settings.get("connection") or sig.get("action") == "exit":
            return None
        rule = book_check.load()["rule"]
        if rule["mode"] == "off" or signals.side(sig) is None:
            return None
        try:
            ad = self.adapter(settings["connection"])
        except Exception:  # noqa: BLE001 - the entry itself then fails the way it always did
            return None
        try:   # whether a live deployment is behind it: then its setting is read again after the book
            deployed = self._live_row(sig, settings["connection"]) is not None
        except Exception:  # noqa: BLE001 - not known now, so it must be readable, and Auto, after the read
            deployed = True
        return {**book_check.look(ad, sig["symbol"], rule), "deployed": deployed}

    @staticmethod
    def _live_row(sig: Dict, connection: str) -> Optional[Dict]:
        """The live deployment behind this signal as it is on disk now, or None. Raises when unreadable."""
        from . import deployments
        return next((d for d in deployments.load() if d["mode"] == "live" and d["venue"] == connection
                     and d["strategy"] == sig["strategy"]
                     and (d["symbol"] or "").upper() == sig["symbol"].upper()), None)

    def _changed_during_read(self, sig: Dict, connection: str) -> Optional[str]:
        """Under the lock, right before an entry whose book was read goes on: why it may not any more,
        or None. A change made during the read wins over the read. Never asked for an exit or a close,
        and with the check off there was no read, so nothing is asked."""
        look = self._book_looks.get((sig["id"], connection))
        if look is None or not look.get("deployed"):
            return None
        during = "while the order book was read, so nothing was sent"
        try:
            row = self._live_row(sig, connection)
            mode = row.get("approval") if row else None
        except Exception as e:  # noqa: BLE001 - not known to be on Auto still: nothing is sent
            return (f"the setting of this strategy could not be read after the order book was read ({e}), so "
                    f"nothing was sent")
        if row is None:
            return f"the strategy was removed from this connection {during}"
        if row.get("switched_off"):    # not a choice of the user's a moment ago: their own rule, and why
            return _off_by_rule(row)
        if mode != "auto":
            return f"the setting of this strategy changed from Auto to {'Ask' if mode == 'ask' else 'Off'} {during}"
        if _other_version(row, sig):
            return f"the strategy changed to another version {during}"
        return None

    def _book_judge(self, sig: Dict, settings: Dict, order: Dict) -> Optional[Dict]:
        """The book check's answer for this order, or None when it is off. Only a look taken before
        the lock is used: this runs under the lock and never reads the network. With the check on
        and no look taken (switched on a moment ago, or an internal caller), the book counts as not
        read, which block refuses by default."""
        look = self._book_looks.get((sig["id"], settings["connection"]))
        if look is None:
            rule = book_check.load()["rule"]
            if rule["mode"] == "off":
                return None
            try:
                src = orderbook.for_adapter(self.adapter(settings["connection"]), sig["symbol"])
            except Exception:  # noqa: BLE001
                src = None
            look = {"rule": rule, "symbol": sig["symbol"], "at": time.monotonic(), "src": src,
                    "book": None, "error": "the book was not read before the order was ready"}
        out = book_check.judge(look, order)
        return None if out["action"] == "none" else out

    @staticmethod
    def _leaves(sig: Dict, pos: Optional[Dict]) -> bool:
        """Whether ``sig`` says to leave ``pos``: an exit, or an entry to the other side, of the
        strategy that holds it."""
        if not pos or pos.get("strategy") != sig["strategy"]:
            return False
        return sig["action"] == "exit" or signals.side(sig) not in (None, pos.get("side"))

    def _handle_signal(self, sig: Dict, settings: Optional[Dict], strategy_risk: Dict,
                       _retry: Optional[Dict] = None, before_entry: bool = False) -> Optional[Dict]:
        """``handle_signal`` under the lock. ``before_entry``: do all that comes before the entry (a
        close among it) and answer ``_ENTRY_IS_NEXT`` where the entry would start."""
        decided, decided_mono = time.time(), time.perf_counter()   # the in-process legs are measured from the second
        if not settings or not settings.get("connection"):
            return None
        self._refresh_config()  # size and check against the limits on disk right now
        leaves = self._leaves(sig, self.positions().get(f"{settings['connection']}:{sig['symbol']}"))
        no_entry = None   # why only the way out of this signal may be taken
        if settings.get("mode", "off") == "off":
            # Off means stop TRADING, not abandon a trade. An exit for a position this engine
            # opened still goes through, because the alternative is a live position whose
            # strategy has decided to leave and cannot - left to its stop-loss alone. A turn to
            # the other side is such an exit too: it closes, and opens nothing.
            if not leaves:
                return None
            no_entry = "it is set to Off, so nothing new was opened"
        if time.time() > sig["expires_at"]:
            # An exit never expires for a position this app holds for that strategy: a late
            # exit still beats a position its strategy has left. Entries expire as before. A
            # retry only ever opens, so an expired one is over.
            if not leaves or (_retry is not None and sig["action"] != "exit"):
                return _journal("skipped", signal=sig["id"], reason="signal expired before it could be traded")
            no_entry = no_entry or "the signal came too late to open a new trade"
        with self.lock:
            key = f"{settings['connection']}:{sig['symbol']}"
            pos = self.positions().get(key)
            if _retry is not None:   # a retry only ever opens: never a close or a flip
                why = (f"a position is open on {sig['symbol']} now" if pos else
                       self._entry_stopped(sig, settings["connection"], _retry["first_at"]))
                if why:
                    return {"event": "retry_stopped", "reason": why}   # ``_retry_entry`` says it
            if pos and pos["strategy"] == sig["strategy"] and _other_version(pos, sig):
                # A position keeps the rules of the version it opened under until it closes. A
                # signal of another version of the same strategy neither closes nor flips it; the
                # live loop sends it only its own version's exits (versions.plan).
                return None
            exit_tmg = _timing_marks(sig, decided_mono, decided=round(decided, 3))
            if sig["action"] == "exit":
                if pos and pos["strategy"] == sig["strategy"]:
                    return self._close(key, "exit signal", timing=exit_tmg)
                return None
            if no_entry:
                if not self._leaves(sig, pos):   # closed meanwhile
                    return None
                return self._close(key, f"exit signal (the strategy turned {signals.side(sig)}; {no_entry})",
                                   timing=exit_tmg)
            want = signals.side(sig)
            if want == "short" and not strategy_risk.get("allow_short", True):
                # As in the backtest: a short this strategy may not take means "flat". It closes
                # this strategy's position on the market, and opens nothing.
                if pos and pos["strategy"] == sig["strategy"]:
                    return self._close(key, "exit signal (the strategy turned short, and it does not short)",
                                       timing=exit_tmg)
                return self._no_short(sig, settings)
            kind, msg = self.entry_conflict(settings["connection"], sig["symbol"], sig["strategy"], want)
            if kind == "other":
                return self._reject(sig, settings, [msg])
            if kind == "same":
                return None  # already in it
            if kind == "flip":  # opposite signal from the same strategy: flip = close now, then enter
                closed = self._close(key, "reversed by a new signal")
                if closed.get("event") != "closed":
                    return closed  # still open: entering now would overwrite its record
            if before_entry:
                return _ENTRY_IS_NEXT
            # a change made while the order book was read says so; a retry was asked above
            why = self._changed_during_read(sig, settings["connection"]) \
                or (self._changed_since(sig, settings) if _retry is None else None)
            if why:
                held = accounts.entry_block(settings["connection"])
                if held:       # its account ended or changed, which switched it off: that is what waits for the user
                    return self._reject(sig, settings, [held])
                ev = _journal("skipped", signal=sig["id"], connection=settings["connection"],
                              strategy=sig["strategy"], symbol=sig["symbol"], reason=why)
                self.publish("trade", ev)
                return ev
            return self._tracked_entry(sig, settings, strategy_risk,
                                       _timing_marks(sig, decided_mono, decided=round(decided, 3)), _retry)

    def _changed_since(self, sig: Dict, settings: Dict) -> Optional[str]:
        """Under the lock, right before an entry goes on: why it may not any more, or None. The signal was
        worked out with the setting and the version of a moment ago, and what the user chose since then
        wins. Never asked for an exit or for the close of a reversal: those always go through. Without a
        deployment behind it (the trader driven directly) there is no setting to read."""
        during = "while the signal was worked out, so nothing was sent"
        try:
            row = self._live_row(sig, settings["connection"])
            now = row.get("approval") if row else None
        except Exception as e:  # noqa: BLE001 - not known to be allowed still: nothing is sent
            return f"the setting of this strategy could not be read again before the entry ({e}), so nothing was sent"
        if row is None:
            return f"the strategy was removed from this connection {during}" if settings.get("deployed") else None
        if row.get("switched_off"):    # its own rule did that, and says why
            return _off_by_rule(row)
        was = settings.get("mode")
        if now != was and not (was == "ask" and now == "auto"):   # asking first is the careful side of the two
            words = {"auto": "Auto", "ask": "Ask"}
            return f"the setting of this strategy changed from {words.get(was, 'Off')} to {words.get(now, 'Off')} {during}"
        if _other_version(row, sig):
            return f"the strategy changed to another version {during}"
        return None

    def _enter(self, sig: Dict, settings: Dict, strategy_risk: Dict, timing: Dict,
               retry: Optional[Dict] = None) -> Dict:
        """Size, check and place (or ask for) one entry, under the lock."""
        delayed = self._skip_delayed(sig, settings)
        if delayed:
            return delayed
        self._keep_weights()
        try:
            order = self._size(sig, settings, strategy_risk)
        except adapters.AdapterError as e:
            if not settings.get("entry_record"):
                raise
            return self._entry_failed(sig, settings, e, nothing_sent=True)
        problems = risk.check(self._sending(order, settings) if settings["mode"] == "auto" else order,
                              self._ctx(settings["connection"]), self.cfg)
        if problems:
            return self._reject(sig, settings, problems)
        # entries are placed one at a time, each sized on fresh price and free margin. The
        # signal-time qty is the ceiling: a later adverse re-price may lower the size, never
        # raise it past what was sized (and, in ask, approved) here. A retry keeps the ceiling
        # of the first try.
        cap = order["qty"]
        if retry and _finite(retry.get("cap_qty")):
            cap = min(cap, retry["cap_qty"])
        settings["cap_qty"] = cap
        return self._place(sig, settings, strategy_risk, settings["mode"], cap_qty=cap,
                           account=order.get("account"), timing=timing)

    def _skip_delayed(self, sig: Dict, settings: Dict) -> Optional[Dict]:
        """This one entry skipped for good because its own signal is delayed, or None: the app was awake and
        this trade was on when its candle closed, and it is handled later than ``late_signal.delay_limit``.
        Asked for entries only, never for an exit, a close or a stop. Not for an approval you pressed nor for
        a retry (entry_retry.py): their signal was on time, and each has its own limits."""
        if settings.get("waited") or "retry_since" in settings:
            return None
        closed = entry_retry.signal_time(sig)
        age = late_signal.awake_age(closed)
        if age is None or age <= late_signal.delay_limit(float(sig["expires_at"]) - closed):
            return None
        row = self._live_row(sig, settings["connection"])
        if row and _trade_changed(row, int(closed)):   # e.g. switched on in the middle of the candle
            return None
        ev = _journal("skipped", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                      symbol=sig["symbol"], delayed_signal=True,
                      reason=f"this signal was checked {int(age // 60)} min after its candle closed, so it may be old")
        self.publish("trade", ev)
        return ev

    @staticmethod
    def _sending(order: Dict, settings: Dict) -> Dict:
        """``order`` as ``risk.check`` gets it when it goes out if the check passes. Every path that sends a
        real entry uses this, so an event pause that started since the signal holds one that is late (an
        approval, a second try, a late signal: events.mark_sending). An entry that will only be asked is
        looked at again when it is approved."""
        return events.mark_sending(order, bool(settings.get("waited")) or settings.get("retry_since") is not None)

    def _place(self, sig: Dict, settings: Dict, strategy_risk: Dict, mode: str,
               cap_qty: Optional[float] = None, account: Optional[str] = None,
               timing: Optional[Dict] = None) -> Dict:
        """Re-price on the CURRENT price and free margin, refuse only a broken setup, check limits,
        then ask or open. A polled 1m signal often arrives after price has drifted; we re-size at
        the price now (so risk stays within the per-trade limit, stop distance measured from the
        price now) rather than drop the trade. This runs for an auto entry at signal time and for
        an approved entry when it is decided - the same late-delivery problem, handled the same way.

        ``cap_qty`` is the ceiling the size may never exceed: the qty sized at signal time (auto) or
        the qty on the approval (ask). An adverse move shrinks the stop distance, which would grow the
        re-sized qty past what the user saw; the cap keeps the size at or below that. Risk can fall,
        size never rises."""
        if time.time() > sig["expires_at"]:
            ev = _journal("skipped", signal=sig["id"], strategy=sig["strategy"], symbol=sig["symbol"],
                          reason="the signal expired before it could be placed")
            self.publish("trade", ev)
            return ev
        # The user's switch-off rule is checked at the door of every entry, so a rule crossed
        # while the engine was down (or by a close a moment ago) stops this entry too. A rule
        # that cannot be read refuses the entry: it never lets one through.
        try:
            self.check_switch_off(sig["strategy"], sig["symbol"], settings["connection"], raise_errors=True)
            off = switchoff.switched_off_by_rule(sig["strategy"], sig["symbol"], settings["connection"])
        except Exception as e:  # noqa: BLE001
            return self._reject(sig, settings, [f"the switch-off rule could not be checked: {e}"])
        if off:
            ev = _journal("skipped", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                          symbol=sig["symbol"], reason=f"switched off by your rule: {off}")
            self.publish("trade", ev)
            return ev
        if signals.side(sig) == "short" and not strategy_risk.get("allow_short", True):
            return self._no_short(sig, settings)   # e.g. an approval asked before this was enforced
        try:
            order = self._size(sig, settings, strategy_risk)
        except adapters.AdapterError as e:
            if not settings.get("entry_record"):
                raise
            return self._entry_failed(sig, settings, e, nothing_sent=True)
        if account:   # the account it was prepared for (an approval asked earlier, say), not the one now
            order["account"] = account
        self._cap_qty(order, cap_qty)
        broken = self._setup_invalid(sig, order["price"], settings.get("max_chase"))
        if broken:
            ev = _journal("skipped", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                          symbol=sig["symbol"], reason=broken)
            self.publish("trade", ev)
            return ev
        # Positions are keyed connection:symbol, so a second strategy opening the same market
        # would overwrite the first one's record and leave it open at the exchange with
        # nothing tracking it. handle_signal checks this when the signal arrives; an approval
        # is decided later, by which time the market may be taken: by another strategy, or by
        # another request of this same one that was approved first. Either way this entry is
        # refused. (A reversal never gets here with a position: handle_signal closes it first.)
        held = self.positions().get(f"{settings['connection']}:{sig['symbol']}")
        if held:
            return self._reject(sig, settings, [
                f"{sig['symbol']} already has a position from {held['strategy']}"
                if held["strategy"] != sig["strategy"] else
                f"{sig['symbol']} already has a {held['side']} open from this strategy, so a second one was not opened"])
        problems = risk.check(order if mode == "ask" else self._sending(order, settings),
                              self._ctx(settings["connection"]), self.cfg)
        if problems:
            return self._reject(sig, settings, problems)
        if mode == "ask":
            return self._ask(sig, settings, order, strategy_risk)
        return self._open(sig, settings, order, strategy_risk, cap_qty, timing=timing)

    def _no_short(self, sig: Dict, settings: Dict) -> Dict:
        ev = _journal("skipped", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                      symbol=sig["symbol"], reason="this strategy does not trade short (allow_short: false)")
        self.publish("trade", ev)
        return ev

    @staticmethod
    def _cap_qty(order: Dict, cap_qty: Optional[float]) -> Dict:
        """Hold the size at or below ``cap_qty`` (the approved / signal-time qty), re-pricing the
        risk to match. Fail closed: a re-price may only lower the size, never raise it."""
        if cap_qty is not None and order["qty"] > cap_qty:
            order["qty"] = cap_qty
            if order.get("stop") is not None:
                order["risk_usd"] = round(abs(order["price"] - order["stop"]) * order["qty"], 2)
        return order

    def _setup_invalid(self, sig: Dict, price: float, max_chase: Optional[float] = None) -> Optional[str]:
        """Why this setup can no longer be entered at ``price`` (None = fine; re-size and place).

        We re-price rather than reject on a small drift, so the reasons to refuse are a genuinely
        broken setup, a move most of the way to the stop, or chasing: price past the stop, past the
        target, more than ``max_adverse_drift`` stop distances TOWARD the stop, or more than
        ``max_favourable_drift`` stop distances our way. Within those bounds an adverse move is
        re-sized (smaller) and placed, never dropped; the qty cap keeps the size from growing.
        ``max_chase`` tightens the second limit, for a retry (entry_retry.RETRY_MAX_CHASE)."""
        return signals.setup_invalid(sig, price, self.cfg["execution"], max_chase)

    def approval_quote(self, a: Dict) -> Optional[Dict]:
        """A fresh re-price for a pending approval: where price is now versus the signal, and the
        size/risk you would actually get if you approved this instant (exactly what ``decide`` does,
        cap included). None when it cannot be priced, or for an exit. Shown on the approval card so
        you decide on the real trade, not the signal-time numbers. Kept out of approvals.json."""
        sig = a.get("signal") or {}
        conn = a.get("connection")
        if not conn or signals.side(sig) is None:
            return None
        try:
            order = self._size(sig, {"connection": conn}, a.get("strategy_risk") or {})
        except (adapters.AdapterError, TradeError, KeyError):
            return None
        cap = (a.get("order") or {}).get("qty")
        raw_qty = order["qty"]
        self._cap_qty(order, cap)
        price, ref, stop = order["price"], sig.get("ref_price"), sig.get("stop")
        d = 1 if signals.side(sig) == "long" else -1
        dist0 = abs(ref - stop) if (ref is not None and stop is not None) else 0.0
        drift = (price - ref) if ref is not None else 0.0
        return {"price": price, "qty": order["qty"], "risk_usd": order["risk_usd"],
                "stop": order["stop"], "target": order["target"], "drift": round(drift, 8),
                "drift_pct": round(drift / ref * 100, 4) if ref else None,
                "drift_frac_of_stop": round(abs(drift) / dist0, 4) if dist0 else None,
                "favourable": (drift * d) > 0, "capped": order["qty"] < raw_qty - 1e-12,
                # the usual chase limit, also for one asked after a failed try: you see this price and
                # decide, and ``decide`` places it under the same limit
                "invalid": self._setup_invalid(sig, price),
                # the liquidation check at the price now: approving would refuse when it does
                "liquidation": order.get("liquidation"), **size_steps.kept(order)}

    #: The user's settings that change the risk of one new entry, in the order they apply
    #: (size_steps.py). Each is given the risk the one before it left.
    SIZE_STEPS = ("_strategy_weight", "_size_while_losing")

    def _size(self, sig: Dict, settings: Dict, strategy_risk: Dict, ad=None) -> Dict:
        # ``ad`` lets a caller (a practice run) size through a read-only wrapper over the real
        # adapter; the default is the real one, so a live entry is sized exactly as before.
        given = ad
        ad = ad if ad is not None else self.adapter(settings["connection"])
        conn = self.connections()[settings["connection"]]
        price = ad.price(sig["symbol"])
        bal = ad.balance(sig["symbol"])
        free = ad.free_margin(sig["symbol"])
        # a limit that is not a number sizes to nothing, and risk.check then refuses it by name
        lim = {k: v if _finite(v) else 0.0 for k, v in self.cfg["limits"].items()
               if k in ("max_risk_per_trade_usd", "max_notional_usd")}
        stop = sig["stop"]
        risk_usd = min(bal * float(strategy_risk.get("risk_per_trade_pct", 1.0)) / 100, lim["max_risk_per_trade_usd"])
        dist = abs(price - stop) if stop is not None else 0.0
        # never ask for more margin than is free (other positions use some); how much of it a
        # position may use is the venue's rule (fees, reserves), so the adapter says
        slip = float(self.cfg["execution"].get("max_slippage_pct", 0.2))
        cap = ad.max_notional(sig["symbol"], max(free, 0.0), conn["leverage"], slip)
        for what, x in (("price", price), ("balance", bal), ("free margin", free), ("size cap", cap)):
            if not _finite(x):   # min() drops a NaN, and a cap with it: refuse as if it were not read
                raise adapters.AdapterError(f"the exchange's {what} for {sig['symbol']} is {x!r}, not a number, "
                                            f"so nothing is placed")
        notional_cap = min(cap, lim["max_notional_usd"])   # the venue's free-margin cap or your own ceiling
        qty = wanted = usual = self._capped_qty(risk_usd, dist, price, notional_cap, bal, strategy_risk)
        # the user's own size settings start from what this order really risks: a cap on the position's
        # value can hold it under ``risk_usd``, and half of a risk it never had would change nothing
        most_usd = dist * self._capped_qty(math.inf, dist, price, notional_cap, bal, strategy_risk)
        try:
            steps, left_usd = size_steps.run([partial(getattr(self, n), sig=sig, settings=settings, ad=given,
                                                      most_usd=most_usd) for n in self.SIZE_STEPS],
                                             min(risk_usd, usual * dist), lim["max_risk_per_trade_usd"])
        except ValueError as e:
            raise adapters.AdapterError(str(e))
        if steps:
            qty = wanted = self._capped_qty(left_usd, dist, price, notional_cap, bal, strategy_risk)
        qty = ad.round_qty(sig["symbol"], qty)
        if steps and qty <= 0 and wanted < usual and ad.round_qty(sig["symbol"], usual) > 0:
            steps[-1]["below_minimum"] = size_steps.below_minimum(steps)
        mkt = markets.resolve(sig["symbol"], ad, conn.get("exchange") or conn.get("kind"))
        liq = self._liquidation_check(ad, sig["symbol"], signals.side(sig), price, stop, conn, mkt, slip)
        return {"account": accounts.key_for(settings["connection"]), "symbol": sig["symbol"], "side": signals.side(sig), "qty": qty, "price": price, "stop": stop,
                # the entry pauses (risk.check) read these to find this strategy's own losing closes
                "strategy": sig["strategy"], "timeframe": sig.get("timeframe"),
                "market": mkt.as_dict(), "wanted_qty": wanted,
                # the notional ceiling (free margin / max_notional_usd), so a practice run can say
                # in plain words what actually held the size down. Read-only extra, never a write.
                "size_cap_usd": notional_cap,
                "target": sig["target"], "risk_usd": round(dist * qty, 2), "balance": bal, "free_margin": free,
                "leverage": conn["leverage"], "margin_mode": conn["margin_mode"],
                # where the exchange would liquidate this entry, against its stop; risk.check
                # refuses it when the liquidation comes first (dashboard/liquidation.py)
                "liquidation": liq,
                **self._event_fields(sig),
                # what the user's own size settings changed; absent when they changed nothing
                **({size_steps.KEY: steps} if steps else {})}

    @staticmethod
    def _capped_qty(risk_usd: float, dist: float, price: float, notional_cap: float, bal: float,
                    strategy_risk: Dict) -> float:
        """The size for ``risk_usd`` under every cap on the position's value, before rounding."""
        qty = risk_usd / dist if dist > 0 else 0.0
        qty = min(qty, notional_cap / price)
        if strategy_risk.get("max_leverage") is not None:
            # the strategy's own cap, as in the backtest: never more than max_leverage x equity
            qty = min(qty, max(bal, 0.0) * float(strategy_risk["max_leverage"]) / price)
        return qty

    def _room_now(self, connection: str, ad, most_usd: float) -> Tuple[Dict, Dict, Dict]:
        """For a size step: the limits in force on ``connection``, what its account has lost (read
        from the venue now, as the entry check does, through ``ad`` when a practice run gives one),
        and the hard ceilings a size above the usual one may never pass, ``{words: usd}``.
        ``most_usd`` is what the caps on the position's value leave."""
        lim = risk.with_account_floor(self.cfg["limits"], accounts.floor_for(connection))
        book = self.positions()
        ctx = {**self.account_state(connection, ad=ad), **self._room_risk(connection, book)}
        caps = {"your max risk per trade": lim.get("max_risk_per_trade_usd"), "your position size limits": most_usd}
        try:
            over = risk.validate_limit("stop_overshoot_pct", lim.get("stop_overshoot_pct", risk.STOP_OVERSHOOT_PCT))
            allowed = risk.loss_room(ctx, lim, over)["new_risk_allowed_usd"]
            # a cent under: it is rounded to cents, and the entry check compares the exact amount
            caps["the room left before your loss limit"] = max(0.0, allowed - 0.01) if _finite(allowed) else None
        except ValueError:   # the entry check refuses and says why; nothing goes above the usual size
            caps["the room left before your loss limit"] = 0.0
        if lim.get("max_open_risk_usd") is not None:
            total = risk.exposure(book.values())
            caps["your max open risk"] = 0.0 if total["open_risk_unmeasured"] or not _finite(lim["max_open_risk_usd"]) \
                else max(0.0, lim["max_open_risk_usd"] - total["open_risk_usd"])
        # a ceiling that is not known holds the size at the usual one
        return lim, ctx, {k: float(v) if _finite(v) else 0.0 for k, v in caps.items()}

    @staticmethod
    def _event_fields(sig: Dict) -> Dict:
        """The event pause's inputs on an order (events.py): the strategy's own block and the
        decision time, the close of the candle the signal was made on. Only when a rule can apply,
        so an order of a strategy without one is exactly as before."""
        block = sig.get(events.SIGNAL_KEY)
        if not block and not events.load_rule()["rule"].get("on"):
            return {}
        tf = pauses._tf_ms(sig.get("timeframe"))
        out: Dict = {events.SIGNAL_KEY: block} if block else {}
        if isinstance(sig.get("bar_ts"), (int, float)) and tf:
            out["decided_ms"] = int(sig["bar_ts"]) + tf
        return out

    def _liquidation_check(self, ad, symbol: str, side: Optional[str], price, stop, conn: Dict,
                           mkt, slip: float) -> Dict:
        """``liquidation.check`` for one entry, with what the venue can tell. The leverage is the
        connection's, held to the market's own maximum when the venue says it (no venue runs a
        position above it). Asking the venue never stops a trade: a failure is passed on, and
        the check then says "not checked", never "fine"."""
        lev = conn.get("leverage")
        top = getattr(mkt, "max_leverage", None)
        if _finite(lev) and _finite(top) and top >= 1:
            lev = min(lev, top)
        mode = conn.get("margin_mode") or "isolated"
        terms, err = None, None
        try:
            terms = ad.liquidation_terms(symbol, side, price, lev, mode)
        except Exception as e:  # noqa: BLE001 - a venue that cannot answer is "cannot tell"
            err = str(e)[:200] or type(e).__name__
        res = liquidation.check(price, stop, side, lev, mode,
                                self.cfg["execution"].get("liquidation_buffer_pct", liquidation.DEFAULT_BUFFER_PCT),
                                venue=terms, venue_error=err, slippage_pct=slip,
                                margined=getattr(mkt, "kind", "unknown") != "spot")
        res["leverage_set"] = conn.get("leverage")
        return res

    def _strategy_weight(self, risk_usd: float, sig: Dict, settings: Dict, ad, most_usd: float) -> Optional[Dict]:
        """The strategy-weight step for one new entry (weights.py). None while it is off, with only
        the setting read, and None at 100%. The account is read only for a weight above 100%."""
        row = self._weight_row(sig, settings)
        if row is None:
            return None
        return weights.apply(row, risk_usd,
                             self._room_now(settings["connection"], ad, most_usd)[2] if row["weight"] > 1 else {})

    def _weight_row(self, sig: Dict, settings: Dict) -> Optional[Dict]:
        """This strategy's weight for one new entry, None while weights are off."""
        try:
            return weights.for_entry(sig["strategy"], sig["symbol"], settings["connection"], sig.get("fingerprint"),
                                     positions=self.positions().values())
        except Exception as e:  # noqa: BLE001 - a weight nobody can state places nothing
            raise ValueError(f"the strategy weight could not be worked out ({type(e).__name__}), so nothing is placed")

    def _keep_weights(self) -> None:
        """Before a real entry: store and journal the weight moves since the last one. It never stops
        the entry: the weight in use is worked out from the trade record, stored or not."""
        try:
            weights.keep(self.positions().values())
        except Exception:  # noqa: BLE001 - the same moves are worked out and stored at the next entry
            pass

    def _reject(self, sig, settings, problems, **kept_with) -> Dict:
        e = _journal("rejected", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                     symbol=sig["symbol"], reasons=problems, **kept_with)
        self.publish("trade", e)
        return e

    def _size_while_losing(self, risk_usd: float, sig: Dict, settings: Dict, ad, most_usd: float) -> Optional[Dict]:
        """The size-while-losing step for one new entry (size_rule.py). None, with nothing read,
        while it is off, and None below its first mark. Bigger never lifts a trade over its strategy
        weight: with weights on it raises only a strategy the user let go above 100%."""
        rule = size_rule.load()["rule"]
        if rule["mode"] == size_rule.OFF:
            return None
        lim, ctx, caps = self._room_now(settings["connection"], ad, most_usd)
        if rule["mode"] == "bigger":
            row = self._weight_row(sig, settings)
            if row is not None and row["weight"] <= 1:
                caps = {**caps, size_rule.WEIGHT_HOLDS: risk_usd}
        return size_rule.apply(rule, risk_usd, size_rule.measure(lim, ctx), caps)

    def _ask(self, sig, settings, order, strategy_risk=None, because: Optional[str] = None) -> Dict:
        # one waiting request per strategy, market and connection: a newer signal replaces the
        # older one, so the two cannot both be approved
        expire_pending_for(sig["strategy"], sig["symbol"], settings["connection"], "replaced by a newer signal")
        all_ = state.read_json(APPROVALS, {})
        # The id carries the connection: the same signal on two connections is two separate
        # approvals, each decided on its own, not one overwriting the other.
        # Record whether this request is backed by a live deployment on this connection. When it
        # is, approving it must re-confirm the connection still trades the entry (ask/auto) before
        # placing, so a connection removed or switched off while the request waited never gets an
        # orphan position. A request raised with no deployment (the trader driven directly, as in
        # unit tests) is not deployment-managed and is approved as before.
        managed = self._connection_still_trades(sig["strategy"], sig["symbol"], settings["connection"])
        a = {"id": f"{sig['id']}@{settings['connection']}", "signal": sig,
             "connection": settings["connection"], "order": order,
             **({"account": order["account"]} if order.get("account") else {}),
             "strategy_risk": strategy_risk or {}, "managed": managed,
             "status": "pending", "created_at": int(time.time()), "expires_at": sig["expires_at"]}
        because = because or settings.get("ask_because")
        if settings.get("ask_kind") == "late" and _finite(sig.get("ref_price")) and _finite(order.get("price")):
            because += f". Price then {sig['ref_price']:.6g}, now {order['price']:.6g}"
        why = {"asked_because": because} if because else {}   # an entry that would not have been asked
        if settings.get("ask_kind"):
            why["asked_kind"] = settings["ask_kind"]
        a.update(why)
        all_[a["id"]] = a
        state.write_json(APPROVALS, _private_text(all_))
        _journal("approval_requested", signal=sig["id"], connection=settings["connection"], order=order, **why)
        self.publish("approval", a)
        return a

    @staticmethod
    def _connection_still_trades(strategy: str, symbol: str, connection: str) -> bool:
        """Whether a live deployment for this strategy, symbol and connection still exists and is
        set to open (ask or auto). Read fresh from the one record of what is being traded, so a
        connection removed or switched off since the request was raised reads as no longer trading."""
        from . import deployments
        symbol = (symbol or "").upper()
        return any(d["strategy"] == strategy and (d["symbol"] or "").upper() == symbol
                   and d["mode"] == "live" and d["venue"] == connection
                   and d.get("approval") in ("ask", "auto")
                   for d in deployments.load())

    # ------------------------------------------------------------ an entry that failed (entry_retry.py)
    def _tracked_entry(self, sig: Dict, settings: Dict, strategy_risk: Dict, timing: Dict,
                       retry: Optional[Dict]) -> Optional[Dict]:
        """One try of an entry a live deployment asked for, with its record. A signal that has a
        record is not entered again, also not after a restart. An entry with no deployment behind
        it (the trader driven directly) has no record and runs as it is."""
        conn = settings["connection"]
        tid = retry["id"] if retry else None
        if tid is None:
            if not self._connection_still_trades(sig["strategy"], sig["symbol"], conn):
                return self._enter(sig, settings, strategy_risk, timing)
            tid = entry_retry.record_id(sig, conn)
            try:
                claim = entry_retry.begin(sig, conn, strategy_risk)
            except Exception as e:  # noqa: BLE001 - fail closed: without a record nothing is sent
                return self._entry_failed(sig, settings, adapters.AdapterError(
                    f"the record of entry tries could not be read or saved ({e}), so nothing was sent"), None)
            if claim == "left":   # another run stopped before sending it: ``run_entry_retries`` goes on with it
                return None
            if claim in ("handled", "busy"):
                self._retry_note("already_handled", sig, conn,
                                 "Another run of the app is trying this signal now, so this one did not"
                                 if claim == "busy" else
                                 "This signal was handled before, in this run or before a restart, so it was not "
                                 "entered again")
                return None
            if claim == "careful":
                settings = dict(settings, mode="ask", ask_because="The record of entry tries was damaged after "
                                "this signal, so it may have been tried already. Check the venue first")
        settings = dict(settings, entry_record=tid)
        # a first try only: a retry has its own cut-off. One a stopped run claimed and never sent is one too
        if settings["mode"] == "auto" and (retry is None or (retry.get("taken_over") and not retry.get("tries"))):
            late = self._late_choice(sig)
            if late == "skip":
                return self._skip_late(tid, sig, conn)
            if late == "ask":   # the normal Ask me path, with every check
                settings.update(mode="ask", ask_kind="late", ask_because=f"Its candle closed while the app was off "
                                f"or asleep, {entry_retry.age_text(sig)} ago")
        if retry:
            settings["retry_since"] = retry["first_at"]
            if retry.get("tries"):
                settings["tried_before"] = True
                if settings["mode"] == "auto":   # asked instead, you decide: the usual limit stays
                    settings["max_chase"] = entry_retry.RETRY_MAX_CHASE
        try:
            ev = self._enter(sig, settings, strategy_risk, timing, retry)
        except BaseException:
            try:
                entry_retry.finish(tid, "error")   # nobody knows how far it got: never tried again
            except Exception:  # noqa: BLE001 - the error itself is what is raised
                pass
            raise
        try:
            self._after_try(tid, sig, settings, strategy_risk, ev, retry)
        except Exception as e:  # noqa: BLE001 - never turns an opened trade into a failure
            self._retry_note("gave_up", sig, conn, f"The record of entry tries could not be saved after this try "
                             f"({e}), so it is not tried again. The line before says what happened to the order")
        return ev

    def _late_choice(self, sig: Dict) -> Optional[str]:
        """``late_signal``'s choice for a signal missed while the app was off and older than the retry
        cut-off, or None for any other signal (entered as usual)."""
        if not late_signal.missed_while_off(entry_retry.signal_time(sig)) \
                or time.time() <= entry_retry.last_retry_at(sig, entry_retry.cutoff_share(self.cfg)):
            return None
        return late_signal.load()["choice"]

    def _skip_late(self, tid: str, sig: Dict, conn: str) -> Dict:
        try:
            entry_retry.finish(tid, "skipped")
        except Exception:  # noqa: BLE001 - the skip stands: a record not finished is not entered again by this run
            pass
        ev = _journal("skipped", signal=sig["id"], connection=conn, strategy=sig["strategy"], symbol=sig["symbol"],
                      late_signal=True, reason=f"its candle closed while the app was off or asleep, "
                      f"{entry_retry.age_text(sig)} ago, so your late signal setting skipped it. Nothing was sent")
        self.publish("trade", ev)
        return ev

    def _entry_failed(self, sig: Dict, settings: Dict, err: Exception, nothing_sent: Optional[bool],
                      **kept_with) -> Dict:
        """Journal a failed entry with what comes next (entry_retry.classify; None: nothing does)."""
        kind = None if nothing_sent is None else entry_retry.classify(err, nothing_sent)
        unsure = {"message": "This failure does not prove that nothing was placed, so the order is not sent again. "
                             "Check the venue."} if kind == "unsure" else {}
        ev = _journal("failed", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                      symbol=sig["symbol"], side=signals.side(sig), error=str(err), protection=False,
                      **({"next_step": kind} if kind else {}), **unsure, **kept_with)
        self.publish("trade", ev)
        return ev

    def _before_send(self, sig: Dict, settings: Dict, ad) -> Optional[Dict]:
        """The last look before the first send of an entry that was tried before: None to go on,
        else what happened instead. The switches are read again and the venue is asked whether a
        position shows by now (the first order may have gone through after all)."""
        sym, conn = sig["symbol"], settings["connection"]
        if settings.get("retry_since") is not None:
            why = self._entry_stopped(sig, conn, settings["retry_since"])
            if why:
                return self._reject(sig, settings, [f"{why}, so the retry was not sent"])
        if settings.get("tried_before"):
            try:
                ad.forget_cached_reads()
                there = ad.position(sym)
            except adapters.AdapterError as e:
                return self._entry_failed(sig, settings, e, nothing_sent=True)
            if there is not None:
                return self._reject(sig, settings, [
                    f"the venue shows a {there.get('side') or ''} {sym} position that your agent did not record, so "
                    f"nothing was sent. It may be from the try before: check it on the venue"])
        return None

    def _entry_stopped(self, sig: Dict, connection: str, since: float) -> Optional[str]:
        """Why an entry that failed may no longer go ahead (None: it may), from what is on disk
        now. ``since``: its first try. A kill switch, a stop of new trades, a loss floor that was
        reached, an account that waited for the user (accounts.py) or a change to its trade after that
        ends it for good, also when it was lifted or switched back since. The rule that switches a
        strategy off is checked again too, for every entry, in ``_place``."""
        from . import deployments
        since = int(since)   # both files keep whole seconds: the same second counts as after
        kill = state.read_json("kill.json", {}) or {}
        if kill.get("on"):
            return "the kill switch is on"
        if float(kill.get("at") or 0) >= since:
            return "the kill switch was used since the first try"
        if self.entries_stopped():
            return "new trades are stopped"
        if float(self._stop_entries_raw().get("at") or 0) >= since:
            return "new trades were stopped since the first try"
        if connection in self.floor_latches() or any(
                r["event"] == "floor_reached" and r.get("connection") == connection and r["at"] >= since
                for r in _journal_rows()[0]):
            return "this account reached your loss floor"
        held = accounts.entry_block(connection)
        if held:
            return held
        if any(c.get("connection") == connection and c.get("kind") in accounts.HOLD_KINDS
               and float(c.get("at") or 0) >= since for c in accounts.load(strict=True)["changes"]):
            return f"the account on {connection} waited for you since the first try"
        row = next((d for d in deployments.load() if d["mode"] == "live" and d["venue"] == connection
                    and d["strategy"] == sig["strategy"]
                    and (d["symbol"] or "").upper() == sig["symbol"].upper()), None)
        if row is None:
            return "the trade was removed from this connection"
        if row.get("switched_off"):
            return _off_by_rule(row)
        if row.get("approval") not in ("ask", "auto"):
            return "the trade was switched off"
        if _other_version(row, sig):   # its stop and target are the locked version's that made the signal
            return "the strategy now runs another version"
        if _trade_changed(row, since):
            return "its trade was changed since the first try"
        return None

    def _retry_note(self, step: str, sig: Dict, connection: str, reason: str, **extra) -> Dict:
        ev = _journal("entry_retry", step=step, signal=sig["id"], connection=connection, strategy=sig["strategy"],
                      symbol=sig["symbol"], side=signals.side(sig), reason=reason, **extra)
        self.publish("trade", ev)
        return ev

    def _after_try(self, tid: str, sig: Dict, settings: Dict, strategy_risk: Dict, ev: Dict,
                   retry: Optional[Dict]) -> None:
        """What comes after one try: another one later, a question to the user, or nothing more."""
        conn, kind = settings["connection"], ev.get("next_step") if ev.get("event") == "failed" else None
        if kind not in ("retry", "ask"):   # opened, unknown, refused by a limit, skipped, asked, unsure
            entry_retry.finish(tid, kind or ev.get("event") or "asked")
            return
        tries = int((retry or {}).get("tries") or 0) + 1
        first_at = (entry_retry.get(tid) or {}).get("first_at") or 0
        why = str(ev.get("error") or "").rstrip(". ")
        stopped = self._entry_stopped(sig, conn, first_at)
        if not stopped and kind == "retry":
            at = entry_retry.next_try(sig, tries, time.time(), entry_retry.cutoff_share(self.cfg))
            if at is not None:
                cap = (retry or {}).get("cap_qty") or settings.get("cap_qty")
                if not entry_retry.update(tid, state="waiting", next_at=at, tries=tries, why=why, cap_qty=cap):
                    raise RuntimeError("it was damaged and started again")
                self._retry_note("scheduled", sig, conn, why, attempt=tries + 1, of=entry_retry.of(), retry_at=int(at))
                return
        if not stopped and time.time() > sig["expires_at"]:
            stopped = "the signal expired"
        if not stopped:
            try:
                order = self._cap_qty(self._size(sig, settings, strategy_risk),
                                      (retry or {}).get("cap_qty") or settings.get("cap_qty"))
            except Exception as e:  # noqa: BLE001 - it cannot be shown to you with a price, so it is not asked
                stopped = f"it could not be priced to ask you ({e})"
        entry_retry.update(tid, state="done", outcome="gave_up" if stopped else "asked", next_at=None, tries=tries,
                           why=why)
        if stopped:
            self._retry_note("gave_up", sig, conn, stopped, attempt=tries, of=entry_retry.of())
            return
        self._ask(sig, settings, order, strategy_risk,
                  because=why + (f". Tried {tries} time{'s' if tries > 1 else ''}" if kind == "retry" else ""))

    def run_entry_retries(self, now: Optional[float] = None, background: bool = True) -> int:
        """Start every retry that is due, each on its own thread, so none holds the loop or
        another market. Only the dashboard's loop calls this. Returns how many were started."""
        due, cut = entry_retry.take_due(now)
        for rec in cut:
            self._retry_note("gave_up", rec["signal"], rec["connection"],
                             "the app stopped while this order was being sent. It is not sent again: check the venue")
        for rec in due:
            if background:
                threading.Thread(target=self._retry_entry, args=(rec,), daemon=True, name="entry-retry").start()
            else:
                self._retry_entry(rec)
        return len(due)

    def _retry_entry(self, rec: Dict) -> None:
        """One claimed retry: the same full path as a first entry, in the mode its trade has now."""
        sig, conn, tid, why, ev = rec["signal"], rec["connection"], rec["id"], None, None
        try:
            from . import deployments
            mode = next((d.get("approval") for d in deployments.load() if d["mode"] == "live" and d["venue"] == conn
                         and d["strategy"] == sig["strategy"]
                         and (d["symbol"] or "").upper() == sig["symbol"].upper()), None) or "off"
            settings = {"connection": conn, "mode": mode}
            why = "the signal expired" if time.time() > sig["expires_at"] else \
                self._entry_stopped(sig, conn, rec["first_at"])
            if why:
                return
            late = rec.get("tries") and time.time() > entry_retry.last_retry_at(sig, entry_retry.cutoff_share(self.cfg))
            if rec.get("careful") or late:   # the computer slept past the cut-off, or see ``begin``
                settings.update(mode="ask", ask_because=(rec.get("why") or "") if late else
                                "The record of entry tries was damaged after this signal, so it may have been tried "
                                "already. Check the venue first")
            else:
                self._retry_note("trying", sig, conn, "another run of the app stopped before sending it"
                                 if rec.get("taken_over") else "", attempt=int(rec.get("tries") or 0) + 1,
                                 of=entry_retry.of())
            ev = self.handle_signal(sig, settings, rec.get("strategy_risk") or {}, _retry=rec)
        except Exception as e:  # noqa: BLE001 - as for a first try: journalled, and never run again
            self.publish("trade", _journal("failed", signal=sig["id"], connection=conn, strategy=sig["strategy"],
                                           symbol=sig["symbol"], error=str(e)))
        finally:
            # a retry that ended before its entry began (stopped, expired, a position there)
            if entry_retry.finish(tid, "gave_up", only_if_trying=True):
                why = why or (ev or {}).get("reason") or "it could not be placed any more"
                self._retry_note("gave_up", sig, conn, why, attempt=rec.get("tries"), of=entry_retry.of())

    def decide(self, approval_id: str, approve: bool) -> Dict:
        # the book check's read, before the lock (book_check.py); nothing is read when it is off
        look = key = None
        if approve:
            peek = (state.read_json(APPROVALS, {}) or {}).get(approval_id) or {}
            if peek.get("status") == "pending" and isinstance(peek.get("signal"), dict):
                look = self._book_look(peek["signal"], {"connection": peek.get("connection")})
        if look is not None:
            key = (peek["signal"].get("id"), peek.get("connection"))
            self._book_looks[key] = look
        try:
            return self._decide(approval_id, approve)
        finally:
            if key is not None:
                self._book_looks.pop(key, None)

    def _decide(self, approval_id: str, approve: bool) -> Dict:
        with self.lock:
            self._refresh_config()  # the approval re-sizes and re-checks: use the limits on disk now
            all_ = state.read_json(APPROVALS, {})
            a = all_.get(approval_id)
            if not a or a["status"] != "pending":
                raise TradeError("this request is no longer waiting for an answer")
            if time.time() > a["expires_at"]:
                a["status"] = "expired"
                state.write_json(APPROVALS, _private_text(all_))
                raise TradeError("this request expired: the signal is too old to trade")
            sig = a["signal"]
            if approve and self.entries_stopped():
                # The stop-new-trades switch is on. A waiting approval stays visible but cannot be
                # approved, because approving opens a NEW position. It is not skipped or expired by
                # this: it keeps waiting (and still expires on its own), so it can be approved once
                # new trades are allowed again. Exits, stops and the kill switch are untouched.
                st = self.stop_entries_state()
                when = (" until " + _fmt_utc(st["until"])) if st.get("until") else ""
                raise TradeError(f"new trades are stopped{when}, so this order cannot be approved. "
                                 f"Press Allow new trades in the dashboard first.")
            if approve and a.get("managed") and not self._connection_still_trades(
                    sig["strategy"], sig["symbol"], a["connection"]):
                # The connection was switched off or removed from this entry while the request
                # waited. Placing now would open a position on a connection the entry no longer
                # lists on ask/auto, and its later exit signals would never reach it. Refuse, and
                # leave nothing open. The authoritative check is here, at the moment of placing,
                # so it holds even against a remove in another thread or the CLI.
                a["status"] = "skipped"
                a["decided_at"] = int(time.time())
                a["reason"] = "the connection was switched off or removed before you approved"
                state.write_json(APPROVALS, _private_text(all_))
                e = _journal("skipped", signal=a["id"], connection=a["connection"],
                             strategy=sig["strategy"], symbol=sig["symbol"], reason=a["reason"])
                self.publish("trade", e)
                return a
            a["status"] = "approved" if approve else "skipped"
            a["decided_at"] = int(time.time())
            (state.write_json if approve else state.write_json_or_keep)(APPROVALS, _private_text(all_))
            if not approve:
                e = _journal("skipped", signal=a["id"], reason="you skipped it")
                self.publish("trade", e)
                return a
            # asked after a failed try: the venue is read before anything is sent, as on a retry
            settings = {"connection": a["connection"], "mode": "ask", "tried_before": bool(a.get("asked_because")),
                        "waited": True}
            # the world moved while you decided: re-size on fresh price/margin and place, but never
            # above the qty you approved (an adverse move may only shrink it); refuse only a broken
            # setup (past the stop or target, most of the way to the stop, or chasing a run our way)
            # The person's wait (asked -> answered) comes from the approval's own wall marks, so it
            # survives a restart and is never folded into the machine's time.
            tmg = _timing_marks(a["signal"], time.perf_counter(),
                                wait_asked=a.get("created_at"), wait_given=a.get("decided_at"))
            return self._place(a["signal"], settings, a.get("strategy_risk") or {}, "auto",
                               cap_qty=(a.get("order") or {}).get("qty"), timing=tmg,
                               account=(a.get("order") or {}).get("account"))

    def _open(self, sig, settings, order, strategy_risk=None, cap_qty=None, timing: Optional[Dict] = None) -> Dict:
        ad = self.adapter(settings["connection"])
        slip = float(self.cfg["execution"].get("max_slippage_pct", 0.2))
        retries = max(0, int(self.cfg["execution"].get("nofill_retries", 2)))
        attempt = 0
        prepared = order.get("account")
        # Timing (never allowed to affect the order): machine_s is the in-process work before the
        # order that filled, with each venue round trip (including missed ones) taken out; venue_s
        # is the filled order's own round trip. prev marks the last point we were on the machine.
        decided_mono = (timing or {}).get("_decided_mono")
        machine_s = 0.0 if decided_mono is not None else None
        venue_s = None
        prev_mono = decided_mono
        checked: Dict = {}   # {"book_check": its numbers} while the check is on, kept on the record
        if not kept.flush() or not kept.room(state.home() / POSITIONS):
            return self._reject(sig, settings, ["the disk takes no writes, so this trade could not be recorded and "
                                                "was not sent"])
        if settings.get("tried_before") or settings.get("retry_since") is not None:
            stop = self._before_send(sig, settings, ad)
            if stop is not None:
                return stop
        while True:
            refused = self._account_send_check(settings["connection"], prepared, ad)
            if refused:   # prepared for another account than the venue shows now: never sent
                return self._reject(sig, settings, [refused])
            if not attempt:
                # The book check (book_check.py), just before the first send only: a retry after a
                # missed fill is not looked at again (the venue's own slippage limit refused the
                # first). Off: nothing here runs and nothing is added to the order or its record.
                judged = self._book_judge(sig, settings, order)
                if judged is not None and judged["detail"]:
                    checked = {"book_check": judged["detail"]}
                if judged is not None and judged["action"] == "refuse":   # one look: refused, and said so
                    return self._reject(sig, settings, [judged["says"]], **checked)
            delayed = self._skip_delayed(sig, settings)   # after every read above: they may have taken long
            if delayed:
                return delayed
            if settings.get("entry_record") and not attempt:
                try:   # from here on this signal is never sent a second time
                    entry_retry.mark_sending(settings["entry_record"])
                except Exception as e:  # noqa: BLE001 - not marked, not sent
                    return self._reject(sig, settings, [f"the record of entry tries could not be saved ({e}), so "
                                                        f"nothing was sent"])
            send_mono = time.perf_counter()
            if machine_s is not None and prev_mono is not None:
                machine_s += max(0.0, send_mono - prev_mono)
            try:
                res = ad.open(sig["symbol"], order["side"], order["qty"], order["stop"], order["target"],
                              order["leverage"], order["margin_mode"], slip)
                venue_s = max(0.0, time.perf_counter() - send_mono)
                break
            except adapters.UnknownOrderError as e:
                # The entry may have filled. Never sent again (a second order could open a second
                # position): booked as provisional so reconcile, exits and the kill switch cover it.
                return self._record_provisional(sig, settings, order, e)
            except adapters.NoFillError as e:
                prev_mono = time.perf_counter()   # the failed round trip ends here; the re-size that
                #                                   follows is machine time, its round trip is not counted
                # Journal every attempt. A missed fill is transient (a thin or fast book), so retry
                # with a fresh price up to the configured count, re-checking the setup each time.
                self.publish("trade", _journal(
                    "nofill", signal=sig["id"], connection=settings["connection"], strategy=sig["strategy"],
                    symbol=sig["symbol"], attempt=attempt + 1, of=retries + 1, reason=str(e), **checked))
                if attempt >= retries:
                    ev = _journal("skipped", signal=sig["id"], connection=settings["connection"],
                                  strategy=sig["strategy"], symbol=sig["symbol"],
                                  reason=f"no fill within the allowed slippage after {attempt + 1} "
                                         f"attempt{'s' if attempt else ''} ({e})", **checked)
                    self.publish("trade", ev)
                    return ev
                attempt += 1
                order = self._size(sig, settings, strategy_risk or {})
                order["account"] = prepared
                self._cap_qty(order, cap_qty)
                broken = self._setup_invalid(sig, order["price"], settings.get("max_chase"))
                if broken:  # the setup turned invalid between tries: stop retrying
                    ev = _journal("skipped", signal=sig["id"], connection=settings["connection"],
                                  strategy=sig["strategy"], symbol=sig["symbol"],
                                  reason=f"after a missed fill, {broken}")
                    self.publish("trade", ev)
                    return ev
                problems = risk.check(self._sending(order, settings), self._ctx(settings["connection"]), self.cfg)
                if not problems and settings.get("retry_since") is not None:   # as before its first send
                    why = self._entry_stopped(sig, settings["connection"], settings["retry_since"])
                    problems = [f"{why}, so the retry was not sent again"] if why else []
                if problems:
                    return self._reject(sig, settings, problems)
            except adapters.AdapterError as e:  # ProtectionError and any other: never retried
                if isinstance(e, adapters.ProtectionError) and e.still_open is not None:
                    return self._record_unprotected(sig, settings, order, e)
                if settings.get("entry_record") and not isinstance(e, adapters.ProtectionError):
                    return self._entry_failed(sig, settings, e, adapters.surely_not_placed(e), **checked)
                ev = _journal("failed", signal=sig["id"], connection=settings["connection"],
                              strategy=sig["strategy"], symbol=sig["symbol"], error=str(e),
                              protection=isinstance(e, adapters.ProtectionError), **checked)
                self.publish("trade", ev)
                return ev
        key = f"{settings['connection']}:{sig['symbol']}"
        pos = {"connection": settings["connection"], "strategy": sig["strategy"], "symbol": sig["symbol"],
               "side": order["side"], "qty": res["qty"], "entry": res["price"], "stop": order["stop"],
               "target": order["target"], "order_id": res["order_id"], "stop_order_id": res["stop_order_id"],
               "target_order_id": res.get("target_order_id"), "signal": sig["id"], "opened_at": int(time.time()),
               "expected_price": order["price"], "timeframe": sig.get("timeframe"),
               # the stop it opened with is 1R for a trailing stop; "stop" is the one in force
               "initial_stop": order["stop"], "trailed": False,
               # the version of the strategy it opened under: its exits stay that version's until
               # it closes, whatever the strategy is switched to meanwhile (versions.py)
               **({"fingerprint": sig["fingerprint"]} if sig.get("fingerprint") else {})}
        pos.update(size_steps.kept(order))   # why its size differs from the usual one, when it does
        liq = order.get("liquidation")
        if isinstance(liq, dict):   # what the entry check found: shown in the position's details
            pos["liquidation_check"] = {k: liq.get(k) for k in LIQ_KEPT}
        warnings = list(res.get("warnings", []))
        if checked:   # the expected cost of filling beside the real one, to prove the check later
            d = checked["book_check"]
            pos["book_check"] = {**d, "real_cost_usd": book_check.real_cost(d, res["price"], res["qty"], order["side"])}
            if d.get("would") == "refuse" or d.get("unreadable"):
                warnings.append(book_check.note_line(d))
        pos = self._book_position(key, pos, prepared)   # its stop is already at the venue
        row_timing = _timing_public(timing, machine_s, venue_s, attempt)
        ev = _journal("opened", **pos, warnings=warnings,
                      **({"timing": row_timing} if row_timing else {}))
        self.publish("trade", ev)
        return ev

    def catch_up_exit(self, key: str, pos: Dict, sim_trade: Dict, why: str) -> Dict:
        """Close ``pos`` because the trade it came from ended by an exit signal the engine
        missed (``missed_exit``). Through the normal close path, only if it is still that same
        position, so a refused close is retried and a newer position is never touched."""
        with self.lock:
            if not self._same_position(self.positions().get(key), pos):
                return {}
        exit_at = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(sim_trade["exit_ts"]) // 1000))
        self.publish("trade", _journal(
            "exit_caught_up", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
            side=pos["side"], signal=pos.get("signal"), sim_exit_ts=sim_trade["exit_ts"], reason=why,
            message=f"{pos['strategy']} left this {pos['side']} {pos['symbol']} at {exit_at}, but the exit was "
                    f"not sent then. Your agent is closing it now."))
        return self._close(key, f"exit signal missed at {exit_at}, caught up", expect=pos)

    def _record_provisional(self, sig: Dict, settings: Dict, order: Dict, err: Exception) -> Dict:
        """Book an entry whose outcome is unknown (``UnknownOrderError``) as a provisional
        position: the signal, stop and target, the size asked for and the price it was sized
        at. It counts against the position, risk and order limits like any other, exits and the
        kill switch close it, and reconcile resolves it: seen at the venue, its real entry and
        size are filled in (``open_confirmed``); gone on two reads in a row, it is dropped with
        no P&L (``open_not_filled``). No P&L is ever booked from its guessed entry."""
        now = int(time.time())
        key = f"{settings['connection']}:{sig['symbol']}"
        pos = {"connection": settings["connection"], "strategy": sig["strategy"], "symbol": sig["symbol"],
               "side": order["side"], "qty": order["qty"], "entry": order["price"], "stop": order["stop"],
               "target": order["target"], "order_id": getattr(err, "order_id", None) or f"unknown:{sig['id']}",
               "stop_order_id": None, "target_order_id": None, "signal": sig["id"], "opened_at": now,
               "expected_price": order["price"], "timeframe": sig.get("timeframe"),
               "initial_stop": order["stop"], "trailed": False,
               **({"fingerprint": sig["fingerprint"]} if sig.get("fingerprint") else {}),
               "provisional": {"since": now, "reason": _err_text(err)}, **size_steps.kept(order)}
        pos = self._book_position(key, pos, order.get("account"))
        ev = _journal("open_unknown", **{k: v for k, v in pos.items() if k != "provisional"},
                      error=str(err),
                      message=f"The {order['side']} {sig['symbol']} order was sent but the venue's answer did not "
                              f"say whether it filled. It is not sent again. Your agent tracks it as open, with "
                              f"its stop and target, until the venue shows it or shows it is not there.")
        self.publish("trade", ev)
        return ev

    def _resolve_provisional(self, key: str, pos: Dict, live: Dict) -> Optional[Dict]:
        """The venue shows the position a provisional record stood for: fill in its real entry
        and size. Returns the record as it is now (None if it was closed meanwhile). Not while the
        account it is on is unconfirmed: the trade shown could be another one, such as the
        user's own on a new account, and its size and entry would then pass for ours."""
        if live.get("side") != pos.get("side"):
            return pos
        if pos.get("account_unsure"):
            pos = self._confirm_account(key, pos) or pos
            if pos.get("account_unsure"):
                return pos
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos) or not p[key].get("provisional"):
                return p.get(key)
            rec = p[key]
            rec.pop("provisional", None)
            entry, qty = live.get("entry"), live.get("qty")
            if _finite(entry) and entry > 0:
                rec["entry"] = float(entry)
            if _finite(qty) and qty > 0:
                rec["qty"] = float(qty)
            self._save_positions(p)
        fault = None
        try:
            ad = self.adapter(pos["connection"])
            protected = ad.protection_active(pos["symbol"])
            fault = ad.stop_fault(pos["symbol"], rec) if protected else None
        except Exception:  # noqa: BLE001 - only a hint for the message below
            protected = None
        if fault:   # a stop that does not protect it is no stop
            protected = False
        self.publish("trade", _journal(
            "open_confirmed", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
            side=rec["side"], qty=rec["qty"], entry=rec["entry"], signal=pos.get("signal"), stop_seen=protected,
            message=f"The {rec['side']} {pos['symbol']} whose fill was unknown is open at the venue."
                    + (f" The stop-loss there is not the one that was set: {fault}. Check it on the venue." if fault else
                       " No stop-loss of it was found there: check it on the venue." if protected is False else "")))
        return rec

    def _drop_provisional(self, key: str, pos: Dict, why: str) -> Optional[Dict]:
        """A provisional record the venue confirms is not there: take it off the books with no
        P&L (nothing filled, so nothing was made or lost on it)."""
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos):
                return None
            p.pop(key)
            self._save_positions(p)
            self._live.pop(key, None)
            self._missing.pop(key, None)
        ev = _journal("open_not_filled", connection=pos["connection"], strategy=pos["strategy"],
                      symbol=pos["symbol"], side=pos["side"], signal=pos.get("signal"), reason=why,
                      message=f"The {pos['side']} {pos['symbol']} whose fill was unknown is not at the venue: "
                              f"it did not fill. Nothing was booked for it.")
        self.publish("trade", ev)
        return ev

    def _record_unprotected(self, sig: Dict, settings: Dict, order: Dict, err: Exception) -> Dict:
        """The entry filled, the venue refused its stop-loss, and the adapter's own close failed
        too: the position is open with no stop. It stays on the books with what filled, marked
        ``unprotected`` (its risk counts as unmeasured, not as if a stop held it) and
        ``pending_close``, so reconcile retries the close on the usual backoff and the kill
        switch covers it. Never journalled as a plain failure."""
        got = getattr(err, "still_open", None) or {}
        qty = got.get("qty") if _finite(got.get("qty")) and got["qty"] > 0 else order["qty"]
        qty = min(qty, order["qty"])   # some venues read it off the whole position: never more than was asked
        price = got.get("price") if _finite(got.get("price")) and got["price"] > 0 else order["price"]
        now = int(time.time())
        key = f"{settings['connection']}:{sig['symbol']}"
        pos = {"connection": settings["connection"], "strategy": sig["strategy"], "symbol": sig["symbol"],
               "side": order["side"], "qty": float(qty), "entry": float(price), "stop": order["stop"],
               "target": order["target"], "order_id": got.get("order_id") or f"unprotected:{sig['id']}",
               "stop_order_id": None, "target_order_id": None, "signal": sig["id"], "opened_at": now,
               "expected_price": order["price"], "timeframe": sig.get("timeframe"),
               "initial_stop": order["stop"], "trailed": False, "unprotected": True, **size_steps.kept(order),
               **({"fingerprint": sig["fingerprint"]} if sig.get("fingerprint") else {})}
        pos = self._book_position(key, pos, order.get("account"))
        ev = _journal("open_unprotected", **pos, error=str(err),
                      message=f"The {order['side']} {sig['symbol']} opened, but the venue refused its stop-loss and "
                              f"the close that followed failed too. It is OPEN WITHOUT A STOP. Your agent keeps "
                              f"trying to close it. Close it on the venue now if you can.")
        self.publish("trade", ev)
        self._close_refused(key, pos, "its stop-loss was refused", err)
        return ev

    def _close(self, key: str, why: str, expect: Optional[Dict] = None,
               timing: Optional[Dict] = None) -> Dict:
        """Close the position at ``key``. With ``expect``, only if it is still that position: a
        retry from an older snapshot never closes one that has since replaced it. ``timing`` is
        the delay marks of an exit signal (``None`` for a kill, stop hit or reconcile close); it
        is only recorded on a clean close and can never change the close itself."""
        with self.lock:
            pos = self.positions().get(key)
            if not pos or (expect is not None and not self._same_position(pos, expect)):
                return {}
            if pos.get("account_ask"):
                # you have not said yet whether the trade the venue shows is this one: a close
                # sent now could close yours. Nothing is sent and it is said to be still open; it
                # is looked at again until you answer, or the trade is gone from the venue.
                try:
                    ad = self.adapter(pos["connection"])
                    ad.forget_cached_reads()
                    gone = not ad.position(pos["symbol"])
                except Exception as e:  # noqa: BLE001
                    return self._close_refused(key, pos, why, e)
                if gone:   # one empty read is not proof: the same spaced reads as any missing position
                    # only "confirmed" is proof; a timeout is not, so it stays on the books
                    if self._confirm_missing_reads(key, pos, time.time()) == "confirmed":
                        return self._settle_old_account(key, pos) or {}
                    return self._close_refused(key, pos, why, adapters.AdapterError(
                        "the venue did not show it this time; it is read again before it is taken off the books"))
                self._missing.pop(key, None)   # shown again: any empty reads before it count for nothing
                return self._close_refused(key, pos, why, adapters.AdapterError(HELD_NOT_COVERED))
            if self._of_old_account(pos) or pos.get("account_unsure"):
                # its account may not be the one the connection trades now: one fresh read decides.
                # The same trade there: closed as normal. Nothing there or another trade: ours went
                # with the old account, taken off the books, P&L unknown, and the other trade is
                # left alone. A read that fails is a refused close, retried, never a settle.
                try:
                    ad = self.adapter(pos["connection"])
                    ad.forget_cached_reads()
                    live = ad.position(pos["symbol"])
                except Exception as e:  # noqa: BLE001
                    return self._close_refused(key, pos, why, e)
                match = self._venue_match(pos, live)
                if not self._of_old_account(pos):
                    # booked on the account the record trades now, only not confirmed yet: ask once
                    # more. Confirmed, it is ours whatever its fill price was, and closed as normal.
                    # Not confirmed and not a match: a refused close, tried again, never a settle.
                    pos = self._confirm_account(key, pos) or pos
                    if live and live.get("side") != pos.get("side"):   # the other way round: never ours
                        return self._close_refused(key, pos, why, adapters.AdapterError(
                            f"the venue shows a {live.get('side')} {pos['symbol']}, not our {pos['side']}, so "
                            f"nothing was sent: check it on the venue"))
                    if not pos.get("account_unsure"):
                        match = "yes"
                    elif match == "ask" or (match == "no" and live):
                        return self._close_refused(key, pos, why, adapters.AdapterError(
                            "which account it is on could not be read, so nothing was sent; it is tried again"))
                if match == "ask":
                    self._hold_for_you(key, pos)
                    return self._close_refused(key, self.positions().get(key) or pos, why,
                                               adapters.AdapterError(HELD_NOT_COVERED))
                if match == "no" and live:   # a different trade in that market: left alone
                    self._say_other_trade(pos, live)
                    return self._settle_old_account(key, {**pos, "account_unsure": False}) or {}
                if match == "no" and self._of_old_account(pos):   # not there: it went with the old account
                    return self._settle_old_account(key, pos) or {}
                # the same trade, or booked on the account now in force and not shown (the miss
                # checks below decide, and they never book an unsure one closed without proof)
            if pos.get("provisional"):   # learn its real entry first, so the close is booked on it
                try:
                    live = self.adapter(pos["connection"]).position(pos["symbol"])
                except Exception:  # noqa: BLE001 - the close below decides
                    live = None
                if live:
                    pos = self._resolve_provisional(key, pos, live) or pos
            if accounts.aware(self.connections().get(pos["connection"])):
                # on a connection whose account can change, a close is sent only after a fresh read
                # shows nothing the other way round in this market: the mark that led here may have
                # been cleared since (a retry, another read), so the check is made on every path
                try:
                    ad = self.adapter(pos["connection"])
                    ad.forget_cached_reads()
                    live = ad.position(pos["symbol"])
                except Exception as e:  # noqa: BLE001 - cannot tell: nothing is sent, tried again
                    return self._close_refused(key, pos, why, e)
                if live and live.get("side") and live.get("side") != pos.get("side"):
                    return self._close_refused(key, pos, why, adapters.AdapterError(
                        f"the venue shows a {live.get('side')} {pos['symbol']}, not our {pos['side']}, so "
                        f"nothing was sent: check it on the venue"))
            decided_mono = (timing or {}).get("_decided_mono")
            send_mono = time.perf_counter()
            try:
                res = self.adapter(pos["connection"]).close(pos["symbol"])
            except Exception as e:  # noqa: BLE001 - refused, keys missing, venue down: all retried
                return self._close_refused(key, pos, why, e)
            if not res:
                return self._close_unseen(key, pos, why)
            row_timing = None
            if timing is not None:
                venue_s = max(0.0, time.perf_counter() - send_mono)
                machine_s = max(0.0, send_mono - decided_mono) if decided_mono is not None else None
                row_timing = _timing_public(timing, machine_s, venue_s, 0)
            return self._finalize_close(key, pos, why, res, timing=row_timing) or {}

    def _close_unseen(self, key: str, pos: Dict, why: str) -> Dict:
        """The venue's read before our close did not show the position ({} from ``close``).
        One read is not enough (it can miss a position that is still open), so this counts as
        one miss in reconcile's own check (``_confirm_missing``: two fresh reads in a row, no
        stop or target still active, and its deal listed where the venue lists deals). Confirmed gone: its stop or target closed it first, so
        that close is recorded (its real fill and cause, not an exit at no price) and the
        leftover orders are cancelled. Not yet: nothing is cancelled, the position stays on the
        books with its stop, and the close is tried again like a refused one."""
        verdict = self._confirm_missing(key, pos, time.time())
        if verdict == "no_deal_timeout":
            return self._booked_without_proof(key, pos) or {}
        if verdict:
            return self._finalize_close(key, pos, None, None) or {}
        return self._close_refused(key, pos, why, adapters.AdapterError(
            f"the venue's read did not show {pos['symbol']}, and one read is not enough to call it "
            f"closed; its stop-loss was kept and the close will be tried again"))

    def _close_refused(self, key: str, pos: Dict, why: str, err: Exception) -> Dict:
        """The venue refused our close: mark the position ``pending_close`` so reconcile tries
        again with backoff (``CLOSE_RETRY_DELAYS``, then every ``CLOSE_RETRY_SLOW`` s), and
        journal the attempt. The position stays on the books, and the adapter left its stop
        at the venue (the close contract), so it is never left unprotected and untracked."""
        now = time.time()
        held = {"held": True} if pos.get("account_ask") else {}   # waiting for the user: no close is sent
        before = pos.get("pending_close") or {}
        attempts = int(before.get("attempts") or 0) + 1
        fast = len(CLOSE_RETRY_DELAYS)
        delay = CLOSE_RETRY_DELAYS[attempts - 1] if attempts <= fast else CLOSE_RETRY_SLOW
        pending = {"reason": why, "attempts": attempts, "since": before.get("since") or int(now),
                   "next_try": now + delay, "error": _err_text(err)}
        with self.lock:
            p = self.positions()
            if self._same_position(p.get(key), pos):
                p[key]["pending_close"] = pending
                self._save_positions(p)
        ev = _journal("failed", connection=pos["connection"], symbol=pos["symbol"], error=str(err),
                      action="close", reason=why, attempt=attempts, next_try=int(now + delay), **held)
        self.publish("trade", ev)
        if attempts == fast + 1:
            self.publish("trade", _journal(
                "close_failed", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
                side=pos["side"], qty=pos["qty"], reason=why, attempts=attempts, error=str(err),
                unprotected=bool(pos.get("unprotected")), **held,
                message=f"{pos['symbol']} is still open: {HELD_NOT_COVERED}." if held else
                        f"{pos['symbol']} is still open: the venue refused {attempts} closes in a row. "
                        f"Still trying every {CLOSE_RETRY_SLOW} s; "
                        + ("it has NO stop-loss at the exchange. " if pos.get("unprotected") else
                           "its stop-loss stays at the exchange. ") +
                        f"Check the position on the venue."))
        return ev

    @staticmethod
    def _same_position(a: Optional[Dict], b: Optional[Dict]) -> bool:
        """Whether two records are the same position: the same opening order at the same time.
        A position closed and re-opened on the same market is a different one."""
        return bool(a and b) and a.get("order_id") == b.get("order_id") and a.get("opened_at") == b.get("opened_at")

    def _finalize_close(self, key: str, pos: Dict, why: Optional[str], res: Optional[Dict],
                        timing: Optional[Dict] = None) -> Optional[Dict]:
        """Take ``pos`` off the books and journal its close: exactly once per position.

        Both the signal threads (``_close``) and the reconcile thread come here. Under the lock,
        the record is re-read and must still be this same position (``_same_position``); if
        another path already closed it, or a new position has since opened on the key, this is
        a no-op and returns None. The lock is held to the end, so leftover orders are cancelled
        before any new position on this market can place its own stop.

        ``res`` is the venue's reply to our close, or None when the venue closed the position
        itself (stop or target hit). ``why`` None means: label it from the venue's own record
        of the close, or failing that from the exit price (marked ``reason_estimated``)."""
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos):
                return None
            if p[key].get("provisional") and res is None:
                # never seen at the venue and gone there: it did not fill. No P&L. A stop or
                # target the venue may have taken with it is cancelled, as for any close here.
                ev = self._drop_provisional(key, p[key], why or "not at the venue")
                try:
                    self.adapter(pos["connection"]).cleanup(pos["symbol"])
                except Exception as e:  # noqa: BLE001 - report loudly: a leftover order is dangerous
                    self.publish("trade", _journal("failed", connection=pos["connection"], symbol=pos["symbol"],
                                                   error=f"could not cancel leftover orders: {e}", action="cleanup"))
                return ev
            unconfirmed = bool(p[key].get("provisional"))
            booked = self._close_booked(pos)
            p.pop(key)
            # with no room for its "closed" row it leaves the file after that row: a stop of the app in
            # between would forget the trade and its loss
            self._save_positions(p, hold=not kept.room(state.home() / "closed-row"))
            if booked:   # the log had room for its row, the positions had not, and the app stopped
                return None
            self._live.pop(key, None)
            seen = (self._missing_for(key, pos) or {}).get("fills")   # read while confirming the miss
            self._missing.pop(key, None)
            ad = self.adapter(pos["connection"])
            if res is None:
                try:  # the other protective order (target after a stop, or stop after a target) is still live
                    ad.cleanup(pos["symbol"])
                except Exception as e:  # noqa: BLE001 - report loudly: a leftover order is dangerous
                    self.publish("trade", _journal("failed", connection=pos["connection"], symbol=pos["symbol"],
                                                   error=f"could not cancel leftover orders: {e}", action="cleanup"))
            exit_px, fee, estimated, venue_pnl = (res or {}).get("price"), 0.0, False, None
            pnl_fees = "none"   # which fees the result below has in it; ours never has the entry fee
            if not (_finite(exit_px) and exit_px > 0):   # never a price that is not a number
                exit_px = None
            fills = None
            if not exit_px:  # the venue closed it, or took our close without a price: read its record
                try:
                    fills = seen or ad.exit_fills(pos["symbol"], pos["side"], int(pos["opened_at"]) * 1000)
                except Exception:  # noqa: BLE001
                    fills = None
                if fills and _finite(fills.get("price")) and fills["price"] > 0:
                    exit_px = fills["price"]
                    if _finite(fills.get("fee")):
                        fee, pnl_fees = fills["fee"], "exit"
                    # the venue's own net result, when it reports one as a number
                    venue_pnl = fills.get("pnl") if _finite(fills.get("pnl")) else None
                else:  # the venue cannot tell us: estimate from the current price
                    try:
                        exit_px = ad.price(pos["symbol"])
                    except Exception:  # noqa: BLE001
                        exit_px = None
                    if not (_finite(exit_px) and exit_px > 0):
                        exit_px = None
                    estimated = True
            if why is None:  # the venue closed it: its own record says why, else a marked guess
                why, why_fields = _close_reason(pos, fills, exit_px)
            else:            # our own close (an exit signal, the kill switch)
                why_fields = {"close_reason": "app", "reason_estimated": False}
            d = 1 if pos["side"] == "long" else -1
            pnl = round((exit_px - pos["entry"]) * pos["qty"] * d - fee, 4) if exit_px else None
            if venue_pnl is not None:
                pnl, pnl_fees = round(float(venue_pnl), 4), "all"
            elif unconfirmed:
                pnl = None   # its entry was never read from the venue: no P&L from a guess
            ev = _journal("closed", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
                          side=pos["side"], qty=pos["qty"], entry=pos["entry"], exit=exit_px, pnl=pnl, fee=fee,
                          pnl_fees=pnl_fees if pnl is not None else None,
                          # the timeframe the loss pause counts its candles in, so the status screen reads it back
                          timeframe=pos.get("timeframe"),
                          opened_at=pos.get("opened_at"), open_order_id=pos.get("order_id"),   # ``_close_booked``
                          reason=why, estimated=estimated, order_id=(res or {}).get("order_id"),
                          account=accounts.account_of(pos), **why_fields,
                          **({"timing": timing} if timing else {}))
            self.publish("trade", ev)
            # A close is what can cross a switch-off rule, so check it right here.
            self.check_switch_off(pos["strategy"], pos["symbol"], pos["connection"])
            return ev

    @staticmethod
    def _close_booked(pos: Dict) -> bool:
        """Whether the journal already has the "closed" row of this very position: the same opening order
        and time on the same connection. A position without both is never taken for a booked one."""
        return bool(pos.get("opened_at") and pos.get("order_id")) and any(
            e["event"] == "closed" and e.get("connection") == pos.get("connection") and e.get("symbol") == pos.get("symbol")
            and e.get("opened_at") == pos["opened_at"] and e.get("open_order_id") == pos["order_id"]
            for e in journal(5000))

    def check_switch_off(self, strategy: Optional[str] = None, symbol: Optional[str] = None,
                         connection: Optional[str] = None, raise_errors: bool = False) -> List[Dict]:
        """Apply the user's switch-off rules (``switchoff.check``) and announce every deployment
        switched off, the same way every other trading event is announced. It only ever turns
        a deployment off; it never closes a position."""
        try:
            fired = switchoff.check(strategy, symbol, connection)
        except Exception as e:  # noqa: BLE001 - report loudly, never kill the caller
            if raise_errors:
                raise
            msg = f"could not check the switch-off rule: {e}"
            if msg != getattr(self, "_switch_off_error", None):   # once per distinct problem, not every 15 s
                self._switch_off_error = msg
                self.publish("trade", _journal("failed", strategy=strategy, symbol=symbol,
                                               connection=connection, error=msg, action="switch_off"))
            return []
        self._switch_off_error = None
        for ev in fired:
            self.publish("trade", ev)
        return fired

    # ------------------------------------------------------------ extra exits
    def manage_exits(self, strategy: str, symbol: str, connection: str, candles: List[Dict],
                     timeframe: str, rules: Optional[Dict]) -> List[Dict]:
        """Apply a strategy's extra exits (``exits.py``) to the position it holds here, on
        closed ``candles`` of the prices it trades on. Called at each candle close.

        Checked once per closed bar per position, like the backtest, so a page refresh that
        re-evaluates the same bar does nothing twice. A close that fails is journalled by
        ``_close`` and tried again at the next evaluation. Exits run whatever the trading mode,
        like an exit signal: off stops new trades, not the way out of one.

        The trailing stop is moved at the venue (``move_stop``) when the best close since entry
        calls for a tighter stop than the one in force. If the move fails the old stop stays, a
        ``failed`` event is journalled, and the next bar tries again. The stop in force and the
        best close are saved in positions.json, so a restart neither forgets a moved stop nor
        loosens it."""
        if not rules or not candles:
            return []
        key = f"{connection}:{symbol}"
        out: List[Dict] = []
        with self.lock:
            pos = self.positions().get(key)
            if not pos or pos.get("strategy") != strategy:
                self._exit_bar.pop(key, None)
                return []
            bar = candles[-1]["ts"]
            if self._exit_bar.get(key) == bar:
                return []
            self._exit_bar[key] = bar
            limit = exits.time_limit_bars(rules, timeframe)
            if limit:
                held = exits.bars_held(int(pos["opened_at"]) * 1000, candles, timeframe)
                if held >= limit:
                    ev = self._close(key, "time limit")
                    if ev.get("event") != "closed":
                        self._exit_bar.pop(key, None)  # the close failed: try again next time
                    out.append(ev)
                    return out
            if exits.trailing(rules):
                ev = self._trail(key, pos, candles, timeframe, rules)
                if ev:
                    out.append(ev)
        return out

    def _trail(self, key: str, pos: Dict, candles: List[Dict], timeframe: str, rules: Dict) -> Optional[Dict]:
        """One trailing-stop step for a held position, at a candle close. Not while the
        position is provisional: there is no known stop order or entry to trail from yet. Nor
        while it is held for the user's answer: the stop there could be that of their own trade."""
        if pos.get("provisional") or pos.get("account_ask"):
            return None
        side, d = pos["side"], (1 if pos["side"] == "long" else -1)
        initial = pos.get("initial_stop", pos["stop"])
        r_dist = abs(pos["entry"] - initial)
        entry_bar = exits.entry_bar_ts(int(pos["opened_at"]) * 1000, timeframe)
        since = [c["close"] for c in candles if c["ts"] >= entry_bar]
        best = (max if d == 1 else min)([pos.get("best", pos["entry"]), pos["entry"], *since])
        p = self.positions()
        if key in p and p[key].get("best") != best:
            p[key]["best"] = best
            self._save_positions(p)
        new = exits.trail_stop(rules, side, pos["entry"], r_dist, best, pos["stop"])
        if new is None:
            return None
        last = candles[-1]["close"]
        if (last - new) * d <= 0:   # a stop past the price now would fire at once: wait for a bar
            return None
        try:
            ad = self.adapter(pos["connection"])
            if getattr(type(ad), "move_stop", None) is adapters.BaseAdapter.move_stop:
                if pos.get("trail_unsupported"):
                    return None
                p = self.positions()
                if key in p:
                    p[key]["trail_unsupported"] = True
                    self._save_positions(p)
                ev = _journal("skipped", connection=pos["connection"], strategy=pos["strategy"],
                              symbol=pos["symbol"], action="move_stop",
                              reason=f"{getattr(ad, 'label', 'this venue')} cannot move a stop, so the trailing "
                                     f"stop is not applied; the stop stays at {pos['stop']}")
                self.publish("trade", ev)
                return ev
            res = ad.move_stop(pos["symbol"], side, new, pos.get("stop_order_id"))
        except (adapters.AdapterError, TradeError) as e:
            ev = _journal("failed", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
                          action="move_stop", error=str(e), stop=pos["stop"], wanted_stop=new,
                          note="the old stop stays; tried again at the next bar")
            self.publish("trade", ev)
            return ev
        p = self.positions()
        if key not in p:          # closed meanwhile (reconcile or the kill switch): nothing to record
            return None
        old = p[key]["stop"]
        p[key].update({"stop": new, "trailed": True,
                       "stop_order_id": res.get("stop_order_id") or p[key].get("stop_order_id")})
        self._save_positions(p)
        ev = _journal("stop_moved", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
                      side=side, reason="trailing stop", stop_from=old, stop_to=new, best_close=best,
                      warnings=res.get("warnings", []))
        self.publish("trade", ev)
        return ev

    # ------------------------------------------------------------ reconcile / kill
    def reconcile(self) -> List[Dict]:
        """Detect positions the exchange closed (stop or target hit). Returns live position details.

        A position is booked closed only when the venue's reads confirm it is gone
        (``_confirm_missing``): one read that does not show it never closes it.

        Runs on its own thread beside the signal threads. The venue reads are slow, so they run
        outside ``self.lock`` on a snapshot; this never writes that snapshot back. A position
        found closed is handed to ``_finalize_close``, which re-reads under the lock and acts
        only if the record is still that same position, so a close by an exit signal or the kill
        switch meanwhile is journalled once, and a position opened meanwhile is kept.

        It also retries closes the venue refused (``pending_close``, see ``_close_refused``).

        Every connection is due on the first round, so starting the dashboard checks them all
        at once rather than waiting out each venue's pace. A connection with nothing of ours
        open is still read when its venue can list positions opened elsewhere on the account,
        at most every ``IDLE_CHECK_EVERY`` seconds. How each read went is kept in ``checks``."""
        out = []
        with self.lock:
            kept.flush()   # what a full disk refused, once there is room (kept.py)
        try:
            self.apply_account_changes()   # an account change not yet acted on (a crash, another process)
        except Exception:  # noqa: BLE001 - never stop the position checks over it; entries stay
            pass           # refused meanwhile (accounts.entry_block reads the same record)
        with self.lock:
            p = self.positions()
        now = time.time()
        retried = False
        for key, pos in p.items():  # refused closes whose next try is due, whatever the read pace
            pending = pos.get("pending_close")
            if pending and self._missing_for(key, pos):
                continue   # the venue did not show it: the reads below settle that first
            if pending and now >= float(pending.get("next_try") or 0):
                self._close(key, pending.get("reason") or "retrying a refused close", expect=pos)
                retried = True
        if retried:
            with self.lock:
                p = self.positions()
        held = {pos["connection"] for pos in p.values()}
        due, pace = set(), {}
        for c in self.connections():
            pace[c] = self._reconcile_every(c) if c in held else max(self._reconcile_every(c), IDLE_CHECK_EVERY)
            if now - self._checked_at.get(c, 0.0) >= pace[c]:
                due.add(c)
        for c in due:
            self._checked_at[c] = now
        floor_closed, noted = False, set()
        for c in due:  # the loss floor, before the position reads: what it closes is not read
            try:
                floor_closed = self._check_floor(c, now, noted) or floor_closed
            except Exception as e:  # noqa: BLE001 - a floor check must never stop the reads below
                self.publish("trade", _journal("failed", connection=c, action="floor_check", error=str(e)))
        if floor_closed:
            with self.lock:
                p = self.positions()
        errors: Dict[str, str] = {}
        for key in [k for k in list(self._missing) if k not in p]:  # closed meanwhile
            self._missing.pop(key, None)
        for c in due:  # a read that would confirm a miss must be new, not the adapter's cached one
            if any(pos["connection"] == c and self._missing_for(key, pos) for key, pos in p.items()):
                try:
                    self.adapter(c).forget_cached_reads()
                except Exception:  # noqa: BLE001 - the read below reports a broken connection
                    pass
        for c in (due & held) - noted:  # what the account is worth, for the daily loss
            try:
                self._note_equity(c, self.adapter(c).balance(""), now)
            except Exception:  # noqa: BLE001 - unreadable: the last reading and closed trades still count
                pass
        for key, pos in p.items():
            if pos["connection"] not in due:  # read recently: show what that read said
                out.append({**pos, "live": self._live.get(key)})
                continue
            try:
                live = self.adapter(pos["connection"]).position(pos["symbol"])
            except Exception as e:  # noqa: BLE001 - network: try again next round
                errors.setdefault(pos["connection"], str(e))
                out.append({**pos, "live": None, **certs.fields(e, key=True)})
                continue
            if pos.get("provisional"):   # an entry whose fill is unknown: the venue settles it
                if live is not None:
                    self._missing.pop(key, None)
                    self._live[key] = live
                    rec = self._resolve_provisional(key, pos, live) or pos
                    out.append({**rec, "live": live})
                    continue
                verdict = self._confirm_missing(key, pos, now)
                if verdict == "confirmed":
                    self._drop_provisional(key, pos, "two reads in a row did not show it")
                elif verdict == "protected_timeout":
                    if self._drop_provisional(key, pos, "not shown for a long time; leftover orders cancelled"):
                        try:
                            self.adapter(pos["connection"]).cleanup(pos["symbol"])
                        except Exception as e:  # noqa: BLE001 - report loudly: a leftover order is dangerous
                            self.publish("trade", _journal(
                                "failed", connection=pos["connection"], symbol=pos["symbol"],
                                error=f"could not cancel leftover orders: {e}", action="cleanup"))
                else:
                    out.append({**pos, "live": None, "missing_at_venue": True})
                continue
            if live is None:
                verdict = self._confirm_missing(key, pos, now)
                if verdict == "protected_timeout":
                    since = (self._missing_for(key, pos) or {}).get("since", now)
                    ev = self._finalize_close(key, pos, None, None)
                    if ev:
                        mins = int(round((now - since) / 60.0))
                        self.publish("trade", _journal(
                            "closed_after_missing", connection=pos["connection"], strategy=pos["strategy"],
                            symbol=pos["symbol"], side=pos["side"], qty=pos["qty"],
                            missing_seconds=int(now - since),
                            message=f"The venue has not shown the {pos['side']} {pos['symbol']} for "
                                    f"{mins} minutes while a stop or target of it stayed active, so it "
                                    f"is booked closed and its leftover orders were cancelled."))
                elif verdict == "confirmed":
                    self._finalize_close(key, pos, None, None)
                elif verdict == "no_deal_timeout":
                    self._booked_without_proof(key, pos)
                else:  # not confirmed gone: still ours to manage, shown with the last read of it
                    out.append({**pos, "live": self._live.get(key), "missing_at_venue": True})
            else:
                self._missing.pop(key, None)  # seen again: the earlier miss was a bad read
                self._live[key] = live
                pos = self._compare_liquidation(key, pos, live)
                out.append({**pos, "live": live})
        for c in due:
            self._record_check(c, now, pace[c], sum(1 for pos in p.values() if pos["connection"] == c),
                               errors.get(c))
        return out

    def _compare_liquidation(self, key: str, pos: Dict, live: Dict) -> Dict:
        """Once per position, the first time the venue reports its liquidation price: compare it
        with the stop. When the liquidation comes first, journal one ``liquidation_before_stop``
        alert. Nothing is closed: what to do is the user's decision. A read with no figure
        compares nothing, so a later read tries again. Returns the record as it now stands."""
        if pos.get("liq_compared") or not isinstance(live, dict):
            return pos
        res = liquidation.compare_live(pos.get("entry"), pos.get("stop"), pos.get("side"), live.get("liquidation"),
                                       self.cfg["execution"].get("liquidation_buffer_pct",
                                                                 liquidation.DEFAULT_BUFFER_PCT))
        if res is None:
            return pos
        with self.lock:
            p = self.positions()
            cur = p.get(key)
            if not self._same_position(cur, pos) or cur.get("liq_compared"):
                return pos
            cur["liq_compared"] = {**res, "at": int(time.time())}
            self._save_positions(p)
        if res["state"] == "before":
            self.publish("trade", _journal(
                "liquidation_before_stop", connection=pos["connection"], strategy=pos["strategy"],
                symbol=pos["symbol"], side=pos["side"], entry=pos.get("entry"), stop=pos.get("stop"),
                liquidation=res["liquidation"], message=res["says"]))
        return cur

    # ------------------------------------------------------------ the loss floor
    def floor_latches(self) -> Dict[str, Dict]:
        """Connections whose loss reached the floor: {connection: what was measured}. Written
        only by this engine; cleared only by the user in the dashboard (``release_floor``)."""
        latches = state.read_json(FLOOR_LATCH, {})
        return latches if isinstance(latches, dict) else {}

    def release_floor(self, connection: str, why: str, floor_above: Optional[float] = None,
                      only_if: Optional[Dict] = None) -> bool:
        """Clear the latch of ``connection``. With ``floor_above`` (the shared floor the user just
        raised): only if the floor now in force there, the account's own included, is above the one
        it was latched at. With ``only_if``: only while the latch is still that one. Called from the
        dashboard's own actions only: a raised floor, a re-measured baseline, a new account started,
        a connection added again or removed. No CLI command calls it."""
        with self.lock:
            latches = self.floor_latches()
            latch = latches.get(connection)
            if not latch or (only_if is not None and latch != only_if):
                return False
            if floor_above is not None:
                try:
                    accounts.load(strict=True)
                except accounts.Unreadable:
                    return False   # an own floor may be in force: it stays stopped
                if not float(self.floor_in_force(connection, floor_above)) > float(latch.get("floor") or 0.0):
                    return False
            latches.pop(connection)
            state.write_json(FLOOR_LATCH, latches)
            self._floor_hits.pop(connection, None)
        self.publish("trade", _journal("floor_released", connection=connection, reason=why))
        return True

    def _floor_now(self):
        """The loss floor on disk right now (the user may have just changed it), read with the
        same fail-closed rule as ``_refresh_config`` but without touching ``self.cfg``: a broken
        or cut-off file falls back to the floor the engine already holds."""
        try:
            path = state.config_path()
            user = state.yaml.safe_load(path.read_text()) if path.exists() else None
            if isinstance(user, dict) and isinstance(user.get("limits"), dict):
                return state.load_config()["limits"].get("max_total_loss_usd")
        except Exception:  # noqa: BLE001 - keep the last good value
            pass
        return self.cfg.get("limits", {}).get("max_total_loss_usd")

    def floor_in_force(self, connection: str, shared=None):
        """The loss floor that counts on ``connection``: the tighter of the shared one (on disk now,
        or ``shared``) and the one the user set for the account it trades. None: no floor."""
        shared = self._floor_now() if shared is None else shared
        return risk.with_account_floor({"max_total_loss_usd": shared},
                                       accounts.floor_for(connection))["max_total_loss_usd"]

    def _close_all_on(self, connection: str, skip_pending: bool) -> bool:
        """Close every position this app opened on ``connection`` (positions opened by hand
        are not in its book, so never touched) through the normal close path: a refused close
        is marked ``pending_close`` and retried by reconcile. True if any close was tried."""
        tried = False
        for key, pos in list(self.positions().items()):
            if pos.get("connection") != connection:
                continue
            if skip_pending and pos.get("pending_close"):
                continue   # already being retried on its own schedule
            try:
                self._close(key, FLOOR_REASON, expect=pos)
            except Exception as e:  # noqa: BLE001 - one position must never keep the others open
                self.publish("trade", _journal("failed", connection=connection, symbol=pos.get("symbol"),
                                               action="close", reason=FLOOR_REASON, error=str(e)))
            tried = True
        return tried

    def _check_floor(self, connection: str, now: float, noted: Optional[set] = None) -> bool:
        """One floor check for ``connection`` in a reconcile round. True if it closed anything.
        A balance it read is also the daily loss's reading for this round (``_note_equity``),
        and ``connection`` is added to ``noted`` so reconcile does not read it twice.

        Never on bad data: the floor must be a finite amount above zero, the baseline a known
        finite amount above zero, and the equity read a finite number above zero (an adapter
        that reads a missing field as 0 must not read as the whole account lost). The loss must
        be at or past the floor on ``FLOOR_CONFIRM_READS`` reads in a row, each a new venue read
        at least ``FLOOR_CONFIRM_SECONDS`` after the one before. Anything else restarts the
        count. A connection that cannot be measured is not closed; its entries are refused by
        the risk check instead (``account_loss_error``).

        The floor is the tighter of the shared one and the account's own (``floor_in_force``). A
        balance of another account than the one the start was measured on is never a loss: not while
        a new account waits for the user's start, nor when the venue names another one just now."""
        if connection in self.floor_latches():
            # already latched: anything still open here (a close the venue refused is retried
            # on its own schedule) is closed; nothing new can open while the latch stands
            return self._close_all_on(connection, skip_pending=True)
        floor = self.floor_in_force(connection)
        base = self.floor_baseline(self.connections().get(connection) or {})
        if not (_finite(floor) and floor > 0 and base is not None) or accounts.unmeasured(connection):
            self._floor_hits.pop(connection, None)
            return False
        hit = self._floor_hits.get(connection)
        if hit is not None and now - hit["last_at"] < FLOOR_CONFIRM_SECONDS:
            return False   # too soon after the last read: it could be the same reply
        try:
            ad = self.adapter(connection)
            if hit is not None:
                ad.forget_cached_reads()   # the confirming read must come from the venue again
            equity = ad.balance("")
        except Exception:  # noqa: BLE001 - an unreadable balance never closes anything
            self._floor_hits.pop(connection, None)
            return False
        if not (_finite(equity) and equity > 0):
            self._floor_hits.pop(connection, None)
            return False
        self._note_equity(connection, equity, now)
        if noted is not None:
            noted.add(connection)
        lost = base - float(equity)
        if lost < abs(float(floor)) or self._other_account_shown(connection, ad):
            self._floor_hits.pop(connection, None)
            return False
        if hit is None:
            self._floor_hits[connection] = {"reads": 1, "last_at": now, "equity": float(equity)}
            return False
        hit["reads"] += 1
        hit["last_at"] = now
        if hit["reads"] < FLOOR_CONFIRM_READS:
            return False
        self._floor_hits.pop(connection, None)
        mine = [p for p in self.positions().values() if p.get("connection") == connection]
        own = _finite(floor) and self._floor_now() != floor   # the account's own floor, not the shared one
        latch = {"at": int(now), "floor": abs(float(floor)), "baseline": base,
                 "equity": float(equity), "loss": round(lost, 6), "positions": len(mine),
                 "account": accounts.current(connection), **({"own": True} if own else {})}
        with self.lock:   # one step with a re-measure or a start, which write the baseline under it
            if self.floor_in_force(connection) != floor or accounts.unmeasured(connection) \
                    or self.floor_baseline(self.connections().get(connection) or {}) != base:
                return False   # you re-measured it or changed the floor during the read: judged afresh next time
            latches = self.floor_latches()
            latches[connection] = latch
            state.write_json_or_keep(FLOOR_LATCH, latches)
        n = len(mine)
        self.publish("trade", _journal(
            "floor_reached", connection=connection, **{k: v for k, v in latch.items() if k != "at"},
            message=f"{connection} is down ${lost:,.2f} since its start, which reached "
                    f"{'the loss floor you set for this account,' if own else 'your loss floor of'} "
                    f"${abs(float(floor)):,.2f}. Your agent is closing the {n} "
                    f"position{'' if n == 1 else 's'} it opened there and places nothing new until "
                    f"you {'' if own else 'raise the floor or '}re-measure the account in the dashboard."))
        self._close_all_on(connection, skip_pending=False)
        return True

    def _record_check(self, connection: str, at: float, every: float, held: int, error: Optional[str]) -> None:
        """Note how this round's read of ``connection`` went, and what else is open there."""
        foreign, ferr = None, None
        try:
            foreign = self.adapter(connection).foreign_positions()
        except Exception as e:  # noqa: BLE001 - a nicety on top of the check: never fatal
            ferr = str(e)
        prev = self._checks.get(connection) or {}
        if held == 0 and foreign is None and not ferr:
            # nothing of ours open, and this venue cannot list anyone else's: nothing was read
            self._checks[connection] = {"checked_at": None, "ok": True, "error": None, "positions": 0,
                                        "foreign": None, "every": every,
                                        "note": "nothing of this app's is open here"}
            self._save_checks()
            return
        if held == 0 and ferr:
            error = ferr
        self._checks[connection] = {
            "checked_at": prev.get("checked_at") if error else int(at),
            "ok": not error, "error": error, "failed_at": int(at) if error else None,
            "positions": held, "foreign": prev.get("foreign") if foreign is None else foreign,
            "every": every}
        new = {(f.get("symbol"), f.get("side")) for f in foreign or []} - \
              {(f.get("symbol"), f.get("side")) for f in prev.get("foreign") or []}
        if new:  # said once in the journal, the first time each one is seen
            _journal("foreign_positions", connection=connection, positions=foreign,
                     reason="positions opened elsewhere on this account")
        self._save_checks()

    def _save_checks(self) -> None:
        try:
            state.write_json(CHECKS, self._checks)
        except OSError:  # a status file is never worth failing a reconcile over
            pass

    def checks(self) -> Dict[str, Dict]:
        """Per connection: when its positions were last checked at the venue, or why they could
        not be. Read from this process when it has checked (the dashboard), otherwise from the
        last dashboard's file. ``stale`` says the last check is older than three rounds: the
        dashboard is stopped, or the venue has not answered since."""
        saved = self._checks or state.read_json(CHECKS, {})
        now = time.time()
        out = {}
        for name in self.connections():
            c = dict(saved.get(name) or {"checked_at": None, "ok": None, "error": None, "foreign": None,
                                         "note": "not checked yet: positions are only checked while "
                                                 "the dashboard runs"})
            last, every = c.get("checked_at"), float(c.get("every") or 15.0)
            c["stale"] = bool(last) and now - last > 3 * max(every, 15.0)
            out[name] = c
        return out

    def _missing_for(self, key: str, pos: Dict) -> Optional[Dict]:
        """The miss record of exactly this position (not one it replaced on the same market)."""
        miss = self._missing.get(key)
        return miss if self._same_position(miss, pos) else None

    def _confirm_missing(self, key: str, pos: Dict, now: float) -> Optional[str]:
        """``_confirm_missing_reads``, except for a position whose account is not confirmed yet
        (``account_unsure``): the venue's reads may be of another account than the one it is
        on, so their absence proves nothing. It is never dropped as not filled or booked closed
        on a timeout; only a closing deal the venue lists for it counts. It stays on the books,
        covered by its stop, exits and the kill switch, until a good read clears it."""
        verdict = self._confirm_missing_reads(key, pos, now)
        if not pos.get("account_unsure") or verdict is None:
            return verdict
        listed = verdict == "confirmed" and not pos.get("provisional") and \
            getattr(self.adapter(pos["connection"]), "LISTS_DEALS", False)
        if listed:
            return verdict
        miss = self._missing_for(key, pos) or {}
        if not miss.get("unsure_said"):
            miss["unsure_said"] = True
            self.publish("trade", _journal(
                "missing_account_unsure", connection=pos["connection"], strategy=pos["strategy"],
                symbol=pos["symbol"], side=pos["side"], qty=pos["qty"], account=pos.get("account"),
                message=f"The venue no longer shows the {pos['side']} {pos['symbol']}, but which account it was "
                        f"opened on is not confirmed, so it is kept as open"
                        + (f", and nothing new opens on {pos['connection']}. {HELD_NOT_COVERED}."
                           if pos.get("account_ask") else
                           f": its stop, exits and the kill switch still cover it, and nothing new opens on "
                           f"{pos['connection']}. Check it on the venue.")))
        return None

    def _confirm_missing_reads(self, key: str, pos: Dict, now: float) -> Optional[str]:
        """One more venue read did not show ``pos``. Returns None while it is kept open,
        "confirmed" once the read missed it ``MISS_CONFIRM_READS`` times in a row, at least
        ``MISS_CONFIRM_SECONDS`` apart, with no stop or target of it reported active, and
        "protected_timeout" once it has been missing for ``MISS_PROTECTED_MAX_SECONDS`` without
        a break although a stop or target stayed active. On a venue that lists its closed deals
        (``LISTS_DEALS``) the reads alone are not proof: it is "confirmed" only once its deal is
        listed, and "no_deal_timeout" after the same wait without one. (An entry whose fill is
        unknown may never have had a deal, so for it the reads decide everywhere.) Until then the position stays on the
        books, its exits and the kill switch still act on it. A read that shows it again drops
        this record (``reconcile``), so every count and clock starts over; so does a gap of more
        than ``MISS_GAP_SECONDS`` between two reads that miss it, since nothing was read then."""
        miss = self._missing_for(key, pos)
        gap = max(MISS_GAP_SECONDS, 3 * self._reconcile_every(pos["connection"]))
        warned = bool(miss and miss["warned"])   # the user was told once already
        if miss is not None and now - miss.get("seen_at", now) > gap:
            miss = None   # the reads stopped meanwhile: the misses before the gap say nothing now
        if miss is None:
            miss = {"order_id": pos.get("order_id"), "opened_at": pos.get("opened_at"),
                    "reads": 0, "last_at": 0.0, "since": now, "warned": warned}
            self._missing[key] = miss
        miss["seen_at"] = now
        if not miss["reads"] or now - miss["last_at"] >= MISS_CONFIRM_SECONDS:
            miss["reads"] += 1  # a separate read, not one too soon after the last miss
            miss["last_at"] = now
        try:
            protected = self.adapter(pos["connection"]).protection_active(pos["symbol"])
        except Exception:  # noqa: BLE001 - cannot tell: the two-read check still applies
            protected = None
        if protected:
            # its stop or target is still live at the venue, so the position is probably open
            # too: keep managing it, and tell the user once that the venue's reads disagree
            if not miss["warned"]:
                miss["warned"] = True
                self.publish("trade", _journal(
                    "missing_but_protected", connection=pos["connection"], strategy=pos["strategy"],
                    symbol=pos["symbol"], side=pos["side"], qty=pos["qty"],
                    message=f"The venue's position read did not show the {pos['side']} {pos['symbol']}, "
                            f"but its stop or target is still active there, so it is kept as open. "
                            f"Check it on the venue; closing it here closes it there too."))
            if miss["reads"] >= MISS_CONFIRM_READS and now - miss["since"] >= MISS_PROTECTED_MAX_SECONDS:
                return "protected_timeout"
            return None
        if miss["reads"] < MISS_CONFIRM_READS:
            return None
        if pos.get("provisional"):   # it may never have filled, so no closed deal will be listed
            return "confirmed"
        if self._close_listed(pos, miss):
            return "confirmed"
        if now - miss["since"] >= MISS_PROTECTED_MAX_SECONDS:
            return "no_deal_timeout"
        if not miss.get("no_deal_said"):
            miss["no_deal_said"] = True
            self.publish("trade", _journal(
                "missing_no_close_shown", connection=pos["connection"], strategy=pos["strategy"],
                symbol=pos["symbol"], side=pos["side"], qty=pos["qty"],
                message=f"The venue no longer shows the {pos['side']} {pos['symbol']}, but its list of closed "
                        f"trades does not show it closed either, so it is kept as open: its exits, the kill "
                        f"switch and the limits still cover it. Check it on the venue."))
        return None

    def _close_listed(self, pos: Dict, miss: Dict) -> bool:
        """Whether the venue's own list shows ``pos`` closed. True on a venue that cannot list
        its deals: there the reads decide, as before. A list that cannot be read proves
        nothing. The deals found are kept in ``miss``, so booking them needs no second read."""
        ad = self.adapter(pos["connection"])
        if not getattr(ad, "LISTS_DEALS", False):
            return True
        try:
            fills = ad.exit_fills(pos["symbol"], pos["side"], int(pos["opened_at"]) * 1000)
        except Exception:  # noqa: BLE001 - unreadable is not "no deal", and not proof either
            return False
        if not fills or not (_finite(fills.get("qty")) and fills["qty"] >= DEAL_COVERS * float(pos["qty"])):
            return False
        miss["fills"] = fills
        return True

    def _booked_without_proof(self, key: str, pos: Dict) -> Optional[Dict]:
        """Book a position the venue showed neither open nor closed for the whole wait, and say
        plainly that this is an estimate to check."""
        ev = self._finalize_close(key, pos, None, None)
        if ev:
            self.publish("trade", _journal(
                "closed_without_proof", connection=pos["connection"], strategy=pos["strategy"],
                symbol=pos["symbol"], side=pos["side"], qty=pos["qty"], pnl=ev.get("pnl"),
                message=f"For {MISS_PROTECTED_MAX_SECONDS / 60:.0f} minutes the venue showed neither the "
                        f"{pos['side']} {pos['symbol']} nor its close, so it is booked closed at an estimate. "
                        f"Check on the venue that it is really closed."))
        return ev

    def _reconcile_every(self, connection: str) -> float:
        """Seconds between checks that this connection's positions are still open. The user's
        ``execution.reconcile_seconds`` wins; otherwise the venue's own pace, since a venue that
        holds the stop on its own server and meters every call can be read less often."""
        mine = self.cfg.get("execution", {}).get("reconcile_seconds")
        if isinstance(mine, (int, float)) and mine > 0:
            return float(mine)
        try:
            return float(getattr(self.adapter(connection), "reconcile_every", 15.0))
        except Exception:  # noqa: BLE001 - a connection that cannot be built: the default pace
            return 15.0

    # ------------------------------------------------------------ accounts (accounts.py)
    def _account_send_check(self, connection: str, prepared: Optional[str], ad) -> Optional[str]:
        """Right before an entry is sent: why it must not be, or None. The record first (an
        account held, or another account than the one the order was prepared for), then the
        venue's own answer from the account read the sizing just made: another id there than
        the one on record is never traded, and counts as a read toward the change."""
        why = accounts.entry_block(connection, prepared)
        if why:
            return why
        other = self._other_account_shown(connection, ad)
        return (f"the venue shows another account on {connection} than {other}, so "
                f"nothing was sent; it is read again before anything new opens") if other else None

    def _other_account_shown(self, connection: str, ad) -> Optional[str]:
        """The label of the account on record when the venue names another one in the account read
        just made (which then counts as a read toward the change), else None. A read that fails or
        names none says nothing."""
        try:
            ident = ad.account_identity()
        except Exception:  # noqa: BLE001 - cannot tell now; the record decides
            return None
        if not (isinstance(ident, dict) and ident.get("id")):
            return None
        data = accounts.load(strict=False)
        cur = data["accounts"].get(accounts.current(connection, data) or "") or {}
        if cur.get("ref") and accounts.ref_of(data, ident["id"]) != cur["ref"]:
            try:
                accounts.observe(connection, ident, conn=self.connections().get(connection))
            except Exception:  # noqa: BLE001 - the refusal stands either way
                pass
            return cur.get("label") or "the one on record"
        return None

    def _book_position(self, key: str, pos: Dict, prepared: Optional[str]) -> Dict:
        """The one way a position record is written: every path that books a position (filled,
        fill unknown, open without a stop) comes here, so none can forget its account.

        It is written FIRST, so the kill switch, exits and reconcile cover it at once; only
        then is the venue asked which account it is on (``_confirm_account``). On a connection
        that can tell accounts apart it starts ``account_unsure``: until a good read of the
        venue shows the account it was booked on, it is never taken off the books as an old
        account's, never dropped as not filled, never booked closed without proof, and new
        entries on that connection wait. Exits and stops work as for any position."""
        conn = pos["connection"]
        k = prepared or accounts.key_for(conn)
        rec = {**pos, **({"account": k} if k else {})}
        if accounts.aware(self.connections().get(conn)):
            rec["account_unsure"] = True
        with self.lock:
            p = self.positions()
            p[key] = rec
            self._save_positions(p)
        return self._confirm_account(key, rec) or rec

    def _confirm_account(self, key: str, pos: Dict, ident: Optional[Dict] = None) -> Optional[Dict]:
        """Clear ``account_unsure`` on ``pos`` when a good read of the venue (``ident``, else one
        asked now from the adapter's cached account read) shows the very account it is booked
        on, and no other account is waiting to be confirmed on the connection. A failed read, a
        read with no id, or another id leaves it unsure. Returns the record as it is now."""
        if not pos.get("account_unsure") or pos.get("account_ask"):
            return pos   # one held for your answer is cleared only by you (start_account)
        conn = pos["connection"]
        if ident is None:
            try:
                ident = self.adapter(conn).account_identity()
            except Exception:  # noqa: BLE001 - cannot tell: it stays unsure
                return pos
        if not (isinstance(ident, dict) and ident.get("id")):
            return pos
        data = accounts.load(strict=False)
        c = data["connections"].get(conn) or {}
        ref = (data["accounts"].get(pos.get("account") or "") or {}).get("ref")
        if not ref or c.get("candidate") or c.get("current") != pos.get("account") \
                or accounts.ref_of(data, ident["id"]) != ref:
            return pos
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos):
                return p.get(key)
            p[key].pop("account_unsure", None)
            self._save_positions(p)
            return p[key]

    @staticmethod
    def _unsure_block(connection: str, held: List[Dict]) -> Optional[str]:
        n = [p for p in held if p.get("connection") == connection and p.get("account_unsure")]
        if not n:
            return None
        return (f"the account of the {n[0].get('side')} {n[0].get('symbol')} on {connection} is not confirmed "
                f"yet; nothing new opens there until the venue's next good read")

    def _of_old_account(self, pos: Dict) -> bool:
        """Whether ``pos`` belongs to an account its connection no longer trades (ended or
        replaced). Such a position can no longer be read or closed through the connection."""
        if pos.get("account_unsure"):
            return False
        try:
            data = accounts.load(strict=True)
        except accounts.Unreadable:
            return False
        conn = pos.get("connection")
        cur = accounts.current(conn, data)
        k = accounts.account_of(pos, data)
        if not cur or not k or k == cur:
            return False
        acct = data["accounts"].get(k) or {}
        return acct.get("connection") == conn and acct.get("state") in ("ended", "unknown")

    def _settle_old_account(self, key: str, pos: Dict) -> Optional[Dict]:
        """Take a position of an ended account off the books, once, with its P&L unknown. No
        order is sent: through this connection it would reach the new account."""
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos):
                return None
            p.pop(key)
            self._save_positions(p)
            self._live.pop(key, None)
            self._missing.pop(key, None)
        k = accounts.account_of(pos)
        label = ((accounts.load(strict=False)["accounts"].get(k or "")) or {}).get("label") or "The account"
        ev = _journal("closed", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
                      side=pos["side"], qty=pos["qty"], entry=pos["entry"], exit=None, pnl=None, fee=0.0,
                      timeframe=pos.get("timeframe"), estimated=True, close_reason="system",
                      reason_estimated=True, account=k, account_ended=True,
                      reason=f"{label} ended: the venue closed it, or it can no longer be reached on "
                             f"this connection. Its result is not known here: check it on the venue.")
        self.publish("trade", ev)
        return ev

    #: How close the venue's position must be to our record to be called ours after an account
    #: changed: the same market and side, a size no bigger than ours (a partial close only makes
    #: it smaller) within this rounding, and an entry within this fraction of ours.
    ACCOUNT_SIZE_TOL = 0.01
    ACCOUNT_ENTRY_TOL = 0.002

    def _venue_match(self, pos: Dict, live: Optional[Dict]) -> str:
        """Whether the venue's ``live`` position is ``pos``: "yes", "no" (nothing there, or a
        different trade in that market, such as the user's own), or "ask" (it cannot be told:
        our record's entry is only an estimate, or the venue gave no size or entry)."""
        if not live or live.get("side") != pos.get("side"):
            return "no"
        if pos.get("provisional"):
            return "ask"
        q, e, pq, pe = live.get("qty"), live.get("entry"), pos.get("qty"), pos.get("entry")
        if not all(_finite(x) and x > 0 for x in (q, e, pq, pe)):
            return "ask"
        size_ok = q <= float(pq) * (1 + self.ACCOUNT_SIZE_TOL) + 1e-12
        entry_ok = abs(float(e) - float(pe)) <= float(pe) * self.ACCOUNT_ENTRY_TOL
        return "yes" if size_ok and entry_ok else "no"

    def _say_other_trade(self, pos: Dict, live: Dict) -> None:
        self.publish("trade", _journal(
            "account_other_trade_left", connection=pos["connection"], strategy=pos["strategy"],
            symbol=pos["symbol"], side=live.get("side"), account=accounts.current(pos["connection"]),
            message=f"A different {live.get('side')} {pos['symbol']} trade is on the account the connection trades "
                    f"now (not the size and entry of ours). It was left alone: nothing here will close it."))

    def _hold_for_you(self, key: str, pos: Dict) -> None:
        """A position that cannot be told apart from what the venue shows: kept, never closed,
        settled or cleared by this app on its own, until you say whether it is yours."""
        with self.lock:
            p = self.positions()
            if not self._same_position(p.get(key), pos) or p[key].get("account_ask"):
                return
            p[key]["account_ask"] = True
            p[key]["account_unsure"] = True
            self._save_positions(p)
        self.publish("trade", _journal(
            "account_position_check", connection=pos["connection"], strategy=pos["strategy"], symbol=pos["symbol"],
            side=pos["side"],
            message=f"A {pos['side']} {pos['symbol']} shows on the venue, but whether it is the one this app opened "
                    f"cannot be told (its fill was never read). It is kept and not touched, and Stop all trading does "
                    f"not close it: say on the dashboard, when you start on the account, whether it is this app's, or "
                    f"close it on the venue."))

    def _sort_positions_after_change(self, connection: str, new_key: Optional[str]):
        """After a confirmed change on ``connection``: each position of the old account, and
        each whose account was never confirmed, is looked for on the venue with one fresh read.
        The same trade there (``_venue_match``: market, side, size and entry): it is on the new
        account, so it is kept, moved to it and marked unsure until a good read clears it.
        Nothing there, or a different trade (the user's own): ours went with the old account
        and is taken off the books, result unknown, and the other trade is left alone. Cannot
        be told: held for the user. A read that fails decides nothing.
        Returns (taken off, kept, every one decided)."""
        settled = kept = 0
        done = True
        todo = [(k, p) for k, p in self.positions().items() if p.get("connection") == connection
                and (p.get("account_unsure") or self._of_old_account(p))]
        if not todo:
            return 0, 0, True
        try:
            ad = self.adapter(connection)
            ad.forget_cached_reads()
        except Exception:  # noqa: BLE001
            return 0, 0, False
        for key, pos in todo:
            if pos.get("account_ask"):
                kept += 1
                continue
            try:
                live = ad.position(pos["symbol"])
            except Exception:  # noqa: BLE001 - an error is not "not there"
                done = False
                continue
            old = self._of_old_account({**pos, "account_unsure": False})
            match = self._venue_match(pos, live)
            if match == "yes":
                with self.lock:
                    p = self.positions()
                    if self._same_position(p.get(key), pos):
                        p[key]["account"] = new_key
                        p[key]["account_unsure"] = True
                        self._save_positions(p)
                        kept += 1
                self.publish("trade", _journal(
                    "account_position_kept", connection=connection, strategy=pos["strategy"], symbol=pos["symbol"],
                    side=pos["side"], account=new_key,
                    message=f"The {pos['side']} {pos['symbol']} still shows on the venue after the account changed, with "
                            f"our size and entry, so it is kept and managed on the new account."))
            elif match == "ask":
                self._hold_for_you(key, pos)
                kept += 1
            elif not old and not live:
                # booked on the account now in force but never confirmed, and the venue does not
                # show it: keep it, covered, until the user decides (start_account) or it shows
                kept += 1
            else:
                if live:
                    self._say_other_trade(pos, live)
                if self._settle_old_account(key, {**pos, "account_unsure": False} if pos.get("account_unsure") else pos):
                    settled += 1
        return settled, kept, done

    def _offer_for(self, connection: str) -> List[Dict]:
        from . import deployments
        return [{"strategy": d["strategy"], "symbol": d["symbol"], "approval": d.get("approval")}
                for d in deployments.load()
                if d.get("mode") == "live" and d.get("venue") == connection and d.get("approval") in ("ask", "auto")]

    def _switch_off_for_account(self, connection: str) -> int:
        """Every strategy trading on ``connection`` is set to off, in one write. Off keeps a held
        position's exit reaching the venue; nothing new opens. Under ``versions.edit_lock``, which
        every writer of deployments.json holds, in any process. Never take ``self.lock`` inside it:
        a close holds ``self.lock`` and then takes it (``check_switch_off``)."""
        from . import deployments, versions
        with versions.edit_lock():
            items = deployments.load()
            off = [d for d in items if d.get("mode") == "live" and d.get("venue") == connection
                   and d.get("approval") in ("ask", "auto")]
            for d in off:
                d["approval"] = "off"
            if off:
                deployments._save(items)
        for d in off:   # on record as any other switch-off: live vs backtest reads when it was off from here
            state.journal("deployment", event_kind="stopped", strategy=d["strategy"], symbol=d["symbol"],
                          venue=connection, account=d.get("account"), source="account_change",
                          reason="the account on this connection ended or changed")
        return len(off)

    def _stop_for_change(self, ch: Dict, counts: Dict) -> None:
        """The first step of an ended or changed account, done once: its waiting approvals are
        cancelled, and its strategies are remembered for the user to choose from and switched off.
        The rounds after it (the venue could not be read for a position) must not do it again: the
        user may have started the new account and chosen its strategies meanwhile."""
        from . import versions
        if "switched_off" in counts:
            return
        counts["approvals"] = self._expire_approvals_on(
            ch["connection"], "the account on this connection ended or changed before you answered")
        with versions.edit_lock():   # offered and switched off in one step: nothing set to trade in between
            now = accounts.change(ch["id"])
            if now is None or now.get("settled") or "switched_off" in (now.get("counts") or {}):
                counts.update((now or {}).get("counts") or {})   # another process did it
                return
            accounts.set_offer(ch["id"], self._offer_for(ch["connection"]))
            counts["switched_off"] = self._switch_off_for_account(ch["connection"])
            accounts.mark(ch["id"], counts=counts)

    def _expire_approvals_on(self, connection: str, reason: str) -> int:
        with self.lock:
            all_ = state.read_json(APPROVALS, {})
            n = 0
            for a in all_.values():
                if a.get("status") == "pending" and a.get("connection") == connection:
                    a["status"], a["decided_at"], a["reason"] = "expired", int(time.time()), reason
                    n += 1
            if n:
                state.write_json(APPROVALS, _private_text(all_))
        return n

    def apply_account_changes(self) -> List[Dict]:
        """Act on every account change not yet acted on, then journal it: exactly once each,
        across a crash (each step can run again without doing it twice) and across processes
        (the record is changed under its file lock). An ended or replaced account: its
        strategies are switched off and remembered for the user to choose from, its waiting
        approvals are cancelled, and (replaced) its positions are taken off the books."""
        out = []
        for ch in accounts.pending():
            conn, kind = ch["connection"], ch["kind"]
            counts = dict(ch.get("counts") or {})
            if kind == "started":   # you started an account and the app stopped before it was finished
                self._finish_start(ch)
                continue
            if not ch.get("settled"):
                if kind in ("ended", "changed"):
                    self._stop_for_change(ch, counts)
                done = True
                if kind == "changed":
                    settled, kept, done = self._sort_positions_after_change(conn, ch.get("to"))
                    counts["positions"] = counts.get("positions", 0) + settled
                    counts["kept"] = counts.get("kept", 0) + kept
                if not done:   # a venue read failed: nothing is guessed, the next round tries again
                    accounts.mark(ch["id"], counts=counts)
                    continue
                accounts.mark(ch["id"], settled=True, counts=counts)
            if not ch.get("journalled"):
                rows, _ = _journal_rows()
                if not any(r.get("change") == ch["id"] for r in rows[-2000:]):
                    ev = self._account_event(ch, counts)
                    if ev:
                        self.publish("trade", ev)
                        out.append(ev)
                accounts.mark(ch["id"], journalled=True)
        return out

    def _account_event(self, ch: Dict, counts: Dict) -> Optional[Dict]:
        data = accounts.load(strict=False)
        A = data["accounts"]
        conn, kind = ch["connection"], ch["kind"]
        frm, to = A.get(ch.get("from") or "") or {}, A.get(ch.get("to") or "") or {}
        n_off, n_pos, n_ap = counts.get("switched_off", 0), counts.get("positions", 0), counts.get("approvals", 0)
        def strategies(n):
            return f"{n} strateg{'y' if n == 1 else 'ies'} trading on it {'was' if n == 1 else 'were'} switched off"
        extra = []
        if n_off:
            extra.append(strategies(n_off))
        if n_ap:
            extra.append(f"{n_ap} waiting approval{'s were' if n_ap != 1 else ' was'} cancelled")
        if n_pos:
            extra.append(f"{n_pos} position{'s' if n_pos != 1 else ''} of {frm.get('label')} {'were' if n_pos != 1 else 'was'} "
                         f"taken off the books with the result unknown: check {'them' if n_pos != 1 else 'it'} on the venue")
        more = ("; ".join(extra) + ". ") if extra else ""
        more = more[:1].upper() + more[1:]
        if kind == "seen":
            earlier = next((a for a in A.values() if a.get("connection") == conn and a.get("legacy")), None)
            msg = f"{to.get('label')} is the account on {conn}." + (
                " Records from before are shown as Earlier account, because they cannot be split safely."
                if earlier else "")
            return _journal("account_seen", connection=conn, account=ch.get("to"), change=ch["id"], message=msg)
        if kind == "ended":
            why = f": {frm['reason']}" if frm.get("reason") else ""
            return _journal("account_ended", connection=conn, account=ch.get("from"), change=ch["id"],
                            counts=counts, result=frm.get("result"),
                            message=f"{frm.get('label')} on {conn} ended{why}. {more}Nothing new opens on {conn}; "
                                    f"closing and stops still work.")
        if kind == "changed":
            why = f" ({frm['reason']})" if frm.get("reason") else ""
            return _journal("account_changed", connection=conn, account=ch.get("to"), from_account=ch.get("from"),
                            change=ch["id"], counts=counts,
                            message=f"{frm.get('label') or 'The account'} on {conn} ended{why} and {to.get('label')} "
                                    f"started. {more}Nothing trades on {to.get('label')} until you choose its loss "
                                    f"floor and its strategies in the dashboard.")
        if kind == "balance":
            return _journal("account_balance_rose", connection=conn, account=ch.get("to"), change=ch["id"],
                            before=ch.get("before"), after=ch.get("after"),
                            message=f"The balance of {to.get('label')} on {conn} rose by ${ch.get('rise', 0):,.2f} "
                                    f"with nothing open and no trade booked: money moved in or the account was "
                                    f"reset. That is not profit. Nothing new opens until you choose in the "
                                    f"dashboard how the loss is counted.")
        return None

    def observe_account(self, connection: str, ad, equity=None) -> None:
        """After a good account read (``live_accounts``): which account the venue shows now.
        An error in that read is never taken as a new account."""
        try:
            ident = ad.account_identity()
        except Exception:  # noqa: BLE001 - an error says nothing about which account it is
            return
        quiet = False
        if isinstance(ident, dict):   # only where the venue can tell accounts apart
            quiet = self._quiet_since(connection, (
                (accounts.load(strict=False)["connections"].get(connection)) or {}).get("last_read_at"))
        accounts.observe(connection, ident, equity if _finite(equity) else None, quiet=quiet,
                         conn=self.connections().get(connection))
        self.apply_account_changes()
        self._take_over_goal(connection)
        for key, pos in list(self.positions().items()):
            if pos.get("connection") == connection and pos.get("account_unsure"):
                self._confirm_account(key, pos, ident if isinstance(ident, dict) else None)

    def _quiet_since(self, connection: str, since) -> bool:
        """Whether nothing of ours is open on ``connection`` and no trade was booked on it since
        ``since``, so a rise in its balance cannot be a trade."""
        if not since or any(p.get("connection") == connection for p in self.positions().values()):
            return False
        rows, torn = _journal_rows()
        return not torn and not any(
            r.get("connection") == connection and r["at"] >= since - 1 and r["event"] in
            ("opened", "closed", "open_unknown", "open_confirmed", "open_unprotected", "failed")
            for r in rows)

    def _finish_start(self, ch: Dict) -> None:
        """What follows a start that is on record (``accounts.start``): the balance the loss is
        counted from, today's loss, and each position as it was decided then. Run again after a
        crash it does nothing twice, and nothing new opens on the connection until it is done
        (``accounts.entry_block``). A position closed or replaced meanwhile is left alone."""
        from . import versions
        conn = ch["connection"]
        with versions.edit_lock():
            if (accounts.change(ch["id"]) or {"settled": True}).get("settled"):
                return   # finished by another thread or process, and the user's choices may be on by now
            if ch.get("hold") == "changed":
                # the window showed every strategy as Off until chosen: one set to trade on this
                # connection since the change (an agent, another page) does not start with it
                self._switch_off_for_account(conn)
        with self.lock:   # one step with the floor check's own compare and write
            all_ = self.connections()
            c = all_.get(conn)
            measured = c is not None and int(c.get("baseline_at") or 0) <= int(ch["at"])
            if measured:   # else it was removed, or you re-measured it since: that stands
                c["baseline_equity"] = float(ch["equity"])
                c["baseline_at"] = int(ch["at"])
                if ch.get("currency"):   # later reads of it in this currency only
                    c["baseline_currency"] = str(ch["currency"])
                elif "currency" in ch:
                    c.pop("baseline_currency", None)
                state.write_json(CONNECTIONS, all_)
                self._adapters.pop(conn, None)   # the next read uses the connection as saved now
            # a floor reached on the account before this one no longer applies. One reached on this
            # one stays: only a re-measure or a raised floor clears it.
            latch = self.floor_latches().get(conn)
            if latch and ch.get("hold") != "balance" and (
                    latch["account"] != ch["to"] if latch.get("account") else int(latch.get("at") or 0) <= int(ch["at"])):
                self.release_floor(conn, "you started a new account on it in the dashboard", only_if=latch)
        if measured:
            self._reset_day(conn, ch["equity"])
        for was in ch.get("positions") or []:
            key = was["key"]
            with self.lock:
                p = self.positions()
                pos = p.get(key)
                if not self._same_position(pos, was):
                    continue
                if was["ours"]:
                    pos["account"] = ch["to"]
                    pos.pop("account_unsure", None)
                    pos.pop("account_ask", None)
                    self._save_positions(p)
                    continue
            if self._settle_old_account(key, {**pos, "account_unsure": False, "account_ask": False}) and was.get("live"):
                self._say_other_trade(pos, was["live"])
        accounts.mark(ch["id"], settled=True)

    def start_account(self, connection: str, floor_usd, choices: Optional[List[Dict]] = None,
                      source: str = "dashboard", positions: Optional[Dict[str, str]] = None,
                      account: Optional[str] = None) -> Dict:
        """The user's choice, in the dashboard only: trade on the new account on ``connection``.
        ``account`` is the key of the account the user was shown; refused when it is not given or
        no longer the one there. The venue is read again first and must still show that account. Its balance becomes
        the start the loss is counted from, ``floor_usd`` its own loss floor (required for a new
        account), today's loss starts from it, and only the strategies the user ticked are set
        to the mode they chose. The kill switch is left as it is.

        Order matters: every reason to refuse is looked at first, then the start is put on record
        (which can still refuse), and only then is a position changed (``_finish_start``)."""
        from . import deployments, newsgate
        conns = self.connections()
        if connection not in conns:
            raise TradeError(f"no connection called {connection!r}")
        floor = None if floor_usd in (None, "") else float(floor_usd)
        accounts.check_start(connection, floor, account)
        ad, res = self._measure_now(connection)
        equity, currency = res.get("balance"), res.get("currency")
        ident = ad.account_identity()
        data = accounts.load(strict=True)
        cur = data["accounts"].get(accounts.current(connection, data) or "") or {}
        said = isinstance(ident, dict) and ident.get("id")
        if not said and accounts.aware(conns[connection]):
            raise TradeError("the venue did not say which account this is, so nothing was changed. Try again "
                             "in a minute")
        if said and cur.get("ref") and accounts.ref_of(data, ident["id"]) != cur["ref"]:
            raise TradeError(f"the venue now shows another account on {connection} than {cur.get('label')}; "
                             f"nothing was changed. Wait for the next read and try again")
        # a position whose account was never confirmed: one fresh read decides, with you. The same
        # trade on the venue (market, side, size, entry): this account's. Nothing there, or a
        # different trade (yours): ours went with the old one, and yours is left alone. One that
        # cannot be told apart waits for your answer (``positions``: key -> "mine" | "not_mine").
        # A read that fails, or a question not answered, starts nothing.
        answers = positions or {}
        plan = []
        for key, pos in self.positions().items():
            if pos.get("connection") != connection or not pos.get("account_unsure"):
                continue
            try:
                live = ad.position(pos["symbol"])
            except Exception as e:  # noqa: BLE001
                raise TradeError(f"the venue could not be read for {pos['symbol']} ({e}); nothing was changed. "
                                 f"Try again in a minute") from e
            match = self._venue_match(pos, live)
            if pos.get("account_ask") or match == "ask":
                said = answers.get(key)
                if said not in ("mine", "not_mine"):
                    self._hold_for_you(key, pos)
                    raise TradeError(f"say whether the {pos['side']} {pos['symbol']} on the venue is the one this app "
                                     f"opened, then start again; nothing was changed")
                match = "yes" if said == "mine" else "no"
            plan.append({"key": key, "order_id": pos.get("order_id"), "opened_at": pos.get("opened_at"),
                         "ours": match == "yes", "live": {"side": live.get("side")} if live else None})
        res = accounts.start(connection, floor, equity, account, positions=plan, currency=currency)
        self._finish_start(res.pop("change"))
        offer = {(o["strategy"], str(o["symbol"]).upper()) for o in ((res.get("hold_was") or {}).get("offer") or [])}
        started, refused = [], []
        for c in choices or []:
            mode = c.get("approval")
            pair = (c.get("strategy"), str(c.get("symbol") or "").upper())
            if mode not in ("ask", "auto") or pair not in offer:
                continue
            try:
                deployments.go_live(pair[0], pair[1], connection, approval=mode, tags={"source": source})
                started.append({"strategy": pair[0], "symbol": pair[1], "approval": mode})
            except (ValueError, newsgate.Hold) as e:
                refused.append({"strategy": pair[0], "symbol": pair[1], "error": str(e)})
        kind = (res.get("hold_was") or {}).get("kind")
        said = (f"You started {res['label']} on {connection}: the loss is counted from ${equity:,.2f}"
                + (f", its own loss floor is ${res['floor_usd']:,.2f}" if res.get("floor_usd") else "")
                + (f", and {len(started)} strateg{'y' if len(started) == 1 else 'ies'} trade on it." if started
                   else ". No strategy trades on it yet."))
        if kind == "balance":
            said = (f"You chose to count the loss of {res['label']} on {connection} from its new balance, "
                    f"${equity:,.2f}.")
        if self.kill_on():
            said += " The kill switch is on, so nothing trades until you turn it off."
        self.publish("trade", _journal("account_started", connection=connection, account=res["account"],
                                       equity=float(equity), floor=res.get("floor_usd"), started=started,
                                       refused=refused, source=source, kind=kind, message=said))
        return {**res, "started": started, "refused": refused, "says": said}

    def reopen_account(self, connection: str, account: Optional[str] = None, source: str = "dashboard") -> Dict:
        """The user says the account marked ended (``account``, the key of the one they were shown)
        has not ended, in the dashboard only. The venue is read again and must name the same account
        and say it is active, in replies read during this call (``account_identity_now``, ``as_of``).
        No state, a word nobody knows, a kept reply: the end stands. It takes back the mark
        and nothing else: the loss is counted from the same start, floors, limits and the kill
        switch stay as they are, and every strategy on the connection stays off until the user
        turns it on."""
        from . import versions
        if connection not in self.connections():
            raise TradeError(f"no connection called {connection!r}")
        cur = accounts.check_reopen(connection, account)
        self.apply_account_changes()   # what the end switches off and says comes before what undoes it
        asked = time.time()
        try:
            ad = self.adapter(connection)
            ident, equity = ad.account_identity_now(), ad.balance("")
        except Exception as e:  # noqa: BLE001
            raise TradeError(f"the venue did not say (it could not be read: {e}), so nothing was changed. Try "
                             f"again in a minute") from e
        if not (isinstance(ident, dict) and ident.get("id")):
            raise TradeError("the venue did not say which account this is, so nothing was changed. Try again "
                             "in a minute")
        if cur.get("ref") and accounts.ref_of(accounts.load(strict=True), ident["id"]) != cur["ref"]:
            raise TradeError(f"the venue shows another account on {connection} than {cur['label']}, so nothing "
                             f"was changed")
        if ident.get("state") == "ended":
            raise TradeError(f"the venue still shows {cur['label']} as ended, so nothing was changed. If that "
                             f"is wrong, try again in a few minutes")
        if not (ident.get("state") == "active" and _finite(ident.get("as_of")) and ident["as_of"] >= asked):
            raise TradeError(f"the venue did not say that {cur['label']} is active, so nothing was changed. Try "
                             f"again in a minute")
        quiet = self._quiet_since(connection, cur.get("ended_at"))
        with versions.edit_lock():   # nothing is set to trade between the switch-off and the undo
            hold = accounts.load()["connections"].get(connection, {}).get("hold") or {}
            accounts.check_reopen(connection, account)
            off = max(len(hold.get("offer") or []), self._switch_off_for_account(connection))   # set again meanwhile
            res = accounts.reopen(connection, account, equity, quiet=quiet)
        said = (f"You said {res['label']} on {connection} has not ended, and the venue says it is active. "
                f"Its loss is counted from the same start as before.")
        if off:
            said += f" {off} strateg{'y stays' if off == 1 else 'ies stay'} off until you turn {'it' if off == 1 else 'them'} on."
        if self.kill_on():
            said += " The kill switch is on, so nothing trades until you turn it off."
        self.publish("trade", _journal("account_reopened", connection=connection, account=res["account"],
                                       equity=float(equity), source=source, message=said))
        self.apply_account_changes()   # money that came in meanwhile is said and asked about
        return {**res, "says": said}

    def keep_counting_account(self, connection: str, account: Optional[str] = None, source: str = "dashboard") -> Dict:
        """The user said the balance rise on ``account`` (the one they were shown) was not money moved
        in: the loss keeps its old start."""
        res = accounts.keep_counting(connection, account)
        self.publish("trade", _journal("account_kept", connection=connection, source=source,
                                       message=f"You kept counting the loss on {connection} from its old start."))
        return res

    def accounts_view(self, rows: Optional[List[Dict]] = None) -> Dict:
        if not getattr(self, "_gone_kept", False):   # once per process: removed connections' history
            self._gone_kept = True
            try:
                accounts.keep_gone()
            except Exception:  # noqa: BLE001 - a view must never fail over the migration
                pass
        if rows is None:
            rows, _ = _journal_rows()
        return accounts.public(rows)

    def kill(self, on: bool, source: str = "user", model: str = "", link_full: bool = False) -> Dict:
        """Stop (or resume) all trading. Stopping skips every waiting approval and closes every
        position this app opened. Each one is tried on its own: a connection that cannot be
        reached never keeps the others open. Returns the closes that went through in ``closed``
        and the ones that did not in ``failed``; reconcile keeps trying those. Turning it off needs
        ``source`` "dashboard": trading again is the user's step, never the CLI's. Over the remote link
        it needs ``link_full``, as in ``set_stop_entries``."""
        if not on and source != switchoff.USER_SOURCE and not (source == "remote" and link_full):
            raise TradeError("turning trading back on is the user's step: press Resume trading in the dashboard")
        # on is kept in memory when the disk is full (kept.py); off is not: it raises, and stays on
        (state.write_json_or_keep if on else state.write_json)("kill.json", {"on": on, "at": int(time.time())})
        # who flipped it is recorded so the Desk can show "your agent turned the kill switch on"
        # apart from the user doing it themselves; it never changes what the switch does
        _journal("kill_switch", on=on, source=source, **({"model": model} if model else {}))
        closed, failed = [], []
        if on:
            with self.lock:
                try:
                    for a in self.approvals():
                        try:
                            self.decide(a["id"], False)
                        except TradeError:
                            pass  # it expired just now, so it cannot be approved either
                except Exception as e:  # noqa: BLE001 - nothing opens while the switch is on; go on to the closes
                    self.publish("trade", _journal("failed", action="skip_approvals", error=str(e)))
                for key, pos in list(self.positions().items()):
                    try:
                        ev = self._close(key, "kill switch", expect=pos)
                    except Exception as e:  # noqa: BLE001 - one position must never stop the rest
                        ev = _journal("failed", connection=pos.get("connection"), symbol=pos.get("symbol"),
                                      action="close", reason="kill switch", error=str(e))
                        self.publish("trade", ev)
                    if ev.get("event") == "closed":
                        closed.append(ev)
                    elif ev.get("event") == "failed":
                        failed.append(ev)
        self.publish("trade", {"event": "kill_switch", "on": on, "closed": len(closed), "failed": len(failed)})
        return {"kill_switch": on, "closed": closed, "failed": failed}

    def _measure_now(self, connection: str) -> Tuple[adapters.BaseAdapter, Dict]:
        """The account's value read again now, for a new start to count the loss from. The same read
        that measured it at connect time (``check``), so the amount and the currency it is in are
        measured together, and never in the currency of the start before. Returns (adapter, reply)."""
        ad = self.adapter(connection)
        ad.forget_cached_reads()
        try:
            return ad, ad.check()
        except adapters.AdapterError as e:
            raise TradeError(f"could not read the account to measure it: {e}") from e

    def rebaseline(self, connection: str, source: Optional[str] = None) -> Dict:
        """Measure the total-loss floor from the account's equity NOW. Needed after a deposit
        or a withdrawal, which would otherwise read as profit or loss."""
        conns = self.connections()
        if connection not in conns:
            raise TradeError(f"no connection called {connection!r}")
        _, res = self._measure_now(connection)
        equity = res.get("balance")
        if not (_finite(equity) and equity > 0):
            raise TradeError(f"the account read back {equity!r}, not an amount above zero: nothing was changed")
        conns[connection]["baseline_equity"] = float(equity)
        conns[connection]["baseline_at"] = int(time.time())
        if res.get("currency"):
            conns[connection]["baseline_currency"] = str(res["currency"])
        else:
            conns[connection].pop("baseline_currency", None)
        state.write_json(CONNECTIONS, conns)
        self._adapters.pop(connection, None)   # the next read uses the connection as saved now
        _journal("floor_rebaselined", connection=connection, equity=conns[connection]["baseline_equity"],
                 **({"source": source} if source else {}))
        self._reset_day(connection, conns[connection]["baseline_equity"])   # money moved in or out is not today's profit or loss
        self.release_floor(connection, "the account was re-measured in the dashboard")
        return {"ok": True, "connection": connection, "baseline_equity": conns[connection]["baseline_equity"]}

    @staticmethod
    def floor_baseline(conn: Dict) -> Optional[float]:
        """The starting balance the loss floor is measured from, or None when there is none to
        measure from. The one place that decides it. Zero or less is none: an account connected
        while it was empty and funded later could never lose the floor's amount from 0, so the
        floor would silently do nothing."""
        base = conn.get("baseline_equity")
        return float(base) if _finite(base) and base > 0 else None

    @classmethod
    def needs_remeasure(cls, conn: Dict) -> bool:
        """Whether the loss floor cannot be measured on this connection until the user
        re-measures it in the dashboard: no starting balance above zero was recorded, or its
        adapter needs the baseline's currency and none was recorded (a connection saved before
        it was). Read from the saved connection only; no call to the venue."""
        if cls.floor_baseline(conn) is None:
            return True
        return adapters.needs_baseline_currency(conn) and not conn.get("baseline_currency")

    def floors(self) -> Dict:
        """Per connection: what it has lost since it was added, your floor, and the venue's,
        plus what its open stops could lose and the room left (``risk.loss_room``): the same
        numbers the entry check uses, so an agent can see why an entry would be refused."""
        out = {}
        lim = self.cfg["limits"]
        try:
            over = risk.validate_limit("stop_overshoot_pct", lim.get("stop_overshoot_pct", risk.STOP_OVERSHOOT_PCT))
        except ValueError:
            over = None  # the entry check refuses and says why; here the allowance is unknown
        held = self.positions()
        for name in self.connections():
            st = self.account_state(name)
            ctx = {**st, **self._room_risk(name, held)}
            own = risk.with_account_floor(lim, accounts.floor_for(name))   # tighter only
            out[name] = {**st, "max_total_loss_usd": own.get("max_total_loss_usd"),
                         "account": accounts.key_for(name), "account_block": accounts.entry_block(name),
                         "floor_reached": self.floor_latches().get(name),
                         **risk.loss_room(ctx, own, over)}
        return out

    def _pauses_snapshot(self) -> Dict:
        """The entry pauses running right now, through ``pauses.snapshot`` (the same functions the
        check uses, and the same the CLI's ``limits --set`` uses), so the screen, the CLI and the
        gate cannot disagree."""
        rows, torn = _journal_rows()
        return pauses.snapshot(list(self.connections()), rows, torn, self.cfg["limits"], time.time())

    def summary(self) -> Dict:
        self._refresh_config()  # the snapshot shows the limits on disk now, not those loaded at startup
        return {"kill_switch": self.kill_on(), "stop_entries": self.stop_entries_state(),
                "not_saved": kept.status(),
                "keys_stored_in": secrets.backend(),
                "pauses": self._pauses_snapshot(),
                "connections": [{"name": n, **{k: v for k, v in c.items()},
                                 "remeasure": self.needs_remeasure(c)} for n, c in self.connections().items()],
                "positions": accounts.attribute(list(self.positions().values())), "approvals": self.approvals(),
                "checks": self.checks(), "today": self.today(),
                "floor_latched": self.floor_latches(),
                "journal": accounts.attribute(journal(200)), "entry_tries": entry_retry.status(),
                "accounts": self.accounts_view(),
                "limits": dict(self.cfg["limits"]), "limits_are_default": state.limits_are_default(),
                # what the open-risk and same-side limits measure, so a status read shows the room left
                "exposure": risk.exposure(self.positions().values()),
                "switch_off": switchoff.overview(),
                "execution": {k: self.cfg["execution"].get(k) for k in
                              ("max_slippage_pct", "max_adverse_drift", "max_favourable_drift", "nofill_retries",
                               "entry_retry_cutoff", "liquidation_buffer_pct")}}
