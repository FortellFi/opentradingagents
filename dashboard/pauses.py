"""Two optional entry pauses, both off until the user switches them on.

They only ever refuse a NEW entry. Exits, stops, targets, trailing stops and anything already
open are never touched, and paper tracking is not affected.

* Pause after stops (per connection): N stop-outs within a window pause new entries for a
  while. Worked out from the trade journal every time, so it survives a restart with no new
  state file.
* Pause after a loss (per strategy, market, side and connection): a losing close pauses new
  entries on that side for the next N candle closes of the strategy's timeframe.

The functions here are pure (journal rows + settings + now -> pause), so they are testable
without a trader. ``risk.check`` runs them at every entry and ``Trader.summary`` shows what is
running, both through these same functions, so the gate and the screen cannot disagree.
"""
import math
import re
import time
from typing import Dict, List, Optional

_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
_DURATION_RE = re.compile(r"^(\d+)([mhdw])$")

#: Weekly candles open on a Monday, not the Thursday a plain epoch floor would give (the epoch,
#: 1970-01-01, is a Thursday), so a weekly index is counted from Monday 1970-01-05 00:00 UTC.
#: Minute, hour and day candles do align to the epoch, so they need no offset.
_WEEK_ANCHOR_MS = 345_600_000

#: close_reason values that count as a stop for the stops pause. A liquidation is the venue
#: closing a losing position, so it counts too, but only while it is a reason the adapters know.
_STOP_KINDS = ("stop_loss", "trailing_stop", "liquidation")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _tf_ms(timeframe) -> Optional[int]:
    """Milliseconds in one candle of ``timeframe`` (e.g. ``"4h"``), or None when it cannot be
    read, so a caller can fail closed rather than guess."""
    m = _DURATION_RE.match(str(timeframe or ""))
    return int(m.group(1)) * _UNIT_MS[m.group(2)] if m else None


def _candle_index(ts_ms: int, tf_ms: int, weekly: bool) -> int:
    """Which candle a time falls in, counted from the epoch (or from the Monday anchor for
    weekly candles). ``ts_ms`` and ``tf_ms`` are milliseconds."""
    base = _WEEK_ANCHOR_MS if weekly else 0
    return (int(ts_ms) - base) // tf_ms


def _candle_open_ms(index: int, tf_ms: int, weekly: bool) -> int:
    base = _WEEK_ANCHOR_MS if weekly else 0
    return index * tf_ms + base


def _stop_kinds() -> set:
    """The close reasons that count as a stop, keeping to the ones the adapters actually know
    (so ``liquidation`` counts only if it is a real reason)."""
    from .adapters import CLOSE_REASONS
    return {k for k in _STOP_KINDS if k in CLOSE_REASONS}


def _stop_labels() -> set:
    """The human reason wording for each stop kind, for the older journal entries that were
    written before ``close_reason`` and carry only the ``reason`` sentence."""
    from .trader import CLOSE_LABELS
    return {CLOSE_LABELS[k] for k in _STOP_KINDS if k in CLOSE_LABELS}


def _close_is_stop(row: Dict, kinds: set, labels: set) -> bool:
    kind = row.get("close_reason")
    if kind is not None:
        return kind in kinds
    reason = row.get("reason")   # older entries: no close_reason, fall back to the wording
    return isinstance(reason, str) and reason in labels


def _losing_or_unknown(pnl) -> bool:
    """A loss (pnl below 0) or unknown (missing or unreadable). A stop in profit is a known
    pnl at or above 0, so it is not counted."""
    if pnl is None:
        return True
    if not _num(pnl):
        return True
    return pnl < 0


def _loss_decision(row: Dict, kinds: set, labels: set) -> Optional[str]:
    """Whether one closed trade counts as a loss, a win or neither, for the loss pause.

    A loss: pnl below 0, or a stop whose pnl is unknown. A win (which clears the pause): a
    known pnl at or above 0. Neither: an unknown pnl that is not a stop (nothing to judge)."""
    pnl = row.get("pnl")
    if _num(pnl):
        return "loss" if pnl < 0 else "win"
    if _close_is_stop(row, kinds, labels):
        return "loss"
    return None


def _g(x: float) -> str:
    """Show 24.0 as 24 but 1.5 as 1.5, so a window reads the way a person wrote it."""
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x)


def _fmt_time(ts: float) -> str:
    """A user-facing UTC time, as the rest of the app writes times (never a raw epoch)."""
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(round(ts))))


def _bad_setting(lim: Dict, keys) -> Optional[str]:
    """Fail closed like ``_exposure_checks``: the first pause setting in ``keys`` that is not a
    valid value, named in one plain sentence, or None when all are fine."""
    from . import risk
    for k in keys:
        try:
            risk.validate_limit(k, lim.get(k))
        except ValueError as e:
            return f"{e}: fix it before trading"
    return None


# --------------------------------------------------------------- pause after stops

def _stop_times(rows: List[Dict], torn: List[Optional[int]], connection, now: float,
                kinds: set, labels: set) -> List[float]:
    """The time of every stop on this connection, newest need not matter. A journal line that
    cannot be read counts as one possible stop on whatever connection is being checked (its
    connection is unknown, so the safe reading is "it could be this one"), placed at the latest
    time it can have been, so it can only lengthen a pause, never shorten one. Same "never
    fewer" rule as ``orders_last_hour``."""
    times: List[float] = []
    for r in rows:
        if (r.get("event") == "closed" and r.get("connection") == connection
                and _num(r.get("at")) and _close_is_stop(r, kinds, labels)
                and _losing_or_unknown(r.get("pnl"))):
            times.append(float(r["at"]))
    for at in (torn or []):
        times.append(float(now) if at is None else float(at))
    return times


def stops_pause(rows: List[Dict], torn: List[Optional[int]], connection, lim: Dict,
                now: float) -> Optional[object]:
    """Whether new entries on ``connection`` are paused by a run of stops right now.

    Returns None when the pause is off or nothing is running, a plain refusal string when a
    setting is a bad value (fail closed), or a dict ``{"until", "count", "window_hours",
    "pause_hours"}`` describing the active pause.

    For each stop, if N or more stops lie within the window ending at it, new entries are paused
    until that stop's time plus ``pause_stops_hours``. The latest such end wins, so a further
    stop during a pause extends it."""
    n = lim.get("pause_after_stops")
    if n is None:
        return None
    bad = _bad_setting(lim, ("pause_after_stops", "pause_stops_window_hours", "pause_stops_hours"))
    if bad:
        return bad
    n = int(n)
    window_h = float(lim["pause_stops_window_hours"])
    pause_h = float(lim["pause_stops_hours"])
    window_s, pause_s = window_h * 3600.0, pause_h * 3600.0
    # Only a stop newer than this can still cause, or be counted toward, a live pause: the stop
    # whose pause is running must be later than now - pause, and the stops in its window are later
    # than now - pause - window. Anything older cannot matter, so it is dropped before the pairwise
    # count (which keeps a status poll from comparing every stop ever recorded).
    cutoff = now - window_s - pause_s
    times = sorted(t for t in _stop_times(rows, torn, connection, now, _stop_kinds(), _stop_labels())
                   if t >= cutoff)
    until: Optional[float] = None
    count = 0
    for s in times:
        here = sum(1 for t in times if s - window_s <= t <= s)   # inclusive both ends, to the second
        if here >= n:
            end = s + pause_s
            if until is None or end > until:
                until, count = end, here
    if until is None or until <= now:
        return None
    return {"until": until, "count": count, "window_hours": window_h, "pause_hours": pause_h}


def stops_pause_reason(pause: Dict) -> str:
    return (f"{pause['count']} stops within {_g(pause['window_hours'])} hours on this connection: "
            f"new trades are paused until {_fmt_time(pause['until'])}")


# --------------------------------------------------------------- pause after a loss

def _loss_from_close(row: Dict, timeframe, n: int, now: float) -> Optional[object]:
    """Given the most recent decisive close is this losing one, whether that side is still
    paused. Returns None when enough candles have closed, a refusal string when the timeframe
    cannot be read (so it cannot be measured), or a dict ``{"strategy","symbol","side",
    "connection","until"}``. ``until`` is the open time of the first candle entries are allowed
    again, which is also what the words say."""
    tf = _tf_ms(timeframe)
    if tf is None:
        return (f"this strategy lost its last {row.get('side')} on {row.get('symbol')}, but its "
                f"timeframe {timeframe!r} cannot be read, so the loss pause cannot be measured: "
                f"fix it before trading")
    weekly = str(timeframe).endswith("w")
    closed_idx = _candle_index(int(row["at"]) * 1000, tf, weekly)
    now_idx = _candle_index(int(now * 1000), tf, weekly)
    if now_idx - closed_idx > n:   # enough candle closes have passed
        return None
    until = _candle_open_ms(closed_idx + n + 1, tf, weekly) / 1000.0
    return {"strategy": row.get("strategy"), "symbol": row.get("symbol"), "side": row.get("side"),
            "connection": row.get("connection"), "until": until}


def loss_pause(rows: List[Dict], strategy, symbol, side, connection, timeframe, lim: Dict,
               now: float) -> Optional[object]:
    """Whether a new ``side`` entry for this strategy, market and connection is paused by its
    own last loss. None (off or clear), a refusal string (bad setting), or an active-pause dict.

    A later winning close on the same strategy, market, side and connection clears it; the other
    side is never affected."""
    n = lim.get("pause_after_loss_candles")
    if n is None:
        return None
    bad = _bad_setting(lim, ("pause_after_loss_candles",))
    if bad:
        return bad
    n = int(n)
    sym = (symbol or "").upper()
    kinds, labels = _stop_kinds(), _stop_labels()
    last = None   # rows are oldest first, so the last match kept is the most recent close
    for r in rows:
        if (r.get("event") == "closed" and r.get("strategy") == strategy and r.get("side") == side
                and (r.get("symbol") or "").upper() == sym and r.get("connection") == connection
                and _num(r.get("at"))):
            decision = _loss_decision(r, kinds, labels)
            if decision is not None:
                last = (r, decision)
    if last is None or last[1] != "loss":
        return None
    return _loss_from_close(last[0], timeframe, n, now)


def loss_pause_reason(pause: Dict) -> str:
    # the words name the time entries are allowed again, not a candle count: "2 more candles" reads
    # as one candle when N is 1, which misleads. The end time is the first allowed candle's open.
    return (f"this strategy lost its last {pause['side']} here: {pause['side']}s are paused "
            f"until {_fmt_time(pause['until'])}")


def _opened_timeframe(rows: List[Dict], strategy, symbol, connection) -> Optional[str]:
    """The timeframe of the most recent ``opened`` for this strategy, market and connection, for a
    closed line written before the timeframe was recorded on closes."""
    sym = (symbol or "").upper()
    for r in reversed(rows):
        if (r.get("event") == "opened" and r.get("strategy") == strategy
                and (r.get("symbol") or "").upper() == sym and r.get("connection") == connection
                and r.get("timeframe")):
            return r.get("timeframe")
    return None


def active_loss_pauses(rows: List[Dict], lim: Dict, now: float) -> List[Dict]:
    """Every loss pause still running, newest loss per strategy/market/side/connection, for the
    status screen. Uses the timeframe recorded on the close, falling back to the most recent
    ``opened`` for a close written before closes carried a timeframe, so the status list never
    silently omits a pause the gate is enforcing."""
    n = lim.get("pause_after_loss_candles")
    if n is None or _bad_setting(lim, ("pause_after_loss_candles",)):
        return []
    n = int(n)
    kinds, labels = _stop_kinds(), _stop_labels()
    out, seen = [], set()
    for r in reversed(rows):   # newest first: the first decisive close per group wins
        if r.get("event") != "closed" or not _num(r.get("at")):
            continue
        key = (r.get("strategy"), (r.get("symbol") or "").upper(), r.get("side"), r.get("connection"))
        if key in seen:
            continue
        decision = _loss_decision(r, kinds, labels)
        if decision is None:
            continue
        seen.add(key)
        if decision != "loss":
            continue
        tf = r.get("timeframe") or _opened_timeframe(rows, r.get("strategy"), r.get("symbol"), r.get("connection"))
        p = _loss_from_close(r, tf, n, now)
        if isinstance(p, dict):
            p["reason"] = loss_pause_reason(p)
            out.append(p)
    return out


def snapshot(connections, rows: List[Dict], torn: List[Optional[int]], lim: Dict, now: float) -> Dict:
    """The pauses running right now, for a status read: per connection the stops pause (until, how
    many stops, the window, and a UTC reason for the CLI and journal), and the list of loss pauses
    still running. Both the dashboard (Trader.summary) and the CLI (limits --set) call this, so
    they cannot disagree. Takes plain data, not a trader, so it has no side effects."""
    stops = {}
    for name in connections:
        sp = stops_pause(rows, torn, name, lim, now)
        if isinstance(sp, str):
            stops[name] = {"error": sp}
        elif sp:
            stops[name] = {"until": sp["until"], "count": sp["count"],
                           "window_hours": sp["window_hours"], "reason": stops_pause_reason(sp)}
    return {"stops": stops, "losses": active_loss_pauses(rows, lim, now)}


# --------------------------------------------------------------- the check

def check(order: Dict, ctx: Dict, lim: Dict) -> List[str]:
    """Both pauses, as refusals for ``risk.check``. Reads the journal, now and connection that
    ``Trader._ctx`` put in ``ctx``; empty when neither pause is on, so ``risk.check`` is
    byte-identical with both off."""
    out: List[str] = []
    rows = ctx.get("journal_rows") or []
    torn = ctx.get("journal_torn") or []
    now = ctx.get("now")
    now = time.time() if now is None else float(now)
    connection = ctx.get("connection")
    sp = stops_pause(rows, torn, connection, lim, now)
    if isinstance(sp, str):
        out.append(sp)
    elif sp:
        out.append(stops_pause_reason(sp))
    lp = loss_pause(rows, order.get("strategy"), order.get("symbol"), order.get("side"),
                    connection, order.get("timeframe"), lim, now)
    if isinstance(lp, str):
        out.append(lp)
    elif lp:
        out.append(loss_pause_reason(lp))
    return out
