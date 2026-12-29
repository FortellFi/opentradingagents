"""The user's own slippage on a venue, measured from the fills the trade journal recorded.

A fill counts only where the price it was meant to fill at is known:

* an entry: ``entry`` against ``expected_price`` on its ``opened`` row;
* a stop exit: ``exit`` against the stop the trade opened with, when the close says the stop
  was hit, the price is a fill and not the app's estimate, and the exit sits within ``LABEL_TOLERANCE`` of the entry-to-stop distance of it
  (the same test the trader labels a close with). A close far from the stop was something
  else (an account closing everything, a stop moved), and its price says nothing about how a
  stop fills, so it is left out and counted as left out;
  A stop that filled in the candle that holds the open of the real market behind a 24/7 stock is left
  out too, and counted apart (``left_out_at_open``): a test charges that jump on its own
  (``sessions.open_stop``), so in this mean it would be charged a second time, and on every stop;
* a target exit: the same against the target.

Each is signed so positive is worse for the user (a higher buy, a lower sell), in bps of the
meant price. Exits on a signal have no meant price on record and are not counted.

The measured mean replaces the venue's usual slippage only from ``ENOUGH`` fills of that kind
on (see ``use``), and the result always says which number it charged and why. A mean below 0 (fills
better than asked) is charged as 0: a test never counts on luck. Fills on a testnet are left out, and
so is a journal row that cannot be read.
"""
from __future__ import annotations

import json
import math
import statistics
from typing import Dict, Iterable, List, Optional

from . import state

#: Fills of one kind needed before their mean replaces the venue's usual slippage. When single fills
#: spread by about 9 bps, 30 of them pin the mean to about +/- 3 bps (95%); with fewer, one bad fill
#: moves the mean more than the assumption it would replace.
ENOUGH = 30
#: As in trader.LABEL_TOLERANCE: a stop or target exit within this share of the entry-to-stop
#: distance of that level is a fill of that order.
LABEL_TOLERANCE = 0.25
JOURNAL = "trades.jsonl"


def _rows(path=None) -> List[Dict]:
    p = path or (state.home() / JOURNAL)
    out = []
    try:
        with open(p) as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    out.append(row)
    except OSError:
        return []
    return out


def _price(v) -> Optional[float]:
    """A price from a journal row, or None when it is missing or no number."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def _bps(side: str, fill: float, meant: float, entry: bool) -> float:
    d = 1 if side == "long" else -1
    return (fill - meant) / meant * 10_000 * (d if entry else -d)


def _block(vals: List[float]) -> Dict:
    out: Dict = {"count": len(vals), "median_bps": None, "mean_bps": None, "enough": len(vals) >= ENOUGH}
    if vals:
        out["median_bps"] = round(statistics.median(vals), 2)
        out["mean_bps"] = round(sum(vals) / len(vals), 2)
    return out


def _at_open(o: Dict, c: Dict, venue: Optional[str]) -> bool:
    """Did this close fill in the candle that holds the open of the real market behind it, so that a
    backtest charges it the open stop cost? False for a market with no hours, and for a row with no
    time or timeframe."""
    from . import data, sessions
    try:
        bar = data.timeframe_ms(o["timeframe"])
        start = int(float(c["at"]) * 1000) // bar * bar
        cal = sessions.for_market(venue, o.get("symbol")) if bar < sessions.DAY_MS else None
        return cal is not None and cal.open_inside(start, start + bar)
    except (KeyError, TypeError, ValueError, IndexError, OverflowError):
        return False


def measure(connections: Iterable[str], rows: Optional[List[Dict]] = None, venue: Optional[str] = None) -> Dict:
    """Entries, stop exits and target exits on these connections, each with count, median
    and mean. ``left_out`` counts stop and target closes whose price
    was too far from the level to be a fill of it. ``venue`` tells which markets follow the hours of a
    real one; ``left_out_at_open`` counts the stops that filled as it opened."""
    conns = set(connections)
    rows = [r for r in (_rows() if rows is None else rows) if r.get("connection") in conns]
    opened = [r for r in rows if r.get("event") == "opened" and r.get("side") in ("long", "short")]
    entries = [_bps(r["side"], fill, meant, True) for r in opened
               for fill, meant in [(_price(r.get("entry")), _price(r.get("expected_price")))] if fill and meant]
    by_id = {r["order_id"]: r for r in opened if r.get("order_id")}
    used = set()
    stops: List[float] = []
    targets: List[float] = []
    left_out = left_out_at_open = 0
    for c in (r for r in rows if r.get("event") == "closed"):
        o = by_id.get(c.get("open_order_id"))
        if o is None:   # a close from before the opening order was written down: the last one like it
            same = [r for r in opened if all(r.get(k) == c.get(k) for k in ("symbol", "strategy", "side"))
                    and (r.get("at") or 0) <= (c.get("at") or 0) and id(r) not in used]
            o = same[-1] if same else None
        if o is None:
            continue
        used.add(id(o))
        why = str(c.get("reason") or "").lower()
        kind = "stop" if "stop" in why else "target" if "target" in why else None
        entry, exit_ = _price(o.get("entry")), _price(c.get("exit"))
        stop = _price(o.get("initial_stop", o.get("stop")))
        level = stop if kind == "stop" else _price(o.get("target")) if kind else None
        if not (level and stop and entry and exit_) or c.get("estimated"):   # an estimate is no fill
            continue
        if abs(exit_ - level) > LABEL_TOLERANCE * abs(entry - stop):
            left_out += 1
            continue
        if kind == "stop" and venue and _at_open(o, c, venue):
            left_out_at_open += 1
            continue
        (stops if kind == "stop" else targets).append(_bps(o["side"], exit_, level, False))
    # aggregates only: no connection, account, order id or size leaves this function
    return {"entries": _block(entries), "stop_exits": _block(stops), "target_exits": _block(targets),
            "left_out": left_out, "left_out_at_open": left_out_at_open, "enough_at": ENOUGH}


def connections_on(venue: str) -> List[str]:
    """The user's connections that trade on ``venue`` (named as in the cost table), testnets left out."""
    from . import costs, trader
    conns = state.read_json(trader.CONNECTIONS, {})
    return sorted(n for n, c in conns.items() if costs.venue_of(c) == venue and not c.get("testnet"))


def use(m: Dict, default_bps: float, venue: str) -> Dict:
    """Which slippage to charge on market fills and on stop exits, from measurement ``m``.

    The measured entry mean is charged on every market fill once there are ``ENOUGH`` entries;
    the measured stop mean on stop exits once there are ``ENOUGH`` stop fills, else stops get
    the market-fill number. Below that the venue's usual number stays, and the sentence says
    what was measured so far."""
    e, s = m["entries"], m["stop_exits"]
    market = max(0.0, e["mean_bps"]) if e["enough"] else default_bps
    stop = max(0.0, s["mean_bps"]) if s["enough"] else market
    parts = []
    if e["count"]:
        parts.append(f"Your fills on {venue}: entries slipped {e['median_bps']:g} bps median, "
                     f"{e['mean_bps']:g} bps mean over {e['count']}")
        if s["count"]:
            parts[-1] += f"; stop exits {s['median_bps']:g} median, {s['mean_bps']:g} mean over {s['count']}"
        parts[-1] += "."
        if e["enough"]:
            parts.append(f"Charged the measured {market:g} bps on market fills, not the usual {default_bps:g}.")
        else:
            parts.append(f"Fewer than {ENOUGH} entries, so the usual {default_bps:g} bps is charged.")
        if s["count"] and not s["enough"]:
            parts.append(f"Fewer than {ENOUGH} stop fills, so stops are charged {stop:g} bps like other fills.")
    keep = ("count", "median_bps", "mean_bps", "enough")
    return {"venue": venue, "market_bps": float(market), "stop_bps": float(stop),
            "from": "measured" if e["enough"] else "venue", "stop_from": "measured" if s["enough"] else "market",
            "says": " ".join(parts),
            # said without the fill count, for a result that leaves this computer (costs.public)
            "says_shared": (f"Slippage {market:g} bps from the user's own fills on {venue}." if e["enough"] else "")
            + (f" Stop exits {stop:g} bps from the user's own stop fills." if s["enough"] else ""),
            "measured": {k: {f: m[k][f] for f in keep} for k in ("entries", "stop_exits", "target_exits")},
            "left_out": m["left_out"], "left_out_at_open": m.get("left_out_at_open", 0),
            "enough_at": m["enough_at"]}
