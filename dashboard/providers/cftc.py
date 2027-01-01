"""CFTC Commitments of Traders, large-speculator positioning (the "Positioning" data source).

Free, no key. Every week the CFTC publishes, for each futures market, how its traders are
positioned. This source reads the **legacy futures-only** report and gives, per commodity OTA
already knows, how one-sided the large speculators (non-commercials) are: their net position as a
percent of open interest, and where that sits in its own trailing three-year range.

Markets are mapped by **exact CFTC contract code**, never by a guessed name (a name can be edited;
a code is stable). Only the commodities OTA's own tables name are mapped; anything else says there
is no data. The report covers futures markets, so a crypto pair, an FX pair, a stock or an index is
never mapped.

THE TIMING RULE (never early). A report is published after the day its positions are measured, so a
report dated ``T`` must not be treated as known before its release. Two schedules, gated by date:

* **Before 2026-12-14** (the old weekly schedule): a report shows **Tuesday's** positions and is
  published the **Friday of that week at 15:30 New York**. The rule uses that week's Friday, and
  never less than three US business days after ``T``: a federal holiday between the two delays it.
* **From 2026-12-14** (:data:`NEW_SCHEDULE_FROM`; CFTC press release 9336-26): the report comes out
  **twice a week**. Wednesday carries the previous **Monday**, Friday carries the previous
  **Wednesday**, both at 15:30 New York. The rule uses the first Wednesday or Friday at least two
  days, and two US business days, after ``T``. A report dated on any other weekday, a Friday above
  all, is never treated as known that same day: the two-day floor pushes it to the next release.

Times use :data:`KNOWN_AT_UTC_HOUR` UTC. 22:00 UTC is after 15:30 in New York in both standard time
(20:30 UTC) and daylight time (19:30 UTC), so the rule needs no time-zone database and is never early
across the daylight-saving change.

On top of the schedule, two never-early floors from the CFTC's own Historical Special Announcements:

* :data:`KNOWN_RELEASE`, the exact date an individually announced delayed or shifted report was
  actually released (the 2023 ION incident, the 2025 appropriations lapse, one-off closures); and
* :data:`KNOWN_DELAYS`, publication suspensions with no per-report table (the 2013 and 2018-2019
  shutdowns), where a report in the range is used only from the end of the catch-up.

In live use a report can never be known before we first saw it: ``inputs.py`` keeps a first-seen time
and uses the later of it and this rule. ``inputs.py`` windows on this ``known_at``, so no backtest
ever reads a report before the market could have.

Safe handling. The API answers JSON, parsed with the standard library; sizes and the row count are
bounded, and all fetched text is data. History runs back to 1986 in one small request per market.
No data file is stored in the repo.
"""
import datetime as _dt
import json
from typing import Dict, List, Optional, Tuple

from .. import markets, reqbudget
from . import polite

SOURCE = "cftc"                 # registry id and back-off key
HOST = "publicreporting.cftc.gov"
#: Legacy "Futures Only" Commitments of Traders dataset (Socrata).
_DATASET = "6dca-aqww"
_BASE = f"https://{HOST}/resource/{_DATASET}.json"
USER_AGENT = "opentradingagents/0.2 (data source; https://github.com/FortellFi/opentradingagents)"

KNOWN_AT_UTC_HOUR = 22          # safely after 15:30 New York in both EST and EDT
MAX_BYTES = 12_000_000          # a market's full weekly history is well under this
MAX_ROWS = 4000                 # weekly since 1986 is ~2,100 rows; a generous cap
RATE_PER_SEC = 1.0
RATE_BURST = 2.0
_bucket = reqbudget.TokenBucket(RATE_PER_SEC, RATE_BURST)

#: OTA commodity aliases -> the exact CFTC legacy futures-only contract code and a plain label. The
#: aliases mirror :data:`dashboard.markets._COMMODITY_ALIASES`; the codes were read from the CFTC's
#: own report (the main US contract for each, by open interest) and verified against it.
_CODES: Dict[str, Tuple[str, str]] = {
    "GOLD": ("088691", "COMEX gold"), "XAU": ("088691", "COMEX gold"),
    "SILVER": ("084691", "COMEX silver"), "XAG": ("084691", "COMEX silver"),
    "COPPER": ("085692", "COMEX copper"),
    "OIL": ("067651", "NYMEX WTI crude oil"), "WTI": ("067651", "NYMEX WTI crude oil"),
    "CRUDE": ("067651", "NYMEX WTI crude oil"),
    "BRENT": ("06765T", "NYMEX Brent crude oil (last day)"),
    "NATGAS": ("023651", "NYMEX Henry Hub natural gas"), "GAS": ("023651", "NYMEX Henry Hub natural gas"),
}

#: The twice-weekly schedule took effect for report dates on or after this Monday: the first
#: Wednesday release (2026-12-16) carried data as of Monday 2026-12-14 (CFTC press release 9336-26,
#: confirmed against the live report dates, which turn from Tuesdays to Mondays/Wednesdays here).
NEW_SCHEDULE_FROM = "2026-12-14"

#: The exact date an individually announced delayed or shifted report was released (report date ->
#: release date), from the CFTC Historical Special Announcements page. A never-early floor; where a
#: report falls in a suspension range below but is not listed here, the end of the catch-up is used.
KNOWN_RELEASE: Dict[str, str] = {
    # 2023 ION cyber incident: the backlog was issued sequentially (report date -> issue date).
    "2023-01-31": "2023-02-24", "2023-02-07": "2023-03-03", "2023-02-14": "2023-03-08",
    "2023-02-21": "2023-03-10", "2023-02-28": "2023-03-14", "2023-03-07": "2023-03-16",
    "2023-03-14": "2023-03-21",
    # 2025 appropriations lapse (Oct 1 - Nov 12): the LATER of press releases 9138-25 and 9147-25
    # (the second accelerated the first; the later date of the two is used, never early).
    "2025-09-30": "2025-11-19", "2025-10-07": "2025-11-21", "2025-10-14": "2025-11-25",
    "2025-10-21": "2025-12-02", "2025-10-28": "2025-12-05", "2025-11-04": "2025-12-09",
    "2025-11-10": "2025-12-12", "2025-11-18": "2025-12-16", "2025-11-25": "2025-12-19",
    "2025-12-02": "2025-12-23", "2025-12-09": "2025-12-30", "2025-12-16": "2026-01-06",
    "2025-12-23": "2026-01-09",
    # One-off: the National Day of Mourning for President Carter closed the CFTC on 2025-01-09, so
    # that week's report (as of 2025-01-07) was released Monday 2025-01-13 instead of Friday.
    "2025-01-07": "2025-01-13",
    # The same for President Bush: the government was closed on Wednesday 2018-12-05. The CFTC's notice names
    # no new date, so the Monday is used, as in 2025: later than the Friday, never early.
    "2018-12-04": "2018-12-10",
    # Christmas 2008: the CFTC announced Monday 2008-12-29 for a report as of the Monday before (Dec 26, the
    # Friday, was closed as well).
    "2008-12-22": "2008-12-29",
    # Christmas 2014: Dec 25 and 26 were both closed, and the CFTC announced Tuesday 2014-12-30.
    "2014-12-23": "2014-12-30",
    # Christmas 2026 falls on a Friday: the CFTC's own release schedule goes from Dec 23 to Dec 30, with
    # no make-up day between, so a report as of Dec 23 is not out on Monday Dec 28.
    "2026-12-23": "2026-12-30",
}

#: Business days the CFTC needs between the report date and its release: three on the weekly schedule,
#: two since it is twice a week. A holiday inside them moves the release, even when the usual day is a
#: working day: its schedule puts the release after Thanksgiving on the Monday, not on the Friday.
BUSINESS_DAYS_TO_RELEASE = {"weekly": 3, "twice": 2}

#: Before this date the Friday-of-the-week rule is not relied on: in the early years the report came
#: out less often and later after its date. Such a report is used only this many days after its date.
WEEKLY_RULE_FROM = "1993-01-01"
EARLY_YEARS_WAIT_DAYS = 14

#: Publication suspensions with no per-report table: a report dated in ``[from, to]`` is used only
#: from ``released`` (the end of the catch-up), deliberately late so it is never treated as known
#: early. The 2025 lapse and the 2023 ION incident are per-report in :data:`KNOWN_RELEASE` instead.
KNOWN_DELAYS: List[Tuple[str, str, str]] = [
    # Oct 2013 shutdown. Release 6745-13: the first missed report on Oct 25, two more the next week,
    # at least two the week after, back to normal with the Nov 8 release. That is five late reports,
    # so the one dated Oct 29 (due Nov 1) was late too.
    ("2013-10-01", "2013-10-29", "2013-11-08"),
    # Dec 2018 to Jan 2019 shutdown. Release 7864-19: the report dated Dec 24 on Feb 1, then one each
    # Tuesday and Friday until current. Counted forward, the reports dated through Feb 26 were late and
    # the normal schedule was reached with the Mar 8 release. The CFTC gives no table, so one more week
    # is allowed.
    ("2018-12-24", "2019-03-05", "2019-03-15"),
]


# ------------------------------------------------------------------ symbol -> contract code

def code_for(symbol: str) -> Optional[Tuple[str, str]]:
    """The exact CFTC contract code and label for a market, or None when there is no mapped report.
    Only commodities OTA already knows are mapped, by exact code; a non-commodity is never mapped."""
    s = str(symbol or "").strip().upper()
    if ":" in s:
        s = s.split(":", 1)[1]
    if markets.asset_class(s) != "commodity":
        return None
    base = s
    for q in ("USDT", "USDC", "USD"):             # XAUUSD -> XAU
        if base.endswith(q) and len(base) > len(q):
            base = base[: -len(q)]
            break
    return _CODES.get(base)


# ------------------------------------------------------------------ the timing rule

def _first_wed_or_fri_on_or_after(d: "_dt.date") -> "_dt.date":
    """The first Wednesday or Friday on or after ``d`` (the twice-weekly release days)."""
    while d.weekday() not in (2, 4):                             # Wed = 2, Fri = 4
        d += _dt.timedelta(days=1)
    return d


def _us_release_known_from(report_date: str) -> int:
    """Epoch seconds from which a report dated ``report_date`` may be used, never early.

    Old schedule (before :data:`NEW_SCHEDULE_FROM`): that week's Friday. New schedule (on/after it):
    the first Wednesday or Friday at least two days after the report date, so a Monday report waits
    for that week's Wednesday, a Wednesday report for that week's Friday, and any other weekday (a
    Friday above all) is pushed to the next release rather than counted the same day. The chosen day
    waits until enough business days have passed (:data:`BUSINESS_DAYS_TO_RELEASE`, so a holiday in
    between delays it) and is moved forward past a federal holiday, then raised to any announced
    delayed release for the date (:data:`KNOWN_RELEASE`) or the end of a suspension catch-up
    (:data:`KNOWN_DELAYS`)."""
    from . import treasury   # reuse its US-federal-holiday calendar and business-day helpers
    d = _dt.date.fromisoformat(report_date)
    if report_date >= NEW_SCHEDULE_FROM:                         # twice a week: Wed and Fri
        rel = _first_wed_or_fri_on_or_after(d + _dt.timedelta(days=2))
    else:                                                        # weekly: that week's Friday
        rel = d + _dt.timedelta(days=(4 - d.weekday()) % 7)
        if rel < d:
            rel += _dt.timedelta(days=7)
    if report_date < WEEKLY_RULE_FROM:                           # published less often and more slowly
        rel = d + _dt.timedelta(days=EARLY_YEARS_WAIT_DAYS)
    worked = d
    for _ in range(BUSINESS_DAYS_TO_RELEASE["twice" if report_date >= NEW_SCHEDULE_FROM else "weekly"]):
        worked = treasury.next_business_day(worked)
    rel = max(rel, worked)                                       # a holiday in between delays the release
    while not treasury._is_business_day(rel):                    # holiday -> next business day
        rel += _dt.timedelta(days=1)
    override = KNOWN_RELEASE.get(report_date)                    # never-early floors
    if override:
        rel = max(rel, _dt.date.fromisoformat(override))
    else:
        for lo, hi, released in KNOWN_DELAYS:
            if lo <= report_date <= hi:
                rel = max(rel, _dt.date.fromisoformat(released))
                break
    return int(_dt.datetime(rel.year, rel.month, rel.day, KNOWN_AT_UTC_HOUR,
                            tzinfo=_dt.timezone.utc).timestamp())


def known_from_ms(report_date: str) -> int:
    return _us_release_known_from(report_date) * 1000


# ------------------------------------------------------------------ fetch + parse

def _num(s) -> Optional[float]:
    try:
        v = float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _url(code: str) -> str:
    cols = ("report_date_as_yyyy_mm_dd,open_interest_all,noncomm_positions_long_all,"
            "noncomm_positions_short_all,contract_units,market_and_exchange_names")
    where = f"cftc_contract_market_code='{code}'"
    import urllib.parse
    q = urllib.parse.urlencode({"$select": cols, "$where": where,
                                "$order": "report_date_as_yyyy_mm_dd ASC", "$limit": MAX_ROWS})
    return f"{_BASE}?{q}"


def _rows_from_json(body: bytes) -> List[Dict]:
    """Parse the Socrata answer into ``[{report_date, net_pct, net, oi, known_at_ms}]`` oldest first.
    A row with no open interest, no date, or a non-finite number is skipped rather than raised."""
    try:
        raw = json.loads(body)
    except (ValueError, RecursionError):
        raise polite.SourceError("the CFTC answer was not valid JSON") from None
    if not isinstance(raw, list):
        raise polite.SourceError("the CFTC answer was not a list of reports") from None
    out: List[Dict] = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        date = str(r.get("report_date_as_yyyy_mm_dd") or "")[:10]
        if len(date) != 10 or date[4] != "-" or date[7] != "-":
            continue
        oi = _num(r.get("open_interest_all"))
        lng = _num(r.get("noncomm_positions_long_all"))
        sht = _num(r.get("noncomm_positions_short_all"))
        if oi is None or oi <= 0 or lng is None or sht is None:
            continue
        net = lng - sht
        out.append({"report_date": date, "net": net, "oi": oi,
                    "net_pct": round(100.0 * net / oi, 4), "known_at_ms": known_from_ms(date)})
    out.sort(key=lambda x: x["report_date"])
    return out


def report_series(symbol: str, timeout: float = 20.0) -> Dict:
    """Every weekly large-speculator net-%-of-open-interest report for a mapped commodity, oldest
    first, each with its ``known_at_ms`` (the no-look-ahead gate). ``matched: False`` for an unmapped
    market, with no request made. Makes one network request; callers in the trading loop go through
    :mod:`dashboard.inputs`, which caches and never blocks."""
    mapped = code_for(symbol)
    if mapped is None:
        return {"symbol": str(symbol or "").upper(), "matched": False, "rows": [],
                "says": f"No positioning data for this market: {symbol!r} has no mapped CFTC contract."}
    code, label = mapped
    body = polite.get(_url(code), source=SOURCE, allow_hosts=[HOST],
                      headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                      bucket=_bucket, max_bytes=MAX_BYTES, timeout=timeout)
    rows = _rows_from_json(body)
    return {"symbol": str(symbol or "").upper(), "matched": True, "code": code, "label": label,
            "rows": rows, "says": f"{len(rows)} weekly report(s) for {label} (code {code})."}


# ------------------------------------------------------------------ the trailing-range rank

def rank_in_window(values: List[float], current: float) -> Optional[float]:
    """Where ``current`` sits within ``values`` (its own trailing window), 0-100: the percent of the
    window at or below it. None when the window is too small to be meaningful."""
    if len(values) < 8:
        return None
    at_or_below = sum(1 for v in values if v <= current)
    return round(100.0 * at_or_below / len(values), 1)


def weekly_sample(pairs: List[Tuple[int, float]]) -> List[float]:
    """One value per ISO week (the latest in each week), oldest first. Since 2026-12-14 the report
    comes out twice a week, so the recent weeks carry about twice the points; the trailing-range rank
    would read those weeks as heavier than the weekly years before them. Collapsing to one point per
    week keeps the three-year range evenly weighted across the schedule change. ``pairs`` are
    ``(known_at_ms, value)``."""
    by_week: Dict[Tuple[int, int], Tuple[int, float]] = {}
    for known_ms, v in pairs:
        wk = _dt.datetime.fromtimestamp(known_ms / 1000, _dt.timezone.utc).isocalendar()[:2]
        if wk not in by_week or known_ms >= by_week[wk][0]:
            by_week[wk] = (known_ms, v)
    return [v for _, (_, v) in sorted(by_week.items())]


# ------------------------------------------------------------------ the CLI summary + test

def positioning_summary(symbol: str) -> Dict:
    """A plain-words summary for ``opentradingagents positioning GOLD``: the latest large-speculator
    net position as a percent of open interest and its place in the trailing three-year range, using
    only reports known by now."""
    import time as _time
    res = report_series(symbol)
    if not res.get("matched"):
        return {"symbol": res["symbol"], "matched": False, "says": res["says"]}
    now_ms = int(_time.time() * 1000)
    known = [r for r in res["rows"] if r["known_at_ms"] <= now_ms]
    if not known:
        return {"symbol": res["symbol"], "matched": True, "label": res["label"],
                "says": f"No {res['label']} report is public yet."}
    last = known[-1]
    cut = now_ms - 3 * 365 * 86_400_000
    window = weekly_sample([(r["known_at_ms"], r["net_pct"]) for r in known if r["known_at_ms"] >= cut])
    rank = rank_in_window(window, last["net_pct"])
    stance = "net long" if last["net"] > 0 else ("net short" if last["net"] < 0 else "flat")
    return {
        "symbol": res["symbol"], "matched": True, "label": res["label"], "code": res["code"],
        "report_date": last["report_date"], "net_pct_oi": last["net_pct"],
        "net_contracts": int(last["net"]), "open_interest": int(last["oi"]),
        "three_year_rank_pct": rank, "reports_in_window": len(window),
        "note": "Large speculators are the report's non-commercial traders. Net = long - short, as a "
                "percent of open interest. The rank uses only reports known by now, sampled one per "
                "week so the twice-weekly reports since 2026-12-14 do not overweight recent weeks. "
                "Positions were published the Friday after (weekly through 2026-12-11), now twice a "
                "week, Wednesday and Friday; later around holidays and shutdowns. No claim is made "
                "that positioning predicts returns.",
        "says": (f"Large speculators are {stance} {res['label']} at {last['net_pct']:.1f}% of open "
                 f"interest" + (f", about the {rank:.0f}th percentile of the last 3 years"
                                if rank is not None else "") + f" (report {last['report_date']})."),
    }


def test() -> Dict:
    """One small request to prove the source works: the latest gold report."""
    res = report_series("GOLD")
    last = res["rows"][-1] if res.get("rows") else None
    return {"ok": True, "markets": len({c for c, _ in _CODES.values()}),
            "latest_report": last["report_date"] if last else None,
            "latest_gold_net_pct_oi": last["net_pct"] if last else None}
