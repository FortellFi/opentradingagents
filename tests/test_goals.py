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
