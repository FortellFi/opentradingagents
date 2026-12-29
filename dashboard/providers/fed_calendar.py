"""The Federal Reserve's FOMC meeting calendar (one of the event calendar's two official feeds).

The Board publishes its meeting dates at::

    https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm

The page lists each year's scheduled meetings (2021 to the year after next). A meeting is two
days; the policy statement comes out on the last day. Since 13 March 2013 the Board's own press
release says: "Committee policy statements for all regularly scheduled meetings will now be
released at 2 p.m. Eastern Time." That is the time every meeting here carries.

What is read, and nothing more: for each meeting row, the month, the day range and, for a
meeting that has happened, the date in the link to its statement (``monetaryYYYYMMDDa.htm``),
which is when the statement really came out. A row that is a notation vote, a conference call or
an unscheduled meeting is left out: it was not on the calendar in advance, so no rule could have
waited for it. The closing note ("A two-day meeting is scheduled for January 25-26, 2028") gives
the first meeting of the year after the table, marked tentative, as the page says.

The page is fetched text from a server: only month names and digits are taken from it, through
fixed patterns, the size is capped, and nothing in it is ever followed or acted on.

Terms (federalreserve.gov/disclaimer.htm): "Unless otherwise indicated, information on Board's
website is in the public domain and may be copied and distributed without permission." The Board
asks to be cited as the source, which every event here does.
"""
import datetime as _dt
import re
from typing import Dict, List, Optional

from .. import reqbudget
from . import polite

SOURCE = "us-events-fed"
HOST = "www.federalreserve.gov"
URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
STATEMENT_URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary{d}a.htm"
TIME_NOTE_URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20130313a.htm"
#: No name, project or contact: the Board asks for none.
USER_AGENT = "event-calendar-reader/1.0"
MAX_BYTES = 2_000_000
LOCAL_TIME = "14:00"

_bucket = reqbudget.TokenBucket(0.5, 1.0)   # one request every 2 seconds at most

_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}
_ABBR = {k[:3]: v for k, v in _MONTHS.items()}
_ROW_RE = re.compile(r'class="[^"]*\brow fomc-meeting\b[^"]*"')
_YEAR_RE = re.compile(r"(\d{4}) FOMC Meetings")
_MONTH_RE = re.compile(r'fomc-meeting__month[^>]*>\s*(?:<strong>)?\s*([A-Za-z/]{3,20})')
_DATE_RE = re.compile(r'fomc-meeting__date[^>]*>\s*([^<]{1,40})<')
_STATEMENT_RE = re.compile(r"monetary(\d{8})a\.htm")
_NOTE_RE = re.compile(r"two-day meeting is scheduled for ([A-Za-z]+) (\d{1,2})-(\d{1,2}), (\d{4})")
_SKIP_WORDS = ("notation", "unscheduled", "conference call", "call")


def _month(word: str) -> Optional[int]:
    w = word.strip().lower()
    return _MONTHS.get(w) or _ABBR.get(w[:3])


def _meeting_end(year: int, month_text: str, date_text: str) -> Optional[_dt.date]:
    """The last day of one meeting row, from its month cell ("March", "Jan/Feb") and its day cell
    ("16-17*", "31-1"). None when the row cannot be read as a two-day (or one-day) meeting."""
    days = re.findall(r"\d{1,2}", date_text)
    if not days or len(days) > 2:
        return None
    months = [m for m in (month_text or "").split("/") if m.strip()]
    if not months:
        return None
    end_month = _month(months[-1])
    if end_month is None:
        return None
    try:
        return _dt.date(year, end_month, int(days[-1]))
    except ValueError:
        return None


def parse(html: str) -> Dict:
    """The meetings on one copy of the calendar page::

        {"meetings": [{"date": "2026-12-09", "statement": "2026-12-09" | None,
                       "status": "released" | "scheduled" | "tentative"}],
         "years": [2021, ...], "skipped": [plain reason, ...], "unreadable": int}

    ``unreadable`` counts meeting rows whose dates could not be read (a notation vote is skipped,
    not unreadable); a refresh refuses the feed when it is above 0.

    A past meeting's date is its statement's date (what really happened); a future one is the
    last day of the meeting as listed. Raises ValueError when no meeting can be read at all."""
    text = str(html or "")[:MAX_BYTES]
    out: List[Dict] = []
    skipped: List[str] = []
    unreadable = 0
    years: List[int] = []
    marks = [(m.start(), int(m.group(1))) for m in _YEAR_RE.finditer(text)]
    for k, (start, year) in enumerate(marks):
        if year in years:
            continue
        end = marks[k + 1][0] if k + 1 < len(marks) else len(text)
        block = text[start:end]
        rows = _ROW_RE.split(block)[1:]
        if not rows:
            continue
        years.append(year)
        for row in rows:
            mm, dd = _MONTH_RE.search(row), _DATE_RE.search(row)
            if not (mm and dd):
                unreadable += 1
                continue
            date_text = dd.group(1)
            if any(w in date_text.lower() for w in _SKIP_WORDS):
                skipped.append(f"{mm.group(1)} {year}: {date_text.strip()[:30]}, not a scheduled meeting")
                continue
            end_day = _meeting_end(year, mm.group(1), date_text)
            if end_day is None:
                skipped.append(f"{mm.group(1)} {year}: the dates could not be read")
                unreadable += 1
                continue
            links = sorted(set(_STATEMENT_RE.findall(row)))
            stmt = None
            for d in links:
                try:
                    sd = _dt.date(int(d[:4]), int(d[4:6]), int(d[6:]))
                except ValueError:
                    continue
                if abs((sd - end_day).days) <= 3:
                    stmt = sd
            day = stmt or end_day
            out.append({"date": day.isoformat(), "statement": stmt.isoformat() if stmt else None,
                        "status": "released" if stmt else "scheduled"})
    if not out:
        raise ValueError("no FOMC meeting could be read from the calendar page")
    note = _NOTE_RE.search(text)
    if note:
        mon = _month(note.group(1))
        try:
            d = _dt.date(int(note.group(4)), mon, int(note.group(3)))
            if all(m["date"] != d.isoformat() for m in out):
                out.append({"date": d.isoformat(), "statement": None, "status": "tentative"})
        except (TypeError, ValueError):
            pass
    uniq = {m["date"]: m for m in out}
    return {"meetings": [uniq[k] for k in sorted(uniq)], "years": sorted(years), "skipped": skipped,
            "unreadable": unreadable}


def fetch() -> Dict:
    """One polite read of the calendar page, parsed. Only from a command the person or their
    agent ran, with the source switched on (``events.refresh``); never from trading."""
    body = polite.get(URL, source=SOURCE, allow_hosts={HOST},
                      headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
                      bucket=_bucket, timeout=20.0, max_bytes=MAX_BYTES)
    return parse(body.decode("utf-8", errors="replace"))


def test() -> Dict:
    got = fetch()
    return {"meetings": len(got["meetings"]), "years": got["years"]}
