"""The screen command and /api/screen, offline: a GET reads only what is kept here, a run is a
deliberate POST that takes names only (never a file or a path), says how far it is and can be stopped."""
import json

import pytest

from dashboard import cli, data
from dashboard.providers import phoenix


@pytest.fixture
def no_outside(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("an outside request was made")
    for mod, name in ((phoenix, "_fetch"), (data, "load")):
        monkeypatch.setattr(mod, name, refuse)


def test_the_get_reads_only_what_is_kept_here(api, no_outside):
    code, body = api("/api/screen")
    assert code == 200 and body["last"] is None and "liquid-and-cheap" in body["presets"]
    assert any("not a list of what to buy" in w for w in body["warnings"])


def test_a_bad_rule_is_refused_with_the_measures(api, no_outside):
    code, body = api("/api/screen", {"symbols": "AAA,BBB", "candles": "phoenix", "rules": "vibes>=1"})
    assert code == 400 and "measures" in body["error"]


def test_screen_command_presets_and_last(capsys):
    cli.main(["screen", "--presets"])
    out = json.loads(capsys.readouterr().out)
    assert "liquid-and-cheap" in out["presets"] and out["warnings"]
    cli.main(["screen", "--last"])
    out = json.loads(capsys.readouterr().out)
    assert "No screen" in out["says"]
    with pytest.raises(SystemExit) as e:
        cli.main(["screen"])
    assert "--source" in str(e.value)


@pytest.mark.parametrize("body", [
    {"source": "csv:/etc/passwd", "candles": "csv:/etc/passwd"},
    {"symbols": "AAA,BBB", "candles": "-"},
    {"symbols": "AAA,BBB", "candles": "../data/x"},
    {"symbols": "AAA,BBB", "candles": "no-such-source"},
    {"symbols": "AAA,../../x", "candles": "phoenix"},
    {"universe": "../../etc/x"},
    {"symbols": "AAA,BBB", "candles": "phoenix", "venue": "../x"},
    {"symbols": "AAA,BBB", "candles": "phoenix", "max": "lots"},
])
def test_screen_from_the_page_takes_names_only(api, no_outside, body):
    code, out = api("/api/screen", body)
    assert code == 400 and out["error"]


def test_a_list_whose_source_hint_is_a_file_is_refused_from_the_page(api, no_outside, strat_home):
    d = strat_home / "universes"
    d.mkdir()
    (d / "made-up-list.json").write_text(json.dumps({"name": "made-up-list", "symbols": ["AAA", "BBB"],
                                                     "source_hint": "csv:/tmp/{symbol}.csv"}))
    code, out = api("/api/screen", {"universe": "made-up-list"})
    assert code == 400 and "not allowed from the page" in out["error"]


def test_the_cli_keeps_csv_sources(tmp_path, monkeypatch):
    from dashboard import screen
    for s in ("AAA", "BBB"):
        rows = ["ts,open,high,low,close,volume"] + [f"{1_700_000_000_000 + i * 86400000},1,1.01,0.99,{1 + (i % 5) / 100},100" for i in range(80)]
        (tmp_path / f"{s}.csv").write_text("\n".join(rows))
    monkeypatch.setattr(screen, "_running_symbols", lambda: [])
    res = screen.run(symbols=["AAA", "BBB"], candles=f"csv:{tmp_path}/{{symbol}}.csv", save=False)
    assert res["screened"] == 2 and res["too_little_data"] == 0


def test_a_screen_job_says_how_far_it_is_and_stops(api, monkeypatch, strat_home):
    import threading
    import time as _t
    from dashboard import screen
    go = threading.Event()

    def daily(source, symbol, bars=screen.BARS):
        go.wait(5)
        return [{"ts": i * 86_400_000, "open": 1, "high": 1.1, "low": 0.9, "close": 1 + i % 3 / 100, "volume": 9e6} for i in range(300)], True
    monkeypatch.setattr(screen, "daily", daily)
    monkeypatch.setattr(screen, "_running_symbols", lambda: [])
    assert api("/api/screen", {"stop": True})[1]["says"] == "Nothing is running."
    assert api("/api/screen", {"symbols": "AAA,BBB,CCC", "candles": "phoenix"})[1]["started"]
    for _ in range(100):
        got = api("/api/screen")[1]
        if got["job"].get("now"):
            break
        _t.sleep(0.02)
    assert got["job"]["done"] == 0 and got["job"]["total"] == 3 and got["part"]["status"] == "running"
    assert api("/api/screen", {"stop": True})[1]["stopping"]
    go.set()
    for _ in range(100):
        got = api("/api/screen")[1]
        if not got["job"]["running"]:
            break
        _t.sleep(0.02)
    assert got["part"]["stopped_by"] == "you" and got["part"]["done"] == 1 and got["last"] is None
    plan = api("/api/screen?plan=1&symbols=AAA,BBB&candles=phoenix")[1]["plan"]
    assert plan["markets"] == 2 and plan["order_usd"] > 0
    assert api("/api/screen?plan=1&symbols=..%2Fx&candles=phoenix")[1]["plan"] == {"known": False}


def test_the_screen_command_counts_on_stderr_and_answers_on_stdout(capsys, monkeypatch, strat_home):
    from dashboard import data as data_mod, screen
    monkeypatch.setattr(screen, "_running_symbols", lambda: [])
    monkeypatch.setattr(data_mod, "load", lambda *a, **k: [{"ts": i * 86_400_000, "open": 1, "high": 1.1, "low": 0.9,
                                                           "close": 1 + i % 3 / 100, "volume": 9e6} for i in range(300)])
    cli.main(["screen", "--symbols", ",".join(f"M{i:02d}" for i in range(12)), "--candles", "made-up"])
    cap = capsys.readouterr()
    assert json.loads(cap.out)["screened"] == 12
    assert cap.err.splitlines() == ["0 of 12 markets, reading M00", "10 of 12 markets, reading M10", "12 of 12 markets, done"]
