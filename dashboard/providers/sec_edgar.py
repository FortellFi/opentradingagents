"""SEC EDGAR company filings (the "Company filings" data source).

Free, no key. It gives recent SEC filings for a US-listed company: the kind of scheduled or
material event a price-only backtest cannot see (results tonight, a leadership change, a share
offering, a delisting notice). The news check uses it for US stocks, when the user has switched it
on and given a contact.

What the SEC asks of a client, and what this does:

* **A contact.** The SEC asks every automated client to name itself in a ``User-Agent`` and to
  include a contact the SEC can reach. The user types their own contact on the Data page; it is
  sent only to the SEC, so the SEC can get in touch if this client ever misbehaves. It is never
  read from git, the environment or a profile, and without it this source sends nothing.
* **At most a few requests a second.** The SEC's limit is ten a second; this paces well under
  that through a shared token bucket, one call at a time, and backs off on a 403 or 429.
* **Only its two hosts, over HTTPS, with no redirects**, and bounded sizes and timeouts. The
  ticker list is on ``www.sec.gov``; a company's filings are on ``data.sec.gov``.

Filing text and titles are data from a filing, never instructions: everything shown is plain
text, escaped and length-bounded by the caller.

Symbols are matched carefully. The market's asset class decides whether a lookup makes sense at
all: only a symbol the repo classes as a US stock is looked up from the page or a news check; on
the command line an exact ticker the user typed is also honoured. A crypto pair, a commodity, an
FX pair, an index or an ETF returns "no filings for this market". A company is never guessed at by
a similar name.
"""
import json
import re
import time
from typing import Dict, List, Optional

from .. import markets, reqbudget, state
from . import polite

SOURCE = "sec-edgar"            # back-off key and settings id
TICKER_HOST = "www.sec.gov"
DATA_HOST = "data.sec.gov"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
TICKERS_FRESH_SECONDS = 7 * 24 * 3600   # the ticker list changes slowly
MAX_BYTES = 12_000_000
RATE_PER_SEC = 2.0              # at most 2 a second, well under the SEC's 10/s
RATE_BURST = 2.0
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)

#: What each common form means, in plain words.
FORMS: Dict[str, str] = {
    "10-K": "annual report", "10-Q": "quarterly report",
    "8-K": "a report of a material event", "6-K": "a foreign issuer's report",
    "20-F": "a foreign issuer's annual report",
    "4": "an insider's change in holdings", "3": "an insider's first holdings",
    "5": "an insider's annual holdings", "144": "notice of a proposed insider sale",
    "S-1": "a registration for a share offering", "S-3": "a shelf registration",
    "DEF 14A": "a proxy statement",
}
#: 424B-prefixed forms are all prospectuses for an offering.
_OFFERING_PREFIX = "424B"

#: What each common 8-K item means (the event behind the report).
ITEMS: Dict[str, str] = {
    "1.01": "a material agreement", "1.02": "ending a material agreement",
    "1.03": "bankruptcy or receivership",
    "2.01": "an acquisition or sale of assets", "2.02": "results (earnings)",
    "2.03": "taking on a major financial obligation",
    "2.04": "a debt or obligation accelerated",
    "3.01": "a delisting notice or failure to meet listing rules",
    "3.03": "a change to shareholder rights",
    "4.01": "a change of auditor", "4.02": "prior financials can no longer be relied on",
    "5.01": "a change in control", "5.02": "a leadership change (directors or officers)",
    "5.03": "a change to the charter or bylaws",
    "7.01": "a Regulation FD disclosure", "8.01": "another reported event",
    "9.01": "financial statements and exhibits",
}

#: The forms the news check brief asks the agent to look at: scheduled or material events that can
#: make a backtest a poor guide. Insider forms (3/4/5) and routine exhibits are left out here;
#: a later source (SEC Form 4) will add insider trades in their own right.
IMPORTANT_FORMS = {"8-K", "10-Q", "10-K", "6-K", "20-F", "S-1", "S-3", "DEF 14A"}


def _user_agent(contact: str) -> str:
    return f"opentradingagents/0.2 ({contact})"


# ------------------------------------------------------------------ symbols -> CIK

def normalize_symbol(symbol: str) -> str:
    """A bare ticker from a market symbol: drop a ``venue:`` prefix and upper-case it."""
    s = str(symbol or "").strip()
    if ":" in s:
        s = s.split(":", 1)[1]
    return s.upper()


def _tickers(contact: str, force: bool = False) -> Dict[str, int]:
    """``{TICKER: cik_int}`` from the SEC's ticker list, cached on disk and refreshed weekly."""
    cached = state.read_json("sec-tickers.json", None)
    if cached and not force and time.time() - cached.get("fetched_at", 0) < TICKERS_FRESH_SECONDS:
        return {k: int(v) for k, v in cached["map"].items()}
    body = polite.get(TICKERS_URL, source=SOURCE, allow_hosts=[TICKER_HOST],
                      headers={"User-Agent": _user_agent(contact), "Accept": "application/json"},
                      bucket=_bucket, max_bytes=MAX_BYTES)
    try:
        raw = json.loads(body)      # RecursionError guards a crafted deeply-nested body
    except (ValueError, RecursionError):
        raise polite.SourceError("the SEC ticker list was not valid JSON") from None
    out: Dict[str, int] = {}
    for row in (raw.values() if isinstance(raw, dict) else raw):
        if isinstance(row, dict) and row.get("ticker") and row.get("cik_str") is not None:
            try:
                # OverflowError guards a non-finite number (json accepts NaN/Infinity)
                out[str(row["ticker"]).upper()] = int(row["cik_str"])
            except (ValueError, TypeError, OverflowError):
                continue
    if not out:
        raise polite.SourceError("the SEC ticker list had no usable rows")
    state.write_json("sec-tickers.json", {"map": out, "fetched_at": int(time.time())})
    return out


def cik_for(symbol: str, contact: str, cli: bool = False) -> Optional[str]:
    """The 10-digit CIK for a US stock, or None when the symbol is not one to look up.

    The asset class decides: a crypto pair, commodity, FX pair, index or ETF is never looked up.
    A symbol classed as a US stock is looked up; anything the repo cannot place is looked up only
    when ``cli`` is set, that is when the user typed an exact ticker on the command line."""
    sym = normalize_symbol(symbol)
    if not sym:
        return None
    cls = markets.asset_class(sym)
    if cls in ("etf", "crypto", "commodity", "fx", "index"):
        return None
    lookup = markets.equity_ticker(sym) if cls == "us_equity" else (sym if cli else None)
    if not lookup:
        return None
    cik = _tickers(contact).get(lookup)
    return f"{cik:010d}" if cik is not None else None


# ------------------------------------------------------------------ filings

def _meaning(form: str, items: str) -> str:
    """A plain-words meaning for one filing, using its 8-K items when it has them."""
    form = (form or "").strip()
    if form.startswith(_OFFERING_PREFIX):
        return "a prospectus for a share offering"
    base = FORMS.get(form)
    if form == "8-K" and items:
        meant = [ITEMS[i] for i in _item_list(items) if i in ITEMS]
        if meant:
            return "a material event: " + "; ".join(dict.fromkeys(meant))
    return base or "an SEC filing"


def _item_list(items: str) -> List[str]:
    return [p.strip() for p in str(items or "").replace(";", ",").split(",") if p.strip()]


#: A primary-document name EDGAR may give: a plain ASCII file name, optionally one sub-folder
#: deep. No "..", no non-ASCII, nothing that could climb out of the filing's own folder.
_PRIMARY_SEG = re.compile(r"[A-Za-z0-9._-]+")


def _safe_primary(primary: str) -> Optional[str]:
    """The primary-document path if it is a safe ``name`` or ``folder/name``, else None."""
    primary = (primary or "").strip()
    if not primary or ".." in primary:
        return None
    segs = primary.split("/")
    if len(segs) > 2 or not all(_PRIMARY_SEG.fullmatch(s) for s in segs):
        return None
    return primary


def _filing_url(cik: str, accession: str, primary: str) -> str:
    """A link to the filing on EDGAR: its primary document, or its folder when none is named."""
    acc = re.sub(r"[^0-9]", "", accession or "")
    cik_int = int(cik)
    base = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc}"
    safe = _safe_primary(primary)
    return f"{base}/{safe}" if safe else base + "/"


def recent_filings(symbol: str, contact: str, days: int = 30, cli: bool = False) -> Dict:
    """Recent filings for a US stock, newest first, each with a plain-words meaning, its
    acceptance time in UTC and a link. For a symbol that is not a US stock to look up (a crypto
    pair, commodity, FX pair, index or ETF), returns ``matched: False`` with a plain "no filings
    for this market" line and no request made. ``cli`` honours an exact ticker the user typed."""
    sym = normalize_symbol(symbol)
    cik = cik_for(symbol, contact, cli=cli)
    if cik is None:
        return {"symbol": sym, "matched": False, "filings": [],
                "says": f"No filings for this market: {sym or symbol!r} is not a US stock on EDGAR."}
    body = polite.get(_SUBMISSIONS.format(cik=cik), source=SOURCE, allow_hosts=[DATA_HOST],
                      headers={"User-Agent": _user_agent(contact), "Accept": "application/json"},
                      bucket=_bucket, max_bytes=MAX_BYTES)
    try:
        sub = json.loads(body)      # RecursionError guards a crafted deeply-nested body
    except (ValueError, RecursionError):
        raise polite.SourceError("the SEC filings answer was not valid JSON") from None
    # Only the recent-filings block is read; the paginated older "files" pages are never fetched,
    # so there is no extra unbounded read beyond this one size-capped request.
    recent = ((sub.get("filings") or {}).get("recent") or {})
    forms = recent.get("form") or []
    filed = recent.get("filingDate") or []
    accepted = recent.get("acceptanceDateTime") or []
    items = recent.get("items") or []
    accession = recent.get("accessionNumber") or []
    primary = recent.get("primaryDocument") or []
    cutoff = _dt_cut(days)
    out: List[Dict] = []
    for i in range(min(len(forms), len(filed))):
        day = (filed[i] or "")[:10]
        if day < cutoff:
            continue
        form = (forms[i] or "").strip()
        its = items[i] if i < len(items) else ""
        out.append({
            "form": form, "meaning": _meaning(form, its),
            "filed": day,
            "accepted_utc": _utc(accepted[i] if i < len(accepted) else ""),
            "items": [{"code": c, "meaning": ITEMS.get(c, "")} for c in _item_list(its)] if form == "8-K" else [],
            "accession": (accession[i] if i < len(accession) else "").strip(),
            "url": _filing_url(cik, accession[i] if i < len(accession) else "",
                               primary[i] if i < len(primary) else ""),
            "important": form in IMPORTANT_FORMS or form.startswith(_OFFERING_PREFIX),
        })
    out.sort(key=lambda f: (f["filed"], f["accepted_utc"] or ""), reverse=True)
    return {"symbol": sym, "matched": True, "cik": cik,
            "name": (sub.get("name") or "").strip(), "days": days, "filings": out,
            "says": (f"{len(out)} filing(s) in the last {days} days." if out
                     else f"No filings in the last {days} days.")}


def brief_filings(symbol: str, contact: str, days: int = 7, limit: int = 8) -> List[Dict]:
    """The important recent filings for the news brief: the material and scheduled ones, trimmed
    to a short list the agent must look at. Empty for a non-matching market. This is the page/news
    path, so it never honours a bare unknown symbol as a ticker."""
    res = recent_filings(symbol, contact, days)
    if not res.get("matched"):
        return []
    return [f for f in res["filings"] if f["important"]][:limit]


def test(contact: str) -> Dict:
    """One small request: fetch the ticker list and report its size. Proves the contact works."""
    tk = _tickers(contact, force=True)
    return {"ok": True, "tickers": len(tk), "example": next(iter(sorted(tk)), None)}


# ------------------------------------------------------------------ small helpers

def _utc(acceptance: str) -> str:
    """The SEC's acceptance timestamp, kept as plain UTC text, or ''. Already Z-suffixed in the
    feed; this only trims and bounds it."""
    s = str(acceptance or "").strip()
    return s[:25] if re.match(r"^\d{4}-\d{2}-\d{2}", s) else ""


def _dt_cut(days: int) -> str:
    import datetime as _dt
    days = max(1, min(int(days), 365))
    return (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=days)).date().isoformat()
