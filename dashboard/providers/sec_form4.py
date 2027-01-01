"""SEC Form 4 insider trades, open-market purchases only (the "Insider buying" data source).

Free, no key. Company officers, directors and ten-percent owners must report their trades in
their own company's shares on Form 4, filed within two business days. A cluster of open-market
purchases by several insiders is a signal many people test; a price-only backtest cannot see it.
This source gives, per US stock, the open-market purchases the law makes them disclose.

What is counted, and what is not:

* **Only open-market purchases** (non-derivative transaction code ``P``, acquired). Grants and
  awards (``A``), option exercises (``M``), gifts (``G``), tax or automatic sales (``F``, ``S``)
  and anything on the derivative table are left out. Sales (``S``) are collected on their own and
  never mixed into the buying numbers.
* **Amendments (4/A) without double counting.** A 4/A usually restates a transaction a 4 already
  reported. Transactions are de-duplicated by a signature (owner, date, code, shares, price,
  security), keeping the *earliest* acceptance that disclosed it, so an amendment neither adds a
  second copy nor back-dates the disclosure.
* **Several owners on one filing** are each a distinct buyer; the dollars of a purchase are counted
  once, not once per owner.
* **Missing price**: a purchase with no usable price per share still counts as a buyer and as
  shares, but adds nothing to the dollars bought (dollars are known only when price and shares are).
* **A 10b5-1 plan** is marked when the filing says so (the modern ``aff10b5One`` checkbox, or a
  footnote that names a 10b5-1 plan), so a caller can set those aside; it is not excluded here.

THE TIMING RULE (the most important one). A purchase becomes known at the **acceptance time of the
filing**, taken from the submissions feed, never the trade date. A trade made on Monday and filed
on Wednesday is unknown until Wednesday's acceptance. ``inputs.py`` windows on that acceptance, so
no backtest ever reads a purchase before the market could have.

History and coverage. There is no bulk open-market-purchase feed, so this reads the company's
submissions (one request) and then each recent Form 4/4A's own XML (one request each), capped at
:data:`MAX_FORM4` of the most recent. That covers roughly the last few hundred filings the SEC's
"recent" block holds (about a year for an active filer, more for a quiet one), not deep multi-year
history. No data file is stored in the repo; the cap keeps a backfill small and polite.

The SEC needs a contact in the ``User-Agent``; the user enters their own on the Data page, shared
with SEC EDGAR, and it is sent only to the SEC. Without the source on and a contact set, nothing is
fetched. All fetched text is data: the XML is parsed with document-type and entity declarations
refused at the parser itself (as the Treasury reader does), and sizes and counts are bounded.
"""
import re
import time
import xml.etree.ElementTree as ET
from xml.parsers import expat as _expat
from typing import Dict, List, Optional, Tuple

from .. import markets
from . import polite, sec_edgar

SOURCE = "sec-insiders"            # registry id and back-off key; shares SEC EDGAR's contact
ARCHIVE_HOST = sec_edgar.TICKER_HOST   # www.sec.gov Archives hold each filing's XML
DATA_HOST = sec_edgar.DATA_HOST        # data.sec.gov holds the submissions feed
MAX_FORM4 = 160                    # most recent Form 4/4A to open per symbol, a size+count bound
MAX_XML_BYTES = 3_000_000          # one Form 4 XML is a few KB; this is a generous cap
WINDOW_DAYS = 90                   # the trailing window the inputs aggregate over (acceptance based)

#: Non-derivative transaction codes we understand. Only ``P`` acquired is a buy; ``S`` is a sale.
BUY_CODE = "P"
SELL_CODE = "S"


def _user_agent(contact: str) -> str:
    return sec_edgar._user_agent(contact)


# ------------------------------------------------------------------ safe XML (as the Treasury reader)

def _safe_fromstring(body: bytes) -> ET.Element:
    """Parse a Form 4 XML with a bare :mod:`expat` parser whose handlers refuse the first
    ``<!DOCTYPE`` or ``<!ENTITY`` they meet, in whatever encoding expat detects. No external-entity
    handler is installed, so a SYSTEM entity is never fetched. Form 4 XML is not namespaced, so the
    tags are kept as-is. A malformed body raises :class:`polite.SourceError`."""
    tb = ET.TreeBuilder()
    parser = _expat.ParserCreate(None)

    def _reject_doctype(*_a, **_k):
        raise polite.SourceError("the Form 4 XML carried a document type declaration; refused")

    def _reject_entity(*_a, **_k):
        raise polite.SourceError("the Form 4 XML declared an XML entity; refused")

    parser.StartDoctypeDeclHandler = _reject_doctype
    parser.EntityDeclHandler = _reject_entity
    parser.StartElementHandler = lambda name, attrs: tb.start(name, {})
    parser.EndElementHandler = lambda name: tb.end(name)
    parser.CharacterDataHandler = tb.data
    parser.buffer_text = True
    try:
        parser.Parse(body, True)
    except _expat.ExpatError as e:
        raise polite.SourceError(f"the Form 4 XML was not valid: {e}") from None
    return tb.close()


def _text(el: Optional[ET.Element], *path: str) -> str:
    """The trimmed text at ``el/path`` (following ``<value>`` when present), or ''. Never raises."""
    node = el
    for p in path:
        if node is None:
            return ""
        node = node.find(p)
    if node is None:
        return ""
    val = node.find("value")
    node = val if val is not None else node
    return (node.text or "").strip()


def _num(s: str) -> Optional[float]:
    try:
        v = float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None   # drop NaN/inf


# ------------------------------------------------------------------ one Form 4 XML -> transactions

def _is_10b5_1(root: ET.Element) -> bool:
    """Whether the filing states a 10b5-1 trading plan: the modern ``aff10b5One`` checkbox set, or a
    footnote whose text names a 10b5-1 plan."""
    for tag in ("aff10b5One", "rule10b5One"):
        for el in root.iter(tag):
            if (el.text or "").strip().lower() in ("1", "true", "yes"):
                return True
    for fn in root.iter("footnote"):
        if "10b5-1" in (fn.text or "").lower().replace(" ", ""):
            return True
    return False


def _owner_ids(root: ET.Element) -> List[str]:
    """The reporting owners' CIKs on this filing (each a distinct insider). Falls back to the owner
    name when a CIK is absent, so two unnamed owners are still two buyers."""
    out: List[str] = []
    for ro in root.iter("reportingOwner"):
        cik = _text(ro, "reportingOwnerId", "rptOwnerCik")
        name = _text(ro, "reportingOwnerId", "rptOwnerName")
        out.append(cik or ("name:" + name.upper()) if (cik or name) else "")
    return [o for o in out if o]


def transactions(body: bytes) -> Dict:
    """Parse one Form 4/4A XML into its issuer symbol, reporting owners, 10b5-1 flag and the
    non-derivative transactions (the derivative table is ignored). Each transaction is
    ``{code, acquired, date, shares, price, usd, security}``; ``usd`` is None when no price."""
    root = _safe_fromstring(body)
    owners = _owner_ids(root)
    plan = _is_10b5_1(root)
    issuer = _text(root, "issuer", "issuerTradingSymbol").upper()
    issuer_cik = _text(root, "issuer", "issuerCik")
    txns: List[Dict] = []
    nd = root.find("nonDerivativeTable")
    for t in (nd.iter("nonDerivativeTransaction") if nd is not None else ()):
        coding = t.find("transactionCoding")
        code = _text(coding, "transactionCode") if coding is not None else ""
        if code not in (BUY_CODE, SELL_CODE):
            continue
        amounts = t.find("transactionAmounts")
        ad = _text(amounts, "transactionAcquiredDisposedCode") if amounts is not None else ""
        shares = _num(_text(amounts, "transactionShares")) if amounts is not None else None
        price = _num(_text(amounts, "transactionPricePerShare")) if amounts is not None else None
        date = _text(t, "transactionDate")[:10]
        usd = (shares * price) if (shares and price and price > 0) else None
        txns.append({"code": code, "acquired": ad == "A", "date": date,
                     "shares": shares, "price": price, "usd": usd,
                     "security": _text(t, "securityTitle")})
    return {"symbol": issuer, "issuer_cik": issuer_cik, "owners": owners, "plan_10b5_1": plan,
            "transactions": txns}


# ------------------------------------------------------------------ submissions -> Form 4 accessions

def _form4_accessions(cik: str, contact: str) -> List[Dict]:
    """The most recent Form 4/4A filings for a company from the submissions feed: each
    ``{accession, accepted_utc, doc, form}``, newest first, capped at :data:`MAX_FORM4`."""
    body = polite.get(sec_edgar._SUBMISSIONS.format(cik=cik), source=SOURCE, allow_hosts=[DATA_HOST],
                      headers={"User-Agent": _user_agent(contact), "Accept": "application/json"},
                      bucket=sec_edgar._bucket, max_bytes=sec_edgar.MAX_BYTES)
    import json
    try:
        sub = json.loads(body)
    except (ValueError, RecursionError):
        raise polite.SourceError("the SEC filings answer was not valid JSON") from None
    recent = ((sub.get("filings") or {}).get("recent") or {})
    forms = recent.get("form") or []
    accepted = recent.get("acceptanceDateTime") or []
    accession = recent.get("accessionNumber") or []
    primary = recent.get("primaryDocument") or []
    out: List[Dict] = []
    for i in range(len(forms)):
        form = (forms[i] or "").strip()
        if form not in ("4", "4/A"):
            continue
        out.append({"form": form,
                    "accession": (accession[i] if i < len(accession) else "").strip(),
                    "accepted_utc": sec_edgar._utc(accepted[i] if i < len(accepted) else ""),
                    "doc": _raw_doc(primary[i] if i < len(primary) else "")})
        if len(out) >= MAX_FORM4:
            break
    return out


def _raw_doc(primary: str) -> str:
    """The raw XML document name for a Form 4 from its ``primaryDocument``. EDGAR often lists a
    styled view like ``xslF345X05/wk-form4.xml``; the raw XML is the last path segment."""
    primary = (primary or "").strip()
    return primary.rsplit("/", 1)[-1] if primary else ""


def _xml_url(cik: str, accession: str, doc: str) -> str:
    acc = re.sub(r"[^0-9]", "", accession or "")
    return f"https://{ARCHIVE_HOST}/Archives/edgar/data/{int(cik)}/{acc}/{doc}"


# ------------------------------------------------------------------ the purchase events for a symbol

def _dedup_key(owner: str, t: Dict) -> Tuple:
    return (owner, t["date"], t["code"], t["shares"], t["price"], t["security"])


def purchase_events(symbol: str, contact: str, cli: bool = False, timeout: float = 20.0,
                    deadline: Optional[float] = None, accessions: Optional[Dict] = None) -> Dict:
    """Open-market purchase events for a US stock, oldest-known first, each
    ``{known_at_ms, date, usd, shares, owners, plan_10b5_1}``, de-duplicated across 4 and 4/A by the
    earliest acceptance. Also returns the sell events on their own. For a non-US-stock market,
    ``matched: False`` and no request made. ``known_at_ms`` is the filing's acceptance time, the
    no-look-ahead gate.

    Each Form 4 XML is checked by **issuer CIK** against the company asked for, so a filing in the
    company's submissions where it is the *owner* of another issuer's shares is skipped, not counted.
    Parsed filings are cached by accession in ``accessions`` (passed in and returned), so a later run
    re-fetches only what is new; ``timeout`` bounds each request and ``deadline`` (a ``time.monotonic``
    value) stops starting new XML fetches, returning what is on hand with ``partial: True``.

    Makes network requests (submissions plus each uncached Form 4 XML); callers in the trading loop
    go through :mod:`dashboard.inputs`, which refreshes off the loop and never blocks. Raises
    :class:`polite.SourceError` on a refusal or server fault while fetching."""
    sym = sec_edgar.normalize_symbol(symbol)
    cik = sec_edgar.cik_for(symbol, contact, cli=cli)
    acc_cache: Dict[str, Dict] = dict(accessions or {})
    if cik is None:
        return {"symbol": sym, "matched": False, "buys": [], "sells": [], "accessions": acc_cache,
                "says": f"No insider data for this market: {sym or symbol!r} is not a US stock on EDGAR."}
    cik_int = int(cik)
    filings = _form4_accessions(cik, contact)
    buys: Dict[Tuple, Dict] = {}
    sells: Dict[Tuple, Dict] = {}
    coverage_start: Optional[int] = None   # earliest matching Form 4 we actually examined
    partial = False
    for f in filings:
        known = _accepted_ms(f["accepted_utc"])
        if known is None or not f["doc"]:
            continue
        acc = re.sub(r"[^0-9]", "", f["accession"] or "")
        parsed = acc_cache.get(acc)
        if parsed is None:
            if deadline is not None and time.monotonic() > deadline:
                partial = True
                break
            body = polite.get(_xml_url(cik, f["accession"], f["doc"]), source=SOURCE,
                              allow_hosts=[ARCHIVE_HOST],
                              headers={"User-Agent": _user_agent(contact), "Accept": "application/xml"},
                              bucket=sec_edgar._bucket, max_bytes=MAX_XML_BYTES, timeout=timeout)
            parsed = transactions(body)
            acc_cache[acc] = parsed
        if not _issuer_matches(parsed.get("issuer_cik"), cik_int):
            continue                              # the company is the owner here, not the issuer
        coverage_start = known if coverage_start is None else min(coverage_start, known)
        owners = parsed["owners"] or [""]
        for t in parsed["transactions"]:
            bucket = buys if (t["code"] == BUY_CODE and t["acquired"]) else (
                sells if (t["code"] == SELL_CODE and not t["acquired"]) else None)
            if bucket is None:
                continue
            key = _dedup_key(owners[0], t)
            ev = {"known_at_ms": known, "date": t["date"], "usd": t["usd"], "shares": t["shares"],
                  "owners": owners, "plan_10b5_1": parsed["plan_10b5_1"]}
            prev = bucket.get(key)
            if prev is None or known < prev["known_at_ms"]:   # earliest disclosure wins
                bucket[key] = ev
    buy_list = sorted(buys.values(), key=lambda e: e["known_at_ms"])
    sell_list = sorted(sells.values(), key=lambda e: e["known_at_ms"])
    return {"symbol": sym, "matched": True, "cik": cik, "buys": buy_list, "sells": sell_list,
            "coverage_start_ms": coverage_start, "accessions": acc_cache, "partial": partial,
            "says": f"{len(buy_list)} open-market purchase(s) found across {len(filings)} Form 4 filings."}


def _issuer_matches(issuer_cik: str, want_cik_int: int) -> bool:
    """Whether a Form 4's issuer CIK is the company asked for. An absent issuer CIK is treated as not
    matching, so a filing that cannot be confirmed is left out rather than wrongly counted."""
    try:
        return int(issuer_cik) == want_cik_int
    except (TypeError, ValueError):
        return False


def _accepted_ms(accepted_utc: str) -> Optional[int]:
    """Epoch ms for an acceptance timestamp like ``2026-12-20T21:05:00``/``...Z``, or None."""
    import datetime as _dt
    s = (accepted_utc or "").strip().rstrip("Z")
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", s):
        return None
    try:
        d = _dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=_dt.timezone.utc)
    except ValueError:
        return None
    return int(d.timestamp() * 1000)


# ------------------------------------------------------------------ the CLI summary

def insider_summary(symbol: str, contact: str, days: int = 90, cli: bool = False) -> Dict:
    """A plain-words summary for ``opentradingagents insiders SYMBOL``: dollars bought and distinct
    buyers over the trailing ``days`` (open-market purchases only), the sells shown separately, and
    each recent purchase with its disclosure time. Acceptance time, never the trade date, decides
    what counts as within the window."""
    import time as _time
    res = purchase_events(symbol, contact, cli=cli)
    if not res.get("matched"):
        return {"symbol": res["symbol"], "matched": False, "says": res["says"]}
    now_ms = int(_time.time() * 1000)
    cut = now_ms - max(1, int(days)) * 86_400_000
    win_buys = [e for e in res["buys"] if e["known_at_ms"] >= cut]
    usd = sum(e["usd"] for e in win_buys if e["usd"])
    buyers = {o for e in win_buys for o in e["owners"]}
    win_sells = [e for e in res["sells"] if e["known_at_ms"] >= cut]
    sell_usd = sum(e["usd"] for e in win_sells if e["usd"])
    return {
        "symbol": res["symbol"], "matched": True, "cik": res["cik"], "days": int(days),
        "buy_usd": round(usd, 2), "distinct_buyers": len(buyers), "buys": len(win_buys),
        "sell_usd": round(sell_usd, 2), "sells": len(win_sells),
        "recent": [{"date": e["date"], "known_utc": _ms_utc(e["known_at_ms"]),
                    "usd": round(e["usd"], 2) if e["usd"] else None, "shares": e["shares"],
                    "plan_10b5_1": e["plan_10b5_1"]} for e in win_buys[-12:][::-1]],
        "note": "Open-market purchases only (code P, acquired); sales are shown apart, never mixed "
                "in. Disclosure time, not the trade date, decides the window. No claim is made that "
                "insider buying predicts returns.",
        "says": (f"{len(buyers)} insider(s) bought about ${usd:,.0f} of {res['symbol']} in the last "
                 f"{int(days)} days ({len(win_buys)} purchase(s)); {len(win_sells)} sale(s)."
                 if win_buys else f"No open-market insider purchases of {res['symbol']} in the last "
                 f"{int(days)} days."),
    }


def _ms_utc(ms: int) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test(contact: str) -> Dict:
    """One small request to prove the contact works: fetch the SEC ticker list (the same cheap call
    SEC EDGAR tests with). The Form 4 XML fetches happen only when a strategy or the CLI asks."""
    tk = sec_edgar._tickers(contact, force=True)
    return {"ok": True, "tickers": len(tk), "source": "sec-insiders"}
