"""The second build of a strategy (second_build.py, build_compare.py): what the second builder is given, that its code runs in the
locked process only and can never be deployed, how two builds are compared, and that it informs and changes nothing."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "tools"))

from dashboard import (agent_program, auto_draft, auto_ideas as ai, build_compare as bc, cli, deployments, locked_code, remote,  # noqa: E402
                       second_build as sb, spec, state, testplan)
from test_auto_ideas import MKT, TURN, again, agent, engine, events, go, idea, on, prices  # noqa: E402,F401 - fixtures

walled = pytest.mark.skipif(locked_code._wall() is None, reason="a second build needs a system sandbox, and there is none here")
DUE, PART = sb.due, auto_draft.part          # the real ones: the fixtures of the other tests put something in their place
STEP = 14_400_000

#: The same rule as TURN in other code, and one that does something else.
OTHER = '''def generate(candles, params, position):
    last = [c["close"] for c in candles[-3:]]
    if len(candles) < 5:
        return {"action": "hold"}
    if position == "long":
        return {"action": "flat"} if last[2] < last[1] else {"action": "hold"}
    up = last[1] <= last[0] and last[2] > last[1]
    return {"action": "long", "stop": last[2] - last[2] * params["stop"]} if up else {"action": "hold"}
'''
WRONG = OTHER.replace("last[1] <= last[0] and last[2] > last[1]", "last[1] >= last[0] and last[2] < last[1]").replace("last[2] < last[1] else", "last[2] > last[1] else")


def answer(code=OTHER, guessed=(), cannot=None):
    return {"signal_py": code, "guessed": list(guessed), "cannot": cannot}


@pytest.fixture
def second(monkeypatch, agent, engine):  # noqa: F811
    """The engine with second builds made, and looked for often."""
    monkeypatch.setattr(sb, "due", DUE)
    monkeypatch.setattr(sb, "WATCH", 0.05)
    yield engine
    sb.halt("you")
    if engine.second:
        engine.second.join(30)


def build(e, now=None):
    """One look of the engine and the second build it started."""
    e.tick(now)
    if e.second:
        e.second.join(120)
        assert not e.second.is_alive()
    return ai.status()["last"]["second_build"] if ai.ideas() else None


def until(what, seconds=20):
    end = time.time() + seconds
    while time.time() < end and not what():
        time.sleep(0.02)
    assert what()


def sent_of(question):
    """What a question holds of the strategy, and the text that is the same in every one."""
    sent = question.split("DATA START\n", 1)[1].split("\nDATA END", 1)[0]
    return sent.replace('\\"', '"'), auto_draft.CODE_RULES + auto_draft.EXAMPLE_PY + "def generate(candles, params, position):"


def files_of(home):
    return sorted(str(p.relative_to(home)) for p in Path(home).rglob("*") if p.is_file() and "__pycache__" not in str(p))


# ------------------------------------------------------------------ the comparison

def run_of(*trades, n=400):
    """One market of ``n`` candles with trades ``(first candle, exit candle, side)``."""
    return {"M": {"ts": [i * STEP for i in range(n)], "trades": [
        {"side": s, "entry_ts": i * STEP, "exit_ts": j * STEP, "inside": False, "open": False} for i, j, s in trades]}}


MANY = [(10 * k, 10 * k + 4, "long" if k % 2 else "short") for k in range(1, 31)]


def test_the_same_trades_are_the_same_and_only_then_100():
    got = bc.compare(run_of(*MANY), run_of(*MANY))
    assert (got["state"], got["match_pct"], got["enough"], got["differences"]) == ("same", 100, True, [])
    assert got["entries"]["same"] == 30 and got["exits"] == {"compared": 30, "same": 30, "near": 0, "pct": 100}
    got = bc.compare(run_of(*MANY), run_of(*MANY[:-1], (300, 305, "short")))
    assert got["state"] == "same" and got["match_pct"] < 100 and got["exits"]["near"] == 1


def test_one_candle_late_is_counted_apart_and_never_as_the_same():
    got = bc.compare(run_of(*MANY), run_of(*[(i + 1, j + 1, s) for i, j, s in MANY]))
    assert got["state"] == "differ" and (got["entries"]["same"], got["entries"]["later"], got["entries"]["earlier"]) == (0, 30, 0)
    assert got["entries"]["near_pct"] == 100 and "30 more are one candle later" in got["says"]


def test_a_missing_exit_a_forgotten_side_and_the_other_side_all_differ():
    for other in ([(i, j + 5, s) for i, j, s in MANY], [t for t in MANY if t[2] == "long"], [(i, j, "long") for i, j, _ in MANY]):
        assert bc.compare(run_of(*MANY), run_of(*other))["state"] == "differ"


def test_what_two_rules_share_by_chance_does_not_count():
    """Both are nearly always long, so most of their time is shared whatever they do."""
    a, b = [(10 * k, 10 * k + 9, "long") for k in range(39)], [(10 * k + 5, 10 * k + 14, "long") for k in range(38)]
    got = bc.compare(run_of(*a), run_of(*b))
    assert got["time"]["pct"] > 70 and got["time"]["chance_pct"] > 70 and got["state"] == "differ" and got["above_chance"] < 0.1


def test_too_few_entries_say_so_and_nothing_else():
    got = bc.compare(run_of(*MANY[:19]), run_of(*MANY[:19]))
    assert (got["state"], got["enough"]) == ("too_few", False) and "Only 19 entries" in got["says"]
    assert "Neither build entered once" in bc.compare(run_of(), run_of())["says"]


def test_a_difference_says_when_where_and_what_each_did():
    b = [t for t in MANY if t[0] not in (50, 70, 90, 110)] + [(48, 60, "long"), (70, 74, "short"), (91, 94, "long"), (110, 117, "long")]
    got = bc.compare(run_of(*MANY), run_of(*sorted(b)))
    says = {d["kind"]: d["says"] for d in got["differences"]}
    assert says["only_strategy"] == "The strategy bought, the second build was in a long trade since 1970-01-09 00:00 UTC."
    assert says["other_side"] == "The strategy bought, the second build sold short."
    assert says["later"] == "The strategy bought, the second build did so one candle later."
    assert says["exit"] == "Both bought. The strategy left at 1970-01-20 00:00 UTC, the second build left at 1970-01-20 12:00 UTC."
    assert says["only_second"] == "The second build bought, the strategy stayed out."
    assert got["difference_count"] == 5 and [d["at"] for d in got["differences"]] == sorted(d["at"] for d in got["differences"])
    d = next(d for d in got["differences"] if d["kind"] == "exit")
    assert (d["market"], d["when"], d["strategy"]["side"], d["second"]["exit_ts"]) == ("M", "1970-01-19 08:00 UTC", "long", 117 * STEP)


def test_only_when_it_was_in_a_position_is_kept_never_what_it_made():
    got = bc.positions([{"ts": 1, "close": 5}], [{"side": "long", "entry_ts": 1, "exit_ts": 1, "exit_reason": "stop", "pnl": 9.5, "r": 2, "entry": 3}])
    assert got == {"ts": [1], "trades": [{"side": "long", "entry_ts": 1, "exit_ts": 1, "inside": True, "open": False}]}


def test_the_limits_are_those_of_the_table_and_it_tells_faithful_from_unfaithful():
    import second_build_check as check
    kept = json.loads(check.TABLE.read_text())
    assert kept["limits"] == check.limits()
    by = {k: [r["state"] for r in kept["rows"] if r["kind"] == k] for k in (check.FAIR, check.FAULT)}
    assert set(by[check.FAIR]) == {"same"} and set(by[check.FAULT]) == {"differ"} and len(by[check.FAIR]) >= 30 and len(by[check.FAULT]) >= 100
    # and the table is what this code says now
    name = "average cross"
    assert check._sample((name, kept["seeds"][0])) == [r for r in kept["rows"] if r["sample"] == name][:len(check.versions(name)) + len(check.SAMPLES) - 1]


# ------------------------------------------------------------------ what the second builder is given

BODY = """A plain rule with an average.

It buys when the close rises above the average of `length` candles, and leaves when it falls below. It returned 48% in a year.
Run it on my-secret-venue with $4,321.50. The return over 20 candles must be above 5%.

```python
def generate(candles, params, position):
    return special_code_line(candles, params["length"])
```

The code says: mean = sum(c["close"] for c in candles[-params["length"]:]) / params["length"]

**When it fails:** a market that goes sideways.

## Results

Sharpe 1.9 in 120 trades.

### In 2025

The drawdown was small.

## When it stays out

It never trades in the first 50 candles.

## The case against

Everybody knows it.
"""
CODE = '''
    mean = sum(c["close"] for c in candles[-params["length"]:]) / params["length"]
    if position == "long":
        return {"action": "flat"} if candles[-1]["close"] < mean else {"action": "hold"}
    return {"action": "long", "stop": mean * 0.9} if candles[-1]["close"] > mean else {"action": "hold"}
'''


CODE_WRONG = ("def generate(candles, params, position):\n    " + CODE.strip()).replace('candles[-1]["close"] > mean', 'candles[-1]["close"] < mean * 1.01')


@pytest.fixture
def mine(strategy_factory):
    """A strategy of the person's own, with words that hold more than they should."""
    state.write_json("connections.json", {"my-secret-venue": {"kind": "fake", "exchange": "demo", "label": "Hidden label"}})
    s = strategy_factory(name="my-average", body=CODE.strip())
    md = s.path / "strategy.md"
    md.write_text(md.read_text().replace("params: {}", "params: {length: 20}").replace("A throwaway strategy for the tests.\n", BODY))
    return spec.load_strategy(s.path)


def test_the_first_code_how_it_did_and_the_account_never_reach_the_question(mine):
    told, left = sb.facts(mine)
    q = sb.question(told)
    code = (mine.path / "signal.py").read_text()
    sent, form = sent_of(q)
    for line in [x.strip() for x in code.splitlines() if len(x.strip()) >= 12]:
        assert line not in sent and (line not in q.replace('\\"', '"') or line in form), line       # the example of the form is the same for all
    assert "The code says:" in told["words"]              # only the line itself is taken out
    for no in ("special_code_line", "48%", "Sharpe 1.9", "120 trades", "drawdown was", "my-secret-venue", "4,321", "Hidden label", "Everybody knows",
               "my-average", str(state.home())):
        assert no not in q, no
    for yes in ("rises above the average of `length` candles", "return over 20 candles must be above 5%", "goes sideways", "never trades in the first 50"):
        assert yes in told["words"], yes
    assert set(left) == {"code", "how it did", "amounts of money", "names of accounts"}
    assert told["params"] == {"length": 20} and told["risk"]["allow_short"] is True and told["timeframe"] == "1h" and told["lookback"] == 50
    assert set(told) == {"words", "market", "timeframe", "lookback", "params", "exits", "risk"}


def test_it_is_not_told_that_there_is_code_already(mine):
    ours = (sb.SYSTEM + sb.question(sb.facts(mine)[0])).replace(auto_draft.auto_gate.RULES, "").replace(auto_draft.CODE_RULES, "").lower()
    for no in ("second", "first build", "compare", "already", "another", "existing", "original"):
        assert no not in ours, no
    assert auto_draft.CODE_RULES in sb.question(sb.facts(mine)[0]) and auto_draft.auto_gate.RULES in sb.question(sb.facts(mine)[0])


def test_words_with_a_key_in_them_are_not_sent(mine):
    md = mine.path / "strategy.md"
    md.write_text(md.read_text().replace("A plain rule", "api_key=AbC123dEf456GhI789jKl012 A plain rule"))
    with pytest.raises(ValueError, match="nothing is sent"):
        sb.facts(spec.load_strategy(mine.path))


@pytest.mark.parametrize("text, word", [("no", "not one JSON object"), ("[]", "only signal_py"), ('{"signal_py": "x", "name": "y"}', "only signal_py"),
                                        ('{"signal_py": 5}', "must be text"), ('{"signal_py": ""}', "does not say why"),
                                        ('{"signal_py": "x", "guessed": [1]}', "short texts")])
def test_an_answer_of_another_form_is_a_problem(text, word):
    with pytest.raises(auto_draft.DraftError, match=word):
        sb.parse(text)


# ------------------------------------------------------------------ after an idea that passed

@walled
def test_a_pass_is_built_again_from_its_words_and_nothing_else_changes(agent, second, strat_home):  # noqa: F811
    agent.answer(idea(), answer(guessed=["A turn needs two candles."]))
    on()
    last = go(second)["last"]
    assert last["result"] == "pass" and last["on_paper"] and last["second_build"]["state"] in ("waiting", "running")     # paper did not wait for it
    before = {"runs": state.read_runs(), "paper": deployments.load(), "tally": testplan.tally(state.read_runs()), "names": sorted(spec.discover())}
    row, files = dict(ai.ideas()[0]), files_of(strat_home)
    got = build(second)
    assert (got["state"], got["verdict"], got["match_pct"], got["enough"]) == ("same", "Both builds do the same", 100, True), got
    assert got["entries"]["strategy"] >= 80 and got["chance_pct"] < 60 and got["guessed"] == ["A turn needs two candles."] and got["changed"] is False
    assert got["markets"] == [MKT] and got["source"] == "testsrc" and got["idea"] == row["id"] and "code" not in got and "signal_py" not in got
    run, = state.read_runs("turn-up")
    assert (got["from"], got["to"]) == (run["from_ts"], run["to_ts"])          # the same candles as its test
    # one more question, without the first code and without a result
    first, asked = agent.calls()
    sent, form = sent_of(asked["prompt"])
    lines = [x.strip() for x in TURN.splitlines() if len(x.strip()) >= 12]
    assert not [x for x in lines if x in sent or x in asked["prompt"].replace('\\"', '"') and x not in form] and "Buys each turn up" in asked["prompt"]
    assert asked["prompt"].count("DATA START") == 1 and "Met every rule" not in asked["prompt"] and asked["files"] == []
    # it only informs
    after = {"runs": state.read_runs(), "paper": deployments.load(), "tally": testplan.tally(state.read_runs()), "names": sorted(spec.discover())}
    assert after == before and ai.ideas() == [row]
    st = ai.status()
    assert st["today_left"] == 7 and st["tally"]["tried"] == 1 and len(ai.listing()["ideas"]) == 1 and st["second_build"]["waiting"] == 0
    e, = events("second_build")
    assert (e["strategy"], e["state"], e["source"], e["model"]) == ("turn-up", "same", "claude-code", "real-model-1")
    # nothing of it is a file of code: only its record, how far it was, its question and the journal
    new = set(files_of(strat_home)) - set(files)
    assert not [f for f in new if f.endswith(".py")] and {f.split("/")[0] for f in new} <= {
        sb.FILE, sb.LOG, sb.FILE + ".lock", ai.PROMPTS, "journal.jsonl", "journal.jsonl.lock"}, new
    assert build(second)["id"] == got["id"] and len(agent.calls()) == 2         # once


@walled
def test_a_build_that_does_something_else_is_said_and_the_pass_stands(agent, second):  # noqa: F811
    agent.answer(idea(), answer(WRONG))
    on()
    go(second)
    got = build(second)
    assert (got["state"], got["verdict"]) == ("differ", "They differ: the words leave room, or the code does something else")
    assert "not say which" in got["note"] and 1 <= len(got["differences"]) <= bc.FIRST < got["difference_count"]
    d = got["differences"][0]
    assert d["market"] == MKT and "UTC" in d["when"] and "strategy" in d["says"].lower()
    # which of the two bought first depends on the hour the test runs: the prices are a wave that ends now
    assert all(x["strategy"] or x["second"] for x in got["differences"]) and any(x["strategy"] for x in got["differences"])
    last = ai.status()["last"]
    assert last["result"] == "pass" and last["on_paper"] and last["state"] != "dropped" and len(deployments.load()) == 1
    # and no later question hears of it
    agent.answer(idea("other-one"))
    again()
    go(second)
    assert "differ" not in agent.calls()[-1]["prompt"].split("DATA START")[1]


@walled
def test_one_repair_at_most_and_then_it_could_not_be_built(agent, second):  # noqa: F811
    agent.answer(idea(), answer("import os\n" + OTHER), answer("import socket\n" + OTHER), answer())
    on()
    go(second)
    got = build(second)
    assert (got["state"], got["verdict"], got["enough"]) == ("not_built", "Could not be built from the words", False) and "import socket" in got["says"]
    assert len(agent.calls()) == 3 and "import os is not allowed" in agent.calls()[2]["prompt"] and got["used"]["answers"] == 2
    assert build(second)["id"] == got["id"] and len(agent.calls()) == 3 and ai.status()["last"]["result"] == "pass"


@walled
def test_words_that_do_not_say_when_to_enter_are_no_code_and_no_repair(agent, second):  # noqa: F811
    agent.answer(idea(), answer("", cannot="The words do not say when to buy."))
    on()
    go(second)
    got = build(second)
    assert got["state"] == "not_built" and "do not say when to buy" in got["says"] and len(agent.calls()) == 2


@walled
def test_off_in_the_settings_asks_nothing_and_old_passes_are_never_asked_later(agent, second):  # noqa: F811
    assert ai.DEFAULTS["second_build"] is True
    on(second_build=False)
    go(second)
    assert build(second) is None and len(agent.calls()) == 1
    ai.set_settings({"second_build": True}, "claude-code")          # no safety setting: a program may do both, after a yes
    assert build(second) is None and len(agent.calls()) == 1 and ai.status()["second_build"]["waiting"] == 0


def test_a_settings_file_from_before_has_it_on():
    state.write_json(ai.FILE, {"settings": {"on": False, "every_hours": 8}, "state": {}})
    st = ai.status()
    assert st["settings"]["second_build"] is True and st["settings"]["every_hours"] == 8 and st["problem"] is None
    with pytest.raises(ValueError, match="true or false"):
        ai.set_settings({"second_build": 1}, "dashboard", page=True)


@walled
def test_one_the_person_asked_for_meanwhile_is_not_asked_again(agent, second):  # noqa: F811
    on()
    go(second)
    agent.answer(answer())
    assert "Buy each time the price turns up again." in sb.facts(spec.get("turn-up"))[0]["words"]      # what is shown before the yes is what is sent
    assert sb.by_command("turn-up", None, "claude-code")["state"] == "same" and sb.waiting() == []
    n = len(agent.calls())
    assert build(second)["state"] == "same" and len(agent.calls()) == n and len(sb.records()) == 1


@walled
def test_a_fault_of_the_app_is_not_tried_at_every_look(agent, second, monkeypatch):  # noqa: F811
    on()
    go(second)
    tried = []
    monkeypatch.setattr(sb, "make", lambda job, tell: (tried.append(job), (_ for _ in ()).throw(OSError(28, "No space left on device"))))
    for _ in range(3):
        build(second)
    assert len(tried) == 1 and ai.status()["last"]["result"] == "pass" and not second.busy()


@walled
def test_signed_out_uses_nothing_and_is_tried_later(agent, second):  # noqa: F811
    on()
    go(second)
    agent.mode(error="authentication_failed", text="Not logged in")
    assert build(second)["state"] == "waiting" and sb.records() == [] and "sign in" in ai.status()["second_build"]["hold"]["says"]
    agent.mode()
    agent.answer(answer())
    n = len(agent.calls())
    assert build(second)["state"] == "waiting" and len(agent.calls()) == n       # not every two seconds
    sb._update(lambda d: d["hold"].update(until=0))
    assert build(second)["state"] == "same"


# ------------------------------------------------------------------ a restart, and Pause, Off and Stop

@walled
@pytest.mark.parametrize("at", ["asking", "written", "before"])
def test_a_restart_never_asks_twice(agent, second, at):  # noqa: F811
    on()
    go(second)
    row = ai.ideas()[0]
    run = {"id": row["id"], "strategy": "turn-up", "symbol": None, "idea": row["id"], "number": 1, "agent": "claude-code", "pid": 2 ** 22 + 7,
           "started_at": int(time.time()) - 60, "step": "asking", "questions": 0 if at == "before" else 1}
    if at == "written":
        run.update(signal_py=OTHER, digest=sb.digest(spec.user_dir() / "turn-up"), step="comparing", model="real-model-1")
    state.write_json(sb.FILE, {"run": run})
    agent.answer(answer())
    n = len(agent.calls())
    build(second)
    got = build(second)
    if at == "asking":
        assert got["state"] == "unfinished" and "not asked again by itself" in got["says"] and len(agent.calls()) == n
    else:
        assert got["state"] == "same" and len(agent.calls()) == n + (at == "before")
    assert len(sb.records()) == 1 and "run" not in sb._read()


@walled
@pytest.mark.parametrize("how", ["pause", "off", "stop"])
def test_pause_off_and_stop_end_it_with_its_program(agent, second, how):  # noqa: F811
    on()
    go(second)
    agent.mode(hang=True)
    n = len(agent.calls())
    second.tick()
    until(lambda: len(agent.calls()) > n)
    assert ai.status()["second_build"]["now"]["step"] == "asking" and not second.busy()
    if how == "stop":
        sb.stop()
    else:
        ai.set_settings({"paused": True} if how == "pause" else {"on": False}, "claude-code")
    second.second.join(15)
    assert not second.second.is_alive()
    with pytest.raises(OSError):
        os.kill(agent.calls()[-1]["pid"], 0)
    got = ai.status()["last"]["second_build"]
    assert got["state"] == "unfinished" and got["says"] == sb._ENDED[{"pause": "paused", "off": "off", "stop": "you"}[how]]
    agent.mode()
    ai.set_settings({"on": True, "paused": False}, "dashboard", page=True)
    ai._update(lambda d: d["state"].update(next_at=time.time() + 9999))
    build(second)
    assert len(agent.calls()) == n + 1 and len(sb.records()) == 1               # it was asked, so not again by itself
    with pytest.raises(ai.Busy, match="nothing to stop"):
        sb.stop()


@walled
def test_a_pause_while_it_compares_loses_no_answer(agent, second, monkeypatch):  # noqa: F811
    on()
    go(second)
    agent.answer(answer())
    n, part = len(agent.calls()), auto_draft.part

    def slow(what, body, stop=None, seconds=0):
        if what != "second_build":
            return part(what, body, stop, seconds)
        ai.set_settings({"paused": True}, "dashboard", page=True)
        assert stop.wait(10)
        raise agent_program.NoAnswer("stopped", "It was stopped.")
    monkeypatch.setattr(auto_draft, "part", slow)
    build(second)
    assert sb.records() == [] and sb._read()["run"]["signal_py"] and sb.running() is None
    monkeypatch.setattr(auto_draft, "part", part)
    assert build(second)["state"] == "waiting"                                  # still paused
    ai.set_settings({"paused": False}, "dashboard", page=True)
    ai._update(lambda d: d["state"].update(next_at=time.time() + 9999))
    build(second)
    assert sb.records()[0]["state"] == "same" and len(agent.calls()) == n + 1


@walled
def test_it_never_runs_beside_an_idea_and_an_idea_is_only_held_up(agent, second):  # noqa: F811
    on()
    go(second)
    agent.mode(hang=True)
    second.tick()
    until(lambda: (ai.status()["second_build"]["now"] or {}).get("step") == "asking")
    due = time.time() + 0.1
    ai._update(lambda d: d["state"].update(next_at=due))
    time.sleep(0.2)
    second.tick()
    assert not second.busy() and ai._read()["state"].get("run") is None          # the idea waits
    with ai._turn(wait=False) as free:
        assert not free
    sb.stop()
    second.second.join(15)
    assert ai._read()["state"]["next_at"] > due                                  # held up, so it was not missed
    agent.mode()
    agent.answer(idea("other-one", TURN.replace("rising", "still up")))
    second.tick()
    assert second.busy()
    second.thread.join(120)
    assert [r["name"] for r in ai.ideas()] == ["turn-up", "other-one"]


@walled
def test_an_idea_that_is_due_soon_or_a_busy_computer_goes_first(agent, second, monkeypatch):  # noqa: F811
    on()
    go(second)
    now = time.time()
    monkeypatch.setattr(ai, "quiet_until", lambda t: None)
    ai._update(lambda d: d["state"].update(next_at=now + 9999))
    assert DUE(now)["strategy"] == "turn-up"
    ai._update(lambda d: d["state"].update(next_at=now + 300))
    assert DUE(now) is None
    ai._update(lambda d: d["state"].update(next_at=now + 9999))
    for name, value in (("crowded", lambda: True), ("quiet_until", lambda t: t + 60)):
        with monkeypatch.context() as m:
            m.setattr(ai, name, value)
            assert DUE(now) is None, name
    with monkeypatch.context() as m:        # the first five ideas are tried one after the other, with nothing in between
        m.setattr(ai.first_run, "active", lambda st: True)
        assert DUE(now) is None
    # switched off meanwhile, paused or turned off: it waits
    for no in ({"second_build": False}, {"paused": True}, {"on": False}):
        back = {k: ai._read()["settings"][k] for k in no}
        ai._update(lambda d: d["settings"].update(no))
        assert DUE(now) is None, no
        ai._update(lambda d: d["settings"].update(back))
    assert DUE(now)["strategy"] == "turn-up"


# ------------------------------------------------------------------ its code: locked, and never a strategy

@walled
def test_the_second_code_never_runs_outside_the_lock_also_for_a_strategy_of_the_persons_own(mine, tmp_path, monkeypatch):
    assert locked_code.is_locked(mine.path / "signal.py", mine.name) is False and not hasattr(mine._generate, "locked")
    code = "def generate(candles, params, position):\n    return {\"action\": \"hold\"}\n"
    s = sb.second_of(mine, code, tmp_path)
    assert s._generate.locked is True and (s.path / locked_code.MARK).is_file()
    assert s.generate([{"ts": 1, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}] * 3)["action"] == "hold"
    # and it is not run at all when the mark that locks it would be missing
    monkeypatch.setattr(locked_code, "mark", lambda folder: None)
    (tmp_path / "x").mkdir()
    with pytest.raises(RuntimeError, match="not run"):
        sb.second_of(mine, code, tmp_path / "x")
    # the person's own strategy did not become a locked one
    assert locked_code.is_locked(mine.path / "signal.py", mine.name) is False


@walled
def test_code_that_is_not_allowed_is_not_even_loaded(mine, monkeypatch, prices):  # noqa: F811
    monkeypatch.setattr(sb, "second_of", lambda *a: pytest.fail("it was loaded"))
    got = sb.run_both({"folder": str(mine.path), "symbol": None, "idea": None, "digest": sb.digest(mine.path), "signal_py": "import os\n" + OTHER})
    assert "import os is not allowed" in got["not_built"]


@walled
def test_without_a_sandbox_there_is_no_second_build(mine, monkeypatch):
    monkeypatch.setattr(locked_code, "can_lock", lambda fresh=False: False)
    with pytest.raises(ValueError, match="sandbox"):
        sb.ready(mine.name)


@walled
def test_nothing_of_it_can_be_deployed(agent, second, api, strat_home):  # noqa: F811
    agent.answer(idea(), answer())
    on(to_paper=False)
    go(second)
    got = build(second)
    assert sorted(spec.discover()) == ["turn-up"] and deployments.load() == []
    for name in (got["id"], f"second-{got['id']}", "turn-up-2", sb.LOG):
        with pytest.raises((spec.SpecError, ValueError)):
            deployments.send_to_paper(name, MKT)
    assert deployments.load() == [] and "auto_ideas_code" in os.listdir(strat_home)
    # its code is a text in the record and nowhere a file, and the first code is still what runs
    assert OTHER.splitlines()[1] in (strat_home / sb.LOG).read_text().replace('\\"', '"')
    assert not [p for p in strat_home.rglob("*.py") if "last[2] > last[1]" in p.read_text()]
    assert (spec.get("turn-up").path / "signal.py").read_text() == TURN


# ------------------------------------------------------------------ when the person asks

@walled
def test_the_command_says_what_it_uses_and_starts_only_after_a_yes(agent, second, mine, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(auto_draft, "part", PART)            # the real child process
    md = mine.path / "strategy.md"
    md.write_text(md.read_text().replace("timeframe: 1h", "timeframe: 4h\ndata: testsrc"))

    def run(*a):
        cli.main(["second-build", *a])
        return json.loads(capsys.readouterr().out)
    got = run("my-average", "--symbol", "btcusdt")
    assert got["started"] is False and "your own AI plan" in got["cost"] and "one question" in got["cost"] and "--symbol BTCUSDT --yes" in got["says"]
    assert "average of `length`" in got["sends"]["words"] and "names of accounts" in got["left_out"] and agent.calls() == []
    same = ('def generate(candles, params, position):\n    part = [c["close"] for c in candles[-params["length"]:]]\n    mean = sum(part) / len(part)\n'
            '    now = candles[-1]["close"]\n    if position != "long" and now > mean:\n        return {"action": "long", "stop": mean * 0.9}\n'
            '    if position == "long" and now < mean:\n        return {"action": "flat"}\n    return {"action": "hold"}\n')
    agent.answer(answer(same))
    got = run("my-average", "--symbol", "BTCUSDT", "--yes")
    assert got["state"] == "same" and got["says"].startswith("Both builds do the same") and got["symbol"] == "BTCUSDT" and "code" not in got
    assert len(agent.calls()) == 1 and "my-secret-venue" not in json.dumps(agent.calls()[0]["prompt"])
    assert state.read_runs() == [] and deployments.load() == [] and events("test_not_saved") == []
    assert run("my-average", "--show")["last"]["state"] == "same"
    full = run("my-average", "--code", "--prompt")["last"]
    assert "len(part)" in full["code"] and "ONE trading rule" in full["prompt"]
    md.write_text(md.read_text() + "\nOne more word.\n")
    assert run("my-average", "--show")["last"]["changed"] is True
    with pytest.raises(SystemExit):
        cli.main(["second-build", "my-average", "--stop"])
    assert "nothing to stop" in capsys.readouterr().out


@walled
def test_the_page_asks_for_a_yes_and_the_dashboard_makes_it_also_while_auto_ideas_is_off(agent, api, mine, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sb, "due", DUE)
    md = mine.path / "strategy.md"
    md.write_text(md.read_text().replace("timeframe: 1h", "timeframe: 4h\ndata: testsrc").replace("markets: [TESTUSDT]", "markets: [BTCUSDT]"))
    url = "/api/auto-ideas/second-build"
    assert api(url + "?strategy=my-average")[1]["says"] == "It has no second build yet."
    for page in (True, False):
        status, body = api(url, {"action": "start", "strategy": "my-average"}, page=page)
        assert status == 409 and "Ask the user first" in body["error"] and "AI plan" in body["cost"] and agent.calls() == []
    assert api(url, {"action": "start", "strategy": "nope", "yes": True})[0] == 400
    assert api(url, {"action": "x"})[0] == 400 and api(url, {"action": "stop"})[0] == 409
    assert api(url + "?id=nope")[0] == 404
    agent.answer(answer(CODE_WRONG))
    status, body = api(url, {"action": "start", "strategy": "my-average", "yes": True})
    assert status == 200 and body["state"] == "off" and body["second_build"]["on"] is True
    until(lambda: sb.records(), 60)
    got = api(url + "?strategy=my-average")[1]
    assert got["last"]["state"] == "differ" and got["now"] is None and got["records"][0]["id"] == got["last"]["id"] and "code" not in got["last"]
    assert "* 1.01" in api(f"{url}?id={got['last']['id']}")[1]["code"]
    assert ai.ideas() == [] and ai.status()["tally"]["tried"] == 0


def test_the_cost_is_said_and_the_link_only_reads_it():
    assert "one question, or two with a repair" in ai.status()["second_build"]["uses"]
    assert remote.POST_RIGHTS["/api/auto-ideas/second-build"] == "never" and remote.GET_RIGHTS["/api/auto-ideas/second-build"] == "view"


def test_the_cost_of_the_first_ideas_names_the_second_build_while_it_is_on():
    assert "One or two more for each idea that passes" in ai.first_run.cost()
    ai.set_settings({"second_build": False}, "dashboard", page=True)
    assert "One or two more" not in ai.first_run.cost()


def test_loading_it_starts_nothing_and_knows_no_trader(tmp_path):
    out = subprocess.run([sys.executable, "-c", "import sys\nfrom dashboard import second_build\nprint(sorted(m for m in sys.modules if m in "
                          "('dashboard.trader', 'dashboard.secrets') or m.startswith('dashboard.adapters')))"],
                         cwd=str(Path(sb.__file__).resolve().parents[1]), capture_output=True, text=True, timeout=60,
                         env={**os.environ, "OPENTRADINGAGENTS_HOME": str(tmp_path)})
    assert out.stdout.strip() == "[]", out.stdout + out.stderr
