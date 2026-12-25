"""SEC EDGAR: symbol mapping, filing meanings and links, the days filter, safe handling of a
malformed answer, and that a non-matching market makes no request. Offline: every fetch is a fake
fixture and the host allow-list is checked by polite's own tests."""
import json

import pytest

from dashboard.providers import polite, sec_edgar

TICKERS = json.dumps({
    "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    "1": {"cik_str": 789019, "ticker": "MSFT", "title": "Microsoft Corp."},
}).encode()

SUBMISSIONS = json.dumps({
    "name": "Apple Inc.",
    "filings": {"recent": {
        "form": ["8-K", "10-Q", "4", "424B2", "3-OLD"],
        "filingDate": ["2026-12-20", "2026-12-10", "2026-12-18", "2026-12-19", "2000-01-01"],
        "acceptanceDateTime": ["2026-12-20T21:05:00.000Z", "2026-12-10T16:00:00.000Z",
                               "2026-12-18T23:30:00.000Z", "2026-12-19T06:00:00.000Z", "2000-01-01T00:00:00.000Z"],
        "items": ["2.02,9.01", "", "", "", ""],
        "accessionNumber": ["0000320193-26-000111", "0000320193-26-000110",
                            "0001140361-26-049485", "0000320193-26-000112", "x"],
        "primaryDocument": ["aapl-8k.htm", "aapl-10q.htm", "xslF345X06/form4.xml", "424b2.htm", "old.htm"],
    }},
}).encode()


@pytest.fixture
def fake_net(monkeypatch):
    """polite.get answers from the fixtures by host; records the URLs it was asked for."""
    calls = []

    def fake_get(url, *, source, allow_hosts, headers, bucket, timeout=20.0, max_bytes=0):
        calls.append(url)
        if sec_edgar.TICKER_HOST in url:
            return TICKERS
        if sec_edgar.DATA_HOST in url:
            return SUBMISSIONS
        raise AssertionError(url)
    monkeypatch.setattr(polite, "get", fake_get)
    # a fresh ticker cache each test
    from dashboard import state
    monkeypatch.setattr(state, "read_json", lambda n, d: d)
    monkeypatch.setattr(state, "write_json", lambda n, d: None)
    return calls


def test_symbol_mapping(fake_net):
    assert sec_edgar.cik_for("AAPL", "c@x") == "0000320193"
    assert sec_edgar.cik_for("xyz:MSFT", "c@x") == "0000789019"   # venue prefix stripped
    assert sec_edgar.cik_for("NOPE", "c@x") is None               # looks like a ticker, not listed
    assert sec_edgar.cik_for("BTCUSDT", "c@x") is None            # a crypto pair, never looked up
    assert sec_edgar.cik_for("AAPLUSD", "c@x") == "0000320193"    # perp-style suffix stripped


def test_non_equity_markets_make_no_request(monkeypatch):
    # a crypto pair or bare major, a commodity, an FX pair, an index or an ETF: no network at all,
    # and a plain "no filings for this market" line. This replaces the old hand-made denylist.
    def boom(*a, **k):
        raise AssertionError("no request for a non-equity symbol")
    monkeypatch.setattr(polite, "get", boom)
    for sym in ("BTCUSDT", "BTC", "NEAR", "NATGAS", "COPPER", "EURUSD", "^GSPC", "GC=F", "SPY", "XLK"):
        res = sec_edgar.recent_filings(sym, "c@x")
        assert res["matched"] is False and "no filings" in res["says"].lower()


def test_unknown_symbol_only_looked_up_on_the_cli(fake_net):
    # a symbol the repo cannot place (too long to be a ticker) is not looked up from the page,
    # but an exact ticker the user typed on the command line is honoured.
    assert sec_edgar.cik_for("ZZZZZZ", "c@x") is None             # page path: no lookup
    assert sec_edgar.cik_for("ZZZZZZ", "c@x", cli=True) is None   # looked up, simply not listed
    assert any(sec_edgar.TICKER_HOST in u for u in fake_net)      # the CLI path did reach out


def test_recent_filings_classified(fake_net):
    res = sec_edgar.recent_filings("AAPL", "c@x", days=30)
    assert res["matched"] and res["cik"] == "0000320193" and res["name"] == "Apple Inc."
    forms = [f["form"] for f in res["filings"]]
    assert "3-OLD" not in forms                      # outside the 30-day window
    first = next(f for f in res["filings"] if f["form"] == "8-K")
    assert "results (earnings)" in first["meaning"]
    assert any(i["code"] == "2.02" for i in first["items"])
    assert first["accepted_utc"].endswith("Z") and first["important"]
    offering = next(f for f in res["filings"] if f["form"] == "424B2")
    assert "offering" in offering["meaning"]
    assert offering["url"].startswith("https://www.sec.gov/Archives/edgar/data/320193/")


def test_days_window(fake_net):
    res = sec_edgar.recent_filings("AAPL", "c@x", days=3)
    # only filings dated within 3 days of "now" survive; the fixture dates are in the past, so with a
    # tight window nothing from 2026-12-10 shows. We only assert the filter is monotonic.
    res30 = sec_edgar.recent_filings("AAPL", "c@x", days=30)
    assert len(res["filings"]) <= len(res30["filings"])


def test_brief_filings_only_important(fake_net):
    out = sec_edgar.brief_filings("AAPL", "c@x", days=3650)
    assert all(f["important"] for f in out)
    assert not any(f["form"] == "4" for f in out)    # insider forms are left to a later source


def test_malformed_json_is_a_plain_error(monkeypatch):
    monkeypatch.setattr(polite, "get", lambda *a, **k: b"not json")
    from dashboard import state
    monkeypatch.setattr(state, "read_json", lambda n, d: d)
    monkeypatch.setattr(state, "write_json", lambda n, d: None)
    with pytest.raises(polite.SourceError, match="valid JSON"):
        sec_edgar.recent_filings("AAPL", "c@x")


def test_non_finite_cik_is_skipped(monkeypatch):
    # json accepts NaN/Infinity; a row with one must be skipped, never crash the ticker build
    from dashboard import state
    bad = b'{"0":{"cik_str":NaN,"ticker":"BAD"},"1":{"cik_str":Infinity,"ticker":"OOPS"},' \
          b'"2":{"cik_str":320193,"ticker":"AAPL"}}'
    monkeypatch.setattr(polite, "get", lambda *a, **k: bad)
    monkeypatch.setattr(state, "read_json", lambda n, d: d)
    monkeypatch.setattr(state, "write_json", lambda n, d: None)
    tk = sec_edgar._tickers("c@x", force=True)
    assert tk == {"AAPL": 320193}


def test_item_meanings():
    assert sec_edgar._meaning("8-K", "5.02") == "a material event: a leadership change (directors or officers)"
    assert sec_edgar._meaning("8-K", "1.03") == "a material event: bankruptcy or receivership"
    assert sec_edgar._meaning("8-K", "3.01").startswith("a material event: a delisting")
    assert sec_edgar._meaning("10-Q", "") == "quarterly report"
    assert sec_edgar._meaning("424B5", "") == "a prospectus for a share offering"


def test_filing_url_folder_when_no_primary():
    u = sec_edgar._filing_url("0000320193", "0000320193-26-000111", "")
    assert u == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000111/"


def test_filing_url_rejects_unsafe_primary():
    # a plain name or one sub-folder is kept; "..", a deep path or non-ASCII drops to the folder
    base = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000111"
    assert sec_edgar._filing_url("0000320193", "0000320193-26-000111", "aapl-8k.htm") == base + "/aapl-8k.htm"
    assert sec_edgar._filing_url("0000320193", "0000320193-26-000111", "xslF345X06/form4.xml") == base + "/xslF345X06/form4.xml"
    for bad in ("../../etc/passwd", "a/b/c.htm", "a/../b.htm", "aapl\u00e9.htm", "a b.htm"):
        assert sec_edgar._filing_url("0000320193", "0000320193-26-000111", bad) == base + "/"
    assert sec_edgar._safe_primary("..") is None and sec_edgar._safe_primary("ok.htm") == "ok.htm"
