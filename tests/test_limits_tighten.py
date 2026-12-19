"""The CLI may only make a hard limit stricter.

``opentradingagents limits --set`` is the path an agent driving the CLI uses. It accepts a
change only when every value is equal or stricter; loosening a limit, or setting the floor
for the first time, is refused and pointed at the dashboard, where the user is. The dashboard
endpoint is unchanged and can still loosen. See ``state.LIMIT_DIRECTION``.
"""
import json

import pytest

from dashboard import cli, dashboard, state


def _run(*argv):
    """Run the CLI and return (exit_code, parsed_json_output). exit_code is 0 on success."""
    import io
    import contextlib
    buf = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buf):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code or 0
    return code, json.loads(buf.getvalue())


def _shipped_defaults():
    """Put config in exactly the state it ships in (floor unset), so limits_are_default holds."""
    state.init_config(force=True)


# ----------------------------------------------------------------- the direction helper
def test_direction_table_covers_every_shipped_limit():
    # a forgotten key would silently accept any value; the table must name them all
    assert set(state.LIMIT_DIRECTION) == set(state.DEFAULT_CONFIG["limits"])


def test_helper_passes_equal_and_stricter_money_and_count():
    cur = {"max_risk_per_trade_usd": 100.0, "max_open_positions": 3}
    assert state.limits_loosening_reason({"max_risk_per_trade_usd": 100.0}, cur) is None  # equal
    assert state.limits_loosening_reason({"max_risk_per_trade_usd": 10.0}, cur) is None   # lower
    assert state.limits_loosening_reason({"max_open_positions": 1}, cur) is None          # fewer


def test_helper_names_the_loosening_change():
    cur = {"max_daily_loss_usd": 6.0}
    msg = state.limits_loosening_reason({"max_daily_loss_usd": 10.0}, cur)
    assert msg == ("raising max_daily_loss_usd from 6 to 10 loosens a limit; "
                   "change it in the dashboard (Connections, Limits)")


def test_helper_symbols_subset_is_stricter_superset_is_looser():
    # empty = any symbol (loosest): narrowing to a named list is always stricter
    assert state.limits_loosening_reason({"allowed_symbols": ["BTC/USDT"]},
                                         {"allowed_symbols": []}) is None
    # subset of a named list is stricter
    assert state.limits_loosening_reason({"allowed_symbols": ["BTC/USDT"]},
                                         {"allowed_symbols": ["BTC/USDT", "ETH/USDT"]}) is None
    # adding a symbol loosens
    assert "loosens a limit" in state.limits_loosening_reason(
        {"allowed_symbols": ["BTC/USDT", "SOL/USDT"]}, {"allowed_symbols": ["BTC/USDT"]})
    # clearing back to "any symbol" loosens
    assert "loosens a limit" in state.limits_loosening_reason(
        {"allowed_symbols": []}, {"allowed_symbols": ["BTC/USDT"]})


# ----------------------------------------------------------------- the CLI
def test_cli_tightening_succeeds():
    # default is 100.0; 10 is stricter
    code, out = _run("limits", "--set", "max_risk_per_trade_usd=10")
    assert code == 0
    assert out["limits"]["max_risk_per_trade_usd"] == 10
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 10


def test_cli_loosening_is_refused_and_nothing_is_written():
    before = state.load_config()["limits"]["max_risk_per_trade_usd"]  # 100.0
    code, out = _run("limits", "--set", "max_risk_per_trade_usd=200")
    assert code == 2
    assert "loosens a limit" in out["error"]
    assert "dashboard" in out["error"]
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == before


def test_cli_mixed_set_is_refused_whole():
    # one tightening (risk 100 -> 10) and one loosening (daily 300 -> 500): refuse both
    code, out = _run("limits",
                     "--set", "max_risk_per_trade_usd=10",
                     "--set", "max_daily_loss_usd=500")
    assert code == 2 and "loosens a limit" in out["error"]
    lim = state.load_config()["limits"]
    assert lim["max_risk_per_trade_usd"] == 100.0  # the valid change was NOT applied either
    assert lim["max_daily_loss_usd"] == 300.0


def test_cli_setting_the_unset_floor_is_refused():
    state.set_limit("max_total_loss_usd", None)  # unset, as it ships
    code, out = _run("limits", "--set", "max_total_loss_usd=50")
    assert code == 2
    assert "dashboard" in out["error"] and "floor" in out["error"]
    assert state.load_config()["limits"]["max_total_loss_usd"] is None


def test_cli_lowering_the_floor_works():
    # conftest sets the floor to 1000.0; lowering it is stricter
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0
    code, out = _run("limits", "--set", "max_total_loss_usd=500")
    assert code == 0
    assert state.load_config()["limits"]["max_total_loss_usd"] == 500


def test_cli_raising_the_floor_is_refused():
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0
    code, out = _run("limits", "--set", "max_total_loss_usd=2000")
    assert code == 2 and "loosens a limit" in out["error"]
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0


def test_defaults_case_first_choice_is_a_tightening_and_sticks():
    """While the limits are still the shipped defaults, the first choice in chat may go
    through the CLI. The shipped caps are large, so a first choice is a tightening and is
    accepted; it then counts as chosen."""
    _shipped_defaults()
    assert state.limits_are_default() is True
    code, out = _run("limits", "--set", "max_risk_per_trade_usd=10", "--set", "max_open_positions=1")
    assert code == 0
    assert out["chosen_by_you"] is True
    assert state.limits_are_default() is False


def test_defaults_case_a_loosening_first_choice_is_still_refused():
    _shipped_defaults()
    code, out = _run("limits", "--set", "max_notional_usd=9000")  # default 5000
    assert code == 2 and "loosens a limit" in out["error"]
    assert state.load_config()["limits"]["max_notional_usd"] == 5000.0


# ----------------------------------------------------------------- non-finite and negative
def test_cli_nan_is_refused_and_nothing_is_written():
    # json.loads("NaN") is nan; nan > now is False, so a bare > check would let it through
    before = state.load_config()["limits"]["max_risk_per_trade_usd"]
    code, out = _run("limits", "--set", "max_risk_per_trade_usd=NaN")
    assert code == 2 and "finite" in out["error"]
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == before


def test_cli_infinity_is_refused():
    before = state.load_config()["limits"]["max_daily_loss_usd"]
    code, out = _run("limits", "--set", "max_daily_loss_usd=Infinity")
    assert code == 2 and "finite" in out["error"]
    assert state.load_config()["limits"]["max_daily_loss_usd"] == before


def test_cli_negative_floor_is_refused():
    # abs(-100) == 100 > the 1000 floor? no -- but the consumer reads abs(-100)=100, which is
    # looser than a floor of 1000 lowered honestly; a negative floor is refused outright
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0
    code, out = _run("limits", "--set", "max_total_loss_usd=-100")
    assert code == 2 and "more than zero" in out["error"]
    assert state.load_config()["limits"]["max_total_loss_usd"] == 1000.0


def test_cli_negative_daily_loss_is_refused():
    # risk.check reads abs(max_daily_loss_usd); -500 would read as 500, looser than 300
    before = state.load_config()["limits"]["max_daily_loss_usd"]  # 300.0
    code, out = _run("limits", "--set", "max_daily_loss_usd=-500")
    assert code == 2 and "zero or more" in out["error"]
    assert state.load_config()["limits"]["max_daily_loss_usd"] == before


def test_helper_compares_a_stored_negative_against_its_magnitude():
    # a daily-loss cap stored as -6 reads as 6 at the consumer; raising to 10 still loosens
    msg = state.limits_loosening_reason({"max_daily_loss_usd": 10}, {"max_daily_loss_usd": -6})
    assert msg == ("raising max_daily_loss_usd from 6 to 10 loosens a limit; "
                   "change it in the dashboard (Connections, Limits)")


def test_set_limit_rejects_non_finite_and_negative():
    # the dashboard path also goes through set_limit, so neither can store nonsense
    with pytest.raises(ValueError):
        state.set_limit("max_risk_per_trade_usd", float("nan"))
    with pytest.raises(ValueError):
        state.set_limit("max_risk_per_trade_usd", float("inf"))
    with pytest.raises(ValueError):
        state.set_limit("max_daily_loss_usd", -5)
    # 0 and None are fine: 0 is the strictest value, None is the unset floor
    state.set_limit("max_open_positions", 0)
    state.set_limit("max_total_loss_usd", None)


def test_dashboard_endpoint_can_still_loosen(api):
    """The user is at the dashboard, so its endpoint is allowed to raise a cap. This is the
    one path that can loosen; the guard is on the CLI only."""
    code, j = api("/api/connections/limits", {"limits": {"max_risk_per_trade_usd": 500}})
    assert code == 200  # 500 is well above the shipped 100 and is accepted
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 500
