"""An honest review of this desk's own trading journal.

Reads only the desk's own recorded files under ``$OPENTRADINGAGENTS_HOME`` -- the trade log
(``trades.jsonl``), the signal log (``signals.jsonl``), the open positions
(``positions.json``) and the plain journal (``journal.jsonl``). It never calls a venue,
fetches a price, or touches any order, mode, limit or connection. Every number it reports
comes from what already happened.

The whole point is honesty about small samples. A win rate read off twenty trades is a point
estimate standing on very little, so every pattern carries its sample size and is only called
a "finding" when the sample is large enough and its range, widened for the many slices we
compare, still does not include the overall rate. Everything thinner is listed plainly as
"too few trades to tell". The uncertainty maths is the shared, tested code in
:mod:`dashboard.stats`; nothing here invents its own statistics.

This module imports ``state`` and ``stats`` only. It deliberately does not import the trader
or the dashboard engine, so a review can never place, close or change anything.
"""
import json
import math
import re
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:  # standard library on Python 3.9+
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - 3.8 and older are not supported, but fail clearly
    ZoneInfo = None  # type: ignore
    ZoneInfoNotFoundError = Exception  # type: ignore

from . import logchain, state, stats

# ----------------------------------------------------------------- tuning

#: A slice needs at least this many closed trades before we will even test it for a pattern.
#: Below it, the range is so wide that nothing could ever stand out, so the honest answer is
#: always "too few trades to tell".
MIN_N = 10

#: The family-wise error rate the significance test aims for before the Bonferroni split. A
#: slice is only called out when its win-rate range, built at ``1 - ALPHA / comparisons``
#: confidence, still excludes the overall rate. Correcting for the number of slices compared
#: is what stops a scan of many breakdowns from inventing a pattern that is only noise.
ALPHA = 0.05

#: The breakdowns whose win rate is tested for a finding. ``close_reason`` is left out on
#: purpose: a stop-out is a loss and a target a win by definition, so its win rate is a
#: tautology, not a pattern. The others are still shown, just never raised as findings.
FINDING_DIMS = ("strategy", "symbol", "side", "hour_utc", "weekday", "holding")

#: Hour-of-day blocks (UTC), four blocks of six hours.
_HOUR_BLOCKS = ((0, 6, "00-06 UTC"), (6, 12, "06-12 UTC"), (12, 18, "12-18 UTC"),
                (18, 24, "18-24 UTC"))

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

#: Holding-time buckets, in seconds, longest bound first match wins.
_HOLD_BUCKETS = ((3600, "under 1h"), (6 * 3600, "1h to 6h"), (24 * 3600, "6h to 24h"),
                 (7 * 24 * 3600, "1d to 7d"), (math.inf, "over 7d"))

#: Review schedule defaults, mirrored in ``state.DEFAULT_CONFIG['review']``.
#:
#: ``every`` is the cadence: ``off``, ``daily``, ``weekly`` (on ``weekday``) or ``days`` (every
#: ``interval_days``, anchored to the last run so it does not drift). ``at`` is the local time
#: of day ``HH:MM`` and ``timezone`` its IANA name (default UTC), both read with the standard
#: library ``zoneinfo``. ``days`` is the length of the window the review looks back over (not
#: the cadence), and ``keep`` how many reports to keep on disk.
SCHEDULE_DEFAULT = {
    "every": "off",
    "interval_days": 1,
    "weekday": 6,
    "at": "18:00",
    "timezone": "UTC",
    "days": 7,
    "keep": 30,
}

REVIEWS_DIR = "reviews"
REVIEW_STATE = "review_state.json"


# ----------------------------------------------------------------- redaction

#: Field names whose value is an id, credential or handle and must never be printed.
_SECRET_KEYS = {
    "order_id", "stop_order_id", "target_order_id", "signal", "closed_by", "account",
    "account_id", "order", "wallet", "address", "key", "api_key", "secret", "token",
    "signature", "sig", "private_key", "seed", "mnemonic",
}


def _looks_secret(value: str) -> bool:
    """A string that looks like a key, address, signature or long opaque id."""
    s = value.strip()
    if len(s) >= 2 and s[:2].lower() == "0x" and len(s) >= 18:
        return True
    if len(s) >= 25 and all(c.isalnum() for c in s) and any(c.isdigit() for c in s) \
            and any(c.isalpha() for c in s):
        # A long alphanumeric blob with both letters and digits: a base58/hex id or key.
        return True
    if len(s) >= 32 and all(c in "0123456789abcdefABCDEF" for c in s):
        return True
    return False


def redact(obj: Any) -> Any:
    """Walk a JSON-able structure and blank out anything that looks like a secret or an id.

    A value under a sensitive key name is redacted whatever it is; any other string is
    redacted only when it looks like a key, address, signature or long opaque id. The report
    is built from fields we chose, so this is a backstop: if an id ever reaches the output it
    is removed before anyone reads it."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in _SECRET_KEYS and v not in (None, "", [], {}):
                out[k] = "[redacted]"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and _looks_secret(obj):
        return "[redacted]"
    return obj


# ----------------------------------------------------------------- reading records

def _read_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not (isinstance(row, dict) and str(row.get("event")) in logchain.OWN):   # the log check's own marks
            out.append(logchain.plain(row) if isinstance(row, dict) else row)
    return out


def _trade_log(home: Path) -> List[dict]:
    return _read_jsonl(home / "trades.jsonl")


def _signal_log(home: Path) -> List[dict]:
    return _read_jsonl(home / "signals.jsonl")


def _plain_journal(home: Path) -> List[dict]:
    return _read_jsonl(home / "journal.jsonl")


# ----------------------------------------------------------------- round trips

class Trip:
    """One completed trade: an ``opened`` event paired with the ``closed`` event that ended
    it. A closed event with no matching open (the open predates the log) still becomes a Trip,
    with the fields the open would have carried left as ``None``."""

    __slots__ = ("connection", "strategy", "symbol", "side", "qty", "entry", "exit", "pnl",
                 "fee", "opened_at", "closed_at", "stop", "target", "close_reason", "reason",
                 "reason_estimated",
                 # carried from the ``opened`` event for the live-vs-backtest check (live_check.py):
                 # the entry signal id (its bar time is the matching key), the order price the
                 # entry was placed at (for measured slippage), the stop it opened with (1R for
                 # R, undefined once a trailing stop has moved ``stop``), and its timeframe.
                 "signal", "expected_price", "initial_stop", "timeframe",
                 # which fees ``pnl`` already has in it: "all" (the venue's own result), "exit" or
                 # "none" (worked out by the engine), None when the row does not say (older rows)
                 "pnl_fees", "entry_fee",
                 # the account on the connection it was traded on (accounts.py), when the row says
                 "account")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    @property
    def holding_s(self) -> Optional[int]:
        if self.opened_at is None or self.closed_at is None:
            return None
        return max(0, int(self.closed_at) - int(self.opened_at))

    @property
    def planned_risk(self) -> Optional[float]:
        if self.stop is None or self.entry is None or self.qty is None:
            return None
        return abs(float(self.entry) - float(self.stop)) * float(self.qty)

    @property
    def won(self) -> Optional[bool]:
        if self.pnl is None:
            return None
        return self.pnl > 0


def build_trips(trade_log: List[dict]) -> List[Trip]:
    """Pair ``opened`` and ``closed`` events into completed trades.

    Positions are keyed ``connection:symbol`` on the desk and there is only ever one open per
    key at a time, so pairing is a simple per-key handover: an ``opened`` is remembered, the
    next ``closed`` on the same key claims it. Order ids are not used (the closed event
    carries the close order's id, not the open's), so no id leaves this join.

    A provisional entry (``open_unknown``, a fill the venue did not confirm) carries the same
    fields as ``opened`` (the signal, the stop, the order price); it is remembered as an open
    too, so its later close pairs with it instead of coming back with nothing. Without this a
    whole provisional round trip read as a close with no open."""
    events = sorted(trade_log, key=lambda e: (e.get("at") or 0))
    open_by_key: Dict[Tuple[Any, Any], dict] = {}
    trips: List[Trip] = []
    for e in events:
        ev = e.get("event")
        if ev in ("opened", "open_unknown"):
            key = (e.get("connection"), e.get("symbol"))
            open_by_key[key] = e
        elif ev == "closed":
            key = (e.get("connection"), e.get("symbol"))
            op = open_by_key.pop(key, None)
            pnl = e.get("pnl")
            trips.append(Trip(
                connection=e.get("connection"), strategy=e.get("strategy"), symbol=e.get("symbol"),
                side=e.get("side"), qty=e.get("qty"), entry=e.get("entry"), exit=e.get("exit"),
                pnl=(float(pnl) if isinstance(pnl, (int, float)) else None),
                fee=e.get("fee"),
                opened_at=(op.get("opened_at") or op.get("at")) if op else None,
                closed_at=e.get("at"),
                stop=op.get("stop") if op else None,
                target=op.get("target") if op else None,
                close_reason=e.get("close_reason"), reason=e.get("reason"),
                reason_estimated=e.get("reason_estimated"),
                signal=op.get("signal") if op else None,
                expected_price=op.get("expected_price") if op else None,
                initial_stop=(op.get("initial_stop") if op.get("initial_stop") is not None
                              else op.get("stop")) if op else None,
                timeframe=(op.get("timeframe") if op else None) or e.get("timeframe"),
                # a row from before ``pnl_fees`` whose exit price is marked an estimate had no fill
                # to read a fee from, so its result has none
                pnl_fees=e.get("pnl_fees") or ("none" if e.get("estimated") is True else None),
                entry_fee=op.get("entry_fee") if op else None,
                account=e.get("account") or (op.get("account") if op else None),
            ))
    return trips


# ----------------------------------------------------------------- window

def resolve_window(days: int = 7, since: Optional[str] = None,
                   now: Optional[int] = None) -> Dict[str, Any]:
    """The [from_ts, to_ts] window in epoch seconds, plus readable ISO dates.

    ``since`` (``YYYY-MM-DD``, read as UTC midnight) wins over ``days`` when given."""
    now_ts = int(now if now is not None else datetime.now(timezone.utc).timestamp())
    if since:
        try:
            dt = datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as e:
            raise ValueError(f"--since must be a date like 2024-01-31, not {since!r}") from e
        from_ts = int(dt.timestamp())
    else:
        if days < 1:
            raise ValueError("--days must be at least 1")
        from_ts = now_ts - days * 86400
    return {"from_ts": from_ts, "to_ts": now_ts,
            "since": datetime.fromtimestamp(from_ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "until": datetime.fromtimestamp(now_ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "days": None if since else days}


def _in_window(ts: Optional[int], w: Dict[str, Any]) -> bool:
    return ts is not None and w["from_ts"] <= int(ts) <= w["to_ts"]


# ----------------------------------------------------------------- money helpers

def _r(v: Optional[float], nd: int = 2) -> Optional[float]:
    return None if v is None else round(float(v), nd)


def _usd(v: Optional[float]) -> str:
    if v is None:
        return "n/a"
    return f"{v:,.2f} USD" if v >= 0 else f"-{abs(v):,.2f} USD"


# ----------------------------------------------------------------- breakdown buckets

def _bucket_stats(key: str, trips: List[Trip]) -> Dict[str, Any]:
    """Totals for one slice of trades: counts, win rate, net P&L, with uncertainty fields."""
    counted = [t for t in trips if t.pnl is not None]
    n = len(counted)
    wins = sum(1 for t in counted if t.pnl > 0)
    losses = sum(1 for t in counted if t.pnl < 0)
    net = sum(t.pnl for t in counted)
    unc = stats.trade_uncertainty([{"pnl": t.pnl} for t in counted]) if n else {}
    return {
        "bucket": key, "n": n, "wins": wins, "losses": losses,
        "net_pnl": _r(net), "win_rate": _r(wins / n, 4) if n else None,
        "win_rate_says": unc.get("win_rate_says"),
        "avg_pnl": unc.get("avg_pnl"), "avg_pnl_distinct": unc.get("avg_pnl_distinct"),
    }


def _breakdown(trips: List[Trip], keyfn: Callable[[Trip], Optional[str]]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Trip]] = {}
    for t in trips:
        k = keyfn(t)
        if k is None:
            continue
        groups.setdefault(k, []).append(t)
    # A bucket with no counted trades (for example a strategy that only has pnl-less,
    # price-estimated closes, or is present only as a deployment) adds a noise row saying
    # nothing. Leave it out.
    rows = [_bucket_stats(k, g) for k, g in groups.items()]
    rows = [r for r in rows if r["n"] > 0]
    rows.sort(key=lambda r: (-r["n"], str(r["bucket"])))
    return rows


def _hour_key(t: Trip) -> Optional[str]:
    if t.opened_at is None:
        return None
    h = datetime.fromtimestamp(int(t.opened_at), timezone.utc).hour
    for lo, hi, label in _HOUR_BLOCKS:
        if lo <= h < hi:
            return label
    return None


def _weekday_key(t: Trip) -> Optional[str]:
    if t.opened_at is None:
        return None
    return _WEEKDAYS[datetime.fromtimestamp(int(t.opened_at), timezone.utc).weekday()]


def _hold_key(t: Trip) -> Optional[str]:
    h = t.holding_s
    if h is None:
        return None
    for bound, label in _HOLD_BUCKETS:
        if h < bound:
            return label
    return _HOLD_BUCKETS[-1][1]


#: Substrings that map a close's free-text ``reason`` to a close kind, for desks that wrote
#: trades before the structured ``close_reason`` field existed. First match wins.
_REASON_TEXT_KIND = (
    ("trailing", "trailing_stop"),
    ("stop-loss", "stop_loss"),
    ("stop loss", "stop_loss"),
    ("stop hit", "stop_loss"),
    ("target", "take_profit"),
    ("take profit", "take_profit"),
    ("take-profit", "take_profit"),
    ("reversed", "reversed"),
    ("time limit", "time_limit"),
    ("kill switch", "kill"),
    ("exit signal", "signal_exit"),
)


def close_kind(trip: Trip) -> Optional[str]:
    """One normalized close kind for a trade: the structured ``close_reason`` when present,
    else mapped from the free-text ``reason`` (pre-#59 desks wrote only the text). ``None``
    when neither is present or the text matches nothing known."""
    if trip.close_reason:
        return str(trip.close_reason)
    if trip.reason:
        low = str(trip.reason).lower()
        for needle, kind in _REASON_TEXT_KIND:
            if needle in low:
                return kind
    return None


def _reason_key(t: Trip) -> Optional[str]:
    if t.close_reason:
        return str(t.close_reason)
    if t.reason:
        return str(t.reason)
    return "unknown"


# ----------------------------------------------------------------- significance

def _corrected_z(comparisons: int) -> float:
    """The standard-normal multiplier for a Bonferroni-corrected two-sided interval.

    With ``m`` slices compared the per-slice confidence is ``1 - ALPHA / m``, so the two-sided
    tail is ``ALPHA / (2m)``. ``statistics.NormalDist`` (standard library) gives the quantile.
    """
    m = max(1, comparisons)
    tail = ALPHA / (2 * m)
    return statistics.NormalDist().inv_cdf(1 - tail)


def _mark_findings(breakdowns: Dict[str, List[Dict[str, Any]]], overall_rate: Optional[float]
                   ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], float, int]:
    """Decide which buckets are findings and which are too thin to tell.

    One pass counts the testable buckets (``n >= MIN_N`` on a dimension we test) across the
    breakdowns; that count is the Bonferroni divisor. A second pass builds each testable
    bucket's corrected win-rate range and raises a finding only when the whole range sits off
    the overall rate. ``close_reason`` is never tested: a stop-out is always a loss and a
    target always a win, so its win rate carries no information. Returns
    (findings, too_few, z_used, comparisons)."""
    testable = [(dim, b) for dim, rows in breakdowns.items() if dim in FINDING_DIMS
                for b in rows if b["n"] >= MIN_N]
    comparisons = len(testable)
    z = _corrected_z(comparisons)
    findings: List[Dict[str, Any]] = []
    too_few: List[Dict[str, Any]] = []
    for dim, rows in breakdowns.items():
        if dim not in FINDING_DIMS:
            continue
        for b in rows:
            if b["n"] < MIN_N or overall_rate is None:
                b["finding"] = False
                too_few.append({"dimension": dim, "bucket": b["bucket"], "n": b["n"]})
                continue
            ci = stats.wilson_interval(b["wins"], b["n"], z)
            lo, hi = ci
            b["range_corrected"] = [round(lo, 4), round(hi, 4)]
            if hi < overall_rate:
                direction = "below"
            elif lo > overall_rate:
                direction = "above"
            else:
                direction = None
            b["finding"] = direction is not None
            if direction is not None:
                findings.append({"dimension": dim, "bucket": b["bucket"], "n": b["n"],
                                 "direction": direction, "win_rate_says": b["win_rate_says"],
                                 "net_pnl": b["net_pnl"]})
    return findings, too_few, z, comparisons


def _finding_sentence(f: Dict[str, Any], overall_pct: int) -> str:
    where = f"{f['dimension']} {f['bucket']}"
    verb = "won less often than" if f["direction"] == "below" else "won more often than"
    return (f"{where} {verb} your overall {overall_pct}% ({f['win_rate_says']}); "
            f"worth a look, not a verdict.")


# ----------------------------------------------------------------- overshoot

def _overshoot(trips: List[Trip]) -> Dict[str, Any]:
    """For stop-outs, how the realised loss compared with the risk planned at entry."""
    outs = [t for t in trips if close_kind(t) == "stop_loss" and t.pnl is not None
            and t.planned_risk is not None]
    rows = []
    for t in outs:
        loss = max(0.0, -float(t.pnl))
        over = loss - float(t.planned_risk)
        rows.append({"symbol": t.symbol, "planned_risk": _r(t.planned_risk),
                     "actual_loss": _r(loss), "overshoot": _r(over)})
    worse = [r for r in rows if r["overshoot"] is not None and r["overshoot"] > 1e-9]
    overs = sorted(r["overshoot"] for r in worse)
    median = _r(statistics.median(overs)) if overs else None
    worst = max((r for r in rows), key=lambda r: r["overshoot"], default=None)
    return {
        "stop_outs": len(outs),
        "with_planned_risk": len(rows),
        "lost_more_than_planned": len(worse),
        "median_overshoot": median,
        "worst": (redact(dict(worst)) if worst and worst["overshoot"] and worst["overshoot"] > 1e-9
                  else None),
    }


# ----------------------------------------------------------------- refused entries

_REASON_TYPES = (
    ("order book check", "book_check"),
    ("cannot be checked because this account's loss", "floor_unmeasured"),
    ("reached your loss floor", "floor_reached"),
    ("kill switch", "kill_switch"),
    ("allowed symbols", "symbol_not_allowed"),
    ("no stop", "no_stop_loss"),
    ("wrong side of the price", "stop_wrong_side"),
    ("minimum", "below_min_size"),
    ("position size", "over_max_notional"),
    ("notional", "over_max_notional"),
    ("per trade", "over_max_risk_per_trade"),
    ("positions are already open", "max_open_positions"),
    ("today's loss", "max_daily_loss"),
    ("daily", "max_daily_loss"),
    ("no total loss limit", "no_floor_set"),
    ("reached your limit of", "total_loss_floor"),
    ("down $", "total_loss_floor"),
    ("closes this account after", "venue_liquidation_room"),
    ("orders per hour", "max_orders_per_hour"),
)


#: Strip dollar amounts, counts, percentages and stray punctuation from a reason so two
#: refusals that differ only in their numbers collapse to one group.
_NUM_RE = re.compile(r"\$?-?\d[\d,]*(?:\.\d+)?%?")


def _reason_type(reason: str) -> str:
    low = reason.lower()
    for needle, kind in _REASON_TYPES:
        if needle in low:
            return kind
    return "other"


def _normalize_reason_text(reason: str) -> str:
    """A reason with every number and money amount removed and whitespace tidied, so
    ``could lose $2.63 at their stops and this one $0.69 more`` and the same sentence with
    other amounts become one group."""
    stripped = _NUM_RE.sub("", reason.lower())
    stripped = re.sub(r"[ \t]{2,}", " ", stripped)
    stripped = re.sub(r"\s+([.,;:])", r"\1", stripped)
    return stripped.strip(" .,;:")


def _reason_group(reason: str) -> str:
    """The group a refusal counts under: a known risk.check type, or for anything else the
    reason text with its numbers stripped and shortened to the first few words, so new or
    venue-specific refusals group themselves without a hardcoded string."""
    kind = _reason_type(reason)
    if kind != "other":
        return kind
    words = _normalize_reason_text(reason).split()
    return " ".join(words[:8]) if words else "other"


def _refused_outcome(rej: dict, signals: List[dict]) -> Optional[bool]:
    """Would a refused entry have reached its target before its stop, judged only from the
    signal prices already recorded? Returns True (would have won), False (would have lost), or
    None when the recorded data cannot say. Never fetches a price."""
    strat, sym, at = rej.get("strategy"), rej.get("symbol"), rej.get("at")
    if not (sym and at):
        return None
    # The setup: the nearest recorded entry signal for this market at or before the refusal.
    setup = None
    for s in signals:
        if s.get("symbol") != sym or s.get("action") not in ("long", "short"):
            continue
        if strat and s.get("strategy") and s.get("strategy") != strat:
            continue
        la = s.get("logged_at") or (s.get("bar_ts", 0) // 1000)
        if la <= at + 120 and s.get("stop") is not None:
            if setup is None or la > (setup.get("logged_at") or 0):
                setup = s
    if not setup:
        return None
    side, stop, target = setup["action"], setup.get("stop"), setup.get("target")
    if stop is None or target is None:
        return None
    start = setup.get("logged_at") or at
    later = sorted((s for s in signals if s.get("symbol") == sym
                    and (s.get("logged_at") or 0) > start and s.get("price") is not None),
                   key=lambda s: s.get("logged_at") or 0)
    for s in later:
        px = float(s["price"])
        if side == "long":
            if px <= float(stop):
                return False
            if px >= float(target):
                return True
        else:
            if px >= float(stop):
                return False
            if px <= float(target):
                return True
    return None


def _refused(trade_log: List[dict], signals: List[dict], w: Dict[str, Any]) -> Dict[str, Any]:
    rejected = [e for e in trade_log if e.get("event") == "rejected" and _in_window(e.get("at"), w)]
    by_type: Dict[str, int] = {}
    for e in rejected:
        for reason in (e.get("reasons") or [e.get("reason") or "other"]):
            group = _reason_group(str(reason))
            by_type[group] = by_type.get(group, 0) + 1
    won = lost = unknown = 0
    for e in rejected:
        res = _refused_outcome(e, signals)
        if res is True:
            won += 1
        elif res is False:
            lost += 1
        else:
            unknown += 1
    answerable = won + lost
    note = ("Later outcome judged only from recorded signal prices; no venue was called."
            if answerable else
            "The recorded data cannot say how these would have turned out; no venue was called.")
    return {
        "refused": len(rejected),
        "by_reason_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
        "hypothetical": {"would_have_won": won, "would_have_lost": lost,
                         "cannot_tell": unknown, "note": note},
    }


# ----------------------------------------------------------------- manual actions

def _manual_actions(trade_log: List[dict], trips: List[Trip], w: Dict[str, Any]) -> Dict[str, Any]:
    kills = [e for e in trade_log if e.get("event") == "kill_switch" and _in_window(e.get("at"), w)]
    modes = [e for e in trade_log if e.get("event") == "trade_settings" and _in_window(e.get("at"), w)]
    limits = [e for e in trade_log if e.get("event") == "limits_set" and _in_window(e.get("at"), w)]
    rebaselined = [e for e in trade_log if e.get("event") == "floor_rebaselined"
                   and _in_window(e.get("at"), w)]
    killed = [t for t in trips if t.reason and "kill switch" in str(t.reason) and t.pnl is not None]
    untouched = [t for t in trips if not (t.reason and "kill switch" in str(t.reason))
                 and t.pnl is not None]
    killed_avg = _r(sum(t.pnl for t in killed) / len(killed)) if killed else None
    untouched_avg = _r(sum(t.pnl for t in untouched) / len(untouched)) if untouched else None
    return {
        "kill_switch_events": len(kills),
        "mode_changes": len(modes),
        "limit_changes": len(limits),
        "floor_rebaselines": len(rebaselined),
        "kill_switch_closes": {
            "n": len(killed), "avg_pnl": killed_avg,
            "vs_untouched_avg_pnl": untouched_avg,
            "note": ("Too few to compare." if len(killed) < MIN_N
                     else "Compare the two averages, not as a verdict."),
        },
    }


# ----------------------------------------------------------------- concentration

def _concentration(trips: List[Trip]) -> Dict[str, Any]:
    """How often several positions were open on the same side at once, and how those
    overlapping trades did against the rest."""
    usable = [t for t in trips if t.opened_at is not None and t.closed_at is not None
              and t.side in ("long", "short") and t.pnl is not None]
    clustered_ids = set()
    max_same_side = {"long": 0, "short": 0}
    for side in ("long", "short"):
        side_trips = [t for t in usable if t.side == side]
        # Sweep line over open/close events to find peak simultaneous count.
        events = []
        for i, t in enumerate(side_trips):
            events.append((int(t.opened_at), 1, i))
            events.append((int(t.closed_at), 0, i))
        events.sort(key=lambda e: (e[0], e[1]))
        live = set()
        for ts, opening, i in events:
            if opening:
                live.add(i)
                if len(live) > 1:
                    for j in live:
                        clustered_ids.add((side, j))
                max_same_side[side] = max(max_same_side[side], len(live))
            else:
                live.discard(i)
    clustered = [t for side in ("long", "short")
                 for j, t in enumerate([x for x in usable if x.side == side]) if (side, j) in clustered_ids]
    lone = [t for t in usable if t not in clustered]
    c_net = _r(sum(t.pnl for t in clustered)) if clustered else None
    l_net = _r(sum(t.pnl for t in lone)) if lone else None
    return {
        "max_same_side_open": max(max_same_side["long"], max_same_side["short"]),
        "max_long_open": max_same_side["long"], "max_short_open": max_same_side["short"],
        "clustered_trades": len(clustered), "clustered_net_pnl": c_net,
        "lone_trades": len(lone), "lone_net_pnl": l_net,
    }


# ----------------------------------------------------------------- the report

def build(days: int = 7, since: Optional[str] = None, connection: Optional[str] = None,
          strategy: Optional[str] = None, now: Optional[int] = None,
          home: Optional[Path] = None, account: Optional[str] = None) -> Dict[str, Any]:
    """Build the full review report for the window. Pure read; never calls a venue.
    ``account``: one account's rows only ("current", a key from ``accounts``, or all)."""
    home = home or state.home()
    w = resolve_window(days=days, since=since, now=now)
    trade_log = _trade_log(home)
    if account and account != "all":
        from . import accounts
        trade_log = accounts.scope(accounts.attribute(trade_log), account)
    signals = _signal_log(home)

    all_trips = build_trips(trade_log)
    trips = [t for t in all_trips if _in_window(t.closed_at, w)]
    if connection:
        trips = [t for t in trips if t.connection == connection]
    if strategy:
        trips = [t for t in trips if t.strategy == strategy]

    counted = [t for t in trips if t.pnl is not None]
    n = len(counted)
    wins = sum(1 for t in counted if t.pnl > 0)
    losses = sum(1 for t in counted if t.pnl < 0)
    net = sum(t.pnl for t in counted)
    fees = sum(float(t.fee) for t in counted if isinstance(t.fee, (int, float)))
    has_fees = any(isinstance(t.fee, (int, float)) and t.fee for t in counted)
    biggest_win = max((t for t in counted), key=lambda t: t.pnl, default=None)
    biggest_loss = min((t for t in counted), key=lambda t: t.pnl, default=None)
    unc = stats.trade_uncertainty([{"pnl": t.pnl} for t in counted]) if n else {}
    overall_rate = (wins / n) if n else None

    totals = {
        "closed_trades": n, "wins": wins, "losses": losses,
        "net_pnl": _r(net), "win_rate_says": unc.get("win_rate_says"),
        "avg_pnl": unc.get("avg_pnl"), "avg_pnl_distinct_from_zero": unc.get("avg_pnl_distinct"),
        "fees_recorded": has_fees, "fees_total": _r(fees) if has_fees else None,
        "biggest_win": _r(biggest_win.pnl) if biggest_win else None,
        "biggest_win_symbol": biggest_win.symbol if biggest_win else None,
        "biggest_loss": _r(biggest_loss.pnl) if biggest_loss else None,
        "biggest_loss_symbol": biggest_loss.symbol if biggest_loss else None,
    }

    breakdowns = {
        "strategy": _breakdown(trips, lambda t: t.strategy),
        "symbol": _breakdown(trips, lambda t: t.symbol),
        "side": _breakdown(trips, lambda t: t.side),
        "hour_utc": _breakdown(trips, _hour_key),
        "weekday": _breakdown(trips, _weekday_key),
        "holding": _breakdown(trips, _hold_key),
        "close_reason": _breakdown(trips, _reason_key),
    }
    findings, too_few, z, comparisons = _mark_findings(breakdowns, overall_rate)

    overall_pct = round(overall_rate * 100) if overall_rate is not None else None
    finding_lines = [_finding_sentence(f, overall_pct) for f in findings]

    method = (
        "A slice is only called a finding when it has at least "
        f"{MIN_N} trades and its win-rate range, widened to allow for the "
        f"{comparisons} slice(s) compared, still does not include the overall win rate; "
        "everything thinner is listed as too few trades to tell.")

    report = {
        "says": [],
        "generated_at": w["to_ts"],
        "window": w,
        "filters": {"connection": connection, "strategy": strategy, "account_scope": account},
        "method": method,
        "totals": totals,
        "breakdowns": breakdowns,
        "stop_overshoot": _overshoot(trips),
        "refused_entries": _refused(trade_log, signals, w),
        "manual_actions": _manual_actions(trade_log, trips, w),
        "concentration": _concentration(trips),
        "findings": findings,
        "finding_lines": finding_lines,
        "too_few_to_tell": too_few,
    }
    report["says"] = _says(report)
    return redact(report)


def _says(report: Dict[str, Any]) -> List[str]:
    t = report["totals"]
    w = report["window"]
    span = f"{w['days']} days" if w["days"] else f"since {w['since']}"
    lines = []
    if t["closed_trades"] == 0:
        lines.append(f"No trades closed in the last {span}.")
    else:
        line = (f"{t['closed_trades']} trades closed in the last {span}: "
                f"{t['wins']} wins, {t['losses']} losses, net {_usd(t['net_pnl'])}.")
        lines.append(line)
        if t["win_rate_says"]:
            lines.append(f"Win rate {t['win_rate_says']}.")
    fnd = report["finding_lines"]
    if fnd:
        lines.append(f"{len(fnd)} pattern(s) worth a look:")
        lines.extend(f"- {s}" for s in fnd[:5])
    elif t["closed_trades"]:
        lines.append("No slice stood out beyond what this many trades could show by chance.")
    ref = report["refused_entries"]
    if ref["refused"]:
        top = next(iter(ref["by_reason_type"]), None)
        lines.append(f"{ref['refused']} entry(ies) refused by the risk checks"
                     + (f", most often: {top}." if top else "."))
    lines.append("These are observations on your own records, not advice; "
                 "small samples can mislead, so check before acting.")
    return lines


# ----------------------------------------------------------------- text render

def render_text(report: Dict[str, Any]) -> str:
    out: List[str] = []
    w = report["window"]
    out.append("JOURNAL REVIEW")
    out.append(f"Window: {w['since']} to {w['until']}")
    f = report["filters"]
    if f.get("connection") or f.get("strategy"):
        out.append(f"Filters: " + ", ".join(
            x for x in [f"connection={f['connection']}" if f.get("connection") else None,
                        f"strategy={f['strategy']}" if f.get("strategy") else None] if x))
    out.append("")
    out.append("Summary")
    for s in report["says"]:
        out.append(f"  {s}")
    out.append("")

    t = report["totals"]
    out.append("Totals")
    out.append(f"  Closed trades : {t['closed_trades']}  (wins {t['wins']}, losses {t['losses']})")
    out.append(f"  Net P&L       : {_usd(t['net_pnl'])}")
    if t["fees_recorded"]:
        out.append(f"  Fees recorded : {_usd(t['fees_total'])}")
    if t["win_rate_says"]:
        out.append(f"  Win rate      : {t['win_rate_says']}")
    if t["biggest_win"] is not None:
        out.append(f"  Biggest win   : {_usd(t['biggest_win'])} ({t['biggest_win_symbol']})")
    if t["biggest_loss"] is not None:
        out.append(f"  Biggest loss  : {_usd(t['biggest_loss'])} ({t['biggest_loss_symbol']})")
    out.append("")

    for dim, rows in report["breakdowns"].items():
        if not rows:
            continue
        out.append(f"By {dim}")
        for b in rows:
            mark = "  *" if b.get("finding") else "   "
            rate = b["win_rate_says"] or f"{b['n']} trades"
            out.append(f"  {mark} {str(b['bucket']):<22} n={b['n']:<4} net={_usd(b['net_pnl'])}  {rate}")
        out.append("")

    ov = report["stop_overshoot"]
    out.append("Stop overshoot")
    out.append(f"  Stop-outs with a planned risk on record: {ov['with_planned_risk']}")
    out.append(f"  Lost more than planned: {ov['lost_more_than_planned']}"
               + (f" (median {_usd(ov['median_overshoot'])} over plan)" if ov["median_overshoot"] else ""))
    if ov["worst"]:
        out.append(f"  Worst overshoot: {_usd(ov['worst']['overshoot'])} over plan on {ov['worst']['symbol']}")
    out.append("")

    ref = report["refused_entries"]
    out.append("Refused entries")
    out.append(f"  Total refused: {ref['refused']}")
    for k, v in ref["by_reason_type"].items():
        out.append(f"    {k}: {v}")
    h = ref["hypothetical"]
    out.append(f"  Hypothetical outcome: would win {h['would_have_won']}, "
               f"would lose {h['would_have_lost']}, cannot tell {h['cannot_tell']}")
    out.append(f"  {h['note']}")
    out.append("")

    m = report["manual_actions"]
    out.append("Manual actions")
    out.append(f"  Kill switch: {m['kill_switch_events']}   mode changes: {m['mode_changes']}   "
               f"limit changes: {m['limit_changes']}")
    out.append("")

    c = report["concentration"]
    out.append("Concentration")
    out.append(f"  Most same-side positions open at once: {c['max_same_side_open']} "
               f"(long {c['max_long_open']}, short {c['max_short_open']})")
    out.append(f"  Overlapping trades: {c['clustered_trades']} (net {_usd(c['clustered_net_pnl'])}); "
               f"lone trades: {c['lone_trades']} (net {_usd(c['lone_net_pnl'])})")
    out.append("")

    out.append("How a finding is decided")
    out.append(f"  {report['method']}")
    if report["too_few_to_tell"]:
        out.append(f"  Too few trades to tell ({len(report['too_few_to_tell'])} slice(s)): "
                   + ", ".join(f"{x['dimension']}:{x['bucket']} (n={x['n']})"
                               for x in report["too_few_to_tell"][:12])
                   + (" ..." if len(report["too_few_to_tell"]) > 12 else ""))
    return "\n".join(out)


# ----------------------------------------------------------------- schedule

def _resolve_tz(name: str):
    """A ``ZoneInfo`` for an IANA name, or a clear ValueError. Never falls back silently."""
    if ZoneInfo is None:  # pragma: no cover
        raise ValueError("zoneinfo is unavailable; Python 3.9+ is required for review schedules")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError) as e:
        raise ValueError(f"review.timezone {name!r} is not a known IANA time zone "
                         f"(for example UTC, Asia/Kolkata, America/New_York)") from e


def _parse_at(at: str) -> Tuple[int, int]:
    """Parse ``HH:MM`` into (hour, minute), or raise a clear ValueError."""
    try:
        hh, _, mm = str(at).partition(":")
        h, m = int(hh), int(mm)
    except (ValueError, TypeError) as e:
        raise ValueError(f"review.at must be a time like 00:00 or 18:30, not {at!r}") from e
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"review.at must be between 00:00 and 23:59, not {at!r}")
    return h, m


def validate_schedule(review: Dict[str, Any]) -> Dict[str, Any]:
    """Return a normalized, validated review-schedule block, or raise ValueError.

    ``hour_utc`` is accepted as a compatibility alias: when ``at`` is not given but
    ``hour_utc`` is, it becomes ``HH:00``. The returned block always carries ``at`` and
    ``timezone``, never ``hour_utc``."""
    r = {**SCHEDULE_DEFAULT, **(review or {})}
    if "at" not in (review or {}) and (review or {}).get("hour_utc") is not None:
        hu = (review or {})["hour_utc"]
        if isinstance(hu, bool) or not isinstance(hu, int) or not (0 <= hu <= 23):
            raise ValueError("review.hour_utc must be a whole number 0 to 23")
        r["at"] = f"{hu:02d}:00"
    r.pop("hour_utc", None)

    if r["every"] is False:     # YAML reads an unquoted `every: off` as false
        r["every"] = "off"
    if r["every"] not in ("off", "daily", "weekly", "days"):
        raise ValueError("review.every must be off, daily, weekly or days")
    for key in ("interval_days", "weekday", "days", "keep"):
        v = r[key]
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError(f"review.{key} must be a whole number")
    if r["interval_days"] < 1:
        raise ValueError("review.interval_days must be at least 1")
    if not (0 <= r["weekday"] <= 6):
        raise ValueError("review.weekday must be 0 (Monday) to 6 (Sunday)")
    if r["days"] < 1:
        raise ValueError("review.days must be at least 1")
    if r["keep"] < 1:
        raise ValueError("review.keep must be at least 1")
    _parse_at(r["at"])          # validates the time of day
    _resolve_tz(r["timezone"])  # validates the zone name, loudly
    return r


def _at_on(d, h: int, m: int, tz) -> datetime:
    """The wall-clock moment ``h:m`` on local date ``d`` in zone ``tz``. Built from naive
    parts so it tracks wall-clock time across a daylight-saving change rather than drifting by
    the offset."""
    return datetime(d.year, d.month, d.day, h, m, tzinfo=tz)


def last_slot(review: Dict[str, Any], now: int, anchor: Optional[int] = None) -> Optional[int]:
    """Epoch seconds of the most recent scheduled moment at or before ``now``, or None when
    the schedule is off or (for the every-N-days cadence) nothing is due yet.

    ``anchor`` is only read for the ``days`` cadence: the last completed run, or when the
    schedule was set if it never ran. The cadence steps exactly N local days from that anchor,
    so it never drifts and a missed run collapses to the most recent due moment (run once)."""
    r = validate_schedule(review)
    if r["every"] == "off":
        return None
    tz = _resolve_tz(r["timezone"])
    h, m = _parse_at(r["at"])
    now_l = datetime.fromtimestamp(now, tz)
    today = now_l.date()

    if r["every"] == "daily":
        slot = _at_on(today, h, m, tz)
        if slot > now_l:
            slot = _at_on(today - timedelta(days=1), h, m, tz)
        return int(slot.timestamp())

    if r["every"] == "weekly":
        slot = _at_on(today, h, m, tz)
        back = (slot.weekday() - r["weekday"]) % 7
        d = today - timedelta(days=back)
        slot = _at_on(d, h, m, tz)
        if slot > now_l:
            slot = _at_on(d - timedelta(days=7), h, m, tz)
        return int(slot.timestamp())

    # every N days, anchored to the last run (or when the schedule was set).
    if anchor is None:
        return None
    n = r["interval_days"]
    base = datetime.fromtimestamp(anchor, tz).date()
    delta = (today - base).days
    if delta < n:
        return None
    k = delta // n
    slot = _at_on(base + timedelta(days=k * n), h, m, tz)
    if slot > now_l:
        k -= 1
        slot = _at_on(base + timedelta(days=k * n), h, m, tz)
    if k < 1:
        return None
    return int(slot.timestamp())


def is_due(review: Dict[str, Any], last_run_slot: Optional[int], now: int,
           anchor: Optional[int] = None) -> bool:
    """Whether a scheduled review is due now: the most recent slot has arrived and we have not
    already run for it. One missed slot runs once at the next check, never once per slot."""
    slot = last_slot(review, now, anchor=anchor)
    if slot is None:
        return False
    return last_run_slot is None or last_run_slot < slot


# ----------------------------------------------------------------- scheduler run

def _reviews_dir(home: Path) -> Path:
    d = home / REVIEWS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _prune(home: Path, keep: int) -> None:
    d = _reviews_dir(home)
    jsons = sorted(d.glob("*.json"))
    for p in jsons[:-keep] if keep > 0 else []:
        txt = p.with_suffix(".txt")
        try:
            p.unlink()
            if txt.exists():
                txt.unlink()
        except OSError:
            pass


def write_report(report: Dict[str, Any], home: Optional[Path] = None, keep: int = 30
                 ) -> Dict[str, str]:
    """Write a built report to ``reviews/YYYY-MM-DD.json`` plus ``.txt`` and prune to ``keep``.
    Returns the two paths."""
    home = home or state.home()
    d = _reviews_dir(home)
    date = datetime.fromtimestamp(report["generated_at"], timezone.utc).strftime("%Y-%m-%d")
    jp, tp = d / f"{date}.json", d / f"{date}.txt"
    jp.write_text(json.dumps(report, indent=2, default=str))
    tp.write_text(render_text(report))
    _prune(home, keep)
    return {"json": str(jp), "text": str(tp)}


def latest(home: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """The most recent stored report as a dict, or None when none has been written."""
    home = home or state.home()
    d = home / REVIEWS_DIR
    if not d.exists():
        return None
    jsons = sorted(d.glob("*.json"))
    if not jsons:
        return None
    try:
        return json.loads(jsons[-1].read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _review_state(home: Path) -> Dict[str, Any]:
    p = home / REVIEW_STATE
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def _write_review_state(home: Path, data: Dict[str, Any]) -> None:
    p = home / REVIEW_STATE
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(p)


def run_scheduled(cfg: Dict[str, Any], now: Optional[int] = None,
                  publish: Optional[Callable[[str, Any], None]] = None,
                  home: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """If a review is due, build it, write it, record a ``review_ready`` journal event and
    (if a publisher is given) raise a dashboard notification. Returns the run summary, or None
    when nothing was due. Reads files only; it never places, closes or changes anything."""
    home = home or state.home()
    review_cfg = validate_schedule(cfg.get("review") or {})
    now = int(now if now is not None else datetime.now(timezone.utc).timestamp())
    st = _review_state(home)

    anchor = None
    if review_cfg["every"] == "days":
        # Anchor the every-N-days cadence to the last run, else to when we first saw the
        # schedule. Recording "now" as the anchor the first time (and not running yet) is what
        # makes the first run land N days later and keeps the cadence from drifting.
        anchor = st.get("last_run_slot") or st.get("anchor_at")
        if anchor is None:
            st["anchor_at"] = now
            _write_review_state(home, st)
            return None

    if not is_due(review_cfg, st.get("last_run_slot"), now, anchor=anchor):
        return None
    slot = last_slot(review_cfg, now, anchor=anchor)
    report = build(days=review_cfg["days"], now=now, home=home)
    paths = write_report(report, home=home, keep=review_cfg["keep"])
    st["last_run_slot"] = slot
    st["last_run_at"] = now
    _write_review_state(home, st)
    entry = state.journal("review_ready", says=report["says"],
                          report=Path(paths["json"]).name,
                          closed_trades=report["totals"]["closed_trades"])
    if publish is not None:
        try:
            publish("review", entry)
        except Exception:  # noqa: BLE001 - a notification must never break the loop
            pass
    return {"ran": True, "slot": slot, "paths": paths, "says": report["says"]}
