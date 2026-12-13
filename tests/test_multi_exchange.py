"""One strategy on several exchanges: the data model, per-venue routing, the exit that must
reach a held position whatever its mode, global limits counted across connections, the CLI,
and the account-label fields saved at connect / Test. All offline (the fake adapter and
mocked reads; never a real venue)."""
import time

import pytest

from dashboard import cli, dashboard, deployments, secrets, signals, state, trader
from dashboard.adapters import fake, fortell

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


def sig(action="long", stop=59_400.0, target=61_200.0, bar_ts=None, symbol="BTCUSDT", strategy="s1"):
    bar_ts = bar_ts or (int(time.time()) - 30) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")


# ----------------------------------------------------------------- data model

def test_old_single_trade_reads_as_a_one_element_list():
    """A pre-existing entry carries one ``trade``; it must keep working, read as a one-element
    ``trades`` list, with no change to the stored file."""
    old = {"strategy": "s", "symbol": "BTCUSDT", "trade": {"connection": "ftl", "mode": "ask"}}
    assert dashboard.entry_trades(old) == [{"connection": "ftl", "mode": "ask"}]
    new = {"trades": [{"connection": "ftl", "mode": "auto"}, {"connection": "bnc", "mode": "off"}]}
    assert dashboard.entry_trades(new) == [{"connection": "ftl", "mode": "auto"},
                                           {"connection": "bnc", "mode": "off"}]
    assert dashboard.entry_trades({"trade": {"connection": None, "mode": "off"}}) == []


def test_watched_lists_every_live_venue_and_a_primary():
    """Two live venues on one market become a two-element ``trades`` list; ``trade`` stays the
    primary (first still trading) for older readers."""
    deployments._save([
        {"strategy": "s", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 1},
        {"strategy": "s", "symbol": "BTCUSDT", "mode": "live", "venue": "a", "approval": "off", "since": 1},
        {"strategy": "s", "symbol": "BTCUSDT", "mode": "live", "venue": "b", "approval": "auto", "since": 1},
    ])
    w = dashboard.watched()[0]
    assert {t["connection"] for t in w["trades"]} == {"a", "b"}
    assert dict(zip([t["connection"] for t in w["trades"]], [t["mode"] for t in w["trades"]])) == {
        "a": "off", "b": "auto"}
    assert w["trade"] == {"connection": "b", "mode": "auto"}   # first still-trading venue


# ----------------------------------------------------------------- routing

def _conns(**kinds):
    state.write_json(trader.CONNECTIONS, kinds)


def test_a_signal_routes_only_to_connections_on_its_price_source(strategy_factory, monkeypatch):
    """Per-venue prices: a signal computed on one venue's candles reaches only the connections
    that trade on that venue, never one on a different price feed."""
    s = strategy_factory(name="s1", body="return {'action': 'hold'}")
    _conns(ftl={"kind": "fortell", "exchange": None, "testnet": False},
           bnc={"kind": "ccxt", "exchange": "binanceusdm", "testnet": True})
    live = dashboard.Live(state.load_config())
    seen = []
    monkeypatch.setattr(live, "_run_signal", lambda s, conn, mode, sg: seen.append((conn, mode)))
    entry = {"trades": [{"connection": "ftl", "mode": "auto"}, {"connection": "bnc", "mode": "ask"}]}
    live._dispatch(s, entry, {"strategy": "s1", "symbol": "BTCUSDT", "bar_ts": 1, "action": "long",
                              "price": 60000.0, "stop": 59400.0, "target": 61200.0, "reason": "x"}, "fortell")
    assert seen == [("ftl", "auto")]                      # the binance connection is not touched


def test_exit_is_routed_to_a_connection_even_when_it_is_off(strategy_factory, monkeypatch):
    """The regression: ``_dispatch`` used to return early when a connection was off, dropping
    an exit for a position opened before it was switched off. Off connections must still be
    routed, so the exit reaches them."""
    s = strategy_factory(name="s1", body="return {'action': 'hold'}")
    _conns(a={"kind": "ccxt", "exchange": "binanceusdm", "testnet": True})
    live = dashboard.Live(state.load_config())
    seen = []
    monkeypatch.setattr(live, "_run_signal", lambda s, conn, mode, sg: seen.append((conn, mode, sg["action"])))
    entry = {"trades": [{"connection": "a", "mode": "off"}]}
    live._dispatch(s, entry, {"strategy": "s1", "symbol": "BTCUSDT", "bar_ts": 1, "action": "flat",
                              "price": 60000.0, "stop": None, "target": None, "reason": "x"}, "binance")
    assert seen == [("a", "off", "flat")]


def test_handle_signal_off_still_closes_a_held_position():
    """And the engine honours that exit: off stops new entries but a position it already holds
    is still closed when the strategy decides to leave."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    t = trader.Trader(state.load_config())
    t.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert "test:BTCUSDT" in t.positions()
    fake.BOOK["prices"]["BTCUSDT"] = 60_500.0
    ev = t.handle_signal(sig("flat"), {"connection": "test", "mode": "off"}, RISK)
    assert ev["event"] == "closed" and t.positions() == {}


# ----------------------------------------------------------------- sizing / limits

def test_two_connections_each_open_sized_on_their_own_account():
    """Both connections receive the entry and each is sized independently through the trader's
    own path, so the two positions are kept apart (keyed connection:symbol)."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    t = trader.Trader(state.load_config())
    for n in ("a", "b"):
        t.add_connection(n, {"kind": "fake", "testnet": True}, {"api_key": "k"})
    evA = t.handle_signal(sig(), {"connection": "a", "mode": "auto"}, RISK)
    evB = t.handle_signal(sig(), {"connection": "b", "mode": "auto"}, RISK)
    assert evA["event"] == "opened" and evB["event"] == "opened"
    assert set(t.positions()) == {"a:BTCUSDT", "b:BTCUSDT"}
    assert evA["qty"] > 0 and evB["qty"] > 0
    # b was sized after a took margin, so each read its own free margin, not a shared number
    assert evB["qty"] <= evA["qty"]


def test_global_limits_count_across_connections():
    """Max open positions is a hard global limit, counted over every connection: with it at 1,
    a second connection's entry is refused even though that connection has nothing open."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    state.set_limit("max_open_positions", 1)
    t = trader.Trader(state.load_config())
    for n in ("a", "b"):
        t.add_connection(n, {"kind": "fake", "testnet": True}, {"api_key": "k"})
    assert t.handle_signal(sig(), {"connection": "a", "mode": "auto"}, RISK)["event"] == "opened"
    ev = t.handle_signal(sig(), {"connection": "b", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("already open" in r for r in ev["reasons"])


def test_ask_on_two_connections_makes_two_separate_approvals():
    """One signal on two connections is two approvals, each decided on its own -- neither
    overwrites the other (they used to share the signal's id)."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    t = trader.Trader(state.load_config())
    for n in ("a", "b"):
        t.add_connection(n, {"kind": "fake", "testnet": True}, {"api_key": "k"})
    aA = t.handle_signal(sig(), {"connection": "a", "mode": "ask"}, RISK)
    aB = t.handle_signal(sig(), {"connection": "b", "mode": "ask"}, RISK)
    assert aA["id"] != aB["id"]
    assert {x["id"] for x in t.approvals()} == {aA["id"], aB["id"]}


# ----------------------------------- the orphaned-position guard (remove / off vs approve)

def _ask_with_deployment():
    """A trader with one fake connection and a live ask-mode deployment for it, and a pending
    approval raised through that deployment (so the approval is deployment-managed)."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    deployments._save([
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "live", "venue": "test",
         "approval": "ask", "account": None, "since": 1},
    ])
    t = trader.Trader(state.load_config())
    t.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    a = t.handle_signal(sig(), {"connection": "test", "mode": "ask"}, RISK)
    assert a["status"] == "pending" and a.get("managed")
    return t, a


def test_removing_a_connection_cancels_a_pending_approval_for_it():
    """A request waiting on a connection is cancelled as the connection is removed, so it can
    never be approved onto a connection the entry no longer lists."""
    t, a = _ask_with_deployment()
    gone = deployments.remove_from_entry("s1", "BTCUSDT", "test")
    assert gone and gone[0]["venue"] == "test"
    after = {x["id"]: x for x in t.approvals(pending_only=False)}[a["id"]]
    assert after["status"] == "expired"               # cancelled, not left pending
    assert t.approvals() == [] and fake.BOOK["orders"] == []


def test_approving_after_the_connection_is_removed_places_nothing():
    """Approve a request after its connection was removed, and nothing is opened -- there is no
    connection left for the position's exits to reach."""
    t, a = _ask_with_deployment()
    deployments.remove_from_entry("s1", "BTCUSDT", "test")
    with pytest.raises(trader.TradeError):
        t.decide(a["id"], True)                       # the request is gone with the connection
    assert fake.BOOK["orders"] == [] and t.positions() == {}


def test_approving_after_the_connection_is_switched_off_places_nothing():
    """Switching the connection off (not removing it) between request and approval also places
    nothing: decide re-checks the entry still trades there on ask/auto and refuses otherwise."""
    t, a = _ask_with_deployment()
    deployments._save([
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "live", "venue": "test",
         "approval": "off", "account": None, "since": 1},
    ])
    ev = t.decide(a["id"], True)
    assert ev["status"] == "skipped"
    assert fake.BOOK["orders"] == [] and t.positions() == {}


# ----------------------------------------------------------------- CLI

def _run_cli(argv, capsys):
    import json
    try:
        cli.main(argv)
        code = 0
    except SystemExit as e:
        code = e.code
    return code, json.loads(capsys.readouterr().out)


def test_cli_auto_on_real_money_needs_confirm(capsys):
    _conns(live={"kind": "ccxt", "exchange": "binanceusdm", "testnet": False})
    code, out = _run_cli(["trade", "s1", "--symbol", "BTCUSDT", "--mode", "auto", "--connection", "live"], capsys)
    assert code == 2 and "REAL MONEY" in out["error"] and "--confirm-auto" in out["error"]


def test_cli_remove_needs_a_connection(capsys):
    code, out = _run_cli(["trade", "s1", "--symbol", "BTCUSDT", "--remove"], capsys)
    assert code == 2 and "--connection" in out["error"]


def test_cli_remove_takes_a_connection_off_the_entry():
    deployments._save([
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 1},
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "live", "venue": "a", "approval": "ask", "since": 1},
    ])
    deployments.remove_from_entry("s1", "BTCUSDT", "a")
    assert not [d for d in deployments.load() if d["mode"] == "live"]


def test_cli_remove_is_refused_while_the_connection_holds_a_position():
    deployments._save([
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None, "since": 1},
        {"strategy": "s1", "symbol": "BTCUSDT", "mode": "live", "venue": "a", "approval": "off", "since": 1},
    ])
    state.write_json(trader.POSITIONS, {"a:BTCUSDT": {"connection": "a", "symbol": "BTCUSDT",
                                                      "strategy": "s1", "side": "long", "qty": 1}})
    with pytest.raises(ValueError, match="holds a position"):
        deployments.remove_from_entry("s1", "BTCUSDT", "a")
    assert [d for d in deployments.load() if d["mode"] == "live"]   # still listed, so its exit can land


# ----------------------------------------------------------------- account label fields

def test_account_label_fields_saved_on_connect_and_refreshed_on_test(monkeypatch):
    reads = {"account_label": "Evaluation", "capital_usd": 100.0, "account_id": "9XYV"}
    monkeypatch.setattr(fake.FakeAdapter, "check",
                        lambda self: {"ok": True, "balance": 100.0, "currency": "USD", **reads})
    t = trader.Trader(state.load_config())
    t.add_connection("eval", {"kind": "fake", "testnet": False}, {"api_key": "k"})
    conn = t.connections()["eval"]
    assert conn["account_label"] == "Evaluation" and conn["capital_usd"] == 100.0 and conn["account_id"] == "9XYV"
    assert conn["baseline_equity"] == 100.0
    # Test refreshes the label fields but never the floor baseline (which would mask a loss)
    reads["capital_usd"] = 250.0
    monkeypatch.setattr(fake.FakeAdapter, "check",
                        lambda self: {"ok": True, "balance": 9_999.0, "currency": "USD", **reads})
    t.test_connection("eval")
    conn = t.connections()["eval"]
    assert conn["capital_usd"] == 250.0
    assert conn["baseline_equity"] == 100.0        # untouched by Test


def test_fortell_check_reports_the_account_label_fields(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_call", lambda method, path, *rest, **k: {"scopes": ["trade-evaluation"], "name": "k"})
    monkeypatch.setattr(a, "_account", lambda: {"equityUsd": 98.0, "capitalUsd": 100.0, "accountId": "9XYV"})
    res = a.check()
    assert res["account_label"] == "Evaluation" and res["capital_usd"] == 100.0 and res["account_id"] == "9XYV"
