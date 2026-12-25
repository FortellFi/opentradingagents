"""US Treasury rates: safe XML parsing (no DOCTYPE/entity), missing tenors, the timing rule across
weekends and holidays, and the value-at-a-time reader. Offline: XML is built in the test; no fetch."""
import datetime as dt

import pytest

from dashboard.providers import polite, treasury

FEED_HEAD = ('<?xml version="1.0" encoding="utf-8"?>'
             '<feed xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices"'
             ' xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"'
             ' xmlns="http://www.w3.org/2005/Atom">')


def _feed(rows):
    body = [FEED_HEAD]
    for date, tenors in rows:
        body.append("<entry><content><m:properties>")
        body.append(f'<d:NEW_DATE>{date}T00:00:00</d:NEW_DATE>')
        for name, field in treasury.TENORS.items():
            if name in tenors:
                body.append(f"<d:{field}>{tenors[name]}</d:{field}>")
        body.append("</m:properties></content></entry>")
    body.append("</feed>")
    return "".join(body).encode()


def test_parse_and_missing_tenors():
    body = _feed([("2024-01-02", {"3m": 5.46, "2y": 4.33, "10y": 3.95}),
                  ("2024-01-03", {"2y": 4.30})])   # a day missing 3m and 10y
    rows = treasury._rows_from_xml(body)
    assert [r["date"] for r in rows] == ["2024-01-02", "2024-01-03"]
    assert rows[0]["tenors"]["10y"] == 3.95
    assert "10y" not in rows[1]["tenors"] and rows[1]["tenors"]["2y"] == 4.30


def test_doctype_is_rejected():
    body = (FEED_HEAD + "<!DOCTYPE feed>" + "</feed>").encode()
    with pytest.raises(polite.SourceError, match="document type"):
        treasury._rows_from_xml(body)


def test_entity_is_rejected():
    body = ('<?xml version="1.0"?><!DOCTYPE lol [<!ENTITY a "x">]><feed></feed>').encode()
    with pytest.raises(polite.SourceError, match="document type"):
        treasury._rows_from_xml(body)


def test_malformed_xml_is_a_plain_error():
    with pytest.raises(polite.SourceError, match="not valid XML"):
        treasury._rows_from_xml(b"<feed><entry>")


def test_huge_entity_free_body_parses():
    rows = [(f"2024-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}", {"10y": 4.0, "2y": 3.8})
            for i in range(300)]
    out = treasury._rows_from_xml(_feed(rows))
    assert len(out) == 300


# ----------------------------------------------------------- the timing rule

def test_next_business_day_skips_weekend():
    # Friday 2024-01-05 -> Monday 2024-01-08
    assert treasury.next_business_day(dt.date(2024, 1, 5)) == dt.date(2024, 1, 8)


def test_next_business_day_skips_holiday():
    # Fri 2023-12-29 -> Mon 2024-01-01 is New Year's Day -> Tue 2024-01-02
    assert treasury.next_business_day(dt.date(2023, 12, 29)) == dt.date(2024, 1, 2)
    # Thanksgiving 2024 is Thu Nov 28; the day before, Wed Nov 27, rolls to Fri Nov 29
    assert treasury.next_business_day(dt.date(2024, 11, 27)) == dt.date(2024, 11, 29)


def test_known_from_is_next_business_day_at_six_utc():
    kf = treasury.known_from_epoch("2024-01-02")   # next business day Jan 3
    assert dt.datetime.fromtimestamp(kf, dt.timezone.utc) == dt.datetime(2024, 1, 3, 6, tzinfo=dt.timezone.utc)


def test_a_value_is_not_known_on_its_own_day():
    rows = [{"date": "2024-03-15", "tenors": {"10y": 4.2, "2y": 3.9}}]   # Friday
    noon_same = dt.datetime(2024, 3, 15, 18, tzinfo=dt.timezone.utc).timestamp()
    assert treasury.latest_known(noon_same, "10y", rows) is None
    # known only from Monday 2024-03-18 06:00 UTC
    later = dt.datetime(2024, 3, 18, 12, tzinfo=dt.timezone.utc).timestamp()
    got = treasury.latest_known(later, "10y", rows)
    assert got and got[0] == "2024-03-15" and got[1] == 4.2


def test_latest_known_takes_the_most_recent_known():
    rows = [{"date": "2024-03-13", "tenors": {"10y": 4.0}},
            {"date": "2024-03-14", "tenors": {"10y": 4.1}},
            {"date": "2024-03-15", "tenors": {"10y": 4.2}}]
    # at Fri 2024-03-15 12:00 UTC, the 14th is known (from the 15th), the 15th is not yet
    t = dt.datetime(2024, 3, 15, 12, tzinfo=dt.timezone.utc).timestamp()
    got = treasury.latest_known(t, "10y", rows)
    assert got[0] == "2024-03-14" and got[1] == 4.1


def test_series_for_gives_gap():
    rows = [{"date": "2024-03-13", "tenors": {"10y": 4.3, "2y": 4.0}}]
    t = dt.datetime(2024, 3, 20, 12, tzinfo=dt.timezone.utc).timestamp()
    out = treasury.series_for([t], "10y", rows)
    assert out[0]["value"] == 4.3 and out[0]["ten_minus_two"] == pytest.approx(0.3)


def test_unknown_tenor():
    with pytest.raises(ValueError, match="unknown tenor"):
        treasury.latest_known(0, "4d", [])
