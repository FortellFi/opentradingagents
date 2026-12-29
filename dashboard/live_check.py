"""Live vs backtest: did live take the trades the backtest took, at what price, with what result?

For a strategy and market that has traded on a connection, this replays the SAME backtest
engine (dashboard/backtest.py) over the same candles, with the same exits and the same
venue costs, and lines the two up trade by trade. It answers one question: can the backtest
numbers a user chooses strategies by be trusted on this venue?

It reports only. Nothing here opens, closes or changes a trade, a mode, a limit or a cost,
and it never holds a trading thread's lock: it reads the journal file and candle cache the
same way the paper track does.

How a live trade is matched to a backtest trade
-----------------------------------------------
Every live entry carries its signal id, ``strategy:symbol:bar_ts:enter_side`` (see
``signals.make``), whose ``bar_ts`` is the SIGNAL BAR: the closed bar whose close produced
the signal. The engine fills a signal at the OPEN OF THE NEXT bar (backtest.py), so a
backtest trade's ``entry_ts`` is the bar after its own signal bar. We therefore key both
sides by ``(side, signal_bar_ts)``:

* a live trade's signal bar is read straight from its signal id;
* a backtest trade's signal bar is the candle immediately before its ``entry_ts`` (found in
  the candle list, not by clock arithmetic, so a session gap never shifts it).

This is the exact relation ``trader.missed_exit`` already relies on, so the two never
disagree about which simulated trade an entry came from. We never match by nearest date.

The groups that fall out: matched (both took it, including one the backtest still holds),
live only (an extra live trade the backtest did not take), trades live took one or two bars
late, positions still open live, trades before the candles on hand, and backtest only. A
backtest-only trade is only a MISS if its signal bar fell inside the live window and while
the connection was switched on; before the strategy went live, or while it was off, a trade
live did not take is not a miss. For a real miss we give the reason the journal recorded for
that signal (skipped, rejected with its reasons, a failed order's message, no fill, a pause,
the kill switch, an expired approval), else "no record of why".

The entry price the engine means
--------------------------------
The backtest fills at ``bar_open * (1 + d*slippage)`` (d = +1 long, -1 short): the open is
the order price, the slippage is the assumption. Live records both: ``expected_price`` (the
order's price when placed) and ``entry`` (the real average fill). So the measured entry
slippage is ``entry`` against ``expected_price``, signed so that positive is always WORSE
for the user (a higher buy, a lower sell), and it is read against the ``slippage_bps`` the
backtest assumed.

The fee finding
---------------
The backtest charges the fee on both fills. The ``closed`` journal row says in ``pnl_fees``
which of the two its ``pnl`` already has (see trader._finalize_close):

* ``all``: the venue reported its own result, after every fee and funding. Used as it is.
* ``exit``: the engine worked it out, ``(exit - entry)*qty*d - fee``, with the exit fee the
  venue's fills gave. The entry fee is still missing.
* ``none``: the engine worked it out from a price that came with no fee. Both are missing.

The missing ones are taken off here before the result is turned into R: the entry fee the
journal recorded if there is one, else the fee rate the backtest is charged. Rows from before
``pnl_fees`` do not say which it was. Those are never guessed from the numbers: they are shown
as recorded, counted in ``fees_unknown``, and the gap is worked out a second time as if the fees
were missing. When the two disagree on the verdict, no verdict is given.

R is ``pnl / risk_usd`` with ``risk_usd`` the initial stop distance times size, exactly as the
backtest defines R, so the two are comparable even though live sizing differs; money is shown
for live as recorded, never compared.
"""
from __future__ import annotations

import json
import re
import statistics
from typing import Callable, Dict, List, Optional, Tuple

from . import certs, events, stats

#: Journal events that record why a signal was NOT traded, newest wins when several share an id.
_MISS_EVENTS = ("skipped", "rejected", "failed", "nofill", "approval_expired",
                "approvals_cancelled", "open_not_filled")
#: The one sample-size threshold used everywhere: fewer than this and we show the numbers but
#: never state a difference (slippage or R gap) as real, and never suggest a flag.
MIN_SAMPLE = 10
#: The largest entry delay, in whole bars, still read as "the same trade, one or two bars late"
#: rather than a separate extra trade and a separate miss.
LATE_MAX_BARS = 2


# --------------------------------------------------------------------- pure maths

def parse_signal(sid: Optional[str]) -> Optional[Tuple[int, str]]:
    """``(signal_bar_ts_ms, side)`` from a signal id, or None when it is not a tradable entry.

    The id is ``strategy:symbol:bar_ts:enter_side``. Read from the right so a strategy or
    symbol name is never assumed to be colon-free: the last field is the action, the one
    before it the bar time."""
    if not isinstance(sid, str):
        return None
    head, _, act = sid.rpartition(":")
    _, _, bar = head.rpartition(":")
    side = {"enter_long": "long", "enter_short": "short"}.get(act)
    if side is None:
        return None
    try:
        return int(bar), side
    except (TypeError, ValueError):
        return None


def _d(side: str) -> int:
    return 1 if side == "long" else -1


def worse_bps(value: float, reference: float, side: str) -> Optional[float]:
    """``value`` against ``reference`` in basis points, signed so positive is WORSE for the
    user on this side (a higher buy or a lower sell). None when there is no reference to
    divide by."""
    if reference is None or value is None or not reference:
        return None
    return round(_d(side) * (value - reference) / abs(reference) * 10_000, 2)


def fees_missing(trip, fee_bps: Optional[float]) -> float:
    """The fees, in money, that the backtest pays on this trade and the trip's ``pnl`` does not have
    in it. For a trip that does not say (``pnl_fees`` None): what is missing if the engine worked
    the result out, which the caller must state as a doubt, not as a fact."""
    has = trip.pnl_fees
    if has is None:
        has = "exit" if trip.fee else "none"
    if has == "all" or not _is_num(trip.qty):
        return 0.0
    rate = float(fee_bps or 0.0) / 10_000 * float(trip.qty)
    off = float(trip.entry_fee) if _is_num(trip.entry_fee) else (trip.entry or 0.0) * rate
    if has == "none":
        off += (trip.exit or 0.0) * rate
    return off


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def live_r(entry: Optional[float], initial_stop: Optional[float], qty: Optional[float],
           pnl: Optional[float], fees_off: float = 0.0) -> Optional[float]:
    """The live trade's result in R: ``pnl / risk_usd`` with ``risk_usd`` the initial stop
    distance times size, the same R the backtest reports. ``fees_off`` are fees ``pnl`` does not
    have in it yet (``fees_missing``). None when the stop, size or result is missing, so an
    unknown fill is never read as 0R."""
    for v in (entry, initial_stop, qty, pnl):
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return None
    risk = abs(float(entry) - float(initial_stop)) * float(qty)
    if risk <= 0:
        return None
    return round((float(pnl) - fees_off) / risk, 3)


def bt_signal_bar(entry_ts: int, ts_index: Dict[int, int], ts_list: List[int]) -> Optional[int]:
    """The signal bar of a backtest trade: the candle immediately before its ``entry_ts``.
    None when the entry is the very first candle (no prior bar) or not in the list."""
    i = ts_index.get(int(entry_ts))
    if i is None or i <= 0:
        return None
    return ts_list[i - 1]


def key_backtest(bt_trades: List[dict], candles: List[dict]) -> Dict[Tuple[str, int], dict]:
    """Backtest trades keyed by ``(side, signal_bar_ts)``. A trade the simulation still holds
    (``exit_reason`` "end") is kept too, so a live trade that closed while the backtest still
    holds its is matched (and said so) rather than reported as one the backtest never took. A
    trade whose signal bar cannot be located (the first candle) is left out of the key."""
    ts_list = [int(c["ts"]) for c in candles]
    ts_index = {t: i for i, t in enumerate(ts_list)}
    out: Dict[Tuple[str, int], dict] = {}
    for t in bt_trades:
        bar = bt_signal_bar(t["entry_ts"], ts_index, ts_list)
        if bar is not None:
            out[(t["side"], bar)] = t
    return out


# --------------------------------------------------------------------- slippage

def slippage_summary(measured: List[Optional[float]], assumed_bps: Optional[float]) -> Dict:
    """The measured entry slippage against the backtest's assumption.

    ``measured`` is the signed per-trade slippage in bps (positive worse). Reports count,
    mean, median and range, and whether the mean is apart from the assumption BEYOND NOISE:
    the assumption sitting outside a simple 95% interval of the mean (see
    ``stats.mean_interval``). With fewer than ``MIN_SAMPLE`` points no difference is stated,
    only the numbers."""
    vals = [v for v in measured if isinstance(v, (int, float)) and not isinstance(v, bool)]
    n = len(vals)
    assumed = float(assumed_bps) if isinstance(assumed_bps, (int, float)) else None
    out: Dict = {"count": n, "assumed_bps": assumed, "mean_bps": None, "median_bps": None,
                 "lo_bps": None, "hi_bps": None, "ci_bps": None, "enough": n >= MIN_SAMPLE,
                 "differs": None, "above_assumed": None, "says": ""}
    if n == 0:
        out["says"] = "No live trade carried an order price, so slippage cannot be measured."
        return out
    mean = sum(vals) / n
    out["mean_bps"] = round(mean, 2)
    out["median_bps"] = round(statistics.median(vals), 2)
    out["lo_bps"], out["hi_bps"] = round(min(vals), 2), round(max(vals), 2)
    ci = stats.mean_interval(vals)
    if ci is not None:
        out["ci_bps"] = [round(ci[0], 2), round(ci[1], 2)]
    if assumed is not None:
        out["above_assumed"] = mean > assumed
        if ci is not None and out["enough"]:
            out["differs"] = assumed < ci[0] or assumed > ci[1]
    out["says"] = _slip_says(out)
    return out


def _slip_says(s: Dict) -> str:
    n, mean, assumed = s["count"], s["mean_bps"], s["assumed_bps"]
    noun = "trade" if n == 1 else "trades"
    head = f"Measured entry slippage averages {mean} bps over {n} {noun}"
    if assumed is not None:
        head += f", against the {assumed:g} bps the backtest assumed"
    head += "."
    if not s["enough"]:
        return head + f" Fewer than {MIN_SAMPLE} trades, too few to judge the gap."
    if s["differs"] is True:
        word = "worse (more costly)" if s["above_assumed"] else "better"
        return head + f" That is {word} than assumed beyond noise."
    if s["differs"] is False:
        return head + " That is within the noise of the assumption."
    return head


# --------------------------------------------------------------------- comparison

def _bt_view(t: dict) -> Dict:
    r = t.get("r")
    return {"entry": t.get("entry"), "exit": t.get("exit"), "pnl": round(t.get("pnl", 0.0), 4),
            "r": round(r, 3) if isinstance(r, (int, float)) else r,
            "exit_reason": t.get("exit_reason"), "stop": t.get("stop"),
            "entry_ts": t.get("entry_ts"), "exit_ts": t.get("exit_ts"),
            **({"open_stop_usd": round(t["open_stop_usd"], 4)} if t.get("open_stop_usd") else {})}


def exit_family(token: Optional[str]) -> Optional[str]:
    """Coarse exit kind shared by the backtest and the live journal, which name the same exit
    differently (the backtest says ``signal``/``stop``; live records ``app`` with a reason, or
    ``stop_loss``). Lets a matched row say whether the two exited for the same reason."""
    t = (token or "").lower()
    if t in ("stop", "stop_gap", "stop_loss"):
        return "stop"
    if t == "trailing_stop":
        return "trailing"
    if t in ("target", "take_profit"):
        return "target"
    if "time" in t:
        return "time_limit"
    if t == "signal" or "signal" in t or t == "app":
        return "signal"
    return t or None


def _live_exit(trip) -> str:
    """A friendly live exit label: the venue's plain reason when it has one, else close_reason."""
    return trip.reason or trip.close_reason or ""


def _live_view(trip, measured_slip: Optional[float], fee_bps: Optional[float]) -> Dict:
    """The live side of one trade. ``fees_off`` is what was taken off ``pnl`` to get ``r`` (money, 0
    when the result had every fee). None means the row does not say: ``r`` is then as recorded,
    and ``r_if_fees_missing`` is what it would be if the engine had worked it out."""
    off = fees_missing(trip, fee_bps)
    # with nothing to take off, not knowing makes no difference
    unknown = trip.pnl_fees is None and trip.pnl is not None and off > 0
    lr = live_r(trip.entry, trip.initial_stop, trip.qty, trip.pnl, 0.0 if unknown else off)
    return {"fees_off": None if unknown else round(off, 6),
            "r_if_fees_missing": (live_r(trip.entry, trip.initial_stop, trip.qty, trip.pnl, off)
                                  if unknown else lr),
            "entry": trip.entry, "exit": trip.exit, "expected_price": trip.expected_price,
            "pnl": trip.pnl, "r": lr, "qty": trip.qty,
            "exit_reason": trip.close_reason or trip.reason, "reason_estimated": trip.reason_estimated,
            "opened_at": trip.opened_at, "closed_at": trip.closed_at,
            "connection": trip.connection, "measured_slip_bps": measured_slip}


def _exit_note(trip, bt: dict) -> Optional[str]:
    """When the live trade ended on something the replay did not model: a target the strategy
    did not set, or a close made by hand or outside the desk (item 10)."""
    raw = (trip.close_reason or "").lower()
    if any(w in raw for w in ("elsewhere", "manual", "by hand", "external", "system")):
        return "closed by hand or outside the desk, not a strategy exit"
    live_fam = exit_family(trip.close_reason or trip.reason)
    bt_fam = exit_family(bt.get("exit_reason"))
    if live_fam == "target" and bt_fam != "target":
        return "live ended on a target the replay did not model"
    return None


def _r2(x: float) -> str:
    """R to two decimals, zero shown as 0.00R, never 0R."""
    return f"{x:.2f}R"


#: Which door a signal stopped at, by the journal event that recorded it. The event says who
#: decided; the wording of a reason does not ("6 positions are already open" is this desk's own
#: limit, "position closed" could be the venue's), so it is never guessed from the text alone.
_EVENT_BUCKET = {"rejected": "stopped by your limits", "skipped": "skipped before the order",
                 "failed": "the venue refused the order", "nofill": "the order did not fill",
                 "open_not_filled": "the order did not fill", "approval_expired": "an approval lapsed",
                 "approvals_cancelled": "an approval lapsed"}


def _miss_bucket(reason: str, event: Optional[str] = None) -> str:
    """A miss folded to one short category: by its journal ``event`` first, then a few reasons
    worth telling apart. A reason is NEVER returned as its own bucket (raw venue text leaked that
    way before), and one with no event and no known words is "another reason", not blamed on
    anyone."""
    r = (reason or "").lower()
    if "no record" in r:
        return "no record of why"
    if "saw no signal" in r:
        return "live saw no signal there"
    if "kill switch" in r:
        return "the kill switch was on"
    if event != "rejected" and ("rate limit" in r or "rate-limit" in r or "429" in r or "too many" in r):
        return "the venue's rate limit"
    if event == "skipped" and "no fill" in r:
        return "the order did not fill"
    if event == "skipped" and ("pause" in r or "limit" in r):
        return "stopped by your limits"
    if event == "rejected" and "already has a position" in r:
        return "the market already had a position"
    if event == "rejected" and "minimum" in r:
        return "the trade was too small"
    return _EVENT_BUCKET.get(event or "", "another reason")


def _bucket_counts(misses: List[dict]) -> List[Tuple[str, int]]:
    """Miss reasons counted by bucket, most common first."""
    cats: Dict[str, int] = {}
    for m in misses:
        b = _miss_bucket(m.get("reason", ""), m.get("event"))
        cats[b] = cats.get(b, 0) + 1
    return sorted(cats.items(), key=lambda kv: (-kv[1], kv[0]))


def _miss_summary(misses: List[dict]) -> str:
    cats = _bucket_counts(misses)
    n = len(misses)
    if len(cats) == 1:
        label, _ = cats[0]
        return f"{n} backtest trade{'s' if n != 1 else ''} missed: {label}."
    return f"{n} missed: " + ", ".join(f"{v} {k}" for k, v in cats) + "."


def compare_pair(trips: List, bt_result: Dict, candles: List[dict], *,
                 costs: Dict, strategy: str, symbol: str, connection: Optional[str],
                 timeframe: str, since: Optional[int] = None,
                 off_intervals: Optional[List[Tuple[int, Optional[int]]]] = None,
                 kill_intervals: Optional[List[Tuple[int, Optional[int]]]] = None,
                 reason_for: Optional[Callable[[str], Optional[str]]] = None,
                 signal_close: Optional[Callable[[int], Optional[float]]] = None,
                 saw_signal: Optional[Callable[[int, str], Optional[bool]]] = None,
                 open_positions: Optional[List[dict]] = None,
                 data_source: str = "", coverage: Optional[Dict] = None,
                 prices_from_venue: bool = True, window_note: Optional[str] = None) -> Dict:
    """Line the live trips of one (strategy, symbol, connection) up against a backtest result.

    ``trips`` are the completed live round trips for this pair (``review.build_trips``), in any
    order. ``bt_result`` is a ``backtest.run`` result over ``candles``. All timestamps in
    seconds for live (journal ``at``/``opened_at``) and milliseconds for bars/signals, as the
    rest of the codebase keeps them. Pure given its inputs: tests pass hand-made trips and a
    real backtest result and check every number by hand."""
    off_intervals = off_intervals or []
    kill_intervals = kill_intervals or []
    bt_by_key = key_backtest(bt_result.get("trades", []), candles)
    assumed = costs.get("slippage_bps")
    first_candle_ts = int(candles[0]["ts"]) if candles else 0
    ts_list = [int(c["ts"]) for c in candles]
    ts_index = {t: i for i, t in enumerate(ts_list)}
    try:
        from .data import timeframe_ms
        bar_ms = timeframe_ms(timeframe)
    except Exception:  # noqa: BLE001
        bar_ms = None

    matched, live_only, before_prices, unparsed, measured_all = [], [], [], [], []
    seen_keys = set()
    for trip in sorted(trips, key=lambda t: (t.opened_at or 0)):
        parsed = parse_signal(trip.signal)
        slip = worse_bps(trip.entry, trip.expected_price, trip.side) if trip.side else None
        measured_all.append(slip)
        view = _live_view(trip, slip, costs.get("fee_bps"))
        lr = view["r"]
        if parsed is None:
            unparsed.append({"signal_bar_ts": None, "side": trip.side,
                             "live": view,
                             "why": "this live trade carries no signal id, so it cannot be matched"})
            continue
        bar_ts, side = parsed
        # A live trade whose signal bar is earlier than the candles on hand cannot be replayed.
        if bar_ts < first_candle_ts:
            before_prices.append({"signal_bar_ts": bar_ts, "side": side, "live": view})
            continue
        key = (side, bar_ts)
        bt = bt_by_key.get(key)
        if bt is None:
            live_only.append({"signal_bar_ts": bar_ts, "side": side,
                              "live": view,
                              "why": "the backtest did not take this trade", "late_note": None})
            continue
        seen_keys.add(key)
        backtest_open = bt.get("exit_reason") == "end"   # the sim still holds its side
        ediff = worse_bps(trip.entry, bt.get("entry"), side)
        delay = None
        if signal_close is not None and trip.expected_price is not None:
            sc = signal_close(bar_ts)
            delay = worse_bps(trip.expected_price, sc, side) if sc else None
        r_gap = (round(lr - bt["r"], 4) if (not backtest_open and lr is not None
                                            and bt.get("r") is not None) else None)
        exit_match = (None if backtest_open else
                      exit_family(trip.close_reason or trip.reason) == exit_family(bt.get("exit_reason")))
        matched.append({"signal_bar_ts": bar_ts, "side": side,
                        "live": view, "backtest": _bt_view(bt),
                        "entry_diff_bps": ediff, "delay_bps": delay, "r_gap": r_gap,
                        "live_exit": _live_exit(trip), "backtest_exit": bt.get("exit_reason"),
                        "exit_match": exit_match, "backtest_open": backtest_open,
                        "exit_note": _exit_note(trip, bt), "cross_venue": not prices_from_venue})

    # Positions still open live. Use the position's own signal id; never average it in.
    open_rows = []
    for p in open_positions or []:
        parsed = parse_signal(p.get("signal"))
        row = {"side": p.get("side"), "entry": p.get("entry"), "qty": p.get("qty"),
               "opened_at": p.get("opened_at"), "connection": p.get("connection"),
               "symbol": (p.get("symbol") or "").upper(), "signal_bar_ts": None}
        if parsed is not None:
            bar_ts, side = parsed
            row["signal_bar_ts"], row["side"] = bar_ts, side
            bt = bt_by_key.get((side, bar_ts))
            if bt is not None:
                seen_keys.add((side, bar_ts))   # so the backtest trade is not reported a miss
                row["backtest"] = _bt_view(bt)
                row["says"] = ("still open live, and the backtest still holds it"
                               if bt.get("exit_reason") == "end"
                               else "still open live, but the backtest has already closed it")
            else:
                row["says"] = "still open live; the backtest did not take this trade"
        else:
            row["says"] = "still open live; no signal id, cannot line it up with the backtest"
        open_rows.append(row)

    # Backtest trades with no live counterpart. First fold in the ones live took one or two bars
    # late (not a separate miss and extra); then bucket the rest by when the signal bar fell.
    unmatched_bt = [(k, bt) for k, bt in sorted(bt_by_key.items(), key=lambda kv: kv[0][1])
                    if k not in seen_keys]
    near = []
    if bar_ms:
        consumed, remaining = set(), []
        for lo in live_only:
            li = ts_index.get(lo["signal_bar_ts"])
            hit = None
            if li is not None:
                for k, bt in unmatched_bt:
                    if k in consumed or k[0] != lo["side"]:
                        continue
                    bi = ts_index.get(k[1])
                    if bi is not None and 1 <= (li - bi) <= LATE_MAX_BARS:
                        hit = (k, bt, li - bi)
                        break
            if hit:
                k, bt, gap = hit
                consumed.add(k)
                noun = "candle" if gap == 1 else "candles"
                near.append({"signal_bar_ts": lo["signal_bar_ts"], "side": lo["side"],
                             "gap_bars": gap, "live": lo["live"], "backtest": _bt_view(bt),
                             "backtest_bar_ts": k[1],
                             "says": f"live entered {gap} {noun} later than this backtest trade"})
            else:
                remaining.append(lo)
        live_only = remaining
        unmatched_bt = [(k, bt) for k, bt in unmatched_bt if k not in consumed]

    misses, before_live, while_off = [], [], []
    for key, bt in unmatched_bt:
        side, bar_ts = key
        bar_s = bar_ts // 1000
        row = {"signal_bar_ts": bar_ts, "side": side, "backtest": _bt_view(bt)}
        if since is not None and bar_s < since:
            before_live.append(row)
        elif any(lo <= bar_s and (hi is None or bar_s < hi) for lo, hi in off_intervals):
            row["reason"] = "trading was switched off"
            while_off.append(row)
        elif any(lo <= bar_s and (hi is None or bar_s < hi) for lo, hi in kill_intervals):
            row["reason"] = "the kill switch was on"
            misses.append(row)
        else:
            sid = f"{strategy}:{symbol}:{bar_ts}:enter_{side}"
            reason = reason_for(sid) if reason_for else None
            if not reason and saw_signal is not None:
                # The journal has no answer. If the signal log covers this bar and holds no
                # signal for it, live simply saw none (its prices or its start can differ).
                seen = saw_signal(bar_ts, side)
                if seen is False:
                    reason = "live saw no signal there"
            row["reason"] = reason or "no record of why"
            row["event"] = getattr(reason_for, "event", lambda _sid: None)(sid)
            misses.append(row)

    # Slippage over every live trade with an order price. Entry difference over matched trades
    # (the backtest entry is known even for one it still holds). The R gap is over matched trades
    # the backtest has CLOSED only, with a 95% interval of the mean to say what luck explains.
    slip = slippage_summary(measured_all, assumed)
    ediffs = [m["entry_diff_bps"] for m in matched if m["entry_diff_bps"] is not None]
    gaps = [m["r_gap"] for m in matched if m["r_gap"] is not None]
    entry_diff = {"count": len(ediffs),
                  "avg_bps": round(sum(ediffs) / len(ediffs), 2) if ediffs else None,
                  "median_bps": round(statistics.median(ediffs), 2) if ediffs else None}
    v = _gap_verdict([m for m in matched if m["r_gap"] is not None])
    r_gap = {"count": len(gaps),
             "avg": round(sum(gaps) / len(gaps), 4) if gaps else None,
             "median": round(statistics.median(gaps), 4) if gaps else None,
             **v,
             "live_r": round(sum(m["live"]["r"] for m in matched
                                 if not m["backtest_open"] and isinstance(m["live"]["r"], (int, float)))
                             / len(gaps), 4) if gaps else None,
             "backtest_r": round(sum(m["backtest"]["r"] for m in matched
                                     if not m["backtest_open"] and isinstance(m["backtest"]["r"], (int, float)))
                                 / len(gaps), 4) if gaps else None,
             "live_money_usd": round(sum(t.pnl for t in trips
                                         if isinstance(t.pnl, (int, float))), 2)}

    # Suggest the backtest flag only on a clear, well-sampled difference above the assumption.
    suggest = None
    if slip["differs"] and slip["above_assumed"] and slip["enough"] and slip["mean_bps"] is not None:
        import math
        suggest = max(1, math.ceil(slip["mean_bps"]))

    matched_open = sum(1 for m in matched if m["backtest_open"])
    out = {
        "strategy": strategy, "symbol": symbol.upper(), "connection": connection,
        "timeframe": timeframe, "since": since, "data_source": data_source,
        "prices_from_venue": prices_from_venue, "window_note": window_note,
        "costs": {"fee_bps": costs.get("fee_bps"), "slippage_bps": assumed,
                  "assumed": costs.get("assumed"), "venue": costs.get("venue"),
                  **({"open_stop": costs["open_stop"]} if costs.get("open_stop") else {})},
        "coverage": coverage or {"complete": True},
        "counts": {"live": len(trips), "matched": len(matched), "matched_open": matched_open,
                   "live_only": len(live_only), "near": len(near), "backtest": len(bt_by_key),
                   "misses": len(misses), "before_live": len(before_live),
                   "while_off": len(while_off), "before_prices": len(before_prices),
                   "unparsed": len(unparsed), "open": len(open_rows)},
        "matched": matched, "live_only": live_only, "near_late": near, "unparsed": unparsed,
        "misses": misses,
        "not_misses": {"before_live": before_live, "while_off": while_off,
                       "before_prices": before_prices},
        "open_positions": open_rows,
        "slippage": slip, "entry_diff": entry_diff, "r_gap": r_gap,
        "suggest_slippage_bps": suggest,
    }
    out["says"] = pair_says(out)
    return out


def _gap_verdict(rows: List[Dict]) -> Dict:
    """Whether the mean R gap of these matched rows is more than luck, by a 95% interval of the mean.

    Below ``MIN_SAMPLE`` we make NO luck claim: ``within_luck`` stays null in text, colour and
    JSON, since an interval on two or three trades is not worth stating. It also stays null, with
    ``fees_decide`` true, when some rows do not record whether all fees are in their result and
    the answer turns on it."""
    def judge(gaps: List[float]) -> Tuple[Optional[List[float]], Optional[bool], Optional[int]]:
        ci = stats.mean_interval(gaps) if len(gaps) >= 2 else None
        if ci is None:
            return None, None, None
        side = 0 if ci[0] <= 0 <= ci[1] else (1 if ci[0] > 0 else -1)
        return [round(ci[0], 4), round(ci[1], 4)], side == 0, side

    gaps = [m["r_gap"] for m in rows]
    low = [round(m["r_gap"] - (m["live"]["r"] - m["live"]["r_if_fees_missing"]), 4) for m in rows]
    unknown = sum(1 for m in rows if m["live"]["fees_off"] is None)
    ci, within, side = judge(gaps)
    enough = len(gaps) >= MIN_SAMPLE
    decide = bool(enough and unknown and judge(low)[2] != side)
    return {"ci": ci, "within_luck": within if enough and not decide else None, "enough": enough,
            "fees_unknown": unknown, "fees_decide": decide,
            "avg_if_fees_missing": round(sum(low) / len(low), 4) if unknown else None}


def _fees_doubt(g: Dict) -> Optional[str]:
    """The sentence for results that do not say which fees they have, or None."""
    n = g.get("fees_unknown")
    if not n:
        return None
    return (f"{n} of these {'does' if n == 1 else 'do'} not record whether all fees are in "
            f"{'its result' if n == 1 else 'their results'}: if not, the average gap is "
            f"{round(g['avg_if_fees_missing'], 2) + 0.0:.2f}R.")


def pair_says(r: Dict) -> str:
    """One honest line, never a promise, never 'proves'. Leads with how many of the backtest's
    trades live took, then the R gap with what luck explains, then misses, extras and open
    trades. Never says live matched unless the interval supports it."""
    c = r["counts"]
    name = (f"{r['strategy']} on {r['symbol']}"
            + (f" on {r['connection']}" if r["connection"] else ""))
    closed_matched = c["matched"] - c["matched_open"]
    took, total = closed_matched + c["near"], closed_matched + c["misses"] + c["near"]
    if total == 0 and not any(c[k] for k in ("live_only", "open", "matched_open")):
        if c["before_prices"]:
            return (f"The live trades for {name} are older than the prices on hand, so there is "
                    f"nothing to compare.")
        return f"No live trades to compare yet for {name}."
    parts = [f"{took} of {total} backtest trades were taken live."]
    rg = r["r_gap"]
    if rg["count"]:
        avg = rg["avg"]
        mag = abs(avg)
        word = "below" if avg < 0 else "above"
        magtxt = _r2(mag) if mag >= 0.005 else "under 0.01R"
        n = rg["count"]
        if mag < 0.005 and not rg["enough"] and not rg.get("fees_unknown"):
            parts.append(f"Live matched the backtest result over {n} {'trade' if n == 1 else 'trades'}, "
                         f"too few to judge.")
        elif not rg["enough"]:
            parts.append(f"Live ran {magtxt} {word} the backtest per trade over {n} "
                         f"{'trade' if n == 1 else 'trades'}, too few to judge.")
        elif rg.get("fees_decide"):
            parts.append(f"Live ran {magtxt} {word} the backtest per trade as recorded, which cannot "
                         f"be judged until more trades say which fees they paid.")
        elif rg["within_luck"] and mag < 0.005 and not rg.get("fees_unknown"):
            parts.append(f"Live matched the backtest result per trade ({n} trades).")
        else:
            tail = "within what luck explains" if rg["within_luck"] else "beyond what luck explains"
            parts.append(f"Live ran {magtxt} {word} the backtest per trade, {tail}.")
        doubt = _fees_doubt(rg)
        if doubt:
            parts.append(doubt)
    if c["misses"]:
        parts.append(_miss_summary(r["misses"]))
    if c["live_only"]:
        n = c["live_only"]
        parts.append(f"{n} extra live trade{'s' if n != 1 else ''} the backtest did not take.")
    if c["near"]:
        n = c["near"]
        parts.append(f"{n} live trade{'s' if n != 1 else ''} entered a candle or two later than the backtest.")
    if c["open"]:
        n = c["open"]
        parts.append(f"{n} still open live, left out of the averages.")
    if not r.get("prices_from_venue", True):
        parts.append("Replay prices are not the venue's own, so the entry gap is a cross-venue "
                     "difference and is not judged.")
    return " ".join(parts)


# --------------------------------------------------------------------- IO / orchestration

def _off_intervals(deploy_log: List[dict], trade_log: List[dict], strategy: str, symbol: str,
                   venue: Optional[str]) -> List[Tuple[int, Optional[int]]]:
    """Stretches of seconds during which this pair was switched off, read from TWO journals and
    merged: the deployment journal's ``stopped`` / ``live`` / ``removed`` events, and the
    ``trade_settings`` rows the page and the trade command write to ``trades.jsonl`` (``mode``
    ``off`` opens an off stretch, ``ask`` or ``auto`` closes it). A ``trade_settings`` row with
    no connection applies to the pair. ``removed`` opens a stretch that never closes (None)."""
    events: List[Tuple[int, bool]] = []   # (at, is_off)
    for r in deploy_log:
        if (r.get("event") == "deployment" and r.get("strategy") == strategy
                and (r.get("symbol") or "").upper() == symbol.upper()
                and (venue is None or r.get("venue") == venue)):
            kind = r.get("event_kind")
            if kind in ("stopped", "removed"):
                events.append((int(r.get("at", 0)), True))
            elif kind == "live":
                events.append((int(r.get("at", 0)), False))
    for r in trade_log:
        if (r.get("event") == "trade_settings" and r.get("strategy") == strategy
                and (r.get("symbol") or "").upper() == symbol.upper()
                and (not r.get("connection") or venue is None or r.get("connection") == venue)):
            events.append((int(r.get("at", 0)), (r.get("mode") == "off")))
    intervals: List[Tuple[int, Optional[int]]] = []
    off_since: Optional[int] = None
    for at, is_off in sorted(events, key=lambda e: e[0]):
        if is_off and off_since is None:
            off_since = at
        elif not is_off and off_since is not None:
            intervals.append((off_since, at))
            off_since = None
    if off_since is not None:
        intervals.append((off_since, None))
    return intervals


def _kill_intervals(trade_log: List[dict]) -> List[Tuple[int, Optional[int]]]:
    """Stretches of seconds during which the kill switch was on, from ``kill_switch`` rows."""
    intervals: List[Tuple[int, Optional[int]]] = []
    on_since: Optional[int] = None
    for e in sorted(trade_log, key=lambda r: r.get("at", 0)):
        if e.get("event") != "kill_switch":
            continue
        if e.get("on") and on_since is None:
            on_since = int(e.get("at", 0))
        elif not e.get("on") and on_since is not None:
            intervals.append((on_since, int(e.get("at", 0))))
            on_since = None
    if on_since is not None:
        intervals.append((on_since, None))
    return intervals


def _plain_error(text) -> str:
    """The human-readable message out of a raw server error such as
    ``X POST /orders failed (422): {"error":"price too far"}`` - never any JSON. Tolerant of a
    cut-off body (no closing brace, or cut inside a later field): it pulls the ``error`` or
    ``message`` value out by itself, and if nothing readable is left says the venue refused the
    order. No brace ever reaches the result."""
    txt = str(text or "")
    m = re.search(r'"(?:error|message|msg|detail)"\s*:\s*"((?:[^"\\]|\\.)*)"', txt)
    if m:
        try:
            val = json.loads('"' + m.group(1) + '"')
        except Exception:  # noqa: BLE001
            val = m.group(1)
        val = val.strip()
        if val:
            return val[:140]
    m = re.search(r"\)\s*:\s*([^{}]+)$", txt)
    if m:
        seg = m.group(1).strip()
        if seg and '"' not in seg:
            return seg[:140]
    cleaned = re.sub(r"[{}\"]", "", txt).strip()
    if cleaned and ":" not in cleaned and len(cleaned) <= 140:
        return cleaned
    return "the venue refused the order"


def _reason_text(e: dict) -> str:
    """The plain reason a single journal row gives for not trading a signal. ``rejected`` rows
    carry ``reasons`` (a list); ``failed`` rows carry a raw ``error``; others a plain ``reason``."""
    reasons = e.get("reasons")
    if isinstance(reasons, (list, tuple)) and reasons:
        return "; ".join(str(x) for x in reasons)[:140]
    if e.get("reason"):
        return str(e["reason"])
    if e.get("error"):
        return _plain_error(e["error"])
    return {"rejected": "over your limits", "nofill": "no fill", "failed": "the venue refused the order",
            "approval_expired": "the approval lapsed",
            "approvals_cancelled": "the approval was cancelled",
            "open_not_filled": "the order did not fill"}.get(e.get("event"), e.get("event") or "")


def _reason_index(trade_log: List[dict]) -> Callable[[str], Optional[str]]:
    """A lookup from a signal id to the plain reason the journal last recorded for NOT trading
    it (skipped, rejected with its ``reasons`` list, a failed order's message, an expired or
    cancelled approval, a provisional order that did not fill). ``.event`` on it gives the journal
    event of that row."""
    by_sig: Dict[str, str] = {}
    event: Dict[str, str] = {}
    for e in sorted(trade_log, key=lambda r: r.get("at", 0)):
        if e.get("event") in _MISS_EVENTS and isinstance(e.get("signal"), str):
            by_sig[e["signal"]] = _reason_text(e)
            event[e["signal"]] = e["event"]

    def reason_for(sid: str) -> Optional[str]:
        return by_sig.get(sid)
    reason_for.event = event.get   # type: ignore[attr-defined]  # who decided, for the groups
    return reason_for


def pairs_with_live_trades(trips: List) -> List[Tuple[str, str, Optional[str]]]:
    """Distinct ``(strategy, symbol, connection)`` that have at least one completed live
    round trip, sorted."""
    seen = {(t.strategy, (t.symbol or "").upper(), t.connection) for t in trips
            if t.strategy and t.symbol}
    return sorted(seen, key=lambda k: (k[0], k[1], k[2] or ""))


def _prices_from_venue(s_data: Optional[str], conn: Optional[str]) -> bool:
    """Whether the replay prices are the venue the orders went to. Decided from the trades'
    connection against the candle source, NOT from the pair's current trade entry, so it does
    not flip when trading is switched off. An offline source (csv, file, url) is the backtest's
    own data, not a venue-vs-venue mismatch, so it does not count as cross-venue."""
    if not s_data or not conn:
        return True
    low = str(s_data).lower()
    if low.startswith(("csv:", "file:", "http://", "https://")) or "/" in s_data or "\\" in s_data:
        return True
    return s_data == conn


def _signal_seen_index(signal_rows: List[dict], strat: str, sym: str):
    """A lookup over ``signals.jsonl`` for one pair: did live log an enter signal at a bar? Returns
    True (an enter signal is on record for that bar and side), False (the log covers that bar's
    time but has no enter signal for it) or None (the bar is outside the log's span, so we cannot
    say). Bounded by the first and last bar the log holds for the pair, so an old gap is not
    called 'saw no signal'."""
    bars, enters = [], set()
    for e in signal_rows:
        if e.get("strategy") != strat or (e.get("symbol") or "").upper() != sym.upper():
            continue
        bt = e.get("bar_ts")
        if not isinstance(bt, int) or isinstance(bt, bool):
            continue
        bars.append(bt)
        sd = {"enter_long": "long", "enter_short": "short"}.get(e.get("action") or "")
        if sd:
            enters.add((bt, sd))
    if not bars:
        return lambda bar_ts, side: None
    lo, hi = min(bars), max(bars)

    def check(bar_ts: int, side: str) -> Optional[bool]:
        if bar_ts < lo or bar_ts > hi:
            return None
        return (bar_ts, side) in enters
    return check


def report(cfg: Dict, strategy: Optional[str] = None, symbol: Optional[str] = None,
           connection: Optional[str] = None, *,
           candles_for: Optional[Callable] = None, trade_log: Optional[List[dict]] = None,
           deploy_log: Optional[List[dict]] = None, signal_log: Optional[List[dict]] = None,
           positions: Optional[Dict] = None, now: Optional[float] = None) -> Dict:
    """Live vs backtest for every pair that has live trades, or just the ones the arguments
    name. Replays run one after another and reuse the shared candle cache; nothing here holds a
    trading lock. Returns ``{"pairs": [...], "overall": {...}, "says": "..."}``."""
    from . import backtest, costs as costs_mod, deployments, exits, review, spec, state, trader

    home = state.home()
    trade_log = review._trade_log(home) if trade_log is None else trade_log
    deploy_log = review._plain_journal(home) if deploy_log is None else deploy_log
    signal_log = review._signal_log(home) if signal_log is None else signal_log
    if positions is None:
        positions = state.read_json(trader.POSITIONS, {})
    all_trips = review.build_trips(trade_log)
    reason_for = _reason_index(trade_log)

    if candles_for is None:
        def candles_for(strat: str, sym: str, s) -> List[dict]:  # noqa: ANN001
            from . import paper
            return paper._candles_for(s, strat, sym, cfg)

    want = pairs_with_live_trades(all_trips)
    if strategy is not None:
        want = [p for p in want if p[0] == strategy]
    if symbol is not None:
        want = [p for p in want if p[1] == symbol.upper()]
    if connection is not None:
        want = [p for p in want if p[2] == connection]

    pairs = []
    for strat, sym, conn in want:
        trips = [t for t in all_trips if t.strategy == strat
                 and (t.symbol or "").upper() == sym and t.connection == conn]
        try:
            s = spec.get(strat)
        except spec.SpecError as e:
            pairs.append({"strategy": strat, "symbol": sym, "connection": conn,
                          "error": f"the {strat} strategy folder no longer exists, so its backtest "
                                   f"cannot be replayed ({e}). Re-create the strategy to compare, or "
                                   f"discard its deployment.",
                          "says": f"{strat} on {sym}: the strategy folder is gone, nothing to replay. "
                                  f"Re-create it or discard the deployment."})
            continue
        try:
            pairs.append(_one_pair(cfg, s, strat, sym, conn, trips, positions, deploy_log,
                                   trade_log, signal_log, reason_for, candles_for, backtest,
                                   costs_mod, deployments, exits, now))
        except Exception as e:  # noqa: BLE001 - one unreachable market must not hide the rest
            pairs.append({"strategy": strat, "symbol": sym, "connection": conn,
                          "error": f"{certs.brief(e)}. Check the market's candle source is reachable and reaches "
                                   f"back to the first live trade, then try again.",
                          "says": f"{strat} on {sym}: could not replay ({certs.brief(e)}). Check the candle "
                                  f"source and try again."})

    overall = _overall(pairs)
    says = pairs[0]["says"] if len(pairs) == 1 else overall["says"]
    return {"pairs": pairs, "overall": overall, "says": says}


def _one_pair(cfg, s, strat, sym, conn, trips, positions, deploy_log, trade_log, signal_log,
              reason_for, candles_for, backtest, costs_mod, deployments, exits, now) -> Dict:
    from . import versions
    row = versions.row_for(strat, sym, "live", conn)
    if row and row.get("fingerprint"):   # what trades is the row's locked copy, not the files
        s = versions.for_row(row, cfg)["strategy"] or s
    tf = s.timeframe
    costs = costs_mod.charge(cfg, strat, sym, venue=conn)
    rules = exits.effective(s, cfg)
    candles = candles_for(strat, sym, s)
    if not candles or len(candles) < 50:
        raise ValueError("not enough candle history on hand to replay the backtest")
    first_candle_ts = int(candles[0]["ts"])

    # The live window: when the deployment first went live, OR the first live trade if that is
    # earlier (a restarted deployment carries a newer ``since``). Starting the replay at the
    # earlier of the two means a signal missed between going live and the first trade still
    # shows as a miss, not as warm-up. ``off`` are the stretches it was switched off (from the
    # deployment journal AND the trade_settings rows); ``kill`` the stretches the kill was on.
    deps = [d for d in deployments.for_strategy(strat, sym)
            if d.get("mode") == "live" and (conn is None or d.get("venue") == conn)]
    since = min((d.get("since") for d in deps if d.get("since") is not None), default=None)
    off = _off_intervals(deploy_log, trade_log, strat, sym, conn)
    kill = _kill_intervals(trade_log)

    bars = sorted(p[0] for p in (parse_signal(t.signal) for t in trips) if p)
    first_trade_bar = bars[0] if bars else first_candle_ts
    since_ms = since * 1000 if since is not None else None
    window_note = None
    if since_ms is None:
        # No live deployment on record now. Infer the window from the live trades so that the
        # off stretches do not swallow everything silently.
        eff_since = first_trade_bar // 1000 if bars else None
        if bars:
            window_note = ("no live deployment is on record for this pair now, so the window is "
                           "taken from the live trades themselves")
    else:
        eff_since = since if not bars else min(since, first_trade_bar // 1000)
        if bars and since_ms > first_trade_bar:
            window_note = ("the deployment's start time is newer than the first live trade, "
                           "probably a restart; the window begins at the first live trade")

    want_from = first_trade_bar if since_ms is None else min(first_trade_bar, since_ms)
    covered_from = max(want_from, first_candle_ts)
    complete = first_candle_ts <= want_from
    coverage = {"complete": complete, "covered_from_ts": covered_from,
                "requested_from_ts": want_from, "candles_from_ts": first_candle_ts,
                "candles_to_ts": int(candles[-1]["ts"])}
    if not complete:
        coverage["says"] = ("the candle history on hand starts after the first live trade, so "
                            "the replay covers only the live trades from the covered date on; "
                            "the earlier ones are listed but cannot be matched")
    from . import paper, sessions
    try:
        price_source = paper._source_for(s, strat, sym, cfg)
    except Exception:  # noqa: BLE001 - it names the prices and their market's hours, nothing more
        price_source = None
    # a stop at the US open costs what it costs in a backtest (sessions.py); nothing for other markets
    open_stop = sessions.open_stop_shown(cfg, price_source, sym, s.timeframe)
    bt_result = backtest.run(s, candles, fee_bps=costs["fee_bps"], slippage_bps=costs["slippage_bps"],
                             oos_fraction=0.0, trade_from_ts=covered_from, exits=rules,
                             entry_gate=events.gate_on_record(s, sym), open_stop=open_stop)
    if open_stop:
        costs = {**costs, "open_stop": bt_result["costs"]["open_stop"]}

    close_by_ts = {int(c["ts"]): c.get("close") for c in candles}
    data_source = paper._source_label(price_source)
    prices_from_venue = _prices_from_venue(getattr(s, "data", None), conn)
    saw_signal = _signal_seen_index(signal_log or [], strat, sym)

    open_here = [{"symbol": p.get("symbol"), "side": p.get("side"), "entry": p.get("entry"),
                  "qty": p.get("qty"), "opened_at": p.get("opened_at"), "signal": p.get("signal"),
                  "connection": p.get("connection")}
                 for p in positions.values()
                 if p.get("strategy") == strat and (p.get("symbol") or "").upper() == sym
                 and (conn is None or p.get("connection") == conn)]

    return compare_pair(
        trips, bt_result, candles, costs=costs, strategy=strat, symbol=sym, connection=conn,
        timeframe=tf, since=eff_since, off_intervals=off, kill_intervals=kill,
        reason_for=reason_for, signal_close=lambda bar_ts: close_by_ts.get(int(bar_ts)),
        saw_signal=saw_signal, open_positions=open_here, data_source=data_source,
        coverage=coverage, prices_from_venue=prices_from_venue, window_note=window_note)


def _overall(pairs: List[Dict]) -> Dict:
    """The totals over every pair, the single most useful read: how many of the backtest's trades
    live took, the mean live and backtest R over the finished trades with both results, the mean
    gap with its 95% interval and whether that is enough to judge, and the misses by bucket, most
    common first. ``says`` is one honest line. Errored pairs are left out of the numbers."""
    good = [p for p in pairs if "error" not in p]
    out: Dict = {"pairs": len(pairs), "errors": len(pairs) - len(good)}
    if not good:
        out["says"] = ("No strategy has traded live yet, so there is nothing to check against the "
                       "backtest.") if not pairs else "No pair could be replayed."
        return out
    took = total = 0
    rows: List[dict] = []
    live_rs: List[float] = []
    bt_rs: List[float] = []
    all_misses: List[dict] = []
    for p in good:
        c = p["counts"]
        closed_matched = c["matched"] - c["matched_open"]
        took += closed_matched + c["near"]
        total += closed_matched + c["misses"] + c["near"]
        all_misses.extend(p.get("misses", []))
        for m in p.get("matched", []):
            if m["backtest_open"] or m["r_gap"] is None:
                continue
            rows.append(m)
            if isinstance(m["live"]["r"], (int, float)):
                live_rs.append(m["live"]["r"])
            if isinstance(m["backtest"]["r"], (int, float)):
                bt_rs.append(m["backtest"]["r"])
    both = len(rows)
    v = _gap_verdict(rows)
    out.update({
        "taken": took, "total": total, "both": both,
        "mean_live_r": round(sum(live_rs) / len(live_rs), 4) if live_rs else None,
        "mean_backtest_r": round(sum(bt_rs) / len(bt_rs), 4) if bt_rs else None,
        "mean_gap": round(sum(m["r_gap"] for m in rows) / both, 4) if both else None,
        "gap_ci": v.pop("ci"), **v,
        "misses": [{"bucket": b, "count": n} for b, n in _bucket_counts(all_misses)],
    })
    out["says"] = _overall_line(out)
    return out


def _overall_line(o: Dict) -> str:
    parts = [f"{o['taken']} of {o['total']} backtest trades were taken live."]
    if o["both"]:
        verdict = ("too few to judge the difference" if not o["enough"]
                   else "the difference cannot be judged" if o["fees_decide"]
                   else "no difference beyond luck" if o["within_luck"]
                   else "a difference beyond luck")
        parts.append(f"Over {o['both']} finished trade{'s' if o['both'] != 1 else ''} live averaged "
                     f"{o['mean_live_r']:.2f}R and the backtest {o['mean_backtest_r']:.2f}R: {verdict}.")
        doubt = _fees_doubt(o)
        if doubt:
            parts.append(doubt)
    if o["misses"]:
        top = o["misses"][:3]
        parts.append("Most misses: " + ", ".join(f"{m['count']} {m['bucket']}" for m in top) + ".")
    return " ".join(parts)
