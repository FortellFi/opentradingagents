"""Generic exits the engine adds on top of a strategy's own stop, target and exit signal.

The idea is the triple barrier of Hummingbot's PositionExecutor: a trade ends at its stop,
at its target, or when it has run out of time. A strategy already owns the first two (it
returns them from ``generate``). This module adds the third, the same way for every
strategy, so it is a setting rather than code each signal.py would write differently::

    exits:
      time_limit: 48        # close after 48 bars in the trade, or a duration: "2d", "36h"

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
"""
import math
import re
from typing import Any, Dict, List, Optional

#: Every exit this module knows. Each is off unless a strategy or config.yaml sets it.
KEYS = ("time_limit",)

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


def bars_held(opened_at_ms: int, candles: List[dict], timeframe: str) -> int:
    """Closed bars a live position has been held, counted as the backtest counts them: the
    bar it was opened in is bar 1 once it has closed. ``candles`` are closed bars, oldest
    first. A position older than the window counts the missing bars by the clock."""
    if not candles:
        return 0
    tf = _tf_ms(timeframe)
    entry_bar = (int(opened_at_ms) // tf) * tf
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
    return out
