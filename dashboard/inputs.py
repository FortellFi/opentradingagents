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

FIXED-SOURCE INPUTS (``FIXED_INPUT_SOURCE``) do not come from the candle source but from one outside
source each, by market symbol: insider buying, fund holdings, futures positioning, news tone and
crypto mood. The same timing rule holds, with ``known_at`` set by each provider to the moment the
value was published, never the date it is about. Live, a value is also never used before this
computer first read it where the source gives no exact publication time. A source that is off, a
market it does not cover, or a last good read that is too old gives ``None``. Live they never read
inline: the stored values are used at once and a refresh runs in the background.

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

#: Fixed-source inputs: their value does not come from the candle source but from a dedicated
#: outside source keyed only by the market symbol, so the same input works on any candle source.
#: Each maps to the source id that must be switched on for it (see ``dashboard/sources.py``).
FIXED_INPUT_SOURCE = {
    "insider_buy_usd": "sec-insiders", "insider_buyers": "sec-insiders",
    "spec_net_pct": "cftc", "spec_net_pct_rank": "cftc",
    "fund_holders": "sec-13f", "fund_holders_chg": "sec-13f", "fund_shares_chg_pct": "sec-13f",
    "news_tone": "gdelt", "news_tone_z": "gdelt",
    "crypto_mood": "crypto-fng",
}
INSIDER_WINDOW_MS = 90 * DAY     # the trailing window the insider aggregates cover (acceptance based)
POSITIONING_WINDOW_MS = 3 * 365 * DAY   # the trailing range the positioning rank sits in (3 years)
POSITIONING_MAX_AGE_MS = 10 * DAY       # a weekly report is stale about a week on, before the next
FIXED_FRESH_S = 6 * 3600         # a fixed source is re-read at most this often per symbol
FIXED_RETRY_S = 300.0            # live: wait this long after a failed fixed read before the next try
FIXED_TIMEOUT_S = 8.0            # each outside request for a fixed source
FIXED_DEADLINE_S = 25.0          # the whole fixed-source read stops starting fetches after this
#: A value is unknown on a candle that closes more than this after the last successful read, so a
#: stale cache can never open a new position: "no filings seen" is a zero only within a good read.
FIXED_STALE_MS = {"insider": 2 * DAY, "positioning": 2 * DAY, "news": 2 * DAY, "cmood": 2 * DAY}
#: A quarter's 13F numbers stay usable this long after they became known; the next quarter's data
#: set is known about 91 days later, so a missing build never leaves an old quarter in place.
FUNDS_MAX_AGE_MS = 120 * DAY
NEWS_MAX_AGE_MS = 2 * DAY
CRYPTO_MOOD_MAX_AGE_MS = 2 * DAY + 2 * HOUR

MAX_AGE_MS = {"funding": 12 * HOUR, "open_interest": 2 * HOUR, "market_open": 0,
              "insider_buy_usd": INSIDER_WINDOW_MS, "insider_buyers": INSIDER_WINDOW_MS,
              "spec_net_pct": POSITIONING_MAX_AGE_MS, "spec_net_pct_rank": POSITIONING_MAX_AGE_MS,
              "fund_holders": FUNDS_MAX_AGE_MS, "fund_holders_chg": FUNDS_MAX_AGE_MS,
              "fund_shares_chg_pct": FUNDS_MAX_AGE_MS, "news_tone": NEWS_MAX_AGE_MS,
              "news_tone_z": NEWS_MAX_AGE_MS, "crypto_mood": CRYPTO_MOOD_MAX_AGE_MS}
UNITS = {"funding": "basis points per 8 hours, settled rate (1.0 = 0.01%; positive: longs pay)",
         "open_interest": "coins (base asset) held open on the perpetual",
         "market_open": "how much of the candle had prices from the real market behind a 24/7 market, 0 "
                        "to 1; 1 on every candle of a market with no hours of its own (crypto)",
         "insider_buy_usd": "US dollars of open-market insider purchases over the trailing 90 days "
                            "(code P, acquired; by filing acceptance time, never the trade date)",
         "insider_buyers": "distinct insiders who made an open-market purchase in the trailing 90 days",
         "spec_net_pct": "large speculators' net futures position as a percent of open interest "
                         "(CFTC weekly; positive means net long), known from the Friday it is published",
         "spec_net_pct_rank": "where spec_net_pct sits in its own trailing 3-year range, 0-100, using "
                              "only reports known by the candle's close",
         "fund_holders": "investment managers (13F filers) reporting a long position in the stock at the "
                         "latest quarter end, known from 30 days after its data set's filing window",
         "fund_holders_chg": "change in fund_holders from the quarter before (managers, + or -)",
         "fund_shares_chg_pct": "percent change in the shares those managers held from the quarter "
                                "before; unknown when a split or a CUSIP change cannot be ruled out",
         "news_tone": "GDELT average tone of the articles matching news_phrase over the trailing 7 "
                      "complete UTC days, weighted by article count (about -10 to +10; below 0 is "
                      "negative); a day with no articles is left out, never counted as neutral",
         "news_tone_z": "news_tone against its own trailing 180 days, in standard deviations",
         "crypto_mood": "Crypto Fear and Greed Index, 0 (extreme fear) to 100 (extreme greed); one value "
                        "for the whole crypto market, computed from Bitcoin (source: alternative.me)"}
WORDS = {"funding": "funding", "open_interest": "open interest", "market_open": "market hours",
         "insider_buy_usd": "insider buying (dollars)", "insider_buyers": "insider buyers",
         "spec_net_pct": "speculator net position", "spec_net_pct_rank": "speculator net position rank",
         "fund_holders": "fund holders", "fund_holders_chg": "change in fund holders",
         "fund_shares_chg_pct": "change in fund shares", "news_tone": "news tone",
         "news_tone_z": "news tone against its usual", "crypto_mood": "crypto mood"}
SHORT_UNITS = {"funding": "bps per 8 h, settled", "open_interest": "coins", "market_open": "0-1, share of the candle",
               "insider_buy_usd": "USD, trailing 90 d", "insider_buyers": "count, trailing 90 d",
               "spec_net_pct": "% of open interest", "spec_net_pct_rank": "0-100, trailing 3 y",
               "fund_holders": "managers, quarterly", "fund_holders_chg": "managers vs last quarter",
               "fund_shares_chg_pct": "% vs last quarter", "news_tone": "tone, trailing 7 d",
               "news_tone_z": "std devs vs 180 d", "crypto_mood": "0-100, crypto-wide"}


def is_fixed(name: str) -> bool:
    """Whether an input comes from a fixed outside source (SEC, CFTC) rather than the candle source."""
    return name in FIXED_INPUT_SOURCE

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
    wanted = [n for n in (getattr(strategy, "inputs", None) or []) if not is_fixed(n) and n not in COMPUTED]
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
        for n in (n for n in NAMES if not is_fixed(n) and n not in COMPUTED):
            if entry and n in entry:
                row[n] = f"{entry['label']}, {(entry.get('history') or {}).get(n, 'history as served')}"
            else:
                row[n] = None
        if entry and entry.get("note"):
            row["note"] = entry["note"]
        if entry and entry.get("why_not"):
            row["why_not"] = dict(entry["why_not"])
        out[src] = row
    fixed = {n: {"from": FIXED_INPUT_SOURCE[n], "unit": UNITS[n]} for n in NAMES if is_fixed(n)}
    return {"inputs": {n: {"unit": UNITS[n], "max_age_hours": MAX_AGE_MS[n] / HOUR}
                       for n in NAMES if n not in COMPUTED},
            "timing": "a candle gets the newest value known at or before its close (ts + timeframe)",
            "sources": out, "fixed_inputs": fixed,
            "computed_inputs": {n: {"from": "the market's own hours (sessions.py), on any source", "unit": UNITS[n]}
                                for n in COMPUTED},
            "not_available": "null means that candle source has no history of it here; csv:<path> and "
                             "- carry none. A source of your own can add funding(symbol, start_ms, "
                             "end_ms) and open_interest(...) returning [{known_at, value}]. The "
                             "fixed_inputs come from an outside source (SEC, CFTC) by symbol, not the "
                             "candle source, and need that source switched on under Data."}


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


def _lock(key):
    # Reentrant: a synchronous fixed-source refresh re-enters the same key's lock the caller holds.
    with _locks_lock:
        return _locks.setdefault(key, threading.RLock())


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
    for n in (n for n in wanted if not is_fixed(n) and n not in COMPUTED):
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
    _attach_fixed(wanted, symbol, out, tf, report, live, now,
                  news_phrase=phrase_for(strategy, symbol))
    return out, report


def phrase_for(strategy, symbol: str) -> Optional[str]:
    """The news search words for one market: the strategy's ``news_phrase`` (a text, or a map of
    market to text), else the phrase saved for that market with ``mood SYMBOL --phrase ... --save``.
    None when neither says: a ticker is never searched on its own."""
    p = getattr(strategy, "news_phrase", None)
    if isinstance(p, dict):
        p = p.get(symbol.upper()) or p.get(symbol)
    if isinstance(p, str) and p.strip():
        return p.strip()
    return saved_phrases().get(symbol.upper())


PHRASES_FILE = "news-phrases.json"


def saved_phrases() -> Dict[str, str]:
    try:
        got = state.read_json(PHRASES_FILE, {})
        return {str(k).upper(): str(v) for k, v in got.items()} if isinstance(got, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def save_phrase(symbol: str, phrase: Optional[str]) -> Dict[str, str]:
    """Keep (or with None, forget) the news search words for one market."""
    from .providers import gdelt
    with state.lock():
        cur = saved_phrases()
        if phrase is None:
            cur.pop(symbol.upper(), None)
        else:
            cur[symbol.upper()] = gdelt.clean_phrase(phrase)
        state.write_json(PHRASES_FILE, cur)
    return cur


# ---------------------------------------------------------------- fixed-source inputs (SEC, CFTC)

_fixed_mem: Dict[Tuple[str, str], Dict] = {}   # (kind, SYMBOL) -> {data, read_at, failed_at, error}


def _attach_fixed(wanted: List[str], symbol: str, out: List[dict], tf: int, report: Dict,
                  live: bool, now: Optional[float], news_phrase: Optional[str] = None) -> None:
    """Set the declared fixed-source inputs (insider_*, spec_*) on every candle, and report their
    coverage, going through the dedicated per-kind readers. Each is keyed only by the market symbol,
    read from its own outside source, and left ``None`` on every candle when that source is off, the
    market is out of scope, or nothing is known yet (so the strategy opens no new position)."""
    fixed = [n for n in wanted if is_fixed(n)]
    if not fixed:
        return
    closes = [c["ts"] + tf for c in out]
    if any(n in ("insider_buy_usd", "insider_buyers") for n in fixed):
        per = _insider_per_close(symbol, closes, live=live, now=now)
        for n in ("insider_buy_usd", "insider_buyers"):
            if n in fixed:
                _set_fixed(out, report, n, [p[n] for p in per["rows"]], tf, per.get("error"),
                           per.get("state"))
    if any(n in ("spec_net_pct", "spec_net_pct_rank") for n in fixed):
        per = _positioning_per_close(symbol, closes, live=live, now=now)
        for n in ("spec_net_pct", "spec_net_pct_rank"):
            if n in fixed:
                _set_fixed(out, report, n, [p[n] for p in per["rows"]], tf, per.get("error"),
                           per.get("state"))
    if any(n in FUND_NAMES for n in fixed):
        per = _funds_per_close(symbol, closes, live=live, now=now)
        for n in FUND_NAMES:
            if n in fixed:
                _set_fixed(out, report, n, [p[n] for p in per["rows"]], tf, None, per.get("state"))
    if any(n in NEWS_NAMES for n in fixed):
        per = _news_per_close(symbol, news_phrase, closes, live=live, now=now)
        for n in NEWS_NAMES:
            if n in fixed:
                _set_fixed(out, report, n, [p[n] for p in per["rows"]], tf, per.get("error"),
                           per.get("state"))
                report[n]["phrase"] = news_phrase
    if "crypto_mood" in fixed:
        per = _crypto_mood_per_close(closes, live=live, now=now)
        _set_fixed(out, report, "crypto_mood", per["rows"], tf, per.get("error"), per.get("state"))
        from .providers import fear_greed
        report["crypto_mood"]["attribution"] = fear_greed.ATTRIBUTION
        report["crypto_mood"]["scope"] = fear_greed.SCOPE


FUND_NAMES = ("fund_holders", "fund_holders_chg", "fund_shares_chg_pct")
NEWS_NAMES = ("news_tone", "news_tone_z")


def _funds_per_close(symbol: str, closes: List[int], live: bool, now: Optional[float]) -> Dict:
    """For each close, the 13F numbers of the newest quarter known by then. Read from the data
    built on this computer only (``funds TICKER --build``); this never makes a request, so a
    backtest, paper and live read the very same files. Live, a quarter is also never used before
    this computer first had it. None when the source is off, the market is not a US stock or ETF,
    the ticker has no CUSIP, the quarter is unknown, or the newest one is over 120 days old."""
    from . import markets, sources
    from .providers import sec_13f
    blank = [{n: None for n in FUND_NAMES} for _ in closes]
    if not sources.is_on(sec_13f.SOURCE):
        return {"rows": blank, "state": "off: switch it on under Data"}
    sym = sec_13f.sec_edgar.normalize_symbol(symbol)
    if markets.asset_class(sym) in ("crypto", "commodity", "fx", "index"):
        return {"rows": blank, "state": "not a US stock or ETF"}
    ser = sec_13f.series_for(sym)
    if not ser["mapping"]["cusips"]:
        return {"rows": blank, "state": ser["mapping"]["why"]}
    if not ser["rows"]:
        return {"rows": blank, "state": f"no 13F data built yet: run funds {sym} --build"}
    # Newest quarter first. A row may be used from its rule time; live, also never before this
    # computer first had it. Among the rows usable at a close the NEWEST QUARTER wins (never a row
    # that merely arrived later), and its age is counted from the rule time, never from first-seen,
    # so a late download can neither bring back an older quarter nor keep a stale one alive.
    by_period = sorted(ser["rows"], key=lambda r: r["period"], reverse=True)

    def usable_from(r) -> int:
        k = int(r["known_at_ms"])
        if live and r.get("first_seen_ms"):
            k = max(k, int(r["first_seen_ms"]))
        return k
    rows = []
    for close in closes:
        r = next((x for x in by_period if usable_from(x) <= close), None)
        if r is None or close - int(r["known_at_ms"]) > FUNDS_MAX_AGE_MS:
            rows.append({n: None for n in FUND_NAMES})
            continue
        rows.append({n: r.get(n) for n in FUND_NAMES})
    # Say it when live waited for a download the backtest would not have waited for: then live and
    # a backtest over the same candles differ on purpose, and the report must not hide it.
    late = [r for r in by_period if r.get("first_seen_ms") and int(r["first_seen_ms"]) > int(r["known_at_ms"])
            and closes and int(r["known_at_ms"]) <= closes[-1]]
    note = None
    if live and late:
        days = max(int(r["first_seen_ms"]) - int(r["known_at_ms"]) for r in late) / DAY
        note = (f"live waited for the download: {', '.join(r['period'] for r in late)} reached this computer "
                f"up to {days:.0f} days after the rule time, so a backtest uses it earlier than live did")
    return {"rows": rows, "state": note}


def _news_per_close(symbol: str, phrase: Optional[str], closes: List[int], live: bool,
                    now: Optional[float]) -> Dict:
    """For each close, ``news_tone`` and ``news_tone_z`` for the market's search phrase. Without a
    phrase nothing is searched and both are None."""
    from .providers import gdelt
    blank = [{n: None for n in NEWS_NAMES} for _ in closes]
    if not phrase:
        from . import sources
        if not sources.is_on(gdelt.SOURCE):
            return {"rows": blank, "state": "off: switch it on under Data"}
        return {"rows": blank, "state": "needs a search phrase: news_phrase in strategy.md, or "
                                         f"mood {symbol.upper()} --phrase \"...\" --save"}
    try:
        key = f"{symbol.upper()}-{gdelt.phrase_key(phrase)}"
    except ValueError as e:
        return {"rows": blank, "state": f"bad search phrase: {e}"}
    snap = _fixed_snapshot("news", key, gdelt.SOURCE, False, _news_fetch(phrase), live, now)
    payload, read_at_ms = snap["payload"], snap["read_at_ms"]
    if not payload:
        return {"rows": blank, "error": snap["error"], "state": snap["state"]}
    upper = read_at_ms + FIXED_STALE_MS["news"]
    vals = gdelt.values_at(payload.get("rows") or [], closes, live=live)
    rows = [v if close <= upper else {n: None for n in NEWS_NAMES} for v, close in zip(vals, closes)]
    return {"rows": rows, "error": snap["error"], "state": snap["state"]}


def _crypto_mood_per_close(closes: List[int], live: bool, now: Optional[float]) -> Dict:
    from .providers import fear_greed
    snap = _fixed_snapshot("cmood", "ALL", fear_greed.SOURCE, False, _crypto_mood_fetch(), live, now)
    payload, read_at_ms = snap["payload"], snap["read_at_ms"]
    if not payload:
        return {"rows": [None] * len(closes), "error": snap["error"], "state": snap["state"]}
    upper = read_at_ms + FIXED_STALE_MS["cmood"]
    vals = fear_greed.values_at(payload.get("rows") or [], closes, live=live)
    return {"rows": [v if close <= upper else None for v, close in zip(vals, closes)],
            "error": snap["error"], "state": snap["state"]}


def _news_fetch(phrase: str, timeout: float = FIXED_TIMEOUT_S):
    def fetch(prev: Optional[Dict], contact: str, deadline: float) -> Dict:
        from .providers import gdelt
        now_ms = int(time.time() * 1000)
        old = (prev or {}).get("rows") or []
        start = (int(old[-1][0]) - 3 * DAY) if old else now_ms - gdelt.HISTORY_DAYS * DAY
        new = gdelt.fetch_days(phrase, start, now_ms, timeout=timeout, now_ms=now_ms,
                               deadline=deadline)
        return {"matched": True, "partial": False, "phrase": phrase,
                "query": gdelt.query_for(phrase), "rows": gdelt.merge(old, new, now_ms)}
    return fetch


def _crypto_mood_fetch(timeout: float = FIXED_TIMEOUT_S):
    def fetch(prev: Optional[Dict], contact: str, deadline: float) -> Dict:
        from .providers import fear_greed
        now_ms = int(time.time() * 1000)
        rows = fear_greed.merge((prev or {}).get("rows") or [], fear_greed.fetch(timeout=timeout),
                                now_ms)
        return {"matched": True, "partial": False, "rows": rows}
    return fetch


def _set_fixed(out: List[dict], report: Dict, name: str, values: List, tf: int,
               error: Optional[str], state: Optional[str]) -> None:
    known = 0
    first_ts = None
    for c, v in zip(out, values):
        c[name] = v
        if v is not None:
            known += 1
            first_ts = c["ts"] if first_ts is None else first_ts
    report[name] = {"unit": UNITS[name], "from": FIXED_INPUT_SOURCE[name],
                    "bars": len(out), "known_bars": known,
                    "missing_pct": round(100.0 * (len(out) - known) / len(out), 2) if out else 0.0,
                    "first_known_ts": first_ts, "last_is_known": bool(out) and out[-1][name] is not None,
                    "says": coverage_says(name, out, tf)}
    if state:
        report[name]["state"] = state
    if error:
        report[name]["read_error"] = error


def _insider_per_close(symbol: str, closes: List[int], live: bool, now: Optional[float]) -> Dict:
    """For each candle close, the trailing-90-day insider open-market purchase dollars and distinct
    buyer count. ``None`` before coverage begins, after the last good read goes stale, or when the
    source is off/out of scope. Never fetches inline when ``live``: it returns the cached snapshot
    at once and refreshes in the background."""
    snap = _fixed_snapshot("insider", symbol, "sec-insiders", True, _insider_fetch(symbol), live, now)
    payload, read_at_ms = snap["payload"], snap["read_at_ms"]
    blank = [{"insider_buy_usd": None, "insider_buyers": None} for _ in closes]
    if not payload or not payload.get("matched"):
        return {"rows": blank, "error": snap["error"], "state": snap["state"]}
    events = payload.get("events") or []
    cov = payload.get("coverage_start_ms")      # earliest filing acceptance actually read
    upper = read_at_ms + FIXED_STALE_MS["insider"]      # a close past our last good read is unknown
    rows = []
    for close in closes:
        # The WHOLE trailing window must be at/after the oldest filing we read. The list of recent
        # filings has a start, on a complete read too, and what came before it was never read: a
        # window reaching past it could hold a short sum, so the value is None.
        covered_from = close - INSIDER_WINDOW_MS
        if cov is None or covered_from < cov or close > upper:
            rows.append({"insider_buy_usd": None, "insider_buyers": None})
            continue
        lo = close - INSIDER_WINDOW_MS
        win = [e for e in events if lo < e["known"] <= close]
        usd = round(sum(e["usd"] for e in win if e["usd"]), 2)
        buyers = len({o for e in win for o in e["owners"]})
        rows.append({"insider_buy_usd": usd, "insider_buyers": buyers})
    return {"rows": rows, "error": snap["error"], "state": snap["state"]}


def _positioning_per_close(symbol: str, closes: List[int], live: bool, now: Optional[float]) -> Dict:
    """For each candle close, large speculators' net position as a percent of open interest from the
    latest report known then, and its place in the trailing 3-year range. ``None`` when the source is
    off, the market is unmapped, the report is stale, or the last good read has gone stale."""
    from .providers import cftc
    snap = _fixed_snapshot("positioning", symbol, "cftc", False, _positioning_fetch(symbol), live, now)
    payload, read_at_ms = snap["payload"], snap["read_at_ms"]
    blank = [{"spec_net_pct": None, "spec_net_pct_rank": None} for _ in closes]
    if not payload or not payload.get("matched"):
        return {"rows": blank, "error": snap["error"], "state": snap["state"]}
    # Each row is [known_at_ms, net_pct, first_seen_ms, report_date]. In live, a report can never be
    # known before we first saw it, so use the later of the rule's time and first-seen; a backtest
    # trusts the rule (historical reports have real release dates) and ignores first-seen.
    series_rows = []
    for r in payload.get("rows") or []:
        known = int(r[0])
        if live and len(r) >= 3 and r[2] is not None:
            known = max(known, int(r[2]))
        series_rows.append((known, float(r[1])))
    series_rows.sort()
    upper = read_at_ms + FIXED_STALE_MS["positioning"]
    rows = []
    for close in closes:
        if close > upper:
            rows.append({"spec_net_pct": None, "spec_net_pct_rank": None})
            continue
        v = value_at(series_rows, close, POSITIONING_MAX_AGE_MS)
        if v is None:
            rows.append({"spec_net_pct": None, "spec_net_pct_rank": None})
            continue
        lo = close - POSITIONING_WINDOW_MS
        # One value per week before ranking, so the twice-weekly reports do not overweight the recent
        # weeks of the three-year range (see cftc.weekly_sample).
        window = cftc.weekly_sample([(k, val) for k, val in series_rows if lo <= k <= close])
        rows.append({"spec_net_pct": v, "spec_net_pct_rank": cftc.rank_in_window(window, v)})
    return {"rows": rows, "error": snap["error"], "state": snap["state"]}


# -- the readers' fetch closures: run the provider, normalise to a small JSON-able payload --------

def _insider_fetch(symbol: str):
    def fetch(prev: Optional[Dict], contact: str, deadline: float) -> Dict:
        from .providers import sec_form4
        res = sec_form4.purchase_events(symbol, contact, timeout=FIXED_TIMEOUT_S, deadline=deadline,
                                        accessions=(prev or {}).get("accessions"))
        return {"matched": bool(res.get("matched")),
                "events": [{"known": e["known_at_ms"], "usd": e["usd"], "owners": e["owners"]}
                           for e in res.get("buys", [])],
                "coverage_start_ms": res.get("coverage_start_ms"),
                "accessions": res.get("accessions") or {}, "partial": bool(res.get("partial"))}
    return fetch


def _positioning_fetch(symbol: str):
    def fetch(prev: Optional[Dict], contact: str, deadline: float) -> Dict:
        from .providers import cftc
        res = cftc.report_series(symbol, timeout=FIXED_TIMEOUT_S)
        # Keep when each report date was first seen, so live use never trusts a report before we
        # actually fetched it (the later of the rule's time and first-seen). One request returns the
        # whole series, so a CFTC read is never partial; the driver's partial handling still applies.
        prev_seen = {r[3]: r[2] for r in (prev or {}).get("rows", []) if len(r) >= 4}
        now_ms = int(time.time() * 1000)
        rows = []
        for r in res.get("rows", []):
            date = r["report_date"]
            rows.append([r["known_at_ms"], r["net_pct"], prev_seen.get(date, now_ms), date])
        return {"matched": bool(res.get("matched")), "partial": False, "rows": rows}
    return fetch


# -- the shared driver: cached-or-None at once, refresh in the background, never inline when live --

def _fixed_cache_name(kind: str, symbol: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"{kind}-{symbol.upper()}")
    return f"cache/fixed-{safe}.json"


def _empty_snapshot(state_text: str) -> Dict:
    return {"matched": False, "payload": None, "read_at_ms": 0, "error": None, "state": state_text}


def _store_read(mem: Dict, new: Dict, now: float) -> None:
    """Keep a fetched payload. A **partial** read (a deadline or a count limit stopped it, so filings
    are still unread) keeps its parsed filings for the next run to continue from, but does NOT move
    the time of the last good read: the staleness clock only advances on a complete read, so a window
    that is not yet fully covered can never pass for complete."""
    mem["payload"], mem["error"] = new, None
    if not new.get("partial"):
        mem["read_at"] = now


def _snapshot_from(mem: Dict) -> Dict:
    payload, read_at = mem.get("payload"), mem.get("read_at", 0.0)
    if payload is None:
        state = "not read yet"
    elif payload.get("partial"):
        state = "still loading filings"
    else:
        state = None
    return {"matched": bool(payload and payload.get("matched")), "payload": payload,
            "read_at_ms": int(read_at * 1000), "error": mem.get("error"), "state": state}


def _fixed_snapshot(kind: str, symbol: str, src: str, needs_contact: bool, fetch, live: bool,
                    now: Optional[float]) -> Dict:
    """One snapshot of a fixed source for a symbol: ``{matched, payload, read_at_ms, error, state}``.

    When the source is off or lacks a contact, returns empty with no network touched. A backtest
    reads inline and raises on a hard failure. Live NEVER reads inline: it returns the cached
    snapshot straight away and, if that is missing or past its freshness, kicks off a background
    refresh (one at a time per symbol), under a failure back-off that holds even when nothing is
    cached. ``read_at_ms`` is the time of the last successful read; a caller treats a candle that
    closes after it (plus a short stale limit) as unknown, so a dead refresh never opens a position."""
    from . import sources
    key = (kind, symbol.upper())
    with _lock(key):
        now = time.time() if now is None else now
        if not sources.is_on(src):
            return _empty_snapshot(f"off: switch it on under Data")
        contact = ""
        if needs_contact:
            contact = sources.contact_of(src)
            if not contact:
                return _empty_snapshot("needs a contact under Data")
        mem = _fixed_mem.get(key)
        if mem is None:
            mem = _fixed_mem[key] = _load_fixed(_fixed_cache_name(*key))
        payload, read_at = mem.get("payload"), mem.get("read_at", 0.0)
        # A partial payload is never "fresh": its last good read is still old, so it keeps retrying.
        fresh = payload is not None and not payload.get("partial") and (now - read_at) < FIXED_FRESH_S
        if live or fresh:
            if not fresh:
                _maybe_refresh_bg(key, contact, fetch, now)
            return _snapshot_from(mem)                        # read mem now (a sync refresh updated it)
        try:                                                 # backtest, not fresh: read inline
            new = fetch(payload, contact, time.monotonic() + FIXED_DEADLINE_S)
            _store_read(mem, new, now)
            _write_fixed(_fixed_cache_name(*key), mem["payload"], mem["read_at"])
        except Exception as e:  # noqa: BLE001
            mem["failed_at"], mem["error"] = now, str(e)[:200]
            raise InputsError(f"{kind} for {symbol.upper()} could not be read: {e}") from e
        return _snapshot_from(mem)


#: Tests set this True to run the background refresh inline, so a live refresh is deterministic.
_REFRESH_SYNC = False


def _maybe_refresh_bg(key: Tuple[str, str], contact: str, fetch, now: float) -> None:
    """Start at most one background refresh for ``key``, under the failure back-off (which holds even
    when nothing is cached) and a minimum gap between attempts. Called while the key's lock is held."""
    mem = _fixed_mem[key]
    if mem.get("refreshing"):
        return
    if now - mem.get("failed_at", 0.0) < FIXED_RETRY_S:
        return
    if now - mem.get("refresh_started", 0.0) < FIXED_RETRY_S:
        return
    mem["refreshing"], mem["refresh_started"] = True, now
    prev, cache_name = mem.get("payload"), _fixed_cache_name(*key)
    if _REFRESH_SYNC:
        _refresh_run(key, cache_name, fetch, prev, contact, now)
    else:
        threading.Thread(target=_refresh_run, args=(key, cache_name, fetch, prev, contact, now),
                         daemon=True).start()


def _refresh_run(key: Tuple[str, str], cache_name: str, fetch, prev: Optional[Dict], contact: str,
                 now: float) -> None:
    """Run one refresh off the trading loop: fetch, then store under the key's lock. A failure is
    recorded (so the back-off holds), never raised. ``now`` stamps the read, so the freshness and
    back-off clocks stay consistent with the caller's."""
    try:
        new = fetch(prev, contact, time.monotonic() + FIXED_DEADLINE_S)
        read_at = 0.0 if new.get("partial") else now       # a partial read keeps the old good time
        with _lock(key):
            mem = _fixed_mem.get(key)
            if mem is not None:
                _store_read(mem, new, now)
                read_at = mem["read_at"]
        _write_fixed(cache_name, new, read_at)
    except Exception as e:  # noqa: BLE001 - a failed background read must never crash the loop
        with _lock(key):
            mem = _fixed_mem.get(key)
            if mem is not None:
                mem["failed_at"], mem["error"] = now, str(e)[:200]
    finally:
        with _lock(key):
            mem = _fixed_mem.get(key)
            if mem is not None:
                mem["refreshing"] = False


def _load_fixed(name: str) -> Dict:
    """Load a fixed-source cache. The last successful read time is stored WITH the data and restored
    here; a file without it counts as absent, so a stale cache can never fail open as fresh data."""
    base = {"payload": None, "read_at": 0.0, "failed_at": 0.0, "refresh_started": 0.0, "error": None,
            "refreshing": False}
    try:
        got = state.read_json(name, None)
    except (OSError, ValueError, TypeError):
        return base
    if not isinstance(got, dict) or "payload" not in got or not isinstance(got.get("read_at"), (int, float)):
        return base
    base["payload"], base["read_at"] = got["payload"], float(got["read_at"])
    return base


def _write_fixed(name: str, payload: Dict, read_at: float) -> None:
    if state.READ_ONLY:
        return
    path = state.home() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"payload": payload, "read_at": read_at}))
    tmp.replace(path)


def refresh_fixed(kind: str, key: str, fetch, deadline_s: float = FIXED_DEADLINE_S) -> Dict:
    """Run one fixed-source read now, from a command the user or their agent ran (``mood``), and
    keep it where the strategies' reader finds it, so a later backtest or live run uses the very
    same stored values. Raises on a failed read; the stored values stay."""
    k = (kind, key.upper())
    # As _refresh_run does: the key's lock is held only to copy the previous payload and to store the
    # result, never during the network read, so a slow source cannot stall a live read of this key.
    # "refreshing" keeps a second read of the same key (the background one) from running alongside.
    with _lock(k):
        mem = _fixed_mem.get(k)
        if mem is None:
            mem = _fixed_mem[k] = _load_fixed(_fixed_cache_name(*k))
        if mem.get("refreshing"):
            snap = _snapshot_from(mem)
            snap["state"] = "a read of this source is already running; try again in a moment"
            return snap
        mem["refreshing"] = True
        prev = mem.get("payload")
    now = time.time()
    try:
        new = fetch(prev, "", time.monotonic() + deadline_s)
    except Exception as e:  # noqa: BLE001
        with _lock(k):
            mem["failed_at"], mem["error"], mem["refreshing"] = now, str(e)[:200], False
        raise
    with _lock(k):
        try:
            _store_read(mem, new, now)
            _write_fixed(_fixed_cache_name(*k), mem["payload"], mem["read_at"])
            return _snapshot_from(mem)
        finally:
            mem["refreshing"] = False


def cached_fixed(kind: str, key: str) -> Dict:
    """What a fixed source last stored for ``key``, from disk or memory. Never a request."""
    k = (kind, key.upper())
    mem = _fixed_mem.get(k) or _load_fixed(_fixed_cache_name(*k))
    return _snapshot_from(mem)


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
    _fixed_mem.clear()
