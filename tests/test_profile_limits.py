"""`profile --set` is not a side door around the tighten-only limits.

Two onboarding answers are money (risk per trade and the loss floor) and land in the hard
limits. From the CLI they pass the same checks as `limits --set`, with no exception: finite,
the safe direction only, and journalled. A first floor is refused there exactly as `limits`
refuses it; the dashboard sets it. `init --force` keeps the limits it finds. Fakes only."""
import json

import pytest

from dashboard import cli, state, trader


def run(capsys, *argv):
    try:
        cli.main(list(argv))
        code = 0
    except SystemExit as e:
        code = e.code
    return code, json.loads(capsys.readouterr().out)


def limits():
    return state.load_config()["limits"]


def limit_events():
    return [e for e in trader.journal(1000) if e["event"] == "limits_set"]


def test_profile_cannot_raise_the_floor(capsys):
    assert limits()["max_total_loss_usd"] == 1000.0
    code, out = run(capsys, "profile", "--set", "max_total_loss_usd=5000")
    assert code == 2 and "loosens" in out["error"]
    assert limits()["max_total_loss_usd"] == 1000.0 and limit_events() == []


def test_profile_can_lower_the_floor_and_it_is_journalled_like_limits(capsys):
    code, _ = run(capsys, "profile", "--set", "max_total_loss_usd=400")
    assert code == 0 and limits()["max_total_loss_usd"] == 400.0
    run(capsys, "limits", "--set", "max_total_loss_usd=300")
    ev = sorted(limit_events(), key=lambda e: -e["changed"]["max_total_loss_usd"])
    assert [e["changed"] for e in ev] == [{"max_total_loss_usd": 400.0}, {"max_total_loss_usd": 300.0}]
    assert ev[0]["source"] == ev[1]["source"]                         # the same record as limits --set


def test_profile_cannot_raise_the_risk_per_trade(capsys):
    code, out = run(capsys, "profile", "--set", "risk_per_trade_usd=500")
    assert code == 2 and "loosens" in out["error"]
    assert limits()["max_risk_per_trade_usd"] == 100.0


def test_profile_can_lower_the_risk_per_trade(capsys):
    code, _ = run(capsys, "profile", "--set", "risk_per_trade_usd=2.5")
    assert code == 0 and limits()["max_risk_per_trade_usd"] == 2.5
    assert limit_events()[0]["changed"] == {"max_risk_per_trade_usd": 2.5}


@pytest.mark.parametrize("v", ["nan", "inf", "-inf", "Infinity", "NaN"])
@pytest.mark.parametrize("key", ["max_total_loss_usd", "risk_per_trade_usd"])
def test_profile_refuses_a_value_that_is_not_finite(capsys, key, v):
    before = limits()
    code, out = run(capsys, "profile", "--set", f"{key}={v}")
    assert code == 2 and "error" in out
    assert limits() == before


@pytest.mark.parametrize("v", ["50", "1000000"])
def test_a_first_floor_is_refused_from_the_cli_like_limits_refuses_it(capsys, strat_home, v):
    (strat_home / "config.yaml").write_text("limits:\n  max_total_loss_usd: null\n")
    state.set_profile(goal_kind="trade")   # a trade goal, so the floor is a question that applies
    code, out = run(capsys, "profile", "--set", f"max_total_loss_usd={v}")
    code_l, out_l = run(capsys, "limits", "--set", f"max_total_loss_usd={v}")
    assert code == 2 and code_l == 2 and out["error"] == out_l["error"]
    assert "dashboard" in out["error"]
    assert limits()["max_total_loss_usd"] is None                       # nothing written
    answered = state.read_json("profile.json", {}).get("answered", [])
    assert "max_total_loss_usd" not in answered                         # nor marked answered
    assert limit_events() == []


def test_a_refused_answer_beside_a_good_one_keeps_the_good_one(capsys):
    """Each --set is its own answer, as before: a refused money answer does not undo a
    question answered earlier in the same command, and writes nothing itself."""
    code, out = run(capsys, "profile", "--set", "experience=some", "--set", "max_total_loss_usd=5000")
    assert code == 2 and "loosens" in out["error"]
    assert limits()["max_total_loss_usd"] == 1000.0
    assert "experience" not in state.onboarding()["missing"]


def test_the_dashboard_can_still_set_a_first_floor(api, strat_home):
    (strat_home / "config.yaml").write_text("limits:\n  max_total_loss_usd: null\n")
    status, body = api("/api/profile", {"answers": {"max_total_loss_usd": 50}})
    assert status == 200, body
    assert limits()["max_total_loss_usd"] == 50.0 and "max_total_loss_usd" not in body["missing"]


@pytest.mark.no_per_trade_choice
def test_a_refused_answer_is_not_marked_answered(capsys):
    state.set_profile(goal_kind="trade")
    run(capsys, "profile", "--set", "max_total_loss_usd=5000")   # a first floor from the CLI: refused
    run(capsys, "profile", "--set", "risk_per_trade_usd=500")    # a loosen from the CLI: refused
    answered = state.read_json("profile.json", {}).get("answered", [])
    assert "max_total_loss_usd" not in answered and "risk_per_trade_usd" not in answered
    assert state.per_trade_chosen() is False   # a refused per-trade answer is not a choice


def test_state_answer_is_strict_by_default():
    with pytest.raises(ValueError, match="loosens"):
        state.answer("max_total_loss_usd", 5000)
    assert limits()["max_total_loss_usd"] == 1000.0


def test_the_dashboard_keeps_its_own_path(api):
    status, body = api("/api/profile", {"answers": {"max_total_loss_usd": 5000, "risk_per_trade_usd": 300}})
    assert status == 200, body
    assert limits()["max_total_loss_usd"] == 5000.0 and limits()["max_risk_per_trade_usd"] == 300.0


def test_the_dashboard_also_refuses_a_value_that_is_not_finite(api):
    status, _ = api("/api/profile", {"answers": {"max_total_loss_usd": "nan"}})
    assert status == 400 and limits()["max_total_loss_usd"] == 1000.0


def test_init_force_keeps_the_limits(capsys, strat_home):
    state.set_limit("max_risk_per_trade_usd", 1.0)
    state.set_limit("max_total_loss_usd", 6.0)
    code, _ = run(capsys, "init", "--force")
    assert code == 0
    assert limits()["max_risk_per_trade_usd"] == 1.0 and limits()["max_total_loss_usd"] == 6.0


def test_init_force_refuses_a_config_it_cannot_read(capsys, strat_home):
    (strat_home / "config.yaml").write_text("limits: [unclosed\n")
    code, out = run(capsys, "init", "--force")
    assert code == 2 and "limits" in out["error"]
    assert (strat_home / "config.yaml").read_text() == "limits: [unclosed\n"


def test_init_without_a_config_still_writes_the_defaults(capsys, strat_home):
    (strat_home / "config.yaml").unlink()
    code, _ = run(capsys, "init")
    assert code == 0 and limits()["max_total_loss_usd"] is None
