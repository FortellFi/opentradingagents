"""`next`: one derivation of where the user is on the path, read by the CLI, Overview and Desk.

Pure and read-only. Each step is exercised, including "nothing passed", several strategies,
held positions, and the three goal kinds at the paper/live boundary.
"""
from dashboard import next_step


def onb(goal_kind=None, onboarded=True, missing=None, goal="my goal"):
    return {"onboarded": onboarded, "missing": missing or [], "goal": goal, "goal_kind": goal_kind}


def strat(name, built=True, runs=0, stage="describe", verdict=None, markets=("BTCUSDT",)):
    return {"strategy": name, "built": built, "runs": runs, "stage": stage,
            "markets": list(markets),
            "latest_run": {"verdict": verdict} if verdict else None}


def test_setup_is_first_and_names_the_goal_when_nothing_is_chosen():
    n = next_step.compute(onb(goal_kind=None, onboarded=False, missing=["goal"], goal=""), [])
    assert n["step"] == "setup" and n["actor"] == "you"
    assert n["command"] == "opentradingagents profile"
    assert n["steps"][0] == {"id": "setup", "label": "Setup", "state": "now"}


def test_setup_counts_what_is_left_once_a_goal_is_set():
    n = next_step.compute(onb(goal_kind="trade", onboarded=False, missing=["experience", "rules"]), [])
    assert n["step"] == "setup" and "2 more answers" in n["says"]


def test_describe_when_there_is_no_strategy_yet():
    n = next_step.compute(onb(goal_kind="learn"), [])
    assert n["step"] == "describe" and n["actor"] == "agent" and n["page"] == "desk"
    assert n["command"] is None


def test_describe_wording_follows_the_goal_kind():
    assert "idea" in next_step.compute(onb(goal_kind="test"), [])["says"]
    assert "watch" in next_step.compute(onb(goal_kind="learn"), [])["says"]


def test_backtest_when_an_idea_has_code_but_no_run():
    stages = [strat("a", built=True, runs=0)]
    n = next_step.compute(onb(goal_kind="trade"), stages)
    assert n["step"] == "backtest"
    assert n["command"] == "opentradingagents backtest a --symbol BTCUSDT"


def test_backtest_says_nothing_passed_when_runs_exist_but_none_pass():
    stages = [strat("a", runs=3, stage="backtest", verdict="fail"),
              strat("b", runs=1, stage="backtest", verdict="fail")]
    n = next_step.compute(onb(goal_kind="trade"), stages)
    assert n["step"] == "backtest" and "Nothing has passed" in n["says"]


def test_paper_when_something_passed_but_is_not_on_paper():
    stages = [strat("a", runs=2, stage="backtest", verdict="fail"),
              strat("b", runs=2, stage="backtest", verdict="pass", markets=("ETHUSDT",))]
    n = next_step.compute(onb(goal_kind="trade"), stages)
    assert n["step"] == "paper"
    assert n["command"] == "opentradingagents promote b --symbol ETHUSDT"


def test_paper_rests_on_the_paper_step_with_readiness_numbers():
    stages = [strat("b", runs=2, stage="paper", verdict="pass")]
    paper = [{"strategy": "b", "symbol": "ETHUSDT", "ready": False,
              "trades": 12, "trades_need": 20, "days": 9, "days_need": 30}]
    n = next_step.compute(onb(goal_kind="trade"), stages, paper=paper)
    assert n["step"] == "paper"
    assert "b: 12 of 20 trades, 9 of 30 days" in n["says"]


def test_paper_ready_for_a_trade_goal_is_the_users_move_to_go_live():
    stages = [strat("b", runs=2, stage="paper", verdict="pass")]
    paper = [{"strategy": "b", "symbol": "ETHUSDT", "ready": True,
              "trades": 24, "trades_need": 20, "days": 31, "days_need": 30}]
    n = next_step.compute(onb(goal_kind="trade"), stages, paper=paper)
    assert n["step"] == "paper" and n["actor"] == "you"
    assert n["cta"] == {"label": "Take it live", "view": "desk"}
    assert "ready for real money" in n["says"]


def test_paper_ready_is_the_finish_line_for_a_learn_goal():
    stages = [strat("b", runs=2, stage="paper", verdict="pass")]
    paper = [{"strategy": "b", "symbol": "ETHUSDT", "ready": True,
              "trades": 24, "trades_need": 20, "days": 31, "days_need": 30}]
    n = next_step.compute(onb(goal_kind="learn"), stages, paper=paper)
    assert n["step"] == "paper" and n["actor"] == "agent" and n["cta"] is None
    assert "finish line" in n["says"]


def test_paper_with_a_failed_latest_run_does_not_fall_back_to_backtest():
    # on paper, but the latest backtest failed: the old model said "backtest, nothing passed".
    stages = [strat("b", runs=3, stage="paper", verdict="fail")]
    n = next_step.compute(onb(goal_kind="trade"), stages)
    assert n["step"] == "paper"


def test_live_with_held_positions_reads_as_managed():
    stages = [strat("b", runs=2, stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind="trade"), stages, connections={"acct": {}},
                          positions=[{"symbol": "BTCUSDT"}, {"symbol": "ETHUSDT"}])
    assert n["step"] == "live" and "2 positions open" in n["says"]
    assert n["page"] == "positions"
    assert [s["state"] for s in n["steps"]] == ["done", "done", "done", "done", "now"]


def test_live_with_held_positions_and_a_failed_latest_run_stays_live():
    stages = [strat("b", runs=5, stage="live", verdict="fail")]
    n = next_step.compute(onb(goal_kind="trade"), stages, connections={"acct": {}},
                          positions=[{"symbol": "BTCUSDT"}])
    assert n["step"] == "live" and "1 position open" in n["says"]


def test_live_with_no_position_is_quiet():
    stages = [strat("b", runs=2, stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind="trade"), stages, connections={"acct": {}}, positions=[])
    assert n["step"] == "live" and "watching for the next signal" in n["says"]
    assert n["actor"] == "agent" and n["cta"] is None


def test_live_waiting_approval_needs_the_user():
    stages = [strat("b", stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind="trade"), stages, positions=[{"symbol": "X"}],
                          attention={"approvals": 2, "floored": [], "killed": False})
    assert n["step"] == "live" and n["actor"] == "you"
    assert "2 trades waiting" in n["says"] and n["cta"]["view"] == "trading"


def test_live_an_account_past_its_floor_needs_the_user():
    stages = [strat("b", stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind="trade"), stages,
                          attention={"approvals": 1, "floored": ["my account"], "killed": False})
    assert n["actor"] == "you" and "my account is at its loss floor" in n["says"]
    assert n["cta"]["view"] == "connections"           # a floor beats a waiting approval


def test_live_kill_switch_beats_everything():
    stages = [strat("b", stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind="trade"), stages,
                          attention={"approvals": 3, "floored": ["x"], "killed": True})
    assert n["actor"] == "you" and "kill switch" in n["says"]


def test_live_without_a_goal_stays_live_and_the_goal_is_only_a_hint():
    # the regression: a user who trades live but never set a goal must not be sent to Setup.
    stages = [strat("b", runs=2, stage="live", verdict="pass")]
    n = next_step.compute(onb(goal_kind=None, onboarded=False, missing=["goal"], goal=""),
                          stages, connections={"acct": {}}, positions=[{"symbol": "X"}])
    assert n["step"] == "live"
    assert n["hint"] == "Say what you are aiming for."
    assert n["steps"][0]["state"] == "done"            # Setup reads as done, not the step


def test_a_goal_is_not_hinted_while_still_on_setup():
    n = next_step.compute(onb(goal_kind=None, onboarded=False, missing=["goal"], goal=""), [])
    assert n["step"] == "setup" and n["hint"] is None


def test_one_success_carries_the_path_even_with_other_unbuilt_ideas():
    # a live strategy alongside an idea with no code: the path is at Live, not dragged back
    stages = [strat("live-one", runs=2, stage="live", verdict="pass"),
              strat("just-an-idea", built=False, runs=0, stage="describe")]
    n = next_step.compute(onb(goal_kind="trade"), stages, connections={"x": {}}, positions=[])
    assert n["step"] == "live"


def test_journeys_pass_through_untouched():
    j = [{"connection": "acct", "steps": [{"id": "pass", "name": "Pass it", "state": "now"}]}]
    n = next_step.compute(onb(goal_kind="trade"), [strat("b", stage="live", verdict="pass")],
                          journeys=j)
    assert n["journeys"] == j


def test_no_exchange_name_appears_in_the_next_derivation():
    # OTA's own part names no single exchange; a venue's own name comes only via its data.
    import pathlib
    src = pathlib.Path(next_step.__file__).read_text().lower()
    for name in ("fortell", "binance", "bybit", "okx", "coinbase"):
        assert name not in src
