"""Optional market inputs beside price: the funding rate and open interest of a perpetual.

A strategy asks for them in strategy.md with ``inputs: [funding, open_interest]`` (either or
both). Each candle handed to ``generate()`` then also carries those keys:

* ``funding``: the last SETTLED funding rate, in basis points per 8 hours (1.0 = 0.01% per
  8 h; positive means longs pay shorts). A venue that settles every 1 h or 4 h is scaled to
  8 h, so the number means the same on every venue. It is never a predicted rate.
* ``open_interest``: open interest of the perpetual, in coins (base asset), not dollars.

THE TIMING RULE. A candle's close is ``ts + timeframe`` (ms). Every value carries
``known_at``, the earliest moment it could have been read, set by its provider (see the
provider docstrings): settlement time + 60 s for funding; for open interest stamped at the
end of a 1 h period, that end + 1 h. A candle gets the newest value with ``known_at <= close``, so a
value known one millisecond after the close is never on that candle. The value is ``None``
when nothing is known yet, or once the next value was due and did not come (the shortest of the
last three gaps between values, never less than an hour, and at most ``MAX_AGE_MS``: funding
12 h, open interest 2 h). So a read that failed live never leaves an outdated value in place that
the backtest would not have used.

The same function serves the backtest, pooled runs, paper and the live engine, over the same
cached history, so a candle's inputs do not depend on when they are read: cutting the history
at any moment changes no earlier candle. On a candle where a declared input is ``None`` the
strategy still runs, but ``spec.Strategy.generate`` turns a new position (or a flip) into
``hold``; exits, stops and targets are unaffected. That holds in the backtest as in live.

Live, nothing here blocks the engine for long: history is cached on disk and in memory, the
newest part is read first, each read times out after a few seconds, a failed read is not
retried for a minute (a slow one pauses every market of that source, so a venue that hangs costs
one timeout a minute, not one per market), and hourly funding is read once an hour. A read that
fails leaves the cached values in place until the next one was due. Strategies that declare no inputs never reach this
module: their candles are untouched and nothing extra is fetched.

``market_open`` is different: it is worked out, not read. It is how much of the candle had prices
from the real market behind a 24/7 market, 0 to 1 (``sessions.py``), from hours published ahead of
time, and 1.0 on every candle of a market with no such hours. So it is never missing and never
holds a trade back. ``indicators.atr_active`` reads it.
"""
import bisect
import json
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

from . import certs, data, spec, state

NAMES = spec.INPUT_NAMES
HOUR = 3_600_000
DAY = 86_400_000
#: Worked out from the market's own hours: no source to read, on any candle source.
COMPUTED = ("market_open",)
MAX_AGE_MS = {"funding": 12 * HOUR, "open_interest": 2 * HOUR, "market_open": 0}
UNITS = {"funding": "basis points per 8 hours, settled rate (1.0 = 0.01%; positive: longs pay)",
         "open_interest": "coins (base asset) held open on the perpetual",
         "market_open": "how much of the candle had prices from the real market behind a 24/7 market, 0 "
                        "to 1; 1 on every candle of a market with no hours of its own (crypto)"}
WORDS = {"funding": "funding", "open_interest": "open interest", "market_open": "market hours"}
SHORT_UNITS = {"funding": "bps per 8 h, settled", "open_interest": "coins", "market_open": "0-1, share of the candle"}

REFRESH_S = 60.0          # a series read less than this long ago is not read again
RETRY_S = 60.0            # live: a failed read waits this long before the next try
LIVE_TIMEOUT_S = 5.0      # live: each request
BACKTEST_TIMEOUT_S = 20.0
TAIL_MS = 3 * DAY         # read first, so the newest values arrive before the backfill
OVERLAP_MS = DAY          # re-read when extending a cached series
SLOW_S = 2.0              # live: a read that failed after this long pauses the whole source
SETTLE_MS = 60_000        # hourly funding is known this long after the hour

_mem: Dict[Tuple[str, str, str], Dict] = {}
_locks: Dict[Tuple[str, str, str], threading.Lock] = {}
_locks_lock = threading.Lock()
_slow: Dict[str, float] = {}   # source -> when a live read of it last hung


class InputsError(ValueError):
    pass


def _have(source: str) -> List[str]:
    """The inputs a source offers."""
    entry = data.input_source(source) or {}
    return [n for n in NAMES if n in entry]


def which_have(name: str) -> List[str]:
    """Every source that offers ``name`` (built in, then the user's own)."""
    out = []
    for src in data.sources():
        try:
            if name in _have(src):
                out.append(src)
        except Exception:  # noqa: BLE001 - a broken local source just is not listed
            pass
    return out


def require(strategy, source: str) -> None:
    """Raise a clear error when ``source`` lacks an input ``strategy`` declares."""
    wanted = [n for n in (getattr(strategy, "inputs", None) or []) if n not in COMPUTED]
    if not wanted:
        return
    missing = [n for n in wanted if n not in _have(source)]
    if not missing:
        return
    n = missing[0]
    have = which_have(n)
    raise InputsError(
        f"{strategy.name} reads {WORDS[n]}, and the {source} source has none here. "
        f"Sources with {WORDS[n]}: {', '.join(have) or 'none'}. Set data: to one of them in "
        f"strategy.md or pass --data, or add {n}(symbol, start_ms, end_ms) to a source of your "
        f"own (see `opentradingagents list --inputs`).")


def describe() -> Dict:
    """What ``list --inputs`` prints: every source and which inputs it has, with the limits."""
    out = {}
    for src in data.sources():
        try:
            entry = data.input_source(src)
        except Exception as e:  # noqa: BLE001
            out[src] = {"error": str(e)[:200]}
            continue
        row = {}
        for n in (n for n in NAMES if n not in COMPUTED):
            if entry and n in entry:
                row[n] = f"{entry['label']}, {(entry.get('history') or {}).get(n, 'history as served')}"
            else:
                row[n] = None
        if entry and entry.get("note"):
            row["note"] = entry["note"]
        if entry and entry.get("why_not"):
            row["why_not"] = dict(entry["why_not"])
        out[src] = row
    return {"inputs": {n: {"unit": UNITS[n], "max_age_hours": MAX_AGE_MS[n] / HOUR} for n in NAMES if n not in COMPUTED},
            "timing": "a candle gets the newest value known at or before its close (ts + timeframe)",
            "sources": out,
            "computed_inputs": {n: {"from": "the market's own hours (sessions.py), on any source", "unit": UNITS[n]}
                                for n in COMPUTED},
            "not_available": "null means that source has no history of it here; csv:<path> and - "
                             "carry none. A source of your own can add funding(symbol, start_ms, "
                             "end_ms) and open_interest(...) returning [{known_at, value}]"}


# ---------------------------------------------------------------- the series and its cache

def _cache_name(source: str, name: str, symbol: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"{source}-{name}-{symbol.upper()}")
    return f"cache/inputs-{safe}.json"


def _read_cache(name: str) -> Dict:
    try:
        got = state.read_json(name, {})
        return {"rows": [(int(t), float(v)) for t, v in got["rows"]], "from": got["from"], "to": got["to"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"rows": [], "from": None, "to": None}


def _write_cache(name: str, mem: Dict) -> None:
    """One file, replaced in one step: another process never reads half of it."""
    if state.READ_ONLY:
        return
    path = state.home() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"from": mem["from"], "to": mem["to"], "rows": mem["rows"]}))
    tmp.replace(path)


def _lock(key) -> threading.Lock:
    with _locks_lock:
        return _locks.setdefault(key, threading.Lock())


def series(source: str, name: str, symbol: str, start_ms: int, live: bool = False,
           now: Optional[float] = None) -> Dict:
    """``{"rows": [(known_at, value)], "error": str|None}`` covering ``start_ms`` to now.

    Read from the cache and extended: the newest part first, then any older part not yet
    held. A backtest raises when a read fails; live keeps what it has and says why."""
    entry = data.input_source(source) or {}
    fetch = entry.get(name)
    if fetch is None:
        raise InputsError(f"the {source} source has no {WORDS[name]}")
    key = (source, name, symbol.upper())
    with _lock(key):
        now = time.time() if now is None else now
        now_ms = int(now * 1000)
        mem = _mem.get(key)
        if mem is None:
            mem = _mem[key] = {**_read_cache(_cache_name(*key)), "read_at": 0.0, "failed_at": 0.0,
                               "error": None}
        covered = mem["from"] is not None and mem["from"] <= start_ms
        if covered and now - mem["read_at"] < REFRESH_S:
            return {"rows": mem["rows"], "error": mem["error"]}
        if live and covered and name in entry.get("hourly", ()) and _hour(now_ms) == _hour(mem["read_at"] * 1000):
            return {"rows": mem["rows"], "error": mem["error"]}   # nothing settled since
        if live and now - max(mem["failed_at"], _slow.get(source, 0.0)) < RETRY_S:
            return {"rows": mem["rows"], "error": mem["error"] or f"{source} is not answering"}
        timeout = LIVE_TIMEOUT_S if live else BACKTEST_TIMEOUT_S
        jobs = []                                    # (from, to, is_backfill)
        if mem["from"] is not None and mem["to"] is not None:
            jobs.append((max(start_ms, mem["to"] - OVERLAP_MS), now_ms, False))
            if start_ms < mem["from"]:
                jobs.append((start_ms, mem["from"] + OVERLAP_MS, True))
        else:
            tail_from = max(start_ms, now_ms - TAIL_MS)
            jobs.append((tail_from, now_ms, False))
            if start_ms < tail_from:
                jobs.append((start_ms, tail_from + OVERLAP_MS, True))
        merged, t0 = dict(mem["rows"]), time.monotonic()
        try:
            for a, b, backfill in jobs:
                for t, v in fetch(symbol, a, b, timeout):
                    merged.setdefault(int(t), float(v))   # a settled value never changes
                if backfill:
                    mem["from"] = start_ms
                else:
                    mem["to"] = now_ms
                    mem["from"] = a if mem["from"] is None else min(mem["from"], a)
            mem["error"], mem["read_at"] = None, now
        except Exception as e:  # noqa: BLE001 - a failed read is reported, not fatal live
            mem["failed_at"], mem["error"] = now, certs.brief(e, 200)
            if live and time.monotonic() - t0 >= SLOW_S:
                _slow[source] = now
            if not live:
                raise InputsError(f"{WORDS[name]} for {symbol.upper()} from {source} could not be "
                                  f"read: {e}") from e
        finally:
            mem["rows"] = sorted(merged.items())
            _write_cache(_cache_name(*key), mem)
        return {"rows": mem["rows"], "error": mem["error"]}


def _hour(ms: float) -> int:
    """The last whole hour whose funding is known by ``ms``."""
    return int((ms - SETTLE_MS) // HOUR)


def value_at(rows: List[Tuple[int, float]], close_ms: int, max_age_ms: int) -> Optional[float]:
    """The newest value with known_at <= close_ms, or None if there is none, or if the next one
    was due by then. Only values already known decide that, so a later value changes nothing."""
    i = bisect.bisect_right(rows, (close_ms, float("inf"))) - 1
    if i < 0:
        return None
    t, v = rows[i]
    gaps = [rows[j][0] - rows[j - 1][0] for j in range(max(1, i - 2), i + 1)]
    if gaps:
        max_age_ms = min(max_age_ms, max(min(gaps), HOUR) - 1)   # at the due moment it is gone
    return v if close_ms - t <= max_age_ms else None


# ---------------------------------------------------------------- onto the candles

def attach(strategy, source: str, symbol: str, candles: List[dict], live: bool = False,
           now: Optional[float] = None) -> Tuple[List[dict], Optional[Dict]]:
    """``candles`` with the strategy's declared inputs added, and a report of their coverage.

    A strategy that declares none gets the very same list back and ``None``: no copy, no read.
    The candles passed in are never changed (they may be a shared cache); new dicts are made."""
    wanted = list(getattr(strategy, "inputs", None) or [])
    if not wanted:
        return candles, None
    require(strategy, source)
    if not candles:
        return candles, None
    tf = data.timeframe_ms(strategy.timeframe)
    first_close = candles[0]["ts"] + tf
    entry = data.input_source(source) or {}
    out = [dict(c) for c in candles]
    report: Dict = {"used": wanted, "source": source, "symbol": symbol.upper(),
                    "from": entry.get("label"), "timing": "newest value known at or before "
                    "each candle's close (ts + timeframe)"}
    if entry.get("note"):
        report["note"] = entry["note"]
    if "market_open" in wanted:
        _attach_market_open(source, symbol, out, tf, report)
    for n in (n for n in wanted if n not in COMPUTED):
        got = series(source, n, symbol, first_close - MAX_AGE_MS[n], live=live, now=now)
        rows = got["rows"]
        known = 0
        first_ts = None
        for c in out:
            v = value_at(rows, c["ts"] + tf, MAX_AGE_MS[n])
            c[n] = v
            if v is not None:
                known += 1
                first_ts = c["ts"] if first_ts is None else first_ts
        report[n] = {"unit": UNITS[n], "max_age_hours": MAX_AGE_MS[n] / HOUR,
                     "history": (entry.get("history") or {}).get(n),
                     "bars": len(out), "known_bars": known,
                     "missing_pct": round(100.0 * (len(out) - known) / len(out), 2),
                     "first_known_ts": first_ts, "last_is_known": out[-1][n] is not None,
                     "says": coverage_says(n, out, tf)}
        if got["error"]:
            report[n]["read_error"] = got["error"]
    return out, report


def attach_computed(strategy, source: Optional[str], symbol: str, candles: List[dict]) -> List[dict]:
    """``candles`` with the inputs that need no reading (``COMPUTED``) when the strategy declares them,
    else the same list: for What if, which reads no other input."""
    if not source or not candles or "market_open" not in (getattr(strategy, "inputs", None) or []):
        return candles
    out = [dict(c) for c in candles]
    _attach_market_open(source, symbol, out, data.timeframe_ms(strategy.timeframe), {})
    return out


def _attach_market_open(source: str, symbol: str, out: List[dict], tf: int, report: Dict) -> None:
    from . import sessions
    vals, cal = sessions.market_open(source, symbol, out, tf)
    for c, v in zip(out, vals):
        c["market_open"] = v
    shut = sum(1 for v in vals if v < 0.5)
    report["market_open"] = {
        "unit": UNITS["market_open"], "max_age_hours": None, "history": cal.name if cal else None,
        "bars": len(out), "known_bars": len(out), "missing_pct": 0.0, "first_known_ts": out[0]["ts"],
        "last_is_known": True, "closed_bars": shut,
        "says": (f"The {cal.name} gave no prices for most of {shut} of {len(out)} candles (weekends, holidays "
                 f"and the like)" if cal else
                 f"{symbol.upper()} on {source} has no market hours here, so every candle counts as open")}


def coverage_says(name: str, candles: List[dict], tf: int) -> str:
    """One plain sentence on how much of the candles have this input."""
    n = len(candles)
    known = [i for i, c in enumerate(candles) if c.get(name) is not None]
    word = WORDS[name]
    if not known:
        return f"{word} is unknown on every one of the {n} candles"
    if len(known) == n:
        return f"{word} is known on all {n} candles"
    span = (candles[-1]["ts"] - candles[0]["ts"] + tf) / DAY
    tail = (candles[-1]["ts"] - candles[known[0]]["ts"] + tf) / DAY
    gaps = (known[-1] - known[0] + 1) - len(known)
    if gaps == 0 and known[-1] == n - 1:
        return f"{word} covers the last {_days(tail)} of {_days(span)} days"
    return (f"{word} is known on {len(known)} of {n} candles "
            f"({round(100.0 * len(known) / n, 1)}%)")


def _days(d: float) -> str:
    return str(int(round(d))) if d >= 10 else f"{d:.1f}"


def into_result(res: Dict, report: Optional[Dict]) -> None:
    """Put the coverage report on a backtest result, with a plain warning for any gap."""
    if not report:
        return
    res["inputs"] = report
    for n in report["used"]:
        r = report[n]
        if r["known_bars"] < r["bars"]:
            res.setdefault("warnings", []).append(
                f"{r['says']}; on a candle without it the strategy opened nothing.")
            res.setdefault("says", []).append(res["warnings"][-1])
    if report.get("note"):
        res.setdefault("says", []).append(report["note"])


def summary(reports: Dict[str, Dict]) -> Optional[Dict]:
    """One report for a pooled run: the first market's labels, each market's coverage."""
    reports = {k: v for k, v in reports.items() if v}
    if not reports:
        return None
    first = next(iter(reports.values()))
    out = {k: first[k] for k in ("used", "source", "from", "timing") if k in first}
    if first.get("note"):
        out["note"] = first["note"]
    for n in first["used"]:
        bars = sum(r[n]["bars"] for r in reports.values())
        known = sum(r[n]["known_bars"] for r in reports.values())
        out[n] = {"unit": UNITS[n], "max_age_hours": MAX_AGE_MS[n] / HOUR,
                  "history": first[n].get("history"), "bars": bars, "known_bars": known,
                  "missing_pct": round(100.0 * (bars - known) / bars, 2) if bars else 0.0,
                  "per_symbol": {s: r[n]["says"] for s, r in reports.items()},
                  "says": f"{WORDS[n]} is known on {known} of {bars} candles across "
                          f"{len(reports)} markets"}
    return out


def _reset() -> None:
    """Forget the in-memory series (tests)."""
    _mem.clear()
    _slow.clear()
