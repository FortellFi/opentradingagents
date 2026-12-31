"""Auto ideas from end to end (auto_ideas.py) with a stand-in agent program and made-up prices: the run,
its settings and states, what a crash leaves, and that it goes no further than paper."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))
import fake_parts  # noqa: E402
from fake_agent import FakeAgent  # noqa: E402

from dashboard import agent_program, auto_draft, auto_ideas as ai, deployments, locked_code, spec, state, testplan  # noqa: E402

pytestmark = pytest.mark.skipif(locked_code._wall() is None or (sys.platform != "darwin" and not locked_code.can_lock()),
                                reason="Auto ideas needs a system sandbox, and there is none here")

#: 4h prices that turn every 20 candles: a rule that buys each turn up passes.
SOURCE = '''
import math, time, urllib.error
def candles(symbol, timeframe, bars):
    if symbol in %(bad)r:
        raise ValueError(%(error)r)
    step = 14_400_000
    end = int(time.time() * 1000) // step * step
    out = []
    for i in range(-bars, 1):
        n = end // step + i
        a, b = 100 + 6 * math.sin(n / 40 * 2 * math.pi), 100 + 6 * math.sin((n + 1) / 40 * 2 * math.pi)
        out.append({"ts": n * step, "open": a, "high": max(a, b) + .05, "low": min(a, b) - .05, "close": b, "volume": 10.0})
    return out
'''
TURN = '''def generate(candles, params, position):
    if len(candles) < 5:
        return {"action": "hold", "reason": "too few candles"}
    a, b, c = (x["close"] for x in candles[-3:])
    if position == "long":
        return {"action": "flat", "reason": "it turned down"} if c < b else {"action": "hold", "reason": "rising"}
    if c > b and b <= a:
        return {"action": "long", "stop": c * (1 - params["stop"]), "reason": "it turned up"}
    return {"action": "hold", "reason": "no turn"}
'''
NEVER = 'def generate(candles, params, position):\n    return {"action": "hold", "reason": "never"}\n'
MD = "---\nlookback: 20\nparams: {stop: 0.03}\nrisk: {allow_short: false}\nfamily: mean reversion\n---\n\nBuys each turn up.\n"
MKT = "BTCUSDT"


def idea(name="turn-up", code=TURN, **more):
    return {**auto_draft.example("crypto"), "name": name, "market": MKT, "signal_py": code, "strategy_md": MD if code == TURN else
            MD.replace("params: {stop: 0.03}\n", ""), "idea": "Buy each time the price turns up again.", **more}


@pytest.fixture
def prices(strat_home, monkeypatch, tmp_path):
    monkeypatch.setenv("TMPDIR", str(tmp_path))      # of the children: another test counts the usual folder
    # Here only the judge is there, and it has nothing against any idea: what the run does without the other
    # parts, and what the app's own rules decide. With all of them: test_auto_ideas_v2.py.
    fake_parts.install(monkeypatch, only=("idea_judge",))
    monkeypatch.setattr(ai, "crowded", lambda: False)        # whatever else runs beside these tests
    # a pass is built a second time when nothing else runs: that has tests of its own (test_second_build.py)
    monkeypatch.setattr(ai.second_build, "due", lambda now: None)
    def write(bad=(), error="no such market"):
        (strat_home / "data").mkdir(exist_ok=True)
        (strat_home / "data" / "testsrc.py").write_text(SOURCE % {"bad": list(bad), "error": error})
    write()
    for a in ("crypto", "stocks", "commodities"):
        monkeypatch.setitem(auto_draft.ASSETS, a, {**auto_draft.ASSETS[a], "source": "testsrc", "bars": 4000, "watch": ()})
    # a child that would reach for the network fails at once instead (only in the children: urllib keeps
    # the proxies it first saw for the whole test process)
    real = agent_program.clean_env
    dead = {k: "http://127.0.0.1:9" for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")}
    monkeypatch.setattr(agent_program, "clean_env", lambda p=None, extra=None: {**real(p, extra), **dead})
    return write


@pytest.fixture
def agent(tmp_path, monkeypatch, prices):
    a = FakeAgent(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{a.folder}{os.pathsep}{os.environ['PATH']}")
    a.answer(idea())
    return a


@pytest.fixture
def engine():
    seen = []
    e = ai.Engine(publish=lambda ev, body: seen.append((ev, body)))
    e.seen = seen
    yield e
    e.stop.set()
    if e.thread:
        e.thread.join(20)


def on(**more):
    ai.set_settings({"on": True, "markets": ["crypto"], "to_paper": True, **more}, "dashboard", page=True)


def go(e, now=None):
    """One look of the engine, and the whole run it started."""
    e.tick(now)
    if e.thread:
        e.thread.join(120)
        assert not e.thread.is_alive()
    return ai.status()


def again(**st):
    """Make the next run due now."""
    ai._update(lambda d: d["state"].update({"next_at": time.time(), **st}))


def events(name):
    return [e for e in state.read_journal() if e["event"] == name]


# ------------------------------------------------------------------ a run

def test_off_is_the_default_and_nothing_runs(agent, engine):
    st = go(engine)
    assert st["state"] == "off" and st["settings"]["on"] is False and st["next_at"] is None and engine.thread is None
    assert st["settings"]["to_paper"] is False and st["settings"]["bar"] == {
        "trades_min": 80, "sharpe_min": 1.0, "profit_factor_min": 1.2, "max_drawdown_pct": 15.0, "oos_min": 0.0}
    assert agent.calls() == [] and not (state.home() / ai.FILE).exists()


def test_a_pass_is_planned_tested_journalled_and_on_paper_never_live(agent, engine):
    on(model="asked-model-9")
    st = go(engine)
    last = st["last"]
    assert last["result"] == "pass", last
    assert (last["name"], last["market"], last["asset"], last["number"]) == ("turn-up", MKT, "crypto", 1)
    assert last["plan_locked"] and last["on_paper"] and last["reason"] == "Met every rule" and last["paper_note"] is None
    assert last["model"] == "real-model-1" and last["strategy_href"] == "#strategy/turn-up"
    assert [m["key"] for m in last["measures"]] == ["return_pct", "max_drawdown_pct", "sharpe", "profit_factor", "trades", "oos_return_pct"]
    assert all(m["ok"] for m in last["measures"]) and last["confirm"] is None
    assert st["state"] == "waiting" and st["tally"]["tried"] == 1 and st["tally"]["passed"] == 1 and st["today_left"] == 7
    assert 3 * 3600 < st["next_at"] - time.time() <= 4 * 3600 + 700     # (up to 11 min later around a live close)

    row, = deployments.load()
    assert (row["strategy"], row["symbol"], row["mode"], row["venue"]) == ("turn-up", MKT, "paper", None)
    plan, = testplan.read()
    run, = state.read_runs("turn-up")
    assert run["test_plan"]["state"] == "planned" and run["test_plan"]["plan"] == plan["id"] and plan["planned"] == 1 and plan["seen"] == 0
    assert plan["at"] <= run["started_at"] and run["bars"] >= 3900 and run["data_source"] == "testsrc"
    assert run["costs"]["fee_bps"] > 0 and run["costs"]["slippage_bps"] > 0
    # each step is on the agent and the model that really answered, never the one asked for
    for name in ("test_plan_locked", "backtest", "deployment", "auto_idea"):
        for e in events(name):
            got = {**e, **(e.get("by") or {})}
            assert got["source"] == "claude-code" and got["model"] == "real-model-1", name
        assert len(events(name)) == 1, name
    assert [x["argv"][-1] for x in agent.calls()] == ["--model=asked-model-9"]
    s = spec.get("turn-up")
    assert s.data == "testsrc" and s.risk["max_leverage"] == 1.0
    assert sorted(p.name for p in s.path.iterdir() if p.name != "__pycache__") == [".auto-idea", "backtest.json", "signal.py", "strategy.md"]
    steps = [b["now"]["step"] for ev, b in engine.seen if ev == "auto_ideas" and b["now"]]
    assert [s for i, s in enumerate(steps) if s not in steps[:i]] == ["idea", "plan", "testing", "result"]


def test_it_counts_as_a_try_like_any_other(agent, engine):
    on()
    go(engine)
    assert testplan.tally(state.read_runs())["trials"] == 1


def test_a_fail_says_the_one_reason_and_starts_nothing(agent, engine):
    agent.answer(idea("never-buys", NEVER))
    on()
    last = go(engine)["last"]
    assert last["result"] == "fail" and last["reason"] == "Only 0 trades, 80 needed" and not last["on_paper"]
    assert deployments.load() == [] and last["strategy_href"] and "never-buys" in spec.discover()


def test_the_bar_only_makes_it_stricter(agent, engine):
    on(bar={"trades_min": 500})
    last = go(engine)["last"]
    assert last["result"] == "fail" and "500 needed" in last["reason"] and deployments.load() == []
    assert state.read_runs("turn-up")[-1]["verdict"] == "pass"      # the app's own rules did pass it


def test_the_apps_own_rules_still_decide(agent, engine):
    state.set_rule("trades_min", 900)
    on()
    st = go(engine)
    assert st["settings"]["bar"]["trades_min"] == 900 and st["last"]["result"] == "fail" and deployments.load() == []


def test_the_source_paper_uses_is_tried_and_does_not_decide_or_count(agent, engine, monkeypatch, strat_home):
    (strat_home / "data" / "watchsrc.py").write_text((strat_home / "data" / "testsrc.py").read_text())
    (strat_home / "data" / "keyed.py").write_text("def candles(*a):\n    raise SystemExit('a source with a key was read')\n")
    monkeypatch.setattr(auto_draft, "OPEN_SOURCES", (*auto_draft.OPEN_SOURCES, "watchsrc"))
    monkeypatch.setitem(auto_draft.ASSETS, "crypto", {**auto_draft.ASSETS["crypto"], "watch": ("watchsrc",)})
    monkeypatch.setattr(ai.costs, "pick_venue", lambda *a, **k: ("keyed", "x"))      # the person's venue needs an account
    on()
    last = go(engine)["last"]
    assert last["result"] == "pass" and spec.get("turn-up").data == "watchsrc" and last["plan_locked"]
    assert last["confirm"]["source"] == "watchsrc" and last["confirm"]["trades"] > 3 and "does not decide" in last["confirm"]["says"]
    assert len(state.read_runs()) == 1 and testplan.tally(state.read_runs())["trials"] == 1
    # one that does not have the market is not used
    (strat_home / "data" / "watchsrc.py").write_text("def candles(*a):\n    raise ValueError('no such market')\n")
    agent.answer(idea("turn-again", TURN.replace("rising", "still up"), strategy_md=MD))
    again()
    last = go(engine)["last"]
    assert last["name"] == "turn-again" and last["result"] == "pass", last
    assert last["confirm"] is None and spec.get("turn-again").data == "testsrc"


def test_two_markets_are_both_in_the_plan_and_only_a_pass_starts(agent, engine):
    agent.answer(idea(second_market="ETHUSDT"))
    on()
    last = go(engine)["last"]
    # judged together, so no market is chosen by its result: one list of markets is one try, as everywhere in the app
    assert [m["result"] for m in last["markets"]] == ["pass", "pass"] and testplan.read()[0]["planned"] == 1
    assert testplan.read()[0]["terms"]["markets"] == [[MKT, "ETHUSDT"]] and state.read_runs()[0]["symbols"] == [MKT, "ETHUSDT"]
    assert {d["symbol"] for d in deployments.load()} == {MKT, "ETHUSDT"} and testplan.tally(state.read_runs())["trials"] == 1


def test_paper_only_when_the_person_switched_it_on(agent, engine):
    on(to_paper=False)
    last = go(engine)["last"]
    assert last["result"] == "pass" and not last["on_paper"] and "Start it on paper yourself" in last["paper_note"]
    assert deployments.load() == []


def test_one_repair_round_and_then_it_ends_with_nothing_left(agent, engine):
    bad = idea(code="import os\n" + TURN)
    agent.answer(bad, idea())
    on()
    assert go(engine)["last"]["result"] == "pass"
    first, second = agent.calls()
    assert "your_draft" in second["prompt"] and "import os is not allowed" in second["prompt"] and second["prompt"].startswith(first["prompt"])
    agent.answer(bad)
    again()
    before = sorted(spec.discover())
    st = go(engine)
    assert st["last"]["result"] == "unfinished" and "not clean after one repair" in st["last"]["reason"]
    assert len(agent.calls()) == 4 and sorted(spec.discover()) == before and st["tally"]["tried"] == 1


def test_a_name_that_exists_is_never_written_over(agent, engine, strat_home):
    mine = spec.user_dir() / "turn-up"
    mine.mkdir()
    (mine / "strategy.md").write_text("---\nname: turn-up\ntimeframe: 1h\nmarkets: [X]\n---\n\nmine\n")
    on()
    last = go(engine)["last"]
    assert last["name"] == "turn-up-2" and last["result"] == "pass" and "mine" in (mine / "strategy.md").read_text()
    assert not (mine / "signal.py").exists()


def test_the_same_code_under_another_name_is_not_tested_again(agent, engine):
    on()
    go(engine)
    agent.answer(idea("other-name"))
    again()
    st = go(engine)
    assert st["last"]["result"] == "unfinished" and "same code as an earlier strategy" in st["last"]["reason"]
    assert "other-name" not in spec.discover() and st["tally"]["tried"] == 1


@pytest.mark.parametrize("error, word", [("rate limited (429), wait", "busy"), ("no candles for this market", "No usable prices")])
def test_no_prices_ends_unfinished_with_nothing_left_and_no_second_try(agent, engine, prices, error, word):
    prices(bad=[MKT], error=error)
    on()
    st = go(engine)
    assert st["last"]["result"] == "unfinished" and word in st["last"]["reason"] and not st["last"]["on_paper"]
    assert "turn-up" not in spec.discover() and len(agent.calls()) == 1 and st["state"] == "waiting" and st["next_at"] > time.time() + 3000


# ------------------------------------------------------------------ states and the schedule

def test_three_runs_that_do_not_finish_pause_it_and_say_why(agent, engine):
    agent.mode(stderr="boom")
    on()
    for i in range(3):
        again()
        st = go(engine)
    assert st["state"] == "failed" and st["settings"]["paused"] and "3 runs in a row" in st["problem"]["says"] and st["next_at"] is None
    again()
    assert len(go(engine)["today"]) == 3                    # nothing more starts
    ai.set_settings({"paused": False}, "dashboard", page=True)
    assert ai.status()["state"] == "waiting" and ai.status()["problem"] is None


def test_signed_out_uses_no_idea_and_clears_after_a_run(agent, engine):
    agent.mode(error="authentication_failed", text="Not logged in")
    on()
    st = go(engine)
    assert st["state"] == "signed_out" and "sign in" in st["says"] and st["last"] is None and st["today_left"] == 8
    agent.mode()
    ai.ask_now("dashboard")
    assert go(engine)["state"] == "waiting"


def test_no_agent_program(engine, prices, monkeypatch):
    monkeypatch.setenv("PATH", "")
    on()
    st = go(engine)
    assert st["state"] == "no_agent" and st["agent"] == {"name": None, "found": False} and "Install Claude Code" in st["says"]
    with pytest.raises(ai.Busy):
        ai.ask_now("dashboard")


def test_the_daily_limit(agent, engine):
    agent.answer(idea("never-buys", NEVER))
    on(max_per_day=4)
    now = time.time()
    for i in range(4):
        state.home().joinpath(ai.LOG).open("a").write(json.dumps({"id": f"x{i}", "number": i + 1, "result": "fail", "at": now}) + "\n")
    again()
    st = go(engine)
    assert st["state"] == "cap" and st["today_left"] == 0 and agent.calls() == []
    assert time.localtime(st["next_at"]).tm_mday == time.localtime(now + 86400).tm_mday
    with pytest.raises(ai.Busy):
        ai.ask_now("dashboard")


def test_a_run_that_was_slept_through_is_not_made_up(agent, engine):
    on(every_hours=2)
    due = time.time() - 5 * 3600
    ai._update(lambda d: d["state"].update(next_at=due))
    st = go(engine)
    assert agent.calls() == [] and "asleep" in st["problem"]["says"] and st["state"] == "waiting"
    assert ai._read()["state"]["next_at"] == pytest.approx(due + 6 * 3600)


def test_it_rotates_through_the_chosen_markets():
    assert ai.next_asset(["crypto", "commodities"], None) == "crypto"
    assert ai.next_asset(["crypto", "commodities"], "crypto") == "commodities"
    assert ai.next_asset(["crypto", "commodities"], "stocks") == "commodities"
    assert ai.next_asset(["stocks"], "stocks") == "stocks"


@pytest.mark.parametrize("tf, minute, quiet", [("1h", 49, False), ("1h", 51, True), ("1h", 59, True), ("1h", 0, True), ("1h", 2, False),
                                               ("4h", 51, False), ("15m", 51, False)])
def test_no_run_starts_just_before_a_live_candle_closes(agent, engine, strategy_factory, tf, minute, quiet):
    s = strategy_factory("live-one")
    md = s.path / "strategy.md"
    md.write_text(md.read_text().replace("timeframe: 1h", f"timeframe: {tf}"))
    state.write_json("deployments.json", [{"strategy": "live-one", "symbol": "Z", "mode": "live", "venue": "v", "approval": "auto"}])
    now = 1_800_000_000 // 86400 * 86400 + 13 * 3600 + minute * 60     # 13:xx UTC: no 4h close near
    assert bool(ai.quiet_until(now)) is quiet
    if tf == "4h":
        assert ai.quiet_until(now + 2 * 3600)                     # 15:51, the close is at 16:00
    if not quiet:
        return
    on()
    ai._update(lambda d: d["state"].update(next_at=now - 5))
    go(engine, now)
    assert agent.calls() == [] and ai._read()["state"]["next_at"] == ai.quiet_until(now)   # moved, not missed
    with pytest.raises(ai.Busy, match="about to close"):
        ai.ask_now("dashboard", now)


# ------------------------------------------------------------------ the settings

def test_only_known_settings_with_good_values():
    for bad in ({}, [], {"nope": 1}, {"on": "yes"}, {"on": 1}, {"every_hours": 1}, {"every_hours": True}, {"markets": []}, {"markets": ["fx"]},
                {"max_per_day": 99}, {"model": "--mcp-config=x"}, {"model": "a b"}, {"bar": {"trades_min": float("nan")}},
                {"bar": {"x": 1}}, {"bar": {"trades_min": 10}}, {"bar": {"max_drawdown_pct": 60}}, {"before": {"tried": 1, "passed": 1}}):
        with pytest.raises(ValueError):
            ai.set_settings(bad, "dashboard", page=True)
    assert not (state.home() / ai.FILE).exists()


def test_paper_and_a_looser_bar_are_the_persons_own():
    ai.set_settings({"on": True}, "claude-code")          # turned on from a command: paper by itself is not
    assert ai.status()["settings"]["on"] is True and ai.status()["settings"]["to_paper"] is False
    ai.set_settings({"on": False}, "claude-code")
    ai.set_settings({"bar": {"trades_min": 200, "max_drawdown_pct": 8}}, "claude-code")
    for loose in ({"to_paper": True}, {"bar": {"trades_min": 150}}, {"bar": {"max_drawdown_pct": 12}}):
        with pytest.raises(ai.PageOnly):
            ai.set_settings(loose, "claude-code")
    assert ai.status()["settings"]["to_paper"] is False
    ai.set_settings({"to_paper": True, "bar": {"trades_min": 150, "max_drawdown_pct": 12}}, "dashboard", page=True)
    assert ai.status()["settings"]["bar"]["trades_min"] == 150 and ai.status()["settings"]["to_paper"] is True
    assert [e["source"] for e in events("auto_ideas_set")] == ["claude-code"] * 3 + ["dashboard"]


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"settings": {"on": 1}, "state": {}}', '{"settings": {"on": true}, "state": []}',
                                  '{"settings": {"on": true, "x": 1}, "state": {}}', '{"settings": {"on": true}, "state": {"next_at": "x"}}',
                                  '{"settings": {"on": true}, "state": {}, "before": {"tried": 1, "passed": 5}}'])
def test_a_damaged_file_means_off_and_says_so(agent, engine, text):
    (state.home() / ai.FILE).write_text(text)
    st = go(engine)
    assert st["state"] == "off" and "could not be read" in st["problem"]["says"] and agent.calls() == []
    with pytest.raises(ai.PageOnly):       # and writing it again from a command loosens nothing
        ai.set_settings({"on": True, "to_paper": True}, "claude-code")
    ai.set_settings({"on": True}, "claude-code")
    assert ai.status()["settings"]["to_paper"] is False and (state.home() / (ai.FILE + ".damaged")).read_text() == text


def test_an_earlier_count_is_added_only_while_the_list_is_empty(agent, engine):
    for bad in ("", "6", "6:120", "-1:0", "a:b"):
        with pytest.raises(ValueError):
            ai.set_before(bad, "cli")
    ai.set_before("120:6", "cli")
    on()
    st = go(engine)
    assert st["last"]["number"] == 121 and (st["tally"]["tried"], st["tally"]["passed"]) == (121, 7)
    with pytest.raises(ValueError, match="list is empty"):
        ai.set_before("0:0", "cli")


def test_the_list_comes_in_pages_and_skips_a_torn_line(strat_home):
    rows = [{"id": f"i{n}", "number": n, "result": "fail", "at": 1000 + n, "name": None} for n in range(1, 8)]
    (strat_home / ai.LOG).write_text("\n".join(json.dumps(r) for r in rows) + '\n{"id": "cut", "num\n[1]\nnull\n' + json.dumps(rows[0]) + "\n")
    got = ai.listing(limit=3)
    assert [r["number"] for r in got["ideas"]] == [7, 6, 5] and got["more"]
    got = ai.listing(before=3, limit=500)
    assert [r["number"] for r in got["ideas"]] == [2, 1] and not got["more"]


# ------------------------------------------------------------------ a crash at every step

class Killed(BaseException):
    pass


@pytest.mark.parametrize("at", ["asked", "placed", "locked", "tested", "judged", "papered", "written"])
def test_a_run_that_is_cut_off_never_runs_or_starts_paper_twice(agent, engine, monkeypatch, at):
    """The process ends at one point of the run. The next start closes that run once: no second answer is asked for,
    no second test, no second paper start, and one line on the list."""
    with monkeypatch.context() as m:
        dead = {"now": False}

        def die(*a, **k):
            dead["now"] = True
            raise Killed()

        def after(mod, name, when=lambda *a: True):
            real = getattr(mod, name)

            def f(*a, **k):
                out = real(*a, **k)
                if when(*a):
                    die()
                return out
            m.setattr(mod, name, f)
        cli = ai.Engine._cli
        if at == "asked":
            m.setattr(ai.agent_program, "ask", die)
        elif at == "placed":
            after(auto_draft, "place")
        elif at in ("locked", "tested"):
            word = "test-plan" if at == "locked" else "backtest"
            m.setattr(ai.Engine, "_cli", lambda self, run, stop, args, *a: (cli(self, run, stop, args, *a), args[0] == word and die())[0])
        elif at == "judged":
            m.setattr(ai.Engine, "_paper", die)
        elif at == "papered":
            after(deployments, "send_to_paper")
        else:
            after(ai.kept, "append", lambda p, e: p.name == ai.LOG)
        on()
        run = ai.Engine._work

        def work(self, *a):
            try:
                run(self, *a)
            except Killed:
                pass
        m.setattr(ai.Engine, "_work", work)
        engine.tick()
        engine.thread.join(120)
        assert dead["now"] and ai._read()["state"]["run"]
    calls, papers = len(agent.calls()), len(deployments.load())
    engine._held[1].close()                # the old process is gone, and its hold on the home with it
    new = ai.Engine()
    ai._update(lambda d: d["state"].update(next_at=time.time() + 9999))
    new.tick()
    rows = ai.ideas()
    assert len(rows) == 1 and ai._read()["state"].get("run") is None and new.thread is None
    known = at in ("judged", "papered", "written")
    assert rows[0]["result"] == ("pass" if known else "unfinished")
    assert len(agent.calls()) == calls <= 1 and len(deployments.load()) == papers == (1 if at in ("papered", "written") else 0)
    assert len(state.read_runs()) == (1 if known or at == "tested" else 0)
    assert ("turn-up" in spec.discover()) == (known or at == "tested")
    new.tick()
    assert len(ai.ideas()) == 1 and ai._read()["state"].get("fails") is None


def test_only_one_dashboard_does_the_runs(agent, engine):
    if ai.fcntl is None:
        pytest.skip("no file locks here")
    on()
    other = ai.Engine()
    assert other._lease()
    engine.tick()
    assert engine.thread is None and agent.calls() == []
    other._held[1].close()
    assert go(engine)["last"]["result"] == "pass"


def test_turning_it_off_ends_the_run_and_the_program(agent, engine):
    agent.mode(hang=True)
    on()
    engine.tick()
    end = time.time() + 10
    while not agent.calls() and time.time() < end:
        time.sleep(0.05)
    assert ai.status()["state"] == "running"
    with pytest.raises(ai.Busy):
        ai.ask_now("dashboard")
    ai.set_settings({"on": False}, "claude-code")
    engine.tick()
    engine.thread.join(10)
    assert not engine.thread.is_alive()
    with pytest.raises(OSError):
        os.kill(agent.calls()[0]["pid"], 0)
    st = ai.status()
    assert st["state"] == "off" and st["last"]["reason"] == "You turned Auto ideas off while it ran." and "fails" not in ai._read()["state"]


def test_a_run_whose_end_could_not_be_written_is_closed_later(agent, engine, monkeypatch):
    """A full disk at the very end: the run stays on record, then it is closed once there is room again."""
    on()
    real = ai.kept.append

    def full(p, e):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(ai.kept, "append", full)
    monkeypatch.setattr(ai.threading, "excepthook", lambda *a: None)
    engine.tick()
    engine.thread.join(60)
    assert ai.ideas() == [] and ai._read()["state"]["run"]
    monkeypatch.setattr(ai.kept, "append", real)
    again(next_at=time.time() + 999)
    engine.tick()
    assert [r["result"] for r in ai.ideas()] == ["pass"] and ai._read()["state"].get("run") is None
    assert len(agent.calls()) == 1 and len(deployments.load()) == 1


def test_a_fail_that_was_known_is_not_lost_when_its_end_could_not_be_written(agent, engine, monkeypatch):
    """Lost, it would be missing from the tally, and the share that passed would look better than it is."""
    agent.answer(idea("never-buys", NEVER))
    on()
    with monkeypatch.context() as m:
        m.setattr(ai.kept, "append", lambda p, e: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        m.setattr(ai.threading, "excepthook", lambda *a: None)
        engine.tick()
        engine.thread.join(60)
        assert ai.ideas() == []
    again(next_at=time.time() + 999)
    engine.tick()
    st = ai.status()
    assert st["last"]["result"] == "fail" and "80 needed" in st["last"]["reason"] and st["tally"]["tried"] == 1


def test_nothing_is_asked_when_the_run_cannot_be_put_on_record(agent, engine, monkeypatch):
    on()
    with monkeypatch.context() as m:
        m.setattr(ai.state, "write_json", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        with pytest.raises(OSError):
            engine.tick()
    assert engine.thread is None and agent.calls() == [] and ai._read()["state"].get("run") is None
    assert go(engine)["last"]["result"] == "pass"


def test_what_is_sent_to_the_agent_program_is_this_and_nothing_else(agent, engine, strategy_factory, monkeypatch):
    """The whole of it, on standard input: fixed text, the pass bar, the markets, names and first lines of the
    strategies, the goal and the last ideas. A made-up connection, balance, trade and key are nowhere in it."""
    state.write_json("connections.json", {"my-secret-venue": {"kind": "fake", "exchange": "demo", "label": "Hidden label", "baseline_equity": 4321.5}})
    state.write_json("positions.json", {"my-secret-venue:NODE": {"strategy": "atr-breakout", "symbol": "NODE", "connection": "my-secret-venue",
                                                                 "side": "long", "qty": 77.125, "opened_at": 5}})
    state.write_json("deployments.json", [{"strategy": "atr-breakout", "symbol": "NODE", "mode": "live", "venue": "my-secret-venue", "approval": "ask"}])
    state.journal("closed", strategy="atr-breakout", symbol="NODE", connection="my-secret-venue", pnl=-98.76)
    monkeypatch.setenv("MADE_UP_API_KEY", "made-up-key-1")
    strategy_factory(name="atr-breakout")
    row = {"id": "x", "number": 1, "name": "box-fade", "text": "Sell the top of a range.", "at": time.time() - 9e4}
    (state.home() / ai.LOG).write_text(json.dumps({**row, "result": "unfinished", "reason": f"No such file: {state.home()}/data"}) + "\n"
                                       + json.dumps({**row, "id": "y", "number": 2, "result": "fail", "reason": "Only 3 trades, 80 needed"}) + "\n")
    monkeypatch.setattr(ai, "quiet_until", lambda now: None)
    on()
    go(engine)
    call = agent.calls()[0]
    data = json.loads(call["prompt"].split("DATA START\n", 1)[1].split("\nDATA END", 1)[0])
    assert set(data) == {"asset", "markets_to_choose_from", "timeframe", "goal_of_the_person", "strategies_that_exist", "last_auto_ideas"}
    assert ["atr-breakout", "A throwaway strategy for the tests."] in data["strategies_that_exist"]
    assert data["last_auto_ideas"] == [
        {"name": "box-fade", "text": "Sell the top of a range.", "result": "unfinished", "reason": "It had no result."},
        {"name": "box-fade", "text": "Sell the top of a range.", "result": "fail", "reason": "Only 3 trades, 80 needed"}]
    everything = json.dumps(call)
    for private in ("my-secret-venue", "Hidden label", "4321", "77.125", "98.76", "made-up-key-1", "MADE_UP", str(state.home())):
        assert private not in everything.replace(str(agent.folder), ""), private
    assert call["files"] == [] and "OPENTRADINGAGENTS_HOME" not in call["env"]
