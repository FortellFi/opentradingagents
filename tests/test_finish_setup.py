import time
"""The "Finish setup" step: the limit recommendation, the account hook and the endpoints.

No network: the Fortell account is read from a mocked account block and the generic path
uses the in-memory fake exchange. Nothing here places an order.
"""
import pytest

from dashboard import dashboard, risk, state, trader
from dashboard.adapters import fake, fortell


# --------------------------------------------------------------- recommendation maths
def test_recommend_from_loss_room_matches_the_worked_example():
    """The $100 evaluation with $6 of room left, straight from the brief."""
    out = risk.recommend_limits({"equity_usd": 94.0, "capital_usd": 100.0,
                                 "loss_room_usd": 6.0, "max_notional_usd": 100.0})
    L = out["limits"]
    assert out["basis"] == "loss_room"
    assert L["max_total_loss_usd"] == pytest.approx(5.5)   # just under the $6 room
    assert L["max_total_loss_usd"] < 6.0
    assert L["max_risk_per_trade_usd"] == pytest.approx(0.3)   # ~1/20 of the room
    assert L["max_daily_loss_usd"] == pytest.approx(2.0)       # ~1/3 of the room
    assert L["max_open_positions"] == 2
    assert L["max_notional_usd"] == 100.0                      # the venue's per-position limit
    assert L["max_orders_per_hour"] >= 4
    assert set(out["how"]) == set(L)                           # a sentence for every limit


def test_recommend_floor_is_always_strictly_below_the_room():
    for room in (6, 50, 300, 2000, 25000):
        L = risk.recommend_limits({"loss_room_usd": room, "equity_usd": room * 10})["limits"]
        assert L["max_total_loss_usd"] < room, room


def test_recommend_from_balance_when_there_is_no_loss_room():
    out = risk.recommend_limits({"equity_usd": 10000.0, "loss_room_usd": None})
    L = out["limits"]
    assert out["basis"] == "balance"
    assert L["max_total_loss_usd"] == pytest.approx(1000.0)      # 10% floor
    assert L["max_risk_per_trade_usd"] == pytest.approx(50.0)    # 0.5% a trade
    assert L["max_daily_loss_usd"] == pytest.approx(300.0)       # 3% a day
    assert L["max_notional_usd"] == pytest.approx(5000.0)        # half, no venue cap
    assert L["max_open_positions"] == 3


def test_recommend_has_nothing_to_size_from():
    assert risk.recommend_limits({"equity_usd": None, "loss_room_usd": None})["basis"] == "none"
    assert risk.recommend_limits(None) == {"basis": "none", "limits": {}, "how": {}}


# --------------------------------------------------------------- the adapter hook
def test_generic_account_summary_reads_only_the_balance():
    fake.reset(balance=500.0)
    a = fake.FakeAdapter({"kind": "fake"}, {})
    s = a.account_summary("BTCUSDT")
    assert s["equity_usd"] == 500.0
    assert s["loss_room_usd"] is None          # a plain balance has no venue drawdown line
    assert s["max_notional_usd"] is None
    assert a.accounts() == [s]                 # one account by default


def test_fortell_account_summary_reads_the_account_block(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_account", lambda: {
        "capitalUsd": 100.0, "equityUsd": 94.0, "lossRoomUsd": 6.0,
        "autoCloseAtMarginPct": 50.0,
        "limits": {"maxMarginPerPositionUsd": 100.0, "maxOpenMarginUsd": 200.0}})
    monkeypatch.setattr(a, "_call", lambda m, path, params=None, body=None: {
        "challenge": {"endsAt": time.time() + 21 * 86400 + 60},
        "criteria": {"profit": {"haveUsd": -6.0, "targetUsd": 10}},
        "levels": {"toTargetUsd": 16.0}, "maxLoss": {"mode": "trailing"},
        "rules": {"pass": ["Profit target $10", "No single day above 50% of your profit", "14-day window"]},
    } if path == "/progress" else {})
    s = a.account_summary()
    assert s["capital_usd"] == 100.0 and s["equity_usd"] == 94.0
    assert s["loss_room_usd"] == 6.0
    assert s["max_notional_usd"] == 100.0      # the per-position ceiling the venue imposes
    assert s["days_left"] == 21                # from challenge.endsAt in /progress
    assert s["profit_target_usd"] == 10 and s["to_target_usd"] == 16.0
    assert s["drawdown_mode"] == "trailing" and len(s["pass_rules"]) == 3
    # fed to the recommender it reproduces the worked example
    L = risk.recommend_limits(s)["limits"]
    assert L["max_total_loss_usd"] == pytest.approx(5.5) and L["max_notional_usd"] == 100.0


def test_fortell_account_summary_survives_without_progress(monkeypatch):
    """The goal is a nice-to-have: a failing /progress must not lose the account card."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_account", lambda: {"capitalUsd": 100.0, "equityUsd": 99.0, "lossRoomUsd": 5.0})

    def boom(*a, **k):
        raise fortell.AdapterError("Fortell said no (404)")

    monkeypatch.setattr(a, "_call", boom)
    s = a.account_summary()
    assert s["equity_usd"] == 99.0 and s["loss_room_usd"] == 5.0
    assert s["days_left"] is None and s["profit_target_usd"] is None and s["pass_rules"] is None


# --------------------------------------------------------------- strategy suggestions
def test_only_passing_runs_on_that_venue_are_suggested():
    good = {"sharpe": 2.0, "profit_factor": 1.5, "trades": 120, "max_drawdown_pct": 5.0}
    bad = {"sharpe": 0.1, "profit_factor": 1.0, "trades": 3, "max_drawdown_pct": 40.0}
    state.record_run("win", data_source="fortell", symbols=["BTCUSDT"], metrics=good)
    state.record_run("flop", data_source="fortell", symbols=["ETHUSDT"], metrics=bad)
    state.record_run("other-venue", data_source="binance", symbols=["BTCUSDT"], metrics=good)
    rules = state.load_config()["rules"]
    hits = dashboard.strategies_on_source("fortell", rules)
    assert [h["strategy"] for h in hits] == ["win"]
    assert hits[0]["symbol"] == "BTCUSDT"


# --------------------------------------------------------------- finish_setup + endpoints
def test_finish_setup_builds_an_account_with_its_recommendation(monkeypatch):
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    fake.reset(balance=2000.0)
    cfg = state.load_config()
    T = trader.Trader(cfg)
    monkeypatch.setattr(T, "adapter", lambda name: fake.FakeAdapter({"kind": "fake"}, {}))
    out = dashboard.finish_setup(T, "demo", cfg)
    assert out["connection"] == "demo" and out["real_money"] is False
    assert out["account"]["equity_usd"] == 2000.0
    assert out["account"]["recommended"]["basis"] == "balance"
    assert set(out["strategies"]) == {"passed", "active"}


def test_finish_setup_unknown_connection_is_an_error():
    cfg = state.load_config()
    with pytest.raises(trader.TradeError):
        dashboard.finish_setup(trader.Trader(cfg), "nope", cfg)


def test_setup_endpoint_degrades_when_the_account_cannot_be_read(api):
    # a Fortell connection with no key in the keychain: the card is empty, not an error page
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fortell", "testnet": True}})
    code, j = api("/api/connections/setup?name=demo")
    assert code == 200
    assert j["connection"] == "demo"
    assert j["source"] == "fortell"
    assert j["accounts"] == [] and j["account_error"]
    assert "strategies" in j


def test_limits_endpoint_writes_through_the_cli_path(api):
    code, j = api("/api/connections/limits", {"limits": {
        "max_total_loss_usd": 5.5, "max_risk_per_trade_usd": 0.3, "max_open_positions": 2}})
    assert code == 200
    assert j["limits"]["max_total_loss_usd"] == 5.5
    assert j["chosen_by_you"] is True
    # written to the real config, the same place `opentradingagents limits --set` writes
    assert state.load_config()["limits"]["max_open_positions"] == 2


def test_limits_endpoint_refuses_an_unknown_limit(api):
    code, j = api("/api/connections/limits", {"limits": {"max_total_loss_usd": 5, "bogus": 1}})
    assert code == 400 and "bogus" in j["error"]
    # nothing partial was written
    assert state.load_config()["limits"]["max_total_loss_usd"] != 5


def test_limits_saved_on_screen_are_enforced_at_once_not_after_a_restart():
    """The engine checks orders against the config it loaded at start; the setup step must
    hand it the new limits, or the screen says $0.30 a trade while orders still size at $100."""
    cfg = state.load_config()
    tr = trader.Trader(cfg)

    class Engine:  # the two things apply_limits touches on the running Live
        pass
    eng = Engine()
    eng.cfg, eng.trader = cfg, tr
    dashboard.apply_limits({"max_risk_per_trade_usd": 0.3, "max_daily_loss_usd": 2}, eng)
    assert tr.cfg["limits"]["max_risk_per_trade_usd"] == 0.3
    assert eng.cfg["limits"]["max_daily_loss_usd"] == 2
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 0.3


def test_an_evaluation_saved_with_testnet_off_is_still_an_evaluation(monkeypatch):
    """Fortell connections are saved with testnet off. The account (it has a loss room)
    says what is at stake, not the flag: a paid evaluation must not read as real money."""
    state.write_json(trader.CONNECTIONS, {"fortell-eval": {"kind": "fortell", "exchange": None, "testnet": False}})
    cfg = state.load_config()
    T = trader.Trader(cfg)

    class Eval(fake.FakeAdapter):
        def account_summary(self, symbol=None):
            return {"label": "challenge evaluation", "equity_usd": 100.0, "capital_usd": 100.0,
                    "loss_room_usd": 6.0, "max_notional_usd": 100.0, "active": True}
    monkeypatch.setattr(T, "adapter", lambda name: Eval({"kind": "fake"}, {}))
    assert dashboard.finish_setup(T, "fortell-eval", cfg)["stakes"] == "evaluation"


def test_history_is_read_once_and_gives_the_same_list(monkeypatch):
    """strategies_on_source used to parse the whole runs history once per strategy (minutes for
    233 of them). It now reads it once and groups by strategy. A mixed history exercises several
    strategies, more than one market each, this venue and another, and a later fail that must not
    hide an earlier pass; the list is unchanged and ``read_runs`` is called exactly once."""
    good = {"sharpe": 2.0, "profit_factor": 1.5, "trades": 120, "max_drawdown_pct": 5.0}
    bad = {"sharpe": 0.1, "profit_factor": 1.0, "trades": 3, "max_drawdown_pct": 40.0}
    # alpha passes on ETH here, later fails on BTC here, and has a pass on another venue (ignored)
    state.record_run("alpha", data_source="fortell", symbols=["ETHUSDT"], metrics=good)
    state.record_run("alpha", data_source="binance", symbols=["ETHUSDT"], metrics=good)
    state.record_run("alpha", data_source="fortell", symbols=["BTCUSDT"], metrics=bad)
    # beta: a later run on the same market wins (latest per market), turning a fail into a pass
    state.record_run("beta", data_source="fortell", symbols=["SOLUSDT"], metrics=bad)
    state.record_run("beta", data_source="fortell", symbols=["SOLUSDT"], metrics=good)
    # gamma only ran on another venue, so it is never a candidate here
    state.record_run("gamma", data_source="binance", symbols=["BTCUSDT"], metrics=good)
    rules = state.load_config()["rules"]

    calls = {"n": 0}
    real = state.read_runs

    def counted(strategy=None):
        calls["n"] += 1
        return real(strategy)

    monkeypatch.setattr(state, "read_runs", counted)
    hits = dashboard.strategies_on_source("fortell", rules)
    assert [(h["strategy"], h["symbol"]) for h in hits] == [("alpha", "ETHUSDT"), ("beta", "SOLUSDT")]
    assert calls["n"] == 1, "the whole history is parsed once, not once per strategy"


def test_reevaluate_also_reads_the_history_once(monkeypatch):
    good = {"sharpe": 2.0, "profit_factor": 1.5, "trades": 120, "max_drawdown_pct": 5.0}
    state.record_run("alpha", data_source="fortell", symbols=["ETHUSDT"], metrics=good)
    state.record_run("beta", data_source="fortell", symbols=["SOLUSDT"], metrics=good)
    rules = state.load_config()["rules"]
    calls = {"n": 0}
    real = state.read_runs

    def counted(strategy=None):
        calls["n"] += 1
        return real(strategy)

    monkeypatch.setattr(state, "read_runs", counted)
    out = dashboard.reevaluate(rules)
    assert [r["strategy"] for r in out] == ["alpha", "beta"]
    assert calls["n"] == 1


def test_a_pass_on_one_market_survives_a_later_fail_on_another():
    good = {"sharpe": 2.0, "profit_factor": 1.5, "trades": 120, "max_drawdown_pct": 5.0}
    bad = {"sharpe": 0.1, "profit_factor": 1.0, "trades": 3, "max_drawdown_pct": 40.0}
    state.record_run("seasonal", data_source="fortell", symbols=["ETHUSDT"], metrics=good)
    state.record_run("seasonal", data_source="fortell", symbols=["BTCUSDT"], metrics=bad)
    state.record_run("seasonal", data_source="fortell", symbols=["SOLUSDT"], metrics=good)
    hits = dashboard.strategies_on_source("fortell", state.load_config()["rules"])
    assert [(h["strategy"], h["symbol"]) for h in hits] == [("seasonal", "ETHUSDT"), ("seasonal", "SOLUSDT")]
