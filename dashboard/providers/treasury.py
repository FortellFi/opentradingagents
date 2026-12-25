"""US Treasury daily par yield curve rates (the "Economy" data source).

Free, no key. The data is the Treasury's own daily yield curve, one row per business day, back
to 1990. It is read from the Treasury's public XML feed, one calendar year per request::

    https://home.treasury.gov/.../xml?data=daily_treasury_yield_curve&field_tdr_date_value=YYYY

Two things make this source careful to use:

**Timing.** The Treasury does not document *when* each day's rates are published, only that they
are published on the business day they are for. So a day's rate must not be treated as known on
that day, or a backtest would read a number that did not exist yet when its candle closed. The
rule here is: a rate dated ``D`` becomes usable only at :data:`KNOWN_AT_UTC_HOUR` on the next US
business day after ``D``. ``06:00`` UTC is after midnight in New York on every day of the year
(midnight New York is 05:00 UTC in winter, 04:00 UTC in summer), so this is "the next US business
day, local midnight, with a safe margin" without depending on a time-zone database. Weekends and
US federal holidays are skipped when finding the next business day.

**Safe parsing.** The feed is XML from a server; it is parsed with no document type and no
external entities (a ``<!DOCTYPE`` or ``<!ENTITY`` is rejected outright), and a missing tenor or a
holiday with no row is simply absent rather than an error.

Past years rarely change, so once a year that is fully in the past is stored it is read from disk
and not fetched again. The current year is refetched when the stored copy is older than
:data:`FRESH_SECONDS`.
"""
import datetime as _dt
import json
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

from .. import reqbudget, state
from . import polite

SOURCE = "us-treasury"          # back-off key and settings id
HOST = "home.treasury.gov"
_BASE = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/"
         "xml?data=daily_treasury_yield_curve&field_tdr_date_value=")
USER_AGENT = "opentradingagents/0.2 (data source; https://github.com/FortellFi/opentradingagents)"

#: The canonical tenor names this source offers, mapped to the feed's own field names.
TENORS: Dict[str, str] = {
    "1m": "BC_1MONTH", "2m": "BC_2MONTH", "3m": "BC_3MONTH", "4m": "BC_4MONTH",
    "6m": "BC_6MONTH", "1y": "BC_1YEAR", "2y": "BC_2YEAR", "3y": "BC_3YEAR",
    "5y": "BC_5YEAR", "7y": "BC_7YEAR", "10y": "BC_10YEAR", "20y": "BC_20YEAR",
    "30y": "BC_30YEAR",
}
#: The three the reader exposes by name, plus the 10y-2y gap, are the ones strategies ask for.
HEADLINE = ("3m", "2y", "10y")
_NS = "{http://schemas.microsoft.com/ado/2007/08/dataservices}"              # field values (d:)
_NS_M = "{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}"   # <m:properties>
_DATE_FIELD = _NS + "NEW_DATE"

#: The publication hour (UTC) of the next business day from which a day's rate counts as known.
KNOWN_AT_UTC_HOUR = 6
EARLIEST_YEAR = 1990
FRESH_SECONDS = 6 * 3600        # the current year is refetched at most this often
MAX_BYTES = 8_000_000           # a year of the feed is ~300 KB; this is a generous cap

RATE_PER_SEC = 1.0              # well under the source's own limit
RATE_BURST = 2.0                # at most 2 requests a second, one at a time in practice
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)


# ------------------------------------------------------------------ safe XML

def _rows_from_xml(body: bytes) -> List[Dict]:
    """Parse the feed into ``[{date, tenors{...}}]``. Rejects any document type or entity
    declaration; a malformed body or a row with no date is skipped, not raised."""
    # Reject any document type or entity declaration anywhere in the body before parsing. That is
    # what an XXE or a billion-laughs payload needs, and the standard library parser neither
    # fetches external entities nor expands custom ones, so with no DOCTYPE there is nothing to
    # exploit. Failing closed on a stray match is safe: this feed never carries a DOCTYPE.
    lowered = body.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise polite.SourceError("the Treasury feed carried a document type declaration; refused")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise polite.SourceError(f"the Treasury feed was not valid XML: {e}") from None
    out: List[Dict] = []
    for props in root.iter(_NS_M + "properties"):
        date_el = props.find(_DATE_FIELD)
        if date_el is None or not (date_el.text or "").strip():
            continue
        day = (date_el.text or "").strip()[:10]
        if len(day) != 10 or day[4] != "-" or day[7] != "-":
            continue
        tenors: Dict[str, float] = {}
        for name, field in TENORS.items():
            el = props.find(_NS + field)
            if el is not None and (el.text or "").strip():
                try:
                    tenors[name] = float(el.text)
                except ValueError:
                    pass
        if tenors:
            out.append({"date": day, "tenors": tenors})
    out.sort(key=lambda r: r["date"])
    return out


# ------------------------------------------------------------------ fetch + cache

def _cache_file(year: int) -> str:
    return f"treasury-{int(year)}.json"


def _current_year() -> int:
    return _dt.datetime.now(_dt.timezone.utc).year


def fetch_year(year: int, force: bool = False) -> List[Dict]:
    """The daily rows for one calendar year, from disk when possible.

    A year fully in the past is stored once and never refetched; the current year is refetched
    when the stored copy is older than :data:`FRESH_SECONDS` (or ``force``)."""
    year = int(year)
    if year < EARLIEST_YEAR or year > _current_year():
        raise polite.SourceError(f"the Treasury series runs from {EARLIEST_YEAR} to this year")
    cached = state.read_json(_cache_file(year), None)
    is_past = year < _current_year()
    if cached and not force:
        if is_past:
            return cached["rows"]
        import time
        if time.time() - cached.get("fetched_at", 0) < FRESH_SECONDS:
            return cached["rows"]
    body = polite.get(_BASE + str(year), source=SOURCE, allow_hosts=[HOST],
                      headers={"User-Agent": USER_AGENT, "Accept": "application/xml"},
                      bucket=_bucket, max_bytes=MAX_BYTES)
    rows = _rows_from_xml(body)
    import time
    state.write_json(_cache_file(year), {"rows": rows, "fetched_at": int(time.time()), "year": year})
    return rows


def _stored_rows(years: List[int]) -> List[Dict]:
    """Rows already on disk for these years (no network), oldest first."""
    out: List[Dict] = []
    for y in years:
        cached = state.read_json(_cache_file(y), None)
        if cached:
            out.extend(cached["rows"])
    out.sort(key=lambda r: r["date"])
    return out


# ------------------------------------------------------------------ timing

def _is_business_day(d: _dt.date) -> bool:
    return d.weekday() < 5 and d not in _us_holidays(d.year)


def next_business_day(d: _dt.date) -> _dt.date:
    """The first US business day strictly after ``d`` (skips weekends and federal holidays)."""
    nxt = d + _dt.timedelta(days=1)
    while not _is_business_day(nxt):
        nxt += _dt.timedelta(days=1)
    return nxt


def known_from_epoch(date_str: str) -> int:
    """Epoch seconds from which a rate dated ``date_str`` (YYYY-MM-DD) may be used."""
    d = _dt.date.fromisoformat(date_str)
    nb = next_business_day(d)
    return int(_dt.datetime(nb.year, nb.month, nb.day, KNOWN_AT_UTC_HOUR,
                            tzinfo=_dt.timezone.utc).timestamp())


# ------------------------------------------------------------------ reading values at a time

def latest_known(as_of_epoch: float, tenor: str, rows: Optional[List[Dict]] = None
                 ) -> Optional[Tuple[str, float, int]]:
    """The most recent ``(date, value, age_seconds)`` for ``tenor`` that was known at
    ``as_of_epoch``, or None. ``age_seconds`` is measured from when the value became known.

    Reads only rows already on disk when ``rows`` is not given, so it never fetches during a
    backtest: load the years you need with :func:`fetch_year` first."""
    if tenor not in TENORS:
        raise ValueError(f"unknown tenor {tenor!r}; have {', '.join(TENORS)}")
    if rows is None:
        this = _dt.datetime.fromtimestamp(as_of_epoch, _dt.timezone.utc).year
        rows = _stored_rows(list(range(this - 1, this + 1)))
    best: Optional[Tuple[str, float, int]] = None
    for r in rows:
        v = r["tenors"].get(tenor)
        if v is None:
            continue
        known = known_from_epoch(r["date"])
        if known <= as_of_epoch:
            best = (r["date"], v, int(as_of_epoch - known))
        else:
            break   # rows are sorted; nothing later is known yet
    return best


def series_for(close_epochs: List[float], tenor: str = "10y", rows: Optional[List[Dict]] = None
               ) -> List[Optional[Dict]]:
    """For each candle close time (epoch seconds), the latest value of ``tenor`` known then, and
    the 10y-2y gap, each with its age. Built with the same timing rule as :func:`latest_known`,
    so it is safe to plug into an ``inputs:`` reader without ever seeing a rate early."""
    if rows is None:
        years = sorted({_dt.datetime.fromtimestamp(t, _dt.timezone.utc).year for t in close_epochs} |
                       {_dt.datetime.fromtimestamp(t, _dt.timezone.utc).year - 1 for t in close_epochs})
        rows = _stored_rows(years)
    out: List[Optional[Dict]] = []
    for t in close_epochs:
        one = latest_known(t, tenor, rows)
        ten = latest_known(t, "10y", rows)
        two = latest_known(t, "2y", rows)
        if one is None:
            out.append(None)
            continue
        gap = (round(ten[1] - two[1], 4) if ten and two else None)
        out.append({"date": one[0], "value": one[1], "age_seconds": one[2],
                    "ten_minus_two": gap})
    return out


# ------------------------------------------------------------------ one small test request

def test() -> Dict:
    """Fetch the current year and report how fresh it is. One small request."""
    rows = fetch_year(_current_year(), force=True)
    last = rows[-1] if rows else None
    return {"ok": True, "year": _current_year(), "days": len(rows),
            "latest_date": last["date"] if last else None,
            "latest_10y": (last or {}).get("tenors", {}).get("10y")}


# ------------------------------------------------------------------ US federal holidays

_HOLIDAY_CACHE: Dict[int, set] = {}


def _observed(d: _dt.date) -> _dt.date:
    """A federal holiday on a weekend is observed on the nearer weekday."""
    if d.weekday() == 5:        # Saturday -> Friday
        return d - _dt.timedelta(days=1)
    if d.weekday() == 6:        # Sunday -> Monday
        return d + _dt.timedelta(days=1)
    return d


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> _dt.date:
    """The ``n``-th ``weekday`` (0=Mon) of a month; ``n=-1`` means the last one."""
    if n > 0:
        d = _dt.date(year, month, 1)
        d += _dt.timedelta(days=(weekday - d.weekday()) % 7)
        return d + _dt.timedelta(weeks=n - 1)
    nxt = _dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - _dt.timedelta(days=1)
    d -= _dt.timedelta(days=(d.weekday() - weekday) % 7)
    return d


def _us_holidays(year: int) -> set:
    """US federal holidays for one year, each as the date markets observe it. Juneteenth is a
    federal holiday from 2021; the markets are closed on the observed weekday for each."""
    if year in _HOLIDAY_CACHE:
        return _HOLIDAY_CACHE[year]
    days = {
        _observed(_dt.date(year, 1, 1)),                  # New Year's Day
        _nth_weekday(year, 1, 0, 3),                      # MLK Jr Day (3rd Mon Jan)
        _nth_weekday(year, 2, 0, 3),                      # Washington's Birthday (3rd Mon Feb)
        _nth_weekday(year, 5, 0, -1),                     # Memorial Day (last Mon May)
        _observed(_dt.date(year, 7, 4)),                  # Independence Day
        _nth_weekday(year, 9, 0, 1),                      # Labor Day (1st Mon Sep)
        _nth_weekday(year, 10, 0, 2),                     # Columbus Day (2nd Mon Oct)
        _observed(_dt.date(year, 11, 11)),                # Veterans Day
        _nth_weekday(year, 11, 3, 4),                     # Thanksgiving (4th Thu Nov)
        _observed(_dt.date(year, 12, 25)),                # Christmas Day
    }
    if year >= 2021:
        days.add(_observed(_dt.date(year, 6, 19)))        # Juneteenth
    _HOLIDAY_CACHE[year] = days
    return days
