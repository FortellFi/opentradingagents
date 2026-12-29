"""The book recorder (dashboard/book_record.py): off by default and silent then, snapshots at fixed
times spread out, gaps written as gaps, a rate limit pauses it, a failure never reaches trading,
storage one file per market per month with a size cap and retention, and a read-back that says
when each snapshot was known.

Made-up books and markets only; the clock is a test clock, nothing waits in real time."""
import gzip
import json

import pytest

from dashboard import book_record, orderbook, state

SRC = "made-up-book"
HOUR = 3_600_000
T0 = 1_798_362_000_000   # a made-up hour, to the millisecond


@pytest.fixture
def src(strat_home):
    orderbook.register(SRC, lambda m, **k: {})
    yield
    with orderbook._LOCK:
        orderbook._READERS.pop(SRC, None)


def made_up(read_ms, mid=100.0):
    bk = orderbook.normalize([[mid - 0.05, 10.0], [mid - 1.0, 100.0]], [[mid + 0.05, 10.0], [mid + 1.0, 100.0]])
    bk.update({"read_ms": read_ms, "seq": 7, "session": "always", "stale": False})
    return bk


class Clock:
    def __init__(self, ms):
        self.ms = ms

    def __call__(self):
        return self.ms / 1000


def recorder(clock, reads, fail=None):
    def read(source, market, timeout_s=5.0, keep_tokens=0.0):
        reads.append((source, market, keep_tokens))
        if fail:
            raise fail.pop(0) if isinstance(fail, list) else fail
        return made_up(int(clock() * 1000))
    return book_record.Recorder(reader=read, clock=clock)


def run_hour(rec, clock, markets, until_s=400):
    """Tick through one hour's slot the way the dashboard thread does (it sleeps the answers)."""
    start = clock.ms
    while clock.ms < start + until_s * 1000:
        nap = rec.tick(markets)
        clock.ms += int(max(nap, 1.0) * 1000)


def test_off_by_default_reads_nothing_and_asks_nothing(src):
    reads = []
    clock = Clock(T0 + 10_000)
    asked = []
    nap = recorder(clock, reads).tick(lambda: asked.append(1) or [(SRC, "A")])
    assert nap == 60.0 and reads == [] and asked == []
    assert book_record.status()["on"] is False and "off" in book_record.status()["says"]


def test_snapshots_at_fixed_times_spread_out_and_leaving_room_for_trading(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0)
    rec = recorder(clock, reads)
    run_hour(rec, clock, [(SRC, "A"), (SRC, "B"), (SRC, "C")])
    assert [m for _s, m, _k in reads] == ["A", "B", "C"]
    assert all(k == book_record.KEEP_TOKENS for _s, _m, k in reads)
    rows = {m: book_record.history(SRC, m)["rows"] for m in "ABC"}
    times = [rows[m][0]["known_ms"] - T0 for m in "ABC"]
    assert times[0] >= book_record.OFFSET_S * 1000 and times[1] - times[0] >= book_record.SPACING_S * 1000
    r = rows["A"][0]
    assert r["bid"] == 99.95 and r["ask"] == 100.05 and r["bid_10"] == round(99.95 * 10, 2)
    assert r["ask_200"] == round(100.05 * 10 + 101.0 * 100, 2) and r["open_interest"] is None
    run_hour(rec, clock, [(SRC, "A"), (SRC, "B"), (SRC, "C")])   # the rest of the hour: nothing more
    assert len(reads) == 3


def test_a_missed_stretch_is_one_gap_row_and_reading_back_says_when_known(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0)
    rec = recorder(clock, reads)
    run_hour(rec, clock, [(SRC, "A")])
    clock.ms = T0 + 5 * HOUR          # the dashboard was closed for four hours
    run_hour(rec, clock, [(SRC, "A")])
    h = book_record.history(SRC, "A")
    assert len(h["rows"]) == 2 and h["gaps"] == [{"from_ms": T0 + HOUR, "to_ms": T0 + 4 * HOUR, "why": "not running"}]
    # a test standing at T0 + 3 h may only use what was known by then
    known = [r for r in h["rows"] if r["known_ms"] <= T0 + 3 * HOUR]
    assert len(known) == 1
    assert book_record.history(SRC, "A", start_ms=T0 + HOUR)["rows"][0]["known_ms"] > T0 + 5 * HOUR


def test_a_rate_limit_pauses_the_recorder_and_is_a_gap(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0)
    until = T0 / 1000 + 1800
    rec = recorder(clock, reads, fail=[orderbook.RateLimited("the venue has rate-limited us", until)])
    run_hour(rec, clock, [(SRC, "A"), (SRC, "B")])
    assert len(reads) == 1                        # B was not asked while paused
    st = json.loads((state.home() / book_record.STATE_FILE).read_text())
    assert st["paused_until"] == until
    gaps = book_record.history(SRC, "A")["gaps"]
    assert gaps and gaps[0]["why"].startswith("rate limited")


def test_a_busy_budget_waits_then_gives_up_as_a_gap(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0)
    rec = recorder(clock, reads, fail=orderbook.BudgetBusy("busy"))
    run_hour(rec, clock, [(SRC, "A")], until_s=book_record.GIVE_UP_S + 120)
    assert len(reads) > 3                         # tried again and again within the slot
    assert book_record.history(SRC, "A")["gaps"][0]["why"].startswith("busy")


def test_any_failure_is_a_gap_and_never_raises(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0)
    rec = recorder(clock, reads, fail=[RuntimeError("made-up failure")])
    run_hour(rec, clock, [(SRC, "A")])
    assert book_record.history(SRC, "A")["gaps"][0]["why"] == "made-up failure"


def test_first_start_late_in_the_hour_just_waits_for_the_next(src):
    book_record.set_rule({"on": True}, source="cli")
    reads = []
    clock = Clock(T0 + 30 * 60_000)
    rec = recorder(clock, reads)
    rec.tick([(SRC, "A")])
    assert reads == [] and book_record.history(SRC, "A") == {"rows": [], "gaps": []}


def test_finished_months_are_compressed_and_old_ones_deleted(src):
    book_record.set_rule({"on": True, "keep_months": 2}, source="cli")
    d = state.home() / book_record.FOLDER / SRC / "A"
    d.mkdir(parents=True)
    (d / "2020-01.csv").write_text("known_ms\n1\n")
    book_record._write(SRC, "A", {"known_ms": T0 - 40 * 86_400_000, "gap": "made up", "gap_to_ms": 1})
    book_record._write(SRC, "A", {"known_ms": T0, "gap": "made up", "gap_to_ms": 1})
    names = sorted(p.name for p in d.iterdir())
    assert any(n.endswith(".csv.gz") for n in names) and any(n.endswith(".csv") and n != "2020-01.csv" for n in names)
    book_record._prune(2, T0)
    assert "2020-01.csv" not in {p.name for p in d.iterdir()}
    gz = next(p for p in d.iterdir() if p.suffix == ".gz")
    assert b"made up" in gzip.decompress(gz.read_bytes())
    assert len(book_record.history(SRC, "A")["gaps"]) == 2


def test_the_size_cap_stops_saving_and_warns(src, monkeypatch):
    book_record.set_rule({"on": True, "size_cap_mb": 10}, source="cli")
    monkeypatch.setattr(book_record, "size_on_disk", lambda: 9_000_000)
    assert "over 80%" in book_record.status()["size_warning"]
    monkeypatch.setattr(book_record, "size_on_disk", lambda: 11_000_000)
    reads = []
    assert recorder(Clock(T0 + 10_000), reads).tick([(SRC, "A")]) == 300.0 and reads == []
    assert "size cap" in book_record.status()["size_warning"]


def test_markets_named_or_from_strategies_with_a_cap(src):
    with pytest.raises(ValueError, match="no order book"):
        book_record.set_rule({"markets": ["nowhere:BTC"]}, source="cli")
    with pytest.raises(ValueError, match="cap"):
        book_record.set_rule({"markets": [f"{SRC}:M{i}" for i in range(3)], "cap": 2}, source="cli")
    with pytest.raises(ValueError, match="not a market name"):
        book_record.set_rule({"markets": [f"{SRC}:../x"]}, source="cli")
    st = book_record.set_rule({"on": True, "markets": [f"{SRC}:B", f"{SRC}:A"]}, source="cli")
    assert st["markets_now"] == [f"{SRC}:A", f"{SRC}:B"] and st["markets_from"] == "named"
    rule = book_record.load()["rule"]
    assert book_record.choose_markets({**rule, "markets": None, "cap": 2},
                                      [(SRC, "Z"), (SRC, "A"), (SRC, "M"), ("no-book", "X")]) == [(SRC, "A"), (SRC, "M")]


def test_requests_a_day_and_size_estimate_are_stated(src):
    assert book_record.requests_per_day(50) == {"book_reads": 1200, "hours_reads_at_most": 100, "total_at_most": 1300}
    est = book_record.size_estimate(50)
    assert 0.3 < est["mb_per_market_year"] < 2.0 and est["mb_per_year"] == pytest.approx(est["mb_per_market_year"] * 50, rel=0.01)


def test_cli_book_record(src, capsys):
    from dashboard import cli
    cli.main(["book-record", "on"])
    assert json.loads(capsys.readouterr().out)["book_record"]["on"] is True
    cli.main(["book-record", "markets", f"{SRC}:A"])
    assert json.loads(capsys.readouterr().out)["book_record"]["markets"] == [f"{SRC}:A"]
    cli.main(["book-record", "markets", "--strategies"])
    assert json.loads(capsys.readouterr().out)["book_record"]["markets"] is None
    cli.main(["book-record", "size", "--estimate-markets", "50"])
    out = json.loads(capsys.readouterr().out)
    assert out["estimate"]["markets"] == 50 and "MB a year" in out["says"]
    cli.main(["book-record", "off"])
    assert "off" in json.loads(capsys.readouterr().out)["says"]


def test_api_book_record_view_and_change(api, src):
    code, res = api("/api/book-record")
    assert code == 200 and res["book_record"]["on"] is False
    code, res = api("/api/book-record", {"on": True, "cap": 5})
    assert code == 200 and res["book_record"]["on"] is True and res["book_record"]["cap"] == 5
