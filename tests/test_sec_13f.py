"""SEC Form 13F big-fund holdings, offline. Every data set here is a small made-up zip built by the
test in the SEC's tab-delimited layout; no request reaches sec.gov. Managers, issuers and CUSIPs
are invented."""
import datetime as _dt
import os
import zipfile

import pytest

from dashboard import sources
from dashboard.providers import polite, sec_13f

SUB_H = ["ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"]
COV_H = ["ACCESSION_NUMBER", "REPORTCALENDARORQUARTER", "ISAMENDMENT", "AMENDMENTNO", "AMENDMENTTYPE",
         "FILINGMANAGER_NAME", "REPORTTYPE"]
INF_H = ["ACCESSION_NUMBER", "INFOTABLE_SK", "NAMEOFISSUER", "TITLEOFCLASS", "CUSIP", "FIGI", "VALUE",
         "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"]
CUS_A = "00000A101"      # made-up CUSIPs
CUS_B = "00000B202"
CUS_A2 = "00000A119"


def _tsv(header, rows):
    return "\n".join(["\t".join(header)] + ["\t".join(str(x) for x in r) for r in rows]) + "\n"


def make_zip(path, subs, covers, infos):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("SUBMISSION.tsv", _tsv(SUB_H, subs))
        zf.writestr("COVERPAGE.tsv", _tsv(COV_H, covers))
        zf.writestr("INFOTABLE.tsv", _tsv(INF_H, infos))
    return str(path)


def info(acc, cusip, value, shares, kind="SH", putcall="", sk=1, name="MADE UP CORP"):
    return [acc, sk, name, "COM", cusip, "", value, shares, kind, putcall]


WIN_DEC = {"id": "2025-12-01_2026-02-28", "start": "2025-12-01", "end": "2026-02-28",
           "file": "01dec2025-28feb2026_form13f.zip"}
WIN_SEP = {"id": "2025-09-01_2025-11-30", "start": "2025-09-01", "end": "2025-11-30",
           "file": "01sep2025-30nov2025_form13f.zip"}


# ------------------------------------------------------------------ windows and timing

def test_window_names_new_and_old_style():
    w = sec_13f.window_from_name("/files/x/01sep2026-30nov2026_form13f.zip")
    assert (w["start"], w["end"]) == ("2026-09-01", "2026-11-30")
    o = sec_13f.window_from_name("2013q2_form13f.zip")
    assert (o["start"], o["end"]) == ("2013-04-01", "2013-06-30")
    assert sec_13f.window_from_name("evil.zip") is None


def test_primary_quarter_is_the_one_whose_deadline_falls_in_the_window():
    assert sec_13f.primary_period(WIN_DEC) == "2025-12-31"
    assert sec_13f.primary_period(WIN_SEP) == "2025-09-30"
    assert sec_13f.primary_period(sec_13f.window_from_name("2023q1_form13f.zip")) == "2022-12-31"
    assert sec_13f.primary_period(sec_13f.window_from_name("2023q3_form13f.zip")) == "2023-06-30"


def test_known_only_after_the_window_closes_plus_the_lag():
    k = sec_13f.known_at_ms(WIN_DEC)
    end = _dt.datetime(2026, 2, 28, tzinfo=_dt.timezone.utc).timestamp() * 1000
    assert k == end + (sec_13f.POSTED_LAG_DAYS + 1) * 86_400_000
    # never the quarter end, never a filing date
    assert k > _dt.datetime(2026, 2, 14, tzinfo=_dt.timezone.utc).timestamp() * 1000


def test_listing_parses_links_sizes_and_sorts_newest_first():
    html = ('<a href="/files/structureddata/data/form-13f-data-sets/2013q2_form13f.zip">x</a> (1.87 MB)'
            '<a href="/files/datastandardsinnovation/data/form-13f-data-sets/01sep2026-30nov2026_form13f.zip">'
            'y</a> (104.09 MB) <a href="/files/../etc/01sep2026-30nov2026_form13f.zip">z</a>')
    rows = sec_13f.parse_listing(html)
    assert [r["id"] for r in rows] == ["2026-09-01_2026-11-30", "2013-04-01_2013-06-30"]
    assert rows[0]["size_mb"] == 104.09 and rows[0]["url"].startswith("https://www.sec.gov/files/")
    assert rows[0]["period"] == "2026-09-30"


def test_plan_states_the_size_and_skips_built_and_not_yet_known(tmp_path):
    rows = [{**WIN_DEC, "url": "https://www.sec.gov/a.zip", "size_mb": 90.0, "known_at_ms": 10},
            {**WIN_SEP, "url": "https://www.sec.gov/b.zip", "size_mb": None, "known_at_ms": 5},
            {"id": "future", "start": "x", "end": "y", "file": "f", "url": "u", "size_mb": 1.0,
             "known_at_ms": 10 ** 15}]
    p = sec_13f.plan(rows, 2, now_ms=100)
    assert [w["id"] for w in p["to_download"]] == [WIN_DEC["id"], WIN_SEP["id"]]
    assert p["download_mb"] == 90.0 + sec_13f.GUESS_MB and not p["size_known"]
    assert p["waiting"] == ["future"]


# ------------------------------------------------------------------ reading one data set

def _dec_zip(tmp_path):
    subs = [
        ["A-1", "10-FEB-2026", "13F-HR", 101, "31-DEC-2025"],     # plain
        ["B-1", "01-FEB-2026", "13F-HR", 202, "31-DEC-2025"],     # restated later
        ["B-2", "20-FEB-2026", "13F-HR/A", 202, "31-DEC-2025"],
        ["C-1", "05-FEB-2026", "13F-HR", 303, "31-DEC-2025"],     # plus new holdings
        ["C-2", "25-FEB-2026", "13F-HR/A", 303, "31-DEC-2025"],
        ["D-1", "03-FEB-2026", "13F-HR", 404, "31-DEC-2025"],     # duplicate original
        ["D-2", "04-FEB-2026", "13F-HR", 404, "31-DEC-2025"],
        ["E-1", "06-FEB-2026", "13F-NT", 505, "31-DEC-2025"],     # notice: no holdings
        ["F-1", "07-DEC-2025", "13F-HR/A", 606, "30-SEP-2025"],   # late, for an older quarter
    ]
    covers = [
        ["A-1", "31-DEC-2025", "N", "", "", "Alpha Made Up LP", "13F HOLDINGS REPORT"],
        ["B-1", "31-DEC-2025", "N", "", "", "Beta Made Up LLC", "13F HOLDINGS REPORT"],
        ["B-2", "31-DEC-2025", "Y", "1", "RESTATEMENT", "Beta Made Up LLC", "13F HOLDINGS REPORT"],
        ["C-1", "31-DEC-2025", "N", "", "", "Gamma\x07 Made Up", "13F HOLDINGS REPORT"],
        ["C-2", "31-DEC-2025", "Y", "1", "NEW HOLDINGS", "Gamma Made Up", "13F HOLDINGS REPORT"],
        ["D-1", "31-DEC-2025", "N", "", "", "Delta Made Up", "13F HOLDINGS REPORT"],
        ["D-2", "31-DEC-2025", "N", "", "", "Delta Made Up", "13F HOLDINGS REPORT"],
        ["E-1", "31-DEC-2025", "N", "", "", "Echo Made Up", "13F NOTICE"],
        ["F-1", "30-SEP-2025", "Y", "1", "RESTATEMENT", "Foxtrot Made Up", "13F HOLDINGS REPORT"],
    ]
    infos = [
        info("A-1", CUS_A, 1000, 100),
        info("A-1", CUS_A, 500, 50, sk=2),                 # two lines of one holding: summed, one holder
        info("A-1", CUS_A, 999, 10, putcall="Put"),        # option: left out
        info("A-1", CUS_A, 999, 10, kind="PRN"),           # principal amount: left out
        info("B-1", CUS_A, 9000, 900),                     # replaced by B-2
        info("B-2", CUS_A, 2000, 200),
        info("C-1", CUS_B, 300, 30),
        info("C-2", CUS_A, 400, 40),                       # new holdings adds
        info("D-1", CUS_A, 7000, 700),                     # replaced by D-2
        info("D-2", CUS_A, 100, 10),
        info("E-1", CUS_A, 5, 5),
        info("F-1", CUS_A, 8, 8),
    ]
    return make_zip(tmp_path / "dec.zip", subs, covers, infos)


def test_amendments_notices_options_and_bonds(tmp_path):
    res = sec_13f.read_window(_dec_zip(tmp_path), WIN_DEC, focus={"MADE": {CUS_A}})
    holders, shares, value = res["agg"][CUS_A]
    assert holders == 4                                   # A, B (restated), C (new holdings), D once
    assert shares == 150 + 200 + 40 + 10                  # B-1 and D-1 replaced, put and PRN left out
    assert value == 1500 + 2000 + 400 + 100               # dollars (filed after 2023-01-03)
    c = res["counts"]
    assert c["restatements"] == 1 and c["new_holdings"] == 1 and c["duplicate_originals"] == 1
    assert c["notices"] == 1 and c["put_call_rows"] == 1 and c["prn_rows"] == 1
    assert res["late"] == {"2025-09-30": {"filings": 1, "restatements": 1, "new_holdings": 0}}
    assert res["agg"][CUS_B] == [1, 30, 300.0]
    assert res["focus"]["MADE"]["202"] == [200, 2000.0]
    assert "\x07" not in res["managers"]["303"]           # untrusted names are cleaned


def test_thousands_before_2023_are_turned_into_dollars(tmp_path):
    w = {"id": "2022-10-01_2022-12-31", "start": "2022-10-01", "end": "2022-12-31", "file": "2022q4_form13f.zip"}
    z = make_zip(tmp_path / "old.zip",
                 [["O-1", "14-NOV-2022", "13F-HR", 1, "30-SEP-2022"],
                  ["O-2", "03-JAN-2023", "13F-HR", 2, "30-SEP-2022"]],
                 [["O-1", "30-SEP-2022", "N", "", "", "Old", "13F HOLDINGS REPORT"],
                  ["O-2", "30-SEP-2022", "N", "", "", "New", "13F HOLDINGS REPORT"]],
                 [info("O-1", CUS_A, 5, 100), info("O-2", CUS_A, 5000, 100)])
    res = sec_13f.read_window(z, w)
    assert res["period"] == "2022-09-30"
    assert res["agg"][CUS_A] == [2, 200, 10000.0]         # 5 thousand dollars + 5000 dollars


def test_a_zip_without_a_needed_file_is_a_plain_error(tmp_path):
    p = tmp_path / "bad.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("SUBMISSION.tsv", _tsv(SUB_H, []))
    with pytest.raises(polite.SourceError):
        sec_13f.read_window(str(p), WIN_DEC)


# ------------------------------------------------------------------ the local store and the numbers

def _store(windows_aggs, first_seen=None):
    """Save made-up windows: [(window, {cusip: [holders, shares, value]}, focus)]"""
    for w, agg, focus in windows_aggs:
        sec_13f.save_window({"window": {k: w[k] for k in ("id", "start", "end")},
                             "period": sec_13f.primary_period(w), "known_at_ms": sec_13f.known_at_ms(w),
                             "agg": agg, "names": {c: "MADE UP CORP" for c in agg},
                             "focus": focus or {}, "focus_cusips": {t: [CUS_A] for t in (focus or {})},
                             "managers": {"1": "Alpha Made Up", "2": "Beta Made Up", "3": "Gamma"},
                             "counts": {}, "late": {}}, first_seen_ms=first_seen)


def _map(tickers):
    sec_13f._save_map({"tickers": tickers, "conflicts": {}, "names": {}, "manual": {},
                       "built_at": 1, "files": []})


def test_holders_change_and_shares_change(tmp_path):
    _map({"MADE": [CUS_A]})
    _store([(WIN_SEP, {CUS_A: [10, 1000, 50_000.0]}, None),
            (WIN_DEC, {CUS_A: [12, 1100, 56_000.0]}, None)])
    rows = sec_13f.series_for("MADE")["rows"]
    assert rows[0]["fund_holders_chg"] is None            # no quarter before it built
    assert rows[1]["fund_holders"] == 12 and rows[1]["fund_holders_chg"] == 2
    assert rows[1]["fund_shares_chg_pct"] == 10.0


def test_a_split_is_never_reported_as_funds_buying(tmp_path):
    _map({"MADE": [CUS_A]})
    # 10-for-1: ten times the shares at about the same value
    _store([(WIN_SEP, {CUS_A: [10, 1000, 100_000.0]}, None),
            (WIN_DEC, {CUS_A: [10, 10_000, 101_000.0]}, None)])
    r = sec_13f.series_for("MADE")["rows"][1]
    assert r["fund_shares_chg_pct"] is None and "split" in r["why"]
    assert r["fund_holders_chg"] == 0                     # the holder count is not affected


def test_a_cusip_change_makes_the_shares_change_unknown(tmp_path):
    _map({"MADE": [CUS_A2, CUS_A]})
    _store([(WIN_SEP, {CUS_A: [10, 1000, 50_000.0]}, None),
            (WIN_DEC, {CUS_A2: [11, 1000, 50_000.0]}, None)])
    r = sec_13f.series_for("MADE")["rows"][1]
    assert r["fund_holders_chg"] == 1 and r["fund_shares_chg_pct"] is None and "CUSIP" in r["why"]


def test_an_unmapped_ticker_is_unknown_not_guessed(tmp_path):
    _map({"MADE": [CUS_A]})
    _store([(WIN_DEC, {CUS_A: [12, 1100, 56_000.0]}, None)])
    out = sec_13f.series_for("MADX")
    assert out["mapping"]["cusips"] == [] and "unknown" in out["mapping"]["why"]
    assert out["rows"][0]["fund_holders"] is None


def test_ticker_map_sets_conflicts_aside():
    rows = [("20261101", CUS_A, "MADE", "MADE UP CORP"), ("20261115", CUS_A2, "MADE", "MADE UP CORP"),
            ("20261101", CUS_B, "TWIN", "TWIN A"), ("20261101", CUS_B, "TWIX", "TWIN B"),
            ("20261101", "00000C303", "DUO", "x"), ("20261101", "00000C311", "DUO", "y")]
    m = sec_13f.ticker_map_from(rows)
    assert m["tickers"]["MADE"] == [CUS_A2, CUS_A]       # a CUSIP change, newest first
    assert "TWIN" in m["conflicts"] and "TWIX" in m["conflicts"]
    assert "DUO" in m["conflicts"]


def test_fails_to_deliver_file_is_read_pipe_delimited():
    text = ("SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE\n"
            f"20261102|{CUS_A}|MADE|100|MADE UP CORP|1.00\n"
            "20261102|bad|MADE|1|x|1\n"
            "Trailer record count 2\n")
    assert sec_13f.read_ftd(text) == [("20261102", CUS_A, "MADE", "MADE UP CORP")]


def test_a_cusip_you_give_wins_and_says_so(tmp_path):
    _map({})
    sec_13f.set_manual_cusip("MADE", CUS_A.lower())
    got = sec_13f.cusips_for("MADE")
    assert got == {"cusips": [CUS_A], "from": "you", "why": "the CUSIP you gave"}
    with pytest.raises(ValueError):
        sec_13f.set_manual_cusip("MADE", "short")


def test_summary_has_buyers_sellers_age_and_timing(tmp_path):
    _map({"MADE": [CUS_A]})
    _store([(WIN_SEP, {CUS_A: [2, 300, 3000.0]}, {"MADE": {"1": [100, 1000.0], "2": [200, 2000.0]}}),
            (WIN_DEC, {CUS_A: [2, 330, 3300.0]}, {"MADE": {"1": [250, 2500.0], "3": [80, 800.0]}})],
           first_seen=0)
    now = sec_13f.known_at_ms(WIN_DEC) + 5 * 86_400_000
    out = sec_13f.summary("MADE", now_ms=now)
    assert out["as_of_quarter"] == "2025-12-31" and out["age_days"] == 5.0
    assert out["fund_holders"] == 2 and out["fund_holders_chg"] == 0
    mv = out["movers"]
    assert mv["known"] and mv["buyers"][0]["cik"] == 1 and mv["buyers"][0]["shares_change"] == 150
    assert mv["sellers"][0]["cik"] == 2 and mv["sellers"][0]["sold_out"]
    assert any(b["cik"] == 3 and b["new"] for b in mv["buyers"])
    before = sec_13f.summary("MADE", now_ms=sec_13f.known_at_ms(WIN_DEC) - 1)
    assert before["as_of_quarter"] == "2025-09-30"          # the December data set was not known yet


# ------------------------------------------------------------------ downloads: disk, size, deletion

def test_disk_check_refuses_before_any_request(tmp_path, monkeypatch):
    monkeypatch.setattr(polite, "free_bytes", lambda p: 1_000_000_000)    # 1 GB free
    monkeypatch.setattr(polite._opener, "open", lambda *a, **k: pytest.fail("no request without space"))
    with pytest.raises(polite.SourceError, match="not enough free disk space"):
        polite.download("https://www.sec.gov/x.zip", tmp_path / "x.zip", source="sec-13f",
                        allow_hosts=["www.sec.gov"], headers={}, bucket=_NoWait(),
                        expect_bytes=100_000_000)


class _NoWait:
    def acquire(self, n=1.0):
        pass


class _Answer:
    def __init__(self, body, length=None):
        self._b, self.headers = body, {"Content-Length": str(length if length is not None else len(body))}

    def read(self, n=-1):
        out, self._b = (self._b, b"") if n < 0 else (self._b[:n], self._b[n:])
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_streams_caps_size_and_leaves_no_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(polite, "free_bytes", lambda p: 10 ** 13)
    monkeypatch.setattr(polite._opener, "open", lambda req, timeout=0: _Answer(b"x" * 100, length=10))
    dest = tmp_path / "d" / "x.zip"
    with pytest.raises(polite.SourceError, match="more than"):
        polite.download("https://www.sec.gov/x.zip", dest, source="sec-13f", allow_hosts=["www.sec.gov"],
                        headers={}, bucket=_NoWait(), max_bytes=50, chunk=8)
    assert not dest.exists() and not (tmp_path / "d" / "x.zip.part").exists()
    monkeypatch.setattr(polite._opener, "open", lambda req, timeout=0: _Answer(b"y" * 40))
    assert polite.download("https://www.sec.gov/x.zip", dest, source="sec-13f", allow_hosts=["www.sec.gov"],
                           headers={}, bucket=_NoWait(), max_bytes=50, chunk=8) == 40
    with pytest.raises(polite.SourceError, match="not an allowed host"):
        polite.download("https://example.com/x.zip", dest, source="sec-13f", allow_hosts=["www.sec.gov"],
                        headers={}, bucket=_NoWait())


def test_build_reads_each_zip_then_deletes_it(tmp_path, monkeypatch):
    src = _dec_zip(tmp_path)
    seen = []

    def fake_download(url, dest, **k):
        seen.append(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(src, "rb") as a, open(dest, "wb") as b:
            b.write(a.read())
        return 1
    monkeypatch.setattr(polite, "download", fake_download)
    w = {**WIN_DEC, "url": "https://www.sec.gov/f.zip", "size_mb": 1.0, "known_at_ms": 0}
    res = sec_13f.build("you@example.com", 1, focus={"MADE": {CUS_A}}, windows=[w])
    assert res["built"] == [WIN_DEC["id"]] and not res["failed"]
    assert seen and not os.path.exists(seen[0])            # the zip is gone
    kept = sec_13f.load_window(WIN_DEC["id"])
    assert kept["agg"][CUS_A][0] == 4 and "MADE" in kept["focus"]
    assert os.path.getsize(sec_13f._wpath(WIN_DEC["id"])) < 50_000     # small aggregates only


def test_switched_off_source_makes_no_request(monkeypatch):
    from dashboard import inputs
    monkeypatch.setattr(polite, "get", lambda *a, **k: pytest.fail("no request"))
    monkeypatch.setattr(polite, "download", lambda *a, **k: pytest.fail("no request"))
    assert not sources.is_on(sec_13f.SOURCE)
    per = inputs._funds_per_close("MADE", [1, 2, 3], live=True, now=None)
    assert per["state"].startswith("off") and all(r["fund_holders"] is None for r in per["rows"])
