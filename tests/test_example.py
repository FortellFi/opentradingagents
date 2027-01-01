"""The one example strategy that comes with the app (example.py): real, on paper once after the yes to a first run, removed like any
other, and never a find: not counted, not learned from, not known to new ideas and never said to be ready for real money."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))

from dashboard import (auto_draft, auto_ideas as ai, cli, codecheck, deployments, example, first_run as fr, idea_brief, idea_memory,  # noqa: E402
                       next_step, paper, sceptic, spec, state)
from test_first_run import fresh, quick, ready, run_cli, step, steps  # noqa: E402,F401 - fixtures


@pytest.fixture
def prices(quick, monkeypatch):  # noqa: F811
    """Every source knows the market, and says which one was asked."""
    asked = []
    monkeypatch.setattr(auto_draft, "bars_of", lambda src, m, tf, n, stop=None: asked.append((src, m, tf)) or 400)
    return asked


def look(e):
    """One look of the engine, and what it started besides an idea."""
    e.tick()
    if e.adding:
        e.adding.join(20)
        assert not e.adding.is_alive()
    if e.thread:
        e.thread.join(20)
    return ai.status()


def begin(e):
    fr.start("dashboard")
    return look(e)


def on_paper():
    return [(r["strategy"], r["symbol"], r["mode"]) for r in deployments.load()]


THE_ROW = [("example-ma-cross", "BTCUSDT", "paper")]


# ------------------------------------------------------------------ the strategy itself

def test_it_is_a_plain_strategy_that_passes_the_apps_own_checks_and_says_what_it_is():
    assert example._place("binance") and not example._place("binance")
    s = spec.get(example.NAME)
    assert (s.markets, s.timeframe, s.lookback, s.risk["allow_short"]) == ([example.MARKET], example.TIMEFRAME, example.LOOKBACK, False)
    assert "not a find and not a recommendation" in s.description and not s.warnings and s.data is None
    assert codecheck.check(s)["errors"] == []


def test_it_buys_the_cross_up_with_a_stop_and_leaves_on_the_cross_down():
    example._place("binance")
    s = spec.get(example.NAME)
    down, up = [200 - i for i in range(80)], [121 + 2 * i for i in range(80)]
    cs = [{"ts": i, "open": c, "high": c + 1, "low": c - 1, "close": float(c), "volume": 1.0} for i, c in enumerate(down + up)]
    said = [s.generate(cs[:i], "flat") for i in range(1, len(cs) + 1)]
    longs = [i for i, x in enumerate(said) if x["action"] == "long"]
    assert len(longs) == 1 and longs[0] > 80 and said[longs[0]]["stop"] == pytest.approx(cs[longs[0]]["close"] * 0.95)
    assert {x["action"] for x in said} == {"long", "hold"}
    assert s.generate(cs[:80], "long")["action"] == "flat" and s.generate(cs, "long")["action"] == "hold"


# ------------------------------------------------------------------ added once

def test_after_the_yes_it_is_on_paper_beside_the_first_ideas(quick, prices):  # noqa: F811
    assert look(quick)["example"] is None and on_paper() == []          # nothing before the yes
    st = begin(quick)
    assert on_paper() == THE_ROW and st["example"] == {"name": "example-ma-cross", "market": "BTCUSDT", "state": "paper"}
    assert prices == [("binance", "BTCUSDT", "4h")]
    assert st["first_run"]["done"] == 1 and st["tally"]["tried"] == 1 and st["tally"]["passed"] == 0 and st["tally"]["listed"] == 1
    st = [look(quick) for _ in range(6)][-1]
    assert st["first_run"]["state"] == "done" and st["example"] and on_paper() == THE_ROW
    assert "0 passed" in st["first_run"]["says"] and st["counts"]["candidates"] == 0 and st["parts"].get("paper") in (0, None)


def test_a_source_without_the_market_is_passed_over_and_the_next_one_is_written_down(quick, monkeypatch):  # noqa: F811
    monkeypatch.setattr(auto_draft, "bars_of", lambda src, *a, **k: 400 if src == "phoenix" else 0)
    begin(quick)
    assert on_paper() == THE_ROW and spec.get(example.NAME).data == "phoenix"


def test_without_prices_the_first_run_goes_on_without_it_for_good(quick, monkeypatch):  # noqa: F811
    st = begin(quick)
    assert st["example"] is None and on_paper() == [] and not example._folder().exists() and st["first_run"]["done"] == 1
    monkeypatch.setattr(auto_draft, "bars_of", lambda *a, **k: 400)
    assert [look(quick) for _ in range(6)][-1]["first_run"]["state"] == "done" and on_paper() == []


def test_a_check_the_person_wants_before_paper_holds_and_leaves_nothing_behind(quick, prices, monkeypatch):  # noqa: F811
    def hold(*a, **k):
        raise sceptic.Hold("not reviewed")
    monkeypatch.setattr(sceptic, "may_start", hold)
    st = begin(quick)
    assert st["example"] is None and on_paper() == [] and not example._folder().exists() and st["first_run"]["done"] == 1


@pytest.mark.parametrize("why", ["a strategy", "used before"])
def test_somebody_with_a_strategy_or_who_used_auto_ideas_gets_none(quick, prices, strategy_factory, why):  # noqa: F811
    if why == "a strategy":
        strategy_factory(name="sample-trend")
    else:
        ai.set_settings({"on": True}, "dashboard", page=True)
    begin(quick)
    assert on_paper() == [] and prices == [] and "example" not in ai._read()["state"]


def test_removed_it_never_comes_back(quick, prices, api):  # noqa: F811
    begin(quick)
    code, _ = api("/api/discard", {"strategy": example.NAME, "symbol": example.MARKET})
    assert code == 200 and on_paper() == [] and ai.status()["example"] is None
    fr.stop("dashboard")
    fr.start("dashboard")
    steps(quick, 6)
    ai.Engine()._add_example()
    fr.more(True, "dashboard")
    look(quick)
    assert on_paper() == [] and prices == [("binance", "BTCUSDT", "4h")]


def test_a_restart_while_it_is_added_adds_it_once(quick, prices):  # noqa: F811
    fr.start("dashboard")
    stop = threading.Event()
    stop.set()
    assert example.add(ai._update, stop) is False and example.wanted(ai._read()["state"])      # the app ended before
    look(quick)
    assert on_paper() == THE_ROW
    assert example.add(ai._update, threading.Event()) is False and on_paper() == THE_ROW


def test_turned_off_at_once_it_is_not_added(quick, prices):  # noqa: F811
    fr.start("dashboard")
    ai.set_settings({"on": False}, "dashboard", page=True)
    look(quick)
    ai.set_settings({"on": True}, "dashboard", page=True)
    look(quick)
    assert on_paper() == [] and prices == []


# ------------------------------------------------------------------ until when it is shown

def test_a_real_strategy_on_paper_takes_its_place_once_the_first_run_ended(quick, prices, strategy_factory):  # noqa: F811
    begin(quick)
    strategy_factory(name="sample-trend")
    deployments.send_to_paper("sample-trend", "TESTUSDT")
    assert ai.status()["example"]                     # while the first run goes on it stays
    fr.stop("dashboard")
    assert ai.status()["example"] is None and THE_ROW[0] in on_paper()        # only the row goes, not the strategy


# ------------------------------------------------------------------ no find

def test_new_ideas_do_not_know_it_and_nothing_is_learned_from_it(quick, prices, strategy_factory, monkeypatch):  # noqa: F811
    begin(quick)
    assert auto_draft.known() == [] and idea_brief._running() == []
    parts = ai.count_parts()
    assert parts["strategies"] == 0 and parts["paper"] == 0
    trades = [{"symbol": "BTCUSDT", "side": "long", "entry_ts": i * 86_400_000, "exit_ts": i * 86_400_000 + 1, "r": 1.0 if i % 2 else -1.0,
               "exit_reason": "signal"} for i in range(1, 90)]
    for name, twin in (("sample-trend", {"name": "sample-trend", "share": 1.0}), (example.NAME, None)):
        monkeypatch.setattr(state, "read_runs", lambda *a, **k: [{"strategy": name, "trades": trades}])  # noqa: B023
        assert auto_draft.alike({"trades": trades}, "x", []) == twin, name
    monkeypatch.setitem(idea_memory._READ, "paper", lambda ctx: iter([
        {"strategy": n, "paper": {"trades": 9}, "at": time.time()} for n in (example.NAME, "sample-trend")]))
    idea_memory.gather(only=["paper"], force=True)
    assert {r.get("strategy") for r in idea_memory.records()} == {"sample-trend"}


def test_the_paper_step_marks_it_and_never_calls_it_ready(quick, prices, monkeypatch):  # noqa: F811
    begin(quick)
    s, = deployments.stages()
    assert s["stage"] == "paper" and s["example"] is True and deployments.summary()[0]["example"] is True
    great = {"strategy": example.NAME, "days": 400, "trades": 300, "metrics": {"return_pct": 90.0}, "complete": True}
    cfg = state.load_config()
    r = paper.readiness(great, cfg)
    assert r["ready"] is False and r["example"] is True and "not a recommendation" in r["says"]
    assert paper.readiness({**great, "strategy": "other"}, cfg)["ready"] is True
    monkeypatch.setattr(paper, "track", lambda *a, **k: great)
    with pytest.raises(paper.NotReady, match="example that came with the app"):
        paper.check_ready(example.NAME, example.MARKET, cfg)


def test_it_is_followed_on_the_prices_like_any_strategy_on_paper(quick, prices, candles, monkeypatch):  # noqa: F811
    begin(quick)
    now = int(time.time() * 1000) // 14_400_000 * 14_400_000
    cs = [{**c, "ts": now - (len(candles) - i) * 14_400_000} for i, c in enumerate(candles)]
    monkeypatch.setattr(paper, "_load_candles", lambda *a, **k: [dict(c) for c in cs], raising=False)
    monkeypatch.setattr("dashboard.dashboard._load_candles", lambda *a, **k: [dict(c) for c in cs])
    t, = paper.tracks(state.load_config())
    assert not t.get("error") and t["strategy"] == example.NAME and t["readiness"]["ready"] is False and t["readiness"]["example"]


def test_next_goes_on_as_if_it_were_not_there(quick, prices):  # noqa: F811
    state.write_json("profile.json", {})
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    begin(quick)
    steps(quick, 6)
    got = next_step.compute(state.onboarding(), deployments.stages(), deployments.summary(), {}, [], None,
                            [{"strategy": example.NAME, "symbol": example.MARKET, "ready": True}], None, fr.for_next())
    assert got["step"] == "describe" and got["cta"] is None and "ready" not in got["says"] and "example" not in json.dumps(got)
    assert state.onboarding()["returning"] is False


def test_one_the_person_made_their_own_is_treated_as_one(quick, prices):  # noqa: F811
    begin(quick)
    md = example._folder() / "strategy.md"
    md.write_text(md.read_text().replace("example: true\n", ""))
    assert example.names() == set() and [k["name"] for k in auto_draft.known()] == [example.NAME] and ai.status()["example"] is None
    md.write_text(md.read_text().replace("author:", "example: true\nauthor:"))
    assert example.names() == {example.NAME}
    rows = deployments.load() + [{"strategy": example.NAME, "symbol": example.MARKET, "mode": "live", "venue": "c", "approval": "ask"}]
    assert example.names(rows) == set()


def test_the_command_line_shows_it(quick, prices, capsys):  # noqa: F811
    assert "one simple example on paper" in run_cli(capsys, "first-run", "start")["also"]
    begin(quick)
    assert run_cli(capsys, "first-run")["example"]["name"] == example.NAME and run_cli(capsys)["example"]["state"] == "paper"
