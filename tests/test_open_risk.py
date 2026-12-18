"""The two optional limits on what is open as a whole: max open risk (every open stop hit,
plus the new entry) and max positions on one side. Offline: the fake adapter only.

Every market here trades at $100 with a $1 stop and a $1,000 position cap, so each entry is
10 units and risks exactly $10. That keeps the sums in the assertions plain."""
import json
import time

import pytest

from dashboard import cli, risk, secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
COINS = ("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT")


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={c: 100.0 for c in COINS})
    state.set_limit("max_notional_usd", 1000.0)   # 10 units at $100, $10 of risk to a $1 stop
    state.set_limit("max_open_positions", 10)     # out of the way unless a test wants it
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(symbol, action="long", strategy="s1"):
    bar_ts = (int(time.time()) - 30) * 1000
    stop, target = (99.0, 102.0) if action == "long" else (101.0, 98.0)
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 100.0,
                        stop, target, "test")


def enter(tr, symbol, action="long", mode="auto"):
    return tr.handle_signal(sig(symbol, action), {"connection": "test", "mode": mode}, RISK)


def rejected(tr):
    return [e for e in trader.journal() if e["event"] == "rejected"]


# ------------------------------------------------------------------ unset = no-op

def test_both_ship_unset():
    """No shipped number: how much combined risk is fine is the user's call."""
    lim = state.DEFAULT_CONFIG["limits"]
    assert lim["max_open_risk_usd"] is None and lim["max_same_side_positions"] is None


def test_unset_changes_nothing(t):
    evs = [enter(t, c) for c in COINS]
    assert [e["event"] for e in evs] == ["opened"] * 5
    assert rejected(t) == []


def test_unset_leaves_limits_are_default_alone():
    """Two new null keys must not make untouched limits look chosen; setting one does."""
    state.config_path().unlink()                  # a fresh install: nobody chose anything
    assert state.limits_are_default() is True
    state.set_limit("max_open_risk_usd", None)
    assert state.limits_are_default() is True
    state.set_limit("max_same_side_positions", 2)
    assert state.limits_are_default() is False


# ------------------------------------------------------------------ max open risk

def test_open_risk_allowed_up_to_and_at_the_cap(t):
    state.set_limit("max_open_risk_usd", 30)
    assert [enter(t, c)["event"] for c in COINS[:3]] == ["opened"] * 3   # $10, $20, $30 = the cap
    assert t.summary()["exposure"]["open_risk_usd"] == pytest.approx(30.0)


def test_open_risk_refused_once_open_risk_is_at_the_cap(t):
    state.set_limit("max_open_risk_usd", 30)
    for c in COINS[:3]:
        enter(t, c)
    ev = enter(t, COINS[3])
    assert ev["event"] == "rejected"
    assert any("above your max open risk of $30.00" in r for r in ev["reasons"])
    assert "test:DDDUSDT" not in t.positions()


def test_open_risk_refused_when_the_entry_would_go_above(t):
    state.set_limit("max_open_risk_usd", 25)
    assert enter(t, COINS[0])["event"] == "opened"
    assert enter(t, COINS[1])["event"] == "opened"     # $20, below $25
    ev = enter(t, COINS[2])                            # $30 > $25
    assert ev["event"] == "rejected"
    assert any("open risk would be $30.00 ($20.00 open + $10.00 this trade)" in r for r in ev["reasons"])


def test_open_risk_counts_shorts_too(t):
    state.set_limit("max_open_risk_usd", 20)
    enter(t, COINS[0], "long")
    enter(t, COINS[1], "short")
    assert enter(t, COINS[2], "short")["event"] == "rejected"


def test_open_risk_counts_every_connection(t):
    """Like max open positions, the cap is global: a second account cannot double it."""
    state.set_limit("max_open_risk_usd", 10)
    t.add_connection("other", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    assert enter(t, COINS[0])["event"] == "opened"
    ev = t.handle_signal(sig(COINS[1]), {"connection": "other", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected"


# ------------------------------------------------------------------ max on one side

def test_same_side_cap_refuses_at_the_cap_and_allows_the_other_side(t):
    state.set_limit("max_same_side_positions", 2)
    assert enter(t, COINS[0])["event"] == "opened"
    assert enter(t, COINS[1])["event"] == "opened"
    ev = enter(t, COINS[2])
    assert ev["event"] == "rejected"
    assert any("2 long positions are already open (your max on one side is 2)" in r for r in ev["reasons"])
    assert enter(t, COINS[3], "short")["event"] == "opened"   # a hedge is not the same bet
    assert enter(t, COINS[4], "short")["event"] == "opened"
    assert t.summary()["exposure"]["open_sides"] == {"long": 2, "short": 2}


def test_same_side_cap_allows_below(t):
    state.set_limit("max_same_side_positions", 3)
    assert [enter(t, c)["event"] for c in COINS[:3]] == ["opened"] * 3


# ------------------------------------------------------------------ exits never blocked

def test_exits_are_never_blocked_and_free_room(t):
    state.set_limit("max_open_risk_usd", 20)
    state.set_limit("max_same_side_positions", 2)
    enter(t, COINS[0])
    enter(t, COINS[1])
    assert enter(t, COINS[2])["event"] == "rejected"
    out = enter(t, COINS[0], "flat")
    assert out["event"] == "closed"
    assert enter(t, COINS[2])["event"] == "opened"      # the room the exit freed is usable


def test_exit_in_off_mode_is_not_blocked_by_the_caps(t):
    state.set_limit("max_open_risk_usd", 10)
    state.set_limit("max_same_side_positions", 1)
    enter(t, COINS[0])
    ev = t.handle_signal(sig(COINS[0], "flat"), {"connection": "test", "mode": "off"}, RISK)
    assert ev["event"] == "closed"


def test_kill_switch_still_closes_everything(t):
    state.set_limit("max_open_risk_usd", 20)
    enter(t, COINS[0])
    enter(t, COINS[1])
    t.kill(True)
    assert t.positions() == {}


# ------------------------------------------------------------------ journaled reasons

def test_refusals_are_journaled_with_their_reasons(t):
    state.set_limit("max_open_risk_usd", 10)
    state.set_limit("max_same_side_positions", 1)
    enter(t, COINS[0])
    enter(t, COINS[1])
    rows = rejected(t)
    assert len(rows) == 1 and rows[0]["symbol"] == COINS[1] and rows[0]["connection"] == "test"
    reasons = rows[0]["reasons"]
    assert any("max open risk" in r for r in reasons)
    assert any("max on one side is 1" in r for r in reasons)


# ------------------------------------------------------------------ with the existing limits

def test_existing_limits_still_apply_with_the_new_ones_set(t):
    state.set_limit("max_open_risk_usd", 1000)
    state.set_limit("max_same_side_positions", 10)
    state.set_limit("max_open_positions", 2)
    enter(t, COINS[0])
    enter(t, COINS[1])
    ev = enter(t, COINS[2])
    assert ev["event"] == "rejected"
    assert ev["reasons"] == ["2 positions are already open (your max is 2)"]


def test_every_limit_that_fails_is_named(t):
    state.set_limit("max_open_positions", 1)
    state.set_limit("max_open_risk_usd", 10)
    state.set_limit("max_same_side_positions", 1)
    enter(t, COINS[0])
    reasons = enter(t, COINS[1])["reasons"]
    assert len(reasons) == 3
    assert "1 positions are already open (your max is 1)" in reasons


def test_an_approval_is_rechecked_against_the_caps_when_decided(t):
    """Ask mode: the request was within the cap when raised, but another entry used the room
    before the user approved. Approving re-checks, so the cap still holds."""
    state.set_limit("max_open_risk_usd", 10)
    a = enter(t, COINS[0], mode="ask")
    assert a["status"] == "pending"
    assert enter(t, COINS[1])["event"] == "opened"
    ev = t.decide(a["id"], True)
    assert ev["event"] == "rejected" and any("max open risk" in r for r in ev["reasons"])
    assert "test:AAAUSDT" not in t.positions()


def test_a_limit_change_reaches_the_running_engine(t):
    enter(t, COINS[0])
    state.set_limit("max_same_side_positions", 1)    # written after the engine loaded config
    assert enter(t, COINS[1])["event"] == "rejected"


# ------------------------------------------------------------------ the pure check

ORDER = {"symbol": "XUSDT", "side": "long", "qty": 1.0, "price": 100.0, "stop": 99.0, "risk_usd": 10.0}
CTX = {"open_positions": 0, "pnl_today": 0.0, "orders_last_hour": 0, "account_loss": 0.0}


def _lim(**extra):
    cfg = state.load_config()
    cfg["limits"].update(extra)
    return cfg


@pytest.mark.parametrize("open_risk, ok", [(0.0, True), (19.99, True), (20.0, True), (20.01, False), (30.0, False)])
def test_check_open_risk_boundary(open_risk, ok):
    v = risk.check(ORDER, {**CTX, "open_risk_usd": open_risk}, _lim(max_open_risk_usd=30))
    assert (v == []) is ok


def test_check_a_position_without_a_stop_fails_closed():
    v = risk.check(ORDER, {**CTX, "open_risk_usd": 0.0, "open_risk_unmeasured": ["ZUSDT"]},
                   _lim(max_open_risk_usd=1000))
    assert len(v) == 1 and "ZUSDT" in v[0] and "cannot be measured" in v[0]


@pytest.mark.parametrize("key, bad", [("max_open_risk_usd", "lots"), ("max_open_risk_usd", -5),
                                      ("max_same_side_positions", 0), ("max_same_side_positions", 1.5)])
def test_check_a_hand_edited_bad_value_fails_closed(key, bad):
    v = risk.check(ORDER, {**CTX, "open_sides": {"long": 0}}, _lim(**{key: bad}))
    assert len(v) == 1 and key in v[0] and "fix it before trading" in v[0]


def test_exposure_measures_risk_to_each_stop():
    held = [{"symbol": "A", "side": "long", "entry": 100.0, "stop": 98.0, "qty": 2.0},
            {"symbol": "B", "side": "short", "entry": 50.0, "stop": 51.0, "qty": 3.0},
            {"symbol": "C", "side": "long", "entry": 10.0, "stop": 11.0, "qty": 5.0}]   # stop in profit
    e = risk.exposure(held)
    assert e == {"open_risk_usd": 7.0, "open_risk_unmeasured": [], "open_sides": {"long": 2, "short": 1}}
    assert risk.exposure([{"symbol": "D", "side": "long", "entry": 1, "stop": None, "qty": 1}])[
        "open_risk_unmeasured"] == ["D"]


# ------------------------------------------------------------------ setting them

def _cli(argv, capsys):
    try:
        cli.main(argv)
        code = 0
    except SystemExit as e:
        code = e.code
    return code, json.loads(capsys.readouterr().out)


def test_cli_sets_shows_and_switches_off(capsys):
    code, out = _cli(["limits", "--set", "max_open_risk_usd=3", "--set", "max_same_side_positions=2"], capsys)
    assert code == 0
    assert out["limits"]["max_open_risk_usd"] == 3.0 and out["limits"]["max_same_side_positions"] == 2
    ev = [e for e in trader.journal() if e["event"] == "limits_set"][-1]
    assert ev["changed"] == {"max_open_risk_usd": 3.0, "max_same_side_positions": 2}
    code, out = _cli(["limits", "--set", "max_open_risk_usd=null"], capsys)
    assert code == 0 and out["limits"]["max_open_risk_usd"] is None


@pytest.mark.parametrize("pair", ["max_open_risk_usd=0", "max_open_risk_usd=-1", "max_open_risk_usd=lots",
                                  "max_same_side_positions=0", "max_same_side_positions=1.5",
                                  "max_same_side_positions=true"])
def test_cli_refuses_a_bad_value_and_writes_nothing(pair, capsys):
    before = state.config_path().read_text()
    code, out = _cli(["limits", "--set", "max_open_positions=1", "--set", pair], capsys)
    assert code == 2 and "must be" in out["error"]
    assert state.config_path().read_text() == before     # not even the valid pair before it


def test_dashboard_path_validates_too():
    from dashboard import dashboard as dash
    with pytest.raises(ValueError):
        dash.apply_limits({"max_same_side_positions": -2})
    out = dash.apply_limits({"max_same_side_positions": 2}, source="dashboard")
    assert out["limits"]["max_same_side_positions"] == 2


def test_trading_status_shows_the_limits_and_what_they_measure(t, capsys):
    state.set_limit("max_open_risk_usd", 50)
    enter(t, COINS[0])
    enter(t, COINS[1], "short")
    cli.main(["trading"])
    out = json.loads(capsys.readouterr().out)
    assert out["limits"]["max_open_risk_usd"] == 50 and out["limits"]["max_same_side_positions"] is None
    assert out["exposure"] == {"open_risk_usd": 20.0, "open_risk_unmeasured": [], "open_sides": {"long": 1, "short": 1}}
