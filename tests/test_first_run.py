"""The first run of Auto ideas (first_run.py): 5 ideas after one yes, what holds it up or ends it, the daily limit, the offer and
who gets it, and the same from the page's route and the command line. A stand-in agent program and made-up prices."""
import json
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))
import fake_parts  # noqa: E402
from fake_agent import FakeAgent  # noqa: E402

from dashboard import agent_program, auto_ideas as ai, cli, deployments, first_run as fr, locked_code, remote, state  # noqa: E402
from test_auto_ideas import NEVER, TURN, agent, engine, go, idea, prices  # noqa: E402,F401 - fixtures

walled = pytest.mark.skipif(locked_code._wall() is None, reason="Auto ideas needs a system sandbox, and there is none here")
HOUR = 3600


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(fr, "_looked", {})
    monkeypatch.setattr(ai.auto_draft, "bars_of", lambda *a, **k: 0)     # no prices for the example strategy: test_example.py
    fr.asked.clear()


@pytest.fixture
def ready(tmp_path, monkeypatch):
    """An agent program that is there and signed in, a sandbox, and a calm computer."""
    a = FakeAgent(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{a.folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(ai, "crowded", lambda: False)
    monkeypatch.setattr(locked_code, "can_lock", lambda fresh=False: True)
    return a


@pytest.fixture
def quick(ready, monkeypatch):
    """An engine whose ideas end at once, each as ``script`` says next: pass, fail, unfinished, or the kind of a trouble."""
    monkeypatch.setattr(ai.auto_draft, "part", lambda *a, **k: {})
    e = ai.Engine()
    e.script, e.kinds, e.gate, e.inside = [], [], None, threading.Event()

    def one(self, run, program, stop):
        self.kinds.append(run["asset"])
        self.inside.set()
        while self.gate and not self.gate.is_set():
            if stop.wait(0.01):
                raise agent_program.NoAnswer("stopped", "It was stopped.")
        word = self.script.pop(0) if self.script else "fail"
        if word in ("pass", "fail", "unfinished"):
            return self._line(run, word, f"It was a {word}.")
        if word == "nothing":
            raise ai.NothingFits({"says": "Allow stocks.", "change": None, "parked": 0})
        if word in ("prices", "sandbox", None):
            raise ai.Unfinished("The price source (x) is busy.", word)
        raise agent_program.NoAnswer(word, f"No answer: {word}.")
    monkeypatch.setattr(ai.Engine, "_one", one)
    yield e
    e.stop.set()
    if e.thread:
        e.thread.join(10)


def step(e, now=None):
    e.tick(now)
    if e.thread:
        e.thread.join(20)
        assert not e.thread.is_alive()
    return ai.status(now)["first_run"]


def steps(e, n, now=None):
    for _ in range(n):
        got = step(e, now)
    return got


def limit(n):
    ai.set_settings({"max_per_day": n}, "dashboard", page=True)


def tried():
    return len(ai.ideas())


# ------------------------------------------------------------------ the 5

def test_it_never_starts_without_a_yes(quick):
    assert steps(quick, 3) is None and tried() == 0
    offer = ai.status()["first_offer"]
    assert offer["show"] is False and offer["ready"] and offer["problem"] is None and offer["count"] == 5
    assert "your own AI plan" in offer["cost"] and "5 to 10 questions" in offer["cost"] and "$" not in offer["cost"]
    assert not (state.home() / ai.FILE).exists()


def test_a_yes_switches_it_on_and_five_run_one_after_the_other(quick):
    quick.script = ["fail", "pass", "unfinished", "fail", "fail"]
    before = ai.status()["settings"]
    fr.start("dashboard")
    got = ai.status()["first_run"]
    assert (got["state"], got["wanted"], got["done"], got["now"], got["more"]) == ("running", 5, 0, None, None) and got["says"].startswith("Idea 1 of 5")
    assert ai.status()["settings"] == {**before, "on": True, "to_paper": True}       # what the offer said, nothing else
    got = steps(quick, 3)
    assert (got["state"], got["done"], got["passed"], got["failed"], got["unfinished"]) == ("running", 3, 1, 1, 1)
    assert got["ids"] == [r["id"] for r in ai.ideas()] and "Idea 4 of 5" in got["says"]
    got = steps(quick, 4)
    assert (got["state"], got["done"], got["passed"], got["failed"], got["unfinished"]) == ("done", 5, 1, 3, 1) and tried() == 5
    assert got["says"] == "5 ideas tried: 1 passed, 3 did not, 1 had no result." and got["ended_at"]
    st = ai.status()
    assert st["state"] == "waiting" and st["next_at"] - time.time() > 3 * HOUR and st["first_offer"] is None
    with pytest.raises(ai.Busy, match="5 more"):
        fr.start("dashboard")


def test_the_offer_says_paper_and_somebody_who_used_it_before_keeps_that_setting(quick):
    assert "starts on paper, never with real money" in ai.status()["first_offer"]["cost"]
    ai.set_settings({"on": True, "to_paper": False}, "dashboard", page=True)
    fr.start("dashboard")
    assert ai.status()["settings"]["to_paper"] is False


def test_none_passed_says_that_it_is_normal(quick):
    fr.start("dashboard")
    assert steps(quick, 5)["says"] == "5 ideas tried: 0 passed, 5 did not. Most ideas fail, so this is normal."


def test_the_kinds_of_market_vary_as_they_do_today(quick):
    ai.set_settings({"markets": ["crypto", "stocks", "commodities"]}, "dashboard", page=True)
    fr.start("dashboard")
    steps(quick, 5)
    assert quick.kinds == ["crypto", "stocks", "commodities", "crypto", "stocks"]


def test_the_idea_in_progress_is_named(quick):
    quick.gate = threading.Event()
    fr.start("dashboard")
    quick.tick()
    assert quick.inside.wait(5)
    got, now = ai.status()["first_run"], ai.status()["now"]
    assert got["now"] == now["id"] == got["ids"][-1] and got["done"] == 0 and got["says"] == "Idea 1 of 5 is being tried."
    quick.gate.set()
    assert step(quick)["now"] is None


@walled
def test_with_the_whole_engine_a_pass_starts_on_paper_and_nothing_goes_live(agent, engine):  # noqa: F811
    limit(4)
    agent.answer(idea(), idea("never", NEVER), idea("turn-two", TURN.replace("rising", "up still")))
    fr.start("dashboard")
    go(engine)
    st = go(engine)
    assert st["first_run"]["done"] == 2 and st["first_run"]["passed"] == 1 and st["first_run"]["wanted"] == 4
    rows = deployments.load()
    assert rows and {(r["strategy"], r["mode"]) for r in rows} == {(ai.ideas()[0]["name"], "paper")}    # what the yes was to, no further
    # one question for the first, two for the one that needed a repair, and none to see whether it is signed in
    assert len(agent.calls()) == 3 and (agent.folder / "asked-status").read_text() == "xx"


# ------------------------------------------------------------------ the daily limit

def test_fewer_fit_today_and_it_says_so(quick):
    limit(4)
    fr.start("dashboard")
    got = ai.status()["first_run"]
    assert got["wanted"] == 4 and "Today's limit of 4 ideas leaves room for 4." in got["says"]
    got = steps(quick, 6)
    assert got["state"] == "done" and tried() == 4 and "left room for 4" in got["says"]


def test_five_more_asks_before_it_goes_over_and_the_yes_is_for_that_run(quick):
    fr.start("dashboard")
    got = steps(quick, 5)
    assert got["more"] == {"count": 5, "over_limit": 2, "asks": "5 more go 2 over today's limit of 8 ideas: allow that for this run only? "
                                                                "Your setting stays at 8."}
    for no in (None, False):
        with pytest.raises(ai.Busy, match="2 over today's limit"):
            fr.more(no, "dashboard")
    with pytest.raises(ValueError):
        fr.more("yes", "dashboard")
    assert steps(quick, 2)["state"] == "done" and tried() == 5
    fr.more(True, "dashboard")
    got = steps(quick, 7)
    assert (got["state"], got["done"], tried()) == ("done", 5, 10) and ai._read()["settings"]["max_per_day"] == 8
    assert got["more"]["over_limit"] == 5
    ai._update(lambda d: d["state"].update(next_at=time.time()))
    step(quick)
    assert tried() == 10 and ai.status()["state"] == "cap"          # the schedule still keeps to the limit
    fr.more(True, "dashboard")
    ai._update(lambda d: d["state"]["first"].update(over=False))     # without that yes it would stop at the limit
    assert "limit of 8" in step(quick)["says"] and tried() == 10


def test_five_more_that_fit_ask_nothing(quick):
    limit(12)
    fr.start("dashboard")
    assert steps(quick, 5)["more"] == {"count": 5, "over_limit": 0, "asks": None}
    fr.more(None, "dashboard")
    assert steps(quick, 5)["done"] == 5 and tried() == 10


def test_a_limit_made_lower_halfway_ends_it(quick):
    fr.start("dashboard")
    steps(quick, 4)
    limit(4)
    got = steps(quick, 2)
    assert (got["state"], tried()) == ("stopped", 4) and got["says"] == "Today's limit of 4 ideas is reached after 4 ideas."


def test_no_room_today_refuses_the_start(quick):
    ai.set_settings({"on": True, "max_per_day": 4}, "dashboard", page=True)
    for _ in range(4):
        ai._update(lambda d: d["state"].update(next_at=time.time()))
        step(quick)
    with pytest.raises(ai.Busy, match="tomorrow"):
        fr.start("cli")
    assert ai.status()["first_run"] is None


# ------------------------------------------------------------------ one at a time

def test_two_starts_make_one_run(quick):
    said = []

    def press():
        try:
            fr.start("dashboard")
            said.append("yes")
        except ai.Busy as e:
            said.append(str(e))
    both = [threading.Thread(target=press) for _ in range(4)]
    [t.start() for t in both], [t.join(20) for t in both]
    assert sorted(x == "yes" for x in said) == [False, False, False, True] and any("already" in x for x in said)
    assert steps(quick, 7)["done"] == 5 and tried() == 5


def test_a_start_beside_a_scheduled_idea_waits_for_it_and_counts_it(quick):
    ai.set_settings({"on": True, "max_per_day": 4}, "dashboard", page=True)
    quick.gate = threading.Event()
    quick.tick()
    assert quick.inside.wait(5)
    fr.start("dashboard")
    got = ai.status()["first_run"]
    assert got["wanted"] == 3 and got["now"] is None and "when the one that runs now is done" in got["says"]
    quick.tick()
    assert len([t for t in threading.enumerate() if t.name == "auto-ideas"]) == 1
    quick.gate.set()
    got = steps(quick, 5)
    assert got["state"] == "done" and got["done"] == 3 and tried() == 4 and ai.ideas()[0]["id"] not in got["ids"]


def test_a_scheduled_idea_that_was_just_due_does_not_slip_in_between(quick):
    ai.set_settings({"on": True}, "dashboard", page=True)
    program = agent_program.find()
    fr.start("dashboard")           # between the look of the engine and its start
    assert quick._begin(time.time(), [], program) is None
    ai._update(lambda d: d["state"].update(next_at=time.time() - 5))
    assert steps(quick, 5)["done"] == 5 and tried() == 5
    assert quick._begin(time.time(), ai.ideas(), program, first=True) is None


def test_run_one_now_is_told_to_wait(quick):
    fr.start("dashboard")
    with pytest.raises(ai.Busy, match="starts by itself"):
        ai.ask_now("dashboard")


def test_a_second_program_does_not_do_it_twice(quick):
    fr.start("dashboard")
    step(quick)
    other = ai.Engine()
    if ai.fcntl:
        other.tick()
        assert other.thread is None and tried() == 1


# ------------------------------------------------------------------ stop, pause, off

def test_stop_ends_the_idea_in_progress_and_leaves_auto_ideas_on(quick):
    quick.gate = threading.Event()
    fr.start("dashboard")
    quick.tick()
    assert quick.inside.wait(5)
    fr.stop("dashboard")
    with pytest.raises(ai.Busy, match="still ending"):
        fr.start("dashboard")
    got = step(quick)
    assert (got["state"], got["unfinished"], got["now"], got["left"]) == ("stopped", 1, None, 4) and got["says"] == "You stopped it after 1 idea."
    assert ai.ideas()[0]["reason"] == "You stopped it while it ran."
    st = ai.status()
    assert st["settings"]["on"] and st["state"] == "waiting" and st["next_at"] > time.time() + 3 * HOUR and "fails" not in ai._read()["state"]
    assert "halt" not in ai._read()["state"]
    with pytest.raises(ai.Busy, match="nothing to stop"):
        fr.stop("dashboard")
    steps(quick, 3)
    assert tried() == 1


def test_a_stopped_run_goes_on_with_what_is_left(quick):
    fr.start("dashboard")
    steps(quick, 2)
    fr.stop("dashboard")
    assert fr.would_run() == 3
    fr.start("dashboard")
    got = steps(quick, 5)
    assert (got["state"], got["wanted"], got["done"], tried()) == ("done", 5, 5, 5)


@pytest.mark.parametrize("change, word", [({"on": False}, "You turned Auto ideas off after 1 idea."), ({"paused": True}, "You paused Auto ideas after 1 idea.")])
def test_off_and_pause_end_it_for_good(quick, change, word):
    fr.start("dashboard")
    step(quick)
    ai.set_settings(change, "dashboard", page=True)
    assert (ai.status()["first_run"]["state"], ai.status()["first_run"]["says"]) == ("stopped", word)
    with pytest.raises(ai.Busy):
        fr.more(None, "dashboard")
    ai.set_settings({"on": True, "paused": False}, "dashboard", page=True)
    ai._update(lambda d: d["state"].update(next_at=time.time() + 9999))
    assert steps(quick, 2)["state"] == "stopped" and tried() == 1


def test_off_ends_the_idea_in_progress(quick):
    quick.gate = threading.Event()
    fr.start("dashboard")
    quick.tick()
    assert quick.inside.wait(5)
    ai.set_settings({"on": False}, "dashboard", page=True)
    got = step(quick)
    assert got["state"] == "stopped" and got["unfinished"] == 1 and "turned Auto ideas off" in ai.ideas()[0]["reason"]


# ------------------------------------------------------------------ troubles

def test_ideas_without_a_result_do_not_end_it_and_the_pause_rule_waits_for_the_end(quick):
    quick.script = ["unfinished"] * 5
    fr.start("dashboard")
    got = steps(quick, 4)
    assert got["state"] == "running" and got["unfinished"] == 4 and not ai.status()["settings"]["paused"]
    got = steps(quick, 2)
    assert got["state"] == "done" and got["says"].startswith("5 ideas tried: 0 passed, 0 did not, 5 had no result.")
    assert ai.status()["settings"]["paused"] and "5" not in ai._read()["state"]["stopped"]["says"][:2]     # as after any three in a row


@pytest.mark.parametrize("kind, word", [("limit", "no room left"), ("prices", "price source is busy")])
def test_a_busy_plan_or_price_source_holds_it_up_once_then_ends_it(quick, kind, word):
    quick.script = [kind] * 9
    fr.start("dashboard")
    assert step(quick)["state"] == "running"
    got, t = step(quick), time.time()
    assert got["state"] == "waiting" and word in got["says"] and got["unfinished"] == 2
    assert t + 1700 < ai.status()["next_at"] < t + 1900
    assert steps(quick, 3)["unfinished"] == 2               # not one more meanwhile
    got = step(quick, time.time() + fr.WAIT + 1)
    assert got["state"] == "stopped" and got["unfinished"] == 3 and got["says"].endswith("start again later.") and got["left"] == 2
    steps(quick, 3)
    assert tried() == 3


def test_it_goes_on_by_itself_when_the_trouble_is_over(quick):
    quick.script = ["prices", "prices", "pass"]
    fr.start("dashboard")
    assert steps(quick, 2)["state"] == "waiting"
    later = time.time() + fr.WAIT + 1
    got = step(quick, later)
    assert got["state"] == "running" and got["passed"] == 1
    assert steps(quick, 3, later)["state"] == "done" and tried() == 5


def test_two_different_troubles_do_not_end_it(quick):
    quick.script = ["prices", "limit", "prices", "limit", "prices"]
    fr.start("dashboard")
    assert steps(quick, 5)["state"] == "done" and tried() == 5


@pytest.mark.parametrize("kind", ["model", "old", "unsafe"])
def test_a_trouble_that_needs_the_person_ends_it_after_two(quick, kind):
    quick.script = [kind] * 5
    fr.start("dashboard")
    got = steps(quick, 4)
    assert got["state"] == "stopped" and tried() == 2 and got["says"].count(".") <= 2


def test_signed_out_uses_up_no_idea(quick):
    quick.script = ["signed_out", "signed_out", "pass"]
    fr.start("dashboard")
    got = step(quick)
    assert got["state"] == "running" and got["done"] == 0 and got["ids"] == []
    assert step(quick)["state"] == "running"        # it waits a minute before it asks again
    got = step(quick, time.time() + fr.AGAIN + 1)
    assert got["state"] == "stopped" and "signed out" in got["says"] and got["left"] == 5 and tried() == 0
    fr.start("dashboard")
    assert ai.status()["state"] == "waiting" and step(quick)["passed"] == 1


def test_nothing_fits_ends_it_with_what_would_help(quick):
    quick.script = ["nothing"]
    fr.start("dashboard")
    got = step(quick)
    assert got["state"] == "stopped" and got["says"] == "Nothing fits this account now. Allow stocks." and tried() == 0 and got["ids"] == []


def test_an_agent_program_that_is_gone_is_waited_for(quick, monkeypatch):
    fr.start("dashboard")
    there = os.environ["PATH"]
    monkeypatch.setenv("PATH", "/nowhere")
    got = step(quick)
    assert got["state"] == "waiting" and "when it is back" in got["says"] and tried() == 0
    monkeypatch.setenv("PATH", there)
    assert step(quick, time.time() + fr.LOOK_AGAIN + 1)["done"] == 1


def test_a_live_candle_and_a_busy_computer_hold_it_up(quick, monkeypatch):
    fr.start("dashboard")
    monkeypatch.setattr(ai, "quiet_until", lambda now: now + 60)
    got = step(quick)
    assert got["state"] == "waiting" and "candle of a live strategy" in got["says"]
    monkeypatch.setattr(ai, "quiet_until", lambda now: None)
    monkeypatch.setattr(ai, "crowded", lambda: True)
    got = step(quick, time.time() + 61)
    assert "very busy" in got["says"] and tried() == 0
    monkeypatch.setattr(ai, "crowded", lambda: False)
    assert step(quick, time.time() + 62 + ai.WAIT_CROWDED)["done"] == 1


@pytest.mark.parametrize("error, kind", [("HTTP Error 429: Too Many Requests", "prices"), ("<urlopen error x>", "prices"), ("no such market", None)])
def test_which_price_troubles_count(error, kind):
    assert ai._price_trouble(error) == kind


# ------------------------------------------------------------------ reloads and restarts

def test_a_restart_in_the_middle_goes_on_with_the_next_one(quick):
    quick.gate = threading.Event()
    fr.start("dashboard")
    quick.gate.set()
    step(quick)
    # the app ended while the second one ran
    ai._update(lambda d: (d["state"]["first"].update(ids=[*d["state"]["first"]["ids"], "cut-off"]), d["state"].update(
        run={"id": "cut-off", "number": 2, "asset": "stocks", "step": "idea", "part": "idea", "started_at": int(time.time()), "step_at": time.time(),
             "pid": 999_999_999, "agent": "claude-code", "took": {}})))
    assert ai.status()["first_run"]["now"] is None
    quick._held[1].close()
    quick._held = None
    got = step(quick)
    assert ai.ideas()[1]["reason"] == "The dashboard was closed while it ran." and got["unfinished"] == 1 and got["done"] == 3
    assert steps(quick, 4)["state"] == "done" and tried() == 5


def test_after_more_than_a_day_it_waits_for_a_yes(quick):
    fr.start("dashboard")
    steps(quick, 2)
    ai._update(lambda d: d["state"]["first"].update(seen=time.time() - fr.DAY - 60))
    got = steps(quick, 3)
    assert got["state"] == "stopped" and got["says"] == "The app was off for over a day, so it waits for you: start again to try the other 3."
    assert tried() == 2
    fr.start("dashboard")
    assert steps(quick, 5)["done"] == 5 and tried() == 5


def test_a_shorter_break_or_a_long_wait_with_the_app_open_does_not_end_it(quick):
    fr.start("dashboard")
    step(quick)
    ai._update(lambda d: d["state"]["first"].update(seen=time.time() - fr.DAY + 600))
    assert step(quick)["done"] == 2
    ai._update(lambda d: d["state"]["first"].update(until=time.time() + 9 * fr.DAY, state="waiting", why="crowded"))
    now = time.time()
    for h in range(1, 60):
        got = step(quick, now + h * HOUR)
    assert got["state"] == "waiting" and tried() == 2


def test_a_damaged_record_switches_auto_ideas_off_and_says_so(quick):
    fr.start("dashboard")
    raw = json.loads((state.home() / ai.FILE).read_text())
    for bad in ({"ids": "x"}, {"wanted": 0}, {"state": "odd"}, {"seen": None}):
        (state.home() / ai.FILE).write_text(json.dumps({**raw, "state": {**raw["state"], "first": {**raw["state"]["first"], **bad}}}))
        st = ai.status()
        assert st["state"] == "off" and "could not be read" in st["problem"]["says"] and st["first_run"] is None and st["first_offer"] is None


# ------------------------------------------------------------------ not ready

def test_without_an_agent_program_it_says_so_and_refuses(quick, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")
    got = ai.status()["first_offer"]
    assert not got["ready"] and got["problem"] == fr.NO_AGENT
    with pytest.raises(ai.Busy, match="No agent program"):
        fr.start("dashboard")
    assert not (state.home() / ai.FILE).exists()


@pytest.mark.parametrize("why", ["signed_out", "sandbox"])
def test_signed_out_or_no_sandbox_is_found_by_the_engine_and_refuses(quick, ready, monkeypatch, why):
    said = fr.SIGNED_OUT if why == "signed_out" else fr.NO_SANDBOX
    ready.mode(**({"signed_out": True} if why == "signed_out" else {}))
    if why == "sandbox":
        monkeypatch.setattr(locked_code, "can_lock", lambda fresh=False: False)
    told = []
    quick.publish = lambda ev, body: told.append(body)
    assert ai.status()["first_offer"]["ready"]         # a page never looks itself
    assert not (ready.folder / "asked-status").exists()
    quick.tick()
    quick.looking.join(20)
    got = ai.status()["first_offer"]
    assert not got["ready"] and got["problem"] == said and told[-1]["first_offer"]["problem"] == said
    with pytest.raises(ai.Busy) as e:
        fr.start("dashboard")
    assert str(e.value) == said and ai.status()["state"] == "off" and ready.calls() == []
    ready.mode()
    monkeypatch.setattr(locked_code, "can_lock", lambda fresh=False: True)
    fr.start("dashboard")
    assert ai.status()["first_run"]["state"] == "running"


def test_a_program_that_does_not_know_the_question_is_not_asked_it(ready):
    ready.mode(old=True, signed_out=True)
    assert agent_program.signed_out(agent_program.find()) is False and (ready.folder / "asked-status").read_text() == "x"


# ------------------------------------------------------------------ the offer

def connect(name="demo-exchange", exchange="binance"):
    state.write_json("connections.json", {name: {"kind": "ccxt", "exchange": exchange}})


def test_not_now_then_one_more_time_when_a_venue_is_added(ready):
    state.answer("goal", {"kind": "learn", "text": ""})
    fr.not_now("dashboard")
    assert ai.status()["first_offer"]["show"] is False and ai.status()["state"] == "off"
    state.answer("venues", "later")
    assert ai.status()["first_offer"]["show"] is False
    state.answer("venues", "binance")
    got = ai.status()["first_offer"]
    assert (got["show"], got["because"]) == (True, "venue") and got["ready"]
    assert ai.status()["first_offer"]["show"]           # still there after a reload, until it is answered
    fr.not_now("dashboard")
    connect("other", "okx")
    got = ai.status()["first_offer"]
    assert got["show"] is False and got["because"] is None
    fr.not_now("dashboard")
    state.write_json("connections.json", {})
    connect("third", "bybit")
    assert ai.status()["first_offer"]["show"] is False       # never again


def test_a_goal_that_is_newly_set_brings_it_back_too(ready):
    fr.not_now("dashboard")
    fr.not_now("dashboard")           # pressed twice: still one Not now
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    assert ai.status()["first_offer"]["because"] == "goal"


def test_a_connection_counts_as_a_venue(ready):
    fr.not_now("dashboard")
    connect()
    assert ai.status()["first_offer"]["because"] == "venue"


def test_a_start_after_not_now_ends_the_offer(quick):
    fr.not_now("dashboard")
    fr.start("dashboard")
    assert ai.status()["first_offer"] is None


@pytest.mark.parametrize("how", ["on", "was_on", "ideas", "before"])
def test_somebody_who_used_it_before_gets_no_offer_and_nothing_changes(quick, how):
    if how in ("on", "was_on"):
        ai.set_settings({"on": True, "every_hours": 8}, "dashboard", page=True)
    if how == "was_on":
        ai.set_settings({"on": False}, "dashboard", page=True)
    if how == "ideas":
        (state.home() / ai.LOG).write_text(json.dumps({"id": "a", "number": 1, "result": "fail", "at": 5, "reason": "x"}) + "\n")
    if how == "before":
        ai.set_before("120:6", "dashboard")
    if how == "on":
        ai._update(lambda d: d["state"].update(next_at=time.time() + 9999))
    files = {p.name: p.read_bytes() for p in state.home().iterdir() if p.is_file()}
    assert ai.status()["first_offer"] is None and ai.status()["first_run"] is None and fr.for_next() is None
    fr.not_now("dashboard")
    connect()
    quick.tick()
    (state.home() / "connections.json").unlink()
    assert ai.status()["first_offer"] is None
    now = {p.name: p.read_bytes() for p in state.home().iterdir() if p.is_file() and p.name in files}
    assert now == files and quick.thread is None and ai.status()["settings"]["every_hours"] == (8 if how in ("on", "was_on") else 4)


@pytest.mark.parametrize("goal, venue", [(True, True), (True, False), (False, True), (False, False)])
def test_it_works_with_a_goal_a_venue_both_or_neither(quick, goal, venue):
    if goal:
        state.answer("goal", {"kind": "trade", "text": "grow it slowly"})
    if venue:
        state.answer("venues", "binance")
    fr.start("dashboard")
    assert step(quick)["done"] == 1


@walled
@pytest.mark.parametrize("goal, venue", [(True, False), (False, True), (False, False)])
def test_the_real_parts_prepare_an_idea_with_what_is_there(monkeypatch, goal, venue):
    from dashboard import idea_brief
    monkeypatch.setattr(idea_brief, "_listed", lambda source, fresh: ([], None, "no list in tests"))
    if goal:
        state.answer("goal", {"kind": "trade", "text": "grow it slowly"})
    if venue:
        state.answer("venues", "binance")
    got = ai.prepare(ai._read()["settings"], 7, "crypto")
    assert not got.get("error") and (got.get("nothing") or got["direction"]["kind"] in ("crypto", "stocks")), got


# ------------------------------------------------------------------ the route

def test_the_route_does_all_four_and_answers_with_the_whole_body(api, quick):
    code, got = api("/api/auto-ideas/first-run", {"action": "not_now"})
    assert code == 200 and got["first_offer"]["show"] is False and got["first_run"] is None
    code, got = api("/api/auto-ideas/first-run", {"action": "start"})
    assert code == 200 and got["first_run"]["wanted"] == 5 and got["settings"]["on"] and got["first_offer"] is None
    code, got = api("/api/auto-ideas/first-run", {"action": "start"})
    assert code == 409 and "already" in got["error"]
    code, got = api("/api/auto-ideas/first-run", {"action": "stop"})
    assert code == 200 and got["first_run"]["state"] == "stopped" and got["first_run"]["more"]["count"] == 5
    code, got = api("/api/auto-ideas/first-run", {"action": "odd"})
    assert code == 400 and "start, stop, more or not_now" in got["error"]
    assert set(api("/api/auto-ideas")[1]) >= {"first_run", "first_offer"}
    limit(4)
    code, got = api("/api/auto-ideas/first-run", {"action": "more"})
    assert code == 409 and "allow that for this run only" in got["error"]
    code, got = api("/api/auto-ideas/first-run", {"action": "more", "over_limit_ok": True})
    assert code == 200 and got["first_run"]["wanted"] == 5


def test_a_program_without_the_page_must_say_that_the_person_said_yes(api, quick):
    code, got = api("/api/auto-ideas/first-run", {"action": "start"}, page=False)
    assert code == 409 and "Ask the user first" in got["error"] and ai.status()["state"] == "off"
    assert api("/api/auto-ideas/first-run", {"action": "start", "yes": "true"}, page=False)[0] == 409
    assert api("/api/auto-ideas/first-run", {"action": "start", "yes": True}, page=False)[0] == 200


def test_the_remote_link_never_reaches_it():
    for access in ("read", "view", "full"):
        assert not remote.post_allowed("/api/auto-ideas/first-run", {"action": "stop"}, {"access": access, "allow_keys": True})[0]


# ------------------------------------------------------------------ the command line

def run_cli(capsys, *args):
    capsys.readouterr()
    cli.main(["auto-ideas", *args])
    return json.loads(capsys.readouterr().out)


def test_the_command_asks_first_and_does_every_step(quick, capsys, monkeypatch):
    got = run_cli(capsys, "first-run", "start")
    assert got["started"] is False and got["ready"] and "5 to 10 questions" in got["cost"] and "--yes" in got["says"]
    assert ai.status()["state"] == "off"
    with pytest.raises(SystemExit, match="not running"):
        cli.main(["auto-ideas", "first-run", "start", "--yes"])
    monkeypatch.setattr(ai, "dashboard_runs", lambda: True)
    assert run_cli(capsys, "first-run", "start", "--yes")["first_run"]["state"] == "running"
    step(quick)
    got = run_cli(capsys, "first-run")
    assert got["first_run"]["done"] == 1 and got["ideas"][0]["result"] == "fail" and "Idea 2 of 5" in got["says"]
    assert run_cli(capsys, "first-run", "stop")["first_run"]["state"] == "stopped"
    limit(4)
    with pytest.raises(SystemExit):
        cli.main(["auto-ideas", "first-run", "more"])
    assert "over today's limit" in capsys.readouterr().out
    got = run_cli(capsys, "first-run", "more", "--over-limit")
    assert got["first_run"]["wanted"] == 5 and ai._read()["settings"]["max_per_day"] == 4
    with pytest.raises(SystemExit):
        cli.main(["auto-ideas", "first-run", "odd"])


def test_not_now_from_the_command_line(ready, capsys):
    got = run_cli(capsys, "first-run", "not-now")
    assert got["first_offer"]["show"] is False and "any time" in got["says"] and ai._read()["state"]["offer"]["times"] == 1


def test_next_offers_it_after_the_goal_until_it_is_answered(quick, monkeypatch):
    assert "first-run" not in (cli._next_step()["command"] or "")           # the goal comes first
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    before = sorted(p.name for p in state.home().iterdir())
    with state.read_only():
        got = cli._next_step()
    assert got["step"] == "describe" and got["command"] == "opentradingagents auto-ideas first-run start" and "find ideas" in got["says"]
    assert sorted(p.name for p in state.home().iterdir()) == before
    fr.not_now("cli")
    assert cli._next_step()["command"] is None
    fr.start("cli")
    got = cli._next_step()
    assert got["command"] == "opentradingagents auto-ideas first-run" and "Idea 1 of 5" in got["says"]
