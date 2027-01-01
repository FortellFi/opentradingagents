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


@pytest.mark.no_per_trade_choice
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
    # The CLI may only tighten: switching a cap off loosens it, so it is refused there and
    # written nowhere. The dashboard, where the user is, can still switch it off.
    code, out = _cli(["limits", "--set", "max_open_risk_usd=null"], capsys)
    assert code == 2 and "loosens a limit" in out["error"] and "dashboard" in out["error"]
    assert state.load_config()["limits"]["max_open_risk_usd"] == 3.0
    from dashboard import dashboard as dash
    out = dash.apply_limits({"max_open_risk_usd": None}, source="dashboard")
    assert out["limits"]["max_open_risk_usd"] is None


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


# ================================================================== room left before a floor
# Always on, no setting: an entry is refused when this connection's open stops plus its own,
# each counted stop_overshoot_pct (default 20%) worse, could lose more than the room left before
# the nearer floor (yours: max_total_loss_usd minus what is lost; or the exchange's loss room).
# Every entry here risks exactly $10, so with the 20% allowance each one needs $12 of room.

def floor_room(amount):
    """Set the user's floor so exactly ``amount`` is left (nothing is lost yet)."""
    state.set_limit("max_total_loss_usd", float(amount))


def venue_room(monkeypatch, tr, amount):
    monkeypatch.setattr(type(tr.adapter("test")), "loss_room", lambda self: amount, raising=False)


def edit_position(tr, symbol, **changes):
    p = tr.positions()
    p[f"test:{symbol}"].update(changes)
    tr._save_positions(p)


def test_overshoot_ships_at_20_percent_and_both_defaults_agree():
    assert state.DEFAULT_CONFIG["limits"]["stop_overshoot_pct"] == risk.STOP_OVERSHOOT_PCT == 20.0
    assert state.load_config()["limits"]["stop_overshoot_pct"] == 20.0


def test_users_floor_binds(t):
    """$40 left: three entries need $36 with the allowance; a fourth would need $48."""
    floor_room(40)
    assert [enter(t, c)["event"] for c in COINS[:3]] == ["opened"] * 3
    ev = enter(t, COINS[3])
    assert ev["event"] == "rejected"
    assert ev["reasons"] == ["open trades could lose $30.00 at their stops and this one $10.00 more; "
                             "with a 20% allowance for stops filling late that is $48.00, "
                             "but only $40.00 is left before your floor"]
    assert "test:DDDUSDT" not in t.positions()


def test_users_floor_counts_what_is_already_lost(t):
    """$60 floor, $20 already lost: $40 left, so the same fourth entry is refused."""
    floor_room(60)
    for c in COINS[:3]:
        enter(t, c)
    fake.BOOK["balance"] = 9_980.0                      # down $20 since the connection was added
    ev = enter(t, COINS[3])
    assert ev["event"] == "rejected"
    assert any("only $40.00 is left before your floor" in r for r in ev["reasons"])


def test_venue_binds(t, monkeypatch):
    """The user's floor is far ($1,000); the exchange allows only $30 more loss."""
    venue_room(monkeypatch, t, 30.0)
    assert enter(t, COINS[0])["event"] == "opened"      # $12
    assert enter(t, COINS[1])["event"] == "opened"      # $24
    ev = enter(t, COINS[2])                             # $36 > $30
    assert ev["event"] == "rejected"
    assert ev["reasons"] == ["open trades could lose $20.00 at their stops and this one $10.00 more; "
                             "with a 20% allowance for stops filling late that is $36.00, "
                             "but only $30.00 is left before the exchange closes this account"]


def test_the_nearer_floor_binds(t, monkeypatch):
    floor_room(25)
    venue_room(monkeypatch, t, 30.0)
    enter(t, COINS[0])
    ev = enter(t, COINS[1])                             # $24 fits $25: allowed
    assert ev["event"] == "opened"
    ev = enter(t, COINS[2])
    assert any("before your floor" in r for r in ev["reasons"])


def test_overshoot_changes_the_outcome(t):
    """With $40 left, the fourth $10 entry is refused at 20% ($48) and allowed at 0% ($40)."""
    floor_room(40)
    for c in COINS[:3]:
        enter(t, c)
    assert enter(t, COINS[3])["event"] == "rejected"
    state.set_limit("stop_overshoot_pct", 0)
    assert enter(t, COINS[3])["event"] == "opened"      # exactly at the room: allowed
    ev = enter(t, COINS[4])
    assert ev["reasons"] == ["open trades could lose $40.00 at their stops and this one $10.00 more, "
                             "$50.00 in all, but only $40.00 is left before your floor"]


def test_a_larger_overshoot_refuses_sooner(t):
    floor_room(40)
    state.set_limit("stop_overshoot_pct", 50)           # each $10 counts $15
    assert [enter(t, c)["event"] for c in COINS[:3]] == ["opened", "opened", "rejected"]


def test_overshoot_also_counts_the_open_stops(t):
    """One open $10 and a new $10. With the allowance on both they need $24; on the new one only
    they would need $22. $23 left is refused, so the open stop's allowance is counted too."""
    floor_room(23)
    enter(t, COINS[0])
    ev = enter(t, COINS[1])
    assert ev["event"] == "rejected" and any("that is $24.00" in r for r in ev["reasons"])
    floor_room(24)
    assert enter(t, COINS[1])["event"] == "opened"


def test_unmeasured_open_stop_fails_closed(t):
    floor_room(1000)
    enter(t, COINS[0])
    edit_position(t, COINS[0], stop=None)               # an open position with no stop
    ev = enter(t, COINS[1])
    assert ev["event"] == "rejected"
    assert ev["reasons"] == [f"the open risk of {COINS[0]} cannot be measured (no stop), "
                             "so the room left before your floor cannot be checked"]


def test_unmeasured_stop_with_max_open_risk_set_is_said_once(t):
    state.set_limit("max_open_risk_usd", 1000)
    enter(t, COINS[0])
    edit_position(t, COINS[0], stop=None)
    reasons = enter(t, COINS[1])["reasons"]
    assert len(reasons) == 1 and "cannot be measured" in reasons[0] and "max open risk" in reasons[0]


def test_exits_pass_with_no_room_and_with_an_unmeasured_stop(t, monkeypatch):
    floor_room(24)
    enter(t, COINS[0])
    enter(t, COINS[1])
    edit_position(t, COINS[1], stop=None)
    venue_room(monkeypatch, t, 0.0)                     # nothing left at the exchange either
    assert enter(t, COINS[2])["event"] == "rejected"
    assert enter(t, COINS[0], "flat")["event"] == "closed"
    assert enter(t, COINS[1], "flat")["event"] == "closed"
    assert t.positions() == {}


def test_closing_frees_the_room(t):
    floor_room(24)
    enter(t, COINS[0])
    enter(t, COINS[1])
    assert enter(t, COINS[2])["event"] == "rejected"
    enter(t, COINS[0], "flat")
    assert enter(t, COINS[2])["event"] == "opened"


def test_gain_locked_stop_counts_as_zero(t):
    """$12 left: one open position would leave too little, unless its stop is past its entry."""
    floor_room(12)
    enter(t, COINS[0])
    assert enter(t, COINS[1])["event"] == "rejected"
    edit_position(t, COINS[0], stop=102.0)              # a long with its stop $2 above the entry
    assert enter(t, COINS[1])["event"] == "opened"
    # zero, not minus $20: a locked gain does not make room for more risk
    assert enter(t, COINS[2])["event"] == "rejected"


def test_gain_locked_short_counts_as_zero():
    held = [{"symbol": "S", "side": "short", "entry": 100.0, "stop": 99.0, "qty": 3.0}]
    assert risk.position_risk(held[0]) == 0.0
    e = risk.exposure(held)
    ctx = {"account_loss": 0.0, "account_open_risk_usd": e["open_risk_usd"],
           "account_open_risk_unmeasured": e["open_risk_unmeasured"]}
    r = risk.loss_room(ctx, {"max_total_loss_usd": 12.0}, 20.0)
    assert r["open_risk_usd"] == 0.0 and r["new_risk_allowed_usd"] == 10.0


def test_other_connections_do_not_use_this_ones_room(t):
    """Both floors are per account: positions on another account do not use up this one's room."""
    floor_room(24)
    t.add_connection("other", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    for c in COINS[:2]:
        assert t.handle_signal(sig(c), {"connection": "other", "mode": "auto"}, RISK)["event"] == "opened"
    assert enter(t, COINS[2])["event"] == "opened"      # this account has nothing open yet
    assert enter(t, COINS[3])["event"] == "opened"      # $24 fits $24
    assert enter(t, COINS[4])["event"] == "rejected"


def test_an_approval_is_rechecked_against_the_room(t):
    floor_room(12)
    a = enter(t, COINS[0], mode="ask")
    assert a["status"] == "pending"
    assert enter(t, COINS[1])["event"] == "opened"      # uses the room while the request waits
    ev = t.decide(a["id"], True)
    assert ev["event"] == "rejected" and any("before your floor" in r for r in ev["reasons"])


# ------------------------------------------------------------------ the pure room check

ROOM_ORDER = {"symbol": "XUSDT", "side": "long", "qty": 1.0, "price": 100.0, "stop": 99.0, "risk_usd": 0.84}
LIVE_CTX = {"open_positions": 5, "pnl_today": 0.0, "orders_last_hour": 0, "account_loss": 0.0,
            "venue_loss_room": 1.35, "account_open_risk_usd": 3.34, "account_open_risk_unmeasured": [],
            "open_risk_usd": 3.34, "open_risk_unmeasured": []}


def _room_cfg(**extra):
    cfg = state.load_config()
    cfg["limits"].update({"max_open_positions": 10, **extra})
    return cfg


def test_the_account_that_prompted_this_is_refused():
    """$3.34 open to the stops, the exchange allows $1.35 more and the user's floor $0.85."""
    v = risk.check(ROOM_ORDER, LIVE_CTX, _room_cfg(max_total_loss_usd=0.85))
    assert v == ["open trades could lose $3.34 at their stops and this one $0.84 more; with a 20% "
                 "allowance for stops filling late that is $5.02, but only $0.85 is left before your floor"]


@pytest.mark.parametrize("room, over, ok", [(12.0, 20, True), (11.99, 20, False), (10.0, 0, True),
                                            (9.99, 0, False), (15.0, 50, True), (14.99, 50, False)])
def test_check_room_boundary(room, over, ok):
    order = {**ROOM_ORDER, "risk_usd": 10.0}
    ctx = {**LIVE_CTX, "account_open_risk_usd": 0.0, "open_risk_usd": 0.0, "venue_loss_room": None}
    v = risk.check(order, ctx, _room_cfg(max_total_loss_usd=room, stop_overshoot_pct=over))
    assert (v == []) is ok, v


def test_no_floor_and_no_venue_room_adds_nothing():
    """No floor: only the existing 'choose one' refusal. Floor set but the loss so far unreadable,
    and no exchange room: nothing to measure against, so nothing extra."""
    ctx = {**LIVE_CTX, "venue_loss_room": None, "account_open_risk_usd": 1e6}
    assert risk.check(ROOM_ORDER, ctx, _room_cfg(max_total_loss_usd=None)) == [
        "no total loss limit is set: choose one before trading (limits.max_total_loss_usd)"]
    assert risk.check(ROOM_ORDER, {**ctx, "account_loss": None}, _room_cfg(max_total_loss_usd=1.0)) == []
    unmeasured = {**ctx, "account_loss": None, "account_open_risk_unmeasured": ["Z"]}
    assert risk.check(ROOM_ORDER, unmeasured, _room_cfg(max_total_loss_usd=1.0)) == []


def test_venue_room_alone_still_applies_with_no_floor_room():
    ctx = {**LIVE_CTX, "account_loss": None}
    v = risk.check(ROOM_ORDER, ctx, _room_cfg(max_total_loss_usd=1000.0))
    assert v == ["open trades could lose $3.34 at their stops and this one $0.84 more; with a 20% "
                 "allowance for stops filling late that is $5.02, but only $1.35 is left before the "
                 "exchange closes this account"]


def test_existing_refusals_are_not_said_twice():
    """The floor reached, or this order alone above the exchange's room: the existing reason only."""
    reached = risk.check(ROOM_ORDER, {**LIVE_CTX, "account_loss": 1.0}, _room_cfg(max_total_loss_usd=1.0))
    assert reached == ["this account is down $1.00, which reached your limit of $1.00"]
    alone = risk.check({**ROOM_ORDER, "risk_usd": 2.0}, LIVE_CTX, _room_cfg(max_total_loss_usd=1000.0))
    assert len(alone) == 1 and alone[0].startswith("the exchange closes this account after another $1.35")


def test_without_per_connection_figures_everything_open_counts():
    """A caller that gives only the global open risk is checked against it: stricter, never looser."""
    ctx = {k: v for k, v in LIVE_CTX.items() if not k.startswith("account_open")}
    ctx["account_loss"] = 0.0
    assert risk.check(ROOM_ORDER, ctx, _room_cfg(max_total_loss_usd=0.85)) != []


def test_nothing_left_reads_plainly():
    v = risk.check({**ROOM_ORDER, "risk_usd": 0.0}, {**LIVE_CTX, "venue_loss_room": 0.0},
                   _room_cfg(max_total_loss_usd=1000.0))
    assert any("nothing is left before the exchange closes this account" in r for r in v)


@pytest.mark.parametrize("bad", [-1, None, "lots", True, float("nan"), float("inf")])
def test_a_hand_edited_bad_overshoot_fails_closed(bad):
    v = risk.check(ROOM_ORDER, {**LIVE_CTX, "venue_loss_room": None, "account_open_risk_usd": 0.0},
                   _room_cfg(max_total_loss_usd=1000.0, stop_overshoot_pct=bad))
    assert len(v) == 1 and "stop_overshoot_pct must be" in v[0] and "fix it before trading" in v[0]


def test_loss_room_numbers():
    r = risk.loss_room({**LIVE_CTX}, {"max_total_loss_usd": 0.85}, 20.0)
    assert r == {"open_risk_usd": 3.34, "open_risk_unmeasured": [], "stop_overshoot_pct": 20.0,
                 "open_risk_with_allowance_usd": 4.01, "room_to_floor_usd": 0.85, "room_to_venue_usd": 1.35,
                 "room_usd": 0.85, "room_binds": "floor", "new_risk_allowed_usd": 0.0}
    r = risk.loss_room({"account_loss": 2.0, "account_open_risk_usd": 10.0}, {"max_total_loss_usd": 50.0}, 0.0)
    assert r["room_usd"] == 48.0 and r["room_binds"] == "floor" and r["new_risk_allowed_usd"] == 38.0
    r = risk.loss_room({"account_loss": None, "venue_loss_room": None}, {"max_total_loss_usd": 50.0}, 20.0)
    assert r["room_usd"] is None and r["room_binds"] is None and r["new_risk_allowed_usd"] is None


# ------------------------------------------------------------------ setting it and seeing it

@pytest.mark.parametrize("given, stored", [("35.5", 35.5), ("20", 20.0)])
def test_cli_sets_the_overshoot(given, stored, capsys):
    code, out = _cli(["limits", "--set", f"stop_overshoot_pct={given}"], capsys)
    assert code == 0 and out["limits"]["stop_overshoot_pct"] == stored


def test_cli_refuses_lowering_the_overshoot_but_the_dashboard_can(capsys):
    # A bigger allowance is stricter, so the CLI may not lower it (0 switches it off).
    before = state.config_path().read_text()
    code, out = _cli(["limits", "--set", "stop_overshoot_pct=0"], capsys)
    assert code == 2 and "loosens a limit" in out["error"]
    assert state.config_path().read_text() == before
    from dashboard import dashboard as dash
    out = dash.apply_limits({"stop_overshoot_pct": 0}, source="dashboard")
    assert out["limits"]["stop_overshoot_pct"] == 0.0


@pytest.mark.parametrize("given", ["-1", "null", "lots", "true"])
def test_cli_refuses_a_bad_overshoot_and_writes_nothing(given, capsys):
    before = state.config_path().read_text()
    code, out = _cli(["limits", "--set", f"stop_overshoot_pct={given}"], capsys)
    assert code == 2 and "stop_overshoot_pct must be" in out["error"]
    assert state.config_path().read_text() == before


def test_trading_status_shows_open_risk_and_the_room_left(t, monkeypatch, capsys):
    floor_room(40)
    venue_room(monkeypatch, t, 50.0)
    enter(t, COINS[0])
    enter(t, COINS[1], "short")
    cli.main(["trading"])
    f = json.loads(capsys.readouterr().out)["floors"]["test"]
    assert {k: f[k] for k in ("open_risk_usd", "open_risk_unmeasured", "stop_overshoot_pct",
                              "open_risk_with_allowance_usd", "room_to_floor_usd", "room_to_venue_usd",
                              "room_usd", "room_binds", "new_risk_allowed_usd")} == {
        "open_risk_usd": 20.0, "open_risk_unmeasured": [], "stop_overshoot_pct": 20.0,
        "open_risk_with_allowance_usd": 24.0, "room_to_floor_usd": 40.0, "room_to_venue_usd": 50.0,
        "room_usd": 40.0, "room_binds": "floor", "new_risk_allowed_usd": 13.33}
    assert f["max_total_loss_usd"] == 40.0 and f["account_loss"] == 0.0


def test_status_agrees_with_the_gate(t):
    """An entry risking new_risk_allowed_usd or less is allowed; more is refused."""
    floor_room(31)
    enter(t, COINS[0])
    left = t.floors()["test"]["new_risk_allowed_usd"]
    assert left == pytest.approx(31 / 1.2 - 10, abs=0.01)   # $15.83 more may be risked
    assert enter(t, COINS[1])["event"] == "opened"          # $10 <= $15.83
    assert t.floors()["test"]["new_risk_allowed_usd"] == pytest.approx(5.83, abs=0.01)
    assert enter(t, COINS[2])["event"] == "rejected"        # $10 > $5.83
