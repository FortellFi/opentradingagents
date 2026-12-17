"""Generic exits the engine adds on top of a strategy's own stop, target and exit signal.

The idea is the triple barrier of Hummingbot's PositionExecutor: a trade ends at its stop,
at its target, or when it has run out of time, and its stop may trail the price once the
trade is in profit. A strategy already owns the stop and the target (it returns them from
``generate``). This module adds the time limit and the trailing stop, the same way for every
strategy, so they are settings rather than code each signal.py would write differently::

    exits:
      time_limit: 48        # close after 48 bars in the trade, or a duration: "2d", "36h"
      trailing_stop:
        activation_r: 1.0   # start trailing once the best close is 1R in the trade's favour
        distance_r: 0.5     # then keep the stop 0.5R behind the best close; it only tightens

R is the trade's own risk unit: the distance from the entry fill to the stop it was opened
with, which is also what the position was sized on. "1R in favour" therefore means "as much
profit as the trade was willing to lose", on every market and timeframe alike.

Off unless set. It can be set for one strategy (``exits:`` in strategy.md) or for every
strategy (``execution.exits`` in config.yaml). The strategy's own block wins key by key, and
``time_limit: null`` (or ``false``) in a strategy switches a global default off for it.

One meaning in the backtest, the paper track and live trading:

* **Bars held** counts closed bars from the entry bar. The entry fills at a bar's open, so at
  that bar's close the trade has been held for 1 bar. A duration is turned into bars of the
  strategy's timeframe, rounded up: ``"36h"`` on a 4h strategy is 9 bars.
* The limit is checked at the bar's **close**, after that bar's stop and target. A stop or
  target hit inside the bar wins, because it happened first.
* The backtest and paper close at that bar's close price, charged the run's fee and
  slippage. Live trading closes at market through the engine's normal close path just
  after the candle closes; the journal says ``reason: "time limit"``.
* The strategy decides at the same close with the position already flat. A strategy whose
  rules still say "long" therefore enters again at the next open. That is the strategy's
  decision, not the exit's.

The trailing stop, also one meaning everywhere:

* It is moved at a bar's **close**, from the best CLOSING price since entry, and applies from
  the next bar. Closing prices are what the live engine sees when it moves the stop, and a
  stop computed from a close can never sit past the price it is placed at.
* It never loosens: a new stop is only taken when it is tighter than the one in force. Once
  it has moved, a strategy's own same-side signal may tighten it further but not loosen it.
* Inside a bar the stop that was in force at its open is used, and the usual rule holds: when
  the stop and the target are both touched, the stop is assumed to fill first. The bar's
  high is never used to tighten the stop it is then tested against, which would assume an
  order of events the candle does not show.
* A trade closed by a stop the trail has moved is labelled ``trailing_stop`` in the backtest
  and "trailing stop hit at the exchange" live, not a plain stop-loss.
* Live, the stop is moved AT THE VENUE through the adapter's ``move_stop``. A venue that
  cannot move a stop is refused at the moment a trailing strategy is sent to trade on it. If
  a move fails, the old stop stays in force, a ``failed`` event is journalled, and the move
  is tried again at the next bar. The stop in force is kept in positions.json, so a restart
  keeps it.
"""
import math
import re
from typing import Any, Dict, List, Optional

#: Every exit this module knows. Each is off unless a strategy or config.yaml sets it.
KEYS = ("time_limit", "trailing_stop")
TRAIL_KEYS = ("activation_r", "distance_r")

_DURATION_RE = re.compile(r"^(\d+)([mhdw])$")
_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}


def _off(v: Any) -> bool:
    """None or false: switched off. By identity, so ``0`` is refused rather than read as off."""
    return v is None or v is False


def _tf_ms(timeframe: str) -> int:
    return int(timeframe[:-1]) * _UNIT_MS[timeframe[-1]]


def validate(block: Any, where: str = "exits") -> List[str]:
    """Problems with an ``exits:`` block, in words a user can act on. Empty when fine."""
    if _off(block):
        return []
    if not isinstance(block, dict):
        return [f"{where} must be a mapping, e.g. {where}: {{time_limit: 48}}"]
    errors = []
    unknown = set(block) - set(KEYS)
    if unknown:
        errors.append(f"unknown {where} keys: {sorted(unknown)} (known: {', '.join(KEYS)})")
    tl = block.get("time_limit")
    if not _off(tl):
        if isinstance(tl, bool) or not isinstance(tl, (int, str)):
            errors.append(f"{where}.time_limit must be a number of bars (e.g. 48) or a duration "
                          f"(e.g. \"2d\", \"36h\"), got {tl!r}")
        elif isinstance(tl, int) and tl < 1:
            errors.append(f"{where}.time_limit must be at least 1 bar, got {tl}")
        elif isinstance(tl, str):
            m = _DURATION_RE.match(tl.strip())
            if not m or int(m.group(1)) < 1:
                errors.append(f"{where}.time_limit must be a duration such as \"90m\", \"36h\", \"2d\" "
                              f"or \"1w\", or a whole number of bars, got {tl!r}")
    errors.extend(_validate_trail(block.get("trailing_stop"), f"{where}.trailing_stop"))
    return errors


def _validate_trail(ts: Any, where: str) -> List[str]:
    if _off(ts):
        return []
    if not isinstance(ts, dict):
        return [f"{where} must be a mapping, e.g. {{activation_r: 1.0, distance_r: 0.5}}"]
    errors = []
    unknown = set(ts) - set(TRAIL_KEYS)
    if unknown:
        errors.append(f"unknown {where} keys: {sorted(unknown)} (known: {', '.join(TRAIL_KEYS)})")
    for k, low in (("activation_r", 0.0), ("distance_r", None)):
        v = ts.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            errors.append(f"{where}.{k} must be a number of R (stop distances), got {v!r}")
        elif low is None and v <= 0:
            errors.append(f"{where}.{k} must be more than 0 R, got {v}")
        elif low is not None and v < low:
            errors.append(f"{where}.{k} must be 0 R or more, got {v}")
    return errors


def own(block: Any) -> Dict[str, Any]:
    """A strategy's ``exits:`` as written, ready for :func:`merge`. ``exits: false`` (or
    ``off``) means every exit is switched off, global defaults included."""
    if block is False:
        return {k: None for k in KEYS}
    return dict(block or {})


def merge(default: Any, mine: Any) -> Dict[str, Any]:
    """The exits that apply: the strategy's own keys win, the rest come from the default.
    Only the exits that are on are kept, so an empty dict means "no extra exits"."""
    default = default if isinstance(default, dict) else {}
    mine = mine if isinstance(mine, dict) else {}
    out = {}
    for k in KEYS:
        v = mine[k] if k in mine else default.get(k)
        if not _off(v):
            out[k] = v
    return out


def effective(strategy: Any, cfg: Optional[Dict]) -> Dict[str, Any]:
    """The exits one strategy runs with under this config."""
    default = ((cfg or {}).get("execution") or {}).get("exits")
    return merge(default, getattr(strategy, "exits", None))


def time_limit_bars(rules: Optional[Dict], timeframe: str) -> Optional[int]:
    """The time limit as a number of bars of ``timeframe``; None when there is none."""
    tl = (rules or {}).get("time_limit")
    if _off(tl) or isinstance(tl, bool):
        return None
    if isinstance(tl, int):  # an invalid value is no limit, never a 1-bar one: validate says why
        return tl if tl >= 1 else None
    m = _DURATION_RE.match(str(tl).strip())
    if not m or int(m.group(1)) < 1:
        return None
    ms = int(m.group(1)) * _UNIT_MS[m.group(2)]
    return max(1, math.ceil(ms / _tf_ms(timeframe)))


def trailing(rules: Optional[Dict]) -> Optional[Dict[str, float]]:
    """The trailing stop as ``{"activation_r", "distance_r"}``; None when off or invalid (an
    invalid block is no trail at all in the engine, never a guessed one: validate says why)."""
    ts = (rules or {}).get("trailing_stop")
    if _off(ts) or _validate_trail(ts, "trailing_stop"):
        return None
    return {"activation_r": float(ts["activation_r"]), "distance_r": float(ts["distance_r"])}


def trail_stop(rules: Optional[Dict], side: str, entry: float, r_dist: float, best: float,
               stop: float) -> Optional[float]:
    """Where the stop should move to now, or None to leave it.

    ``entry`` is the fill, ``r_dist`` the distance to the stop the trade opened with (1R),
    ``best`` the best close since entry and ``stop`` the stop in force. The trail starts once
    ``best`` is ``activation_r`` R in favour and sits ``distance_r`` R behind it; a stop that
    would not be tighter than ``stop`` is never returned, so the stop only ever tightens."""
    t = trailing(rules)
    if not t or not r_dist or r_dist <= 0:
        return None
    d = 1 if side == "long" else -1
    if (best - entry) * d < t["activation_r"] * r_dist:
        return None
    candidate = best - d * t["distance_r"] * r_dist
    return candidate if (candidate - stop) * d > 0 else None


def tighter(side: str, a: Optional[float], b: Optional[float]) -> Optional[float]:
    """The tighter of two stops for ``side`` (the higher for a long, the lower for a short)."""
    if a is None or b is None:
        return a if b is None else b
    return max(a, b) if side == "long" else min(a, b)


def entry_bar_ts(opened_at_ms: int, timeframe: str) -> int:
    """The open time of the bar a live position was opened in: its entry bar."""
    tf = _tf_ms(timeframe)
    return (int(opened_at_ms) // tf) * tf


def bars_held(opened_at_ms: int, candles: List[dict], timeframe: str) -> int:
    """Closed bars a live position has been held, counted as the backtest counts them: the
    bar it was opened in is bar 1 once it has closed. ``candles`` are closed bars, oldest
    first. A position older than the window counts the missing bars by the clock."""
    if not candles:
        return 0
    tf = _tf_ms(timeframe)
    entry_bar = entry_bar_ts(opened_at_ms, timeframe)
    n = sum(1 for c in candles if c["ts"] >= entry_bar)
    if candles[0]["ts"] > entry_bar:
        n += (candles[0]["ts"] - entry_bar) // tf
    return n


def describe(rules: Optional[Dict], timeframe: str) -> List[str]:
    """The exits in plain words, one line each, for the CLI and the strategy page."""
    out = []
    n = time_limit_bars(rules, timeframe)
    if n:
        hours = n * _tf_ms(timeframe) / 3_600_000
        span = f"{hours / 24:g} days" if hours >= 48 else f"{hours:g} h"
        out.append(f"closes after {n} bar{'s' if n != 1 else ''} ({span}) if neither stop nor target hit")
    t = trailing(rules)
    if t:
        out.append(f"trails the stop {t['distance_r']:g}R behind the best close once {t['activation_r']:g}R "
                   f"in profit")
    return out
