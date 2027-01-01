"""SEC Form 13F big-fund holdings, from the SEC's quarterly Form 13F data sets (the "Big fund
holdings" data source).

Free, no key. Investment managers with more than 100 million US dollars in listed US securities
report their long holdings each quarter on Form 13F, at the latest 45 days after the quarter ends.
The SEC publishes every filing of a three-month filing window as one data set (a zip of
tab-delimited files, now 75 to 105 MB each). This source reads those data sets and keeps, per
security, only small aggregates: how many managers held it, and how many shares they held.

What is counted, and what is not:

* **Holdings reports only.** 13F-HR and 13F-HR/A. A notice (13F-NT, or REPORTTYPE "13F NOTICE")
  carries no holdings and is skipped.
* **Shares only.** A PUTCALL row (an option) is left out, and so is a PRN row (a principal amount,
  that is a bond, not shares).
* **Amendments, only from when they were known.** Inside one data set, filings for a manager and a
  quarter are applied in filing order: a restatement (or a second original) replaces what came
  before; a "new holdings" amendment adds to it. A quarter's numbers are taken from the data set of
  the window its deadline falls in (the primary window) and are never changed afterwards: an
  amendment for that quarter filed in a LATER window is counted in ``late`` and left out, so a
  number never moves after it is first known, and the backtest and live use the same number.
* **Each manager once.** Holders are distinct filer CIKs. A manager that filed twice for one
  quarter is counted once. A position a parent and its own subsidiary both report is counted
  twice; Form 13F gives no reliable way to tell.
* **Value units.** VALUE is in dollars in filings made from 3 January 2023, and in thousands of
  dollars before; both are kept in dollars here.
* **Shorts are not reported** on Form 13F, so this is long holdings only.

THE TIMING RULE (the most important one). A quarter's numbers are known only once the data set
that holds them was POSTED, never at the quarter end and never at a filing date. The SEC gives no
posting date per file ("Publication is intended to follow closely after the 13F due dates"), so a
conservative stated lag is used: a data set is known :data:`POSTED_LAG_DAYS` full days after the
last day of its filing window. Live, a data set is also never known before this computer first
downloaded it (``first_seen``), the later of the two. ``inputs.py`` windows on that time.

CUSIP to ticker. 13F lists CUSIPs, not tickers, and there is no official map. The SEC's
fails-to-deliver files carry both CUSIP and SYMBOL (pipe delimited: SETTLEMENT DATE, CUSIP,
SYMBOL, QUANTITY (FAILS), DESCRIPTION, PRICE, per the SEC's own fails-to-deliver page), so the map
is built from those on the user's machine, never shipped in the repo. A ticker whose CUSIP is not
in them, or is in them with a conflict, is "unknown"; nothing is guessed from a similar name. The
user may also give a CUSIP themselves (``funds TICKER --cusip``), which is kept and shown.

Size discipline. Each zip is streamed to disk, read member by member, and deleted at once; only
the small per-security aggregates (and, for the stocks asked for, each holder's shares) are kept.
Free space is checked before each download, the default is a few quarters, and asking for more
states the total download size first.

The SEC needs a contact in the ``User-Agent``; the user types their own on the Data page, shared
with SEC EDGAR, and it is sent only to the SEC. Without the source on and a contact set, nothing
is fetched. All fetched text is data: manager and issuer names are cleaned and length-bounded.
"""
import csv
import datetime as _dt
import io
import json
import os
import re
import time
import zipfile
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .. import state
from . import polite, sec_edgar

SOURCE = "sec-13f"                       # registry id and back-off key; shares SEC EDGAR's contact
HOST = sec_edgar.TICKER_HOST             # www.sec.gov serves the pages and the zips
LIST_URL = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
FTD_LIST_URL = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
DOC_URL = "https://www.sec.gov/files/form_13f_readme.pdf"
POSTED_LAG_DAYS = 30                     # a data set is known this many full days after its window
DOLLARS_FROM = "2023-01-03"              # VALUE is in dollars from this filing date, thousands before
DEFAULT_QUARTERS = 2                     # the current and the previous quarter: enough for a change
MAX_QUARTERS = 12
GUESS_MB = 110.0                         # a data set's size when the page does not say it
MAX_ZIP_BYTES = 250_000_000
MAX_PAGE_BYTES = 3_000_000
MAX_FTD_BYTES = 20_000_000
FTD_FILES = 6                            # about three months of fails-to-deliver files
MAX_FOCUS = 10                           # stocks whose holders are kept one by one, per build
MAX_FOCUS_HOLDERS = 20_000
MAX_NAME = 80
_CUSIP_RE = re.compile(r"^[0-9A-Z]{9}$")
_TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
_MONTHS = {m: i + 1 for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}
#: A split (or a reverse split) moves the price per share a lot between two quarters. When the
#: implied price per share moves outside this band, a split cannot be ruled out and the shares
#: change is unknown; the holder count is not affected by a split.
SPLIT_PRICE_BAND = (0.6, 1.67)

DIR = "13f"                              # under the OTA home: windows/, focus/, tickers.json


def _bucket():
    return sec_edgar._bucket             # one shared pace for every SEC host request


def _headers(contact: str) -> Dict[str, str]:
    return {"User-Agent": sec_edgar._user_agent(contact), "Accept": "*/*"}


def _home():
    return state.home() / DIR


# ------------------------------------------------------------------ small text helpers

def clean_name(s, limit: int = MAX_NAME) -> str:
    """Untrusted text from a filing, made safe to show: printable characters only, spaces
    collapsed, length-bounded. Never interpreted."""
    s = "".join(ch if ch.isprintable() else " " for ch in str(s or ""))
    return " ".join(s.split())[:limit]


def _date(s: str) -> Optional[str]:
    """``DD-MON-YYYY`` (the data sets' format) or ``YYYY-MM-DD`` to ISO, else None."""
    s = str(s or "").strip().upper()
    m = re.match(r"^(\d{1,2})-([A-Z]{3})-(\d{4})$", s)
    try:
        if m and m.group(2) in _MONTHS:
            return _dt.date(int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1))).isoformat()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            return _dt.date.fromisoformat(s).isoformat()
    except ValueError:
        return None
    return None


def _ms(day: str) -> int:
    d = _dt.date.fromisoformat(day)
    return int(_dt.datetime(d.year, d.month, d.day, tzinfo=_dt.timezone.utc).timestamp() * 1000)


def _quarter_end_before(d: "_dt.date") -> "_dt.date":
    """The last quarter end on or before ``d``."""
    for m in (12, 9, 6, 3):
        qe = _dt.date(d.year, m, 31 if m in (3, 12) else 30)
        if qe <= d:
            return qe
    return _dt.date(d.year - 1, 12, 31)


def previous_quarter(period: str) -> str:
    d = _dt.date.fromisoformat(period)
    return _quarter_end_before(d - _dt.timedelta(days=1)).isoformat()


# ------------------------------------------------------------------ the data sets and their timing

def window_from_name(name: str) -> Optional[Dict]:
    """A data set's filing window from its file name: ``01sep2026-30nov2026_form13f.zip`` (since
    2024) or ``2013q2_form13f.zip`` (calendar quarters before). None for anything else."""
    base = name.rsplit("/", 1)[-1].lower()
    m = re.match(r"^(\d{2})([a-z]{3})(\d{4})-(\d{2})([a-z]{3})(\d{4})_form13f\.zip$", base)
    if m:
        a = _date(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")
        b = _date(f"{m.group(4)}-{m.group(5)}-{m.group(6)}")
        if a and b and a <= b:
            return {"id": f"{a}_{b}", "start": a, "end": b, "file": base}
        return None
    m = re.match(r"^(\d{4})q([1-4])_form13f\.zip$", base)
    if m:
        y, q = int(m.group(1)), int(m.group(2))
        start = _dt.date(y, 3 * q - 2, 1)
        end = _dt.date(y, 3 * q, 31 if q in (1, 4) else 30)
        return {"id": f"{start}_{end}", "start": start.isoformat(), "end": end.isoformat(), "file": base}
    return None


def primary_period(window: Dict) -> str:
    """The quarter whose 45-day deadline falls inside the window: the quarter this data set is the
    first full report of. Dec-Feb holds 31 Dec (due 14 Feb); a calendar Q1 window does too."""
    end = _dt.date.fromisoformat(window["end"])
    start = _dt.date.fromisoformat(window["start"])
    qe = _quarter_end_before(end)
    while qe + _dt.timedelta(days=45) > end or qe + _dt.timedelta(days=45) < start:
        qe = _quarter_end_before(qe - _dt.timedelta(days=1))
        if qe.year < 2000:
            break
    return qe.isoformat()


def known_at_ms(window: Dict) -> int:
    """When a data set may be used, never early: :data:`POSTED_LAG_DAYS` full days after the last
    day of its filing window, at 00:00 UTC."""
    end = _dt.date.fromisoformat(window["end"])
    return _ms((end + _dt.timedelta(days=POSTED_LAG_DAYS + 1)).isoformat())


def parse_listing(html: str) -> List[Dict]:
    """The data sets on the SEC's 13F data sets page: link, window, primary quarter, size in MB if
    the page shows it, and when it is treated as known. Newest window first."""
    out, seen = [], set()
    for m in re.finditer(r'href="(/files/[A-Za-z0-9_./\-]+_form13f\.zip)"', html or ""):
        path = m.group(1)
        w = window_from_name(path)
        if not w or w["id"] in seen or ".." in path:
            continue
        seen.add(w["id"])
        near = html[m.end(): m.end() + 400]
        size = re.search(r"\(\s*([\d.]+)\s*MB\s*\)", near)
        mb = float(size.group(1)) if size else None
        out.append({**w, "url": f"https://{HOST}{path}", "size_mb": mb,
                    "period": primary_period(w), "known_at_ms": known_at_ms(w)})
    out.sort(key=lambda w: w["end"], reverse=True)
    return out


def list_windows(contact: str) -> List[Dict]:
    """Read the SEC's 13F data sets page (one small request) and list the data sets on it."""
    body = polite.get(LIST_URL, source=SOURCE, allow_hosts=[HOST], headers=_headers(contact),
                      bucket=_bucket(), max_bytes=MAX_PAGE_BYTES)
    rows = parse_listing(body.decode("utf-8", errors="replace"))
    if not rows:
        raise polite.SourceError("the SEC 13F data sets page listed no data sets; its layout may "
                                 "have changed")
    return rows


def plan(windows: List[Dict], quarters: int, now_ms: Optional[int] = None) -> Dict:
    """Which data sets a build of ``quarters`` quarters downloads (the newest ones already known by
    the timing rule), their total size, and whether they are already built here."""
    quarters = max(1, min(int(quarters), MAX_QUARTERS))
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    usable = [w for w in windows if w["known_at_ms"] <= now_ms][:quarters]
    built = set(built_ids())
    todo = [w for w in usable if w["id"] not in built]
    mb = sum((w.get("size_mb") or GUESS_MB) for w in todo)
    return {"quarters": quarters, "windows": usable, "to_download": todo,
            "download_mb": round(mb, 1), "size_known": all(w.get("size_mb") for w in todo),
            "already_built": [w["id"] for w in usable if w["id"] in built],
            "waiting": [w["id"] for w in windows if w["known_at_ms"] > now_ms],
            "says": (f"{len(todo)} data set(s) to download, about {mb:.0f} MB in all, each deleted "
                     f"as soon as it is read; {len(usable) - len(todo)} already built here."
                     if todo else "Everything asked for is already built here.")}


def plan_for(symbol: str, quarters: int, windows: List[Dict]) -> Dict:
    """What ``funds SYMBOL --build`` would download: new quarters, plus built quarters read again
    because this stock's holders were not kept for them."""
    p = plan(windows, quarters)
    sym = sec_edgar.normalize_symbol(symbol)
    refocus = []
    for w in (p["windows"] if cusips_for(sym)["cusips"] else []):   # holders kept only for a mapped stock
        old = load_window(w["id"])
        if old and sym not in (old.get("focus") or {}):
            refocus.append(w)
    mb = p["download_mb"] + sum((w.get("size_mb") or GUESS_MB) for w in refocus)
    return {**p, "read_again_for_holders": [w["id"] for w in refocus], "download_mb": round(mb, 1),
            "says": (f"This downloads about {mb:.0f} MB in {len(p['to_download']) + len(refocus)} data "
                     f"set(s), one at a time, each deleted as soon as it is read." if mb else
                     "Nothing to download: everything asked for is built here.")}


# ------------------------------------------------------------------ reading one data set (a zip)

def _member(zf: zipfile.ZipFile, stem: str) -> Optional[str]:
    for n in zf.namelist():
        base = n.rsplit("/", 1)[-1]
        if base.upper().split(".")[0] == stem:
            return n
    return None


def _rows(zf: zipfile.ZipFile, stem: str) -> Iterable[Dict[str, str]]:
    """Each row of one tab-delimited member as a dict keyed by the upper-case header, streamed."""
    name = _member(zf, stem)
    if name is None:
        raise polite.SourceError(f"the 13F data set has no {stem} file")
    with zf.open(name) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        reader = csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = None
        for row in reader:
            if header is None:
                header = [h.strip().upper() for h in row]
                continue
            if not row:
                continue
            yield {header[i]: row[i] for i in range(min(len(header), len(row)))}


def _int(s) -> Optional[int]:
    try:
        v = float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    return int(round(v))


def read_window(zip_path: str, window: Dict, focus: Optional[Dict[str, Set[str]]] = None) -> Dict:
    """Read one data set into small aggregates for its primary quarter.

    ``focus`` maps a ticker to its CUSIPs: for those, each holder's shares and value are kept too
    (for the biggest buyers and sellers). Returns ``{"window", "period", "agg": {cusip: [holders,
    shares, value_usd]}, "names": {cusip: issuer}, "focus": {ticker: {cik: [shares, value_usd]}},
    "managers": {cik: name}, "counts": {...}, "late": {period: {...}}}``."""
    period = primary_period(window)
    focus = {t: {c.upper() for c in cs} for t, cs in (focus or {}).items()}
    focus_by_cusip: Dict[str, str] = {c: t for t, cs in focus.items() for c in cs}
    counts = {"filings": 0, "notices": 0, "restatements": 0, "new_holdings": 0,
              "duplicate_originals": 0, "unclear_amendments": 0, "put_call_rows": 0, "prn_rows": 0,
              "bad_rows": 0, "rows_used": 0, "other_period_filings": 0}
    late: Dict[str, Dict[str, int]] = {}
    with zipfile.ZipFile(zip_path) as zf:
        subs: Dict[str, Dict] = {}
        for r in _rows(zf, "SUBMISSION"):
            acc = (r.get("ACCESSION_NUMBER") or "").strip()
            kind = (r.get("SUBMISSIONTYPE") or "").strip().upper()
            filed, per = _date(r.get("FILING_DATE")), _date(r.get("PERIODOFREPORT"))
            cik = _int(r.get("CIK"))
            if not acc or not filed or not per or cik is None:
                counts["bad_rows"] += 1
                continue
            subs[acc] = {"kind": kind, "filed": filed, "period": per, "cik": cik}
        cover: Dict[str, Dict] = {}
        for r in _rows(zf, "COVERPAGE"):
            acc = (r.get("ACCESSION_NUMBER") or "").strip()
            if acc in subs:
                cover[acc] = {"amend": (r.get("ISAMENDMENT") or "").strip().upper() in ("Y", "YES", "TRUE", "1"),
                              "atype": (r.get("AMENDMENTTYPE") or "").strip().upper(),
                              "rtype": (r.get("REPORTTYPE") or "").strip().upper(),
                              "name": clean_name(r.get("FILINGMANAGER_NAME"))}
        # Which filings make up each manager's holdings for the primary quarter, in filing order.
        by_mgr: Dict[int, List[Tuple[str, str, str]]] = {}
        for acc, s in subs.items():
            cv = cover.get(acc, {})
            if s["kind"].startswith("13F-NT") or "NOTICE" in cv.get("rtype", ""):
                counts["notices"] += 1
                continue
            if not s["kind"].startswith("13F-HR"):
                continue
            is_amend = s["kind"].endswith("/A") or cv.get("amend")
            atype = cv.get("atype", "")
            if not is_amend:
                step = "original"
            elif "RESTATE" in atype:
                step = "restatement"
            elif "NEW" in atype:
                step = "new_holdings"
            else:
                step = "unclear"
            if s["period"] != period:
                counts["other_period_filings"] += 1
                one = late.setdefault(s["period"], {"filings": 0, "restatements": 0, "new_holdings": 0})
                one["filings"] += 1
                if step == "restatement":
                    one["restatements"] += 1
                elif step == "new_holdings":
                    one["new_holdings"] += 1
                continue
            by_mgr.setdefault(s["cik"], []).append((s["filed"], acc, step))
        chosen: Dict[str, int] = {}                     # accession -> cik
        managers: Dict[int, str] = {}
        for cik, steps in by_mgr.items():
            keep: List[str] = []
            for _filed, acc, step in sorted(steps):
                if step == "unclear":
                    counts["unclear_amendments"] += 1   # neither replace nor add: left out, counted
                    continue
                if step == "new_holdings":
                    counts["new_holdings"] += 1
                    keep.append(acc)
                    continue
                if step == "restatement":
                    counts["restatements"] += 1
                elif keep:
                    counts["duplicate_originals"] += 1  # a second original replaces the first
                keep = [acc]
            for acc in keep:
                chosen[acc] = cik
                counts["filings"] += 1
            if keep:
                managers[cik] = cover.get(keep[-1], {}).get("name") or ""
        dollars = {acc: subs[acc]["filed"] >= DOLLARS_FROM for acc in chosen}
        holders: Dict[str, Set[int]] = {}
        shares: Dict[str, int] = {}
        value: Dict[str, float] = {}
        names: Dict[str, str] = {}
        focus_rows: Dict[str, Dict[int, List[float]]] = {t: {} for t in focus}
        for r in _rows(zf, "INFOTABLE"):
            acc = (r.get("ACCESSION_NUMBER") or "").strip()
            cik = chosen.get(acc)
            if cik is None:
                continue
            if (r.get("PUTCALL") or "").strip():
                counts["put_call_rows"] += 1
                continue
            if (r.get("SSHPRNAMTTYPE") or "").strip().upper() != "SH":
                counts["prn_rows"] += 1
                continue
            cusip = (r.get("CUSIP") or "").strip().upper()
            n, v = _int(r.get("SSHPRNAMT")), _int(r.get("VALUE"))
            if not _CUSIP_RE.match(cusip) or n is None or n < 0 or v is None or v < 0:
                counts["bad_rows"] += 1
                continue
            usd = float(v) if dollars[acc] else float(v) * 1000.0
            counts["rows_used"] += 1
            holders.setdefault(cusip, set()).add(cik)
            shares[cusip] = shares.get(cusip, 0) + n
            value[cusip] = value.get(cusip, 0.0) + usd
            if cusip not in names:
                names[cusip] = clean_name(r.get("NAMEOFISSUER"), 60)
            t = focus_by_cusip.get(cusip)
            if t is not None and (cik in focus_rows[t] or len(focus_rows[t]) < MAX_FOCUS_HOLDERS):
                cur = focus_rows[t].setdefault(cik, [0, 0.0])
                cur[0] += n
                cur[1] += usd
    agg = {c: [len(h), shares[c], round(value[c], 2)] for c, h in holders.items()}
    used = {cik for rows in focus_rows.values() for cik in rows}
    return {"window": {k: window[k] for k in ("id", "start", "end") if k in window},
            "period": period, "known_at_ms": known_at_ms(window),
            "agg": agg, "names": names,
            "focus": {t: {str(cik): [v[0], round(v[1], 2)] for cik, v in rows.items()}
                      for t, rows in focus_rows.items()},
            "focus_cusips": {t: sorted(cs) for t, cs in focus.items()},
            "managers": {str(c): managers.get(c, "") for c in used},
            "counts": counts, "late": late}


# ------------------------------------------------------------------ the local store

def _wpath(window_id: str):
    return _home() / "windows" / f"{window_id}.json"


def built_ids() -> List[str]:
    d = _home() / "windows"
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.glob("*.json"))


def save_window(res: Dict, first_seen_ms: Optional[int] = None) -> None:
    """Keep one window's aggregates (one small JSON file, written in one step). ``first_seen_ms``
    is when this computer first had it; a rebuild keeps the earlier first-seen time."""
    p = _wpath(res["window"]["id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    old = load_window(res["window"]["id"])
    seen = first_seen_ms if first_seen_ms is not None else int(time.time() * 1000)
    if old and old.get("first_seen_ms"):
        seen = min(seen, int(old["first_seen_ms"]))
        # focus holders built earlier for other stocks are kept
        for t, rows in (old.get("focus") or {}).items():
            res["focus"].setdefault(t, rows)
            res["focus_cusips"].setdefault(t, (old.get("focus_cusips") or {}).get(t, []))
        res["managers"] = {**(old.get("managers") or {}), **res["managers"]}
    res["first_seen_ms"] = seen
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(res, separators=(",", ":")))
    tmp.replace(p)


def load_window(window_id: str) -> Optional[Dict]:
    try:
        return json.loads(_wpath(window_id).read_text())
    except (OSError, ValueError):
        return None


def windows_built() -> List[Dict]:
    """Every built window, oldest quarter first."""
    out = [w for w in (load_window(i) for i in built_ids()) if w and w.get("period")]
    return sorted(out, key=lambda w: w["period"])


def build(contact: str, quarters: int = DEFAULT_QUARTERS, focus: Optional[Dict[str, Set[str]]] = None,
          windows: Optional[List[Dict]] = None, rebuild_focus: bool = False, log=None) -> Dict:
    """Download and read the newest ``quarters`` data sets one at a time, keeping only the
    aggregates and deleting each zip at once. Already-built windows are skipped unless a focus
    stock is new to them (``rebuild_focus``). Returns what was built and what was skipped."""
    focus = dict(list((focus or {}).items())[:MAX_FOCUS])
    windows = windows if windows is not None else list_windows(contact)
    p = plan(windows, quarters)
    todo = list(p["to_download"])
    if rebuild_focus and focus:
        for w in p["windows"]:
            old = load_window(w["id"])
            if old and any(t not in (old.get("focus") or {}) for t in focus) and w not in todo:
                todo.append(w)
    done, failed = [], []
    tmpdir = _home() / "download"
    for w in todo:
        zpath = str(tmpdir / w["file"])
        try:
            expect = int((w.get("size_mb") or GUESS_MB) * 1e6)
            polite.download(w["url"], zpath, source=SOURCE, allow_hosts=[HOST], headers=_headers(contact),
                            bucket=_bucket(), max_bytes=MAX_ZIP_BYTES, expect_bytes=expect, timeout=120.0)
            res = read_window(zpath, w, focus)
            save_window(res)
            done.append(w["id"])
            if log:
                log(f"built {w['id']}")
        except (polite.SourceError, zipfile.BadZipFile, OSError, ValueError) as e:
            failed.append({"window": w["id"], "error": str(e)[:200]})
            if isinstance(e, polite.SourceError) and "slow down" in str(e):
                break
        finally:
            try:
                os.remove(zpath)                       # the zip never stays on disk
            except OSError:
                pass
    return {"built": done, "failed": failed, "plan": p}


def failed_says(res: Dict) -> str:
    """One plain line on the data sets a build could not read, or ''."""
    bad = res.get("failed") or []
    if not bad:
        return ""
    n = len(bad) + len(res.get("built") or [])
    return (f"{len(bad)} of {n} data set(s) could not be read ({bad[0]['error']}). What was read is kept; "
            f"build again to get the rest.")


# ------------------------------------------------------------------ CUSIP <-> ticker (fails-to-deliver)

def parse_ftd_listing(html: str) -> List[str]:
    """The fails-to-deliver zip links on the SEC page, newest first."""
    links = sorted(set(re.findall(r'href="(/files/data/fails-deliver-data/cnsfails\d{6}[ab]\.zip)"',
                                  html or "")), reverse=True)
    return [f"https://{HOST}{p}" for p in links]


def read_ftd(text: str) -> List[Tuple[str, str, str, str]]:
    """``(settlement date, cusip, symbol, description)`` rows of one fails-to-deliver file (pipe
    delimited, header first). Malformed rows are skipped."""
    out = []
    reader = csv.reader(io.StringIO(text), delimiter="|", quoting=csv.QUOTE_NONE)
    header = None
    for row in reader:
        if header is None:
            header = [h.strip().upper() for h in row]
            continue
        rec = {header[i]: row[i].strip() for i in range(min(len(header), len(row)))}
        cusip = rec.get("CUSIP", "").upper()
        sym = rec.get("SYMBOL", "").upper()
        day = rec.get("SETTLEMENT DATE", "")
        if _CUSIP_RE.match(cusip) and _TICKER_RE.match(sym) and re.match(r"^\d{8}$", day):
            out.append((day, cusip, sym, clean_name(rec.get("DESCRIPTION"), 60)))
    return out


def ticker_map_from(rows: Iterable[Tuple[str, str, str, str]]) -> Dict:
    """The CUSIP to ticker map, with conflicts set aside. A CUSIP seen with two symbols, or a symbol
    seen on two CUSIPs on the same settlement date, is a conflict: those are "unknown", never
    guessed. A symbol seen on two CUSIPs on different dates keeps both (a CUSIP change), newest
    first."""
    by_cusip: Dict[str, Set[str]] = {}
    sym_days: Dict[str, Dict[str, Set[str]]] = {}
    last: Dict[Tuple[str, str], str] = {}
    names: Dict[str, str] = {}
    for day, cusip, sym, desc in rows:
        by_cusip.setdefault(cusip, set()).add(sym)
        sym_days.setdefault(sym, {}).setdefault(day, set()).add(cusip)
        if day >= last.get((sym, cusip), ""):
            last[(sym, cusip)] = day
            names[cusip] = desc
    bad_cusips = {c for c, s in by_cusip.items() if len(s) > 1}
    tickers: Dict[str, List[str]] = {}
    conflicts: Dict[str, str] = {}
    for sym, days in sym_days.items():
        if any(len(cs) > 1 for cs in days.values()):
            conflicts[sym] = "two CUSIPs on one settlement date"
            continue
        cs = {c for v in days.values() for c in v}
        if cs & bad_cusips:
            conflicts[sym] = "its CUSIP also appears under another symbol"
            continue
        tickers[sym] = sorted(cs, key=lambda c: last[(sym, c)], reverse=True)
    return {"tickers": tickers, "conflicts": conflicts,
            "names": {c: names[c] for cs in tickers.values() for c in cs}}


def _map_path():
    return _home() / "tickers.json"


def load_map() -> Dict:
    try:
        got = json.loads(_map_path().read_text())
        if isinstance(got, dict) and isinstance(got.get("tickers"), dict):
            got.setdefault("manual", {})
            return got
    except (OSError, ValueError):
        pass
    return {"tickers": {}, "conflicts": {}, "names": {}, "manual": {}, "built_at": None, "files": []}


def _save_map(m: Dict) -> None:
    p = _map_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(m, separators=(",", ":")))
    tmp.replace(p)


def build_map(contact: str, files: int = FTD_FILES) -> Dict:
    """Build the CUSIP to ticker map from the newest fails-to-deliver files (about 1 to 2 MB each),
    each read and deleted at once. Keeps any CUSIP the user gave by hand."""
    body = polite.get(FTD_LIST_URL, source=SOURCE, allow_hosts=[HOST], headers=_headers(contact),
                      bucket=_bucket(), max_bytes=MAX_PAGE_BYTES)
    links = parse_ftd_listing(body.decode("utf-8", errors="replace"))[:max(1, min(int(files), 24))]
    if not links:
        raise polite.SourceError("the SEC fails-to-deliver page listed no files; its layout may have changed")
    rows: List[Tuple[str, str, str, str]] = []
    used = []
    tmpdir = _home() / "download"
    for url in links:
        zpath = str(tmpdir / url.rsplit("/", 1)[-1])
        try:
            polite.download(url, zpath, source=SOURCE, allow_hosts=[HOST], headers=_headers(contact),
                            bucket=_bucket(), max_bytes=MAX_FTD_BYTES, expect_bytes=3_000_000)
            with zipfile.ZipFile(zpath) as zf:
                for n in zf.namelist()[:3]:
                    with zf.open(n) as raw:
                        rows.extend(read_ftd(raw.read(MAX_FTD_BYTES * 4).decode("latin-1")))
            used.append(url.rsplit("/", 1)[-1])
        finally:
            try:
                os.remove(zpath)
            except OSError:
                pass
    m = ticker_map_from(rows)
    old = load_map()
    m.update({"manual": old.get("manual", {}), "built_at": int(time.time()), "files": used})
    _save_map(m)
    return {"tickers": len(m["tickers"]), "conflicts": len(m["conflicts"]), "files": used}


def set_manual_cusip(ticker: str, cusip: str) -> Dict:
    """Keep a CUSIP the user typed for a ticker. It wins over the fails-to-deliver map, and every
    answer says it came from the user."""
    t, c = str(ticker or "").strip().upper(), str(cusip or "").strip().upper()
    if not _TICKER_RE.match(t):
        raise ValueError(f"{ticker!r} is not a ticker")
    if not _CUSIP_RE.match(c):
        raise ValueError("a CUSIP is 9 letters and digits, e.g. 123456AB7")
    m = load_map()
    m.setdefault("manual", {})[t] = c
    _save_map(m)
    return {"ticker": t, "cusip": c, "from": "you"}


def cusips_for(ticker: str) -> Dict:
    """``{"cusips": [...], "from": "you" | "fails-to-deliver" | None, "why": str}``."""
    t = sec_edgar.normalize_symbol(ticker)
    m = load_map()
    if t in (m.get("manual") or {}):
        return {"cusips": [m["manual"][t]], "from": "you", "why": "the CUSIP you gave"}
    if t in m.get("tickers", {}):
        return {"cusips": list(m["tickers"][t]), "from": "fails-to-deliver",
                "why": "the SEC fails-to-deliver files list this CUSIP for this ticker"}
    if t in m.get("conflicts", {}):
        return {"cusips": [], "from": None,
                "why": f"unknown: the fails-to-deliver files disagree ({m['conflicts'][t]})"}
    if not m.get("built_at"):
        return {"cusips": [], "from": None, "why": "unknown: the CUSIP map is not built yet"}
    return {"cusips": [], "from": None,
            "why": "unknown: this ticker is not in the fails-to-deliver files read"}


# ------------------------------------------------------------------ per-ticker numbers

def _pick(agg: Dict, cusips: List[str]) -> Tuple[Optional[str], Optional[List], str]:
    """The one CUSIP of a ticker present in a quarter. Two mapped CUSIPs both widely held in the
    same quarter cannot be told apart, so that quarter is unknown."""
    here = [(c, agg[c]) for c in cusips if c in agg]
    if not here:
        return None, None, "not in this quarter's 13F data"
    here.sort(key=lambda x: x[1][0], reverse=True)
    if len(here) > 1 and here[1][1][0] > 0.1 * here[0][1][0]:
        return None, None, "two of its CUSIPs are both widely held this quarter"
    return here[0][0], here[0][1], ""


def split_suspected(prev: List, cur: List) -> bool:
    """True when the implied price per share moved outside :data:`SPLIT_PRICE_BAND` between two
    quarters, so a split (or a reverse split) cannot be ruled out."""
    try:
        p0, p1 = prev[2] / prev[1], cur[2] / cur[1]
    except (ZeroDivisionError, TypeError, IndexError):
        return True
    if p0 <= 0 or p1 <= 0:
        return True
    lo, hi = SPLIT_PRICE_BAND
    return not (lo <= p1 / p0 <= hi)


def series_for(ticker: str, windows: Optional[List[Dict]] = None) -> Dict:
    """Per built quarter for one ticker: ``[{period, known_at_ms, first_seen_ms, fund_holders,
    fund_holders_chg, fund_shares_chg_pct, shares, value_usd, cusip, why}]``, oldest first."""
    mapped = cusips_for(ticker)
    windows = windows_built() if windows is None else windows
    rows = []
    by_period = {w["period"]: w for w in windows}
    for w in windows:
        base = {"period": w["period"], "window": w["window"]["id"], "known_at_ms": w["known_at_ms"],
                "first_seen_ms": w.get("first_seen_ms"), "fund_holders": None,
                "fund_holders_chg": None, "fund_shares_chg_pct": None}
        if not mapped["cusips"]:
            rows.append({**base, "why": mapped["why"]})
            continue
        c, cur, why = _pick(w.get("agg") or {}, mapped["cusips"])
        if cur is None:
            rows.append({**base, "why": why})
            continue
        out = {**base, "cusip": c, "fund_holders": cur[0], "shares": cur[1], "value_usd": cur[2], "why": ""}
        prev_w = by_period.get(previous_quarter(w["period"]))
        if prev_w is None:
            out["why"] = "the previous quarter is not built here"
        else:
            pc, prev, pwhy = _pick(prev_w.get("agg") or {}, mapped["cusips"])
            if prev is None:
                out["why"] = f"previous quarter: {pwhy}"
            else:
                out["fund_holders_chg"] = cur[0] - prev[0]
                if pc != c:
                    out["why"] = "its CUSIP changed between the quarters, so the shares change is unknown"
                elif split_suspected(prev, cur):
                    out["why"] = ("the price per share moved too far to rule out a split, so the shares "
                                  "change is unknown")
                elif prev[1] > 0:
                    out["fund_shares_chg_pct"] = round(100.0 * (cur[1] / prev[1] - 1.0), 2)
        rows.append(out)
    return {"ticker": sec_edgar.normalize_symbol(ticker), "mapping": mapped, "rows": rows}


def movers(ticker: str, cur_w: Dict, prev_w: Optional[Dict], limit: int = 10) -> Dict:
    """The biggest buyers and sellers among the managers of one focus stock, between two quarters,
    in shares. Needs the stock to have been a focus stock when both quarters were built."""
    t = sec_edgar.normalize_symbol(ticker)
    cur = (cur_w.get("focus") or {}).get(t)
    prev = (prev_w or {}).get("focus", {}).get(t) if prev_w else None
    if cur is None or prev is None:
        return {"known": False, "why": f"run funds {t} --build to keep each holder of {t} for both quarters"}
    agg_cur = (cur_w.get("agg") or {})
    agg_prev = (prev_w.get("agg") or {})
    cs = (cur_w.get("focus_cusips") or {}).get(t, [])
    pcs = (prev_w.get("focus_cusips") or {}).get(t, [])
    c1, a1, _ = _pick(agg_cur, cs)
    c0, a0, _ = _pick(agg_prev, pcs)
    if a1 is None or a0 is None or c1 != c0 or split_suspected(a0, a1):
        return {"known": False, "why": "a split or a CUSIP change cannot be ruled out between the quarters"}
    names = {**(prev_w.get("managers") or {}), **(cur_w.get("managers") or {})}
    deltas = []
    for cik in set(cur) | set(prev):
        d = (cur.get(cik, [0, 0])[0]) - (prev.get(cik, [0, 0])[0])
        if d:
            deltas.append({"manager": clean_name(names.get(cik) or f"CIK {cik}"), "cik": int(cik),
                           "shares_change": d, "shares_now": cur.get(cik, [0, 0])[0],
                           "new": cik not in prev, "sold_out": cik not in cur})
    deltas.sort(key=lambda x: x["shares_change"])
    sellers = [x for x in deltas if x["shares_change"] < 0][:limit]
    buyers = [x for x in reversed(deltas) if x["shares_change"] > 0][:limit]
    largest = sorted(({"manager": clean_name(names.get(k) or f"CIK {k}"), "cik": int(k), "shares": v[0],
                       "value_usd": v[1]} for k, v in cur.items()), key=lambda x: -x["shares"])[:limit]
    return {"known": True, "buyers": buyers, "sellers": sellers, "largest_holders": largest}


def summary(ticker: str, now_ms: Optional[int] = None) -> Dict:
    """A plain-words answer for ``funds TICKER``, from the local store only (no request): holders,
    the change from the previous quarter, the biggest buyers and sellers when kept, the as-of
    quarter, when it became known and how old it is."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    t = sec_edgar.normalize_symbol(ticker)
    windows = windows_built()
    ser = series_for(t, windows)
    known = [r for r in ser["rows"] if max(r["known_at_ms"], r.get("first_seen_ms") or 0) <= now_ms]
    base = {"symbol": t, "mapping": ser["mapping"], "quarters_built": [w["period"] for w in windows],
            "timing": f"a quarter counts from {POSTED_LAG_DAYS} days after its data set's filing window "
                      f"closed, and never before this computer downloaded it",
            "note": "Long positions of managers with over 100 million US dollars in US listed "
                    "securities; shorts are not reported. Options and bonds are left out. Amendments "
                    "filed in a later window are left out and counted. A number here is what was "
                    "reported, not advice."}
    if not windows:
        return {**base, "known": False,
                "says": f"No 13F data is built yet. Run: opentradingagents funds {t} --build"}
    if not known:
        return {**base, "known": False, "says": "No built quarter is known yet by the timing rule."}
    last = known[-1]
    w = next(x for x in windows if x["window"]["id"] == last["window"])
    prev_w = next((x for x in windows if x["period"] == previous_quarter(w["period"])), None)
    age_days = round((now_ms - last["known_at_ms"]) / 86_400_000, 1)
    out = {**base, "known": last["fund_holders"] is not None, "as_of_quarter": last["period"],
           "known_from_utc": _dt.datetime.fromtimestamp(last["known_at_ms"] / 1000, _dt.timezone.utc)
           .strftime("%Y-%m-%d %H:%M"), "age_days": age_days,
           "fund_holders": last["fund_holders"], "fund_holders_chg": last["fund_holders_chg"],
           "fund_shares_chg_pct": last["fund_shares_chg_pct"], "cusip": last.get("cusip"),
           "issuer": clean_name((w.get("names") or {}).get(last.get("cusip") or "", ""), 60),
           "why_unknown": last.get("why") or None,
           "late_amendments_left_out": (next((x for x in windows if x["period"] > w["period"]), {})
                                        .get("late", {}).get(w["period"])),
           "movers": movers(t, w, prev_w), "history": [
               {k: r.get(k) for k in ("period", "fund_holders", "fund_holders_chg", "fund_shares_chg_pct")}
               for r in known]}
    if last["fund_holders"] is None:
        out["says"] = f"Fund holders of {t} are unknown for {last['period']}: {last.get('why')}."
    else:
        chg = last["fund_holders_chg"]
        pct = last["fund_shares_chg_pct"]
        out["says"] = (f"{last['fund_holders']} managers reported holding {t} at {last['period']}"
                       + (f", {chg:+d} from the quarter before" if chg is not None else "")
                       + (f", shares held {pct:+.1f}%" if pct is not None else "")
                       + f". Known since {out['known_from_utc']} UTC, {age_days:g} days ago.")
    return out


def test(contact: str) -> Dict:
    """One small request: read the data sets page and count what it lists."""
    rows = list_windows(contact)
    return {"ok": True, "data_sets": len(rows), "newest": rows[0]["id"] if rows else None,
            "newest_size_mb": rows[0].get("size_mb") if rows else None}
