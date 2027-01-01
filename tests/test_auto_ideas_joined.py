"""Auto ideas from end to end with every real part: goals, brief, picking, building blocks, judge, sealed months, parked ideas,
memory and trial. Only the agent program and the prices are made up."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))
from fake_agent import FakeAgent  # noqa: E402

from dashboard import agent_program, auto_draft, auto_ideas as ai, deployments, idea_judge, idea_memory, idea_park, idea_trial, locked_code, spec, state, testplan  # noqa: E402
from test_auto_ideas import engine, go, idea, on  # noqa: E402,F401 - fixtures

pytestmark = pytest.mark.skipif(locked_code._wall() is None, reason="Auto ideas needs a system sandbox, and there is none here")

#: Prices that go one way for 12 to 30 candles, with noise: following them pays, with many losses in between.
SOURCE = '''
import random, time
def candles(symbol, timeframe, bars):
    step = 14_400_000 if timeframe == "4h" else 86_400_000
    end = int(time.time() * 1000) // step
    first = end - 8000          # the same prices whatever the day
    r, out, price, n = random.Random(symbol), [], 100.0, 0
    for i in range(first, end + 1):
        if not n:
            n, way = r.randint(12, 30), r.choice((1, -1))
        n -= 1
        a, b = price, price * (1 + way * %(edge)s + r.gauss(0, 0.008) + 0.00004)
        out.append({"ts": i * step, "open": a, "high": max(a, b) * 1.002, "low": min(a, b) * 0.998, "close": b, "volume": 10.0})
        price = b
    return out[-bars - 1:]
'''
FOLLOW = '''def generate(candles, params, position):
    n = int(params["look"])
    if len(candles) < n + 2:
        return {"action": "hold", "reason": "too few candles"}
    now, then = candles[-1]["close"], candles[-1 - n]["close"]
    if position == "long":
        return {"action": "flat", "reason": "it turned"} if now < then else {"action": "hold", "reason": "still up"}
    if now > then * 1.01:
        return {"action": "long", "stop": now * (1 - params["stop"]), "reason": "it is rising"}
    return {"action": "hold", "reason": "no move"}
'''
MD = "---\nlookback: 40\nparams: {look: 5, stop: 0.05}\nrisk: {allow_short: false}\nfamily: momentum\n---\n\nFollows a rise until it turns.\n"


@pytest.fixture
def world(strat_home, monkeypatch, tmp_path):
    def prices(edge):
        (strat_home / "data" / "testsrc.py").write_text(SOURCE % {"edge": edge})
    (strat_home / "data").mkdir(exist_ok=True)
    prices(0.0035)
    for a in ("crypto", "stocks", "commodities"):
        monkeypatch.setitem(auto_draft.ASSETS, a, {**auto_draft.ASSETS[a], "source": "testsrc", "bars": 2500, "watch": ()})
    real = agent_program.clean_env
    dead = {k: "http://127.0.0.1:9" for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")}
    monkeypatch.setattr(agent_program, "clean_env", lambda p=None, extra=None: {**real(p, extra), **dead})
    monkeypatch.setattr(ai, "crowded", lambda: False)
    state.write_json("connections.json", {"demo-exchange": {"kind": "fake", "exchange": "demo", "label": "Demo", "baseline_equity": 1000.0}})
    state.set_config_path("limits.max_risk_per_trade_usd", 20)        # a room of 50 losses in a row
    a = FakeAgent(tmp_path / "bin")
    a.prices = prices
    monkeypatch.setenv("PATH", f"{a.folder}{os.pathsep}{os.environ['PATH']}")
    a.answer(idea("follow-rise", FOLLOW, strategy_md=MD, idea="Buy a rise and hold it until it turns."))
    return a


def test_a_run_with_every_real_part_passes_and_goes_on_trial(world, engine):  # noqa: F811
    on(who="mine", mine={"hold": "hours"})          # held for hours means 4h candles, which the answer is written for
    st = go(engine)
    last = st["last"]
    said = json.dumps({k: last[k] for k in ("state", "reason", "cause", "notes", "paper_note", "checks", "judged")}, indent=1)
    if os.environ.get("SHOW_JOINED"):
        Path(os.environ["SHOW_JOINED"]).write_text(json.dumps(st, indent=1) + "\n" + world.calls()[0]["prompt"])
    assert (last["result"], last["state"], last["notes"]) == ("pass", "trial", []), said
    j = last["judged"]
    assert j["state"] == "candidate" and j["sealed"] in ("held", "too_few") and j["results_per_month"] > 0 and j["from"] < j["to"] < idea_judge.sealed_from() / 1000 + 1
    assert last["sealed"]["from"] >= idea_judge.sealed_from() / 1000 - 1 and len(idea_judge.openings()) == 1
    run, = state.read_runs("follow-rise")
    assert run["to_ts"] < idea_judge.sealed_from() and len(run["symbols"]) == 6
    # what people read says money, never R, and the numbers stay beside it
    trial = idea_trial.status("follow-rise")
    texts = [*j["info"], j["goal"]["says"], trial["says"], trial["rule_says"], *(x["text"] for x in ai.learned()["lessons"]),
             *(m[k] for m in j["measures"] for k in ("label", "needed", "shown"))]
    assert not [t for t in texts if re.search(r"\d ?R\b", t)], texts
    # the judge read the trades of that backtest, not a second run: the same as testing it again
    again = idea_judge.test("follow-rise", run["symbols"], "testsrc", "4h", 2500 + ai._sealed_bars("4h", run["until"]), {}, cut=run["until"])
    once = idea_judge.from_run("follow-rise", run, 2500 + ai._sealed_bars("4h", run["until"]), run["until"])
    assert len(once["trades"]) == j["trades"]
    warm = run["from_ts"] + 50 * 14_400_000         # the second one begins two candles earlier
    one, two = ([t for t in x["trades"] if t["entry_ts"] > warm] for x in (once, again))
    assert len(one) == len(two) > 500
    for a, b in zip(one, two):
        assert (a["symbol"], a["entry_ts"], a["exit_ts"], a["side"]) == (b["symbol"], b["entry_ts"], b["exit_ts"], b["side"])
        assert (a["r"], a["gross_r"], a["cost_r"]) == pytest.approx((b["r"], b["gross_r"], b["cost_r"]), abs=0.002)
    # one test of one list of markets is one try
    count = testplan.tally(state.read_runs())
    assert (count["saved"], count["not_saved"], count["planned"]) == (1, 0, 0)
    # the pages show what the parts know, from the stored view
    trial = idea_trial.status("follow-rise")
    assert trial["state"] == "trial" and st["trial"][0]["need"] == trial["need"] and st["counts"]["trial"] == 1
    assert {d["mode"] for d in deployments.load()} == {"paper"} and len(deployments.load()) == 6
    record = next(r for r in idea_memory.records() if r["strategy"] == "follow-rise")
    assert record["state"] == "trial" and record["direction"]["kind"] == "crypto"
    assert st["goal"]["connection"] == "demo-exchange" and [a["connection"] for a in st["accounts"]] == ["demo-exchange"] and st["parts"]["library"] > 1000
    assert ai.find_blocks("", "reason")["blocks"] and all(m["label"] for m in ai.learned()["progress"]["measures"])
    # the question: small, with cards and the account in trades, and no name or amount
    q = world.calls()[0]["prompt"]
    d = json.loads(q.split("DATA START\n", 1)[1].split("\nDATA END", 1)[0])
    assert len(q) < auto_draft.FIRST_PROMPT + 500 and {c["kind"] for c in d["cards"]} >= {"reason", "tool", "exit"} and d["direction"]["reason"]
    assert "demo-exchange" not in q and "Demo" not in q and "$1,000" not in q and "$20" not in q


def test_a_rule_without_an_edge_is_dropped_with_its_cause_and_the_housekeeping_runs(world, engine):  # noqa: F811
    world.prices(0.0)
    on(who="mine", mine={"hold": "hours"})
    last = go(engine)["last"]
    assert (last["result"], last["state"]) == ("fail", "dropped") and last["cause"] in ("no_edge", "costs"), last["reason"]
    assert idea_judge.openings() == [] and deployments.load() == [] and last["learned"]
    got = auto_draft.part("house", {}, None, 300)
    assert got.get("error") is None and got["problems"] == [], got
    assert idea_memory.records() and idea_park.forward()["says"] and "follow-rise" in spec.discover()
