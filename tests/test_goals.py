"""The one goal: an amount per account, and the loss room that comes from the account's own limits."""
import json

import pytest

from dashboard import accounts, goals, state


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path))
    monkeypatch.setattr(accounts, "aware", lambda conn: False)
    state.write_json("connections.json", {"demo-exchange": {"kind": "fake", "baseline_equity": 2000.0},
                                          "other": {"kind": "fake", "testnet": True, "baseline_equity": 900.0}})
    state.set_limits({"max_total_loss_usd": 100.0, "max_risk_per_trade_usd": 5.0, "max_open_positions": 4})
    return tmp_path


def equity(name, usd):
    accounts.observe(name, None, equity=usd, conn=state.read_json("connections.json", {})[name])


def test_goal_and_room_follow_the_balance(home):
    equity("demo-exchange", 1975.0)
    g = goals.set_target("demo-exchange", 500, "dashboard")
    assert (g["make_usd"], g["left_to_make"], g["made_usd"]) == (500.0, 525.0, -25.0)
    assert (g["lose_usd"], g["left_to_lose"], g["risk_usd"], g["max_open"]) == (100.0, 75.0, 5.0, 4)
    assert "$75 of $100" in g["says"] and "$525 still to go" in g["says"]
    saved = goals.read()["targets"]
    assert list(saved) == [g["account"]] and saved[g["account"]]["by"] == "dashboard" and saved[g["account"]]["set_at"]


def test_no_amount_means_grow_and_can_be_taken_away(home):
    goals.set_target("demo-exchange", 500, "cli")
    g = goals.set_target("demo-exchange", None, "cli")
    assert g["make_usd"] is None and g["left_to_make"] is None and "grow" in g["says"]
    assert goals.read()["targets"] == {}


def test_the_exchanges_own_limit_binds_when_it_is_nearer(home):
    g = goals.for_account("demo-exchange", live={"equity_usd": 1980.0, "loss_room_usd": 30.0})
    assert g["left_to_lose"] == 30.0 and g["lose_usd"] == 50.0 and "exchange" in g["lose_from"] and g["as_of"] is None
    wide = goals.for_account("demo-exchange", live={"equity_usd": 1980.0, "loss_room_usd": 900.0})
    assert wide["left_to_lose"] == 80.0 and wide["lose_from"] == "your loss limit"
    equity("demo-exchange", 1980.0)           # without a read of the dashboard: the balance that was kept, and the own limit
    kept = goals.for_account("demo-exchange")
    assert kept["left_to_lose"] == 80.0 and kept["as_of"] and kept["lose_from"] == "your loss limit"


def test_a_tighter_limit_of_the_connection_counts_and_a_looser_one_does_not(home):
    conns = state.read_json("connections.json", {})
    for own, want in ((40.0, 40.0), (600.0, 100.0)):
        conns["demo-exchange"]["max_total_loss_usd"] = own
        state.write_json("connections.json", conns)
        assert goals.for_account("demo-exchange")["lose_usd"] == want


def test_without_a_limit_or_a_balance_it_says_so(home):
    cfg = state.load_config()
    state.config_path().write_text(json.dumps({"limits": {**cfg["limits"], "max_total_loss_usd": None}}))
    g = goals.for_account("demo-exchange")
    assert g["lose_usd"] is None and g["left_to_lose"] is None and g["made_usd"] is None
    assert "no loss limit" in g["says"] and "not been read" in g["says"]


def test_the_account_that_trades_is_the_default(home, monkeypatch):
    assert goals.for_account()["connection"] == "demo-exchange"        # nothing trades: a real one before a test one
    monkeypatch.setattr(goals.deployments, "summary", lambda: [{"trading_on": ["other"]}, {"trading_on": ["gone"]}])
    assert goals.for_account()["connection"] == "other"
    state.write_json("connections.json", {})
    g = goals.for_account()
    assert g["connection"] is None and g["lose_usd"] == 100.0 and "No account" in g["says"]


@pytest.mark.parametrize("bad", [0, -5, "500", True, float("nan"), float("inf"), 1e12, 0.001])
def test_an_amount_that_is_none_is_refused(home, bad):
    with pytest.raises(ValueError):
        goals.set_target("demo-exchange", bad, "cli")
    assert goals.read()["targets"] == {}


def test_unknown_connection_and_unread_account(home, monkeypatch):
    with pytest.raises(ValueError, match="no connection"):
        goals.set_target("nope", 500, "cli")
    with pytest.raises(ValueError, match="no connection"):
        goals.for_account("nope")
    monkeypatch.setattr(accounts, "key_for", lambda c: None)
    with pytest.raises(ValueError, match="not been read"):
        goals.set_target("demo-exchange", 500, "cli")


def test_a_new_idea_is_judged_on_the_account_as_it_was_on_its_first_day(home):
    """An account near its limit must not turn every idea away: each needs months on paper first."""
    now = {"make_usd": 100.0, "lose_usd": 50.0, "made_usd": -42.0, "left_to_make": 142.0, "left_to_lose": 8.0, "risk_usd": 7.0}
    got = goals.from_the_start(now)
    assert (got["left_to_lose"], got["left_to_make"], got["made_usd"], got["left_now"]) == (50.0, 100.0, 0.0, 8.0)
    assert now["left_to_lose"] == 8.0 and got["risk_usd"] == 7.0           # what the pages show stays as it is
    assert goals.from_the_start(got) is got                                 # twice changes nothing
    for unknown in ({**now, "lose_usd": None}, {**now, "left_to_lose": None}):
        assert goals.from_the_start(unknown) is unknown


def test_a_broken_file_is_said_and_never_overwritten(home):
    (home / goals.FILE).write_text('{"targets": {"a1"')
    assert "cannot be read" in goals.read()["error"]
    g = goals.for_account("demo-exchange")
    assert g["make_usd"] is None and "cannot be read" in g["error"]
    with pytest.raises(ValueError, match="cannot be read"):
        goals.set_target("demo-exchange", 500, "cli")
    assert (home / goals.FILE).read_text() == '{"targets": {"a1"'


# ------------------------------------------------------------------ the amount asked before there is an account

@pytest.fixture
def alone(home):
    """Nobody connected anything yet."""
    state.write_json("connections.json", {})
    return home


def connect(name, at):
    conns = state.read_json("connections.json", {})
    state.write_json("connections.json", {**conns, name: {"kind": "fake", "baseline_equity": 100.0, "added_at": at}})


def test_the_amount_waits_in_the_profile_and_is_the_goal_meanwhile(alone):
    from dashboard import auto_ideas, idea_brief
    out = state.answer("goal_make_usd", 500)
    assert out["answers"]["goal_make_usd"] == 500.0 and "goal_make_usd" not in [q["key"] for q in out["questions"]]
    g = goals.for_account()
    assert (g["connection"], g["make_usd"], g["left_to_make"], g["lose_usd"], g["left_to_lose"]) == (None, 500.0, 500.0, 100.0, 100.0)
    assert g["says"] == "No account is connected yet. The goal is to make $500 and to stop after losing $100."
    for got in (auto_ideas._goal(None), idea_brief.build()["goal"]):
        assert (got["left_to_make"], got["left_to_lose"]) == (500.0, 100.0)
    assert auto_ideas._in_trades(g) == {"trades_it_can_lose_in_a_row": 20.0, "goal_in_wins_of_one_risk": 100.0, "trades_open_at_once": 4}
    assert state.answer("goal_make_usd", None)["answers"]["goal_make_usd"] is None and goals.for_account()["make_usd"] is None
    assert "No account" in goals.for_account()["says"] and goals.read()["targets"] == {}


@pytest.mark.parametrize("bad", [0, -5, "ten", True, float("nan"), 1e12, 0.001, [5]])
def test_a_waiting_amount_is_checked_like_any_other(alone, bad):
    with pytest.raises(ValueError, match="how much to make"):
        state.answer("goal_make_usd", bad)
    assert "goal_make_usd" not in state.profile()


def test_an_amount_given_first_does_not_make_a_new_user_a_returning_one(alone):
    (alone / "profile.json").unlink(missing_ok=True)
    state.answer("goal_make_usd", 500)
    assert state.onboarding()["returning"] is False
    assert state.answer("goal", {"kind": "trade", "text": ""})["returning"] is False


def test_the_first_account_takes_it_over_once(alone):
    state.answer("goal_make_usd", 500)
    connect("first", 10)
    goals.take_over("first", "x")
    assert goals.for_account("first")["make_usd"] == 500.0 and state.onboarding()["answers"]["goal_make_usd"] is None
    connect("second", 20)
    goals.take_over("second", "x")
    assert goals.for_account("second")["make_usd"] is None and goals.for_account("first")["make_usd"] == 500.0


def test_an_account_with_its_own_target_keeps_it(alone):
    connect("first", 10)
    goals.set_target("first", 40, "x")
    key = goals.for_account("first")["account"]
    state.write_json("connections.json", {})
    state.answer("goal_make_usd", 500)
    connect("first", 10)
    assert accounts.key_for("first") == key
    goals.take_over("first", "x")
    assert goals.for_account("first")["make_usd"] == 40.0 and state.onboarding()["answers"]["goal_make_usd"] is None


def test_it_waits_until_the_account_is_known_and_never_goes_to_the_second(alone, monkeypatch):
    state.answer("goal_make_usd", 500)
    connect("first", 10), connect("second", 20)
    real = accounts.key_for
    monkeypatch.setattr(accounts, "key_for", lambda c: None if c == "first" else real(c))
    goals.take_over("first", "x"), goals.take_over("second", "x")
    assert goals.read()["targets"] == {} and goals.for_account("first")["make_usd"] == 500.0 and goals.for_account("second")["make_usd"] is None
    monkeypatch.setattr(accounts, "key_for", real)
    goals.take_over("first", "x")
    assert goals.for_account("first")["make_usd"] == 500.0 and "goal_make_usd" not in state.profile()


def test_somebody_with_an_account_and_no_amount_stays_without_one(home):
    before = (home / "profile.json").read_text() if (home / "profile.json").exists() else None
    for name in ("demo-exchange", "other"):
        goals.take_over(name, "x")
        assert goals.for_account(name)["make_usd"] is None
    assert not (home / goals.FILE).exists() and state.onboarding()["answers"]["goal_make_usd"] is None
    with pytest.raises(ValueError, match="on that account"):
        state.answer("goal_make_usd", 500)
    assert ((home / "profile.json").read_text() if (home / "profile.json").exists() else None) == before


def test_connecting_and_a_later_read_hand_it_over(alone, monkeypatch):
    from dashboard import trader
    state.answer("goal_make_usd", 500)
    t = trader.Trader(state.load_config())
    with monkeypatch.context() as m:        # nothing known of the account at that moment
        m.setattr(accounts, "key_for", lambda c: None)
        t.add_connection("first", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    assert state.profile()["goal_make_usd"] == 500.0
    t.observe_account("first", t.adapter("first"), 1000.0)
    assert goals.for_account("first")["make_usd"] == 500.0 and "goal_make_usd" not in state.profile()
    t.add_connection("second", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    assert goals.for_account("second")["make_usd"] is None


def test_the_route_and_the_command_line_set_it(alone, api, capsys):
    from dashboard import cli
    code, got = api("/api/profile", {"answers": {"goal_make_usd": 250}})
    assert code == 200 and got["answers"]["goal_make_usd"] == 250 and api("/api/profile")[1]["answers"]["goal_make_usd"] == 250
    assert api("/api/state")[1]["next"]["goal_make_usd"] == 250 and api("/api/state")[1]["next"]["floor_usd"] == 100.0
    cli.main(["profile", "--set", "goal_make_usd=500"])
    assert json.loads(capsys.readouterr().out)["answers"]["goal_make_usd"] == 500
    cli.main(["goal", "--make", "600"])
    assert json.loads(capsys.readouterr().out)["goal"]["make_usd"] == 600 and state.profile()["goal_make_usd"] == 600
    cli.main(["profile", "--set", "goal_make_usd="])
    assert json.loads(capsys.readouterr().out)["answers"]["goal_make_usd"] is None
