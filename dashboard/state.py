"""Local state: config, ledger, intents and the append-only journal.

Everything lives in ``$OPENTRADINGAGENTS_HOME`` (default ``~/.opentradingagents``) so each trader's state stays
on their machine and the dashboard shows the same data whatever folder the agent runs in.
"""
import copy
import json
import math
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any, Callable, Dict, Iterator, List, Optional

from . import kept

try:
    import yaml
except ImportError:  # zero-dependency fallback
    from . import miniyaml as yaml  # type: ignore

try:
    import fcntl   # a lock across processes: the dashboard and the CLI both write config.yaml
except ImportError:  # Windows: only this process's own writers wait for each other
    fcntl = None  # type: ignore

from . import logchain

DEFAULT_CONFIG = {
    "data": {"source": "binance"},
    "account": {"starting_equity_usd": 10000.0},
    # Hard limits. They apply to every strategy, on top of each strategy's own risk block.
    "limits": {
        "max_risk_per_trade_usd": 100.0,
        "max_notional_usd": 5000.0,
        "max_open_positions": 3,
        "max_daily_loss_usd": 300.0,
        # The floor: stop everything once this much is lost on a connection since it was
        # added. null until the user sets it, and trading cannot be switched on without it.
        "max_total_loss_usd": None,
        "max_orders_per_hour": 20,
        "allowed_symbols": [],  # empty = any symbol
        # Optional caps on what is open as a whole, off (null) until the user picks a number.
        # Positions in markets that move together act like one big bet; these cap that bet.
        # The most lost if every open stop is hit, this entry included, across all connections:
        "max_open_risk_usd": None,
        # The most positions open on one side (long or short) at once, across all connections:
        "max_same_side_positions": None,
        # Always on: an entry is refused when the stops open on its connection plus its own
        # could lose more than the room left before your floor or the exchange's. Stops fill
        # past their price in fast moves, so each counts this many percent worse. 0 = no allowance.
        "stop_overshoot_pct": 20.0,
        # A switch-off rule for every live strategy that has none of its own: once its own
        # closed live trades cross one of these, that strategy is switched to off (no new
        # entries; what it holds is still managed and exited). No defaults: null = no rule.
        # Set per strategy with `opentradingagents switch-off`. See dashboard/switchoff.py.
        "switch_off_max_drawdown_usd": None,
        "switch_off_max_losing_streak": None,
        "switch_off_min_win_rate_pct": None,     # together with ...
        "switch_off_min_win_rate_after": None,   # ... the number of trades to judge it from
        # Two OPTIONAL entry pauses, both off (null) until you switch them on. They refuse only
        # NEW entries; exits, stops, targets and anything already open are never touched. See
        # dashboard/pauses.py. Worked out from the trade journal each time, so they survive a restart.
        # Pause after stops, per connection: this many stop-outs (1 or more) pause new entries. null = off.
        "pause_after_stops": None,
        # N stops within this many hours pause new entries for this many hours. Both finite and
        # above 0. Ignored while pause_after_stops is null.
        "pause_stops_window_hours": 24.0,
        "pause_stops_hours": 24.0,
        # Pause after a loss, per strategy, market, side and connection: a losing close pauses
        # new entries on that side for this many candle closes (1 or more) of the strategy's
        # timeframe. null = off.
        "pause_after_loss_candles": None,
    },
    # Pass rules: what a backtest must clear before an idea is worth forward-testing. The
    # user moves these and watches strategies qualify or stop qualifying, which is how
    # someone who has never traded learns what "steadiness" costs.
    "rules": {
        "sharpe_min": 1.0,
        "max_drawdown_pct": 15.0,
        # Absolute, not per year: telling skill from luck needs a sample whatever the
        # timeframe. It does mean a slow strategy needs a long window to qualify at all --
        # a daily strategy over one year of bars cannot reach 80 trades however good it is.
        "trades_min": 80,
        "profit_factor_min": 1.2,
        # Opt-in. The lowest Deflated Sharpe Ratio (the trials-corrected chance the edge is
        # real, 0..1) a backtest may have and still pass. null leaves it off, so a run is
        # never failed on it until the user sets a floor; it is always reported either way.
        "deflated_sharpe_min": None,
    },
    # When a forward test has run long enough to risk real money on. Separate from the pass
    # rules on purpose: those judge a backtest, these judge a paper run.
    "promotion": {
        "paper_days_min": 30,
        "paper_trades_min": 20,
        # A forward test that lost money is not ready however long it ran: net result after
        # costs must clear this %. 0.0 means "must not have lost money" -- break-even passes.
        "paper_profit_min_pct": 0.0,
    },
    "execution": {
        # Entries are limit orders that only fill within this % of the current price (the rest is
        # cancelled), so a thin or jumpy order book can never give a terrible fill.
        "max_slippage_pct": 0.2,
        # Polled venues (Fortell etc.) deliver 1m signals late, so by the time an entry is placed
        # (e.g. after your approval) price has moved. We do NOT drop the trade: we re-size at the
        # current price so the risk stays within your per-trade limit, then place it. The size is
        # never raised above what was sized / approved (an adverse move may only shrink it).
        # Two bounds, measured in fractions of the original stop distance, decide when to refuse:
        # how far price may move TOWARD the stop (adverse) before the setup is too far gone to enter,
        "max_adverse_drift": 0.5,
        # and how far it may run OUR WAY (favourable) before entering now would be chasing.
        "max_favourable_drift": 1.0,
        # If nothing fills within max_slippage_pct, try again this many more times with a fresh
        # price (re-checking the setup is still valid each time) before giving up.
        "nofill_retries": 2,
        # An entry the venue could not take for a passing reason (busy, not reachable) and surely
        # did not place is tried again after 1, 3 and 8 minutes, but no later than this share of the
        # signal's candle: 0.1 is 24 minutes on 4h, 6 on 1h. Then you are asked. 0 = never on its
        # own, only asked. See dashboard/entry_retry.py.
        "entry_retry_cutoff": 0.1,
        # An entry is refused when the exchange would liquidate it before its stop, or less than
        # this far past the stop, in percent of the entry-to-stop distance (dashboard/liquidation.py).
        # 20 matches the room check's allowance for a stop that fills late (limits.stop_overshoot_pct).
        "liquidation_buffer_pct": 20.0,
        # The venue whose costs backtests and paper charge when a strategy is not set to trade
        # anywhere yet: a venue name or one of your connections. Unset = your only connected
        # venue, else a typical cost with a warning (see dashboard/costs.py).
        "venue": None,
        # Fee and slippage, per side, in basis points. 0 or unset means the usual cost of the
        # venue above, so a result is never the costless best case. Set a positive number here
        # to pin your own for every run.
        "fee_bps": 0.0,
        "slippage_bps": 0.0,
        # What a stop costs when it is hit as the US stock market opens, on a stock that trades 24/7:
        # the price jumps there, so the trade loses this much more than planned, in R (0.25 = 1.25
        # times the planned loss). Backtests and new paper runs charge it as its own cost line; it
        # never touches a live order, crypto, commodities or daily candles. 0 or off = not charged.
        # Measured, with its spread, in docs/stock-hours.md.
        "open_stop_extra_r": 0.25,
        "intent_ttl_minutes": 15,
        # Seconds between checks that each open position is still open at the exchange (its
        # stop or target may have fired there). Unset = the venue's own pace: 15 s, or 60 s on
        # venues that run stops on their own server and meter every call (Fortell).
        "reconcile_seconds": None,
        # Extra exits every strategy gets unless its own strategy.md ``exits:`` says otherwise
        # (see dashboard/exits.py). Empty = off. Example: {time_limit: "2d"} closes any trade
        # still open after two days if neither its stop nor its target was hit.
        "exits": {},
        # What was tested is what trades (see dashboard/versions.py). On: each running strategy is
        # evaluated from a copy of its rules saved when it started, and an edit to its files
        # reaches it only when you switch it. Off: paper follows the files, as it used to, for
        # developing on paper. A live strategy follows them only when you said so
        # (`opentradingagents version-lock --off --confirm-switch`), never because of this alone.
        "lock_version": True,
    },
    # The scheduled, honest review of your own journal (see dashboard/review.py). Read-only: it
    # reports on what already happened and never places, closes or changes anything. ``every``
    # is the cadence (off | daily | weekly | days); ``days`` is the window it looks back over,
    # not the cadence. ``at``/``timezone`` are the local time of day it runs. Off by default.
    "review": {
        "every": "off",          # off | daily | weekly | days
        "interval_days": 1,      # for every: days -- run every N days (1 = daily)
        "weekday": 6,            # for every: weekly -- 0 = Monday .. 6 = Sunday
        "at": "18:00",           # local time of day, HH:MM
        "timezone": "UTC",       # IANA zone name, e.g. Asia/Kolkata (read with zoneinfo)
        "days": 7,               # how many days back each review looks
        "keep": 30,              # how many stored reports to keep
    },
    # Seeing the dashboard from another device (``dashboard --remote``, see dashboard/remote.py).
    # Nothing here is used unless remote access is started. These two are the MOST the link may
    # do; what is in force is the lower of them and what a dashboard page approved with the
    # user's passphrase, read on every request. Raising one by hand here changes nothing, and
    # the CLI may only lower (``remote --access read``).
    "remote": {
        "access": "read",        # read: see only | view: also Stop all trading | full: all but keys
        "allow_keys": False,     # true: exchange keys may be entered over the link (needs full)
        "port": 8766,            # the remote listener's own loopback port; the tunnel points here
        "public_host": None,     # the host name your own tunnel or private network uses, if any
    },
}


#: Which way each hard limit may move when an agent uses the CLI (``opentradingagents limits
#: --set``). The CLI may only make a limit the same or stricter; loosening a limit, or setting
#: the floor for the first time, has to happen in the dashboard, where the user is. The
#: dashboard endpoint is unaffected by this table and can still loosen.
#:
#: Directions:
#:   "lower"  -- a money or count cap: a smaller number can only lose or do less, so the new
#:               value must be <= the current one.
#:   "subset" -- an allow-list of symbols: fewer symbols is stricter, so the new list must be
#:               a subset of the current one. An empty list means "any symbol" (the loosest
#:               state), so going from a named list back to empty is a loosening.
#:   "floor"  -- the total-loss floor (``max_total_loss_usd``): lowering it is stricter and is
#:               allowed; setting it when it is unset, or raising it, is refused and pointed at
#:               the dashboard, which asks for it when a connection is made.
#:   "optional_cap" -- a cap that is off while null (``max_open_risk_usd``,
#:               ``max_same_side_positions``, ``pause_after_stops``: fewer stops before the
#:               pause switches more entries off; ``switch_off_max_drawdown_usd``,
#:               ``switch_off_max_losing_streak``, ``switch_off_min_win_rate_after``: a smaller
#:               number switches a strategy off sooner). Null to a number switches the cap on,
#:               which is stricter; a number to a smaller one is stricter. A number back to null,
#:               or to a larger number, is a loosening.
#:   "higher" -- a safety allowance where a bigger number is stricter (``stop_overshoot_pct``:
#:               every open stop counts this many percent worse in the room check;
#:               ``pause_stops_window_hours`` and ``pause_stops_hours``: a longer window or
#:               pause switches more entries off). Raising it is allowed; lowering it, or 0 to
#:               switch the allowance off, is a loosening.
#:   "optional_min" -- a minimum that is off while null (``pause_after_loss_candles``: more
#:               candles paused after a loss switches more entries off;
#:               ``switch_off_min_win_rate_pct``: a higher win rate to stay on switches a
#:               strategy off sooner). Null to a number, or a number to a larger one, is
#:               stricter. A number back to null, or to a smaller one, is a loosening.
#:
#: Fail closed: a limit with no entry here, or with a direction this code does not know, is
#: refused by the CLI and has to be changed in the dashboard. Every new hard limit must
#: declare its direction here, so the safe way to move it is a deliberate choice and never
#: an accident of a key being forgotten.
LIMIT_DIRECTION = {
    "max_risk_per_trade_usd": "lower",
    "max_notional_usd": "lower",
    "max_open_positions": "lower",
    "max_daily_loss_usd": "lower",
    "max_total_loss_usd": "floor",
    "max_orders_per_hour": "lower",
    "allowed_symbols": "subset",
    "max_open_risk_usd": "optional_cap",
    "max_same_side_positions": "optional_cap",
    "stop_overshoot_pct": "higher",
    "switch_off_max_drawdown_usd": "optional_cap",
    "switch_off_max_losing_streak": "optional_cap",
    "switch_off_min_win_rate_pct": "optional_min",
    "switch_off_min_win_rate_after": "optional_cap",
    "pause_after_stops": "optional_cap",
    "pause_stops_window_hours": "higher",
    "pause_stops_hours": "higher",
    "pause_after_loss_candles": "optional_min",
}

#: The optional entry-pause limits (see dashboard/pauses.py). They refuse new entries after a
#: run of stops or a loss; they are NOT money limits, so choosing a pause alone must not make
#: the app read the user as having chosen their money limits (``limits_are_default`` skips them).
PAUSE_LIMIT_KEYS = ("pause_after_stops", "pause_stops_window_hours", "pause_stops_hours",
                    "pause_after_loss_candles")

#: Limit keys whose consumer (``risk.check``) reads ``abs(value)``, so a stored negative
#: reads as its magnitude. We compare a proposed change against ``abs(current)`` for these,
#: so a negative cannot sneak a larger magnitude past the direction check.
_ABS_LIMITS = {"max_daily_loss_usd", "max_total_loss_usd"}

#: Zero is the strictest value, not "unlimited": ``risk.check`` blocks when the live count or
#: loss reaches the cap, so a cap of 0 blocks everything (0 open positions, $0 of loss). So a
#: value check only has to reject non-finite and negative numbers, never 0.


#: Which way each pass rule gets stricter: "higher" (a minimum) or "lower" (a maximum). A rule that
#: is null is off. A rule with no entry here counts as looser either way, so a new one must say.
RULE_DIRECTION = {
    "sharpe_min": "higher",
    "max_drawdown_pct": "lower",
    "trades_min": "higher",
    "profit_factor_min": "higher",
    "deflated_sharpe_min": "higher",
}


def rules_loosening_reason(proposed: Dict[str, Any], current: Dict[str, Any]) -> Optional[str]:
    """``None`` when every proposed pass rule is equal or stricter, else one plain sentence naming
    the first that is looser. The rules' sibling of ``limits_loosening_reason``."""
    for key, value in proposed.items():
        now = current.get(key)
        try:
            new = None if value is None else float(value)
        except (TypeError, ValueError):
            new = math.nan   # not a number: judged as looser, never let through as "no change"
        if new == now or (now is None and new is not None and math.isfinite(new) and key in RULE_DIRECTION):
            continue
        higher = RULE_DIRECTION.get(key) == "higher"
        if (new is None or not math.isfinite(new) or key not in RULE_DIRECTION
                or (new < now if higher else new > now)):
            return (f"{key} from {_fmt_amount(now)} to {_fmt_amount(value)} makes a pass rule looser; "
                    f"change it in the dashboard (the pass rules on the Desk)")
    return None


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _fmt_amount(v: Any) -> str:
    """Show 6.0 as 6 but 6.5 as 6.5, so a refusal reads the way a person wrote the number."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def limits_loosening_reason(proposed: Dict[str, Any], current: Dict[str, Any]) -> Optional[str]:
    """Return ``None`` when every proposed hard-limit change is equal or stricter, else one
    plain sentence naming the first change that loosens a limit and where to go instead.

    ``current`` is the ``limits`` block as it stands now; ``proposed`` is the subset of keys
    being set. The CLI uses this to refuse a whole command before writing anything, so an
    agent driving the CLI can only tighten the hard limits."""
    dash = "change it in the dashboard (Connections, Limits)"
    for key, new in proposed.items():
        direction = LIMIT_DIRECTION.get(key)
        if direction is None:
            # No declared direction: the CLI cannot tell tighter from looser, so it refuses.
            return f"{key} has no known safe direction, so the CLI cannot change it; {dash}"
        now = current.get(key)
        # While the stops pause is currently off, its two hour settings do nothing, so changing
        # them either way loosens no live limit: allow it, so an agent can set the stops pause and
        # the user's own hours in one command. Judge by the CURRENT value only, never the proposed
        # one in the same command. Once the pause is on, the "higher" rule below binds as usual.
        if key in ("pause_stops_window_hours", "pause_stops_hours") and current.get("pause_after_stops") is None:
            continue
        if direction == "lower":
            if not _is_number(new):
                return f"{key} must be an amount; {dash}"
            if not math.isfinite(new):
                return f"{key} must be a finite amount, not {new}; {dash}"
            if new < 0:
                return f"{key} must be zero or more, not {_fmt_amount(new)}; {dash}"
            # The consumer abs()es some caps, so a stored negative reads as its magnitude:
            # compare against that magnitude so a bigger one cannot pass as "not greater".
            ref = abs(now) if (key in _ABS_LIMITS and _is_number(now)) else now
            if _is_number(ref) and new > ref:
                return (f"raising {key} from {_fmt_amount(ref)} to {_fmt_amount(new)} "
                        f"loosens a limit; {dash}")
        elif direction == "floor":
            if now is None:
                return (f"setting the {key} floor for the first time has to be done in the "
                        f"dashboard, which asks for it when you connect (Connections, Limits)")
            if not _is_number(new):
                return (f"the {key} floor can only be lowered from the CLI, not cleared; {dash}")
            if not math.isfinite(new):
                return f"the {key} floor must be a finite amount, not {new}; {dash}"
            if new <= 0:
                return (f"the {key} floor must be more than zero, not {_fmt_amount(new)}; {dash}")
            ref = abs(now) if _is_number(now) else now
            if _is_number(ref) and new > ref:
                return (f"raising the {key} floor from {_fmt_amount(ref)} to "
                        f"{_fmt_amount(new)} loosens a limit; {dash}")
        elif direction == "subset":
            new_list = new if isinstance(new, list) else []
            now_list = now if isinstance(now, list) else []
            if not now_list:
                continue  # current empty = any symbol allowed; any named list is stricter
            if not new_list:
                return (f"clearing {key} back to any symbol loosens a limit; {dash}")
            added = [s for s in new_list if s not in now_list]
            if added:
                return (f"adding {', '.join(map(str, added))} to {key} loosens a limit; {dash}")
        elif direction == "optional_cap":
            if now is not None and not _is_number(now):
                # A stored value that is not a number cannot be compared, so the CLI cannot
                # tell a tighter value from a looser one. For an exposure cap the check also
                # refuses every entry while it is so, and any change from here could loosen
                # that. The user fixes it in the dashboard.
                return f"{key} is set to {now!r}, which is not a number; {dash}"
            if new is None:
                if now is not None:
                    return (f"switching {key} off (it is {_fmt_amount(now)} now) loosens a "
                            f"limit; {dash}")
                continue  # already off: no change
            if not _is_number(new):
                return f"{key} must be an amount, or null; {dash}"
            if not math.isfinite(new):
                return f"{key} must be a finite amount, not {new}; {dash}"
            if new <= 0:
                return f"{key} must be more than zero, not {_fmt_amount(new)}; {dash}"
            if now is not None and new > now:
                return (f"raising {key} from {_fmt_amount(now)} to {_fmt_amount(new)} "
                        f"loosens a limit; {dash}")
        elif direction == "higher":
            # Missing means the consumer's default applies, so compare against that.
            ref = DEFAULT_CONFIG["limits"].get(key) if now is None else now
            if not _is_number(ref):
                return f"{key} is set to {now!r}, which is not a number; {dash}"
            if not _is_number(new):
                return f"{key} must be an amount; {dash}"
            if not math.isfinite(new):
                return f"{key} must be a finite amount, not {new}; {dash}"
            if new < 0:
                return f"{key} must be zero or more, not {_fmt_amount(new)}; {dash}"
            if new < ref:
                return (f"lowering {key} from {_fmt_amount(ref)} to {_fmt_amount(new)} "
                        f"loosens a limit; {dash}")
        elif direction == "optional_min":
            if now is not None and not _is_number(now):
                return f"{key} is set to {now!r}, which is not a number; {dash}"
            if new is None:
                if now is not None:
                    return (f"switching {key} off (it is {_fmt_amount(now)} now) loosens a "
                            f"limit; {dash}")
                continue  # already off: no change
            if not _is_number(new):
                return f"{key} must be an amount, or null; {dash}"
            if not math.isfinite(new):
                return f"{key} must be a finite amount, not {new}; {dash}"
            if new <= 0:
                return f"{key} must be more than zero, not {_fmt_amount(new)}; {dash}"
            if now is not None and new < now:
                return (f"lowering {key} from {_fmt_amount(now)} to {_fmt_amount(new)} "
                        f"loosens a limit; {dash}")
        else:
            # A direction this code does not handle: fail closed.
            return f"{key} has no known safe direction, so the CLI cannot change it; {dash}"
    return None


def _pid_alive(pid: Any) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True            # the process exists, owned by another user
    except OSError:
        return False
    return True


#: Set inside ``read_only()``: nothing under the app home is created, changed or locked.
READ_ONLY = False


@contextmanager
def read_only() -> Iterator[None]:
    """For a command that only reports (``next``): whatever it reads on the way may not save,
    cache or journal anything. Process wide, so for a one-shot command, never the dashboard."""
    global READ_ONLY
    was, READ_ONLY = READ_ONLY, True
    try:
        yield
    finally:
        READ_ONLY = was


def home() -> Path:
    p = Path(os.environ.get("OPENTRADINGAGENTS_HOME", Path.home() / ".opentradingagents"))
    if not READ_ONLY:
        p.mkdir(parents=True, exist_ok=True)
    return p


def safe_name(s: str) -> str:
    """A symbol made safe to drop inside a cache file name: no directory separator and no ``..`` to
    climb out of the cache folder, and no control character. A normal ticker (letters, digits and
    ``.``, ``:``, ``-``) is unchanged, so cache files written before are still found."""
    s = str(s).replace("\\", "/")
    s = "".join("_" if (ch == "/" or ord(ch) < 32) else ch for ch in s)
    while ".." in s:
        s = s.replace("..", "_")
    return s or "_"


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def config_path() -> Path:
    return home() / "config.yaml"


def load_config() -> Dict[str, Any]:
    p = config_path()
    user = yaml.safe_load(p.read_text()) if p.exists() else {}
    return _deep_merge(DEFAULT_CONFIG, user or {})


#: The config sections ``init --force`` keeps from the file it replaces: each one guards trading, or
#: says what the remote link may do.
KEPT_ON_RESET = ("limits", "promotion", "rules", "execution", "remote")


def init_config(force: bool = False) -> Path:
    """Write config.yaml with the shipped defaults. With ``force`` over an existing file, the
    hard limits, the paper gate (``promotion``), the pass rules and the execution guards found
    in it are kept: a reset must never loosen one the user chose (it is an ordinary CLI command,
    and the CLI may only tighten). A file that cannot be read is left as it is rather than
    replaced, since what it holds could not be kept."""
    p = config_path()
    if p.exists() and not force:
        return p
    with _config_lock():
        return _write_defaults(p)


def _write_defaults(p: Path) -> Path:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if p.exists():
        try:
            user = yaml.safe_load(p.read_text())
        except Exception as e:  # noqa: BLE001 - any parse error: keep the file
            raise ValueError(f"{p} cannot be read, so --force would lose the limits in it; fix the "
                             f"file, or change the limits in the dashboard") from e
        if user is not None and not isinstance(user, dict):
            raise ValueError(f"{p} is not a mapping, so --force would lose the limits in it; fix the "
                             f"file, or change the limits in the dashboard")
        for section in KEPT_ON_RESET:
            kept = (user or {}).get(section)
            if kept is not None and not isinstance(kept, dict):
                raise ValueError(f"the {section} in {p} are not a mapping, so --force would lose them; "
                                 f"fix them in the file or the dashboard")
            if section == "remote" and kept is None and section in (user or {}):
                kept = {"access": "read"}   # an emptied block is in force as read only: keep it so
            cfg[section] = _deep_merge(DEFAULT_CONFIG[section], kept or {})
    tmp = p.with_suffix(".tmp")
    tmp.write_text("# opentradingagents config. Hard limits here override every strategy.\n"
                   + yaml.safe_dump(cfg, sort_keys=False))
    tmp.replace(p)
    return p


def _answered_any(prefix: str) -> bool:
    """Whether an onboarding question that writes under ``prefix`` was answered. Someone
    who picks exactly the shipped number has still decided; see ``_mark_answered``."""
    done = set(read_json("profile.json", {}).get("answered", []))
    return any(q["key"] in done and q["writes"].startswith(prefix) for q in ONBOARDING)


def limits_are_default() -> bool:
    """True while every hard limit is still the number this shipped with and nobody was
    asked. A default is not a decision: an agent that sees this should ask before anything
    trades."""
    if _answered_any("config:limits."):
        return False
    lim = load_config()["limits"]
    # The optional entry pauses are not money limits: switching one on is not the user choosing
    # their risk numbers, so it must not flip this to "chosen" on its own.
    return all(lim.get(k) == v for k, v in DEFAULT_CONFIG["limits"].items()
               if k not in PAUSE_LIMIT_KEYS)


def per_trade_chosen() -> bool:
    """Whether the user has CHOSEN how much to lose on a single trade. It is never invented: the
    shipped number does not count, and neither does a CLI tighten (an agent holding a number
    down is not the user choosing their risk). It counts only when the user set it on the dashboard
    page -- Settings or the connect window -- or when it was already recorded in the profile before
    this gate existed (those keep counting, however they were given). Read by
    ``deployments.go_live`` so live cannot start on a per-trade loss the user never chose.

    The signal is a dedicated ``per_trade_chosen`` flag in profile.json, so it stays separate from
    the plain "answered" list (which also goes True on a CLI tighten and drives the softer
    ``limits_are_default`` nag). The flag is set True only by a page write, and never pulled back to
    False by a later tighten. A profile from before the flag existed is grandfathered: if it has the
    question in "answered" at all, the past answer counts."""
    p = read_json("profile.json", {})
    flag = p.get("per_trade_chosen")
    if flag is not None:
        return bool(flag)
    return "risk_per_trade_usd" in set(p.get("answered", []))      # grandfather a pre-flag answer


def _edit_profile(change: Callable[[Dict[str, Any]], None]) -> None:
    """Read, change and write profile.json with one writer at a time: the page, a command and the
    engine all write it, and two at the same moment lost an answer or left a file that could not be
    read. Every change of the profile goes through here so they share the one lock."""
    with exclusive("profile.json"):
        p = read_json("profile.json", {})
        change(p)
        write_json("profile.json", p)


def _record_per_trade_answer(from_page: bool) -> None:
    """Record the per-trade answer and its live-gate flag TOGETHER, in one locked read-change-write
    of profile.json. Doing both in one write is what closes the gap: with two writes, a stop in
    between (or a stale copy from another process) could leave ``answered`` holding the key with no
    flag, which ``per_trade_chosen`` would then read as an old answer and unlock live on a tighten.

    The flag is worked out from the SAME copy that is written, and is always stored explicitly from
    now on (True or False). So a page choice sets it True; a tighten that is the FIRST time the
    question is answered stores False; and a tighten over an answer that was already chosen (an
    explicit flag, or a pre-flag profile that already held the key) keeps it True. A missing flag
    therefore means only a profile written before this gate existed."""
    def change(p: Dict[str, Any]) -> None:
        prior = p.get("answered", [])
        was_answered = "risk_per_trade_usd" in prior
        flag = p.get("per_trade_chosen")
        already = bool(flag) if flag is not None else was_answered    # grandfather a pre-flag answer
        p["answered"] = [k for k in prior if k != "risk_per_trade_usd"] + ["risk_per_trade_usd"]
        p["per_trade_chosen"] = bool(from_page) or already            # always stored explicitly now
        p.setdefault("onboarded_at", int(time.time()))
    _edit_profile(change)


def mark_per_trade_chosen() -> None:
    """The user chose their per-trade loss on the dashboard page (Settings or the connect window),
    which is what lets live start. Records the answer and the live-gate flag in one write."""
    _record_per_trade_answer(True)


def rules_are_default() -> bool:
    """True while nobody has chosen what "good enough to forward-test" means. Same reasoning
    as the limits: a shipped number is not the user's judgement -- but a user who was asked
    and chose the shipped numbers has made one."""
    if _answered_any("config:rules"):
        return False
    r = load_config()["rules"]
    return all(r.get(k) == v for k, v in DEFAULT_CONFIG["rules"].items())


#: The three kinds of goal. They shape the rest of onboarding, not just the words: a person
#: who only wants to watch (``learn``) or to test an idea (``test``) is asked nothing about a
#: venue, risk per trade or the loss floor yet -- those come when they decide to trade. A
#: person who wants to trade an account (``trade``) is asked everything.
GOAL_KINDS = ("learn", "test", "trade")

#: Beyond the goal itself, which onboarding questions each goal kind needs answered before the
#: user is set up. The money and venue questions (venues, risk per trade, the floor) belong to
#: ``trade`` only: a beginner who just wants to see how it works must not be handed a question
#: about money they have not decided to risk. The floor is never defaulted and never decided by
#: an agent, wherever it is asked (see ``answer`` and ``_answer_limit``).
_GOAL_NEEDS = {
    "learn": ("experience", "trader_type", "rules"),
    "test": ("experience", "trader_type", "rules"),
    "trade": ("experience", "trader_type", "venues", "rules",
              "risk_per_trade_usd", "max_total_loss_usd"),
}

#: Which onboarding questions still BLOCK onboarding (land in ``missing``) and so open the
#: short first screens. Only the goal does: experience, trader type and the pass rules are
#: answered under Your profile; the venue is offered but a person may say
#: "Decide later" or Skip; the per-trade loss is asked while connecting and the total-loss floor
#: is optional on screen one. None of those blocks setup any more, but each is still answerable in
#: its own place and still takes full effect there. The two that guard real money are not left to a
#: default: the floor is required at the connect door, the go-live door and at order time
#: (``deployments.go_live``/``risk.check``), and the per-trade loss must be chosen before going
#: live (``per_trade_chosen`` + ``deployments.go_live``). So moving them out of ``missing`` shortens
#: setup without letting anything trade on a number the user never chose.
_GOAL_REQUIRES = {"learn": (), "test": (), "trade": ()}

#: A goal in the user's own words is plain text, treated as DATA everywhere (escaped on the
#: page, never fed to an agent as an instruction). Capped so a pasted essay cannot bloat the
#: profile or a journal line.
GOAL_MAX_LEN = 280


def valid_goal_kind(v: Any) -> Optional[str]:
    """The cleaned goal kind, or ``None`` when it is not one of the three."""
    return v if v in GOAL_KINDS else None


def clean_goal_text(v: Any) -> str:
    """A goal in the user's words, trimmed and capped. Never raises: empty is allowed (the
    kind is the part that is required). Control characters are stripped so a goal cannot carry
    a newline into a one-line journal entry; it is still only ever data, never an instruction."""
    s = "" if v is None else str(v)
    s = "".join(ch for ch in s if ch >= " " or ch == " ").strip()
    return s[:GOAL_MAX_LEN].strip()


#: The onboarding interview, defined once and read by both the chat and the dashboard.
#:
#: The user answers these in whichever place they happen to be, and sees the same questions in
#: the other. That is the whole point of defining them here rather than in the page: two copies
#: would drift, and a user asked the same thing twice in different words learns that nothing is
#: listening.
#:
#: It starts with the GOAL: most people do not arrive with a trading idea, they arrive with a
#: purpose ("grow a small account", "just show me how it works"). The goal is where the one
#: path -- Setup, Describe, Backtest, Paper, Live -- begins and what it is measured against.
#: The goal's ``kind`` then decides which of the questions below are needed now (see
#: ``_GOAL_NEEDS``), so a beginner is never faced with a question they cannot answer.
#:
#: ``writes`` says where an answer lands -- the profile, which only shapes how Claude talks,
#: or the config, which decides what the software will actually do with money. Three of them
#: are money, and they are asked plainly because a number nobody chose is not a decision.
ONBOARDING = (
    {"key": "goal", "step": 1, "from_chat": True, "kind": "goal",
     "writes": "profile:goal",
     "ask": "What do you want to do here?",
     "why": "This is where everything starts. Say it in your own words, then pick the closest "
            "fit. You can change it any time, and your agent reads it before it builds anything.",
     "kinds": (("learn", "See how it works",
                "No money yet. Watch your agent build a strategy, test it and run it on paper."),
               ("test", "Test an idea",
                "You have a trading idea and want an honest answer on whether it holds up."),
               ("trade", "Trade an account",
                "Trade an account and try to grow it. You connect the account yourself, later.")),
     # Each example is a short chip (2 to 4 words), the full sentence it drops into the box, and
     # the kind it stands for, so a tap fills the words and picks the kind in one move. OTA's own
     # examples name no single exchange; a venue's own example arrives through its catalog goals.
     "examples": (("Grow an account", "Grow a small account slowly and carefully.", "trade"),
                  ("Test an idea", "Test whether my moving-average crossover idea actually works.", "test"),
                  ("Just show me", "Just show me how all of this works.", "learn"))},
    {"key": "experience", "step": 2, "from_chat": True, "kind": "one",
     "writes": "profile:experience",
     "ask": "How much trading have you done?",
     "why": "This sets how much your agent explains along the way. You can change it any time.",
     "options": (("none", "Never traded", "I want to learn by doing, with guard rails."),
                 ("some", "Some experience", "I have placed trades and know the basics."),
                 ("pro", "Experienced", "I know what a stop and a drawdown are. Skip the primers."))},
    {"key": "trader_type", "step": 3, "from_chat": True, "kind": "one",
     "writes": "profile:trader_type",
     "ask": "What kind of trader are you, or want to be?",
     "why": "Your agent uses this to pick timeframes and suggest sensible ideas. Not sure? Let "
            "your agent decide from your goal. That is a real choice, and it is recorded.",
     "options": (("scalp", "Scalper", "Many quick trades, minutes at a time."),
                 ("day", "Day trader", "In and out within the session."),
                 ("swing", "Swing trader", "Holding for days to weeks."),
                 ("position", "Position trader", "Weeks to months, fewer decisions."),
                 ("algo", "Algo-curious", "I have ideas and want them tested properly."),
                 ("agent", "Let your agent decide", "Pick the style from my goal. I will trust it."))},
    {"key": "venues", "step": 4, "from_chat": False, "kind": "many",
     "writes": "profile:venues",
     "ask": "Where would you like to trade?",
     "why": "Nothing is connected yet - you do that yourself on the Connections page, with "
            "your own login. Your agent never handles credentials.",
     "options": (("binance", "Binance", "Crypto spot and futures"),
                 ("fortell", "Fortell Finance", "Futures, prop evaluations, US stocks"),
                 ("later", "Decide later", "Paper trading works without a broker"))},
    {"key": "rules", "step": 5, "from_chat": False, "kind": "rules",
     "writes": "config:rules",
     "ask": "How strict should your agent be before an idea moves to paper?",
     "why": "An idea must clear all four of these in its test. You can change them later on "
            "the Desk, and moving one re-decides every strategy."},
    {"key": "risk_per_trade_usd", "step": 6, "from_chat": False, "kind": "money",
     "writes": "config:limits.max_risk_per_trade_usd",
     "ask": "How much are you willing to lose on a single trade?",
     "why": "Your agent will refuse to write strategies that risk more than this without asking."},
    {"key": "max_total_loss_usd", "step": 7, "from_chat": False, "kind": "money",
     "writes": "config:limits.max_total_loss_usd",
     "ask": "And if you lose this much in total, stop everything?",
     "why": "The floor. Trading cannot be switched on until you have chosen it: once it is "
            "reached, your agent closes every position it opened and places nothing new until "
            "you raise it or re-measure the account in the dashboard."},
)

#: What the profile remembers about the person. Everything else an answer touches is config,
#: because it decides what happens to money rather than how Claude talks. ``onboarding_seen``: the short
#: first screens were gone through or skipped, so they never open by themselves again. ``goal_kind`` rides
#: alongside the free-text ``goal`` (both written by the one ``goal`` question).
PROFILE_FIELDS = tuple(q["key"] for q in ONBOARDING if q["writes"].startswith("profile:")) + ("goal_kind", "notes", "onboarding_seen")

_BY_KEY = {q["key"]: q for q in ONBOARDING}


def profile() -> Dict[str, Any]:
    p = read_json("profile.json", {})
    return {"onboarded": bool(p.get("onboarded_at")), **p}


def set_profile(**fields) -> Dict[str, Any]:
    unknown = set(fields) - set(PROFILE_FIELDS)
    if unknown:
        raise ValueError(f"unknown profile field(s): {', '.join(sorted(unknown))}. "
                         f"Known: {', '.join(PROFILE_FIELDS)}")
    if "goal_kind" in fields and fields["goal_kind"] is not None and valid_goal_kind(fields["goal_kind"]) is None:
        raise ValueError(f"goal_kind must be one of: {', '.join(GOAL_KINDS)}")
    if "goal" in fields and fields["goal"] is not None:
        fields = {**fields, "goal": clean_goal_text(fields["goal"])}

    if fields.get("onboarding_seen") is not None:
        fields = {**fields, "onboarding_seen": bool(fields["onboarding_seen"])}

    def change(p: Dict[str, Any]) -> None:
        # A profile that was there before it ever had a goal belongs to someone already set up.
        if set(p) - {AMOUNT} and {"goal", "goal_kind"} & set(fields) and not {"goal", "goal_kind"} & set(p):
            p["before_goal"] = True
        # goal and goal_kind may be set back to empty on purpose (a cleared goal), so they are the
        # two fields a None is allowed to leave alone but an empty value is allowed to write.
        p.update({k: v for k, v in fields.items() if v is not None})
        p.setdefault("onboarded_at", int(time.time()))
    _edit_profile(change)
    return profile()


#: How much to make, asked before any account is connected. Not one of the questions: it waits in the profile for the first account,
#: which takes it over as its own target (``goals.take_over``). From then on only the account's target counts.
AMOUNT = "goal_make_usd"


def set_goal_amount(value: Any) -> None:
    """Keep the amount to make until an account is connected; None or empty takes it away."""
    from . import goals     # here, not at the top: it imports this module
    if value in (None, "", "none", "null"):
        value = None
    else:
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                pass            # refused below, in plain words
        value = goals.amount(value)
        if goals.connected():
            raise ValueError("an account is connected already, so the amount to make is set on that account: "
                             "opentradingagents goal --make, or Your profile on the dashboard")
    if profile().get(AMOUNT) != value:
        _edit_profile(lambda p: p.pop(AMOUNT, None) if value is None else p.update({AMOUNT: value}))


def answer(key: str, value: Any, from_dashboard: bool = False, tighten_only: bool = False) -> Dict[str, Any]:
    """Record one onboarding answer, wherever it belongs.

    The caller does not need to know whether a question shapes the conversation or the
    money: it hands over the answer and this routes it. That is what keeps the chat and the
    dashboard in step without either of them knowing the layout of the other's store.

    An answer that is a hard limit (risk per trade, the loss floor) from anywhere but the
    dashboard passes the same gate as ``opentradingagents limits --set``
    (``limits_loosening_reason``), with no exception: a valid value that only tightens,
    journalled as ``limits_set``. A first floor is refused there as ``limits --set`` refuses
    it: it is set in the dashboard while connecting. The dashboard, where the user is and
    which confirms the change, passes ``from_dashboard=True`` and may set or loosen it. A
    refused answer writes nothing and is not marked answered. ``tighten_only``: pass rules may
    only get stricter too (a program that posts to the dashboard; the CLI's own rule is unchanged)."""
    if key == AMOUNT:
        set_goal_amount(value)
        return onboarding()
    q = _BY_KEY.get(key)
    if q is None:
        raise ValueError(f"unknown onboarding question {key!r}. "
                         f"Known: {', '.join(_BY_KEY)}")
    value = _check(q, value)
    target, _, path = q["writes"].partition(":")
    if key == "goal":
        # The one goal question writes two profile fields at once: the free text and its kind.
        set_profile(goal=value["text"], goal_kind=value["kind"])
    elif target == "profile":
        set_profile(**{key: value})
    elif key == "rules":
        set_rules(value, tighten_only=tighten_only)
    elif path.startswith("limits.") and not from_dashboard:
        _answer_limit(path.split(".", 1)[1], value)
    else:
        set_config_path(path, value)
    # Every answer is recorded, wherever it is given, so the softer "has anyone decided the limits"
    # signal (limits_are_default) sees it. The per-trade loss is recorded specially: its answer and
    # its live-gate flag go down together in one write (never two), so a stop between them cannot
    # leave an answer that looks like an old choice and unlock live on a tighten. The LIVE gate
    # counts only a page choice (from_dashboard) or an answer that was already chosen before.
    if key == "risk_per_trade_usd":
        _record_per_trade_answer(from_dashboard)
    else:
        _mark_answered(key)
    return onboarding()


def answers_loosening_reason(answers: Dict[str, Any]) -> Optional[str]:
    """``None`` when no onboarding answer here loosens a hard limit or a pass rule, else why the
    first one does. Read before any answer is written, so a refused set writes nothing."""
    cfg = load_config()
    for key, value in answers.items():
        q = _BY_KEY.get(key) or {"writes": ""}
        path = q["writes"].partition(":")[2]
        why = None
        if key == "rules":
            why = rules_loosening_reason(value if isinstance(value, dict) else {}, cfg["rules"])
        elif path.startswith("limits."):
            why = limits_loosening_reason({path.split(".", 1)[1]: _check(q, value)}, cfg["limits"])
        if why:
            return why
    return None


def _answer_limit(key: str, value: Any) -> None:
    """A hard limit answered outside the dashboard: checked like ``limits --set``, then
    written and journalled the same way. Raises ValueError and writes nothing if refused."""
    from . import risk, trader   # here, not at the top: both import this module
    value = risk.validate_limit(key, value)
    set_limits({key: value}, lambda now: limits_loosening_reason({key: value}, now))
    trader._journal("limits_set", changed={key: value}, **agent_tags())   # who asked, as limits --set


def _mark_answered(key: str) -> None:
    """Remember that this question was answered, rather than guessing from the value.

    Inferring it from "differs from the shipped default" looks tidy and is wrong: someone
    who wants exactly the number this ships with would be asked again every session, and
    told their decision was never made."""
    def change(p: Dict[str, Any]) -> None:
        p["answered"] = [k for k in p.get("answered", []) if k != key] + [key]
        p.setdefault("onboarded_at", int(time.time()))
    _edit_profile(change)


def _known_venue_ids() -> set:
    """The venue ids the app really knows: the native adapters, every ccxt futures exchange when ccxt
    is installed, the always-shown display tiles, and "later". Used only to refuse a typo, never to
    connect. Any import trouble falls back to the display tiles so a real pick is never lost."""
    ids = {"binance", "bybit", "okx", "fortell", "later"}
    try:
        from .adapters import NATIVE_EXCHANGES, ccxt_connector
        ids |= {str(e.get("id")) for e in NATIVE_EXCHANGES if e.get("id")}
        try:
            if ccxt_connector.ccxt_available():
                ids |= {str(e.get("id")) for e in ccxt_connector.futures_exchanges() if e.get("id")}
        except Exception:       # noqa: BLE001 - ccxt is optional; the display tiles still stand
            pass
    except Exception:           # noqa: BLE001 - never block a real pick on an import problem
        pass
    return ids


def _check(q: Dict, value: Any) -> Any:
    kind = q["kind"]
    if kind == "goal":
        # Accept the page/chat shape {"kind": ..., "text": ...}, or a plain kind string with no
        # words yet. The kind is required (it shapes the rest of onboarding); the text is free
        # and optional, treated as data, trimmed and capped.
        if isinstance(value, str):
            value = {"kind": value, "text": ""}
        if not isinstance(value, dict):
            raise ValueError("goal must be given as a kind, e.g. goal_kind=trade")
        gk = valid_goal_kind(value.get("kind"))
        if gk is None:
            raise ValueError(f"goal_kind must be one of: {', '.join(GOAL_KINDS)}")
        return {"kind": gk, "text": clean_goal_text(value.get("text"))}
    if kind == "one":
        allowed = [o[0] for o in q["options"]]
        if value not in allowed:
            raise ValueError(f"{q['key']} must be one of: {', '.join(allowed)}")
        return value
    if kind == "many":
        if isinstance(value, str):
            value = [v.strip() for v in value.split(",") if v.strip()]
        if not isinstance(value, list) or not value:
            raise ValueError(f"{q['key']} must be a list, e.g. binance,fortell")
        if q.get("key") == "venues":
            # "Where would you like to trade" is a soft preference, not a money control, but it must
            # still be a venue the app really knows, so a typing mistake of an agent is not stored.
            # Accept the listed display tiles, every id behind /api/exchanges, and "later". Nothing is
            # connected by this; keys are entered later on Connections.
            clean = [str(v).strip().lower() for v in value]
            allowed = _known_venue_ids() | {o[0] for o in q["options"]}
            bad = [v for v in clean if v not in allowed]
            if bad:
                raise ValueError(f"venues: {', '.join(bad)} is not a venue the app knows. "
                                 f"Pick one the app lists, or 'later'.")
            return clean
        allowed = [o[0] for o in q["options"]]
        bad = [v for v in value if v not in allowed]
        if bad:
            raise ValueError(f"{q['key']}: unknown {', '.join(bad)}. Choose from: {', '.join(allowed)}")
        return value
    if kind == "money":
        try:
            value = float(value)
        except (TypeError, ValueError) as e:
            raise ValueError(f"{q['key']} must be an amount in dollars") from e
        if not math.isfinite(value):
            raise ValueError(f"{q['key']} must be a finite amount in dollars, not {value}")
        if value <= 0:
            raise ValueError(f"{q['key']} must be more than zero")
        return value
    if kind == "rules":
        if not isinstance(value, dict) or not value:
            raise ValueError("rules must be given as a mapping, e.g. sharpe_min=1.2")
        bad = set(value) - set(DEFAULT_CONFIG["rules"])
        if bad:
            raise ValueError(f"unknown rule(s): {', '.join(sorted(bad))}")
        # None means "leave this rule off" (deflated_sharpe_min ships unset); keep it as None
        # rather than coercing, so an opt-in rule can be turned back off.
        return {k: (None if v is None else float(v)) for k, v in value.items()}
    raise ValueError(f"unknown question kind {kind!r}")


def applicable_keys(goal_kind: Optional[str]) -> List[str]:
    """Which onboarding questions matter given the chosen goal kind. The goal is always first;
    until a kind is chosen it is the only thing asked, because the kind is what decides the rest.
    A ``trade`` goal needs every question; ``learn`` and ``test`` need no venue or money yet.

    This is the DISPLAY set: a question that applies but is not required shows on the profile
    page with its value or control, instead of reading "asked when you trade". What BLOCKS
    setup is the smaller ``required_keys`` below."""
    gk = valid_goal_kind(goal_kind)
    if gk is None:
        return ["goal"]
    return ["goal"] + list(_GOAL_NEEDS[gk])


def required_keys(goal_kind: Optional[str]) -> List[str]:
    """Which onboarding questions still block setup (land in ``missing``). Only the goal does:
    the rest moved to Your profile or to the connect step, and the two money questions are enforced
    where they take effect, not by onboarding (see ``_GOAL_REQUIRES``)."""
    gk = valid_goal_kind(goal_kind)
    if gk is None:
        return ["goal"]
    return ["goal"] + list(_GOAL_REQUIRES[gk])


def _returning(prof: Dict) -> bool:
    """Set up before now, so the first-run screen stays away: anything is deployed, or the
    profile dates from before the goal question (a new user answers the goal first)."""
    from . import deployments, example   # here, not at the top: they import this module
    before_goal = bool(set(prof) - {AMOUNT}) and not {"goal", "goal_kind"} & set(prof)
    rows = deployments.load()
    return bool({r.get("strategy") for r in rows} - (example.names(rows) if rows else set()) or prof.get("before_goal") or before_goal)


def onboarding() -> Dict[str, Any]:
    """The interview, what has been answered, and what is still missing FOR THIS GOAL.

    A returning user must never be interviewed twice, so this says plainly which questions
    still have no answer -- those are the only ones worth asking again. The goal's kind decides
    which questions apply: a ``learn`` or ``test`` user is not asked about a venue or money yet,
    so those never read as "missing" for them (``missing`` holds only applicable, unanswered
    questions). Every question still comes back, each flagged with ``applies``, so the Profile
    page can show the rest as "asked when you trade" rather than nag about them."""
    cfg = load_config()
    prof = read_json("profile.json", {})
    answered = set(prof.get("answered", []))
    goal_kind = valid_goal_kind(prof.get("goal_kind"))
    applies_now = set(applicable_keys(goal_kind))
    requires_now = set(required_keys(goal_kind))
    questions, answers, missing, unanswered = [], {}, [], []
    for q in ONBOARDING:
        target, _, path = q["writes"].partition(":")
        if q["key"] == "goal":
            got = {"text": prof.get("goal") or "", "kind": goal_kind}
        elif target == "profile":
            got = prof.get(q["key"])
        elif q["key"] == "rules":
            got = cfg["rules"]
        else:
            got = _config_path(cfg, path)
        answers[q["key"]] = got
        applies = q["key"] in applies_now
        # ``missing`` holds only the questions that still block setup (the goal). ``applies`` keeps
        # its wider meaning for the profile page, which still shows the moved questions in place.
        if q["key"] in requires_now and q["key"] not in answered:
            missing.append(q["key"])
        if applies and q["key"] not in answered:
            unanswered.append(q["key"])       # said beside the question on Your profile, and nothing waits for it
        questions.append({**{k: v for k, v in q.items()}, "applies": applies})
    answers[AMOUNT] = prof.get(AMOUNT)
    return {"onboarded": not missing, "returning": _returning(prof), "questions": questions, "answers": answers,
            "missing": missing, "unanswered": unanswered, "steps": max(q["step"] for q in ONBOARDING),
            "goal": prof.get("goal") or "", "goal_kind": goal_kind, "onboarding_seen": bool(prof.get("onboarding_seen"))}


def _config_path(cfg: Dict, path: str) -> Any:
    node: Any = cfg
    for part in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def set_config_path(path: str, value) -> Dict[str, Any]:
    """Change one value in config.yaml by dotted path, keeping everything else."""
    return set_config_paths({path: value})


def set_config_paths(values: Dict[str, Any],
                     judge: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None) -> Dict[str, Any]:
    """Change several values in config.yaml in one write, keeping everything else.

    One writer at a time, in this process and across processes: the dashboard and the CLI both
    write this file, and a writer holding an older copy would put back what the other changed (a
    limit just tightened, for one).

    ``judge`` gets the config as it is under that lock and answers why this change is refused, or
    None. A check made before the lock would judge an older file. A refusal is a ValueError and
    writes nothing. It must not write the config itself (the lock is not re-entrant)."""
    p = config_path()
    with _config_lock():
        user = (yaml.safe_load(p.read_text()) if p.exists() else {}) or {}
        why = judge(_deep_merge(DEFAULT_CONFIG, user)) if judge else None
        if why:
            raise ValueError(why)
        for path, value in values.items():
            node = user
            parts = path.split(".")
            for part in parts[:-1]:
                if not isinstance(node.get(part), dict):   # missing, emptied, or not a block
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
        # Written whole, then swapped in: a running engine re-reads this before every order, and
        # a half-written file would read as "no limits" -- the shipped defaults.
        tmp = p.with_suffix(".tmp")
        tmp.write_text("# opentradingagents config. Hard limits here override every strategy.\n"
                       + yaml.safe_dump(_deep_merge(DEFAULT_CONFIG, user), sort_keys=False))
        tmp.replace(p)
    return load_config()


_config_mutex = RLock()
_config_held = threading.local()


@contextmanager
def _config_lock() -> Iterator[None]:
    """Hold while config.yaml is read, changed and written back. Never taken twice by one thread: the
    file lock would then wait for itself for ever, and every later change of a setting behind it. A
    ``judge`` that writes the config is a mistake in the code, so it fails at once and says so."""
    with _config_mutex:
        if getattr(_config_held, "on", False):
            raise RuntimeError("the config is being changed already by this same step, so nothing was written")
        with open(home() / ".config.lock", "a") as f:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX)
            _config_held.on = True
            try:
                yield   # closing the file lets the lock go
            finally:
                _config_held.on = False


def set_limit(key: str, value) -> Dict[str, Any]:
    """Change one hard limit in config.yaml, keeping the user's other edits and comments out
    of harm's way by rewriting the file from the merged config.

    Rejects a non-finite or negative number whichever path writes it (CLI or dashboard), so a
    value the risk check would read as "no limit" (NaN, Infinity) or as its magnitude (a
    negative) can never be stored. This is a value check, not a direction check: the dashboard
    may still loosen a limit, it just may not store nonsense. ``None`` is allowed (the floor
    before it is set), and 0 is allowed (the strictest value, never "unlimited")."""
    return set_limits({key: value})


def set_limits(values: Dict[str, Any],
               judge: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None) -> Dict[str, Any]:
    """``set_limit`` for several limits in one write, all or none. ``judge`` gets the limits in force
    at the moment of the write and answers why the change is refused, or None (``set_config_paths``):
    how a caller that may only tighten is held to a limit the user tightened a moment ago."""
    def check(now: Dict[str, Any]) -> Optional[str]:
        why = judge(now) if judge else None
        for key, value in values.items():
            if why is None and _is_number(value) and not math.isfinite(value):
                why = f"{key} must be a finite amount, not {value}"
            if why is None and _is_number(value) and value < 0:
                why = f"{key} must be zero or more, not {_fmt_amount(value)}"
        return why
    return _set_section("limits", values, check)


def set_rule(key: str, value) -> Dict[str, Any]:
    """Change one pass rule. Moving one re-decides every strategy's verdict, which is the
    point: the rules are settings, not a readout."""
    return set_rules({key: value})


def set_rules(values: Dict[str, Any], tighten_only: bool = False) -> Dict[str, Any]:
    """``set_rule`` for several pass rules in one write, all or none. ``tighten_only``: refused when
    one of them is looser than the rule in force at the moment of the write."""
    return _set_section("rules", values,
                        (lambda now: rules_loosening_reason(values, now)) if tighten_only else None)


def _set_section(section: str, values: Dict[str, Any], judge=None) -> Dict[str, Any]:
    return set_config_paths({f"{section}.{k}": v for k, v in values.items()},
                            (lambda cfg: judge(cfg[section])) if judge else None)


# ---------------------------------------------------------------- JSON helpers

def read_json(name: str, default: Any) -> Any:
    p = home() / name
    if kept.has(p):   # written here and not on disk yet (kept.py)
        return kept.read(p)
    if not p.exists():
        return default
    return json.loads(p.read_text())


def write_json(name: str, data: Any) -> None:
    if READ_ONLY:
        return
    p = home() / name
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(p)
    kept.stored(p)


def write_json_or_keep(name: str, data: Any, hold: bool = False) -> bool:
    """``write_json`` for what must never stop a way out of a trade: on a full disk the content is
    kept in memory, this process goes on with it, and it is written when there is room (kept.py)."""
    json.dumps(data)   # a value that cannot be written is a mistake, not a full disk
    return kept.write(home() / name, data, lambda p, d: write_json(p.name, d), hold)


try:
    import fcntl   # one writer at a time across processes: the command line and the dashboard
except ImportError:  # Windows: one writer at a time inside this process only
    fcntl = None  # type: ignore

_exclusive_guard = threading.Lock()
_exclusive_locks: Dict[str, threading.RLock] = {}
_exclusive_depth = threading.local()


@contextmanager
def exclusive(name: str, wait: bool = True) -> Iterator[bool]:
    """Hold ``<home>/<name>.lock`` for a read-modify-write of a file both the dashboard and the
    command line write (deployments.json and the locked copies of strategies). Re-entrant in one
    thread, so a door that calls another door does not wait on itself. Gives True while it is held.
    ``wait`` False: when another thread or program holds it, give False at once and hold nothing."""
    key = str(home() / name)
    with _exclusive_guard:
        rl = _exclusive_locks.setdefault(key, threading.RLock())
    if not rl.acquire(blocking=wait):
        yield False
        return
    try:
        held = getattr(_exclusive_depth, "keys", None)
        if held is None:
            held = _exclusive_depth.keys = {}
        if held.get(key):
            held[key] += 1
            try:
                yield True
            finally:
                held[key] -= 1
            return
        with open(home() / (name + ".lock"), "a") as f:
            mine = True
            if fcntl:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:   # another program holds it, and we do not wait
                    mine = False
            if not mine:
                yield False
                return
            held[key] = 1
            try:
                yield True
            finally:
                held[key] = 0   # closing the file lets the lock go
    finally:
        rl.release()


@contextmanager
def lock(name: str = "lock") -> Iterator[None]:
    """A lock file so two processes never write the same thing at once.

    The default ``lock`` is the trading lock, so two agent runs never trade at the same time.
    Pass a ``name`` for an independent lock (for example ``lessons.lock``) that must not
    contend with trading but wants the same cross-platform, stale-safe mechanism."""
    if READ_ONLY:      # nothing is written under it, so there is nothing to guard
        yield
        return
    p = home() / name
    deadline = time.time() + 30
    while True:
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - p.stat().st_mtime > 120:  # stale lock
                    p.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise RuntimeError(f"another opentradingagents run holds {p}")
            time.sleep(0.2)
    try:
        yield
    finally:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------- journal

def journal(event: str, **fields: Any) -> dict:
    entry = {"at": int(time.time()), "event": event, **fields}
    if READ_ONLY:
        return entry
    logchain.append(home() / "journal.jsonl", entry)   # linked to the entry before it
    return entry


# ----------------------------------------------------------- agent attribution

#: The file in OPENTRADINGAGENTS_HOME that holds the saved agent label (``agent --set``).
AGENT_NAME_FILE = "agent"
#: Labels an agent may never claim, because each already means something the display trusts:
#: "dashboard" is a change the user made with their own hand, "remote" one made over the remote
#: link, "cli" is an unmarked shell, and "unknown" is a missing source, and "you" is how a lesson
#: you wrote yourself is signed. Matched case-insensitively. A label is only a tag and grants no
#: right, so letting one of these through would let a tag read as one of those. "rule" and
#: "switch_off_rule" are this app acting on the user's own switch-off rule, "account_change" is this
#: app switching off for an account that ended or changed, and "dashboard" is also who may loosen such
#: a rule, so this list is what keeps an agent from passing as the user.
RESERVED_AGENT_NAMES = frozenset({"dashboard", "remote", "cli", "unknown", "you", "rule", "switch_off_rule",
                                 "account_change"})
#: A short, plain label: a letter or digit first, then letters, digits, dash, dot, underscore,
#: up to 32 characters. No spaces, no slashes, nothing that could read as a path or a key.
_AGENT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")


def valid_agent_name(name: Optional[str]) -> Optional[str]:
    """The cleaned agent label, or ``None`` when it is not a usable one. A usable label is short
    and plain (letters, digits, dash, dot, underscore) and is never a reserved word. It is only a
    tag for the journal: it must never grant a right, and must never be able to read as a
    privileged source such as "dashboard"."""
    name = (name or "").strip()
    if not _AGENT_NAME_RE.match(name):
        return None
    if name.lower() in RESERVED_AGENT_NAMES:
        return None
    return name


#: Names one agent goes by. Two of them in a comparison are the same agent.
_AGENT_ALIASES = {"claude": "claude-code", "claude_code": "claude-code", "claudecode": "claude-code",
                  "codex-cli": "codex", "openai-codex": "codex", "grok": "grokbot", "grok-bot": "grokbot"}


def agent_identity(name: Optional[str]) -> str:
    """One spelling per agent, for comparing names: ``claude`` and ``Claude-Code`` are the same one. A
    name that is no valid label is ``cli``, nobody in particular."""
    n = (valid_agent_name(name) or "cli").lower()
    return _AGENT_ALIASES.get(n, n)


def saved_agent_name() -> str:
    """The agent label saved with ``opentradingagents agent --set``, or "" if none is saved. A
    saved value that is not a valid label (hand-edited, or a now-reserved word) is ignored, never
    trusted, so a stale file can never credit an action to something it should not."""
    try:
        raw = (home() / AGENT_NAME_FILE).read_text().strip()
    except (FileNotFoundError, OSError):
        return ""
    return valid_agent_name(raw) or ""


def set_saved_agent_name(name: str) -> str:
    """Save the agent label, after validating it. Raises ``ValueError`` on a bad or reserved name."""
    clean = valid_agent_name(name)
    if not clean:
        raise ValueError(
            f"{name!r} is not a usable agent name. Use letters, digits, dash, dot or underscore "
            f"(up to 32), and not a reserved word ({', '.join(sorted(RESERVED_AGENT_NAMES))}).")
    (home() / AGENT_NAME_FILE).write_text(clean + "\n")
    return clean


def clear_saved_agent_name() -> bool:
    """Remove the saved agent label. True if one was removed, False if none was saved."""
    try:
        (home() / AGENT_NAME_FILE).unlink()
        return True
    except FileNotFoundError:
        return False


def agent_source() -> str:
    """Which agent is driving the CLI, for the journal's ``source``. Any agent that can run commands
    on this computer can drive the desk, so an explicit OPENTRADINGAGENTS_AGENT always wins. Then a
    host marker we can confirm (CLAUDECODE=1 means Claude Code). Then the saved name, because an
    agent often runs each command in a fresh shell and loses an exported variable. When nothing
    says who is driving, the source is ``cli`` (shown as "Command line"), never a named agent.

    A label from the environment or the saved file is validated the same way a ``--set`` name is, so
    a reserved word such as "dashboard" can never read as the user's own hand, whichever way it
    arrives. (The legacy journal value "claude" is mapped to "claude-code" only when displaying.)"""
    return agent_source_detail()["source"]


def agent_source_detail() -> Dict[str, str]:
    """``agent_source()`` plus where it came from, for ``opentradingagents agent`` to show."""
    env = valid_agent_name(os.environ.get("OPENTRADINGAGENTS_AGENT"))
    if env:
        return {"source": env, "from": "OPENTRADINGAGENTS_AGENT"}
    if (os.environ.get("CLAUDECODE") or "").strip() == "1":
        return {"source": "claude-code", "from": "CLAUDECODE host marker"}
    saved = saved_agent_name()
    if saved:
        return {"source": saved, "from": f"saved name ({AGENT_NAME_FILE})"}
    return {"source": "cli", "from": "no agent marker"}


def agent_model() -> str:
    """The model the agent is running on, for the journal's optional ``model``. OPENTRADINGAGENTS_MODEL
    wins. As a fallback, Claude Code's host may export the model name in ANTHROPIC_MODEL; we read only
    that, never anything key-shaped. Empty when nothing reports a model, so the dashboard shows it only
    when the agent reports it. Only ever a model name, never a key."""
    explicit = (os.environ.get("OPENTRADINGAGENTS_MODEL") or "").strip()
    if explicit:
        return explicit
    if agent_source() == "claude-code":
        return (os.environ.get("ANTHROPIC_MODEL") or "").strip()
    return ""


def agent_tags() -> dict:
    """The agent attribution to stamp on a journalled action: always ``source``, plus ``model`` when
    the agent reports one. A convenience so call sites stay a single ``**state.agent_tags()``."""
    tags = {"source": agent_source()}
    model = agent_model()
    if model:
        tags["model"] = model
    return tags


# ---------------------------------------------------------------- runs

RUNS = "runs.jsonl"


def record_run(strategy: str, **fields: Any) -> dict:
    """Append one backtest to the history and return it, numbered per strategy.

    Append-only on purpose: the whole value of a run history is that try 2 can be compared
    with try 1 after try 3 disappointed. A result that can be overwritten is not a history,
    and ``backtest.json`` -- one file per strategy, rewritten every run -- is why comparing
    two tries was impossible before."""
    n = sum(1 for r in read_runs(strategy)) + 1
    entry = {"n": n, "strategy": strategy, "started_at": int(time.time()), **fields}
    logchain.append(home() / RUNS, entry)
    return entry


def _entries(p: Path) -> List[dict]:
    """The entries of a log. A line cut off by a crash, or not an entry, is left out."""
    out = []
    for line in p.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line) if line.strip() else None
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict):
            out.append(logchain.plain(row))
    return out


def read_runs(strategy: Optional[str] = None) -> List[dict]:
    p = home() / RUNS
    if not p.exists():
        return []
    return [r for r in _entries(p) if strategy is None or r.get("strategy") == strategy]


_light: Dict[str, Any] = {"key": None, "rows": []}
_light_lock = threading.Lock()


def runs_light() -> List[dict]:
    """The saved runs as ``read_runs`` gives them, without their trades and equity curve. The file can be
    tens of megabytes, and the page's state needs the runs at every update: it is read again only when it
    changed. Each row is the caller's own; what is inside it is not."""
    p = home() / RUNS
    try:
        st = os.stat(p)
    except FileNotFoundError:
        return []
    key = (str(p), st.st_size, st.st_mtime_ns, st.st_ino)
    with _light_lock:
        if _light["key"] != key:
            _light["rows"] = [{k: v for k, v in r.items() if k not in ("trades", "equity_curve")} for r in read_runs()]
            _light["key"] = key
        return [dict(r) for r in _light["rows"]]


#: The most points a card's sparkline curve keeps. The card downsamples again, so this only has to
#: carry the shape; the first, last, lowest and highest point are always among them.
_CURVE_POINTS = 48
_light_curves: Dict[str, Any] = {"key": None, "curves": {}}


def _thin_curve(curve: Any, target: int = _CURVE_POINTS) -> Optional[list]:
    """A small copy of an equity curve for a card's sparkline: at most ``target`` of its points, in
    time order, always including the first, the last, the lowest and the highest, each kept in its
    original ``[ts, value]`` (or bare value) form. A curve already short enough is copied whole."""
    if not isinstance(curve, list):
        return None
    n = len(curve)
    if n == 0:
        return None
    if n <= target:
        return list(curve)

    def _val(p: Any) -> Any:
        return p[1] if isinstance(p, (list, tuple)) and len(p) > 1 else p

    vals = [_val(p) for p in curve]
    numeric = [i for i, v in enumerate(vals) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    lo = min(numeric, key=lambda i: vals[i]) if numeric else 0
    hi = max(numeric, key=lambda i: vals[i]) if numeric else n - 1
    must = {0, n - 1, lo, hi}
    stride = [round(i * (n - 1) / (target - 1)) for i in range(target)]
    keep = set(stride)
    # guarantee the four key points without growing past target: drop a spare evenly-spaced point
    spares = [i for i in stride if i not in must]
    for m in must:
        if m in keep:
            continue
        if len(keep) >= target and spares:
            keep.discard(spares.pop())
        keep.add(m)
    return [curve[i] for i in sorted(keep)]


def runs_light_curves() -> Dict[Any, list]:
    """A small thinned equity curve per run, keyed by ``(strategy, n)``. The whole runs list is polled
    on every Desk load, and the equity curve is the bulk of it; the list carries this thinned copy in
    place of the full one, so each card draws its sparkline from the list with no extra request. Cached
    on the same file key as ``runs_light`` and read again only when the file changed. The returned dict
    and its curves are shared: read them, do not mutate them."""
    p = home() / RUNS
    try:
        st = os.stat(p)
    except FileNotFoundError:
        return {}
    key = (str(p), st.st_size, st.st_mtime_ns, st.st_ino)
    with _light_lock:
        if _light_curves["key"] != key:
            curves: Dict[Any, list] = {}
            for r in read_runs():
                c = _thin_curve(r.get("equity_curve"))
                if c is not None:
                    curves[(r.get("strategy"), r.get("n"))] = c
            _light_curves["curves"] = curves
            _light_curves["key"] = key
        return _light_curves["curves"]


# ---------------------------------------------------------------- share offer memory

SHARE = "share.json"


def share_prefs() -> Dict[str, Any]:
    """Whether to offer sharing a result, and which results have already been declined.

    ``never_ask`` turns the offer off entirely; ``declined`` lists the per-result keys a
    user has already said no to, so the same result is never offered twice."""
    p = read_json(SHARE, {})
    return {"never_ask": bool(p.get("never_ask", False)), "declined": list(p.get("declined", []))}


def set_never_ask(value: bool = True) -> Dict[str, Any]:
    p = share_prefs()
    p["never_ask"] = bool(value)
    write_json(SHARE, p)
    return p


def remember_share_decline(key: str) -> Dict[str, Any]:
    """Record a "no" for one result, so the agent does not offer to share it again."""
    p = share_prefs()
    if key not in p["declined"]:
        p["declined"].append(key)
    write_json(SHARE, p)
    return p


def should_offer_share(key: str) -> bool:
    """True when the agent may offer to share this result: the offer is on and this exact
    result has not already been declined."""
    p = share_prefs()
    return not p["never_ask"] and key not in p["declined"]


# ---------------------------------------------------------------- journal

def read_journal() -> List[dict]:
    p = home() / "journal.jsonl"
    if not p.exists():
        return []
    return [e for e in _entries(p) if str(e.get("event")) not in logchain.OWN]   # its own marks: nobody's action
