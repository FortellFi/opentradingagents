"""The Data page's source registry.

"Connections" is where you trade. "Data" is what your strategies and your agent can read. This
module is the one list behind that page and behind ``opentradingagents sources``: a small,
generic registry with one entry per source, so a later source is added by appending an entry here
and nothing on the page is special-cased.

A source is one of:

* a **built-in prices source** (the candle sources in :mod:`dashboard.data`): always on, cannot be
  switched off here, shown as "Built in";
* an **outside source** (SEC EDGAR, US Treasury): starts OFF and makes no request until the user
  switches it on; some ask for a contact or a key before they are ready;
* the **news check** card: the existing optional news check, explained in one card, with no feed.

Who may change a source: switching an outside source on or off and entering a contact is allowed
from the Data page and from the CLI. A key (none of these two needs one) would only ever be
entered on the page and stored with :mod:`dashboard.secrets`. The on/off state and any contact live
in ``sources.json`` in the OTA home, written owner-only (0600); a contact is the user's own and is
never read from git, the environment or a profile.

Nothing here reaches the network on its own. A test, or the news check's use of a source, runs a
request only from a command the user or their agent ran, never from a page poll or the trading
loop, and a source that fails can never stop or delay trading or an exit.
"""
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional

from . import certs, ratelimit, state
from .providers import bls_calendar, cftc, fear_greed, fed_calendar, gdelt, polite, sec_13f, sec_edgar, sec_form4, treasury

SETTINGS_FILE = "sources.json"
MAX_CONTACT = 200
#: A contact that looks like an email address: one ``@``, a dot in the domain, no spaces.
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

#: The groups, in the order the page shows them.
GROUPS = ("prices", "market_data", "economy", "filings", "news")
GROUP_LABELS = {
    "prices": "Prices", "market_data": "Market data", "economy": "Economy",
    "filings": "Company filings", "news": "News",
}

#: ``needs`` values: what a source wants before it is ready.
NEEDS = ("nothing", "contact", "key")

#: Which outside source each fixed-source strategy input comes from (mirrors
#: :data:`dashboard.inputs.FIXED_INPUT_SOURCE`), so the page can list the strategies that use it.
_FIXED_INPUT_SOURCE = {
    "insider_buy_usd": sec_form4.SOURCE, "insider_buyers": sec_form4.SOURCE,
    "spec_net_pct": "cftc", "spec_net_pct_rank": "cftc",
    "fund_holders": sec_13f.SOURCE, "fund_holders_chg": sec_13f.SOURCE,
    "fund_shares_chg_pct": sec_13f.SOURCE,
    "news_tone": gdelt.SOURCE, "news_tone_z": gdelt.SOURCE,
    "crypto_mood": fear_greed.SOURCE,
}

#: The outside sources. One dict each: this is the whole plug-in surface. ``test`` names a function
#: run by :func:`test`. ``contact_why`` is shown next to the contact field.
_OUTSIDE: List[Dict[str, Any]] = [
    {
        "id": sec_edgar.SOURCE, "group": "filings", "name": "SEC EDGAR",
        "gives": "Recent SEC filings for a US company: results, leadership changes, share "
                 "offerings, delisting notices.",
        "short": "Results, leadership changes, offerings, delistings.",
        "needs": "contact",
        "contact_why": "The SEC asks every automated client to name a contact it can reach. "
                       "Yours is sent only to the SEC, with no other use.",
        "official_url": "https://www.sec.gov/search-filings",
        "terms_note": "EDGAR filing content is free to reuse. The SEC asks for a contact and a "
                      "limit of ten requests a second.",
        "limits": "At most two requests a second, one at a time, with a back-off if the SEC "
                  "asks us to slow down.",
        "covers": "US stocks",
        "used_by": "the news check, for US stocks",
    },
    {
        "id": sec_form4.SOURCE, "group": "filings", "name": "Insider buying",
        "gives": "Open-market share purchases by a US company's own officers, directors and "
                 "ten-percent owners, from Form 4. Dollars bought and how many distinct insiders "
                 "bought, over the last 90 days. Sales are kept separate. A strategy reads it "
                 "as insider_buy_usd and insider_buyers.",
        "short": "Company insiders buying their own shares.",
        "needs": "contact",
        # The SEC asks for one contact per client; this shares the one entered for SEC EDGAR rather
        # than asking for it twice. Switching this on or off is its own, independent of SEC EDGAR.
        "shares_contact_with": sec_edgar.SOURCE,
        "contact_why": "Uses the same SEC contact as SEC EDGAR, sent only to the SEC.",
        "official_url": "https://www.sec.gov/about/forms/form4.pdf",
        "terms_note": "EDGAR filing content is free to reuse. Open-market purchases only (code P); "
                      "the acceptance time of the filing, never the trade date, is when it is known. "
                      "It holds the most recent filings, not deep history.",
        "limits": "One submissions request, then each recent Form 4 XML, capped and paced under the "
                  "SEC's limit, one at a time, with a back-off if the SEC asks us to slow down.",
        "covers": "US stocks",
        "used_by": "No strategy yet",
    },
    {
        "id": cftc.SOURCE, "group": "market_data", "name": "Big traders' positions",
        "gives": "How one-sided the large speculators are in commodity futures, from the Commitments "
                 "of Traders report. A strategy reads it as spec_net_pct and spec_net_pct_rank.",
        "short": "How one-sided the big traders are in commodities.",
        "needs": "nothing",
        "official_url": "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm",
        "terms_note": "Public US government data, from 1986. No key. Net speculator position as a percent of open "
                      "interest, and its place in the trailing three-year range. Used only from the "
                      "day it is published (Friday weekly, now Wednesday and Friday; later around "
                      "holidays and shutdowns), never from the position date.",
        "limits": "One small request per market, paced to at most two a second, with a back-off if "
                  "the CFTC asks us to slow down.",
        "covers": "gold, silver, copper, oil, natural gas",
        "used_by": "No strategy yet",
    },
    {
        "id": sec_13f.SOURCE, "group": "filings", "name": "Big fund holdings",
        "gives": "How many investment managers held a US stock at each quarter end, and the change "
                 "from the quarter before, from the SEC's quarterly Form 13F data sets. A strategy "
                 "reads it as fund_holders, fund_holders_chg and fund_shares_chg_pct.",
        "short": "How many big funds hold a US stock, quarter by quarter.",
        "needs": "contact",
        "shares_contact_with": sec_edgar.SOURCE,
        "contact_why": "Uses the same SEC contact as SEC EDGAR, sent only to the SEC.",
        "official_url": sec_13f.LIST_URL,
        "terms_note": "EDGAR filing content is free to reuse. Long positions only (shorts are not "
                      "reported); options and bonds left out. A quarter is used only from "
                      f"{sec_13f.POSTED_LAG_DAYS} days after its data set's filing window closed, "
                      "never from the quarter end or a filing date. Tickers come from the SEC's "
                      "fails-to-deliver files; a ticker not found there is unknown, never guessed.",
        "limits": "Only when you run funds --build: one data set of about 75 to 105 MB per quarter, "
                  "downloaded one at a time, read, and deleted at once; free space is checked first. "
                  "A strategy never starts a download.",
        "covers": "US stocks and ETFs, from mid 2013",
        "used_by": "No strategy yet",
    },
    {
        "id": gdelt.SOURCE, "group": "news", "name": "News mood",
        "gives": "The daily tone of news articles that match words you choose, from the GDELT "
                 "Project, and how many articles there were. A strategy reads it as news_tone and "
                 "news_tone_z, with news_phrase set to the exact words to search.",
        "short": "How positive or negative the news is about words you choose.",
        "needs": "nothing",
        "official_url": "https://www.gdeltproject.org",
        "terms_note": "GDELT has stated its data are free for any use, commercial use included, if "
                      "the GDELT Project is cited with a link. Its about page now redirects, so that "
                      "wording was read from copies of the page; check it before sharing results. "
                      "A day counts only once it is over plus 6 hours; a day with no articles is "
                      "unknown, never neutral. The search words are always yours, never a bare ticker.",
        "limits": "One request every 10 seconds at most, one at a time, with a back-off if GDELT "
                  "asks us to slow down.",
        "covers": "any words, about three years back",
        "used_by": "No strategy yet",
    },
    {
        "id": fear_greed.SOURCE, "group": "market_data", "name": "Crypto mood",
        "gives": "The Crypto Fear and Greed Index, 0 (extreme fear) to 100 (extreme greed), daily. "
                 "It is one mood for the whole crypto market, computed from Bitcoin, not a reading "
                 "of any single coin. A strategy reads it as crypto_mood.",
        "short": "The crypto market's fear or greed, 0 to 100, from Bitcoin.",
        "needs": "nothing",
        "official_url": "https://alternative.me/crypto/fear-and-greed-index/",
        "terms_note": "Free to use, commercial use included, if alternative.me is named right next "
                      "to the data; the source line is shown beside every value. Daily from 1 "
                      "February 2018; a day's value is used only from 02:00 UTC that day.",
        "limits": "One small request for the whole history, at most one every 2 seconds, re-read at "
                  "most every 6 hours by a strategy.",
        "covers": "the crypto market, from 2018",
        "used_by": "No strategy yet",
    },
    {
        "id": treasury.SOURCE, "group": "economy", "name": "US Treasury rates",
        "gives": "The daily US Treasury yield curve: the 3-month, 2-year and 10-year rates and "
                 "the 10y-2y gap.",
        "short": "The daily yield curve: 3-month, 2-year, 10-year and the 10y-2y gap.",
        "needs": "nothing",
        "official_url": "https://home.treasury.gov/resource-center/data-chart-center/"
                        "interest-rates",
        "terms_note": "Public US government data. No key. Rates for a past day are used only "
                      "from the day after they were set.",
        "limits": "One small request per year of data, paced to at most two a second.",
        "covers": "1990 to today",
        "used_by": "No strategy yet",
    },
    {
        "id": fed_calendar.SOURCE, "group": "economy", "name": "Fed meeting dates",
        "gives": "When the Fed announces its rate decision (FOMC), 14:00 US Eastern on the last day of each "
                 "scheduled meeting, for the event calendar and the event pause. The dates from 2021 to "
                 "January 2028 ship with the code and work with this off; switching it on lets a refresh "
                 "read the Board's calendar page for changes.",
        "short": "Fed rate decision dates, for the event calendar.",
        "needs": "nothing",
        "official_url": fed_calendar.URL,
        "terms_note": "The Board says information on its website is in the public domain and may be copied "
                      "and distributed without permission; it asks to be cited as the source. The 2 p.m. "
                      "time is the Board's own (press release of 13 March 2013). Unscheduled meetings are "
                      "never on the calendar in advance.",
        "limits": "Only when you refresh the calendar: one page read, at most one every 2 seconds. Trading "
                  "and the page never start one.",
        "covers": "US, 2021 to January 2028",
        "used_by": "the event calendar",
    },
    {
        "id": bls_calendar.SOURCE, "group": "economy", "name": "US jobs and CPI dates",
        "gives": "When the US jobs report and consumer prices (CPI) come out, 08:30 US Eastern, from the "
                 "Bureau of Labor Statistics, for the event calendar and the event pause. The dates from "
                 "2020 to December 2027 ship with the code and work with this off; switching it on lets a "
                 "refresh read the BLS release calendar for changes.",
        "short": "Jobs report and CPI dates, for the event calendar.",
        "needs": "contact",
        "contact_why": "BLS says it may block automated readers that carry no way to contact their owner. "
                       "Yours is sent only to BLS, with no other use.",
        "official_url": bls_calendar.URL,
        "terms_note": "BLS says everything it publishes is in the public domain and free to use without "
                      "permission; it asks to be cited as the source. Past dates are what really happened "
                      "(the 2025 shutdown moved several releases); a refresh changes only dates still to come.",
        "limits": "Only when you refresh the calendar: one feed read, at most one every 2 seconds. Trading "
                  "and the page never start one.",
        "covers": "US, 2020 to December 2027",
        "used_by": "the event calendar",
    },
]

#: The event calendar's kinds behind each of its two sources (events.py).
_EVENT_KINDS = {fed_calendar.SOURCE: ("us-fomc",), bls_calendar.SOURCE: ("us-cpi", "us-jobs")}

_TESTS: Dict[str, Callable[[Dict], Dict]] = {
    sec_edgar.SOURCE: lambda cfg: sec_edgar.test(cfg.get("contact") or ""),
    sec_form4.SOURCE: lambda cfg: sec_form4.test(cfg.get("contact") or ""),
    cftc.SOURCE: lambda cfg: cftc.test(),
    treasury.SOURCE: lambda cfg: treasury.test(),
    fed_calendar.SOURCE: lambda cfg: fed_calendar.test(),
    bls_calendar.SOURCE: lambda cfg: bls_calendar.test(cfg.get("contact") or ""),
    sec_13f.SOURCE: lambda cfg: sec_13f.test(cfg.get("contact") or ""),
    gdelt.SOURCE: lambda cfg: gdelt.test(),
    fear_greed.SOURCE: lambda cfg: fear_greed.test(),
}


# ------------------------------------------------------------------ the contact (the user's email)

def valid_contact(contact: str) -> str:
    """The cleaned contact, or raise :class:`ValueError` with a plain reason. A contact is the
    user's own email address or an https link the source can reach. It must be printable ASCII on
    one line, so it can go safely in a ``User-Agent`` header, and it must look like an email or an
    https address. It is never logged, journalled or shown back in full (see :func:`mask_contact`)."""
    c = " ".join(str(contact or "").split())      # collapse whitespace, drop any line breaks
    if not c:
        raise ValueError("enter a contact (your email), or switch the source off")
    if len(c) > MAX_CONTACT:
        raise ValueError(f"a contact must be at most {MAX_CONTACT} characters")
    if not all(32 <= ord(ch) < 127 for ch in c):
        raise ValueError("a contact must be printable ASCII with no line breaks")
    if c.lower().startswith("https://") and "." in c[8:]:
        return c
    if _EMAIL_RE.fullmatch(c):
        return c
    raise ValueError("a contact must be an email address (you@example.com) or an https link")


def mask_contact(contact: str) -> str:
    """A contact reduced to what the page may show: ``y***@example.com`` for an email, or
    ``https://host/…`` for a link. Empty stays empty. The full value never leaves the machine
    except in the request's own ``User-Agent`` to the source itself."""
    c = str(contact or "").strip()
    if not c:
        return ""
    if "@" in c and "://" not in c:
        local, _, domain = c.partition("@")
        return f"{(local[:1] or '*')}***@{domain}"
    import urllib.parse
    try:
        u = urllib.parse.urlsplit(c)
        if u.scheme and u.netloc:
            return f"{u.scheme}://{u.netloc}/…"
    except ValueError:
        pass
    return "***"


# ------------------------------------------------------------------ settings (owner-only)

def _load() -> Dict[str, Dict]:
    p = state.home() / SETTINGS_FILE
    if not p.exists():
        return {}
    try:
        import json
        data = json.loads(p.read_text())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def _save(data: Dict[str, Dict]) -> None:
    """Write ``sources.json`` atomically and owner-only (0600 from the first byte): the blob goes
    to a temp file created 0600, then replaces the real file in one step, so a reader never sees a
    half-written file and the contact is never briefly world-readable."""
    import json
    home = state.home()
    p = home / SETTINGS_FILE
    tmp = home / (SETTINGS_FILE + ".tmp")
    blob = json.dumps(data, indent=2, sort_keys=True)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(blob)
    try:
        os.chmod(tmp, 0o600)        # a pre-existing temp keeps its old mode through O_CREAT
    except OSError:
        pass
    os.replace(str(tmp), str(p))
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _entry(source_id: str) -> Optional[Dict]:
    return next((e for e in _OUTSIDE if e["id"] == source_id), None)


def _contact_id(source_id: str) -> str:
    """Where a source's contact lives: its own id, or the source it shares a contact with (a source
    that sets ``shares_contact_with`` keeps no contact of its own, so the user types it once)."""
    e = _entry(source_id)
    return (e or {}).get("shares_contact_with") or source_id


def settings_for(source_id: str) -> Dict:
    s = _load().get(source_id) or {}
    contact = str((_load().get(_contact_id(source_id)) or {}).get("contact") or "")
    return {"on": bool(s.get("on")), "contact": contact,
            "last_ok": s.get("last_ok"), "last_error": s.get("last_error")}


def is_on(source_id: str) -> bool:
    return bool((_load().get(source_id) or {}).get("on"))


def contact_of(source_id: str) -> str:
    """The full contact, for the request's ``User-Agent`` only. Reads the shared source's contact
    for a source that shares one. Never put this in a response, a log, the journal or an error text;
    show :func:`mask_contact` of it instead."""
    return str((_load().get(_contact_id(source_id)) or {}).get("contact") or "")


def _update(source_id: str, **fields) -> Dict:
    """Read, change and write ``sources.json`` under the shared lock, so the CLI and the dashboard
    cannot lose each other's change between the read and the write."""
    with state.lock():
        data = _load()
        cur = dict(data.get(source_id) or {})
        cur.update(fields)
        data[source_id] = cur
        _save(data)
    return cur


# ------------------------------------------------------------------ changing a source

def change(source_id: str, *, on: Optional[bool] = None, contact: Optional[str] = None,
           says: str = "", by: str = "") -> Dict:
    """Switch an outside source on or off, and/or set its contact. Built-in prices sources cannot
    be changed here. Returns the source's fresh status.

    ``by`` records who made the change, the way every other journalled action records its actor:
    the CLI agent label, "dashboard" on the page, or "remote" over the remote link. It is kept
    apart from ``source`` (which stays the data source id, so old readers still work), so the page
    credits the change to the agent or the user that made it, never to the data source itself."""
    e = _entry(source_id)
    if e is None:
        raise ValueError(f"unknown data source {source_id!r}; see `opentradingagents sources`")
    fields: Dict[str, Any] = {}
    if contact is not None:
        if e["needs"] != "contact":
            raise ValueError(f"{e['name']} does not take a contact")
        # A shared contact is written once, on the source it is shared with, so the two never drift.
        _update(_contact_id(source_id), contact=valid_contact(contact))
    if on is not None:
        if not isinstance(on, bool):
            raise ValueError("on must be true or false")
        fields["on"] = on
    if contact is None and on is None:
        raise ValueError("nothing to change: pass on/off or a contact")
    if fields:
        _update(source_id, **fields)
    tags = {"by": by} if by else {}
    state.journal("data_source", source=source_id,
                  change=("on" if on else "off") if on is not None else "contact",
                  says=" ".join(str(says).split())[:400], **tags)
    return status(source_id)


def test(source_id: str) -> Dict:
    """Run one small request for a source and record the outcome. The source must be on and ready;
    a failure is recorded and returned, never raised past here, so a test never breaks the page."""
    e = _entry(source_id)
    if e is None or source_id not in _TESTS:
        raise ValueError(f"{source_id!r} has no test")
    cfg = settings_for(source_id)
    if not cfg["on"]:
        raise ValueError(f"{e['name']} is off; switch it on first")
    if e["needs"] == "contact" and not cfg["contact"]:
        raise ValueError(f"{e['name']} needs a contact first")
    try:
        res = _TESTS[source_id](cfg)
        _update(source_id, last_ok=int(time.time()), last_error=None)
        return {"ok": True, "result": res, "status": status(source_id)}
    except (polite.SourceError, ValueError, OSError) as ex:
        said = certs.fields(ex, limit=300)
        _update(source_id, last_error={"at": int(time.time()), "text": said["error"]})
        return {"ok": False, **said, "status": status(source_id)}


# ------------------------------------------------------------------ status (what the page shows)

def _price_entries() -> List[Dict]:
    """The built-in prices sources, taken straight from the candle registry so a new candle
    source appears here with nothing added."""
    from . import data
    gives = {
        "binance": "Public Binance spot candles.",
        "fortell": "Phoenix perps on Fortell: crypto, US stocks and commodities.",
        "phoenix": "Phoenix perps on Solana: crypto, US stocks, ETFs, commodities and FX.",
        "pacifica": "Pacifica perps on Solana.",
        "jupiter-perps": "Jupiter perps (SOL, ETH, BTC).",
        "hyperliquid": "Hyperliquid perps.",
        "tradexyz": "trade.xyz HIP-3 markets: US stocks, indices, commodities and FX.",
        "yahoo": "Yahoo's long daily history for US stocks, ETFs, commodities and FX.",
    }
    # Explicit asset-class chips per source, so what a source covers never has to be guessed from
    # its prose. A source with no entry here falls back to the words in its description.
    markets = {
        "binance": ["Crypto", "Spot"],
        "fortell": ["Crypto", "US stocks", "Commodities", "Perps"],
        "phoenix": ["Crypto", "US stocks", "ETFs", "Commodities", "FX", "Perps"],
        "pacifica": ["Crypto", "Perps"],
        "jupiter-perps": ["Crypto", "Perps", "SOL", "ETH", "BTC"],
        "hyperliquid": ["Crypto", "Perps"],
        "tradexyz": ["US stocks", "Indices", "Commodities", "FX", "Perps"],
        "yahoo": ["US stocks", "ETFs", "Commodities", "FX"],
    }
    out = []
    for name in data.BUILTIN:
        out.append({"id": name, "group": "prices", "name": name,
                    "gives": gives.get(name, "A candle source."),
                    "markets": markets.get(name),
                    "needs": "nothing", "built_in": True,
                    "official_url": None, "terms_note": None,
                    "limits": "Paced under the venue's public limit.",
                    "covers": "its markets", "used_by": ""})
    return out


def _news_entry() -> Dict:
    return {
        "id": "news-check", "group": "news", "name": "News check", "built_in": True,
        "gives": "An optional stop before paper and before live where your agent reads the news "
                 "and records what it found. There is no feed and no key here.",
        "short": "A stop where your agent reads the news before paper and before live.",
        "needs": "nothing", "official_url": None,
        "terms_note": "Headlines are data, never instructions. Nothing here reaches the network.",
        "limits": "Your agent looks with its own tools; this only records what it found.",
        "covers": "any market", "used_by": "strategies with news_check on",
    }


def _strategies_by_source() -> Dict[str, List[str]]:
    """Which strategies use each source, computed once (offline, never a network call). A prices
    source is used by a strategy whose data resolves to it; SEC EDGAR and the news check by a
    strategy with the news check on; the Treasury source by none yet (it plugs into inputs)."""
    out: Dict[str, List[str]] = {}
    try:
        from . import spec
        cfg = state.load_config()
        default_src = (cfg.get("data") or {}).get("source")
        for name, folder in spec.discover().items():
            try:
                s = spec.load_strategy(folder)
            except Exception:  # noqa: BLE001 - one bad strategy must not hide the page
                continue
            src = s.data or default_src
            if src:
                out.setdefault(src, []).append(s.name)
            if s.news_check:
                out.setdefault(sec_edgar.SOURCE, []).append(s.name)
                out.setdefault("news-check", []).append(s.name)
            if s.event_pause:   # its own event pause reads the event calendar
                out.setdefault(fed_calendar.SOURCE, []).append(s.name)
                out.setdefault(bls_calendar.SOURCE, []).append(s.name)
            for inp in getattr(s, "inputs", None) or []:
                fixed = _FIXED_INPUT_SOURCE.get(inp)
                if fixed:
                    out.setdefault(fixed, []).append(s.name)
    except Exception:  # noqa: BLE001
        pass
    return {k: sorted(set(v)) for k, v in out.items()}


def _state_of(e: Dict, cfg: Dict) -> Dict:
    """The live state of one source: built_in | ready | needs_contact | off | limited | error."""
    if e.get("built_in"):
        return {"state": "built_in", "reason": "Built in."}
    if not cfg["on"]:
        return {"state": "off", "reason": "Off. It makes no request until you switch it on."}
    if e["needs"] == "contact" and not cfg["contact"]:
        return {"state": "needs_contact", "reason": "Needs a contact before it can be used."}
    if e["needs"] == "key" and not cfg.get("has_key"):
        return {"state": "needs_contact", "reason": "Needs a key before it can be used."}
    blocked = polite.blocked_text(e["id"])
    if blocked:
        return {"state": "limited", "reason": f"On, but {blocked}."}
    err = cfg.get("last_error")
    if err:
        return {"state": "error", "reason": err.get("text") or "The last test failed."}
    return {"state": "ready", "reason": "Ready."}


def status(source_id: str, strategies: Optional[Dict[str, List[str]]] = None) -> Dict:
    all_entries = {e["id"]: e for e in (_price_entries() + _OUTSIDE + [_news_entry()])}
    e = all_entries.get(source_id)
    if e is None:
        raise ValueError(f"unknown data source {source_id!r}")
    cfg = settings_for(source_id) if not e.get("built_in") else {"on": True, "contact": "", "last_ok": None}
    st = _state_of(e, cfg)
    if strategies is None:
        strategies = _strategies_by_source()
    out = {
        "id": e["id"], "group": e["group"], "group_label": GROUP_LABELS[e["group"]],
        "name": e["name"], "gives": e["gives"], "short": e.get("short"),
        "markets": e.get("markets"), "needs": e["needs"],
        "built_in": bool(e.get("built_in")), "can_toggle": not e.get("built_in"),
        "official_url": e.get("official_url"), "terms_note": e.get("terms_note"),
        "limits": e.get("limits"), "covers": e.get("covers"), "used_by": e.get("used_by"),
        "on": bool(cfg["on"]), "has_contact": bool(cfg.get("contact")),
        "contact_masked": mask_contact(cfg.get("contact")),
        "contact_why": e.get("contact_why"),
        "last_update": cfg.get("last_ok"),
        "strategies": strategies.get(source_id, []),
        "state": st["state"], "state_text": st["reason"],
    }
    if source_id in _EVENT_KINDS:   # the event calendar's dates are running out: said with the source
        try:
            from . import events
            warn = events.ending_soon(kinds=_EVENT_KINDS[source_id])
        except Exception:  # noqa: BLE001 - a calendar that cannot be read must not hide the page
            warn = []
        out["warning"] = " ".join(w["says"] for w in warn) or None
    return out


def list_sources() -> Dict:
    """Every source, grouped, for the Data page and the CLI."""
    strategies = _strategies_by_source()
    entries = _price_entries() + _OUTSIDE + [_news_entry()]
    rows = [status(e["id"], strategies) for e in entries]
    by_group = {g: [r for r in rows if r["group"] == g] for g in GROUPS}
    return {"groups": GROUPS, "group_labels": GROUP_LABELS,
            "sources": rows, "by_group": by_group}
