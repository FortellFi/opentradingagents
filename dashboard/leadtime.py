"""How long a live trade takes from the signal to the order, and what that delay costs.

A backtest fills at the candle close. Live, time passes first: the candle has to arrive and
the strategy has to decide (your computer), a person may have to approve (waiting for you),
and the venue has to answer (the exchange). This module reads the timing marks the live engine
writes on each entry and signal exit (``trader._open`` / ``trader._finalize_close``) and turns
them into three plain buckets, plus how far price moved from the signal price to the fill.

Two clocks, kept apart on purpose:

* **Wall time** is used only for the two marks that are events in the world: the candle close
  and the moment the decision was made. A difference of two wall times can go backwards if the
  computer's clock is corrected, so every wall-derived leg is clamped: a negative difference is
  not a duration, it is *unknown* (``None``).
* **Monotonic time** (``time.perf_counter``) measures the legs that happen inside the live
  process: preparing and sending the order, and the venue round trip. These are stored already
  reduced to a number of seconds, never as a raw clock reading, so they stay meaningful even
  after the process restarts.

Time a person spent deciding (waiting for you) is never folded into the machine's time.

Nothing here touches a venue, a key or the order path. It only reads what was already written.
"""
import math
from typing import Dict, List, Optional, Tuple

#: Below this many timed trades the numbers are too noisy to trust, so the summary says so
#: instead of naming a figure. "A handful."
MIN_TRADES = 5


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _num(x) -> Optional[float]:
    return float(x) if _finite(x) else None


def _count(x) -> int:
    n = _num(x)
    return int(n) if n is not None and n > 0 else 0


def _wall_leg(later, earlier) -> Optional[float]:
    """A duration between two wall-clock marks, or ``None`` when it cannot be one: a mark is
    missing, or the clock moved back between them so the difference is negative. A negative
    difference is never shown as a duration (it is a corrected clock, not time that passed)."""
    a, b = _num(later), _num(earlier)
    if a is None or b is None:
        return None
    d = a - b
    return d if d >= 0 else None


def _mono_leg(x) -> Optional[float]:
    """A stored in-process leg (already a number of seconds). Clamped the same way: a value
    that is not a real, non-negative number counts as unknown."""
    d = _num(x)
    if d is None or d < 0:
        return None
    return d


def buckets(row: Dict) -> Optional[Dict]:
    """The three delay buckets and the price move for one entry or signal-exit row, or ``None``
    when the row carries no timing marks (an old row, or a close the engine did not drive from a
    signal, such as a stop hit at the venue). Every value may itself be ``None`` (unknown).

    Buckets, all in seconds:

    * ``machine`` ("your computer"): the candle arriving and the decision being made, plus
      preparing and sending the order. Unknown when the wall leg from the candle to the decision
      cannot be trusted (a clock that moved back).
    * ``waiting`` ("waiting for you"): a person deciding on an approval. Present only when an
      approval was answered; never mixed into ``machine``.
    * ``exchange`` ("the exchange"): the round trip of the order that filled.
    * ``total``: the three together, or ``None`` if any needed part is unknown.

    Price move (entry rows only): ``move_pct`` is how far the fill landed from the signal's own
    price (``signal_price``, where a backtest fills; not the position's ``expected_price``, which
    is read just before the order goes out and so leaves the delay's cost out),
    signed so that a positive number is *against* you (you paid worse) and a negative one is in
    your favour. ``against`` is ``True``/``False``/``None`` to match.
    """
    t = row.get("timing")
    if not isinstance(t, dict):
        return None

    candle_wait = _wall_leg(t.get("decided"), t.get("candle_close"))
    place = _mono_leg(t.get("place_s"))
    exchange = _mono_leg(t.get("venue_s"))

    # "your computer": the candle-to-decision wall leg plus the in-process placing leg. If the
    # wall leg is untrustworthy (clock moved back) we do not assert a machine total at all.
    if candle_wait is None or place is None:
        machine = None
    else:
        machine = round(candle_wait + place, 3)

    has_approval = ("wait_asked" in t) or ("wait_given" in t)
    waiting = _wall_leg(t.get("wait_given"), t.get("wait_asked")) if has_approval else None
    if waiting is not None:
        waiting = round(waiting, 3)

    if exchange is not None:
        exchange = round(exchange, 3)

    parts: List[Optional[float]] = [machine, exchange]
    if has_approval:
        parts.append(waiting)
    total = round(sum(parts), 3) if all(p is not None for p in parts) else None

    move_pct, against = None, None
    if row.get("event") == "opened":
        expected, entry = _num(t.get("signal_price")), _num(row.get("entry"))
        if expected is not None and entry is not None and expected > 0:
            raw = (entry - expected) / expected * 100.0
            signed = raw if row.get("side") == "long" else -raw
            move_pct = round(signed, 4)
            against = move_pct > 0 if move_pct != 0 else None

    return {
        "kind": "entry" if row.get("event") == "opened" else "exit",
        "machine": machine, "waiting": waiting, "exchange": exchange, "total": total,
        "retries": _count(t.get("retries")),
        "move_pct": move_pct, "against": against,
    }


def _median(xs: List[float]) -> Optional[float]:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    mid = n // 2
    return xs[mid] if n % 2 else (xs[mid - 1] + xs[mid]) / 2.0


def _stat(values: List[Optional[float]], ndigits: int = 2) -> Dict:
    """Middle value, slowest and how many were known, for one bucket across trades."""
    known = [v for v in values if v is not None]
    med = _median(known)
    return {
        "median": round(med, ndigits) if med is not None else None,
        "slowest": round(max(known), ndigits) if known else None,
        "n": len(known),
    }


def _group(rows: List[Dict]) -> Dict:
    """The buckets, price move and counts for one set of timed rows."""
    machine = [r["machine"] for r in rows]
    waiting = [r["waiting"] for r in rows if r["waiting"] is not None]
    exchange = [r["exchange"] for r in rows]
    total = [r["total"] for r in rows]
    moves = [r["move_pct"] for r in rows if r["kind"] == "entry" and r["move_pct"] is not None]
    against_n = sum(1 for m in moves if m > 0)
    retried = sum(1 for r in rows if r["retries"] > 0)
    n = len(rows)
    return {
        "trades": n,
        "entries": sum(1 for r in rows if r["kind"] == "entry"),
        "exits": sum(1 for r in rows if r["kind"] == "exit"),
        "too_few": n < MIN_TRADES,
        "your_computer": _stat(machine),
        "waiting_for_you": _stat(waiting),
        "the_exchange": _stat(exchange),
        "total": _stat(total),
        "price_move_pct": {
            "median": round(_median(moves), 4) if moves else None,
            "worst_against": round(max(moves), 4) if moves else None,
            "n": len(moves), "against": against_n, "for_you": sum(1 for m in moves if m < 0),
        },
        "retried": retried,
    }


def _pct(x: Optional[float]) -> str:
    return "unknown" if x is None else f"{x:.2f}%"


def _secs(x: Optional[float]) -> str:
    return "unknown" if x is None else (f"{x:.1f}s" if x < 60 else f"{x / 60:.1f} min")


def _says(g: Dict, label: str) -> str:
    if g["trades"] == 0:
        return "No live trades with timing yet."
    head = f"{g['trades']} live trade{'s' if g['trades'] != 1 else ''}"
    if label:
        head += f" for {label}"
    if g["too_few"]:
        return f"{head}: too few to judge (need at least {MIN_TRADES})."
    tot, comp, exch = g["total"], g["your_computer"], g["the_exchange"]
    detail = f"your computer {_secs(comp['median'])}, the exchange {_secs(exch['median'])}"
    if g["waiting_for_you"]["n"]:
        detail += f", waiting for you {_secs(g['waiting_for_you']['median'])} on {g['waiting_for_you']['n']} of them"
    sentences = [f"{head}: typically {_secs(tot['median'])} from signal to fill ({detail})"]
    if tot["slowest"] is not None:
        sentences.append(f"Slowest {_secs(tot['slowest'])}")
    pm = g["price_move_pct"]
    if pm["median"] is not None:
        side = " against you" if pm["median"] > 0 else " in your favour" if pm["median"] < 0 else ""
        sentences.append(f"Price typically moved {_pct(abs(pm['median']))}{side} on the way in")
    return ". ".join(sentences) + "."


def summary(rows: List[Dict], strategy: Optional[str] = None, symbol: Optional[str] = None) -> Dict:
    """Read every entry and signal-exit that carries timing marks, and return the delay summary
    overall and for each strategy and market. ``strategy`` and ``symbol`` narrow it (case kept
    for the strategy name, upper-cased for the symbol, as the journal stores them).

    Read-only: no venue call, no order, no clock set."""
    want_sym = symbol.upper() if symbol else None
    timed: List[Tuple[str, str, Dict]] = []
    for r in rows:
        if r.get("event") not in ("opened", "closed"):
            continue
        b = buckets(r)
        if b is None:
            continue
        strat, sym = r.get("strategy") or "?", (r.get("symbol") or "?").upper()
        if strategy is not None and strat != strategy:
            continue
        if want_sym is not None and sym != want_sym:
            continue
        timed.append((strat, sym, b))

    overall = _group([b for _, _, b in timed])
    per: Dict[str, Dict] = {}
    for strat, sym, b in timed:
        per.setdefault(f"{strat} / {sym}", []).append(b)
    by_market = {k: {**_group(v), "says": _says(_group(v), k)} for k, v in sorted(per.items())}

    label = " / ".join(x for x in (strategy, want_sym) if x)
    return {
        "min_trades": MIN_TRADES,
        "filter": {"strategy": strategy, "symbol": want_sym} if (strategy or want_sym) else None,
        "overall": overall,
        "by_market": by_market,
        "says": _says(overall, label),
    }
