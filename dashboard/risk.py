"""Hard risk limits, checked in code before any order reaches an exchange.

``check`` returns a list of human-readable violations (empty = allowed).
Closing a position is never blocked.
"""
import math
import time
from typing import Dict, List, Optional

from . import events, pauses, size_steps


def _r(x: float, places: int = 2) -> float:
    """Round to cents, then drop a pointless trailing .0 so a whole-dollar limit reads like one."""
    v = round(float(x), places)
    return int(v) if v == int(v) else v


def recommend_limits(summary: Optional[Dict]) -> Dict:
    """Work out sensible hard limits for one account, with a plain sentence for each.

    Venue-agnostic on purpose: it reads only the fields every ``account_summary`` can carry,
    so the same maths serves a Fortell evaluation and a plain exchange balance. The caller
    (the dashboard's "Finish setup" step) shows the numbers, lets the user edit them, and
    then writes the ones they keep through the very same path ``opentradingagents limits
    --set`` uses, so ``chosen_by_you`` becomes true exactly as if they had typed them.

    Two ways to size the limits, and which one applies is the account's own doing:

    * **A venue loss room** (a prop evaluation's drawdown rail, say): the account is closed
      by the venue after losing that much, so every limit is cut from it. The total-loss
      floor sits just under the room, so this tool stops first; the rest are fractions of
      the room, small enough that one bad day cannot reach it.
    * **No loss room** (an ordinary balance): there is no hard line to respect, so the
      limits are a modest slice of the balance -- risk 0.5% a trade, 3% a day, and a 10%
      total-loss floor -- the same shape as the numbers this ships with.

    ``summary`` is one account from ``BaseAdapter.account_summary`` (or None). Returns::

        {"basis": "loss_room" | "balance" | "none",
         "limits": {max_total_loss_usd, max_risk_per_trade_usd, max_daily_loss_usd,
                    max_open_positions, max_notional_usd, max_orders_per_hour},
         "how":    {<same keys>: "one line saying where the number came from"}}
    """
    s = summary or {}
    room = s.get("loss_room_usd")
    equity = s.get("equity_usd")
    if equity is None:
        equity = s.get("capital_usd")
    per_pos = s.get("max_notional_usd")   # a per-position ceiling the venue itself imposes, if any

    limits: Dict[str, float] = {}
    how: Dict[str, str] = {}

    if isinstance(room, (int, float)) and room > 0:
        basis = "loss_room"
        # Keep a little of the room in hand so this tool's floor is reached before the
        # venue's: 8% of the room, but never less than 50 cents on a tiny evaluation.
        buffer = max(0.50, _r(room * 0.08))
        limits["max_total_loss_usd"] = _r(max(room - buffer, room * 0.5))
        how["max_total_loss_usd"] = (f"just under the ${_r(room)} the venue closes this account at, "
                                     f"so this tool stops first")
        limits["max_risk_per_trade_usd"] = _r(room / 20.0)
        how["max_risk_per_trade_usd"] = "about a twentieth of the loss room, so one trade cannot spend it"
        limits["max_daily_loss_usd"] = _r(room / 3.0)
        how["max_daily_loss_usd"] = "about a third of the loss room, so a bad day stops before it bites"
        limits["max_open_positions"] = 2
        how["max_open_positions"] = "few enough on a small account that their risk cannot stack up"
    elif isinstance(equity, (int, float)) and equity > 0:
        basis = "balance"
        limits["max_total_loss_usd"] = _r(equity * 0.10)
        how["max_total_loss_usd"] = "10% of the balance: stop everything before a tenth is gone"
        limits["max_risk_per_trade_usd"] = _r(equity * 0.005)
        how["max_risk_per_trade_usd"] = "half a percent of the balance on any single trade"
        limits["max_daily_loss_usd"] = _r(equity * 0.03)
        how["max_daily_loss_usd"] = "3% of the balance: no new orders once a day loses that much"
        limits["max_open_positions"] = 3
        how["max_open_positions"] = "a steady few, so no one position has to carry the account"
    else:
        # Nothing to size from. Say so; the caller shows a message instead of a table.
        return {"basis": "none", "limits": {}, "how": {}}

    # Biggest single position: the venue's own per-position ceiling when it has one,
    # otherwise half the account (the same ratio this ships with: $5,000 of $10,000).
    if isinstance(per_pos, (int, float)) and per_pos > 0:
        limits["max_notional_usd"] = _r(per_pos)
        how["max_notional_usd"] = "the venue's own limit on how large one position may be"
    elif isinstance(equity, (int, float)) and equity > 0:
        limits["max_notional_usd"] = _r(equity * 0.5)
        how["max_notional_usd"] = "half the account, so a single position is never the whole of it"

    # A brake on runaway firing: a little headroom over the positions allowed, never silly.
    limits["max_orders_per_hour"] = max(4, int(limits["max_open_positions"]) * 3)
    how["max_orders_per_hour"] = "a brake: a few more than the open positions allowed, in case a strategy misfires"

    return {"basis": basis, "limits": limits, "how": how}


#: Optional limits on what is already open, as a whole. Unset (None) = no limit; there is no
#: shipped number because how much combined risk is acceptable is the user's call.
EXPOSURE_LIMITS = ("max_open_risk_usd", "max_same_side_positions")


#: How much worse than planned a stop may fill, in percent of the risk to it. A stop becomes a
#: market order once touched, so in a fast move it fills past its price: a trade planned to lose
#: $1.00 can lose $1.18. The room check counts every stop this much worse. 0 switches it off.
STOP_OVERSHOOT_PCT = 20.0


#: The optional entry-pause limits (see dashboard/pauses.py), validated here too. The two
#: counts are off while null or a whole number 1 or more; the two windows are always a number
#: of hours above zero (they are ignored while the stops pause is off, never switched off here).
#: Each is capped so a wild value (e.g. a hand-typed 1e300) cannot overflow ``time.gmtime`` and
#: break the status page or the check: such a value fails closed like any other bad one.
PAUSE_COUNT_LIMITS = ("pause_after_stops", "pause_after_loss_candles")
PAUSE_HOUR_LIMITS = ("pause_stops_window_hours", "pause_stops_hours")
MAX_PAUSE_COUNT = 1000      # stops before the pause, or candles paused after a loss
MAX_PAUSE_HOURS = 8760.0    # one year of hours: a window or pause length above this is a mistake


def validate_limit(key: str, value):
    """Check a value for one of ``EXPOSURE_LIMITS`` (or ``stop_overshoot_pct``, or a pause
    limit) before it is written; returns it, cleaned.

    None switches an exposure limit off. Anything else must be a positive number (a whole number
    of positions for ``max_same_side_positions``). ``stop_overshoot_pct`` is always on: a percent,
    0 or more, where 0 switches the allowance off. The pause counts are a whole number 1 or more,
    or null to switch off; the pause windows are a number of hours above zero. Raises ValueError
    with a plain sentence."""
    if key in PAUSE_COUNT_LIMITS:
        if value is None:
            return None
        ok = (isinstance(value, (int, float)) and not isinstance(value, bool)
              and math.isfinite(value) and value > 0 and float(value) == int(value))
        if not ok:
            raise ValueError(f"{key} must be a whole number of 1 or more, or null to switch it "
                             f"off (got {value!r})")
        if value > MAX_PAUSE_COUNT:
            raise ValueError(f"{key} must be {MAX_PAUSE_COUNT} or fewer (got {value!r})")
        return int(value)
    if key in PAUSE_HOUR_LIMITS:
        ok = (isinstance(value, (int, float)) and not isinstance(value, bool)
              and math.isfinite(value) and value > 0)
        if not ok:
            raise ValueError(f"{key} must be a number of hours above zero (got {value!r})")
        if value > MAX_PAUSE_HOURS:
            raise ValueError(f"{key} must be at most {MAX_PAUSE_HOURS:g} hours (got {value!r})")
        return float(value)
    if key == "stop_overshoot_pct":
        ok = (isinstance(value, (int, float)) and not isinstance(value, bool)
              and math.isfinite(value) and value >= 0)
        if not ok:
            raise ValueError(f"stop_overshoot_pct must be a percent, 0 or more (0 switches the "
                             f"allowance off, {STOP_OVERSHOOT_PCT:g} is the default; got {value!r})")
        return float(value)
    if key not in EXPOSURE_LIMITS or value is None:
        return value
    whole = key == "max_same_side_positions"
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0
    if ok and whole:
        ok = float(value) == int(value)
    if not ok:
        kind = "a whole number of positions, 1 or more" if whole else "an amount in USD above zero"
        raise ValueError(f"{key} must be {kind}, or null to switch it off (got {value!r})")
    return int(value) if whole else float(value)


def position_risk(pos: Dict, mark: Optional[float] = None) -> Optional[float]:
    """What one open position loses if its stop is hit: |entry - stop| x qty, never below zero
    (a stop already past the entry has locked in a gain). None when it has no stop to measure,
    or when the venue refused its stop (``unprotected``): then nothing caps what it can lose.
    With ``mark`` it is what the position loses from that price instead of from its entry."""
    try:
        if pos.get("stop") is None or pos.get("unprotected"):
            return None
        d = 1 if pos.get("side") == "long" else -1
        start = float(pos["entry"] if mark is None else mark)
        return max(0.0, (start - float(pos["stop"])) * d * float(pos["qty"]))
    except (KeyError, TypeError, ValueError):
        return None


def mark_of(live: Optional[Dict]) -> Optional[float]:
    """The price a venue's read of a position (``BaseAdapter.position``) valued it at, from its
    entry, size and open P&L. None when one of them is not known. Of the whole position there, so
    it is right for ours too when a part was added by hand."""
    live = live or {}
    entry, qty, pnl = (live.get(k) for k in ("entry", "qty", "unrealized_pnl"))
    if not (_num_ok(entry) and _num_ok(qty) and _num_ok(pnl)) or entry <= 0 or qty <= 0 \
            or live.get("side") not in ("long", "short"):
        return None
    mark = entry + pnl / qty * (1 if live["side"] == "long" else -1)
    return mark if mark > 0 else None


def room_exposure(positions) -> Dict:
    """What the open positions of one account still take from its room, for ``loss_room``. The room
    comes from the account's equity, which already holds each open gain and loss, so a position
    counts from the price now to its stop: a gain it can give back counts, a loss already taken
    does not count again. ``positions``: (position, mark, same_read) for each. With ``same_read``
    the mark is from the read the equity came from. Any other mark may be older, and a venue may
    leave open P&L out of its balance, so then the stricter of the two figures counts (from that
    mark, or from the entry). Without a mark it is the figure from the entry.

    ``account_open_risk_planned_usd`` is what ``stop_overshoot_pct`` is a share of: how late a stop
    fills goes with the distance the trade was planned with, not with how far the price has moved."""
    now, entry, planned, unmeasured = 0.0, 0.0, 0.0, []
    for pos, mark, same_read in positions:
        r = position_risk(pos)
        if r is None:
            unmeasured.append(pos.get("symbol") or "?")
            continue
        entry += r
        if mark is None:
            now, planned = now + r, planned + r
            continue
        m = position_risk(pos, mark)
        now += m if same_read else max(r, m)
        first = pos.get("initial_stop")
        planned += abs(float(pos["entry"]) - float(first if _num_ok(first) else pos["stop"])) * float(pos["qty"])
    return {"account_open_risk_usd": round(now, 2), "account_open_risk_unmeasured": unmeasured,
            "account_open_risk_planned_usd": round(planned, 2), "account_open_risk_from_entry_usd": round(entry, 2)}


def exposure(positions) -> Dict:
    """Open risk to the stops and how many positions sit on each side, over ``positions``
    (the trader's open positions, every connection). Feeds ``check`` and the status output."""
    total, unmeasured, sides = 0.0, [], {"long": 0, "short": 0}
    for pos in positions:
        r = position_risk(pos)
        if r is None:
            unmeasured.append(pos.get("symbol") or "?")
        else:
            total += r
        if pos.get("side") in sides:
            sides[pos["side"]] += 1
    return {"open_risk_usd": round(total, 2), "open_risk_unmeasured": unmeasured, "open_sides": sides}


def _exposure_checks(order: Dict, ctx: Dict, lim: Dict) -> List[str]:
    """The two optional limits on what is open as a whole. Unset = no check at all.
    A value that is not a valid number fails closed: the entry is refused and says why."""
    v: List[str] = []
    cap = lim.get("max_open_risk_usd")
    if cap is not None:
        try:
            cap = validate_limit("max_open_risk_usd", cap)
        except ValueError as e:
            v.append(f"{e}: fix it before trading")
        else:
            open_risk = float(ctx.get("open_risk_usd") or 0.0)
            new = float(order.get("risk_usd") or 0.0)
            unmeasured = ctx.get("open_risk_unmeasured") or []
            if unmeasured:
                v.append(f"the open risk of {', '.join(unmeasured)} cannot be measured (no stop), "
                         f"so your max open risk of ${cap:,.2f} cannot be checked")
            elif open_risk + new > cap * 1.0001:
                v.append(f"open risk would be ${open_risk + new:,.2f} (${open_risk:,.2f} open + ${new:,.2f} "
                         f"this trade), above your max open risk of ${cap:,.2f}")
    most = lim.get("max_same_side_positions")
    if most is not None:
        try:
            most = validate_limit("max_same_side_positions", most)
        except ValueError as e:
            v.append(f"{e}: fix it before trading")
        else:
            side = order.get("side")
            n = int((ctx.get("open_sides") or {}).get(side, 0))
            if n >= most:
                v.append(f"{n} {side} positions are already open (your max on one side is {most})")
    return v


def loss_room(ctx: Dict, lim: Dict, overshoot_pct: Optional[float]) -> Dict:
    """The room left before a floor on the connection being traded, and how much of it the
    trades already open there would use if their stops were hit. The always-on gate in
    ``check`` and the status output both read these numbers, so they cannot disagree.

    Two floors can apply, and the nearer one binds:

    * yours: ``max_total_loss_usd`` minus what this connection has lost since it was added
      (known only when both are known);
    * the exchange's: ``venue_loss_room``, what it still allows before it closes the account.

    Open risk is this connection's open positions only, because both floors are per account. It is
    counted from the price now (``room_exposure``) when the ctx says so; ``open_risk_from_entry_usd``
    is then the figure from the entries, the one the page shows as open risk.
    Every stop, open or new, counts ``overshoot_pct`` worse than planned (None = the allowance
    is unknown, so nothing that uses it is worked out). Returns::

        {"open_risk_usd", "open_risk_unmeasured": [symbol], "stop_overshoot_pct",
         "open_risk_with_allowance_usd", "room_to_floor_usd", "room_to_venue_usd",
         "room_usd", "room_binds": "floor" | "venue" | None,
         "new_risk_allowed_usd"}   # the most one more entry may risk to its stop now
    """
    from_entry = ctx.get("account_open_risk_from_entry_usd")
    if "account_open_risk_usd" in ctx:
        open_risk = float(ctx.get("account_open_risk_usd") or 0.0)
        unmeasured = list(ctx.get("account_open_risk_unmeasured") or [])
    else:  # no per-connection figures: count everything open, which can only be stricter
        open_risk = float(ctx.get("open_risk_usd") or 0.0)
        unmeasured = list(ctx.get("open_risk_unmeasured") or [])
    floor, lost = lim.get("max_total_loss_usd"), ctx.get("account_loss")
    to_floor = abs(float(floor)) - float(lost) if floor is not None and lost is not None else None
    venue = ctx.get("venue_loss_room")
    to_venue = float(venue) if venue is not None else None
    known = [(r, w) for r, w in ((to_floor, "floor"), (to_venue, "venue")) if r is not None]
    room, binds = min(known, key=lambda x: x[0]) if known else (None, None)
    f = None if overshoot_pct is None else 1 + overshoot_pct / 100
    late = None if f is None else _late_fill(ctx, open_risk, overshoot_pct)
    with_allowance = None if f is None or unmeasured else open_risk + late
    allowed = None
    if room is not None and with_allowance is not None:
        allowed = max(0.0, (room - with_allowance) / f)
    rnd = lambda x: None if x is None else round(x, 2)  # noqa: E731
    return {"open_risk_usd": round(open_risk, 2), "open_risk_unmeasured": unmeasured,
            "stop_overshoot_pct": overshoot_pct, "open_risk_with_allowance_usd": rnd(with_allowance),
            "room_to_floor_usd": rnd(to_floor), "room_to_venue_usd": rnd(to_venue),
            "room_usd": rnd(room), "room_binds": binds, "new_risk_allowed_usd": rnd(allowed),
            **({} if from_entry is None else {"open_risk_from_entry_usd": round(float(from_entry), 2)})}


def _late_fill(ctx: Dict, open_risk: float, overshoot_pct: float) -> float:
    """What the open stops may lose on top by filling late: ``overshoot_pct`` of the risk they were
    planned with (``room_exposure``), or of the open risk itself when that is not given."""
    planned = ctx.get("account_open_risk_planned_usd") if "account_open_risk_usd" in ctx else None
    return (open_risk if planned is None else float(planned)) * overshoot_pct / 100


def _room_checks(order: Dict, ctx: Dict, lim: Dict) -> List[str]:
    """Always on, no setting needed: refuse an entry when what is open on this connection plus
    this entry, every stop counted ``stop_overshoot_pct`` worse, could lose more than the room
    left before the nearer floor (yours or the exchange's). Each order alone is checked by the
    floor and exchange rules in ``check``; this one adds what is already open.

    Fails closed: an open position whose risk cannot be measured, or a bad overshoot value,
    refuses the entry. With no floor known (none set, or the loss so far unreadable) and no
    exchange room, there is nothing to measure against and this adds nothing."""
    try:
        over = validate_limit("stop_overshoot_pct", lim.get("stop_overshoot_pct", STOP_OVERSHOOT_PCT))
    except ValueError as e:
        return [f"{e}: fix it before trading"]
    r = loss_room(ctx, lim, over)
    if r["room_usd"] is None:
        return []
    where = "before your floor" if r["room_binds"] == "floor" else "before the exchange closes this account"
    if r["open_risk_unmeasured"]:
        if lim.get("max_open_risk_usd") is not None and ctx.get("open_risk_unmeasured"):
            return []  # the max open risk check has refused this entry for the same reason
        return [f"the open risk of {', '.join(r['open_risk_unmeasured'])} cannot be measured (no stop), "
                f"so the room left {where} cannot be checked"]
    floor, lost, venue = lim.get("max_total_loss_usd"), ctx.get("account_loss"), ctx.get("venue_loss_room")
    new = float(order.get("risk_usd") or 0.0)
    if floor is not None and lost is not None and lost >= abs(floor):
        return []  # refused above: the floor is reached
    if venue is not None and new > venue:
        return []  # refused above: this trade alone risks more than the exchange allows
    open_risk, room, f = r["open_risk_usd"], r["room_usd"], 1 + over / 100
    need = open_risk + _late_fill(ctx, open_risk, over) + new * f
    if need <= room + 1e-9:
        return []
    said = (f"open trades could lose ${open_risk:,.2f} at their stops and this one ${new:,.2f} more"
            if open_risk > 0 else f"this trade could lose ${new:,.2f} at its stop")
    if over > 0:
        said += f"; with a {over:g}% allowance for stops filling late that is ${need:,.2f}"
    elif open_risk > 0:
        said += f", ${need:,.2f} in all"
    left = f"only ${room:,.2f} is left" if room > 0 else "nothing is left"
    gain = open_risk - r.get("open_risk_from_entry_usd", open_risk)
    why = (f" (${gain:,.2f} of it is open gain the trades would give back; the money left counts it too)"
           if gain >= 0.01 else "")
    return [f"{said}, but {left} {where}{why}"]


def _num_ok(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


#: The limits every entry is checked against, and the numbers a check reads from the order and
#: the account. Each must be a finite number: NaN compares False with everything, so one NaN
#: would pass every check it reaches (and infinity would switch a limit off).
_LIMIT_KEYS = ("max_notional_usd", "max_risk_per_trade_usd", "max_open_positions", "max_daily_loss_usd",
               "max_orders_per_hour")
_ORDER_KEYS = ("qty", "price", "risk_usd")
_CTX_KEYS = ("pnl_today", "account_loss", "venue_loss_room", "open_risk_usd", "account_open_risk_usd",
             "account_open_risk_planned_usd")


def _unreadable(order: Dict, ctx: Dict, lim: Dict) -> List[str]:
    """Every number this check needs that is not a finite number: limits from config.yaml (a
    hand-written ``.nan`` or ``.inf`` included), and the order's and account's numbers as the
    venue gave them. Optional ones may be None; nothing else passes."""
    v = []
    for k in _LIMIT_KEYS:
        if not _num_ok(lim.get(k)):
            v.append(f"{k} in config.yaml is {lim.get(k)!r}, not a number: fix it before trading")
    floor = lim.get("max_total_loss_usd")
    if floor is not None and not _num_ok(floor):
        v.append(f"the total loss limit (max_total_loss_usd) is {floor!r}, not a number: fix it "
                 f"before trading")
    for k in _ORDER_KEYS:
        if not _num_ok(order.get(k, 0)):
            v.append(f"the order's {k} came out as {order.get(k)!r}, not a number, so nothing is placed")
    for k in ("stop", "target"):
        if order.get(k) is not None and not _num_ok(order[k]):
            v.append(f"the order's {k} is {order[k]!r}, not a number, so nothing is placed")
    for k in _CTX_KEYS:
        if ctx.get(k) is not None and not _num_ok(ctx[k]):
            v.append(f"{k} read back as {ctx[k]!r}, not a number, so the limits cannot be checked; "
                     f"nothing is placed")
    return v


def with_account_floor(lim: Dict, account_floor) -> Dict:
    """The limits with the loss floor in force for one account: the tighter of the shared
    ``max_total_loss_usd`` and the floor the user set for that account when it started
    (``accounts.floor_for``). It can only tighten: a looser account floor changes nothing, and a
    shared value that is not a number is kept, so the check still refuses on it."""
    if not _num_ok(account_floor) or account_floor <= 0:
        return lim
    g = lim.get("max_total_loss_usd")
    if g is None or (_num_ok(g) and account_floor < abs(g)):
        return {**lim, "max_total_loss_usd": float(account_floor)}
    return lim


def check(order: Dict, ctx: Dict, cfg: Dict) -> List[str]:
    """order: {"symbol","side","qty","price","stop","risk_usd"}
    ctx: {"kill": bool, "open_positions": int, "orders_last_hour": int,
          "pnl_today": float,               # Trader.today: open trades and fees included
          "pnl_today_from_account": bool,   # the account's own movement gave that number
          "account_loss": float | None,     # lost on this connection since it was added
          "venue_loss_room": float | None,  # what the exchange itself will close the account at
          "open_risk_usd": float,           # every open position's loss if its stop is hit
          "open_risk_unmeasured": [symbol], # open positions with no stop to measure
          "open_sides": {"long": int, "short": int},
          "account_open_risk_usd": float,   # this connection's positions only, from the price now
          "account_open_risk_planned_usd": float,     # what the late-fill allowance is a share of
          "account_open_risk_from_entry_usd": float,  # the same positions from their entries
          "account_open_risk_unmeasured": [symbol],
          "account_block": str | None,      # accounts.entry_block: why nothing new opens here
          "account_floor_usd": float | None,# the account's own loss floor (tightens only)
          "account_loss_error": str | None, # why the loss on this connection cannot be measured
          "floor_latched": dict | None}     # the floor was reached here: no entry until the user acts
    """
    lim = with_account_floor(cfg["limits"], ctx.get("account_floor_usd"))
    v: List[str] = []
    if ctx.get("kill"):
        v.append("the kill switch is on")
    if ctx.get("account_block"):   # an account that ended or changed, not yet decided by the user
        v.append(str(ctx["account_block"]))
    se = ctx.get("stop_entries") or {}
    if se.get("on"):
        # The stop-new-trades switch blocks every route to a NEW order (auto, ask, an approved
        # request, a retry after a missed fill). Exits, stops and the kill switch never reach here.
        if se.get("corrupt"):
            v.append(se.get("message") or "new trades are stopped")
        else:
            until = se.get("until")
            when = (" until " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(until)))) if until else ""
            v.append(f"new trades are stopped{when} (your open positions keep running)")
    bad = _unreadable(order, ctx, lim)
    if bad:   # fail closed: a check on a number that is not one would pass where it must refuse
        return v + bad
    allowed = [s.upper() for s in lim.get("allowed_symbols") or []]
    if allowed and order["symbol"].upper() not in allowed:
        v.append(f"{order['symbol']} is not in your allowed symbols")
    d = 1 if order["side"] == "long" else -1
    if order.get("stop") is None:
        v.append("the signal has no stop-loss")
    elif (order["stop"] - order["price"]) * d >= 0:
        v.append(f"the stop {order['stop']} is on the wrong side of the price {order['price']}")
    if order["qty"] <= 0:
        mkt = order.get("market") or {}
        floor = mkt.get("min_notional")
        wanted = (order.get("wanted_qty") or 0) * order["price"]
        v.append(f"this trade would be ${wanted:,.2f}, under {mkt.get('venue') or 'the exchange'}'s "
                 f"minimum of ${floor:,.2f}" if floor and wanted else
                 "the order is below the exchange's minimum size for your risk settings")
        v.extend(size_steps.refusals(order))   # it would place without the user's own size settings
    notional = order["qty"] * order["price"]
    if notional > lim["max_notional_usd"] * 1.0001:
        v.append(f"position size ${notional:,.0f} is above your max ${lim['max_notional_usd']:,.0f}")
    if order.get("risk_usd", 0) > lim["max_risk_per_trade_usd"] * 1.0001:
        v.append(f"risk ${order['risk_usd']:,.2f} is above your max ${lim['max_risk_per_trade_usd']:,.2f} per trade")
    if ctx.get("open_positions", 0) >= lim["max_open_positions"]:
        v.append(f"{ctx['open_positions']} positions are already open (your max is {lim['max_open_positions']})")
    if ctx.get("pnl_today", 0.0) <= -abs(lim["max_daily_loss_usd"]):
        said = f"today's loss ${-ctx['pnl_today']:,.2f} reached your daily max ${lim['max_daily_loss_usd']:,.2f}"
        if ctx.get("pnl_today_from_account"):
            said += (" (open trades and fees included; if you moved money out today, connect the "
                     "account again in the dashboard to measure from its new balance)")
        v.append(said)
    if ctx.get("pnl_today_uncounted"):
        v.append("a line of today's trade journal cannot be read and an account's balance today is not "
                 "known, so today's loss cannot be counted in full; nothing new is placed until the "
                 "account can be read")
    floor = lim.get("max_total_loss_usd")
    lost = ctx.get("account_loss")
    if floor is None:
        v.append("no total loss limit is set: choose one before trading (limits.max_total_loss_usd)")
    elif lost is not None and lost >= abs(floor):
        v.append(f"this account is down ${lost:,.2f}, which reached your limit of ${abs(floor):,.2f}")
    elif lost is None and ctx.get("account_loss_error") and not ctx.get("account_block"):   # one reason is enough
        # a floor nobody can measure protects nothing: refuse rather than skip the check
        v.append(f"your loss floor of ${abs(floor):,.2f} cannot be checked because this account's loss "
                 f"cannot be measured: {ctx['account_loss_error']}. Nothing new is placed until it "
                 f"can be; re-measure the account in the dashboard if it has no starting balance above zero")
    latched = ctx.get("floor_latched")
    if latched:
        at = latched.get("floor")
        v.append(f"this account reached your loss floor{f' of ${float(at):,.2f}' if at is not None else ''} "
                 f"and your agent closed what it opened there; nothing new is placed until you "
                 + ("" if latched.get("own") else "raise the floor or ")
                 + "re-measure the account in the dashboard")
    room = ctx.get("venue_loss_room")
    if room is not None and order.get("risk_usd", 0) > room:
        v.append(f"the exchange closes this account after another ${room:,.2f} of loss, "
                 f"less than this trade risks (${order.get('risk_usd', 0):,.2f})")
    if ctx.get("orders_last_hour", 0) >= lim["max_orders_per_hour"]:
        v.append(f"you reached your max of {lim['max_orders_per_hour']} orders per hour")
    v.extend(_exposure_checks(order, ctx, lim))
    v.extend(_room_checks(order, ctx, lim))
    v.extend(pauses.check(order, ctx, lim))
    # the event pause (events.py): new entries only; nothing when no rule applies
    v.extend(events.check(order, ctx))
    v.extend(_liquidation_checks(order))
    return v


def _liquidation_checks(order: Dict) -> List[str]:
    """The entry's liquidation check (``dashboard/liquidation.py``, worked out when the trader
    sizes the order): refused when the exchange would liquidate it before its stop, or inside
    the buffer past it. "Not checked" refuses nothing; an order sized without the check (a
    hand-made one) adds nothing here."""
    liq = order.get("liquidation")
    if isinstance(liq, dict) and liq.get("refuse"):
        return [str(liq.get("reason") or "the liquidation check refused this entry")]
    return []


def utc_day_start(now: float = None) -> int:
    now = int(now or time.time())
    return now - now % 86_400
