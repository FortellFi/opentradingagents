"""CFTC positioning: exact contract-code mapping, net-%-of-open-interest parsing, and the
publication timing rule (never early) across a plain week, the daylight-saving change, a holiday
Friday and a known shutdown delay. Offline: the API answer is a made-up fixture; the one live-check
note is in the report. Markets here are real commodity codes read from the CFTC's own report."""
import datetime as dt
import json

import pytest

from dashboard.providers import cftc, polite


def test_code_mapping_is_exact_and_commodities_only():
    assert cftc.code_for("GOLD")[0] == "088691"
    assert cftc.code_for("XAUUSD")[0] == "088691"        # trailing fiat quote stripped
    assert cftc.code_for("xyz:SILVER")[0] == "084691"    # venue prefix stripped
    assert cftc.code_for("COPPER")[0] == "085692"
    assert cftc.code_for("WTI")[0] == "067651" and cftc.code_for("CRUDE")[0] == "067651"
    assert cftc.code_for("BRENT")[0] == "06765T"
    assert cftc.code_for("NATGAS")[0] == "023651" and cftc.code_for("GAS")[0] == "023651"
    for sym in ("AAPL", "BTCUSDT", "EURUSD", "SPY", "^GSPC", "PLATINUM"):
        assert cftc.code_for(sym) is None                # not a mapped commodity: no data


def test_net_pct_of_open_interest_parsed_and_bad_rows_skipped():
    body = json.dumps([
        {"report_date_as_yyyy_mm_dd": "2026-12-15T00:00:00.000", "open_interest_all": "1000",
         "noncomm_positions_long_all": "600", "noncomm_positions_short_all": "100"},   # net +500 = 50%
        {"report_date_as_yyyy_mm_dd": "2026-12-08T00:00:00.000", "open_interest_all": "0",
         "noncomm_positions_long_all": "5", "noncomm_positions_short_all": "1"},        # no OI: skipped
        {"report_date_as_yyyy_mm_dd": "bad", "open_interest_all": "10",
         "noncomm_positions_long_all": "5", "noncomm_positions_short_all": "1"},        # bad date: skipped
    ]).encode()
    rows = cftc._rows_from_json(body)
    assert len(rows) == 1 and rows[0]["net_pct"] == 50.0 and rows[0]["net"] == 500.0


def test_malformed_json_is_a_plain_error():
    with pytest.raises(polite.SourceError, match="valid JSON"):
        cftc._rows_from_json(b"not json")


# ----------------------------------------------------------- the timing rule (never early)

def _utc(y, m, d, h=cftc.KNOWN_AT_UTC_HOUR):
    return int(dt.datetime(y, m, d, h, tzinfo=dt.timezone.utc).timestamp())


def test_a_tuesday_report_is_known_that_weeks_friday_at_22_utc():
    # as-of Tue 2024-03-05, published Fri 2024-03-08 15:30 New York -> 22:00 UTC that day
    assert cftc._us_release_known_from("2024-03-05") == _utc(2024, 3, 8)


def test_known_at_is_never_before_the_report_date():
    for d in ("2024-01-02", "2024-07-02", "2024-11-26", "2019-05-07"):
        tue = int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
        assert cftc._us_release_known_from(d) > tue


def test_daylight_saving_does_not_make_it_early():
    # a summer (EDT) report: 22:00 UTC is 18:00 EDT, still after 15:30 New York
    got = cftc._us_release_known_from("2024-07-09")          # Tue -> Fri 2024-07-12
    assert dt.datetime.fromtimestamp(got, dt.timezone.utc) == dt.datetime(2024, 7, 12, 22, tzinfo=dt.timezone.utc)


def test_a_holiday_friday_pushes_to_the_next_business_day():
    # Veterans Day 2023 is observed Fri 2023-11-10; the report Tue 2023-11-07 is published Mon 13th
    got = cftc._us_release_known_from("2023-11-07")
    assert dt.datetime.fromtimestamp(got, dt.timezone.utc).date() == dt.date(2023, 11, 13)


def test_a_known_shutdown_delay_is_honoured_and_safely_late():
    # a report dated during the 2018-2019 shutdown is not known until the catch-up finished
    got = cftc._us_release_known_from("2019-01-08")
    assert dt.datetime.fromtimestamp(got, dt.timezone.utc).date() == dt.date(2019, 3, 15)


def test_twice_weekly_schedule_from_2026_12_14():
    # Wednesday carries the previous Monday; Friday carries the previous Wednesday (CFTC 9336-26),
    # confirmed against the live report dates (Mon 2026-12-14 -> Wed 2026-12-16).
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2026-12-14"), dt.timezone.utc).date() \
        == dt.date(2026, 12, 16)                                  # Monday -> that week's Wednesday
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2026-12-16"), dt.timezone.utc).date() \
        == dt.date(2026, 12, 18)                                  # Wednesday -> that week's Friday


def test_a_friday_report_in_the_new_schedule_is_never_known_the_same_day():
    # the old rule would have made a Friday report known that very Friday: it must wait for the next
    # release instead (the two-day floor pushes past Friday to the following Wednesday).
    got = dt.datetime.fromtimestamp(cftc._us_release_known_from("2027-01-08"), dt.timezone.utc).date()
    assert got > dt.date(2027, 1, 8) and got.weekday() in (2, 4)


def test_the_2025_appropriations_lapse_uses_the_announced_release():
    # from the CFTC table (later of 9138-25 and 9147-25): e.g. the 2025-11-04 report came out 12-09,
    # and the last backlogged report (2025-12-23) not until 2026-01-09. Never the original Friday.
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2025-11-04"), dt.timezone.utc).date() \
        == dt.date(2025, 12, 9)
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2025-12-23"), dt.timezone.utc).date() \
        == dt.date(2026, 1, 9)


def test_the_2023_ion_incident_and_carter_mourning_use_the_announced_release():
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2023-02-07"), dt.timezone.utc).date() \
        == dt.date(2023, 3, 3)                                    # ION backlog, issued 2023-03-03
    assert dt.datetime.fromtimestamp(cftc._us_release_known_from("2025-01-07"), dt.timezone.utc).date() \
        == dt.date(2025, 1, 13)                                   # Carter mourning closed 2025-01-09


def _released(report_date):
    return dt.datetime.fromtimestamp(cftc._us_release_known_from(report_date), dt.timezone.utc)


def test_christmas_week_2026_has_no_make_up_release():
    # the CFTC schedule lists Dec 23 and Dec 30 and nothing between; the business-day rule alone gave Dec 28
    assert _released("2026-12-23") == dt.datetime(2026, 12, 30, 22, tzinfo=dt.timezone.utc)
    assert _released("2026-12-21").date() == dt.date(2026, 12, 23)
    assert _released("2026-12-30").date() == dt.date(2027, 1, 4)


@pytest.mark.parametrize("report, release", [
    # announced by the CFTC (its Historical Special Announcements page)
    ("2008-12-22", "2008-12-29"), ("2008-12-30", "2009-01-05"), ("2014-12-23", "2014-12-30"),
    ("2015-06-30", "2015-07-06"), ("2020-12-21", "2020-12-28"), ("2021-06-15", "2021-06-21"),
    # by the same rule, not announced one by one
    ("2026-11-10", "2026-11-16"),   # Veterans Day on the Wednesday
    ("2026-11-24", "2026-11-30"), ("2024-11-26", "2024-12-02"),   # Thanksgiving: Monday, not the Friday after it
    ("2024-07-02", "2024-07-08"),   # the 4th on the Thursday
    ("2018-12-04", "2018-12-10"),   # closed on the Wednesday for President Bush
    ("2026-11-17", "2026-11-20"),   # a week without a holiday keeps its Friday
])
def test_a_holiday_between_the_report_and_its_release_delays_it(report, release):
    assert _released(report).date().isoformat() == release


#: Every release the CFTC lists for 2027 (its release schedule page, read 2026-12-29).
SCHEDULE_2027 = {1: "4 6 8 13 15 20 22 27 29", 2: "3 5 10 12 17 19 24 26", 3: "3 5 10 12 17 19 24 26 31",
                 4: "2 7 9 14 16 21 23 28 30", 5: "5 7 12 14 19 21 26 28", 6: "2 4 9 11 16 21 23 25 30",
                 7: "2 7 9 14 16 21 23 28 30", 8: "4 6 11 13 18 20 25 27", 9: "1 3 8 10 15 17 22 24 29",
                 10: "1 6 8 13 15 20 22 27 29", 11: "3 5 10 15 17 19 24 29", 12: "1 3 8 10 15 17 22 27 29"}


def test_every_2027_report_waits_for_the_day_the_cftc_lists():
    listed = [dt.date(2027, m, int(d)) for m, days in SCHEDULE_2027.items() for d in days.split()]
    day, got = dt.date(2026, 12, 30), []
    while len(got) < len(listed):
        if day.weekday() in (0, 2):                               # as of a Monday or a Wednesday
            got.append(_released(day.isoformat()).date())
        day += dt.timedelta(days=1)
    assert got == listed


def test_weekly_sample_keeps_one_point_per_week():
    day = 86_400_000
    base = int(dt.datetime(2026, 12, 14, tzinfo=dt.timezone.utc).timestamp() * 1000)
    # two reports in one ISO week (Mon and Wed) plus one the next week: the week keeps its latest
    pairs = [(base, 10.0), (base + 2 * day, 20.0), (base + 7 * day, 30.0)]
    assert cftc.weekly_sample(pairs) == [20.0, 30.0]


def test_rank_in_window_needs_enough_history():
    assert cftc.rank_in_window([1.0, 2.0, 3.0], 2.0) is None          # too few points
    vals = [float(i) for i in range(10)]
    assert cftc.rank_in_window(vals, 9.0) == 100.0 and cftc.rank_in_window(vals, 0.0) == 10.0


# ----------------------------------------------------------- report_series end to end (offline)

@pytest.fixture
def fake_net(monkeypatch):
    rows = [{"report_date_as_yyyy_mm_dd": f"2026-{m:02d}-03T00:00:00.000", "open_interest_all": "1000",
             "noncomm_positions_long_all": str(500 + m), "noncomm_positions_short_all": "100"}
            for m in range(1, 13)]

    def fake_get(url, *, source, allow_hosts, headers, bucket, timeout=20.0, max_bytes=0):
        assert cftc.HOST in url and "088691" in url      # queried by exact gold code
        return json.dumps(rows).encode()
    monkeypatch.setattr(polite, "get", fake_get)
    return rows


def test_report_series_maps_and_parses(fake_net):
    res = cftc.report_series("GOLD")
    assert res["matched"] and res["code"] == "088691" and len(res["rows"]) == 12
    assert all("known_at_ms" in r for r in res["rows"])


def test_report_series_unmapped_market_makes_no_request(monkeypatch):
    monkeypatch.setattr(polite, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no request")))
    res = cftc.report_series("AAPL")
    assert res["matched"] is False and "no positioning data" in res["says"].lower()


def test_reports_still_in_the_catch_up_after_a_shutdown_are_late_too():
    """Dated after the shutdown ended, but behind the queue: they must not count as on time."""
    import datetime as dt
    day = lambda d: dt.datetime.fromtimestamp(cftc.known_from_ms(d) / 1000, dt.timezone.utc).date().isoformat()
    for d in ("2019-02-05", "2019-02-12", "2019-02-19", "2019-02-26"):
        assert day(d) >= "2019-03-05", d          # on the normal schedule each would be that Friday
    assert day("2013-10-29") == "2013-11-08"
    assert day("2013-11-05") == "2013-11-08" and day("2019-03-12") == "2019-03-15"   # normal again


def test_early_years_wait_longer_than_the_weekly_rule():
    import datetime as dt
    known = dt.datetime.fromtimestamp(cftc.known_from_ms("1986-01-15") / 1000, dt.timezone.utc).date()
    assert (known - dt.date(1986, 1, 15)).days >= 14
