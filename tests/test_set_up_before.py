"""Somebody who set this up before keeps everything: no first screens, no offer, no example and no changed setting. The homes in
fixtures/homes were written by earlier versions with their own functions: the one before Auto ideas, the first Auto ideas (switched
on), and the one that starts from the goal (switched on once, now off)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import auto_ideas as ai, deployments, example, first_run, next_step, state

HOMES = Path(__file__).parent / "fixtures" / "homes"
KEPT = ("config.yaml", "profile.json", "auto_ideas.json", "deployments.json", "connections.json")


@pytest.fixture(params=["main", "auto_ideas", "auto_ideas_library"])
def before(request, strat_home):
    shutil.copytree(HOMES / request.param, strat_home, dirs_exist_ok=True)
    return request.param


def files():
    return {n: (state.home() / n).read_bytes() for n in KEPT if (state.home() / n).exists()}


def test_nothing_is_asked_offered_or_changed(before, api):
    was = files()
    status, p = api("/api/profile")
    assert status == 200 and p["onboarded"] and p["returning"] and p["missing"] == [] and p["unanswered"] == [] and p["goal_kind"] == "trade"
    assert p["answers"]["goal_make_usd"] is None and p["answers"]["max_total_loss_usd"] == 200.0 and p["answers"]["risk_per_trade_usd"] == 25.0
    st = api("/api/auto-ideas")[1]
    assert st["first_run"] is None and st["example"] is None
    assert st["first_offer"] is None if before != "main" else st["first_offer"]["show"] is False
    assert st["settings"]["on"] is (before == "auto_ideas") and st["settings"]["to_paper"] is False
    assert state.per_trade_chosen()                 # a loss per trade chosen before the gate keeps counting
    nxt = next_step.compute(state.onboarding(), deployments.stages(), deployments.summary(), first_ideas=first_run.for_next())
    assert nxt["step"] == "paper" and "find ideas" not in nxt["says"]
    if before != "main":
        first_run.not_now("dashboard")      # nothing is noted for somebody the offer is not for
    engine = ai.Engine()
    first_run.beat(1_760_000_500)
    engine._add_example()
    assert engine.adding is None
    assert files() == was and [r["strategy"] for r in deployments.load()] == ["sample-trend"]


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's own gate")
def test_the_first_screens_stay_away(before):
    src = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "onboard.js").read_text()
    at = src.index("export function shouldOpenFirstRun(")
    gate = src[at:src.index("\n}\n", at) + 2].replace("export ", "")
    p = state.onboarding()
    for data in (p, {**p, "onboarded": False}):         # also for one whose goal was never asked
        r = subprocess.run(["node", "-e", f"{gate}; process.stdout.write(String(shouldOpenFirstRun({json.dumps(data)}, false)))"],
                           capture_output=True, text=True, timeout=20)
        assert r.stdout == "false", r.stderr


def test_a_start_by_them_adds_no_example_and_keeps_their_paper_setting(before, monkeypatch):
    monkeypatch.setattr(first_run, "look", lambda: None)
    first_run.start("dashboard")
    d = ai._read()
    assert d["settings"]["on"] and not example.wanted(d["state"]) and first_run.active(d["state"])
    if before != "main":
        assert d["settings"]["to_paper"] is False and d["settings"]["every_hours"] == 8
