"""News mood from the GDELT DOC 2.0 API (the "News mood" data source).

Free, no key. GDELT reads news coverage worldwide and scores the tone of each article. For a
search phrase, its DOC API returns two daily series: the average tone of the matching articles
(``mode=timelinetone``) and how many articles matched (``mode=timelinevolraw``). This source turns
them into two strategy inputs:

* ``news_tone``: the article-weighted average tone over the trailing 7 complete days;
* ``news_tone_z``: how far that number sits from its own trailing 180 days, in standard deviations.

THE SEARCH PHRASE IS EXPLICIT. A ticker such as ``AI`` or ``ON`` is also an ordinary word, so a
ticker is never searched on its own: the strategy (``news_phrase:`` in strategy.md) or the command
(``mood SYMBOL --phrase "..."``) says the exact words, and every answer shows the query sent.

A DAY WITH NO ARTICLES IS UNKNOWN, NEVER NEUTRAL. GDELT answers a day without matching articles
with a tone of 0. The article count is read too, and a day with no articles is left out of the
average; a week with none at all gives no value.

THE TIMING RULE. A day (UTC) counts only once it is over plus :data:`MARGIN_MS` (6 hours, for
articles GDELT indexes late): the day D is known from D+1 06:00 UTC. A day read before then is not
kept, so a half day is never stored as a whole one. Once a complete day is stored it is not changed
by a later read (the first complete read wins), so what live saw is what a later backtest sees.

Manners. GDELT asks for at most one request every 5 seconds and answers 429 when that is broken;
this paces at one every 10 seconds through a shared token bucket, one at a time, and the recorded
back-off stops every later call until it lifts. Answers are parsed as JSON with bounded size; all
text is data.

Reuse terms. GDELT has stated its data are open for unrestricted use, commercial use included,
without fee, provided any use or redistribution cites the GDELT Project with a link to
https://www.gdeltproject.org. The about page that carried this now redirects, so that wording was
read from search results and copies of the page, not the live page; :data:`ATTRIBUTION` is shown
beside the numbers.
"""
import datetime as _dt
import json
import re
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

from .. import reqbudget
from . import polite

SOURCE = "gdelt"
HOST = "api.gdeltproject.org"
BASE = f"https://{HOST}/api/v2/doc/doc"
USER_AGENT = "opentradingagents/0.2 (data source; https://github.com/FortellFi/opentradingagents)"
ATTRIBUTION = "News tone from the GDELT Project, https://www.gdeltproject.org"
RATE_PER_SEC = 0.1                # one request every 10 seconds; GDELT asks for at most one per 5
RATE_BURST = 1.0
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)
MAX_BYTES = 4_000_000
DAY = 86_400_000
MARGIN_MS = 6 * 3_600_000
HISTORY_DAYS = 3 * 365            # the first read asks for about three years
TONE_DAYS = 7
Z_DAYS = 180
Z_MIN = 60                        # fewest 7-day values in the 180 days for a z-score
MIN_PHRASE, MAX_PHRASE = 3, 100


def clean_phrase(phrase: str) -> str:
    """The user's search words, checked: 3 to 100 printable characters on one line. Raises
    :class:`ValueError` with a plain reason. Nothing else is added to it except quotes around a
    phrase of several words (GDELT searches an exact phrase only when it is quoted)."""
    p = " ".join(str(phrase or "").split())
    if not p:
        raise ValueError('give the exact words to search, e.g. --phrase "Apple Inc"')
    if not (MIN_PHRASE <= len(p) <= MAX_PHRASE):
        raise ValueError(f"a search phrase must be {MIN_PHRASE} to {MAX_PHRASE} characters")
    if not all(ch.isprintable() for ch in p):
        raise ValueError("a search phrase must be printable text on one line")
    return p


def query_for(phrase: str) -> str:
    p = clean_phrase(phrase)
    if " " in p and not (p.startswith('"') and p.endswith('"')) and "(" not in p:
        p = f'"{p}"'
    return p


def phrase_key(phrase: str) -> str:
    """A short, file-safe key for a phrase, so each phrase has its own cache."""
    import hashlib
    return hashlib.sha256(clean_phrase(phrase).lower().encode()).hexdigest()[:12]


def _url(query: str, mode: str, start_ms: int, end_ms: int) -> str:
    fmt = "%Y%m%d%H%M%S"
    a = _dt.datetime.fromtimestamp(start_ms / 1000, _dt.timezone.utc).strftime(fmt)
    b = _dt.datetime.fromtimestamp(end_ms / 1000, _dt.timezone.utc).strftime(fmt)
    return BASE + "?" + urllib.parse.urlencode({"query": query, "mode": mode, "format": "json",
                                                "startdatetime": a, "enddatetime": b})


def _day_ms(stamp: str) -> Optional[int]:
    m = re.match(r"^(\d{4})(\d{2})(\d{2})", str(stamp or ""))
    if not m:
        return None
    try:
        d = _dt.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=_dt.timezone.utc)
    except ValueError:
        return None
    return int(d.timestamp() * 1000)


def parse_timeline(body: bytes) -> Dict[int, Tuple[float, Optional[float]]]:
    """``{day_start_ms: (value, norm)}`` from a DOC API timeline answer. A plain-text answer (GDELT
    sends its slow-down notice as text) or anything not shaped like a timeline raises."""
    text = body.decode("utf-8", errors="replace").strip()
    if text.lower().startswith("please limit requests"):
        raise polite.SourceError("gdelt asked us to slow down (one request every 5 seconds)")
    try:
        raw = json.loads(text) if text else {}
    except (ValueError, RecursionError):
        raise polite.SourceError("the GDELT answer was not valid JSON") from None
    if not isinstance(raw, dict):
        raise polite.SourceError("the GDELT answer was not a timeline")
    tl = raw.get("timeline")
    if tl in (None, []):
        return {}                                   # no matching articles at all
    if not isinstance(tl, list) or not isinstance(tl[0], dict):
        raise polite.SourceError("the GDELT answer was not a timeline")
    out: Dict[int, Tuple[float, Optional[float]]] = {}
    for row in (tl[0].get("data") or [])[:20_000]:
        if not isinstance(row, dict):
            continue
        day = _day_ms(row.get("date"))
        try:
            v = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if day is None or v != v or v in (float("inf"), float("-inf")):
            continue
        norm = row.get("norm")
        try:
            norm = float(norm) if norm is not None else None
        except (TypeError, ValueError):
            norm = None
        out[day] = (v, norm)
    return out


def known_at(day_ms: int) -> int:
    """When a UTC day may be used: once it is over plus :data:`MARGIN_MS`."""
    return day_ms + DAY + MARGIN_MS


def _before(deadline: Optional[float], what: str) -> None:
    """Stop before a request (and before the pace wait for it) once the caller's deadline is near."""
    if deadline is not None and time.monotonic() + 1.0 / RATE_PER_SEC > deadline:
        raise polite.SourceError(f"gdelt: stopped before the {what} request; the read ran out of time")


def fetch_days(phrase: str, start_ms: int, end_ms: int, timeout: float = 20.0,
               now_ms: Optional[int] = None, deadline: Optional[float] = None) -> List[List]:
    """``[[day_ms, tone, articles]]`` for the complete days in the range, oldest first: two
    requests (tone, then article count), paced. A day not yet complete at the read is dropped.
    ``deadline`` (a ``time.monotonic()`` value) stops before a request that could run past it."""
    q = query_for(phrase)
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    hdr = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    _before(deadline, "tone")
    tone = parse_timeline(polite.get(_url(q, "timelinetone", start_ms, end_ms), source=SOURCE,
                                     allow_hosts=[HOST], headers=hdr, bucket=_bucket,
                                     timeout=timeout, max_bytes=MAX_BYTES))
    _before(deadline, "article count")
    vol = parse_timeline(polite.get(_url(q, "timelinevolraw", start_ms, end_ms), source=SOURCE,
                                    allow_hosts=[HOST], headers=hdr, bucket=_bucket,
                                    timeout=timeout, max_bytes=MAX_BYTES))
    rows = []
    for day in sorted(set(tone) | set(vol)):
        if known_at(day) > now_ms:
            continue                                 # not over yet: never stored as a whole day
        t = tone.get(day, (None, None))[0]
        n = vol.get(day, (None, None))[0]
        rows.append([day, t, int(n) if n is not None else None])
    return rows


def merge(prev: List[List], new: List[List], seen_ms: int) -> List[List]:
    """Union of stored days and a new read. A stored complete day is never replaced (the first
    complete read wins). Each row is ``[day_ms, tone, articles, first_seen_ms]``."""
    out = {int(r[0]): list(r) for r in prev}
    for r in new:
        d = int(r[0])
        if d not in out:
            out[d] = [d, r[1], r[2], seen_ms]
    return [out[d] for d in sorted(out)]


# ------------------------------------------------------------------ the two inputs

def _week_tone(days: Dict[int, List], last_day: int) -> Optional[float]:
    """Article-weighted tone over the 7 days ending at ``last_day``. Days without a count or with
    no articles are unknown and left out; a week with no articles at all is None."""
    tot, w = 0.0, 0
    for i in range(TONE_DAYS):
        r = days.get(last_day - i * DAY)
        if not r or r[1] is None or r[2] is None or r[2] <= 0:
            continue
        tot += float(r[1]) * int(r[2])
        w += int(r[2])
    return round(tot / w, 4) if w else None


def values_at(rows: List[List], closes: List[int], live: bool = False) -> List[Dict]:
    """``{"news_tone", "news_tone_z"}`` for each close, from rows known by then. ``live`` also
    waits for the first time this computer had a day (its fourth field)."""
    def kn(r):
        k = known_at(int(r[0]))
        return max(k, int(r[3])) if live and len(r) > 3 and r[3] is not None else k
    by_known = sorted(rows, key=kn)
    out: List[Dict] = []
    memo: Dict[Tuple[int, int], Dict] = {}
    avail: Dict[int, List] = {}
    n, prev_close, last_day = 0, None, None
    for close in closes:
        # The days known by a close only grow as the close moves on, so the set is fixed by its
        # size; a repeat (many hourly closes share one day) is answered from the memo.
        if prev_close is not None and close < prev_close:
            n, avail, last_day = 0, {}, None
        prev_close = close
        while n < len(by_known) and kn(by_known[n]) <= close:
            d = int(by_known[n][0])
            avail[d] = by_known[n]
            last_day = d if last_day is None else max(last_day, d)
            n += 1
        if last_day is None or close - known_at(last_day) > 2 * DAY:   # none yet, or reads stopped
            out.append({"news_tone": None, "news_tone_z": None})
            continue
        key = (last_day, n)
        if key in memo:
            out.append(dict(memo[key]))
            continue
        cur = _week_tone(avail, last_day)
        z = None
        if cur is not None:
            hist = [_week_tone(avail, last_day - i * DAY) for i in range(1, Z_DAYS + 1)]
            hist = [h for h in hist if h is not None]
            if len(hist) >= Z_MIN:
                m = sum(hist) / len(hist)
                sd = (sum((h - m) ** 2 for h in hist) / (len(hist) - 1)) ** 0.5
                if sd > 0:
                    z = round((cur - m) / sd, 3)
        memo[key] = {"news_tone": cur, "news_tone_z": z}
        out.append(dict(memo[key]))
    return out


def test() -> Dict:
    """One small read (two requests, paced): a week of tone for a plain phrase."""
    now = int(time.time() * 1000)
    rows = fetch_days("central bank", now - 8 * DAY, now)
    return {"ok": True, "days": len(rows), "query": query_for("central bank")}
