"""The "What if" view: how the signals that were NOT traded would have ended.

The owner gets many entry signals that the account rules refuse (most often "N positions
are already open", also "open trades could lose X at their stops", a size under the venue
minimum, or a market already held). This module answers one question, honestly: what would
those refused signals have made or lost, and which rule stopped each one. Losers are shown as
plainly as winners, so the answer to "do my limits protect me or cost me" is never flattered.

Nothing here opens, closes, sizes or changes a trade, and nothing here calls a venue in the
hot path. It is a pure read over two files the engine already writes:

* ``signals.jsonl`` -- every entry signal, with ``strategy, symbol, timeframe, bar_ts, price,
  action, stop, target, reason, logged_at``.
* ``trades.jsonl`` -- the journal. The events that matter here are ``rejected`` (with
  ``reasons[]``), ``failed`` (``error``), ``skipped`` (``reason``) and ``opened`` (the signal
  that was taken after all). Each carries ``signal`` -- the id ``strategy:SYMBOL:bar_ts:action``
  -- and, for the trade events, the ``connection`` it was meant for.

What counts as "not traded" (decided here, not guessed):

* Only entry signals of a LIVE strategy. A strategy that was only on paper or only watched
  never reaches the trader, so it never writes a ``rejected``/``failed``/``skipped`` event;
  basing the set on those events keeps paper-only and watch-only strategies out for free.
* An exit signal never counts (its id ends ``:exit``); only ``:enter_long`` / ``:enter_short``.
* A signal that was refused and then OPENED on a retry of the same id (same connection) was
  traded, so it does not count. Retries and duplicates of one id on one connection collapse to
  one. The unit is ``(signal id, connection)``: one signal sent to two accounts is two.
* State strategies refuse the same entry on every bar while a condition lasts. Those repeats
  must not count as many trades: once one what-if trade from a strategy and market is "open"
  (its simulated life), later not-traded entries of the same strategy, market and connection
  are ignored until it ends.

How an outcome is judged (the same rules the backtest uses, see ``backtest.py`` and
``exits.py``): entry at the open of the next bar after the signal; costs from the venue the
signal was meant for (``costs.py``); the stop is assumed to fill first when stop and target
fall in the same bar; a gap through the stop fills at the open; the strategy's own exit
signals and trailing/time-limit exits apply when the strategy is still present. If the
strategy was removed since, the stop and target alone are used and the row is marked. When
prices are missing the outcome is "unclear": left out of the totals and counted visibly,
never scored as a zero.

The result is in R (the result divided by what the trade risked), which does not depend on
account size and is the main number. Dollars are R times what real trades usually risked on the
account the signal was refused on: the middle (median) planned risk of that account's real trades.
The per-trade limit is never used for this, because it is the most a trade may risk, not what
trades do risk, and neither is another account's size. An account is a connection and the account
on it (``accounts.py``): an ended account and the new one on the same keys are two, each with its
own trades, size and loss floor. Signals of an account with no real trade
to size them by have no dollars, only R, and its loss floor is said to be unjudged.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import exits as exits_mod
from . import logchain, sessions, state

# Fewest finished (won or lost) signals a rule row needs before its verdict is trusted.
MIN_FINISHED = 20
# ...and over at least this many distinct days, so one busy day is never a verdict.
MIN_DAYS = 5

ENTRY_ACTIONS = {"enter_long": "long", "enter_short": "short"}

# One readable label per rule group, and the order rows are shown in. The groups the owner
# meets most often come first. A group only ever shows when it has signals, so this list is a
# superset: unused rows never appear.
RULE_LABELS: List[Tuple[str, str]] = [
    ("max_open_positions", "Too many open positions"),
    ("max_same_side", "Too many on one side"),
    ("room_to_floor", "Not enough room to the loss floor"),
    ("below_min_size", "Under the minimum size"),
    ("already_in_market", "Already in this market"),
    ("news_check", "News check"),
    ("book_check", "The order book could not fill it well"),
    ("event_pause", "Held around a scheduled event"),
    ("ai_filter", "AI filter"),
    ("not_approved", "You skipped or did not approve"),
    ("order_failed", "Orders that failed"),
    ("trading_off", "Trading was off"),
    ("paused", "Paused after a loss or a run of stops"),
    ("over_max_notional", "Over the position-size limit"),
    ("over_max_risk_per_trade", "Over the per-trade risk limit"),
    ("max_daily_loss", "Past the daily loss limit"),
    ("max_orders_per_hour", "Too many orders this hour"),
    ("symbol_not_allowed", "Market not on your allowed list"),
    ("no_short", "This strategy does not go short"),
    ("no_stop", "The signal had no stop"),
    ("stop_wrong_side", "The stop was on the wrong side"),
    ("late_signal", "Missed while the app was off"),
    ("delayed_signal", "Checked too long after its candle closed"),
    ("other", "Other rule"),
]
_RULE_LABEL = dict(RULE_LABELS)

# Reason text -> group, first match wins. The phrasings come from risk.py, trader.py and
# pauses.py; matching on a substring keeps a new or venue-specific wording grouping itself
# sensibly without a hardcoded exact string.
_REASON_GROUPS: Tuple[Tuple[str, str], ...] = (
    ("around a scheduled event", "event_pause"),   # events.PHRASE: first, before the looser words
    ("late signal setting", "late_signal"),
    ("so it may be old", "delayed_signal"),
    ("kill switch", "trading_off"),
    ("trading is off", "trading_off"),
    ("trading was off", "trading_off"),
    ("switched off or removed", "trading_off"),
    ("already has a position", "already_in_market"),
    ("already a ", "already_in_market"),
    ("order book check", "book_check"),            # book_check.PHRASE: before "minimum" and "notional"
    ("minimum", "below_min_size"),
    ("below the exchange", "below_min_size"),
    ("your max on one side", "max_same_side"),   # before the plain one: it says "already open" too
    ("positions are already open", "max_open_positions"),
    ("could lose", "room_to_floor"),
    ("reached your limit of", "room_to_floor"),
    ("down $", "room_to_floor"),
    ("closes this account after", "room_to_floor"),
    ("no total loss limit", "room_to_floor"),
    ("news", "news_check"),
    ("ai filter", "ai_filter"),
    ("model declined", "ai_filter"),
    ("you skipped", "not_approved"),
    ("did not approve", "not_approved"),
    ("expired", "not_approved"),
    ("skipped", "not_approved"),
    ("paused", "paused"),
    ("stops within", "paused"),
    ("are paused", "paused"),
    ("position size", "over_max_notional"),
    ("notional", "over_max_notional"),
    ("per trade", "over_max_risk_per_trade"),
    ("today's loss", "max_daily_loss"),
    ("daily", "max_daily_loss"),
    ("orders per hour", "max_orders_per_hour"),
    ("allowed symbols", "symbol_not_allowed"),
    ("does not trade short", "no_short"),
    ("no stop", "no_stop"),
    ("wrong side of the price", "stop_wrong_side"),
)


def reason_group(reason: str) -> str:
    low = str(reason or "").lower()
    for needle, group in _REASON_GROUPS:
        if needle in low:
            return group
    return "other"


# ----------------------------------------------------------------- reading records

def _read_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict) and isinstance(row.get("at") or 0, (int, float)):
            out.append(logchain.plain(row))
    return out


def parse_signal_id(sig_id: str) -> Optional[Dict[str, Any]]:
    """Split ``strategy:SYMBOL:bar_ts:action`` into its parts. ``strategy`` may itself hold
    no colon (it is a folder name), so split from the right: action, bar_ts and symbol are the
    last three fields, and whatever is left is the strategy. None when it does not parse or is
    not an entry."""
    if not sig_id or ":" not in sig_id:
        return None
    head, action = sig_id.rsplit(":", 1)
    if action not in ENTRY_ACTIONS:
        return None
    try:
        head2, bar_ts = head.rsplit(":", 1)
        strategy, symbol = head2.rsplit(":", 1)
        return {"strategy": strategy, "symbol": symbol, "bar_ts": int(bar_ts),
                "action": action, "side": ENTRY_ACTIONS[action]}
    except (ValueError, TypeError):
        return None


def _index_signals(signals: List[dict]) -> Dict[Tuple[str, str, int], dict]:
    """signals.jsonl rows keyed by (strategy, symbol, bar_ts), so a signal id joins straight
    to the stop, target, price and timeframe it was logged with. Later rows win."""
    out: Dict[Tuple[str, str, int], dict] = {}
    for s in signals:
        strat, sym, bar = s.get("strategy"), s.get("symbol"), s.get("bar_ts")
        if strat is None or sym is None or bar is None:
            continue
        out[(str(strat), str(sym), int(bar))] = s
    return out


# ----------------------------------------------------------------- the not-traded set

_TERMINAL = {"rejected", "failed", "skipped"}


def not_traded(trade_log: List[dict], signals: List[dict]) -> List[Dict[str, Any]]:
    """The entry signals that were not traded, one per ``(signal id, connection)``.

    An id that was OPENED on its connection (first try or a retry) is dropped: it was traded.
    For the rest, the LAST terminal event on that id and connection gives the reason. Rows
    without a matching ``signals.jsonl`` entry (so no stop/target to judge) are still returned,
    marked so the caller can count them as unclear rather than drop them silently.
    """
    by_sig = _index_signals(signals)
    opened: set = set()
    terminal: Dict[Tuple[str, Optional[str]], dict] = {}
    asked: Dict[Tuple[str, Optional[str]], dict] = {}   # approval_requested, last one wins
    for e in sorted(trade_log, key=lambda e: (e.get("at") or 0)):
        ev = e.get("event")
        sig_id = e.get("signal")
        if not sig_id:
            continue
        parts = parse_signal_id(sig_id)
        if parts is None:   # an exit, or an id that does not parse: never a not-traded entry
            continue
        key = (sig_id, e.get("connection"))
        if ev in ("opened", "open_unknown", "open_unprotected"):
            opened.add(key)
        elif ev in _TERMINAL:
            terminal[key] = e   # last one wins (sorted by time)
        elif ev == "approval_requested":
            asked[key] = e

    # An approval that was requested and then never answered (no later opened, and no
    # rejected/failed/skipped on that id) is a signal that was not traded: the approval
    # expired or was cancelled. Fold it in as a terminal "not approved" event so it is
    # counted and grouped like any other refused signal.
    for key, e in asked.items():
        if key in opened or key in terminal:
            continue
        terminal[key] = {**e, "event": "approval_unanswered"}

    rows: List[Dict[str, Any]] = []
    for (sig_id, conn), e in terminal.items():
        if (sig_id, conn) in opened:
            continue   # refused then opened on a retry of the same id: it was traded
        parts = parse_signal_id(sig_id)
        if parts is None:
            continue
        ev = e.get("event")
        if ev == "failed":
            group = "order_failed"
            reason_text = str(e.get("error") or "the order failed")
        elif ev == "approval_unanswered":
            group = "not_approved"
            reason_text = "an approval was requested but never answered (it expired or was cancelled)"
        else:
            reasons = e.get("reasons") or ([e.get("reason")] if e.get("reason") else [])
            reason_text = "; ".join(str(r) for r in reasons) or "refused"
            # the group of the FIRST reason given: that is the one the engine refused on first
            group = reason_group(reasons[0]) if reasons else "other"
        sig = by_sig.get((parts["strategy"], parts["symbol"], parts["bar_ts"]))
        rows.append({
            "signal_id": sig_id,
            "connection": conn,
            "account": e.get("account"),
            "strategy": parts["strategy"],
            "symbol": parts["symbol"],
            "side": parts["side"],
            "bar_ts": parts["bar_ts"],
            "at": e.get("at"),
            "rule": group,
            "reason_text": reason_text,
            "timeframe": (sig or {}).get("timeframe"),
            "entry_ref": (sig or {}).get("price"),
            "stop": (sig or {}).get("stop"),
            "target": (sig or {}).get("target"),
            "has_signal": sig is not None and (sig or {}).get("stop") is not None,
        })
    rows.sort(key=lambda r: (r.get("at") or 0, r["signal_id"], str(r.get("connection"))))
    return rows


# ----------------------------------------------------------------- one trade's outcome

def _tf_ms(timeframe: Optional[str]) -> Optional[int]:
    if not timeframe:
        return None
    try:
        unit = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}[timeframe[-1]]
        return int(timeframe[:-1]) * unit
    except (KeyError, ValueError):
        return None


def simulate_outcome(side: str, bar_ts: int, candles: List[dict], stop: Optional[float],
                     target: Optional[float], fee_bps: float, slippage_bps: float,
                     rules: Optional[Dict] = None, timeframe: Optional[str] = None,
                     exit_signal: Optional[Callable[[List[dict], str], str]] = None,
                     default_target_r: Optional[float] = None,
                     open_stop: Optional[Dict] = None) -> Dict[str, Any]:
    """How one refused entry would have ended, judged exactly as the backtest judges a trade.

    ``bar_ts`` is the signal bar's open time; the entry fills at the OPEN of the next bar.
    ``candles`` are closed bars for the market, oldest first, each ``{ts, open, high, low,
    close, ...}``. ``stop``/``target`` are the signal's own (``target`` may be None).
    ``rules`` are the extra exits that apply (``exits.effective``). ``exit_signal`` is an
    optional callable ``(window, position) -> action`` for the strategy's own exit rule, used
    only when the strategy is still present; left None, only stop, target and the extra exits
    decide the end (a removed or changed strategy). Pure: no venue, no clock, no files.
    ``open_stop`` (``sessions.open_stop``) is the extra loss of a stop hit at the US open, for a stock
    that trades 24/7: the outcome then carries ``open_stop``, the rule's R and the R it took.

    Returns ``{ended, r, entry, exit, exit_ts, bars_held}``. ``ended`` is one of ``target``,
    ``stop``, ``trailing_stop``, ``stop_gap``, ``exit_rule``, ``time_limit``, ``open`` (still
    running at the last candle) or ``unclear`` (no price to judge, or the open was already past
    the stop or the target, so the backtest takes no trade). ``r`` is None when ``ended`` is ``unclear``.
    """
    unclear = {"ended": "unclear", "r": None, "entry": None, "exit": None,
               "exit_ts": None, "bars_held": 0}
    if stop is None or not candles:
        return unclear
    d = 1 if side == "long" else -1
    # History must reach back to the signal's own bar, or the entry we pick is not the next
    # bar at all but some later one, which would fabricate a result. If the oldest candle we
    # have opens AFTER the signal bar, we have no prices that far back: say so plainly. The
    # caller must keep this retriable (page back for more history), not treat it as final.
    if int(candles[0]["ts"]) > int(bar_ts):
        return {**unclear, "ended": "no_history", "first_bar_ts": int(candles[0]["ts"])}
    # The entry bar is the first bar that opens strictly after the signal bar. A normal market
    # gap (a weekend or a session break) just means that next bar is further away in time; it
    # is still the next bar, which is correct.
    entry_i = next((i for i, c in enumerate(candles) if int(c["ts"]) > int(bar_ts)), None)
    if entry_i is None:
        return {**unclear, "ended": "open"}   # the next bar has not formed yet
    slip = slippage_bps / 10_000
    fee = fee_bps / 10_000
    fill = candles[entry_i]["open"] * (1 + d * slip)
    if (stop - fill) * d >= 0:
        return unclear   # the open already gapped through the stop: the backtest takes no trade
    if target is not None and (target - candles[entry_i]["open"]) * d <= 0:
        return unclear   # the open already reached the target: the backtest takes no trade
    r_dist = abs(fill - stop)
    if target is None and default_target_r:
        target = fill + d * float(default_target_r) * r_dist
    rules = rules or {}
    limit_bars = exits_mod.time_limit_bars(rules, timeframe) if timeframe else None
    trail = exits_mod.trailing(rules)
    cur_stop = stop
    best = fill
    trailed = False
    pending_exit = False
    lookback = 0  # exit_signal gets the full history up to each bar; cheap for one trade

    def _close(price: float, ended: str, ts: int, held: int, worse: float = 0.0) -> Dict[str, Any]:
        price -= d * worse
        exit_fill = price * (1 - d * slip)
        # pnl per unit qty=1, both fees charged on notional, exactly as backtest.close does
        gross = (exit_fill - fill) * d
        cost = fill * fee + exit_fill * fee
        pnl = gross - cost
        return {"ended": ended, "r": pnl / r_dist if r_dist else 0.0,
                "entry": fill, "exit": exit_fill, "exit_ts": int(ts), "bars_held": held,
                **({"open_stop": {"extra_r": open_stop["extra_r"], "market": open_stop["market"],
                                  "r": worse / r_dist if r_dist else 0.0}} if open_stop else {})}

    for j in range(entry_i, len(candles)):
        bar = candles[j]
        held = j - entry_i + 1
        # 1. an exit the strategy itself asked for on the previous close fills at this open
        if pending_exit:
            return _close(bar["open"], "exit_rule", bar["ts"], held)
        # 2. stop and target inside this bar; the stop is assumed to fill first
        if (bar["open"] - cur_stop) * d <= 0:
            return _close(bar["open"], "trailing_stop" if trailed else "stop_gap", bar["ts"], held)
        if target is not None and (bar["open"] - target) * d >= 0:
            return _close(bar["open"], "target", bar["ts"], held)   # gapped past it: fills at the open
        low_or_high = bar["low"] if d == 1 else bar["high"]
        if low_or_high * d <= cur_stop * d:
            return _close(cur_stop, "trailing_stop" if trailed else "stop", bar["ts"], held,
                          sessions.open_stop_worse(open_stop, side, cur_stop, r_dist, bar))
        high_or_low = bar["high"] if d == 1 else bar["low"]
        if target is not None and high_or_low * d >= target * d:
            return _close(target, "target", bar["ts"], held)
        # 3. the time limit, at the close, once the stop and target had their chance
        if limit_bars and held >= limit_bars:
            return _close(bar["close"], "time_limit", bar["ts"], held)
        # 4. move the trailing stop at the close, for the bars after this one
        if trail:
            best = (max if d == 1 else min)(best, bar["close"])
            new = exits_mod.trail_stop(rules, side, fill, r_dist, best, cur_stop)
            if new is not None:
                cur_stop, trailed = new, True
        # 5. the strategy's own exit signal, decided at this close, acted at the next open
        if exit_signal is not None and j < len(candles) - 1:
            window = candles[max(0, j + 1 - 400): j + 1] if lookback == 0 else candles[: j + 1]
            try:
                action = exit_signal(window, side)
            except Exception:   # a broken strategy must never break the read
                action = "hold"
            if action == "flat" or (action in ("long", "short") and action != side):
                pending_exit = True
    # never hit a barrier: still open at the last candle
    last = candles[-1]
    exit_fill = last["close"] * (1 - d * slip)
    gross = (exit_fill - fill) * d
    pnl = gross - (fill * fee + exit_fill * fee)
    return {"ended": "open", "r": pnl / r_dist if r_dist else 0.0, "entry": fill,
            "exit": exit_fill, "exit_ts": int(last["ts"]), "bars_held": len(candles) - entry_i}


# ----------------------------------------------------------------- dedupe state floods

def dedupe_state_floods(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop the repeated refusals a state strategy makes while one condition lasts.

    ``rows`` must each carry an ``outcome`` (from :func:`simulate_outcome`). Windows are
    measured in bar time (``bar_ts`` and the outcome's ``exit_ts``, both candle timestamps in
    ms). Once a what-if trade is "open" for an ``(account, strategy, symbol)``, later
    not-traded entries of the same key whose bar falls at or before that trade's simulated
    exit are dropped. Rows with no usable outcome (unclear) do not open a window and are kept,
    so a market with no prices is still counted as unclear rather than silently merged.
    """
    kept: List[Dict[str, Any]] = []
    open_until: Dict[Tuple[Any, str, str], int] = {}   # by (account, strategy, symbol)
    for r in sorted(rows, key=lambda r: (int(r.get("bar_ts") or 0), r["signal_id"],
                                         str(r.get("connection")))):
        key = (_acct(r), r["strategy"], r["symbol"])
        o = r.get("outcome") or {}
        bar = int(r.get("bar_ts") or 0)
        prev = open_until.get(key)
        if prev is not None and bar <= prev:
            continue   # a what-if trade of this key was still open when this entry fired
        kept.append(r)
        exit_ts = o.get("exit_ts")
        if o.get("ended") not in (None, "unclear") and exit_ts is not None:
            open_until[key] = max(int(exit_ts), bar)
    return kept


# ----------------------------------------------------------------- outcome classes

_FINISHED = {"target", "stop", "trailing_stop", "stop_gap", "exit_rule", "time_limit"}
# How each ending reads in plain words, for the list and the CLI.
ENDED_WORDS = {
    "target": "hit target", "stop": "hit stop", "trailing_stop": "trailing stop",
    "stop_gap": "gapped through stop", "exit_rule": "exit rule", "time_limit": "time limit",
    "open": "still open", "unclear": "unclear",
    "no_history": "no prices that far back",
}


def _to_seconds(ts: Optional[int]) -> Optional[int]:
    if ts is None:
        return None
    ts = int(ts)
    return ts // 1000 if ts > 10_000_000_000 else ts


def _r2(v: Optional[float], nd: int = 2) -> Optional[float]:
    return None if v is None else round(float(v), nd)


def _klass(o: Dict[str, Any]) -> str:
    """One of win, loss, open, unclear for an outcome."""
    ended = o.get("ended")
    if ended in _FINISHED:
        r = o.get("r")
        if r is None:
            return "unclear"
        return "win" if r > 0 else "loss"
    if ended == "open":
        return "open"
    return "unclear"


# ----------------------------------------------------------------- aggregation

def _acct(x) -> Tuple[Optional[str], Optional[str]]:
    """Whose a row or a real trade is: ``(connection, account on it)``, each None when not known."""
    get = x.get if isinstance(x, dict) else (lambda k: getattr(x, k, None))
    return get("connection"), get("account")


def _sizes(risk, rows: List[Dict[str, Any]]) -> Dict[Any, float]:
    """The usual dollar risk of a trade per account, only the accounts where it is known. One number
    means that size on every account."""
    known = risk if isinstance(risk, dict) else {_acct(r): risk for r in rows}
    return {c: float(v) for c, v in known.items() if _num(v) and v > 0}


def _in_usd(results: List[Tuple[Any, float]], sizes: Dict[Any, float]) -> Tuple[Optional[float], List[Any]]:
    """The dollars of ``(account, R)`` results, each at its own account's size, and the accounts of the
    ones left out because theirs is not known. None when not one of them has a size."""
    out = [c for c, _ in results if c not in sizes]
    if not sizes or (results and len(out) == len(results)):
        return None, out
    return sum(r * sizes[c] for c, r in results if c in sizes), out


def _namer(known: Optional[Dict[Any, Dict[str, Any]]]) -> Callable[[Any], str]:
    """The name to show for an account: the one in ``known`` (:func:`_accounts_of`), else its connection."""
    return lambda key: ((known or {}).get(key) or {}).get("name") or key[0] or "an unnamed account"


def _names(names) -> str:
    names = sorted(set(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def aggregate(rows: List[Dict[str, Any]], risk_per_trade_usd,
              risk_label: str, real_trips: Optional[List[Any]] = None,
              limits: Optional[Dict] = None, extra_slots: Tuple[int, ...] = (1, 2, 3),
              catching_up: int = 0, real_open: Optional[List[Dict[str, Any]]] = None,
              period: Optional[Dict[str, Any]] = None,
              all_trips: Optional[List[Any]] = None,
              accounts: Optional[Dict[Any, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Turn the deduped not-traded rows (each with an ``outcome``) into the report the page
    and the CLI read. Pure: no files, no venue, no clock beyond what is passed in.
    ``real_trips`` are the real trades in this view. ``all_trips`` (default: the same) and
    ``real_open`` are every real trade and open position, whatever the view is narrowed to: the
    loss floor and the slots are shared with the trades a filter hides. ``risk_per_trade_usd`` is
    what a trade usually risks: a number per account, or one number for all of them. ``accounts``
    gives each account its name and its own loss floor; without it all have the shared floor."""
    sizes, name = _sizes(risk_per_trade_usd, rows), _namer(accounts)

    wins = losses = open_n = unclear = 0
    win_r = loss_r = open_r = 0.0
    for r in rows:
        k = _klass(r.get("outcome") or {})
        rv = (r.get("outcome") or {}).get("r") or 0.0
        if k == "win":
            wins += 1
            win_r += rv
        elif k == "loss":
            losses += 1
            loss_r += rv
        elif k == "open":
            open_n += 1
            open_r += rv
        else:
            unclear += 1
    net_r = win_r + loss_r
    finished = wins + losses

    curve = _curve(rows)
    # "About even" when the net is small next to how far the running result swung: a result
    # that went +8 R and back to +0.3 R is honestly about even, not a win.
    swing = (max(c[1] for c in curve) - min(c[1] for c in curve)) if curve else 0.0
    if finished == 0:
        verdict = "none"
    elif swing > 0 and abs(net_r) < 0.25 * swing:
        verdict = "about even"
    elif net_r > 0:
        verdict = "gain"
    elif net_r < 0:
        verdict = "loss"
    else:
        verdict = "about even"

    net_usd, no_size = _in_usd([(_acct(r), r["outcome"]["r"]) for r in rows
                                if _klass(r.get("outcome") or {}) in ("win", "loss")], sizes)
    open_usd, _ = _in_usd([(_acct(r), r["outcome"].get("r") or 0.0) for r in rows
                           if _klass(r.get("outcome") or {}) == "open"], sizes)
    here = {_acct(r) for r in rows}
    used = {sizes[c] for c in here if c in sizes}
    headline = {
        "signals": len(rows), "wins": wins, "losses": losses, "open": open_n, "unclear": unclear,
        "finished": finished, "net_r": _r2(net_r), "net_usd": _r2(net_usd),
        "open_r": _r2(open_r), "open_usd": _r2(open_usd),
        # finished signals with no dollars, and their accounts: net_usd does not have them in it
        "no_size": {"trades": len(no_size), "accounts": sorted({name(c) for c in no_size})},
        # the one size every dollar here uses; None when there is none, or when accounts differ
        "risk_per_trade_usd": _r2(used.pop()) if len(used) == 1 else None, "risk_label": risk_label, "catching_up": catching_up,
        "verdict": verdict, "swing_r": _r2(swing),
    }

    by_rule = _rule_rows(rows, sizes)
    listing = _listing(rows, sizes)
    real = _real_curve(real_trips or [], rows)
    everything = all_trips if all_trips is not None else (real_trips or [])
    all_at_once = _all_at_once(rows, sizes, limits or {}, real_trips or [], real_open or [], everything, accounts)
    slots = _extra_slots(rows, everything, limits or {}, sizes, extra_slots, real_open or [])

    report = {
        "headline": headline, "by_rule": by_rule, "signals": listing,
        "curve": curve, "real_curve": real, "curve_meta": _curve_meta(rows),
        "all_at_once": all_at_once, "extra_slots": slots,
        "min_finished": MIN_FINISHED, "min_days": MIN_DAYS,
        "period": period or {},
    }
    report["says"] = _says(report)
    return report


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _rule_rows(rows: List[Dict[str, Any]], sizes: Dict[Any, float]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r.get("rule") or "other", []).append(r)
    out = []
    for group, label in RULE_LABELS:
        g = groups.pop(group, None)
        if g:
            out.append(_one_rule(group, label, g, sizes))
    for group, g in groups.items():   # any unmapped group, kept so nothing vanishes
        out.append(_one_rule(group, _RULE_LABEL.get(group, group), g, sizes))
    out.sort(key=lambda r: (-r["count"], r["label"]))
    return out


def _one_rule(group: str, label: str, g: List[Dict[str, Any]],
              sizes: Dict[Any, float]) -> Dict[str, Any]:
    wins = losses = open_n = unclear = 0
    net_r = 0.0
    finished_trades: List[Tuple[float, int, str]] = []   # (r, day, strategy)
    results: List[Tuple[Any, float]] = []                # (account, r)
    for r in g:
        o = r.get("outcome") or {}
        k = _klass(o)
        rv = o.get("r") or 0.0
        if k == "win":
            wins += 1
            net_r += rv
        elif k == "loss":
            losses += 1
            net_r += rv
        elif k == "open":
            open_n += 1
            continue
        else:
            unclear += 1
            continue
        ts = _to_seconds(o.get("exit_ts")) or r.get("at") or 0
        results.append((_acct(r), float(rv)))
        finished_trades.append((float(rv), int(ts) // 86_400, r.get("strategy") or "?"))
    finished = wins + losses

    # Robustness detail: how much of the result leans on one day, one strategy, or a few
    # trades. A verdict is only trusted when it survives having its biggest contributors
    # removed, and when it rests on enough finished trades spread over enough days.
    days = sorted({d for _, d, _ in finished_trades})
    n_days = len(days)
    by_day: Dict[int, float] = {}
    by_strat: Dict[str, float] = {}
    for rv, d, st in finished_trades:
        by_day[d] = by_day.get(d, 0.0) + rv
        by_strat[st] = by_strat.get(st, 0.0) + rv
    best_day_share = _share(max(by_day.values(), key=abs, default=0.0), net_r)
    best_strat_share = _share(max(by_strat.values(), key=abs, default=0.0), net_r)
    direction = 1 if net_r > 0 else (-1 if net_r < 0 else 0)
    top3 = sorted((rv for rv, _, _ in finished_trades), key=lambda v: direction * v, reverse=True)[:3]
    net_wo_top3 = net_r - sum(top3)

    if group == "order_failed":
        # An order that failed is not the rules protecting or costing you: it is a plumbing
        # failure. Never dress it as "helped" or "cost you".
        verdict = "orders failed"
    elif finished < MIN_FINISHED or n_days < MIN_DAYS:
        verdict = "too few to tell"
    elif abs(best_day_share) > 0.5:
        verdict = "mostly one day"
    elif direction != 0 and (direction * net_wo_top3) <= 0:
        verdict = "mostly a few trades"
    elif net_r < 0:
        verdict = "helped"        # these would have lost, so the rule protected you
    elif net_r > 0:
        verdict = "cost you"      # these would have made, so the rule cost you
    else:
        verdict = "about even"

    net_usd, no_size = _in_usd(results, sizes)
    out = {"rule": group, "label": label, "count": len(g), "wins": wins, "losses": losses,
           "open": open_n, "unclear": unclear, "finished": finished,
           "net_r": _r2(net_r), "net_usd": _r2(net_usd), "no_size": len(no_size), "verdict": verdict,
           "days": n_days, "best_day_share": _r2(best_day_share),
           "best_strategy_share": _r2(best_strat_share), "net_without_best3_r": _r2(net_wo_top3)}
    if group in ("other", "order_failed"):
        # List the distinct reasons so a human can give the unnamed ones a proper rule name.
        seen: List[str] = []
        for r in g:
            txt = (r.get("reason_text") or "").strip()
            if txt and txt not in seen:
                seen.append(txt)
            if len(seen) >= 8:
                break
        out["reasons"] = seen
    return out


def _share(part: float, whole: float) -> float:
    """What fraction of ``whole`` the single ``part`` is, signed. 0 when there is no result."""
    return float(part) / float(whole) if whole else 0.0


def _listing(rows: List[Dict[str, Any]], sizes: Dict[Any, float]) -> List[Dict[str, Any]]:
    out = []
    for r in rows:
        o = r.get("outcome") or {}
        rv = o.get("r")
        size = sizes.get(_acct(r))
        out.append({
            "at": r.get("at"), "bar_ts": r.get("bar_ts"), "strategy": r["strategy"],
            "symbol": r["symbol"], "side": r["side"], "connection": r.get("connection"),
            "entry": _r2(r.get("entry_ref"), 8), "stop": _r2(r.get("stop"), 8),
            "target": _r2(r.get("target"), 8), "rule": r.get("rule"),
            "reason": r.get("reason_text"), "ended": o.get("ended") or "unclear",
            "r": _r2(rv), "usd": _r2(rv * size) if (size and rv is not None) else None,
            "estimated": not r.get("strategy_present", True),
            **({"open_stop_r": _r2(o["open_stop"]["r"])} if (o.get("open_stop") or {}).get("r") else {}),
            **({"open_stop_missing": True} if r.get("open_stop_missing") else {}),
        })
    out.sort(key=lambda x: -(x.get("at") or 0))
    return out


def _curve(rows: List[Dict[str, Any]]) -> List[List[float]]:
    """Running total R of the FINISHED what-if trades, in the order they ended."""
    pts = []
    for r in rows:
        o = r.get("outcome") or {}
        if o.get("ended") in _FINISHED and o.get("r") is not None:
            ts = _to_seconds(o.get("exit_ts")) or r.get("at")
            if ts is not None:
                pts.append((int(ts), float(o["r"])))
    pts.sort(key=lambda p: p[0])
    cum, out = 0.0, []
    for ts, rv in pts:
        cum += rv
        out.append([ts, round(cum, 4)])
    return out


def _curve_meta(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The signal behind each what-if curve step, aligned to ``_curve`` (same finished rows, same
    sort): strategy, market and that trade's own R, so the chart hover can name the step."""
    pts = []
    for r in rows:
        o = r.get("outcome") or {}
        if o.get("ended") in _FINISHED and o.get("r") is not None:
            ts = _to_seconds(o.get("exit_ts")) or r.get("at")
            if ts is not None:
                pts.append((int(ts), r, o))
    pts.sort(key=lambda p: p[0])
    out = []
    for _ts, r, o in pts:
        out.append({"strategy": r.get("strategy"), "symbol": r.get("symbol"),
                    "r": round(float(o["r"]), 4), "ended": o.get("ended")})
    return out


def _real_curve(trips: List[Any], rows: List[Dict[str, Any]]) -> List[List[float]]:
    """The real account's running result in R over the same period, when each trade's planned
    risk is known. ``trips`` are review.Trip objects (closed real trades)."""
    if not rows:
        lo = hi = None
    else:
        ends = [_to_seconds((r.get("outcome") or {}).get("exit_ts")) or r.get("at") for r in rows]
        ends = [e for e in ends if e is not None]
        lo, hi = (min(ends), max(ends)) if ends else (None, None)
    pts = []
    for t in trips:
        pr = getattr(t, "planned_risk", None)
        pnl = getattr(t, "pnl", None)
        closed = getattr(t, "closed_at", None)
        if pr and pnl is not None and closed is not None and pr > 0:
            if lo is not None and (closed < lo or closed > hi):
                continue
            pts.append((int(closed), float(pnl) / float(pr)))
    pts.sort(key=lambda p: p[0])
    cum, out = 0.0, []
    for ts, rv in pts:
        cum += rv
        out.append([ts, round(cum, 4)])
    return out


# ----------------------------------------------------------------- honesty: all at once

#: Endings that fill somewhere inside the exit bar, so the trade may have been open until it closed.
_INSIDE_BAR = {"target", "stop", "trailing_stop", "time_limit"}
_NEVER = 1 << 62   # "still open": it ends after everything else


def _intervals(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """``{entry, exit, r, open, account}`` in seconds for every what-if trade that could be
    judged. It enters when the signal's bar closes. A finished one is held to the end of its exit
    bar (the moment inside the bar is not known); one still open never ends and has no result."""
    out = []
    for r in rows:
        o = r.get("outcome") or {}
        running = o.get("ended") == "open"
        if not running and (o.get("ended") not in _FINISHED or o.get("r") is None):
            continue
        entry, exit_s = _to_seconds(r.get("bar_ts")), _to_seconds(o.get("exit_ts"))
        if entry is None or (exit_s is None and not running):
            continue
        bar_s = (_tf_ms(r.get("timeframe")) or 0) // 1000
        entry += bar_s
        if running:
            exit_s = _NEVER
        elif o["ended"] in _INSIDE_BAR:
            exit_s += max(0, bar_s - 1)
        out.append({"entry": entry, "exit": max(exit_s, entry), "open": running,
                    "r": None if running else float(o["r"]), "account": _acct(r)})
    out.sort(key=lambda x: x["entry"])
    return out


def _drop(deltas: List[Tuple[int, float]]) -> float:
    """The worst fall of a running total from its highest point, as a positive number."""
    cum = peak = worst = 0.0
    for _, v in sorted(deltas, key=lambda d: d[0]):
        cum += v
        peak = max(peak, cum)
        worst = max(worst, peak - cum)
    return worst


def _worst_case(ivs: List[Dict[str, Any]], trips: List[Any], real_open: List[Dict[str, Any]],
                rpt: float, floor: Optional[float]) -> Dict[str, Any]:
    """One account walked moment by moment: the result so far minus the planned risk of everything
    open right then, what-if and real. Its lowest point is what the account would have been down
    if every stop had been hit at the worst possible time. Measured from the first what-if entry,
    with the real results before it counted. At the same instant an open counts before a close."""
    # (time, 0 open / 1 close, result, change in risk, change in the number open)
    events: List[Tuple[int, int, float, float, int]] = []
    unknown = 0
    for t in ivs:
        events.append((t["entry"], 0, 0.0, rpt, 1))
        if not t["open"]:
            events.append((t["exit"], 1, t["r"] * rpt, -rpt, -1))
    for t in trips:
        opened, closed = getattr(t, "opened_at", None), getattr(t, "closed_at", None)
        risk, pnl = getattr(t, "planned_risk", None), getattr(t, "pnl", None)
        if closed is None:
            continue
        known = opened is not None and _num(risk)
        unknown += not (known and pnl is not None)
        if known:
            events.append((int(opened), 0, 0.0, float(risk), 1))
        events.append((max(int(closed), int(opened or 0)), 1, float(pnl or 0.0),
                       -float(risk) if known else 0.0, -1 if known else 0))
    for p in real_open:
        if _num(p.get("planned_risk")) and p.get("opened_at") is not None:
            events.append((int(p["opened_at"]), 0, 0.0, float(p["planned_risk"]), 1))
        else:
            unknown += 1
    events.sort()
    start = min(t["entry"] for t in ivs)
    out: Dict[str, Any] = {"low": None, "at": None, "risk": 0.0, "open": 0, "breached_at": None,
                           "unknown": unknown}
    cum = risk = 0.0
    n = 0
    for ts, _, result, change, opened_or_closed in events:
        cum += result
        risk += change
        n += opened_or_closed
        if ts < start:
            continue
        low = cum - risk
        if out["low"] is None or low < out["low"] - 1e-9:
            out.update(low=low, at=ts, risk=risk, open=n)
        if floor and out["breached_at"] is None and low <= -floor + 1e-9:
            out["breached_at"] = ts
    return out


def _all_at_once(rows: List[Dict[str, Any]], sizes: Dict[Any, float], limits: Dict,
                 trips: List[Any], real_open: List[Dict[str, Any]],
                 all_trips: List[Any],
                 known: Optional[Dict[Any, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """If EVERY one of these had been taken, ON TOP of the real trades in the period: the most
    what-if open at once, the worst running drop of the combined realised result, and whether
    the worst case (at any moment, every trade open right then hitting its stop) would have
    breached the account's loss floor. The floor is one account's own, so each account is walked
    by itself, its what-if trades at its own usual risk, and the worst one is reported. An account
    whose usual risk is not known cannot be judged: then a breach elsewhere is still reported, but
    it is never said that the floor held. An estimate from past prices, not advice."""
    ivs = _intervals(rows)
    shared, name = _floor(limits), _namer(known)
    floors = {t["account"]: ((known or {}).get(t["account"]) or {"floor": shared}).get("floor") for t in ivs}
    # peak simultaneous WHAT-IF open, by a sweep line over entry (+1) and exit (-1)
    events = [(t["entry"], 1) for t in ivs] + [(t["exit"], -1) for t in ivs]
    events.sort(key=lambda e: (e[0], -e[1]))   # an open at the same instant counts before a close
    live = peak = 0
    for _, delta in events:
        live += delta
        peak = max(peak, live)

    # Combined realised result, as trades CLOSE in time order: the FINISHED what-if trades and
    # the real closed trades over the same period. Trades still open are not realised here; they
    # feed the worst case below. This is the drawdown the account would actually have seen with
    # every what-if added.
    done = [t for t in ivs if not t["open"]]
    in_r = [(t["exit"], t["r"]) for t in done]
    # a drop with some trades left out would be too small, so it needs every account's size
    all_sized = bool(sizes) and all(t["account"] in sizes for t in done)
    in_usd = [(t["exit"], t["r"] * sizes[t["account"]]) for t in done] if all_sized else []
    for t in trips:
        pr = getattr(t, "planned_risk", None)
        pnl = getattr(t, "pnl", None)
        closed = getattr(t, "closed_at", None)
        if pnl is None or closed is None:
            continue
        in_usd.append((int(closed), float(pnl)))
        if pr and pr > 0:
            in_r.append((int(closed), float(pnl) / float(pr)))

    # Each account by itself, against its own floor; the one closest to its floor, or furthest past
    # it, is reported. A real trade that does not say whose it is counts against every one it may be.
    def of(key, xs) -> List[Any]:
        return [x for x in xs if all(have in (want, None) for have, want in zip(_acct(x), key))]

    worst: Dict[str, Any] = {}
    unknown = 0
    first_breach = None
    breached: List[str] = []
    accounts = sorted(floors, key=str)
    judged_accounts = [c for c in accounts if c in sizes]
    for key in judged_accounts:
        w = _worst_case([t for t in ivs if t["account"] == key], of(key, all_trips), of(key, real_open),
                        sizes[key], floors[key])
        unknown += w["unknown"]
        if w["breached_at"] is not None:
            first_breach = min(first_breach or w["breached_at"], w["breached_at"])
            breached.append(name(key))
        w["room"] = (floors[key] is None, w["low"] + (floors[key] or 0.0))   # one with a floor first
        if not worst or w["room"] < worst["room"]:
            worst = {**w, "name": name(key), "floor": floors[key]}
    judged = {"open", *_FINISHED}
    floor = worst.get("floor") or next((floors[k] for k in accounts if floors[k]), None if accounts else shared)
    no_floor = [k for k in accounts if not floors[k]]
    unpriced = sum(1 for r in rows if (r.get("outcome") or {}).get("ended") not in judged)

    return {
        "trades": len(ivs), "real_trades": len([1 for t in trips
                                                if getattr(t, "closed_at", None) is not None]),
        "max_concurrent": peak,
        "worst_drawdown_r": _r2(_drop(in_r)),
        "worst_drawdown_usd": _r2(_drop(in_usd)) if all_sized else None,
        "open_now": sum(1 for t in ivs if t["open"]), "real_open": sum(1 for p in real_open if any(of(k, [p]) for k in accounts)),
        # the worst moment: how many were open, what their stops would have cost, the total then
        "worst_case_at": worst.get("at"), "worst_case_open": worst.get("open"),
        "worst_case_stop_usd": _r2(worst.get("risk")), "worst_case_low_usd": _r2(worst.get("low")),
        "worst_case_connection": worst.get("name"), "accounts": len(accounts),
        "accounts_breached": breached,
        "accounts_not_judged": sorted(name(c) for c in accounts if c not in sizes),
        "accounts_without_floor": sorted(name(k) for k in no_floor),
        # signals with no price and real trades with no known risk: not in the worst case
        "not_counted": unpriced + unknown,
        "floor_usd": _r2(floor) if floor else None,
        # an answer can be given: every account was judged against a floor, or one was and it breached
        "floor_known": bool(floor and ivs and (breached or (len(judged_accounts) == len(accounts) and not no_floor))),
        "floor_breached": first_breach is not None,
        "floor_breached_at": first_breach,
    }


def _floor(limits: Dict) -> Optional[float]:
    f = (limits or {}).get("max_total_loss_usd")
    return abs(float(f)) if _num(f) else None


#: "6 positions are already open (your max is 6)": the limit in force when it was refused
_MAX_THEN = re.compile(r"your max is (\d+)")


def _extra_slots(rows: List[Dict[str, Any]], trips: List[Any], limits: Dict,
                 sizes: Dict[Any, float], slots: Tuple[int, ...],
                 real_open: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Replay ONLY the signals the max-open-positions rule stopped, in time order, ALONGSIDE
    the real trades, under that limit raised by 0, 1, 2, 3. A what-if signal is taken only
    when, at its entry, fewer than ``max_open + n`` positions are open: real closed trades,
    real positions still open, and already-taken what-if trades all occupy a slot. The first
    row (extra 0) is the current limit, the baseline to compare against. Only signals refused
    for lack of a slot can be freed by more slots, so no other rule's signals are counted.
    An estimate, never a suggestion to raise the limit.
    """
    base = (limits or {}).get("max_open_positions")
    base = int(base) if _num(base) else None
    real: List[Tuple[int, int]] = []
    for t in trips:
        a, b = getattr(t, "opened_at", None), getattr(t, "closed_at", None)
        if a is not None and b is not None:
            real.append((int(a), max(int(a), int(b))))
    # real positions still open occupy their slot from when they opened to the end of time
    END = 1 << 62
    for p in real_open:
        a = p.get("opened_at")
        if a is not None:
            real.append((int(a), END))
    if base is None:
        return {"max_open_positions": None, "candidates": 0, "rows": [], "earlier_limits": []}
    # Only the signals the slot limit itself stopped, each at the moment it was refused: a candle
    # that opened hours earlier may still have had a free slot. The limit is the one named in the
    # refusal, since it may have been another number then than it is now.
    cands: List[Tuple[int, int, float, int, Any]] = []
    for r in rows:
        o = r.get("outcome") or {}
        if r.get("rule") != "max_open_positions" or o.get("r") is None or o.get("ended") in (None, "unclear", "no_history"):
            continue
        entry = r.get("at") or _to_seconds(r.get("bar_ts"))
        exit_s = _to_seconds(o.get("exit_ts"))
        if entry is None or exit_s is None:
            continue
        named = _MAX_THEN.search(str(r.get("reason_text") or ""))
        then = int(named.group(1)) if named else base
        cands.append((int(entry), max(int(exit_s), int(entry)), float(o["r"]), then, _acct(r)))
    cands.sort(key=lambda c: c[0])
    changed = sorted({c[3] for c in cands if c[3] != base})
    out: Dict[str, Any] = {"max_open_positions": base, "candidates": len(cands), "rows": [],
                           "earlier_limits": changed}
    for n in (0,) + tuple(slots):
        taken: List[Tuple[int, int]] = []   # (entry, exit) intervals counted toward the cap
        results: List[Tuple[Any, float]] = []   # (account, r)
        for entry, exit_s, rv, then, key in cands:
            live = sum(1 for a, b in real if a <= entry < b)
            live += sum(1 for a, b in taken if a <= entry < b)
            if live < then + n:
                taken.append((entry, exit_s))
                results.append((key, rv))
        net_usd, no_size = _in_usd(results, sizes)
        out["rows"].append({"extra": n, "limit": base + n, "taken": len(results),
                            "baseline": n == 0, "net_r": _r2(sum(r for _, r in results)),
                            "net_usd": _r2(net_usd), "no_size": len(no_size)})
    return out


# ----------------------------------------------------------------- plain-words summary

def _says(report: Dict[str, Any]) -> List[str]:
    h = report["headline"]
    out: List[str] = []
    n = h["signals"]
    if n == 0:
        out.append("Every signal was traded, or there are no signals yet. Nothing was left on the table.")
        return out
    finished = h["finished"]
    if finished == 0:
        out.append(f"{n} signal{_s(n)} were not traded, but none has finished yet"
                   f"{_catch(h)} so there is no result to show.")
        return out
    r = h["net_r"] or 0.0
    verdict = h.get("verdict")
    if verdict == "about even":
        verb = "would have come out about even,"
    elif r > 0:
        verb = "would have made"
    elif r < 0:
        verb = "would have lost"
    else:
        verb = "would have broken even on"
    usd = h.get("net_usd")
    rpt = h.get("risk_per_trade_usd")
    size = (f"at the {_usd_plain(rpt)} your real trades usually risk" if rpt is not None
            else "with each trade at what its own account usually risks")
    money = f", about {_usd(usd)} {size}" if usd is not None else ""
    left = h["no_size"]
    if usd is not None and left["trades"]:
        money += (f" ({left['trades']} of them on {_names(left['accounts'])} {'has' if left['trades'] == 1 else 'have'} "
                  f"no dollars: no real trade there shows what a trade risks)")
    out.append(f"{n} signal{_s(n)} were not traded. They {verb} {_rr(r)}{money}: "
               f"{h['wins']} won, {h['losses']} lost, {h['open']} still open, {h['unclear']} unclear"
               f"{_catch(h)}.")
    # name the one rule that cost the most and the one that helped the most
    rules = [x for x in report["by_rule"] if x["finished"] >= report["min_finished"]]
    cost = max((x for x in rules if x["verdict"] == "cost you"), key=lambda x: x["net_r"] or 0, default=None)
    helped = min((x for x in rules if x["verdict"] == "helped"), key=lambda x: x["net_r"] or 0, default=None)
    if cost:
        out.append(f"\"{cost['label']}\" cost you the most: {cost['count']} signal{_s(cost['count'])}, "
                   f"{_rr(cost['net_r'])}.")
    if helped:
        out.append(f"\"{helped['label']}\" protected you the most: {helped['count']} "
                   f"signal{_s(helped['count'])} that {_rr(helped['net_r'])}.")
    aao = report["all_at_once"]
    if aao["trades"]:
        line = (f"If you had taken every one on top of your real trades, up to "
                f"{aao['max_concurrent']} what-if trades would have been open at once and the "
                f"worst running drop was {_loss_rr(aao['worst_drawdown_r'])}")
        if aao.get("floor_known"):
            where = f" on {_names(aao['accounts_breached'])}" if aao["accounts"] > 1 else ""
            line += (". At the worst moment, with every trade open then hitting its stop, that would "
                     f"have breached your loss floor{where}" if aao["floor_breached"]
                     else ". Even at the worst moment, with every trade open then hitting its stop, "
                     "that stayed inside your loss floor")
            if aao["not_counted"]:
                n_out = aao["not_counted"]
                line += (f" ({n_out} trade{_s(n_out)} with no known price or risk "
                         f"{'is' if n_out == 1 else 'are'} left out)")
        elif not aao.get("floor_usd"):
            line += ". Whether that would have held your loss floor cannot be said: no loss floor is set"
        elif not aao.get("floor_known") and aao["accounts_without_floor"]:
            line += (". Whether that would have held every loss floor cannot be said: no loss floor is set for "
                     f"{_names(aao['accounts_without_floor'])}")
        unjudged = aao["accounts_not_judged"]
        if aao.get("floor_usd") and unjudged:
            line += (f". Whether the loss floor would have held cannot be said for {_names(unjudged)}: "
                     "there is no real trade there yet to show what a trade risks")
        out.append(line + ". This is an estimate from past prices, not advice.")
    dollars = ("dollars use the middle risk of the real trades on the same account" if usd is not None
               else "there are no dollars because no real trade shows what a trade risks")
    out.append("These trades could not all have been taken; R is the result divided by what each "
               f"trade risked, {dollars}, and losers are counted the same as winners.")
    return out


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def _catch(h: Dict) -> str:
    c = h.get("catching_up") or 0
    return f" ({c} still catching up on prices)" if c else ""


def _rr(r: Optional[float]) -> str:
    if r is None:
        return "0 R"
    return f"+{r:g} R" if r > 0 else f"{r:g} R"


def _usd(v: Optional[float]) -> str:
    if v is None:
        return "n/a"
    return f"+${v:,.2f}" if v >= 0 else f"-${abs(v):,.2f}"


def _usd_plain(v: Optional[float]) -> str:
    """A plain amount with no + sign: for a risk-per-trade size, which is never a gain."""
    if v is None:
        return "n/a"
    return f"${abs(v):,.2f}"


def _loss_rr(r: Optional[float]) -> str:
    """A drawdown, always read as a loss. ``r`` arrives as a positive magnitude."""
    if not r:
        return "0 R"
    return f"-{abs(r):g} R"


# ----------------------------------------------------------------- the cache on disk

CACHE_FILE = "whatif_cache.json"


def _okey(signal_id: str, connection: Optional[str]) -> str:
    return f"{signal_id}@@{connection or ''}"


def _cache_path(home: Path) -> Path:
    return home / CACHE_FILE


def read_cache(home: Path) -> Dict[str, Any]:
    p = _cache_path(home)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text())
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def write_cache(home: Path, cache: Dict[str, Any]) -> None:
    """Atomic, owner-only (0600): this is a new file in the user's home."""
    import os
    p = _cache_path(home)
    tmp = p.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(cache, f, default=str)
    except Exception:
        try:
            os.unlink(tmp)
        finally:
            raise
    os.replace(tmp, p)


# ----------------------------------------------------------------- the report

def build(strategy: Optional[str] = None, symbol: Optional[str] = None,
          connection: Optional[str] = None, since: Optional[str] = None,
          rule: Optional[str] = None, extra_slots: int = 0, now: Optional[int] = None,
          home: Optional[Path] = None, cfg: Optional[Dict] = None,
          outcomes: Optional[Dict[str, Any]] = None,
          trade_log: Optional[List[dict]] = None,
          signals: Optional[List[dict]] = None, account: Optional[str] = None) -> Dict[str, Any]:
    """The full What-if report for the page and the CLI. Pure read: it never calls a venue.
    ``account`` is one account view (``accounts.scope``: "current", a key, or "all"); None is all.
    Outcomes come from the on-disk cache (filled in the background by :func:`refresh`); a
    signal whose outcome is not cached yet is counted as "unclear" and the report says prices
    are catching up. ``outcomes``, ``trade_log`` and ``signals`` may be injected for tests.
    """
    from . import accounts, review   # lazy: review builds the real trips for the comparison curve
    home = home or state.home()
    cfg = cfg if cfg is not None else state.load_config()
    limits = cfg.get("limits") or {}

    trade_log = trade_log if trade_log is not None else _read_jsonl(home / "trades.jsonl")
    signals = signals if signals is not None else _read_jsonl(home / "signals.jsonl")

    book = accounts.load(strict=False)
    trade_log = accounts.attribute(trade_log, book)   # which account on its connection each row is of
    rows = accounts.scope(_name_the_account(not_traded(trade_log, signals), trade_log, book), account, book)
    if account not in (None, "all", "current"):
        rows = [r for r in rows if r.get("account")]   # one that names no account is not shown to be this one's
    since_ts = _parse_since(since)
    if since_ts is not None:
        rows = [r for r in rows if (r.get("at") or 0) >= since_ts]
    if strategy:
        rows = [r for r in rows if r["strategy"] == strategy]
    if symbol:
        rows = [r for r in rows if str(r["symbol"]).upper() == symbol.upper()]
    if connection:
        rows = [r for r in rows if r.get("connection") == connection]

    cache = outcomes if outcomes is not None else read_cache(home)
    catching = 0
    for r in rows:
        key = _okey(r["signal_id"], r.get("logged_on", r.get("connection")))   # as the journal had it
        hit = cache.get(key)
        if isinstance(hit, dict) and hit.get("ended"):
            r["outcome"] = hit
            r["strategy_present"] = bool(hit.get("strategy_present", True))
        else:
            r["outcome"] = {"ended": "unclear", "r": None, "entry": None, "exit": None,
                            "exit_ts": None, "bars_held": 0}
            r["strategy_present"] = True
            if r.get("has_signal"):
                catching += 1   # a judgeable signal whose prices are not cached yet

    rows = dedupe_state_floods(rows)
    if rule:
        rows = [r for r in rows if r.get("rule") == rule]
    open_stop = _open_stop_summary(rows, cfg)

    all_trips = review.build_trips(trade_log)
    trips = review.build_trips(accounts.scope(trade_log, account, book))
    if connection:
        trips = [t for t in trips if t.connection == connection]
    if strategy:
        trips = [t for t in trips if t.strategy == strategy]
    if since_ts is not None:
        trips = [t for t in trips if (t.closed_at or 0) >= since_ts]
    every_open = _open_positions(trade_log)   # the floor and the slots belong to the whole account
    real_open = [p for p in _open_positions(accounts.scope(trade_log, account, book))
                 if (not connection or p.get("connection") == connection)
                 and (not strategy or p.get("strategy") == strategy)]   # the open positions in this view
    usual = _usual_risk(all_trips)
    shown = sorted({_acct(r) for r in rows}, key=str)
    of_each = _accounts_of(shown, limits, book)
    name = _namer(of_each)
    risk_label = _risk_words({c: usual[c] for c in shown if c in usual}, len(shown))

    gen_at = int(now if now is not None else time.time())
    starts = [r.get("at") for r in rows if r.get("at")]
    period = {"from": (min(starts) if starts else (since_ts if since_ts else None)),
              "to": gen_at}

    slots = (int(extra_slots),) if extra_slots and int(extra_slots) > 0 else (1, 2, 3)
    report = aggregate(rows, {c: v for c, (v, _) in usual.items()}, risk_label, real_trips=trips, limits=limits,
                       extra_slots=slots, catching_up=catching,
                       real_open=every_open, period=period, all_trips=all_trips,
                       accounts=of_each)
    report["headline"]["risk_by_account"] = [
        {"connection": c[0], "name": name(c), "risk_usd": _r2(usual[c][0]) if c in usual else None,
         "trades": usual[c][1] if c in usual else 0} for c in shown]
    if not rows and any((strategy, symbol, connection, since, rule, account not in (None, "all"))):
        report["says"] = ["Every signal was traded, or there are no signals yet, in this view."]
    if open_stop:
        report["open_stop"] = open_stop
    report["generated_at"] = gen_at
    # Per closed real trade, in R (planned-risk only), for the "a different trade size" and "fewer
    # or other strategies" choices on the What if page. Report-only, additive: the page scales these
    # by the risk size and groups them by strategy. A trip whose planned risk is unknown is left out.
    report["real_trips"] = [
        {"strategy": getattr(t, "strategy", None), "symbol": getattr(t, "symbol", None),
         "at": int(getattr(t, "closed_at")),
         "r": round(float(getattr(t, "pnl")) / float(getattr(t, "planned_risk")), 4)}
        for t in trips
        if getattr(t, "planned_risk", None) and getattr(t, "pnl", None) is not None
        and getattr(t, "closed_at", None) is not None and float(getattr(t, "planned_risk")) > 0]
    # The real positions open now, with each one's stop loss in dollars (planned_risk), for the
    # "if everything went wrong now" choice. Report-only and additive; it reads the same open join
    # the worst case uses, so the page never invents a position or a number.
    report["open_positions"] = [
        {"strategy": p.get("strategy"), "symbol": p.get("symbol"), "side": p.get("side"),
         "connection": p.get("connection"), "stop_loss_usd": p.get("planned_risk")}
        for p in real_open]
    report["filters"] = {"strategy": strategy, "symbol": symbol, "connection": connection,
                         "since": since, "rule": rule, "account_scope": account}
    report["disclaimer"] = (
        "An estimate from past prices of signals that were not traded, not advice and not a "
        "prediction. These trades could not all have been taken. Each outcome is judged with "
        "the strategy's current code (the version that ran when the signal fired was not "
        "recorded); a strategy removed since is judged on its stop and target alone and marked. "
        "Nothing here suggests changing a limit.")
    return report


def _accounts_of(keys: List[Any], limits: Dict, book: Dict) -> Dict[Any, Dict[str, Any]]:
    """``{name, floor}`` of each account in ``keys``. The floor is the tighter of the shared one and the
    one chosen for that account when it started, as the entry check has it. The name is the
    connection, with the account's label when these are not all of one account of it."""
    from . import risk
    out = {}
    for key in keys:
        conn, acct = key
        rec = book["accounts"].get(acct) or {}
        several = sum(1 for c, _ in keys if c == conn) > 1
        label = rec.get("label") or "account not known"
        out[key] = {"name": f"{conn} ({label})" if conn and several else conn,
                    "floor": _floor(risk.with_account_floor(limits, rec.get("floor_usd")))}
    return out


def _name_the_account(rows: List[Dict[str, Any]], trade_log: List[dict], book: Dict) -> List[Dict[str, Any]]:
    """Some older rows name no connection (an order that failed before it was written down). With one
    connection on record they can only be about that one: each gets it, and the account it had at that
    time. A signal that was opened there after all was traded, and one already listed there counts
    once. With several connections nothing is guessed: such a row stays unnamed."""
    from . import accounts
    if len(book["connections"]) != 1:
        return rows
    conn = next(iter(book["connections"]))
    opened = {e.get("signal") for e in trade_log if e.get("connection") == conn
              and e.get("event") in ("opened", "open_unknown", "open_unprotected")}
    listed = {r["signal_id"] for r in rows if r.get("connection")}
    began = sorted((a.get("started_at") or a.get("first_seen") or 0, a["key"]) for a in book["accounts"].values()
                   if a.get("connection") == conn and not a.get("legacy"))
    out = []
    for r in rows:
        if not r.get("connection"):
            if r["signal_id"] in opened or r["signal_id"] in listed:
                continue
            at = r.get("at") or 0
            r = {**r, "connection": conn, "logged_on": None}
            r["account"] = (next((k for t, k in reversed(began) if t <= at), None)
                            or accounts.account_of({"connection": conn, "at": at}, book))
        out.append(r)
    return out


def _usual_risk(trips: List[Any]) -> Dict[Any, Tuple[float, int]]:
    """What one trade really risks on each account: ``(middle planned risk, trades it is from)`` of
    the account's own closed trades. An account with none that recorded a stop is not in it: the
    per-trade limit is a ceiling and another account's size is another account's."""
    risks: Dict[Any, List[float]] = {}
    for t in trips:
        if t.planned_risk:
            risks.setdefault(_acct(t), []).append(float(t.planned_risk))
    return {c: (median(v), len(v)) for c, v in risks.items()}


def _risk_words(usual: Dict[Any, Tuple[float, int]], accounts: int) -> str:
    """Where the dollars come from, in words."""
    if not usual:
        return "no real trade yet shows what a trade risks"
    if accounts > 1:
        return "the middle planned risk of each account's own real trades"
    n = next(iter(usual.values()))[1]
    return f"the middle planned risk of your {n} real trades" if n > 1 else "the planned risk of your 1 real trade"


def _open_stop_summary(rows: List[Dict[str, Any]], cfg: Dict) -> Optional[Dict[str, Any]]:
    """What stops at the US open took from these what-if trades, or None when none is in a stock that
    trades 24/7. An outcome saved before that cost existed is final and stays as it was: when its stop
    was hit in the candle that holds the open it is marked ``open_stop_missing`` and counted."""
    from . import spec   # lazy, as in refresh
    rules: Dict[Tuple, Optional[Dict]] = {}
    seen, stops, took, missing, market, extra = 0, 0, 0.0, 0, None, None
    for r in rows:
        o = r.get("outcome") or {}
        got = o.get("open_stop")
        if got:
            seen, market, extra = seen + 1, got["market"], got["extra_r"]
            stops, took = stops + (1 if got["r"] else 0), took + got["r"]
            continue
        if o.get("ended") not in ("stop", "trailing_stop") or not o.get("exit_ts"):
            continue
        key = (r["strategy"], str(r["symbol"]), r.get("timeframe"))
        if key not in rules:
            try:
                s = spec.get(key[0])
            except Exception:  # noqa: BLE001 - removed since
                s = None
            rules[key] = sessions.open_stop_shown(cfg, _refresh_source(s, cfg, key[1]), key[1],
                                                  key[2] or (s.timeframe if s else ""))
        rule = rules[key]
        if rule and rule["covers"](int(o["exit_ts"])):
            r["open_stop_missing"] = True
            missing, market = missing + 1, rule["market"]
    if not seen and not missing:
        return None
    says = []
    if seen:
        says.append(f"Stops at the {market} open: {stops} of these paid {round(took, 2):g} R more in all."
                    if extra or took else f"Stops at the {market} open: not charged, because the setting is off.")
    if missing:
        says.append(f"{missing} older result{'s were' if missing > 1 else ' was'} saved before that cost existed "
                    f"and {'are' if missing > 1 else 'is'} kept as {'they were' if missing > 1 else 'it was'}.")
    return {"market": market, "extra_r": extra, "stops": stops, "r": _r2(took), "not_charged": missing,
            "says": " ".join(says)}


def _open_positions(trade_log: List[dict]) -> List[Dict[str, Any]]:
    """The real positions still open at the end of the log: an open on a ``connection:symbol`` key
    (also one whose fill or stop was never confirmed) with no later ``closed`` or not filled. Each carries ``opened_at`` and, when
    the open recorded entry, stop and qty, a ``planned_risk`` in dollars. Used only to count a
    slot as taken and to stress the worst case; no order id leaves this join."""
    open_by_key: Dict[Tuple[Any, Any], dict] = {}
    for e in sorted(trade_log, key=lambda e: (e.get("at") or 0)):
        ev = e.get("event")
        if ev in ("opened", "open_unknown", "open_unprotected"):
            open_by_key[(e.get("connection"), e.get("symbol"))] = e
        elif ev in ("closed", "open_not_filled"):
            open_by_key.pop((e.get("connection"), e.get("symbol")), None)
    out = []
    for (conn, sym), e in open_by_key.items():
        entry, stop, qty = e.get("entry"), e.get("stop"), e.get("qty")
        risk = (abs(float(entry) - float(stop)) * float(qty)
                if _num(entry) and _num(stop) and _num(qty) else None)
        out.append({"connection": conn, "account": e.get("account"), "symbol": sym, "strategy": e.get("strategy"),
                    "side": e.get("side"), "opened_at": e.get("opened_at") or e.get("at"), "planned_risk": risk})
    return out


def _parse_since(since: Optional[str]) -> Optional[int]:
    if not since:
        return None
    try:
        dt = datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as e:
        raise ValueError(f"--since must be a date like 2024-01-31, not {since!r}") from e
    return int(dt.timestamp())


# ----------------------------------------------------------------- background refresh

def refresh(home: Optional[Path] = None, cfg: Optional[Dict] = None, now: Optional[int] = None,
            fetch: Optional[Callable[[str, str, str, int], List[dict]]] = None,
            max_bars: int = 5000, max_markets: Optional[int] = None,
            pause: float = 0.0) -> Dict[str, Any]:
    """Fill the on-disk outcome cache, one market at a time. Finished outcomes are final and
    never recomputed; a still-open outcome is recomputed only when a newer candle has closed
    since it was last judged; a "no prices that far back" outcome is recomputed only when a
    deeper fetch actually reaches further back. Fetches are grouped per market, and only as
    many bars as are needed to reach that market's oldest unjudged signal (paging back when
    the source can). On a rate limit it stops politely and leaves the rest for next time.
    ``max_markets`` caps how many markets one round touches; ``pause`` seconds are slept
    between markets. NEVER call this from the trading loop: an error here must not be able to
    disturb trading, so every market is wrapped, and a source shared with a venue that is
    rate-limited is skipped so trading keeps priority.

    ``fetch(source, symbol, timeframe, bars) -> candles`` is injected in tests; by default it
    uses the shared candle cache through the data layer. Returns a small status dict.
    """
    from . import costs, data, inputs as inputs_mod, ratelimit, spec   # lazy: all heavy, and trading must not need them
    home = home or state.home()
    cfg = cfg if cfg is not None else state.load_config()
    limits = cfg.get("limits") or {}
    default_target_r = (cfg.get("execution") or {}).get("default_target_r")
    now_s = int(now if now is not None else time.time())

    trade_log = _read_jsonl(home / "trades.jsonl")
    signals = _read_jsonl(home / "signals.jsonl")
    rows = [r for r in not_traded(trade_log, signals) if r.get("has_signal")]
    cache = read_cache(home)

    # group rows by the market they would trade, so each market's candles are fetched once
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    strat_cache: Dict[str, Any] = {}

    def _load_strat(name: str):
        if name not in strat_cache:
            try:
                strat_cache[name] = spec.get(name)
            except Exception:
                strat_cache[name] = None
        return strat_cache[name]

    def _needs_compute(hit) -> bool:
        if not isinstance(hit, dict):
            return True
        if hit.get("final"):
            return False   # finished: never recomputed
        return True

    for r in rows:
        key = _okey(r["signal_id"], r.get("connection"))
        if not _needs_compute(cache.get(key)):
            continue
        groups.setdefault((r["strategy"], str(r["symbol"])), []).append(r)

    computed = refreshed = markets_done = 0
    stopped = None
    if not groups:
        return {"computed": 0, "refreshed": 0, "markets": 0, "stopped": None, "done": True}
    if fetch is None:
        fetch = lambda src, sym, tf, bars: data.load(src, sym, tf, bars)   # noqa: E731

    for (strat_name, sym), grp in groups.items():
        if max_markets is not None and markets_done >= max_markets:
            stopped = "more markets will catch up next round"
            break
        s = _load_strat(strat_name)
        try:
            source = _refresh_source(s, cfg, sym)
            # Yield to trading: if the source is rate-limited (a venue it shares with live
            # trading is busy or blocked), leave it and let trading keep the quota.
            if source and ratelimit.blocked_until(source):
                stopped = f"{source} is busy with trading; prices are catching up"
                break
            timeframe = grp[0].get("timeframe") or (s.timeframe if s else None)
            if not timeframe:
                continue
            bars = _bars_needed(grp, timeframe, now_s, max_bars)
            candles = fetch(source, sym, timeframe, bars) if source else []
        except Exception as e:   # one market must never stop the rest or disturb trading
            low = str(e).lower()
            if "rate" in low and ("limit" in low or "429" in low):
                stopped = "prices are catching up"
                break
            continue
        if not candles:
            continue
        markets_done += 1
        last_bar = int(candles[-1]["ts"]) if candles else 0
        first_bar = int(candles[0]["ts"]) if candles else 0
        charged = _refresh_costs(costs, cfg, strat_name, sym, grp)
        open_stop = sessions.open_stop_shown(cfg, source, sym, timeframe)
        if s:
            candles = inputs_mod.attach_computed(s, source, sym, candles)
        exit_fn = (lambda window, pos, _s=s: _s.generate(window, pos).get("action")) if s else None
        rules = exits_mod.effective(s, cfg) if s else {}
        for r in grp:
            key = _okey(r["signal_id"], r.get("connection"))
            hit = cache.get(key)
            if isinstance(hit, dict) and hit.get("final"):
                continue
            if isinstance(hit, dict) and hit.get("ended") == "open" and hit.get("last_bar_ts") == last_bar:
                continue   # still open and no newer candle has closed: nothing to redo
            if (isinstance(hit, dict) and hit.get("ended") == "no_history"
                    and hit.get("first_bar_ts") is not None and first_bar >= int(hit["first_bar_ts"])):
                continue   # still no prices that far back, and we reached no further: skip
            out = simulate_outcome(
                r["side"], int(r["bar_ts"]), candles, r.get("stop"), r.get("target"),
                charged.get(r.get("connection"), {}).get("fee_bps", 0.0),
                charged.get(r.get("connection"), {}).get("slippage_bps", 0.0),
                rules=rules, timeframe=timeframe, exit_signal=exit_fn,
                default_target_r=default_target_r, open_stop=open_stop)
            out["strategy_present"] = s is not None
            out["final"] = out["ended"] in _FINISHED
            out["last_bar_ts"] = last_bar
            out.setdefault("first_bar_ts", first_bar)
            out["computed_at"] = now_s
            cache[key] = out
            computed += 1
            if hit is not None:
                refreshed += 1
        if pause and markets_done < len(groups):
            time.sleep(pause)

    write_cache(home, cache)
    done = stopped is None and markets_done >= len(groups)
    return {"computed": computed, "refreshed": refreshed, "markets": len(groups),
            "markets_done": markets_done, "stopped": stopped, "done": done}


def _bars_needed(grp: List[Dict[str, Any]], timeframe: str, now_s: int, cap: int) -> int:
    """Only as many bars as reach the oldest signal in this group that still needs judging,
    plus a small buffer, capped. A deeper request pages further back when the source allows."""
    tf_ms = _tf_ms(timeframe)
    if not tf_ms:
        return cap
    oldest = min((int(r["bar_ts"]) for r in grp if r.get("bar_ts") is not None), default=None)
    if oldest is None:
        return cap
    span_ms = max(0, now_s * 1000 - oldest)
    need = span_ms // tf_ms + 50   # buffer so the signal bar itself is covered
    return int(max(50, min(cap, need)))


def _refresh_source(s, cfg: Dict, symbol: str) -> Optional[str]:
    if s is None:
        return (cfg.get("data") or {}).get("source")
    try:
        from .dashboard import _entry_for, strategy_source
        return strategy_source(s, cfg, _entry_for(s.name, symbol))
    except Exception:
        return s.data or (cfg.get("data") or {}).get("source")


def _refresh_costs(costs, cfg: Dict, strategy: str, symbol: str,
                   grp: List[Dict[str, Any]]) -> Dict[Optional[str], Dict[str, float]]:
    """Costs for each connection in the group: the venue the signal was meant for sets them."""
    from . import data
    out: Dict[Optional[str], Dict[str, float]] = {}
    for r in grp:
        conn = r.get("connection")
        if conn in out:
            continue
        try:
            out[conn] = costs.charge(cfg, strategy, symbol, venue=conn)
        except Exception:
            out[conn] = dict(data.DEFAULT_COSTS)
    return out
