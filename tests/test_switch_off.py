"""The per-strategy switch-off rule: decided by the user in advance, it switches one live
deployment to off when its own closed trades cross a threshold. Never closes anything."""
import json
import time

import pytest

from dashboard import cli, deployments, secrets, signals, state, switchoff, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture
def events():
    return []


@pytest.fixture
def t(events):
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config(), publish=lambda e, p: events.append((e, p)))
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    tr.add_connection("other", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def _row(strategy="s1", symbol="BTCUSDT", venue="test", approval="auto", since=0):
    return {"strategy": strategy, "symbol": symbol, "mode": "live", "venue": venue, "account": None,
            "approval": approval, "since": since}


@pytest.fixture
def live(t):
    """s1 on BTCUSDT: paper plus one live deployment on 'test', trading on auto."""
    state.write_json(deployments.FILE, [
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 0},
        _row()])
    return t


def sig(action="long", stop=59_400.0, target=61_200.0, symbol="BTCUSDT", strategy="s1"):
    bar_ts = (int(time.time()) - 30) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")


def closed(pnl, strategy="s1", symbol="BTCUSDT", connection="test", at=None):
    """One closed live trade in the trade journal, as the engine writes it."""
    e = {"at": int(at if at is not None else time.time()), "event": "closed", "strategy": strategy,
         "symbol": symbol, "connection": connection, "side": "long", "pnl": pnl}
    with open(state.home() / trader.JOURNAL, "a") as f:
        f.write(json.dumps(e) + "\n")


def row():
    return next(d for d in deployments.load() if d["mode"] == "live" and d["venue"] == "test"
                and d["strategy"] == "s1" and d["symbol"] == "BTCUSDT")


def fired_events():
    return [e for e in trader.journal(1000) if e["event"] == "switched_off"]


# ------------------------------------------------------------------ each threshold

def test_drawdown_fires_once_it_is_reached(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_drawdown_usd": 50})
    for p in (20, -30):
        closed(p)
    assert live.check_switch_off() == [] and row()["approval"] == "auto"   # 30 from the peak
    closed(-20)                                                              # 50 from the peak of 20
    ev = live.check_switch_off()
    assert [e["event"] for e in ev] == ["switched_off"]
    assert row()["approval"] == "off"
    assert "drawdown $50.00 reached your limit of $50.00" in row()["switched_off"]["reason"]


def test_losing_streak_fires_and_a_win_resets_it(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 3})
    for p in (-1, -1, 2, -1, -1):
        closed(p)
    assert live.check_switch_off() == [] and row()["approval"] == "auto"
    closed(-1)
    assert len(live.check_switch_off()) == 1
    assert "3 losing trades in a row" in row()["switched_off"]["reason"]


def test_win_rate_is_judged_only_after_the_chosen_number_of_trades(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"min_win_rate_pct": 50, "min_win_rate_after": 4})
    for p in (5, -1, -1):          # 33% but only 3 trades: not judged yet
        closed(p)
    assert live.check_switch_off() == [] and row()["approval"] == "auto"
    closed(4)                      # 2 of 4 = 50%: not under the minimum
    assert live.check_switch_off() == [] and row()["approval"] == "auto"
    closed(-1)                     # 2 of 5 = 40%
    assert len(live.check_switch_off()) == 1
    assert "win rate 40% over 5 trades" in row()["switched_off"]["reason"]


# ------------------------------------------------------------------ what counts

def test_only_this_deployments_own_trades_since_the_rule_count(live):
    old = time.time() - 3600
    for _ in range(5):
        closed(-10, at=old)                                    # before the rule was set
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 2, "max_drawdown_usd": 15})
    closed(-10, strategy="s2")                                 # another strategy, same market
    closed(-10, symbol="ETHUSDT")                              # same strategy, another market
    closed(-10, connection="other")                            # same strategy, another venue
    closed(-10)                                                # its own: one loss of $10
    assert live.check_switch_off() == [] and row()["approval"] == "auto"
    st = switchoff.status_for(row())
    assert st["now"]["trades"] == 1 and st["now"]["drawdown_usd"] == 10


def test_unset_means_no_rule(live):
    before = deployments.load()
    for _ in range(20):
        closed(-1)
    assert live.check_switch_off() == []
    assert deployments.load() == before                        # not even a field added
    assert switchoff.overview() == [] and fired_events() == []
    assert live.handle_signal(sig(), AUTO, RISK)["event"] == "opened"


def test_a_config_default_applies_and_counts_from_when_it_was_set(live, capsys):
    for _ in range(3):
        closed(-1, at=time.time() - 60)
    cli.main(["limits", "--set", "switch_off_max_losing_streak=2"])
    capsys.readouterr()
    assert live.check_switch_off() == [] and row()["approval"] == "auto"
    assert row()["switch_off_seen"] == {"source": "config", "max_losing_streak": 2}
    closed(-1)
    closed(-1)
    assert len(live.check_switch_off()) == 1 and row()["switched_off"]["source"] == "config"


def test_a_deployments_own_rule_replaces_the_default(live):
    state.set_limit("switch_off_max_losing_streak", 1)
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_drawdown_usd": 100})
    closed(-5)
    assert live.check_switch_off() == [] and row()["approval"] == "auto"


# ------------------------------------------------------------------ what firing does

def test_firing_switches_to_off_journals_and_notifies(live, events):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    closed(-3)
    live.check_switch_off()
    assert row()["approval"] == "off"
    [ev] = fired_events()
    assert ev["strategy"] == "s1" and ev["connection"] == "test" and ev["rule"] == {"max_losing_streak": 1}
    assert "1 losing trades in a row" in ev["reason"]
    assert ("trade", ev) in events                              # announced like any trade event
    stopped = [e for e in state.read_journal() if e.get("event_kind") == "stopped"]
    assert stopped and stopped[-1]["source"] == "switch_off_rule"
    # off exactly as a user's off: the engine projection reads it as off
    [w] = deployments.watched()
    assert w["trades"][0]["mode"] == "off"


def test_firing_never_closes_a_position_and_exits_still_work(live):
    assert live.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    closed(-3)
    live.check_switch_off()
    assert row()["approval"] == "off"
    assert "test:BTCUSDT" in live.positions() and "BTCUSDT" in fake.BOOK["positions"]
    assert ("stop", "BTCUSDT", 59_400.0) in fake.BOOK["orders"]   # the stop stays on the exchange
    # an opposite signal dispatched before the switch: the strategy's own exit of what it
    # holds still goes through, the new entry it would flip into does not
    off = live.handle_signal(sig("short", stop=60_600.0, target=58_800.0), AUTO, RISK)
    assert off["event"] == "skipped" and "switched off by your rule" in off["reason"]
    assert live.positions() == {} and "BTCUSDT" not in fake.BOOK["positions"]
    assert [e["reason"] for e in trader.journal(50) if e["event"] == "closed" and e.get("entry")] \
        == ["reversed by a new signal"]


def test_the_strategys_exit_still_closes_what_it_holds_after_the_switch(live):
    live.handle_signal(sig(), AUTO, RISK)
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    closed(-3)
    live.check_switch_off()
    w = deployments.watched()[0]["trades"][0]
    ev = live.handle_signal(sig("flat"), {"connection": "test", "mode": w["mode"]}, RISK)
    assert ev["event"] == "closed" and live.positions() == {}


def test_a_pending_approval_is_cancelled_when_it_fires(live):
    deps = deployments.load()
    deps[1]["approval"] = "ask"
    state.write_json(deployments.FILE, deps)
    a = live.handle_signal(sig(), {"connection": "test", "mode": "ask"}, RISK)
    assert a["status"] == "pending"
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    closed(-3)
    live.check_switch_off()
    assert live.approvals() == []
    with pytest.raises(trader.TradeError):
        live.decide(a["id"], True)
    assert live.positions() == {}


def test_a_close_by_the_engine_triggers_the_check(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    live.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["prices"]["BTCUSDT"] = 59_800.0
    assert live.handle_signal(sig("flat"), AUTO, RISK)["pnl"] < 0
    assert row()["approval"] == "off" and len(fired_events()) == 1


def test_entry_is_refused_when_the_rule_was_crossed_while_nothing_checked(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 2})
    closed(-1)
    closed(-1)
    ev = live.handle_signal(sig(), AUTO, RISK)       # the entry's own door checks the rule
    assert ev["event"] == "skipped" and "switched off by your rule" in ev["reason"]
    assert live.positions() == {} and fake.BOOK["orders"] == []
    assert row()["approval"] == "off"


# ------------------------------------------------------------------ restarts, repeats, re-arm

def test_persists_across_a_restart_and_fires_once(live, events):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 3})
    closed(-1)
    closed(-1)
    again = trader.Trader(state.load_config())          # a restart: only the disk carries over
    assert again.check_switch_off() == []
    closed(-1)
    assert len(trader.Trader(state.load_config()).check_switch_off()) == 1
    for _ in range(3):
        assert trader.Trader(state.load_config()).check_switch_off() == []
    assert len(fired_events()) == 1 and row()["approval"] == "off"


def test_switching_back_on_starts_the_count_again(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 2})
    deps = deployments.load()
    deps[1]["switch_off_from"] -= 10            # the rule was set a while ago
    state.write_json(deployments.FILE, deps)
    closed(-1, at=time.time() - 5)
    closed(-1, at=time.time() - 5)
    live.check_switch_off()
    assert row()["approval"] == "off"
    deployments.go_live("s1", "BTCUSDT", "test", approval="ask")
    r = row()
    assert r["approval"] == "ask" and "switched_off" not in r and r["switch_off_last"]["reason"]
    assert live.check_switch_off() == [] and row()["approval"] == "ask"
    closed(-1)
    closed(-1)
    assert len(live.check_switch_off()) == 1


def test_a_users_own_off_is_left_alone(live):
    switchoff.set_rule("s1", "BTCUSDT", None, {"max_losing_streak": 1})
    deployments.stop_live("s1", "BTCUSDT")
    closed(-1)
    assert live.check_switch_off() == [] and "switched_off" not in row()


# ------------------------------------------------------------------ inputs

@pytest.mark.parametrize("rule, msg", [
    ({"max_drawdown_usd": -5}, "more than zero"),
    ({"max_drawdown_usd": 0}, "more than zero"),
    ({"max_drawdown_usd": "lots"}, "must be a number"),
    ({"max_losing_streak": 0}, "whole number"),
    ({"max_losing_streak": 2.5}, "whole number"),
    ({"max_losing_streak": True}, "must be a number"),
    ({"min_win_rate_pct": 150, "min_win_rate_after": 10}, "at most 100"),
    ({"min_win_rate_pct": 40}, "go together"),
    ({"min_win_rate_after": 10}, "go together"),
    ({"max_loss": 5}, "unknown threshold"),
])
def test_bad_rules_are_refused(rule, msg):
    with pytest.raises(ValueError, match=msg):
        switchoff.validate(rule)


def test_setting_needs_a_live_deployment_and_a_threshold(live):
    with pytest.raises(ValueError, match="not set up to trade real money"):
        switchoff.set_rule("s1", "ETHUSDT", None, {"max_losing_streak": 2})
    with pytest.raises(ValueError, match="at least one threshold"):
        switchoff.set_rule("s1", "BTCUSDT", None, {})
    assert "switch_off" not in row()


def test_a_half_win_rate_default_is_refused_before_anything_is_written(live, capsys):
    with pytest.raises(SystemExit):
        cli.main(["limits", "--set", "switch_off_min_win_rate_pct=40"])
    assert "go together" in json.loads(capsys.readouterr().out)["error"]
    assert state.load_config()["limits"]["switch_off_min_win_rate_pct"] is None


def test_no_defaults_ship():
    lim = state.DEFAULT_CONFIG["limits"]
    assert all(lim[k] is None for k in switchoff.CONFIG_KEYS)
    assert switchoff.defaults(state.load_config()["limits"]) == {}


# ------------------------------------------------------------------ CLI

def test_cli_sets_shows_and_clears_the_rule(live, capsys):
    cli.main(["switch-off", "s1", "--symbol", "BTCUSDT", "--set", "max_drawdown_usd=50",
              "--set", "max_losing_streak=4"])
    out = json.loads(capsys.readouterr().out)
    assert out["switch_off"]["rule"] == {"max_drawdown_usd": 50.0, "max_losing_streak": 4}
    assert out["switch_off"]["says"] == "drawdown $50.00 · 4 losses in a row"
    cli.main(["switch-off", "s1", "--symbol", "BTCUSDT", "--set", "max_losing_streak=null"])
    assert json.loads(capsys.readouterr().out)["switch_off"]["rule"] == {"max_drawdown_usd": 50.0}
    cli.main(["deployments"])
    dep = json.loads(capsys.readouterr().out)["deployments"][0]["live"][0]
    assert dep["switch_off_status"]["rule"] == {"max_drawdown_usd": 50.0}
    cli.main(["trading"])
    assert json.loads(capsys.readouterr().out)["switch_off"][0]["strategy"] == "s1"
    cli.main(["switch-off", "s1", "--symbol", "BTCUSDT", "--clear"])
    capsys.readouterr()
    cli.main(["switch-off"])
    assert json.loads(capsys.readouterr().out)["rules"] == []
    assert [e["source"] for e in trader.journal(50) if e["event"] == "switch_off_rule"] == ["claude"] * 3


def test_promote_can_set_the_rule_with_going_live(live):
    deployments.go_live("s1", "BTCUSDT", "other", approval="ask", switch_off={"max_losing_streak": 3})
    r = next(d for d in deployments.load() if d.get("venue") == "other")
    assert r["switch_off"] == {"max_losing_streak": 3} and r["switch_off_from"] >= r["since"]
    with pytest.raises(ValueError, match="whole number"):
        deployments.go_live("s1", "BTCUSDT", "other", approval="ask", switch_off={"max_losing_streak": 0})
