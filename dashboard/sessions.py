"""Market hours of a market that trades around the clock while the market behind it does not.

A tokenised stock trades 24/7, but its real market is closed at night, on weekends and on
holidays. This module knows no venue: a price source says which hours one of its markets follows
(``data.calendar``), as a plain dict, and everything here works from that. A market whose source
gives none (crypto, commodities, FX, daily bars from a cash exchange) has no calendar, and then
nothing in this module changes any number.

The dict (``calendar(symbol)`` of a source, see ``data.py``)::

    {"id": "us-stocks", "name": "US market", "timezone": "America/New_York",
     "days": [0, 1, 2, 3, 4],              # weekdays with a cash session, 0 = Monday
     "cash": ["09:30", "16:00"],           # the cash session
     "priced": ["20:00", "20:00"],         # outside prices: from this time (the evening before when
                                           # it is later than the cash open, else on the day), to
                                           # this time on the day. Left out: the cash session only
     "holidays": {"2026-12-25": "Christmas"}, "early_close": {"2026-12-24": "13:00"},
     "from": "2025-01-01", "to": "2029-12-31"}   # the days the holiday list covers

One rule gives every edge: a trading day brings outside prices from ``priced[0]`` the evening
before (or that morning) until ``priced[1]`` on the day, or until its early close; a day with no cash session brings
none. So a weekend, a holiday, the evening before a holiday and the afternoon of an early close
all come out closed. Times are local and turned into UTC with the zone's own daylight saving.

Three things use it:

* ``open_share``: how much of a candle had outside prices, 0 to 1. ``inputs.py`` puts it on each
  candle as ``market_open`` for a strategy that asks, and ``indicators.atr_active`` reads it.
* ``open_stop``: the extra loss of a stop hit in the candle that holds the cash open, for the
  backtest and paper (docs/stock-hours.md has the measurement).
* ``now``: whether the real market is open at this moment, and when it next opens or closes.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import data, markets, state

DAY_MS = 86_400_000
#: The extra loss, in R (the planned loss of the trade), of a stop hit in the candle that holds the
#: cash open. Measured on 18 stock markets, 1889 cash opens, Jun to Dec 2026: in the 116 where the
#: opening hour went through a stop 1 R away, it closed a median 0.25 R beyond it (95% range of the
#: median 0.18 to 0.30; the middle half 0.10 to 0.52; one in ten 0.83 or more; mean 0.36).
OPEN_STOP_EXTRA_R = 0.25
OPEN_STOP_SPREAD = {"median_95": [0.18, 0.30], "middle_half": [0.10, 0.52], "one_in_ten": 0.83, "mean": 0.36,
                    "stops": 116, "opens": 1889}
MAX_OPEN_STOP_R = 5.0
US_FILE = Path(__file__).resolve().parent / "eventdata" / "us_market_hours.json"


@functools.lru_cache(maxsize=1)
def _us() -> Dict:
    return json.loads(US_FILE.read_text())


def us_stocks(priced: Tuple[str, str]) -> Dict:
    """The US stock market's hours and holidays, with a venue's own ``priced`` window."""
    return {**_us(), "priced": list(priced)}


# ------------------------------------------------------------------ local time to UTC

def _sunday(year: int, month: int, nth: int) -> _dt.datetime:
    first = _dt.datetime(year, month, 1, 2)
    return first + _dt.timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def _eastern_rule_ms(local: _dt.datetime) -> int:
    """US Eastern by the rule in force since 2007: daylight saving from the second Sunday in March to
    the first Sunday in November, at 02:00."""
    summer = _sunday(local.year, 3, 2) <= local < _sunday(local.year, 11, 1)
    return int((local + _dt.timedelta(hours=4 if summer else 5) - _dt.datetime(1970, 1, 1)).total_seconds() * 1000)


def _utc_ms(tz: str, local: _dt.datetime) -> int:
    """UTC ms of a naive local time. A computer without zone data (Windows, a slim image) still gets US
    Eastern right, by the written rule."""
    try:
        from zoneinfo import ZoneInfo
        return int(local.replace(tzinfo=ZoneInfo(tz)).timestamp() * 1000)
    except Exception:  # noqa: BLE001 - no zone data
        if tz != "America/New_York":
            raise
        return _eastern_rule_ms(local)


def _hm(day: _dt.date, hm: str) -> _dt.datetime:
    h, m = (int(x) for x in str(hm).split(":")[:2])
    return _dt.datetime(day.year, day.month, day.day) + _dt.timedelta(hours=h, minutes=m)


class Calendar:
    """One set of market hours, ready to ask. Built by ``for_market``."""

    def __init__(self, d: Dict):
        self.id, self.name, self.tz = str(d["id"]), str(d.get("name") or d["id"]), str(d["timezone"])
        self.week = {int(x) for x in d.get("days", (0, 1, 2, 3, 4))}
        self.cash = tuple(d["cash"])
        self.priced = tuple(d["priced"]) if d.get("priced") else None
        self.holidays = {str(k): str(v) for k, v in (d.get("holidays") or {}).items()}
        self.early = {str(k): str(v) for k, v in (d.get("early_close") or {}).items()}
        self.first, self.last = str(d.get("from") or ""), str(d.get("to") or "9999")
        self._days: Dict[_dt.date, Optional[Tuple[int, int, int, int]]] = {}
        self.day(_dt.date(2026, 1, 5))   # a wrong time or zone fails here, where it can be said

    def day(self, date: _dt.date) -> Optional[Tuple[int, int, int, int]]:
        """``(outside prices from, cash open, cash close, outside prices to)`` in UTC ms for a day
        with a cash session, else None."""
        if date not in self._days:
            key = date.isoformat()
            if date.weekday() not in self.week or key in self.holidays:
                self._days[date] = None
            else:
                early = self.early.get(key)
                ms = lambda d, hm: _utc_ms(self.tz, _hm(d, hm))   # noqa: E731
                a, b = ms(date, self.cash[0]), ms(date, early or self.cash[1])
                eve = self.priced and _hm(date, self.priced[0]) > _hm(date, self.cash[0])
                lo = ms(date - _dt.timedelta(days=1 if eve else 0), self.priced[0]) if self.priced else a
                hi = b if early or not self.priced else ms(date, self.priced[1])
                self._days[date] = (lo, a, b, hi)
        return self._days[date]

    def between(self, a_ms: int, b_ms: int) -> List[Tuple[int, int, int, int]]:
        """The trading days that touch ``[a_ms, b_ms)``."""
        d = _dt.date(1970, 1, 1) + _dt.timedelta(days=a_ms // DAY_MS - 1)
        end = _dt.date(1970, 1, 1) + _dt.timedelta(days=b_ms // DAY_MS + 2)
        out = []
        while d <= end:
            got = self.day(d)
            if got and got[0] < b_ms and got[3] > a_ms:
                out.append(got)
            d += _dt.timedelta(days=1)
        return out

    def open_share(self, a_ms: int, b_ms: int) -> float:
        """The part of ``[a_ms, b_ms)`` with outside prices, 0 to 1."""
        got = sum(min(b_ms, hi) - max(a_ms, lo) for lo, _, _, hi in self.between(a_ms, b_ms))
        return max(0.0, min(1.0, got / (b_ms - a_ms))) if b_ms > a_ms else 1.0

    def open_inside(self, a_ms: int, b_ms: int) -> bool:
        """Does a cash open fall inside ``(a_ms, b_ms)``? One exactly at the start does not count:
        that candle's own open price already shows the jump."""
        return any(a_ms < o < b_ms for _, o, _, _ in self.between(a_ms, b_ms))


@functools.lru_cache(maxsize=64)
def _build(text: str) -> Calendar:
    return Calendar(json.loads(text))


def for_market(*sources_then_symbol: Optional[str]) -> Optional[Calendar]:
    """The hours ``symbol`` (the last argument) follows on the first of the named sources that knows
    them, or None. Never raises: hours that cannot be read are no hours."""
    *sources, symbol = sources_then_symbol
    for src in sources:
        if not src or not symbol:
            continue
        try:
            d = data.calendar(src, symbol)
            if d:
                return _build(json.dumps(d, sort_keys=True))
        except Exception:  # noqa: BLE001 - a source of the user's own may answer anything
            continue
    return None


# ------------------------------------------------------------------ on each candle

def market_open(source: str, symbol: str, candles: List[dict], bar_ms: int) -> Tuple[List[float], Optional[Calendar]]:
    """How much of each candle had outside prices. 1.0 everywhere for a market with no calendar."""
    cal = for_market(source, symbol)
    if cal is None:
        return [1.0] * len(candles), None
    return [round(cal.open_share(c["ts"], c["ts"] + bar_ms), 4) for c in candles], cal


# ------------------------------------------------------------------ a stop hit at the cash open

def open_stop_r(v: Any) -> float:
    """The setting ``execution.open_stop_extra_r`` as a number: 0, off and no mean off, on means the
    measured number. Anything else that is not a number from 0 to 5 is refused."""
    if v is True or (isinstance(v, str) and v.strip().lower() in ("on", "yes")):
        return OPEN_STOP_EXTRA_R
    if v is None or v is False or (isinstance(v, str) and v.strip().lower() in ("off", "no")):
        return 0.0
    try:
        n = float(v)
    except (TypeError, ValueError):
        n = math.nan
    if not 0 <= n <= MAX_OPEN_STOP_R:
        raise ValueError(f"the open stop cost must be off or a number from 0 to {MAX_OPEN_STOP_R:g} (in R), got {v!r}")
    return n


def open_stop(cfg: Dict, source: Optional[str], symbol: Optional[str], timeframe: str,
              typed: Any = None) -> Optional[Dict]:
    """What ``backtest.run`` takes as ``open_stop``, or None when it does not apply: a market with no
    calendar, or candles of a day or more (one candle then holds the whole session, so a stop in it
    was seldom hit at the open). ``typed`` is this run's own number and wins over the setting."""
    bar = data.timeframe_ms(timeframe)
    if bar >= DAY_MS:
        return None
    cal = for_market(source, symbol)
    if cal is None:
        return None
    r = open_stop_r((cfg.get("execution") or {}).get("open_stop_extra_r") if typed is None else typed)
    return {"extra_r": r, "market": cal.name,
            "from": "set for this run" if typed is not None else "execution.open_stop_extra_r",
            "covers": functools.lru_cache(maxsize=None)(lambda ts: cal.open_inside(ts, ts + bar))}


def mark_older_runs(runs: List[Dict]) -> None:
    """``open_stop_missing`` on each saved run in a market that has this cost but was made before it was
    charged, so a page never shows it beside a newer run as if both paid the same."""
    seen: Dict[Tuple, bool] = {}
    for r in runs:
        c, syms = r.get("costs"), r.get("symbols") or []
        if not isinstance(c, dict) or "open_stop" in c or not syms:
            continue
        key = (r.get("data_source"), syms[0], r.get("timeframe"))
        if key not in seen:
            try:
                seen[key] = open_stop({}, *key) is not None
            except (ValueError, KeyError, IndexError, TypeError):   # a run with no usable timeframe
                seen[key] = False
        if seen[key]:
            r["open_stop_missing"] = True


def paper_mark(strategy, symbol: str) -> Dict:
    """What a paper row starting now keeps, so its open stop cost never changes mid-run: the setting as
    it stands. Nothing on a row for crypto, a commodity, FX or an index."""
    if markets.asset_class(symbol) not in ("us_equity", "etf", "unknown"):
        return {}
    return {"open_stop_extra_r": open_stop_r((state.load_config().get("execution") or {}).get("open_stop_extra_r"))}


def for_paper(row: Optional[Dict], cfg: Dict, source: Optional[str], symbol: str, timeframe: str
              ) -> Tuple[Optional[Dict], Optional[Dict]]:
    """``(open_stop, absent)`` for one paper track: the cost as recorded when its row started, or, for a
    row older than that record, None and the block that says so. No row at all: the setting now."""
    if row is None:   # worked out afresh from a moment (newsgate.held_back): the setting now
        return open_stop_shown(cfg, source, symbol, timeframe), None
    if "open_stop_extra_r" in row:
        rule = open_stop(cfg, source, symbol, timeframe, typed=row["open_stop_extra_r"])
        if rule:
            rule["from"] = "the setting when this paper run started"
        return rule, None
    if open_stop({}, source, symbol, timeframe) is None:
        return None, None
    return None, open_stop_absent(for_market(source, symbol))


def open_stop_shown(cfg: Dict, source: Optional[str], symbol: Optional[str], timeframe: str) -> Optional[Dict]:
    """``open_stop`` for the views that run beside live trading (the strategy card, live vs backtest,
    What if). They must never stop on a setting nobody can read, so such a setting is charged at the
    measured number. It never raises."""
    try:
        return open_stop(cfg, source, symbol, timeframe)
    except ValueError:
        pass
    try:
        rule = open_stop(cfg, source, symbol, timeframe, typed=OPEN_STOP_EXTRA_R)
    except ValueError:   # no usable timeframe
        return None
    return {**rule, "from": "the measured number, because the setting cannot be read"} if rule else None


#: Said beside a number worked out from a saved run that was made before the cost existed.
OLDER_RUN = ("The backtest it uses was made before a stop at the US open was charged its extra loss, so it "
             "flatters a little; backtest again to include it.")


def older_run_note(runs: List[Optional[Dict]]) -> Optional[str]:
    """``OLDER_RUN`` when one of these saved runs should have that cost and does not, else None."""
    rows = [{k: r.get(k) for k in ("costs", "symbols", "data_source", "timeframe")} for r in runs if r]
    mark_older_runs(rows)
    return OLDER_RUN if any(r.get("open_stop_missing") for r in rows) else None


def open_stop_worse(rule: Optional[Dict], side: str, stop: float, r_dist: float, bar: dict) -> float:
    """How far past ``stop`` a stop hit inside ``bar`` fills, in price. Never past the worst price the
    candle itself shows: what the candles make visible wins over the flat number."""
    if not rule or not rule["extra_r"] or not rule["covers"](bar["ts"]):
        return 0.0
    room = (stop - bar["low"]) if side == "long" else (bar["high"] - stop)
    return max(0.0, min(rule["extra_r"] * r_dist, room))


def open_stop_record(rule: Dict, stops: int, usd: float) -> Dict:
    """The block a result keeps under ``costs.open_stop``."""
    out = {"extra_r": rule["extra_r"], "market": rule["market"], "from": rule["from"], "stops": stops,
           "usd": round(usd, 2)}
    if not rule["extra_r"]:
        out["says"] = (f"Stops at the {rule['market']} open: charged as if they filled at the stop, because "
                       f"the setting is off. Real ones fill worse.")
    else:
        out["says"] = (f"Stops at the {rule['market']} open: a stop hit in the candle that holds the open is "
                       f"charged up to {rule['extra_r']:g} R more than planned, never past that candle's worst "
                       f"price. {stops} stop{'' if stops == 1 else 's'} paid ${usd:,.2f}.")
    return out


def open_stop_absent(cal: Calendar) -> Dict:
    """For a record that started before this cost existed: it is said, and never charged mid-run."""
    return {"extra_r": None, "market": cal.name, "from": "not charged",
            "says": f"Stops at the {cal.name} open: no extra loss is charged on this paper record. It started "
                    f"before that cost existed, and is kept that way so its numbers never change mid-run."}


# ------------------------------------------------------------------ now

def now(cal: Optional[Calendar], now_ms: Optional[int] = None) -> Optional[Dict]:
    """Is the real market open at ``now_ms``, and when does it next change? None with no calendar, or
    past the days its holiday list covers (then a date could be a holiday nobody listed).

    ``{"market", "open", "opens_at", "closes_at", "early_close", "holiday"}``: times in UTC ms.
    ``holiday`` names the holiday the market is closed for before it next opens."""
    if cal is None:
        return None
    t = int(time.time() * 1000) if now_ms is None else int(now_ms)
    start = _dt.date(1970, 1, 1) + _dt.timedelta(days=t // DAY_MS - 1)
    holiday = None
    for i in range(16):
        d = start + _dt.timedelta(days=i)
        key = d.isoformat()
        got = cal.day(d)
        if got is None:
            if key in cal.holidays and _utc_ms(cal.tz, _hm(d, "24:00")) > t:
                holiday = holiday or cal.holidays[key]
            continue
        if got[2] <= t:
            continue
        if not cal.first <= key <= cal.last:
            return None
        is_open = got[1] <= t
        return {"market": cal.name, "open": is_open, "opens_at": None if is_open else got[1],
                "closes_at": got[2], "early_close": key in cal.early,
                "holiday": None if is_open else holiday}
    return None


def says(row: Optional[Dict]) -> Optional[str]:
    """One line in this computer's own time zone, for the command output an agent reads."""
    if not row:
        return None

    def clock(ms: int) -> str:
        t = _dt.datetime.fromtimestamp(ms / 1000).astimezone()
        return f"{t.strftime('%a')} {t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"
    if row["open"]:
        return f"{row['market']} open now, closes {'early ' if row['early_close'] else ''}{clock(row['closes_at'])}"
    if row["holiday"]:
        return f"{row['market']} closed for {row['holiday']}, opens {clock(row['opens_at'])}"
    return f"{row['market']} opens {clock(row['opens_at'])}"


def for_position(sources: List[Optional[str]], symbol: str, now_ms: Optional[int] = None) -> Optional[Dict]:
    """``now`` for one open trade, with its line and the times an agent on another computer can use."""
    row = now(for_market(*sources, symbol), now_ms)
    if not row:
        return None
    iso = lambda ms: None if ms is None else _dt.datetime.fromtimestamp(   # noqa: E731
        ms / 1000, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    return {**row, "opens_utc": iso(row["opens_at"]), "closes_utc": iso(row["closes_at"]), "says": says(row)}
