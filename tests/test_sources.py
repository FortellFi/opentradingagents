"""The Data page's source registry: the grouped list, switching an outside source on/off, the
contact requirement, the owner-only settings file, the test outcome, and that an off source makes
no request. The HTTP endpoints are exercised through the real dashboard server (the `api` fixture)."""
import stat

import pytest

from dashboard import sources, state
from dashboard.providers import polite, sec_edgar, treasury


def test_registry_groups_and_builtin_prices():
    ls = sources.list_sources()
    assert ls["groups"] == ("prices", "market_data", "economy", "filings", "news")
    ids = {r["id"] for r in ls["sources"]}
    assert {"binance", "phoenix", "yahoo"} <= ids          # built-in prices
    assert "sec-edgar" in ids and "us-treasury" in ids and "news-check" in ids
    prices = ls["by_group"]["prices"]
    assert prices and all(p["built_in"] and p["state"] == "built_in" and not p["can_toggle"] for p in prices)


def test_outside_sources_start_off():
    assert sources.status("sec-edgar")["state"] == "off"
    assert sources.status("us-treasury")["state"] == "off"
    assert sources.status("sec-edgar")["on"] is False


def test_sec_edgar_needs_a_contact():
    sources.change("sec-edgar", on=True)
    assert sources.status("sec-edgar")["state"] == "needs_contact"
    sources.change("sec-edgar", contact="you@example.com")
    s = sources.status("sec-edgar")
    assert s["state"] == "ready" and s["has_contact"] is True
    # the page only learns a masked form of the contact, never the full email
    assert s["contact_masked"] == "y***@example.com" and "contact" not in s


def test_treasury_ready_when_on():
    sources.change("us-treasury", on=True)
    assert sources.status("us-treasury")["state"] == "ready"


def test_builtin_cannot_be_changed():
    with pytest.raises(ValueError):
        sources.change("binance", on=False)


def test_contact_refused_for_source_that_takes_none():
    with pytest.raises(ValueError, match="does not take a contact"):
        sources.change("us-treasury", contact="x@y")


def test_settings_file_is_owner_only():
    sources.change("sec-edgar", on=True)
    p = state.home() / sources.SETTINGS_FILE
    assert p.exists()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    # written through a temp file, which must not be left behind world-readable
    assert not (state.home() / (sources.SETTINGS_FILE + ".tmp")).exists()


def test_two_changes_do_not_lose_each_other():
    # read-modify-write under the shared lock: a later change keeps the earlier one's field
    sources.change("sec-edgar", on=True)
    sources.change("sec-edgar", contact="you@example.com")
    s = sources.status("sec-edgar")
    assert s["on"] is True and s["has_contact"] is True


def test_contact_must_look_like_an_email_or_https():
    for bad in ["not an email", "a@b", "ftp://x.y", "two lines\nhere", "spaced out"]:
        with pytest.raises(ValueError):
            sources.change("sec-edgar", on=True, contact=bad)
    # an https contact is accepted
    sources.change("sec-edgar", on=True, contact="https://desk.example.com/contact")
    assert sources.status("sec-edgar")["contact_masked"] == "https://desk.example.com/…"


def test_on_must_be_a_real_boolean():
    with pytest.raises(ValueError, match="true or false"):
        sources.change("sec-edgar", on="false")


def test_change_is_journalled():
    sources.change("sec-edgar", on=True, says="turning it on for AAPL")
    j = [e for e in state.read_journal() if e.get("event") == "data_source"]
    assert j and j[-1]["source"] == "sec-edgar" and "AAPL" in j[-1]["says"]


def test_test_requires_on_and_contact():
    with pytest.raises(ValueError, match="off"):
        sources.test("sec-edgar")
    sources.change("sec-edgar", on=True)
    with pytest.raises(ValueError, match="contact"):
        sources.test("sec-edgar")


def test_test_records_outcome(monkeypatch):
    sources.change("sec-edgar", on=True, contact="you@example.com")
    monkeypatch.setattr(sec_edgar, "test", lambda contact: {"ok": True, "tickers": 3})
    res = sources.test("sec-edgar")
    assert res["ok"] and res["result"]["tickers"] == 3
    assert sources.status("sec-edgar")["last_update"] is not None

    def boom(contact):
        raise polite.SourceError("the SEC answered 429")
    monkeypatch.setattr(sec_edgar, "test", boom)
    res = sources.test("sec-edgar")
    assert res["ok"] is False and "429" in res["error"]
    assert sources.status("sec-edgar")["state"] == "error"


def test_off_source_makes_no_request(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("an off source must make no request")
    monkeypatch.setattr(polite, "get", boom)
    from dashboard import newsgate
    out = newsgate._filings_for_brief("AAPL")
    assert out["on"] is False


# ------------------------------------------------------------------ the HTTP endpoints

def test_api_sources_list(api):
    code, body = api("/api/sources", {})
    assert code == 200 and "sources" in body and body["groups"][0] == "prices"


def test_api_sources_and_filings_are_not_plain_gets(api):
    # a GET (no token exposure needed) must not reach these: another web page could otherwise
    # read settings or trigger an outside request in the user's name. They are POST-only now.
    assert api("/api/sources")[0] == 404
    assert api("/api/filings?symbol=AAPL")[0] == 404
    assert api("/api/rates")[0] == 404


def test_api_sources_toggle_and_contact(api):
    code, body = api("/api/sources", {"id": "sec-edgar", "on": True})
    assert code == 200 and body["status"]["state"] == "needs_contact"
    code, body = api("/api/sources", {"id": "sec-edgar", "contact": "you@example.com", "on": True})
    assert code == 200 and body["status"]["state"] == "ready"
    assert body["status"]["contact_masked"] == "y***@example.com"


def test_api_sources_rejects_non_boolean_on(api):
    code, body = api("/api/sources", {"id": "sec-edgar", "on": "false"})
    assert code == 400 and "true or false" in body["error"]


def test_api_sources_test(api, monkeypatch):
    monkeypatch.setattr(treasury, "test", lambda: {"ok": True, "days": 5, "latest_date": "2026-12-24"})
    api("/api/sources", {"id": "us-treasury", "on": True})
    code, body = api("/api/sources", {"id": "us-treasury", "test": True})
    assert code == 200 and body["ok"] and body["result"]["days"] == 5


def test_api_filings_off_makes_no_request(api, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("off source must not fetch")
    monkeypatch.setattr(polite, "get", boom)
    code, body = api("/api/filings", {"symbol": "AAPL"})
    assert code == 200 and body["on"] is False


# ---------------------------------------------------------- insider buying (SEC Form 4) source

def test_insider_source_is_registered_in_filings_off_by_default():
    ls = sources.list_sources()
    ids = {r["id"] for r in ls["sources"]}
    assert "sec-insiders" in ids
    row = next(r for r in ls["sources"] if r["id"] == "sec-insiders")
    assert row["group"] == "filings" and row["needs"] == "contact" and row["state"] == "off"


def test_insider_shares_the_sec_edgar_contact():
    # the contact is entered once, on SEC EDGAR, and insider buying uses it without asking again
    sources.change("sec-edgar", on=True, contact="you@example.com")
    sources.change("sec-insiders", on=True)
    s = sources.status("sec-insiders")
    assert s["state"] == "ready" and s["has_contact"] and s["contact_masked"] == "y***@example.com"
    assert "contact" not in s                                   # never the full value
    assert sources.contact_of("sec-insiders") == "you@example.com"


def test_setting_the_contact_via_insider_writes_it_on_sec_edgar():
    sources.change("sec-insiders", on=True, contact="d***@example.com".replace("***", "esk"))
    assert sources.contact_of("sec-edgar") == "desk@example.com"   # shared store, not a second copy
    assert sources.status("sec-insiders")["state"] == "ready"


def test_insider_test_needs_on_and_a_contact():
    with pytest.raises(ValueError, match="off"):
        sources.test("sec-insiders")
    sources.change("sec-insiders", on=True)
    with pytest.raises(ValueError, match="contact"):
        sources.test("sec-insiders")


# ---------------------------------------------------------- positioning (CFTC) source

def test_cftc_source_registered_in_market_data_off_by_default():
    ls = sources.list_sources()
    row = next((r for r in ls["sources"] if r["id"] == "cftc"), None)
    assert row is not None and row["group"] == "market_data"
    assert row["needs"] == "nothing" and row["state"] == "off"


def test_cftc_ready_when_on_no_contact():
    sources.change("cftc", on=True)
    s = sources.status("cftc")
    assert s["state"] == "ready" and s["has_contact"] is False


def test_api_positioning_off_makes_no_request(api, monkeypatch):
    from dashboard.providers import cftc
    monkeypatch.setattr(cftc, "report_series", lambda *a, **k: (_ for _ in ()).throw(AssertionError("off")))
    code, body = api("/api/positioning", {"symbol": "GOLD"})
    assert code == 200 and body["on"] is False
