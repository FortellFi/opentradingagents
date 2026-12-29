"""The US Bureau of Labor Statistics release calendar (the event calendar's CPI and jobs feed).

BLS publishes its schedule of news releases as an iCal feed::

    https://www.bls.gov/schedule/news_release/bls.ics

Two releases are read from it: the Consumer Price Index and the Employment Situation (the jobs
report). Both come out at 08:30 US Eastern on their day.

**BLS asks for a contact.** Its "privacy and security" page (bls.gov/bls/pss.htm) says: "BLS also
reserves the right to block robots that do not contain information that can be used to contact the
owner." A read without one was refused ("Access Denied") when this was built. So this feed needs
the person's own contact, entered on the Data page, sent only to BLS in the ``User-Agent``. Without
it nothing is requested, and the shipped dates are used as they are.

Fetched text is untrusted: only the event's start (a date and a time) and whether its summary names
one of the two releases are taken from it, through fixed patterns, with the size capped. Nothing in
it is followed or acted on, and no summary text is stored.

Terms (bls.gov/bls/linksite.htm): "everything that we publish, both in hard copy and
electronically, is in the public domain", "You are free to use our public domain material without
specific permission", and "we do ask that you cite the Bureau of Labor Statistics as the source".
"""
import datetime as _dt
import re
from typing import Dict, List, Optional

from .. import reqbudget
from . import polite

SOURCE = "us-events-bls"
HOST = "www.bls.gov"
URL = "https://www.bls.gov/schedule/news_release/bls.ics"
MAX_BYTES = 3_000_000
#: The release names a summary must contain, mapped to the calendar's own kind ids.
RELEASES = {"consumer price index": "us-cpi", "employment situation": "us-jobs"}
_START_RE = re.compile(r"^DTSTART(;[^:]*)?:(\d{8})(?:T(\d{4})(\d{2})?(Z)?)?$")

_bucket = reqbudget.TokenBucket(0.5, 1.0)   # one request every 2 seconds at most


def _unfold(text: str) -> List[str]:
    """iCal lines with their continuations joined (a line that starts with a space or a tab
    continues the one before it)."""
    out: List[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        else:
            out.append(raw)
    return out


def _kind_of(summary: str) -> Optional[str]:
    s = " ".join(str(summary or "").lower().split())
    for words, kind in RELEASES.items():
        # the release itself ("Employment Situation for November 2026"), never another one that
        # merely contains the words ("State Employment and Unemployment")
        if s.startswith(words):
            return kind
    return None


def parse(text: str) -> Dict:
    """The CPI and jobs release times in one copy of the feed::

        {"events": [{"kind": "us-cpi", "date": "2027-01-13", "local_time": "08:30",
                     "tz": "eastern" | "utc"}], "unreadable": {"us-cpi": int, "us-jobs": int}}

    A start with a time zone named Eastern (or New York) is US Eastern; one that ends in ``Z`` is
    UTC; a start with no time, or in another zone, is skipped (counted), never guessed."""
    lines = _unfold(str(text or "")[:MAX_BYTES])
    events: List[Dict] = []
    unreadable = {k: 0 for k in RELEASES.values()}
    cur: Optional[Dict] = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT":
            if cur is not None:
                kind = _kind_of(cur.get("summary", ""))
                st = cur.get("start")
                if kind and st:
                    events.append({"kind": kind, **st})
                elif kind:
                    unreadable[kind] += 1   # one of the two releases, with a start that cannot be read
            cur = None
        elif cur is not None:
            if line.startswith("SUMMARY"):
                cur["summary"] = line.split(":", 1)[-1][:200]
            elif line.startswith("DTSTART"):
                m = _START_RE.match(line.strip())
                if not m or not m.group(3):
                    continue
                params, day, hm, _, z = m.group(1) or "", m.group(2), m.group(3), m.group(4), m.group(5)
                if z:
                    tz = "utc"
                elif "eastern" in params.lower() or "new_york" in params.lower():
                    tz = "eastern"
                else:
                    continue
                try:
                    d = _dt.date(int(day[:4]), int(day[4:6]), int(day[6:]))
                except ValueError:
                    continue
                cur["start"] = {"date": d.isoformat(), "local_time": f"{hm[:2]}:{hm[2:]}", "tz": tz}
    return {"events": events, "unreadable": unreadable}


def fetch(contact: str) -> Dict:
    """One polite read of the feed, with the person's own contact (BLS asks for one). Only from a
    command the person or their agent ran, with the source on (``events.refresh``)."""
    if not contact:
        raise polite.SourceError("BLS asks automated readers for a contact: enter yours on the Data page first")
    body = polite.get(URL, source=SOURCE, allow_hosts={HOST},
                      headers={"User-Agent": f"event-calendar-reader/1.0 ({contact})",
                               "Accept": "text/calendar"},
                      bucket=_bucket, timeout=20.0, max_bytes=MAX_BYTES)
    return parse(body.decode("utf-8", errors="replace"))


def test(contact: str) -> Dict:
    got = fetch(contact)
    kinds: Dict[str, int] = {}
    for e in got["events"]:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    return {"releases": kinds, "unreadable": got["unreadable"]}
