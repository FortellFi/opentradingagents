"""SEC Form 4 insider buying: P-only counting, sales kept apart, 4/A de-duplication, several owners
on one filing, missing prices, 10b5-1 marking, the derivative table excluded, acceptance-time timing
and that a non-US-stock makes no request. Offline: every fetch is a made-up fixture shaped like the
documented format; no live SEC call. Companies and people here are invented."""
import json

import pytest

from dashboard.providers import polite, sec_form4

TICKERS = json.dumps({"0": {"cik_str": 111111, "ticker": "ZEPH", "title": "Zephyr Widgets Inc."}}).encode()


def _txn(code, ad, shares, price, date="2026-11-02", security="Common Stock"):
    price_xml = f"<transactionPricePerShare><value>{price}</value></transactionPricePerShare>" if price is not None else ""
    return (f"<nonDerivativeTransaction><securityTitle><value>{security}</value></securityTitle>"
            f"<transactionDate><value>{date}</value></transactionDate>"
            f"<transactionCoding><transactionFormType>4</transactionFormType>"
            f"<transactionCode>{code}</transactionCode></transactionCoding>"
            f"<transactionAmounts><transactionShares><value>{shares}</value></transactionShares>"
            f"{price_xml}"
            f"<transactionAcquiredDisposedCode><value>{ad}</value></transactionAcquiredDisposedCode>"
            f"</transactionAmounts></nonDerivativeTransaction>")


def _form4(owners, txns, deriv=False, footnote="", aff10b5=None, issuer_cik=111111):
    own = "".join(f"<reportingOwner><reportingOwnerId><rptOwnerCik>{cik}</rptOwnerCik>"
                  f"<rptOwnerName>{name}</rptOwnerName></reportingOwnerId></reportingOwner>"
                  for cik, name in owners)
    nd = "<nonDerivativeTable>" + "".join(txns) + "</nonDerivativeTable>"
    dv = ("<derivativeTable><derivativeTransaction><transactionCoding><transactionCode>P</transactionCode>"
          "</transactionCoding><transactionAmounts><transactionShares><value>9999</value></transactionShares>"
          "<transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode>"
          "</transactionAmounts></derivativeTransaction></derivativeTable>") if deriv else ""
    fn = f"<footnotes><footnote>{footnote}</footnote></footnotes>" if footnote else ""
    aff = f"<aff10b5One>{aff10b5}</aff10b5One>" if aff10b5 is not None else ""
    return (f'<?xml version="1.0"?><ownershipDocument>{aff}'
            f"<issuer><issuerTradingSymbol>ZEPH</issuerTradingSymbol>"
            f"<issuerCik>{issuer_cik}</issuerCik></issuer>"
            f"{own}{nd}{dv}{fn}</ownershipDocument>").encode()


def _submissions(rows):
    """rows: list of (form, accession, acceptanceDateTime, primaryDocument)."""
    return json.dumps({"name": "Zephyr Widgets Inc.", "filings": {"recent": {
        "form": [r[0] for r in rows], "accessionNumber": [r[1] for r in rows],
        "acceptanceDateTime": [r[2] for r in rows], "primaryDocument": [r[3] for r in rows],
        "filingDate": [r[2][:10] for r in rows], "items": ["" for _ in rows]}}}).encode()


@pytest.fixture
def net(monkeypatch):
    """polite.get answers from fixtures: the ticker list, the submissions feed, and one Form 4 XML
    per accession from ``xmls``. Returns the dict so a test sets the XML bodies and submissions."""
    state_mod = __import__("dashboard.state", fromlist=["state"])
    store = {"subs": _submissions([]), "xmls": {}, "calls": []}

    def fake_get(url, *, source, allow_hosts, headers, bucket, timeout=20.0, max_bytes=0):
        store["calls"].append(url)
        if sec_form4.ARCHIVE_HOST in url and "company_tickers" in url:
            return TICKERS
        if sec_form4.DATA_HOST in url and "submissions" in url:
            return store["subs"]
        for acc, body in store["xmls"].items():
            if acc in url:
                return body
        raise AssertionError(url)
    monkeypatch.setattr(polite, "get", fake_get)
    monkeypatch.setattr(state_mod, "read_json", lambda n, d: d)
    monkeypatch.setattr(state_mod, "write_json", lambda n, d: None)
    return store


def test_only_open_market_purchases_counted_sales_kept_apart(net):
    net["subs"] = _submissions([("4", "0000111111-26-000001", "2026-11-04T18:00:00.000Z", "a1/form4.xml")])
    net["xmls"]["000011111126000001"] = _form4(
        [("111", "Jane Example")],
        [_txn("P", "A", 1000, 10.0), _txn("S", "D", 500, 12.0),      # a buy and a sale
         _txn("A", "A", 2000, 0), _txn("F", "D", 100, 11.0)],          # a grant and a tax sale: ignored
        deriv=True)                                                     # derivative P: ignored
    res = sec_form4.purchase_events("ZEPH", "c@x")
    assert res["matched"] and len(res["buys"]) == 1 and len(res["sells"]) == 1
    buy = res["buys"][0]
    assert buy["usd"] == 10000.0 and buy["owners"] == ["111"]
    assert res["sells"][0]["usd"] == 6000.0                            # never mixed into buys


def test_acceptance_time_is_the_known_at_not_the_trade_date(net):
    net["subs"] = _submissions([("4", "0000111111-26-000002", "2026-11-06T13:30:00.000Z", "a2/form4.xml")])
    net["xmls"]["000011111126000002"] = _form4([("111", "Jane")], [_txn("P", "A", 100, 5.0, date="2026-11-02")])
    res = sec_form4.purchase_events("ZEPH", "c@x")
    import datetime as dt
    want = int(dt.datetime(2026, 11, 6, 13, 30, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
    assert res["buys"][0]["known"] if False else res["buys"][0]["known_at_ms"] == want   # filed, not traded


def test_amendment_does_not_double_count_and_keeps_earliest_disclosure(net):
    # the same purchase reported by a 4 then restated by a 4/A: one event, known at the first time
    txn = _txn("P", "A", 300, 8.0, date="2026-10-20")
    net["subs"] = _submissions([
        ("4", "0000111111-26-000003", "2026-10-22T12:00:00.000Z", "a3/form4.xml"),
        ("4/A", "0000111111-26-000004", "2026-10-25T12:00:00.000Z", "a4/form4.xml")])
    net["xmls"]["000011111126000003"] = _form4([("111", "Jane")], [txn])
    net["xmls"]["000011111126000004"] = _form4([("111", "Jane")], [txn])
    res = sec_form4.purchase_events("ZEPH", "c@x")
    import datetime as dt
    first = int(dt.datetime(2026, 10, 22, 12, tzinfo=dt.timezone.utc).timestamp() * 1000)
    assert len(res["buys"]) == 1 and res["buys"][0]["known_at_ms"] == first


def test_several_owners_on_one_filing_are_distinct_buyers(net):
    net["subs"] = _submissions([("4", "0000111111-26-000005", "2026-11-01T12:00:00.000Z", "a5/form4.xml")])
    net["xmls"]["000011111126000005"] = _form4(
        [("111", "Jane"), ("222", "John")], [_txn("P", "A", 100, 4.0)])
    res = sec_form4.purchase_events("ZEPH", "c@x")
    assert len(res["buys"]) == 1 and set(res["buys"][0]["owners"]) == {"111", "222"}
    assert res["buys"][0]["usd"] == 400.0                              # dollars counted once


def test_missing_price_still_counts_as_a_buyer_but_no_dollars(net):
    net["subs"] = _submissions([("4", "0000111111-26-000006", "2026-11-01T12:00:00.000Z", "a6/form4.xml")])
    net["xmls"]["000011111126000006"] = _form4([("111", "Jane")], [_txn("P", "A", 100, None)])
    res = sec_form4.purchase_events("ZEPH", "c@x")
    assert len(res["buys"]) == 1 and res["buys"][0]["usd"] is None


def test_10b5_1_plan_is_marked_when_stated(net):
    net["subs"] = _submissions([
        ("4", "0000111111-26-000007", "2026-11-01T12:00:00.000Z", "a7/form4.xml"),
        ("4", "0000111111-26-000008", "2026-11-02T12:00:00.000Z", "a8/form4.xml")])
    net["xmls"]["000011111126000007"] = _form4([("111", "Jane")], [_txn("P", "A", 1, 1.0, date="2026-10-01")],
                                               footnote="Shares bought under a Rule 10b5-1 trading plan.")
    net["xmls"]["000011111126000008"] = _form4([("222", "John")], [_txn("P", "A", 1, 1.0, date="2026-10-02")],
                                               aff10b5="true")
    res = sec_form4.purchase_events("ZEPH", "c@x")
    assert all(e["plan_10b5_1"] for e in res["buys"]) and len(res["buys"]) == 2


def test_non_us_stock_makes_no_request(monkeypatch):
    monkeypatch.setattr(polite, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no request")))
    for sym in ("BTCUSDT", "GOLD", "EURUSD", "SPY", "^GSPC"):
        res = sec_form4.purchase_events(sym, "c@x")
        assert res["matched"] is False and "no insider data" in res["says"].lower()


def test_a_filing_where_the_company_is_the_owner_not_the_issuer_is_skipped(net):
    # the submissions list also holds Form 4s filed BY Zephyr about ANOTHER issuer's shares: those
    # have a different issuerCik and must not count as Zephyr insiders buying Zephyr.
    net["subs"] = _submissions([
        ("4", "0000111111-26-000020", "2026-11-01T12:00:00.000Z", "c1/form4.xml"),   # Zephyr is issuer
        ("4", "0000111111-26-000021", "2026-11-02T12:00:00.000Z", "c2/form4.xml")])  # another issuer
    net["xmls"]["000011111126000020"] = _form4([("111", "Jane")], [_txn("P", "A", 100, 3.0)], issuer_cik=111111)
    net["xmls"]["000011111126000021"] = _form4([("111", "Jane")], [_txn("P", "A", 999, 50.0)], issuer_cik=999999)
    res = sec_form4.purchase_events("ZEPH", "c@x")
    assert len(res["buys"]) == 1 and res["buys"][0]["usd"] == 300.0   # the other issuer's buy excluded


def test_a_deadline_stops_starting_fetches_and_reports_partial(net, monkeypatch):
    net["subs"] = _submissions([
        ("4", "0000111111-26-000030", "2026-11-01T12:00:00.000Z", "d1/form4.xml"),
        ("4", "0000111111-26-000031", "2026-11-02T12:00:00.000Z", "d2/form4.xml")])
    net["xmls"]["000011111126000030"] = _form4([("111", "Jane")], [_txn("P", "A", 1, 1.0)])
    net["xmls"]["000011111126000031"] = _form4([("222", "John")], [_txn("P", "A", 1, 1.0)])
    # a deadline already in the past: no XML is fetched, the result is partial, nothing counted
    res = sec_form4.purchase_events("ZEPH", "c@x", deadline=sec_form4.time.monotonic() - 1)
    assert res["partial"] is True and res["buys"] == []
    assert not any("form4.xml" in u for u in net["calls"])            # only the submissions request


def test_parsed_filings_are_cached_by_accession(net):
    net["subs"] = _submissions([("4", "0000111111-26-000040", "2026-11-01T12:00:00.000Z", "e1/form4.xml")])
    net["xmls"]["000011111126000040"] = _form4([("111", "Jane")], [_txn("P", "A", 10, 2.0)])
    first = sec_form4.purchase_events("ZEPH", "c@x")
    net["calls"].clear()
    again = sec_form4.purchase_events("ZEPH", "c@x", accessions=first["accessions"])
    assert len(again["buys"]) == 1
    assert not any("form4.xml" in u for u in net["calls"])            # XML not re-fetched


def test_doctype_in_form4_is_refused():
    body = b'<?xml version="1.0"?><!DOCTYPE ownershipDocument><ownershipDocument></ownershipDocument>'
    with pytest.raises(polite.SourceError, match="document type"):
        sec_form4.transactions(body)


def test_entity_in_form4_is_refused_even_in_utf16():
    xml = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "y">]><ownershipDocument>&a;</ownershipDocument>'
    for enc in ("utf-8", "utf-16"):
        with pytest.raises(polite.SourceError, match="document type|entity"):
            sec_form4.transactions(xml.encode(enc))


def test_insider_summary_windows_on_disclosure(net, monkeypatch):
    import time as _t
    now = 1_765_000_000          # a fixed "now"
    monkeypatch.setattr(_t, "time", lambda: now)
    recent = int((now - 10 * 86400)) * 1000
    old = int((now - 200 * 86400)) * 1000
    import datetime as dt

    def iso(ms):
        return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    net["subs"] = _submissions([
        ("4", "0000111111-26-000010", iso(recent), "b1/form4.xml"),
        ("4", "0000111111-26-000011", iso(old), "b2/form4.xml")])
    net["xmls"]["000011111126000010"] = _form4([("111", "Jane")], [_txn("P", "A", 100, 20.0, date="2026-01-01")])
    net["xmls"]["000011111126000011"] = _form4([("222", "John")], [_txn("P", "A", 100, 20.0, date="2026-01-01")])
    out = sec_form4.insider_summary("ZEPH", "c@x", days=90, cli=True)
    assert out["matched"] and out["distinct_buyers"] == 1 and out["buy_usd"] == 2000.0   # old one is outside 90 d
