"""Hard risk limits, checked in code before any order reaches an exchange.

``check`` returns a list of human-readable violations (empty = allowed).
Closing a position is never blocked.
"""
import time
from typing import Dict, List, Optional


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


def validate_limit(key: str, value):
    """Check a value for one of ``EXPOSURE_LIMITS`` before it is written; returns it, cleaned.

    None switches the limit off. Anything else must be a positive number (a whole number of
    positions for ``max_same_side_positions``). Raises ValueError with a plain sentence."""
    if key not in EXPOSURE_LIMITS or value is None:
        return value
    whole = key == "max_same_side_positions"
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    if ok and whole:
        ok = float(value) == int(value)
    if not ok:
        kind = "a whole number of positions, 1 or more" if whole else "an amount in USD above zero"
        raise ValueError(f"{key} must be {kind}, or null to switch it off (got {value!r})")
    return int(value) if whole else float(value)


def position_risk(pos: Dict) -> Optional[float]:
    """What one open position loses if its stop is hit: |entry - stop| x qty, never below zero
    (a stop already past the entry has locked in a gain). None when it has no stop to measure."""
    try:
        if pos.get("stop") is None:
            return None
        d = 1 if pos.get("side") == "long" else -1
        return max(0.0, (float(pos["entry"]) - float(pos["stop"])) * d * float(pos["qty"]))
    except (KeyError, TypeError, ValueError):
        return None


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


def check(order: Dict, ctx: Dict, cfg: Dict) -> List[str]:
    """order: {"symbol","side","qty","price","stop","risk_usd"}
    ctx: {"kill": bool, "open_positions": int, "pnl_today": float, "orders_last_hour": int,
          "account_loss": float | None,     # lost on this connection since it was added
          "venue_loss_room": float | None,  # what the exchange itself will close the account at
          "open_risk_usd": float,           # every open position's loss if its stop is hit
          "open_risk_unmeasured": [symbol], # open positions with no stop to measure
          "open_sides": {"long": int, "short": int}}
    """
    lim = cfg["limits"]
    v: List[str] = []
    if ctx.get("kill"):
        v.append("the kill switch is on")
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
    notional = order["qty"] * order["price"]
    if notional > lim["max_notional_usd"] * 1.0001:
        v.append(f"position size ${notional:,.0f} is above your max ${lim['max_notional_usd']:,.0f}")
    if order.get("risk_usd", 0) > lim["max_risk_per_trade_usd"] * 1.0001:
        v.append(f"risk ${order['risk_usd']:,.2f} is above your max ${lim['max_risk_per_trade_usd']:,.2f} per trade")
    if ctx.get("open_positions", 0) >= lim["max_open_positions"]:
        v.append(f"{ctx['open_positions']} positions are already open (your max is {lim['max_open_positions']})")
    if ctx.get("pnl_today", 0.0) <= -abs(lim["max_daily_loss_usd"]):
        v.append(f"today's loss ${-ctx['pnl_today']:,.2f} reached your daily max ${lim['max_daily_loss_usd']:,.2f}")
    floor = lim.get("max_total_loss_usd")
    lost = ctx.get("account_loss")
    if floor is None:
        v.append("no total loss limit is set: choose one before trading (limits.max_total_loss_usd)")
    elif lost is not None and lost >= abs(floor):
        v.append(f"this account is down ${lost:,.2f}, which reached your limit of ${abs(floor):,.2f}")
    room = ctx.get("venue_loss_room")
    if room is not None and order.get("risk_usd", 0) > room:
        v.append(f"the exchange closes this account after another ${room:,.2f} of loss, "
                 f"less than this trade risks (${order.get('risk_usd', 0):,.2f})")
    if ctx.get("orders_last_hour", 0) >= lim["max_orders_per_hour"]:
        v.append(f"you reached your max of {lim['max_orders_per_hour']} orders per hour")
    v.extend(_exposure_checks(order, ctx, lim))
    return v


def utc_day_start(now: float = None) -> int:
    now = int(now or time.time())
    return now - now % 86_400
