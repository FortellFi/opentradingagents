"""News mood and crypto mood, in plain words, for ``opentradingagents mood`` and the page.

Two sources, each off until the user switches it on under Data:

* News mood (GDELT): the tone of articles matching the exact words given for a market;
* Crypto mood (alternative.me): one Fear and Greed number for the whole crypto market.

``read(..., fetch=False)`` (the page, a GET) answers from what is stored on this computer and
never makes a request; ``fetch=True`` (the command, or a deliberate POST) reads the source once
and stores it where the strategies read it, so a backtest or a live run later uses the same days.
"""
import time
from typing import Dict, Optional

from . import inputs, markets, sources
from .providers import fear_greed, gdelt, polite

import re as _re

_SYMBOL_RE = _re.compile(r"^[A-Z0-9][A-Z0-9._:\-]{0,23}$")
CLI_TIMEOUT_S = 30.0       # GDELT can take many seconds to answer a long timeline
CLI_DEADLINE_S = 90.0


def _sentence(s: Optional[str]) -> str:
    s = (s or "").strip()
    return s if not s or s.endswith(".") else s + "."


def _news(symbol: str, phrase: Optional[str], fetch: bool, now_ms: int) -> Dict:
    if not sources.is_on(gdelt.SOURCE):
        return {"on": False, "says": "News mood is off. Switch it on: opentradingagents sources --on gdelt"}
    if not phrase:
        return {"on": True, "known": False,
                "says": f"No search words for {symbol}. Give them: opentradingagents mood {symbol} "
                        f"--phrase \"exact words\" (add --save to keep them for {symbol}). A ticker is "
                        f"never searched on its own."}
    try:
        q = gdelt.query_for(phrase)
        key = f"{symbol}-{gdelt.phrase_key(phrase)}"
    except ValueError as e:
        return {"on": True, "known": False, "says": f"Bad search words: {e}"}
    out: Dict = {"on": True, "phrase": gdelt.clean_phrase(phrase), "query_sent": q,
                 "attribution": gdelt.ATTRIBUTION}
    if fetch:
        try:
            # a read the user started may wait longer than the trading loop's background one
            snap = inputs.refresh_fixed("news", key, inputs._news_fetch(phrase, timeout=CLI_TIMEOUT_S),
                                        deadline_s=CLI_DEADLINE_S)
        except (polite.SourceError, ValueError, OSError) as e:
            out["error"] = str(e)[:200]
            snap = inputs.cached_fixed("news", key)
    else:
        snap = inputs.cached_fixed("news", key)
    rows = (snap.get("payload") or {}).get("rows") or []
    if not rows:
        out.update({"known": False, "says": (f"Nothing stored yet for {q}. Run: opentradingagents mood "
                                             f"{symbol} --phrase \"{gdelt.clean_phrase(phrase)}\"")})
        return out
    v = gdelt.values_at(rows, [now_ms])[0]
    days = [r for r in rows if gdelt.known_at(int(r[0])) <= now_ms]
    last7 = days[-7:]
    no_article = sum(1 for r in last7 if not r[2])
    read_at = snap.get("read_at_ms") or 0
    out.update({"known": v["news_tone"] is not None, "news_tone": v["news_tone"],
                "news_tone_z": v["news_tone_z"],
                "articles_last_7_days": sum(int(r[2] or 0) for r in last7),
                "days_without_articles_last_7": no_article, "days_stored": len(rows),
                "read_age_hours": round((now_ms - read_at) / 3_600_000, 1) if read_at else None,
                "timing": "a UTC day counts from 06:00 the next day; a day with no articles is unknown"})
    if v["news_tone"] is None:
        out["says"] = f"News tone for {q} is unknown: no articles in the last 7 complete days, or the reads stopped."
    else:
        z = v["news_tone_z"]
        out["says"] = (f"News tone for {q}: {v['news_tone']:+.2f} over the last 7 complete days "
                       f"({out['articles_last_7_days']} articles)"
                       + (f", {z:+.2f} standard deviations from its last 180 days" if z is not None else "")
                       + ". Below 0 is negative coverage. Source: the GDELT Project.")
    return out


def _crypto(fetch: bool, now_ms: int) -> Dict:
    if not sources.is_on(fear_greed.SOURCE):
        return {"on": False, "says": "Crypto mood is off. Switch it on: opentradingagents sources --on crypto-fng"}
    out: Dict = {"on": True}
    if fetch:
        try:
            snap = inputs.refresh_fixed("cmood", "ALL", inputs._crypto_mood_fetch(timeout=CLI_TIMEOUT_S),
                                        deadline_s=CLI_DEADLINE_S)
        except (polite.SourceError, ValueError, OSError) as e:
            out["error"] = str(e)[:200]
            snap = inputs.cached_fixed("cmood", "ALL")
    else:
        snap = inputs.cached_fixed("cmood", "ALL")
    rows = (snap.get("payload") or {}).get("rows") or []
    if not rows:
        out.update({"known": False, "attribution": fear_greed.ATTRIBUTION,
                    "says": "Nothing stored yet. Run: opentradingagents mood"})
        return out
    out.update(fear_greed.summary(rows, now_ms))
    return out


def read(symbol: Optional[str] = None, phrase: Optional[str] = None, fetch: bool = False,
         now_ms: Optional[int] = None) -> Dict:
    """Crypto mood always (when on); news mood too for a market. ``phrase`` wins over the words
    saved for the market."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    out: Dict = {"crypto_mood": _crypto(fetch, now_ms)}
    if symbol:
        sym = symbol.strip().upper()
        if not _SYMBOL_RE.match(sym):
            raise ValueError("a market symbol is letters and digits, such as AAPL or BTCUSDT")
        use = phrase or inputs.saved_phrases().get(sym)
        out["symbol"] = sym
        out["asset_class"] = markets.asset_class(sym)
        out["news"] = _news(sym, use, fetch, now_ms)
        out["says"] = " ".join(_sentence(x) for x in (out["news"].get("says"),
                                                      out["crypto_mood"].get("says")) if x)
    else:
        out["says"] = out["crypto_mood"].get("says")
    out["note"] = "Mood numbers are data to test, not a forecast and not advice."
    return out
