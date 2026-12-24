"""Would the exchange liquidate a position before its stop-loss is reached?

With leverage the stop can sit beyond the liquidation price. Then the stop never works: the
venue closes the position first, usually with an extra fee, and the loss is not the one the
trade was sized for. ``check`` answers that for one entry, before it is placed. Pure: no
venue calls, no files. The trader feeds it the price, the stop, the connection's leverage and
margin mode, and whatever the venue itself can tell (``BaseAdapter.liquidation_terms``).

Isolated margin, linear contracts (the quote currency is the margin), position of ``q`` units
opened at ``E`` with leverage ``L``. The margin posted is ``q*E/L``. At a mark price ``P`` the
position is worth ``q*E/L + d*q*(P - E)`` (``d`` = +1 long, -1 short). The venue liquidates
when that falls to its maintenance requirement ``m*q*P`` (``m`` = maintenance margin rate):

    long:   q*E/L + q*(P - E) = m*q*P   ->   P = E * (1 - 1/L) / (1 - m)
    short:  q*E/L - q*(P - E) = m*q*P   ->   P = E * (1 + 1/L) / (1 + m)

``q`` drops out, so the size does not matter. A closing fee taken from the margin works like a
larger ``m``; a venue can add it to the rate it gives. Everything that is left out moves the
real liquidation CLOSER to the entry, never farther: the maintenance margin when the venue does
not give it, fees, funding paid, and a larger maintenance rate on a large position (risk
tiers). That is why:

* with ``m`` unknown, ``m = 0`` gives the FARTHEST the liquidation can be. When even that comes
  before the stop (or inside the buffer), the refusal is certain. When it does not, nothing is
  known for sure, so the entry is "not checked", never "safe";
* the check is made at the worst fill the slippage limit allows, which puts the stop farthest
  from the entry;
* a buffer (``DEFAULT_BUFFER_PCT``) asks the liquidation to sit a share of the stop distance
  past the stop, for what the formula cannot see.

Cross margin shares one pool of margin across every position on the account, so its
liquidation price depends on the whole account. It is "not checked" unless the venue gives a
figure for this entry.

A long at 1x (or less) is only liquidated at a price of 0 or below, whatever ``m`` is, so its
stop always comes first: that one is known without any venue data.
"""
import math
from typing import Dict, Optional

#: How far past the stop the liquidation must be, in percent of the entry-to-stop distance.
#: 20% matches ``risk.STOP_OVERSHOOT_PCT``: the room check already assumes a stop can fill 20%
#: of its distance late in a fast move. A liquidation inside that is where such a fill could
#: meet it. It also absorbs fees and funding the formula leaves out.
DEFAULT_BUFFER_PCT = 20.0

#: ok: liquidation is past the stop with the buffer to spare. near: past the stop but inside
#: the buffer (refused). before: reached at or before the stop (refused). unknown: cannot be
#: told, so not checked (not refused, never called safe). none: the market has no leverage.
#: error: the check itself cannot run (a bad setting), refused until it is fixed.
STATES = ("ok", "near", "before", "unknown", "none", "error")
REFUSED = ("near", "before", "error")

_TOL = 1e-9   # relative: a liquidation exactly on the buffer is on it, not inside it


def _num(x) -> Optional[float]:
    """``x`` as a finite float, or None (a bool, a NaN, an infinity or text is not a number)."""
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def isolated_price(entry: float, side: str, leverage: float, mmr: float = 0.0) -> Optional[float]:
    """The isolated-margin liquidation price (see the module docstring), or None when the inputs
    are not usable. ``mmr`` 0 gives the farthest it can be. A long at 1x or less returns 0.0."""
    e, lev, m = _num(entry), _num(leverage), _num(mmr)
    if e is None or e <= 0 or lev is None or lev <= 0 or m is None or not 0 <= m < 1 or side not in ("long", "short"):
        return None
    if side == "long":
        return max(0.0, e * (1 - 1 / lev) / (1 - m))
    return e * (1 + 1 / lev) / (1 + m)


def max_leverage(stop_frac: float, side: str, buffer_pct: float, mmr: float = 0.0) -> Optional[float]:
    """The highest isolated leverage at which the liquidation stays ``buffer_pct`` of the stop
    distance past a stop ``stop_frac`` (a fraction of the entry) away. None = any leverage works
    (a long whose stop needs the price to reach 0). Below 1 = no leverage of 1x or more works.

    Solving the formula above for L with the liquidation at ``r = stop_frac * (1 + buffer)``:
        long:   L <= 1 / (1 - (1 - r) * (1 - m))
        short:  L <= 1 / ((1 + r) * (1 + m) - 1)"""
    r = stop_frac * (1 + buffer_pct / 100)
    if side == "long":
        if r >= 1:
            return 1.0   # the liquidation must be at 0 or below: only 1x does that
        return 1 / (1 - (1 - r) * (1 - mmr))
    return 1 / ((1 + r) * (1 + mmr) - 1)


def _p(x: float) -> str:
    return format(x, ",.6g")


def _pc(x: float) -> str:
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _lev(x: float) -> str:
    return _pc(x) + "x"


def _floor_lev(x: float) -> float:
    """Round a leverage down, never up: whole numbers from 10x, one decimal below."""
    return float(math.floor(x)) if x >= 10 else math.floor(x * 10 + 1e-9) / 10


def check(entry, stop, side: str, leverage, margin_mode: str, buffer_pct=DEFAULT_BUFFER_PCT,
          venue: Optional[Dict] = None, venue_error: Optional[str] = None,
          slippage_pct=0.0, margined: bool = True) -> Dict:
    """Where the liquidation would be for this entry, against its stop.

    ``entry`` is the price the order is sized at and ``slippage_pct`` the most a fill may move
    past it: the check is made at that worst fill. ``venue`` is what the venue said (see
    ``BaseAdapter.liquidation_terms``): ``{"liquidation": price}`` for this entry, or
    ``{"maintenance_margin_rate": m}``, each with an optional ``"source"``. ``venue_error`` says
    why asking the venue failed. ``margined`` False is a market with no leverage at all.

    Returns ``{"state", "checked", "refuse", "reason", "says", "show", "basis", "liquidation",
    "entry", "stop", "side", "leverage", "margin_mode", "maintenance_margin_rate", "buffer_pct",
    "stop_distance_pct", "liquidation_distance_pct", "max_leverage", "why"}``. ``reason`` is the
    refusal text when ``refuse``; ``says`` is one plain sentence either way; ``show`` is whether
    the line is worth showing where the user decides (refused, or not checked above 1x)."""
    out = {"state": "unknown", "checked": False, "refuse": False, "reason": None, "says": "",
           "show": False, "basis": None, "liquidation": None, "entry": _num(entry), "stop": _num(stop),
           "side": side, "leverage": _num(leverage), "margin_mode": margin_mode,
           "maintenance_margin_rate": None, "buffer_pct": _num(buffer_pct),
           "stop_distance_pct": None, "liquidation_distance_pct": None, "max_leverage": None, "why": None}

    def unknown(why: str, says: Optional[str] = None) -> Dict:
        lev = out["leverage"]
        out.update(state="unknown", why=why, says=says or f"Not checked: {why}.",
                   show=lev is not None and lev > 1)
        return out

    b = out["buffer_pct"] if isinstance(buffer_pct, (int, float)) else None   # text in config.yaml is a mistake
    if b is None or b < 0:
        out.update(state="error", refuse=True, why="bad buffer", show=True,
                   reason=f"execution.liquidation_buffer_pct in config.yaml is {buffer_pct!r}, not a percent "
                          f"of 0 or more, so the liquidation check cannot run: fix it before trading",
                   says=f"The liquidation check cannot run: execution.liquidation_buffer_pct is {buffer_pct!r}.")
        return out
    if not margined:
        out.update(state="none", checked=True, why="no leverage on this market",
                   says="This market has no leverage, so nothing is liquidated.")
        return out
    e, s, lev, slip = out["entry"], out["stop"], out["leverage"], _num(slippage_pct)
    for what, raw, v in (("price", entry, e), ("stop", stop, s), ("leverage", leverage, lev)):
        if v is None or v <= 0:
            return unknown(f"the {what} is {raw!r}, not a number above 0")
    if side not in ("long", "short"):
        return unknown(f"the side is {side!r}, not long or short")
    if margin_mode not in ("isolated", "cross"):
        return unknown(f"the margin mode is {margin_mode!r}, not isolated or cross")
    d = 1 if side == "long" else -1
    e = e * (1 + d * max(slip or 0.0, 0.0) / 100)   # the worst fill the slippage limit allows
    out["entry"] = e
    stop_dist = d * (e - s)
    if stop_dist <= 0:
        return unknown(f"the stop {_p(s)} is not on the losing side of the price {_p(e)}")
    out["stop_distance_pct"] = round(stop_dist / e * 100, 4)

    v = venue if isinstance(venue, dict) else {}
    src = str(v.get("source") or "the venue")
    v_liq = _num(v.get("liquidation"))
    v_mmr = _num(v.get("maintenance_margin_rate"))
    if v_mmr is not None and not 0 <= v_mmr < 1:
        v_mmr = None
    if v_liq is not None and v_liq > 0:
        price, basis = v_liq, "venue"
    elif margin_mode == "cross":
        why = ("with cross margin the liquidation depends on the whole account, and "
               + (f"the venue's figure could not be read ({venue_error})" if venue_error else "the venue gives no figure for it"))
        return unknown(why)
    elif side == "long" and lev <= 1:
        price, basis = 0.0, "certain"
    elif v_mmr is not None:
        price, basis = isolated_price(e, side, lev, v_mmr), "estimate"
        out["maintenance_margin_rate"] = v_mmr
    else:
        price, basis = isolated_price(e, side, lev, 0.0), "farthest"
    out["basis"], out["liquidation"] = basis, round(price, 10)
    liq_dist = d * (e - price)
    out["liquidation_distance_pct"] = round(liq_dist / e * 100, 4)
    need = stop_dist * (1 + b / 100)
    if liq_dist <= stop_dist * (1 + _TOL):
        state = "before"
    elif liq_dist < need * (1 - _TOL):
        state = "near"
    else:
        state = "ok"

    if margin_mode == "isolated":
        m = out["maintenance_margin_rate"] or 0.0
        top = max_leverage(stop_dist / e, side, b, m)
        out["max_leverage"] = None if top is None else _floor_lev(top)
    mode = f"{_lev(lev)} {margin_mode}"
    nums = (f"liquidation about {_p(price)} ({_pc(out['liquidation_distance_pct'])}% away), "
            f"stop {_p(s)} ({_pc(out['stop_distance_pct'])}% away), {mode}")

    if state == "ok" and basis == "farthest":
        # with no maintenance margin given, "past the stop" is only the farthest it can be
        why = (f"{src} does not give its maintenance margin for this market" if not venue_error
               else f"the venue's figures could not be read ({venue_error})")
        return unknown(why, f"Not checked: {why}. With no maintenance margin at all the liquidation "
                            f"would be at about {_p(price)} ({_pc(out['liquidation_distance_pct'])}% away) and "
                            f"the stop is {_pc(out['stop_distance_pct'])}% away at {mode}, but the real "
                            f"liquidation can only be closer, so this is not called safe.")
    if state == "ok":
        out.update(state="ok", checked=True, why=None,
                   says=(f"At {_lev(lev)} a long is only liquidated if the price falls to 0, so its stop comes first."
                         if basis == "certain" else
                         f"Liquidation is past the stop with the {_pc(b)}% buffer to spare: {nums}."))
        return out

    top = out["max_leverage"]
    if top is not None and top < 1:
        step = "no leverage of 1x or more keeps this stop ahead of liquidation, so use a closer stop"
    elif top is not None:
        step = f"lower the leverage to {_lev(top)} or less"
        if basis == "farthest":
            step += " (less still if the venue holds back a maintenance margin)"
        step += ", or use a closer stop"
    else:
        step = "use a closer stop or a lower leverage"
    if state == "before":
        reason = f"liquidation comes before the stop: {nums}. Next step: {step}"
        says = (f"Refused: the exchange would liquidate this {side} before its stop is reached. "
                f"{nums[0].upper()}{nums[1:]}. Next step: {step}.")
    else:
        gap = (liq_dist - stop_dist) / stop_dist * 100
        reason = (f"liquidation is too close to the stop: {nums}, only {_pc(gap)}% of the stop distance "
                  f"past it, inside the {_pc(b)}% buffer. Next step: {step}")
        says = (f"Refused: the liquidation sits only {_pc(gap)}% of the stop distance past the stop, inside "
                f"the {_pc(b)}% buffer. {nums[0].upper()}{nums[1:]}. Next step: {step}.")
    out.update(state=state, checked=True, refuse=True, reason=reason, says=says, show=True)
    return out


def compare_live(entry, stop, side: str, liquidation, buffer_pct=DEFAULT_BUFFER_PCT) -> Optional[Dict]:
    """The venue's own liquidation figure for an OPEN position, against its stop. None when the
    venue gave no usable figure (nothing to compare: try again on a later read). Returns
    ``{"state": "ok"|"near"|"before", "liquidation", "stop", "says"}``; only "before" alerts."""
    e, s, liq, b = _num(entry), _num(stop), _num(liquidation), _num(buffer_pct)
    if liq is None or liq <= 0 or e is None or e <= 0 or s is None or side not in ("long", "short"):
        return None
    b = DEFAULT_BUFFER_PCT if b is None or b < 0 else b
    d = 1 if side == "long" else -1
    stop_dist, liq_dist = d * (e - s), d * (e - liq)
    if stop_dist <= 0:   # the stop was moved past the entry: a loss cannot reach it first
        state = "ok"
    elif liq_dist <= stop_dist * (1 + _TOL):
        state = "before"
    elif liq_dist < stop_dist * (1 + b / 100) * (1 - _TOL):
        state = "near"
    else:
        state = "ok"
    where = f"the venue liquidates this {side} at {_p(liq)}, the stop is at {_p(s)}"
    says = {"before": f"The venue's liquidation comes before the stop: {where}. If price gets there the venue "
                      f"closes it first, usually with a fee, and the loss is larger than planned. Nothing was "
                      f"closed: decide whether to add margin, close it, or keep it.",
            "near": f"The venue's liquidation is close to the stop: {where}.",
            "ok": f"The venue's liquidation is past the stop: {where}."}[state]
    return {"state": state, "liquidation": liq, "stop": s, "says": says}
