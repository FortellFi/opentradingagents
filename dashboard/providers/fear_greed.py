"""The Crypto Fear and Greed Index by alternative.me (the "Crypto mood" data source).

Free, no key. One number a day, 0 (extreme fear) to 100 (extreme greed), from Bitcoin's
volatility, momentum and volume, social media, dominance and search trends. It is ONE mood for
the whole crypto market, computed from Bitcoin; it is not a reading of any single coin. A strategy
reads it as ``crypto_mood`` on any market, and every answer says what it is.

History runs daily from 1 February 2018, each value stamped 00:00 UTC of its day. One request
returns all of it (about 300 KB).

THE TIMING RULE. The value stamped day D is published at about 00:00 UTC on D and stays for the
day. It is used only from D 00:00 UTC plus :data:`MARGIN_MS` (2 hours), so a candle that closes at
D 00:00 (the day before's daily candle) never sees it. Live, a value is also never used before this
computer first read it. A value more than :data:`MAX_AGE_MS` old is unknown, so a read that stopped
never leaves an old mood in place.

Attribution. alternative.me allows use, commercial use included, if the source is acknowledged
right next to the data, and forbids presenting the data as theirs or as a service that could be
confused with theirs. :data:`ATTRIBUTION` is put beside every value this module returns.
"""
import json
import time
from typing import Dict, List, Optional

from .. import reqbudget
from . import polite

SOURCE = "crypto-fng"
HOST = "api.alternative.me"
URL = f"https://{HOST}/fng/?limit=0&format=json"
USER_AGENT = "opentradingagents/0.2 (data source; https://github.com/FortellFi/opentradingagents)"
ATTRIBUTION = "Crypto Fear and Greed Index by alternative.me, https://alternative.me/crypto/fear-and-greed-index/"
SCOPE = "one mood for the whole crypto market, computed from Bitcoin; not a reading of any single coin"
MARGIN_MS = 2 * 3_600_000
DAY = 86_400_000
MAX_AGE_MS = 2 * DAY + MARGIN_MS
MAX_BYTES = 3_000_000
RATE_PER_SEC = 0.5
RATE_BURST = 1.0
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)


def parse(body: bytes) -> List[List]:
    """``[[stamp_ms, value, label]]`` oldest first. A value outside 0-100 or a bad stamp is
    skipped; the label is bounded text, never instructions."""
    try:
        raw = json.loads(body)
    except (ValueError, RecursionError):
        raise polite.SourceError("the Fear and Greed answer was not valid JSON") from None
    if not isinstance(raw, dict) or not isinstance(raw.get("data"), list):
        raise polite.SourceError("the Fear and Greed answer had no data list")
    out = {}
    for r in raw["data"][:20_000]:
        if not isinstance(r, dict):
            continue
        try:
            ts = int(str(r.get("timestamp")).strip())
            v = float(str(r.get("value")).strip())
        except (TypeError, ValueError):
            continue
        if ts <= 0 or ts > 10_000_000_000 or not (0 <= v <= 100):
            continue
        label = " ".join("".join(ch for ch in str(r.get("value_classification") or "")
                                 if ch.isprintable()).split())[:30]
        out[ts * 1000] = [ts * 1000, v, label]
    return [out[k] for k in sorted(out)]


def known_at(stamp_ms: int) -> int:
    return stamp_ms + MARGIN_MS


def fetch(timeout: float = 20.0) -> List[List]:
    body = polite.get(URL, source=SOURCE, allow_hosts=[HOST],
                      headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                      bucket=_bucket, timeout=timeout, max_bytes=MAX_BYTES)
    return parse(body)


def merge(prev: List[List], new: List[List], seen_ms: int, now_ms: Optional[int] = None) -> List[List]:
    """Stored rows plus a new read, each ``[stamp_ms, value, label, first_seen_ms]``. A stored value
    is kept as first read; a stamp not yet known by the rule at the read is not stored."""
    now_ms = seen_ms if now_ms is None else now_ms
    out = {int(r[0]): list(r) for r in prev}
    for r in new:
        k = int(r[0])
        if k not in out and known_at(k) <= now_ms:
            out[k] = [k, r[1], r[2], seen_ms]
    return [out[k] for k in sorted(out)]


def values_at(rows: List[List], closes: List[int], live: bool = False) -> List[Optional[float]]:
    """``crypto_mood`` for each close: the newest value known by then, or None."""
    import bisect

    def kn(r):
        k = known_at(int(r[0]))
        return max(k, int(r[3])) if live and len(r) > 3 and r[3] is not None else k
    pairs = sorted((kn(r), int(r[0]), float(r[1])) for r in rows)
    keys = [p[0] for p in pairs]
    out = []
    for close in closes:
        i = bisect.bisect_right(keys, close) - 1
        if i < 0 or close - known_at(pairs[i][1]) > MAX_AGE_MS:
            out.append(None)
        else:
            # the newest STAMP among those known (live first-seen order can differ from stamp order)
            best = max(pairs[: i + 1], key=lambda p: p[1]) if live else pairs[i]
            out.append(best[2] if close - known_at(best[1]) <= MAX_AGE_MS else None)
    return out


def summary(rows: List[List], now_ms: Optional[int] = None) -> Dict:
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    known = [r for r in rows if known_at(int(r[0])) <= now_ms]
    if not known:
        return {"known": False, "says": "No Fear and Greed value is known yet.",
                "attribution": ATTRIBUTION, "scope": SCOPE}
    last = known[-1]
    import datetime as _dt
    day = _dt.datetime.fromtimestamp(last[0] / 1000, _dt.timezone.utc).strftime("%Y-%m-%d")
    week = [r[1] for r in known if r[0] > last[0] - 7 * DAY]
    return {"known": True, "crypto_mood": last[1], "label": last[2], "attribution": ATTRIBUTION,
            "day_utc": day, "scope": SCOPE, "seven_day_average": round(sum(week) / len(week), 1),
            "says": f"Crypto mood {last[1]:g} of 100 ({last[2] or 'no label'}) on {day}, "
                    f"{SCOPE}. Source: alternative.me."}


def test() -> Dict:
    rows = fetch()
    return {"ok": True, "days": len(rows), "attribution": ATTRIBUTION}
