"""The funds and mood commands and the new data routes, offline. A page's GET reads what is stored
here and never reaches outside; a POST is a deliberate action and checks its source first. Data is
made up."""
import json

import pytest

from dashboard import cli, inputs, sources
from dashboard.providers import cftc, fear_greed, gdelt, polite, sec_13f, sec_form4


@pytest.fixture
def no_outside(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("an outside request was made")
    for mod, name in ((polite, "get"), (polite, "download"), (gdelt, "fetch_days"), (fear_greed, "fetch")):
        monkeypatch.setattr(mod, name, refuse)


def test_gets_read_only_what_is_stored(api, no_outside):
    for sid in ("sec-13f", "gdelt", "crypto-fng"):
        sources.change(sid, on=True)
    code, body = api("/api/funds?symbol=MADE")
    assert code == 200 and body["on"] and "build" in body["says"]
    code, body = api("/api/mood?symbol=MADE&phrase=Made%20Up%20Corp")
    assert code == 200 and body["news"]["known"] is False and body["crypto_mood"]["known"] is False


def test_posts_are_deliberate_and_check_their_source(api, no_outside):
    code, body = api("/api/funds", {"symbol": "MADE"})
    assert code == 200 and body["on"] is False
    sources.change("sec-13f", on=True)
    code, body = api("/api/funds", {"symbol": "MADE"})
    assert body["ready"] is False and "contact" in body["says"]


def test_funds_build_needs_the_source_and_names_the_next_step(capsys, no_outside):
    with pytest.raises(SystemExit) as e:
        cli.main(["funds", "MADE", "--build"])
    assert "sources --on sec-13f" in str(e.value)
    sources.change("sec-13f", on=True)
    with pytest.raises(SystemExit) as e:
        cli.main(["funds", "MADE", "--build"])
    assert "--contact" in str(e.value)


def test_more_quarters_than_the_default_states_the_size_first(capsys, monkeypatch):
    sources.change("sec-13f", on=True)
    sources.change("sec-edgar", contact="you@example.com")
    sec_13f._save_map({"tickers": {"MADE": ["00000A101"]}, "conflicts": {}, "names": {}, "manual": {},
                       "built_at": 4_000_000_000, "files": []})
    wins = [{"id": f"w{i}", "start": "2025-01-01", "end": "2025-03-31", "file": f"w{i}.zip",
             "url": "https://www.sec.gov/w.zip", "size_mb": 90.0, "known_at_ms": 0} for i in range(6)]
    monkeypatch.setattr(sec_13f, "list_windows", lambda contact: wins)
    monkeypatch.setattr(polite, "download", lambda *a, **k: pytest.fail("no download without --yes"))
    cli.main(["funds", "MADE", "--build", "--quarters", "6"])
    out = json.loads(capsys.readouterr().out)
    assert out["needs_yes"] and out["plan"]["download_mb"] == 540.0 and "--yes" in out["says"]


def test_mood_saves_words_and_cached_makes_no_request(capsys, no_outside):
    sources.change("gdelt", on=True)
    cli.main(["mood", "MADE", "--phrase", "Made Up Corp", "--save", "--cached"])
    out = json.loads(capsys.readouterr().out)
    assert out["news"]["query_sent"] == '"Made Up Corp"' and inputs.saved_phrases()["MADE"] == "Made Up Corp"
    cli.main(["mood", "MADE", "--cached"])
    out = json.loads(capsys.readouterr().out)
    assert out["news"]["phrase"] == "Made Up Corp"
    cli.main(["mood", "OTHR", "--cached"])
    out = json.loads(capsys.readouterr().out)
    assert "never searched on its own" in out["news"]["says"]


def test_mood_reads_once_and_stores_for_strategies(capsys, monkeypatch):
    sources.change("gdelt", on=True)
    sources.change("crypto-fng", on=True)
    import time as _t
    now = _t.time() * 1000
    day0 = int(now // 86_400_000 - 10) * 86_400_000
    monkeypatch.setattr(gdelt, "fetch_days", lambda phrase, a, b, timeout=20.0, now_ms=None, deadline=None:
                        [[day0 + i * 86_400_000, -1.5, 3] for i in range(10)])
    monkeypatch.setattr(fear_greed, "fetch", lambda timeout=20.0: [[day0, 30.0, "Fear"]])
    cli.main(["mood", "MADE", "--phrase", "Made Up Corp"])
    out = json.loads(capsys.readouterr().out)
    assert out["news"]["known"] and out["news"]["news_tone"] == -1.5, out
    assert out["news"]["attribution"].startswith("News tone from the GDELT Project")
    assert out["crypto_mood"]["attribution"].startswith("Crypto Fear and Greed Index by alternative.me")
    assert "Bitcoin" in out["crypto_mood"]["scope"] or "Bitcoin" in out["crypto_mood"]["says"]
    snap = inputs.cached_fixed("news", f"MADE-{gdelt.phrase_key('Made Up Corp')}")
    assert len(snap["payload"]["rows"]) == 10


def test_funds_and_mood_check_their_symbol(api, no_outside):
    sources.change("sec-13f", on=True)
    assert api("/api/funds", {"symbol": "../x"})[0] == 400
    assert api("/api/funds", {"symbol": "MADE", "quarters": "many"})[0] in (200, 400)
    assert api("/api/mood?symbol=..%2Fx")[0] == 400
    assert api("/api/mood", {"symbol": "a b"})[0] == 400


def test_insiders_and_positioning_check_their_source_first(api, no_outside, capsys):
    assert api("/api/insiders", {"symbol": "MADE"})[1]["on"] is False
    assert api("/api/positioning", {"symbol": "GOLD"})[1]["on"] is False
    sources.change("sec-insiders", on=True)
    code, body = api("/api/insiders", {"symbol": "MADE"})
    assert code == 200 and body["ready"] is False and "contact" in body["says"]
    with pytest.raises(SystemExit) as e:
        cli.main(["insiders", "MADE"])
    assert "sources --on sec-edgar --contact" in str(e.value)
    with pytest.raises(SystemExit) as e:
        cli.main(["positioning", "GOLD"])
    assert "sources --on cftc" in str(e.value)


def test_a_source_that_fails_is_a_plain_answer_not_a_broken_page(api, monkeypatch):
    sources.change("cftc", on=True)
    sources.change("sec-insiders", on=True)
    sources.change("sec-edgar", contact="you@example.com")

    def down(*a, **k):
        raise polite.SourceError("the source answered 503")
    monkeypatch.setattr(cftc, "report_series", down)
    monkeypatch.setattr(sec_form4, "purchase_events", down)
    for path, sym in (("/api/positioning", "GOLD"), ("/api/insiders", "MADE")):
        code, body = api(path, {"symbol": sym})
        assert code == 200 and "503" in body["error"] and body["says"].startswith("Could not reach")


def test_new_routes_need_the_page_token():
    """Every new POST goes through the same token check as the rest (one check, before the routes)."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "dashboard" / "dashboard.py").read_text()
    post = src.index("def do_POST")
    check = src.index("self._token_ok()", post)
    for path in ("/api/insiders", "/api/positioning", "/api/funds", "/api/mood"):
        assert src.index(f'u.path == "{path}"', post) > check


def test_a_build_that_could_not_read_a_data_set_says_so(api, monkeypatch):
    import time as _t
    from dashboard import dashboard as dash
    sources.change("sec-13f", on=True)
    sources.change("sec-edgar", contact="you@example.com")
    monkeypatch.setattr(sec_13f, "build_map", lambda contact: {})
    monkeypatch.setattr(sec_13f, "build", lambda *a, **k: {
        "built": ["w1"], "failed": [{"window": "w2", "error": "sec-13f answered 503"}], "plan": {}})
    dash._JOBS.clear()
    assert api("/api/funds", {"symbol": "MADE", "confirm": True})[1]["started"]
    for _ in range(100):
        job = api("/api/funds?symbol=MADE")[1]["job"]
        if not job["running"]:
            break
        _t.sleep(0.02)
    assert job["error"].startswith("1 of 2 data set(s) could not be read (sec-13f answered 503)")
    dash._JOBS.clear()
