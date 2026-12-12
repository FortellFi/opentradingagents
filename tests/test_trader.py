import time

import pytest

from dashboard import deployments, secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", stop=59_400.0, target=61_200.0, bar_ts=None, symbol="BTCUSDT", strategy="s1"):
    bar_ts = bar_ts or (int(time.time()) - 30) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")


def test_signal_standard_shape():
    s = sig()
    assert s["spec"] == "opentradingagents.signal/v1" and s["action"] == "enter_long"
    assert s["id"].endswith(":enter_long") and s["expires_at"] > s["created_at"]
    assert sig("flat")["stop"] is None


def test_off_mode_never_trades(t):
    assert t.handle_signal(sig(), {"connection": "test", "mode": "off"}, RISK) is None
    assert fake.BOOK["orders"] == []


def test_auto_mode_opens_with_stop_on_exchange_and_risk_sizing(t):
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["side"] == "long"
    # risk budget: min(1% of 10k, max 100) = $100 / $600 stop distance = 0.1666 BTC,
    # but the position cap max_notional_usd $5,000 / $60,000 = 0.0833 BTC wins (rounded down)
    assert ev["qty"] == 0.083
    assert ("stop", "BTCUSDT", 59_400.0) in fake.BOOK["orders"]
    assert "test:BTCUSDT" in t.positions()


def test_exit_signal_closes_and_records_pnl(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "closed" and ev["pnl"] == pytest.approx(0.083 * 600)
    assert t.positions() == {}


def test_ask_mode_waits_for_approval(t):
    a = t.handle_signal(sig(), {"connection": "test", "mode": "ask"}, RISK)
    assert a["status"] == "pending" and fake.BOOK["orders"] == []
    assert [x["id"] for x in t.approvals()] == [a["id"]]
    ev = t.decide(a["id"], True)
    assert ev["event"] == "opened"
    with pytest.raises(trader.TradeError):
        t.decide(a["id"], True)  # cannot approve twice


def test_skip_and_expiry(t):
    a = t.handle_signal(sig(), {"connection": "test", "mode": "ask"}, RISK)
    t.decide(a["id"], False)
    assert fake.BOOK["orders"] == []
    old = sig(bar_ts=(int(time.time()) - 600) * 1000)  # expired signal
    assert t.handle_signal(old, {"connection": "test", "mode": "auto"}, RISK)["event"] == "skipped"


def test_risk_limits_reject(t):
    state.set_limit("allowed_symbols", ["ETHUSDT"])
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and "allowed symbols" in ev["reasons"][0]


def test_limit_change_reaches_running_engine(t):
    """A limit lowered on disk (e.g. `opentradingagents limits --set max_risk_per_trade_usd=1`)
    must size the very next order, not only after a restart. Fails without the fix: the
    engine keeps the $100 it loaded at startup and sizes at 0.083 BTC."""
    state.set_limit("max_risk_per_trade_usd", 1.0)
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened"
    # $1 risk / $600 stop distance = 0.00166 BTC, rounded down to 0.001 -- far below the
    # 0.083 the stale $100 limit would have sized.
    assert ev["qty"] == 0.001
    # the dashboard snapshot shows the fresh limit too
    assert t.summary()["limits"]["max_risk_per_trade_usd"] == 1.0


def test_config_read_error_keeps_last_good_limits(t, monkeypatch):
    """A broken or half-written config must never crash the engine or loosen a limit: on a
    read error the last good (tighter) value is kept, never the shipped $100 default."""
    state.set_limit("max_risk_per_trade_usd", 1.0)
    t._refresh_config()
    assert t.cfg["limits"]["max_risk_per_trade_usd"] == 1.0  # last good value

    def boom():
        raise ValueError("broken config file")

    monkeypatch.setattr(state, "load_config", boom)
    t._refresh_config()  # must not raise and must not revert to the $100 default
    assert t.cfg["limits"]["max_risk_per_trade_usd"] == 1.0
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["qty"] == 0.001


def test_failed_stop_means_no_position(t):
    fake.BOOK["fail_stop"] = True
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "failed" and ev["protection"] is True
    assert t.positions() == {} and fake.BOOK["positions"] == {}


def test_other_strategy_cannot_stack_on_same_symbol(t):
    t.handle_signal(sig(strategy="a"), {"connection": "test", "mode": "auto"}, RISK)
    ev = t.handle_signal(sig(strategy="b"), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and "already has a position" in ev["reasons"][0]


def test_flip_closes_then_opens(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    ev = t.handle_signal(sig("short", stop=60_600.0, target=58_800.0, bar_ts=(int(time.time()) - 20) * 1000),
                         {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["side"] == "short"
    assert [o[0] for o in fake.BOOK["orders"]].count("close") == 1


def test_exchange_stop_hit_is_detected(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    fake.BOOK["positions"].clear()  # the exchange's stop fired
    fake.BOOK["prices"]["BTCUSDT"] = 59_300.0
    assert t.reconcile() == []
    closed = [e for e in trader.journal() if e["event"] == "closed"][0]
    assert closed["reason"] == "stop-loss hit at the exchange" and closed["pnl"] < 0


def test_kill_switch_closes_everything_and_blocks_entries(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    res = t.kill(True)
    assert len(res["closed"]) == 1 and t.positions() == {}
    ev = t.handle_signal(sig(bar_ts=(int(time.time()) - 10) * 1000), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and "kill switch" in ev["reasons"][0]


def test_connection_is_tested_before_saving_and_keys_not_in_files(t, no_keychain):
    import json
    conns = json.dumps(state.read_json(trader.CONNECTIONS, {}))
    assert "api_key" not in conns and '"s"' not in conns and no_keychain["test"]["secret"] == "s"


def test_trade_signal_rejected_when_below_min_size(t):
    state.set_limit("max_risk_per_trade_usd", 0.01)
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and "minimum size" in " ".join(ev["reasons"])


def test_leftover_stop_and_target_are_cancelled_after_exchange_stop(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert any(o[0] == "stop" for o in fake.BOOK["orders"])
    fake.BOOK["positions"].clear()  # the stop fired at the exchange
    t.reconcile()
    assert "BTCUSDT" in fake.BOOK["cleanups"]
    assert not any(o[0] in ("stop", "target") for o in fake.BOOK["orders"])


def test_close_cancels_protective_orders(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    t.handle_signal(sig("flat"), {"connection": "test", "mode": "auto"}, RISK)
    assert not any(o[0] == "stop" for o in fake.BOOK["orders"])


def test_hint_when_practice_keys_used_with_practice_off(monkeypatch):
    from dashboard import adapters

    class Bad(adapters.BaseAdapter):
        def check(self):
            raise adapters.AdapterError('binanceusdm {"code":-2008,"msg":"Invalid Api-Key ID."}')
    monkeypatch.setattr(adapters, "build", lambda c, s: Bad(c, s))
    tr = trader.Trader(state.load_config())
    with pytest.raises(trader.TradeError, match="practice with fake money"):
        tr.add_connection("x", {"kind": "ccxt", "exchange": "binanceusdm", "testnet": False}, {"api_key": "k"})


def test_trading_cannot_be_switched_on_without_a_total_loss_limit(strat_home, built):
    """The floor is a decision, not a default: nothing trades until the user makes it."""
    from dashboard import dashboard, state
    (strat_home / "config.yaml").write_text("limits: {}\n")          # no floor
    state.write_json("connections.json", {"test": {"kind": "fake", "testnet": True}})
    deployments.send_to_paper(built.name, "BTCUSDT")
    with pytest.raises(ValueError, match="willing to lose"):
        dashboard.set_trade_settings(built.name, "BTCUSDT", "test", "ask", source="test")
    dashboard.set_trade_settings(built.name, "BTCUSDT", "test", "off", source="test")   # off is fine


def test_the_floor_stops_entries_once_the_account_is_down_that_much(t):
    state.set_limit("max_total_loss_usd", 100.0)
    fake.reset(balance=9_850, prices={"BTCUSDT": 60_000.0})       # down 150 from the 10_000 baseline
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("reached your limit" in r for r in ev["reasons"])


def test_the_exchanges_own_floor_blocks_a_trade_that_risks_more(t, monkeypatch):
    state.set_limit("max_total_loss_usd", 10_000.0)              # ours is far away
    monkeypatch.setattr(type(t.adapter("test")), "loss_room", lambda self: 1.0, raising=False)
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("the exchange closes this account" in r for r in ev["reasons"])


def test_a_refused_size_names_the_venues_actual_minimum(t):
    """Not 'below the minimum size' but which minimum, and what the trade would have been."""
    fake.BOOK["markets"] = {"BTCUSDT": {"base": "BTC", "quote": "USDT", "kind": "perp",
                                        "min_notional": 5000.0}}
    fake.BOOK["min_qty"] = 1e9                       # nothing can be sized above it
    ev = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected"
    assert any("minimum of $5,000.00" in r for r in ev["reasons"]), ev["reasons"]


def test_approving_two_strategies_on_one_market_does_not_lose_a_position(t):
    """Positions are keyed connection:symbol. handle_signal refuses a second strategy on a
    market, but an approval is decided later - and without the same check the second open
    would overwrite the first one's record, leaving it live at the exchange untracked."""
    a = t.handle_signal(sig(), {"connection": "test", "mode": "ask"}, RISK)
    b = t.handle_signal(signals.make("s2", "0.1.0", "BTCUSDT", 60_000, "1m",
                                     (int(time.time()) - 30) * 1000, "long",
                                     60_000.0, 59_400.0, 61_200.0, "other strategy"),
                        {"connection": "test", "mode": "ask"}, RISK)
    assert a["status"] == "pending" and b["status"] == "pending"

    first = t.decide(a["id"], True)
    assert first["event"] == "opened"
    second = t.decide(b["id"], True)
    assert second["event"] == "rejected"
    assert any("already has a position from s1" in r for r in second["reasons"])
    assert len(t.positions()) == 1                      # the first one is still tracked
    assert t.positions()["test:BTCUSDT"]["strategy"] == "s1"


def test_off_still_closes_a_trade_it_opened(t):
    """Off means stop trading, not abandon the open trade: an exit for a position this
    engine opened is still placed, or the strategy decides to leave and cannot."""
    opened = t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert opened["event"] == "opened"
    off = {"connection": "test", "mode": "off"}
    assert t.handle_signal(sig(), off, RISK) is None                 # no new entry while off
    ev = t.handle_signal(sig("flat"), off, RISK)
    assert ev["event"] == "closed" and t.positions() == {}


def test_off_does_not_close_another_strategys_trade(t):
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    other = signals.make("s2", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                         "flat", 60_000.0, None, None, "not mine")
    assert t.handle_signal(other, {"connection": "test", "mode": "off"}, RISK) is None
    assert len(t.positions()) == 1



def test_the_venue_decides_how_much_of_free_margin_a_position_may_use(t, monkeypatch):
    """Sizing asks the adapter for the cap instead of a fixed 5% reserve: the default keeps
    the reserve, a venue whose rule is known can say exactly."""
    t.cfg["limits"].update(max_notional_usd=1_000_000, max_risk_per_trade_usd=1_000_000)
    fake.reset(balance=600, prices={"BTCUSDT": 60_000.0})
    settings, risk = {"connection": "test", "mode": "auto"}, {**RISK, "risk_per_trade_pct": 100.0}
    s = sig(stop=59_999.0)                                      # tight stop: margin is what binds
    default = t._size(s, settings, risk)
    assert 0 < default["qty"] * 60_000 <= 600 * 0.95            # generic reserve

    seen = {}

    def exact(self, symbol, free, leverage, max_slippage_pct):
        seen.update(free=free, leverage=leverage, slip=max_slippage_pct)
        return free * leverage
    monkeypatch.setattr(fake.FakeAdapter, "max_notional", exact)
    exact_size = t._size(s, settings, risk)
    assert default["qty"] < exact_size["qty"] and exact_size["qty"] * 60_000 <= 600
    assert seen == {"free": 600, "leverage": 1.0, "slip": 0.2}
@pytest.mark.parametrize("contents", ["", "# opentradingagents config. Hard limits here", "limits:\n"])
def test_an_empty_or_cut_off_config_never_loosens_a_limit(t, contents):
    """A file caught half-written parses without error but holds no limits, and loading it
    fills in the shipped $100 default. The engine must keep what it was enforcing."""
    state.set_limit("max_risk_per_trade_usd", 1.0)
    t._refresh_config()
    state.config_path().write_text(contents)
    t._refresh_config()
    assert t.cfg["limits"]["max_risk_per_trade_usd"] == 1.0


def test_limits_are_written_whole_then_swapped_in(monkeypatch):
    """set_limit never truncates config.yaml in place: a reader sees the old file or the new."""
    from pathlib import Path
    seen = []
    real = Path.write_text

    def spy(self, data, *a, **k):
        seen.append(self.name)
        return real(self, data, *a, **k)
    monkeypatch.setattr(Path, "write_text", spy)
    state.set_limit("max_risk_per_trade_usd", 2.0)
    assert state.config_path().name not in seen
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 2.0
