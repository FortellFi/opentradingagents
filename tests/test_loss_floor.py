"""The loss floor closes what this app opened, and only on data it can trust.

limits.max_total_loss_usd promises: once a connection is down that much, every position
closes and nothing new is placed until the user changes it in the dashboard. These tests pin
that promise and its guards: two fresh reads at or past the floor, finite numbers, a known
baseline, and never a close on an unreadable balance. A floor that cannot be measured refuses
new entries instead. Fakes only, no network."""
import math
import time

import pytest

from dashboard import adapters, cli, secrets, signals, state, trader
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
    state.set_limit("max_total_loss_usd", 500.0)
    tr = trader.Trader(state.load_config(), publish=lambda e, p: events.append((e, p)))
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long", symbol="BTCUSDT", strategy="s1", bar=0):
    px = fake.BOOK["prices"][symbol]
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", (int(time.time()) - 30 + bar) * 1000,
                        action, px, px * 0.99, px * 1.02, "test")


def later(t, seconds=61.0):
    """As if the next reconcile round came ``seconds`` later."""
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for hit in t._floor_hits.values():
        hit["last_at"] -= seconds


def events_named(name):
    return [e for e in trader.journal(1000) if e["event"] == name]


def test_the_floor_closes_every_position_after_two_fresh_reads(t, events):
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "opened"
    assert t.handle_signal(sig(symbol="ETHUSDT", strategy="s2"), AUTO, RISK)["event"] == "opened"
    fake.BOOK["balance"] = 10_000 - 500                     # exactly at the floor
    t.reconcile()
    assert len(t.positions()) == 2                           # one read is never enough
    later(t)
    t.reconcile()
    assert t.positions() == {}
    closed = events_named("closed")
    assert len(closed) == 2 and all(e["reason"] == "loss floor reached" for e in closed)
    reached = events_named("floor_reached")
    assert len(reached) == 1 and reached[0]["connection"] == "test"
    assert reached[0]["loss"] == pytest.approx(500.0) and "your agent" in reached[0]["message"].lower()
    assert any(e == "trade" and p.get("event") == "floor_reached" for e, p in events)


def test_once_latched_nothing_new_is_placed_even_after_the_loss_recovers(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    assert t.positions() == {}
    fake.BOOK["balance"] = 10_000                          # the reading recovers
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("loss floor" in r and "dashboard" in r for r in ev["reasons"])


def test_the_latch_survives_a_restart(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    fake.BOOK["balance"] = 10_000
    fresh = trader.Trader(state.load_config())
    assert fresh.floor_latches().get("test")
    assert fresh.handle_signal(sig(), AUTO, RISK)["event"] == "rejected"


def test_one_breached_read_between_good_ones_never_closes(t):
    t.handle_signal(sig(), AUTO, RISK)
    for bal in (9_400, 10_000, 9_400, 10_000, 9_400):
        fake.BOOK["balance"] = bal
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1 and not t.floor_latches()


def test_reads_too_close_together_count_as_one(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["balance"] = 9_400
    t.reconcile()
    for c in list(t._checked_at):                            # due again, but only a second later
        t._checked_at[c] -= 61
    for hit in t._floor_hits.values():
        hit["last_at"] -= 1
    t.reconcile()
    assert len(t.positions()) == 1


def test_the_confirming_read_is_a_new_one(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    forgot = []
    monkeypatch.setattr(fake.FakeAdapter, "forget_cached_reads", lambda self: forgot.append(1), raising=False)
    fake.BOOK["balance"] = 9_400
    t.reconcile()
    n = len(forgot)
    later(t)
    t.reconcile()
    assert len(forgot) > n and t.positions() == {}


@pytest.mark.parametrize("reading", [
    "raise", float("nan"), float("inf"), float("-inf"), 0.0, -5.0, None, "9400", True])
def test_an_unreadable_balance_never_closes(t, monkeypatch, reading):
    t.handle_signal(sig(), AUTO, RISK)

    def bal(self, symbol):
        if reading == "raise":
            raise adapters.AdapterError("the account reply has no equity")
        return reading
    monkeypatch.setattr(fake.FakeAdapter, "balance", bal)
    for _ in range(5):
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1 and not t.floor_latches()
    assert events_named("floor_reached") == []


def test_an_unreadable_read_between_two_breaches_restarts_the_count(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    readings = iter([9_400, "raise", 9_400])

    def bal(self, symbol):
        r = next(readings)
        if r == "raise":
            raise adapters.AdapterError("read failed")
        return r
    monkeypatch.setattr(fake.FakeAdapter, "balance", bal)
    for _ in range(3):
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1


def test_no_baseline_never_closes(t):
    t.handle_signal(sig(), AUTO, RISK)
    conns = t.connections()
    conns["test"].pop("baseline_equity")
    state.write_json(trader.CONNECTIONS, conns)
    fake.BOOK["balance"] = 1.0
    for _ in range(3):
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1


def test_no_floor_never_closes(t):
    t.handle_signal(sig(), AUTO, RISK)
    state.set_limit("max_total_loss_usd", None)
    fake.BOOK["balance"] = 1.0
    for _ in range(3):
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1


def test_a_refused_close_is_retried_and_the_position_kept(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)

    def refuse(self, symbol):
        raise adapters.AdapterError("venue busy")
    monkeypatch.setattr(fake.FakeAdapter, "close", refuse)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    pos = t.positions()["test:BTCUSDT"]
    assert pos["pending_close"]["reason"] == "loss floor reached"
    assert t.floor_latches().get("test")


def test_positions_opened_by_hand_are_never_touched(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"]["SOLUSDT"] = {"side": "long", "qty": 1.0, "entry": 150.0,
                                         "liquidation": None, "unrealized_pnl": 0.0}
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    assert t.positions() == {}
    assert "SOLUSDT" in fake.BOOK["positions"]               # the user's own stays open


def test_another_connection_is_not_closed(t):
    t.add_connection("other", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t.handle_signal(sig(), AUTO, RISK)
    conns = t.connections()
    conns["other"]["baseline_equity"] = 9_400.0               # "other" has lost nothing
    state.write_json(trader.CONNECTIONS, conns)
    t.handle_signal(sig(symbol="ETHUSDT", strategy="s2"), {"connection": "other", "mode": "auto"}, RISK)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    assert list(t.positions()) == ["other:ETHUSDT"]
    assert set(t.floor_latches()) == {"test"}


def _latched(t):
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    assert t.floor_latches().get("test")


def test_the_cli_cannot_clear_the_latch(t, capsys, monkeypatch):
    _latched(t)
    for argv in (["unkill"], ["kill"], ["unkill"], ["limits", "--set", "max_total_loss_usd=400"],
                 ["limits", "--set", "max_total_loss_usd=900"], ["init", "--force"],
                 ["profile", "--set", "max_total_loss_usd=900"]):
        try:
            cli.main(argv)
        except SystemExit:
            pass
    capsys.readouterr()
    assert trader.Trader(state.load_config()).floor_latches().get("test")


def test_raising_the_floor_in_the_dashboard_clears_it(t):
    from dashboard import dashboard as dash
    _latched(t)
    dash.apply_limits({"max_total_loss_usd": 400.0})          # lower: still latched
    assert t.floor_latches().get("test")
    dash.apply_limits({"max_total_loss_usd": 800.0})
    assert not t.floor_latches()
    assert events_named("floor_released")


def test_re_measuring_the_baseline_clears_it(t, api):
    _latched(t)
    status, body = api("/api/connections/rebaseline", {"name": "test"})
    assert status == 200 and body["baseline_equity"] == 9_400.0
    assert not trader.Trader(state.load_config()).floor_latches()


def test_re_measuring_refuses_an_unreadable_balance(t, monkeypatch):
    _latched(t)
    monkeypatch.setattr(fake.FakeAdapter, "check", lambda self: {"ok": True, "balance": float("nan")})
    with pytest.raises(trader.TradeError):
        t.rebaseline("test")
    assert t.floor_latches().get("test")


def test_the_status_output_shows_the_latch(t):
    _latched(t)
    assert t.summary()["floor_latched"]["test"]["floor"] == 500.0
    assert t.floors()["test"]["floor_reached"]["floor"] == 500.0


# ---- an adapter whose equity field is missing: an error, never zero, never the starting capital

def _fortell(monkeypatch, acct):
    from dashboard.adapters import fortell
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_account", lambda: dict(acct))
    return a


@pytest.mark.parametrize("acct", [{}, {"capitalUsd": 100.0}, {"equityUsd": None, "capitalUsd": 100.0},
                                  {"equityUsd": "nan"}, {"equityUsd": "inf"}])
def test_fortell_balance_without_a_readable_equity_raises(monkeypatch, acct):
    a = _fortell(monkeypatch, acct)
    with pytest.raises(adapters.AdapterError):
        a.balance("")


def test_fortell_balance_reads_equity(monkeypatch):
    assert _fortell(monkeypatch, {"equityUsd": 94.5, "capitalUsd": 100.0}).balance("") == 94.5


def test_fortell_check_never_takes_the_capital_as_the_balance(monkeypatch):
    a = _fortell(monkeypatch, {"capitalUsd": 100.0})
    monkeypatch.setattr(a, "_call", lambda *a_, **k: {"scopes": ["trade-evaluation"]})
    res = a.check()
    assert res["balance"] is None and res["capital_usd"] == 100.0
    summary_equity = _fortell(monkeypatch, {"capitalUsd": 100.0})
    monkeypatch.setattr(summary_equity, "_progress", lambda: {})
    assert summary_equity.account_summary()["equity_usd"] is None
    assert not math.isnan(res["capital_usd"])


# ---- a floor that cannot be measured refuses new entries, and never closes anything

def _breaks_balance(monkeypatch, reading):
    def bal(self, symbol):
        if reading == "raise":
            raise adapters.AdapterError("read failed")
        return reading
    monkeypatch.setattr(fake.FakeAdapter, "balance", bal)


@pytest.mark.parametrize("reading", ["raise", float("nan"), None])
def test_an_unmeasurable_loss_refuses_entries_with_a_plain_reason(t, monkeypatch, reading):
    t.handle_signal(sig(), AUTO, RISK)                       # sized while the balance still reads
    _breaks_balance(monkeypatch, reading)
    ctx = t._ctx("test")
    assert ctx["account_loss"] is None and ctx["account_loss_error"]
    order = {"symbol": "ETHUSDT", "side": "long", "qty": 0.1, "price": 3_000.0, "stop": 2_970.0,
             "risk_usd": 3.0}
    from dashboard import risk
    reasons = risk.check(order, ctx, t.cfg)
    assert any("cannot be checked" in r and "$500.00" in r for r in reasons)
    for _ in range(3):                                       # and it closes nothing
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1 and not t.floor_latches()


def test_no_baseline_refuses_entries_and_points_to_re_measure(t):
    conns = t.connections()
    conns["test"].pop("baseline_equity")
    state.write_json(trader.CONNECTIONS, conns)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("no starting balance" in r and "re-measure" in r for r in ev["reasons"])


def test_without_a_floor_an_unreadable_balance_adds_no_refusal(t, monkeypatch):
    from dashboard import risk
    state.set_limit("max_total_loss_usd", None)
    _breaks_balance(monkeypatch, "raise")
    order = {"symbol": "BTCUSDT", "side": "long", "qty": 0.001, "price": 60_000.0, "stop": 59_400.0,
             "risk_usd": 0.6}
    cfg = state.load_config()
    reasons = risk.check(order, t._ctx("test"), cfg)
    assert not any("cannot be checked" in r for r in reasons)
    assert any("no total loss limit" in r for r in reasons)  # the existing refusal still stands


# ---- CCXT: the account-wide read is pinned to the baseline's currency

class _Ex:
    def __init__(self, total):
        self.total = total

    def fetch_balance(self):
        return {"total": dict(self.total), "free": dict(self.total)}


def _ccxt(total, currency="USDT"):
    from dashboard.adapters import ccxt_connector
    a = ccxt_connector.CCXTAdapter.__new__(ccxt_connector.CCXTAdapter)
    conn = {"kind": "ccxt", "testnet": True}
    if currency:
        conn["baseline_currency"] = currency
    a.ex, a.label, a.connection = _Ex(total), "Test exchange", conn
    return a


def test_ccxt_balance_without_a_symbol_reads_the_baseline_currency():
    assert _ccxt({"USDT": 9_400.0, "BTC": 0.0}).balance("") == 9_400.0
    assert _ccxt({"USDT": 30.0, "USDC": 512.5}, "USDC").balance("") == 512.5


def test_ccxt_baseline_in_usdt_then_money_moved_to_usdc_is_not_read_as_usdc():
    """USDT drained or swapped: the read never switches currency, so it raises."""
    with pytest.raises(adapters.AdapterError, match="USDT"):
        _ccxt({"USDT": 0.0, "USDC": 1_240.5}).balance("")


def test_ccxt_baseline_in_usdc_never_reads_a_usdt_balance_that_appears():
    """The other way: a USDT balance that shows up is ignored; USDC is what counts."""
    assert _ccxt({"USDT": 5_000.0, "USDC": 700.0}, "USDC").balance("") == 700.0
    with pytest.raises(adapters.AdapterError, match="USDC"):
        _ccxt({"USDT": 5_000.0}, "USDC").balance("")


@pytest.mark.parametrize("total", [{}, {"USDC": 1.0}, {"USDT": None}, {"USDT": "x"}, {"USDT": float("nan")}])
def test_ccxt_pinned_currency_missing_or_unreadable_raises(total):
    with pytest.raises(adapters.AdapterError):
        _ccxt(total).balance("")


def test_ccxt_pinned_currency_at_zero_is_unreadable_not_a_loss(t, monkeypatch):
    with pytest.raises(adapters.AdapterError):
        _ccxt({"USDT": 0.0}).balance("")
    t.handle_signal(sig(), AUTO, RISK)                       # one position of ours is open
    a = _ccxt({"USDT": 0.0})
    monkeypatch.setattr(a, "loss_room", lambda: None, raising=False)
    t._adapters["test"] = a
    st = t.account_state("test")
    assert st["account_loss"] is None and "USDT" in st["account_loss_error"]
    for _ in range(3):                                       # never a close on it
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1 and not t.floor_latches()


def test_ccxt_old_connection_without_a_currency_is_unmeasured_and_points_to_re_measure(t, monkeypatch):
    from dashboard import risk
    t.handle_signal(sig(), AUTO, RISK)
    a = _ccxt({"USDT": 1.0}, currency=None)                  # a big loss, if it were read
    monkeypatch.setattr(a, "loss_room", lambda: None, raising=False)
    t._adapters["test"] = a
    ctx = t._ctx("test")
    assert ctx["account_loss"] is None
    order = {"symbol": "ETHUSDT", "side": "long", "qty": 0.1, "price": 3_000.0, "stop": 2_970.0,
             "risk_usd": 3.0}
    reasons = risk.check(order, ctx, t.cfg)
    assert any("cannot be checked" in r and "re-measure the account in the dashboard" in r for r in reasons)
    for _ in range(3):
        t.reconcile()
        later(t)
    assert len(t.positions()) == 1 and not t.floor_latches()


def test_ccxt_floor_is_measured_in_the_pinned_currency(t, monkeypatch):
    a = _ccxt({"USDT": 9_400.0, "USDC": 50_000.0})
    monkeypatch.setattr(a, "loss_room", lambda: None, raising=False)
    t._adapters["test"] = a
    st = t.account_state("test")
    assert st["account_loss"] == pytest.approx(600.0) and st["account_loss_error"] is None


def test_connecting_records_the_baseline_currency(t):
    assert t.connections()["test"]["baseline_currency"] == "USDT"   # the fake's check() says USDT


def test_re_measuring_pins_the_currency_it_measured(t, monkeypatch):
    conns = t.connections()
    conns["test"].pop("baseline_currency")                   # an old connection
    state.write_json(trader.CONNECTIONS, conns)
    monkeypatch.setattr(fake.FakeAdapter, "check",
                        lambda self: {"ok": True, "balance": 812.0, "currency": "USDC"})
    t.adapter("test")                                         # cached before the re-measure
    t.rebaseline("test")
    saved = t.connections()["test"]
    assert saved["baseline_equity"] == 812.0 and saved["baseline_currency"] == "USDC"
    assert t.adapter("test").connection.get("baseline_currency") == "USDC"   # not the stale one


# ---- other adapters: a missing equity field raises, never 0 and never a narrower figure

def _bare(cls, **attrs):
    a = cls.__new__(cls)
    a.connection, a.label = {}, "test venue"
    for k, v in attrs.items():
        setattr(a, k, v)
    return a


@pytest.mark.parametrize("acct", [{}, {"totalWalletBalance": 100.0}, {"totalMarginBalance": "nan"}])
def test_bullet_balance_needs_the_margin_balance(monkeypatch, acct):
    from dashboard.adapters import bullet
    a = _bare(bullet.Adapter)
    monkeypatch.setattr(a, "_account", lambda: dict(acct))
    with pytest.raises(adapters.AdapterError):
        a.balance("")
    monkeypatch.setattr(a, "_account", lambda: {"totalMarginBalance": "96.5", "totalWalletBalance": 100})
    assert a.balance("") == 96.5


@pytest.mark.parametrize("acct", [{}, {"balance": 100.0}, {"account_equity": None}])
def test_pacifica_balance_needs_the_equity(monkeypatch, acct):
    from dashboard.adapters import pacifica
    a = _bare(pacifica.Adapter)
    monkeypatch.setattr(a, "_account", lambda: dict(acct))
    with pytest.raises(adapters.AdapterError):
        a.balance("")


@pytest.mark.parametrize("total", [{}, {"USDC": None}])
def test_hyperliquid_balance_needs_the_usdc_total(monkeypatch, total):
    from dashboard.adapters import hyperliquid
    a = _bare(hyperliquid.HyperliquidAdapter)
    monkeypatch.setattr(a, "_fetch_balance", lambda: {"total": dict(total)})
    with pytest.raises(adapters.AdapterError):
        a.balance("")


@pytest.mark.parametrize("profiles,positions", [
    ([], []),                                                        # our profile is missing
    ([{"profileIndex": 0}], []),                                     # its usdc is missing
    ([{"profileIndex": 0, "usdc": "90000000"}], [{"asset": "SOL", "pnlUsd": 1.0}]),   # no collateral
    ([{"profileIndex": 0, "usdc": "90000000"}], [{"asset": "SOL", "collateralUsd": 10.0}]),  # no P&L
])
def test_imperial_balance_never_values_a_missing_field_at_zero(monkeypatch, profiles, positions):
    from dashboard.adapters import imperial
    a = _bare(imperial.Adapter, profile=0)
    monkeypatch.setattr(a, "_request", lambda *a_, **k: {"profiles": profiles})
    monkeypatch.setattr(a, "_open_positions", lambda *a_, **k: positions)
    with pytest.raises(adapters.AdapterError):
        a.balance("")


def test_imperial_balance_adds_collateral_and_pnl(monkeypatch):
    from dashboard.adapters import imperial
    a = _bare(imperial.Adapter, profile=0)
    monkeypatch.setattr(a, "_request", lambda *a_, **k: {"profiles": [{"profileIndex": 0, "usdc": "90000000"}]})
    monkeypatch.setattr(a, "_open_positions", lambda *a_, **k: [{"collateralUsd": 10.0, "pnlUsd": -1.5}])
    assert a.balance("") == pytest.approx(98.5)


def test_jupiter_balance_never_values_an_unpriced_holding_at_zero(monkeypatch):
    from dashboard.adapters import jupiter_perps as jp
    a = _bare(jp.Adapter, wallet="W")
    usdc = {"account": {"data": {"parsed": {"info": {"mint": jp.USDC_MINT, "tokenAmount": {"uiAmount": 50.0}}}}}}

    def rpc(method, params):
        return {"value": 2_000_000_000} if method == "getBalance" else {"value": [usdc]}
    monkeypatch.setattr(a, "_rpc", rpc)
    monkeypatch.setattr(a, "_positions", lambda: [{"valueUsd": 20.0}])

    def no_price(sym):
        raise adapters.AdapterError("no price")
    monkeypatch.setattr(a, "_mark", no_price)
    with pytest.raises(adapters.AdapterError):               # the SOL it holds cannot be priced
        a.balance("")
    monkeypatch.setattr(a, "_mark", lambda sym: 100.0)
    monkeypatch.setattr(a, "_positions", lambda: [{"valueUsd": None}])
    with pytest.raises(adapters.AdapterError):               # a position with no value
        a.balance("")


def test_raising_the_floor_on_the_profile_page_clears_it(t, api):
    _latched(t)
    status, _ = api("/api/profile", {"answers": {"max_total_loss_usd": 400}})   # lower: stays
    assert status == 200 and trader.Trader(state.load_config()).floor_latches().get("test")
    status, _ = api("/api/profile", {"answers": {"max_total_loss_usd": 800}})
    assert status == 200 and not trader.Trader(state.load_config()).floor_latches()


def test_the_journal_review_groups_the_new_refusals():
    from dashboard import review
    assert review._reason_type("your loss floor of $500.00 cannot be checked because this "
                               "account's loss cannot be measured: x") == "floor_unmeasured"
    assert review._reason_type("this account reached your loss floor of $500.00 and your agent "
                               "closed what it opened there") == "floor_reached"


@pytest.mark.parametrize("conn,want", [
    ({"kind": "ccxt", "exchange": "binanceusdm", "baseline_equity": 1_000.0}, True),       # saved before the pin
    ({"kind": "ccxt", "exchange": "binanceusdm", "baseline_equity": 1_000.0, "baseline_currency": "USDT"}, False),
    ({"kind": "ccxt", "exchange": "hyperliquid", "baseline_equity": 1_000.0}, False),      # one currency
    ({"kind": "fake", "baseline_equity": 1_000.0}, False),
    ({"kind": "fake"}, True),                                                               # no baseline at all
    ({"kind": "fake", "baseline_equity": 0.0}, True),                                       # connected while empty
    ({"kind": "fake", "baseline_equity": -5.0}, True),
    ({"kind": "ccxt", "exchange": "binanceusdm", "baseline_equity": 0, "baseline_currency": "USDT"}, True),
])
def test_the_page_is_told_which_connections_need_re_measuring(conn, want):
    assert trader.Trader.needs_remeasure(conn) is want


def test_the_status_carries_the_re_measure_flag(t):
    conns = t.connections()
    conns["test"].pop("baseline_equity")
    state.write_json(trader.CONNECTIONS, conns)
    row = next(c for c in t.summary()["connections"] if c["name"] == "test")
    assert row["remeasure"] is True


# ---- with the daily loss (day_equity.json) and the kill switch's one-at-a-time closes

def test_the_floor_and_the_daily_loss_share_one_balance_read(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    calls = []
    real = fake.FakeAdapter.balance
    monkeypatch.setattr(fake.FakeAdapter, "balance", lambda self, s: calls.append(s) or real(self, s))
    fake.BOOK["balance"] = 9_800
    later(t)
    t.reconcile()
    assert calls == [""]                                    # one read, not one per check
    assert state.read_json(trader.DAY_EQUITY, {})["test"]["last"] == pytest.approx(9_800)


def test_without_a_baseline_the_daily_loss_still_counts_the_account(t):
    conns = t.connections()
    conns["test"].pop("baseline_equity")
    state.write_json(trader.CONNECTIONS, conns)
    fake.BOOK["balance"] = 9_900
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and any("no starting balance" in r for r in ev["reasons"])
    assert state.read_json(trader.DAY_EQUITY, {})["test"]["last"] == pytest.approx(9_900)


def test_one_close_that_raises_never_keeps_the_others_open(t, monkeypatch):
    t.handle_signal(sig(), AUTO, RISK)
    t.handle_signal(sig(symbol="ETHUSDT", strategy="s2"), AUTO, RISK)
    real = t._close

    def close(key, why, expect=None):
        if key == "test:BTCUSDT":
            raise RuntimeError("positions.json could not be written")
        return real(key, why, expect=expect)
    monkeypatch.setattr(t, "_close", close)
    fake.BOOK["balance"] = 9_400
    t.reconcile(); later(t); t.reconcile()
    assert list(t.positions()) == ["test:BTCUSDT"] and t.floor_latches().get("test")
    failed = [e for e in events_named("failed") if e.get("action") == "close"]
    assert failed and failed[-1]["symbol"] == "BTCUSDT" and failed[-1]["reason"] == "loss floor reached"


# ---- connected while empty: a starting balance of 0 is no starting balance

@pytest.mark.parametrize("start", [0.0, 0, -5.0])
def test_an_account_connected_empty_and_funded_later_refuses_until_re_measured(t, start):
    """Nothing can be lost from 0, so the floor could never be reached: counted as not measured."""
    fake.BOOK["balance"] = start
    t.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    fake.BOOK["balance"] = 10_000.0                          # the money arrives after connecting
    row = next(c for c in t.summary()["connections"] if c["name"] == "test")
    assert row["remeasure"] is True, "the page shows Re-measure"
    assert t.floors()["test"]["account_loss"] is None, "no made-up profit of the whole deposit"
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and not t.positions()
    assert any("starting balance" in r and "re-measure" in r for r in ev["reasons"])
    t.rebaseline("test")
    row = next(c for c in t.summary()["connections"] if c["name"] == "test")
    assert row["remeasure"] is False
    assert t.handle_signal(sig(bar=2), AUTO, RISK)["event"] == "opened"
    fake.BOOK["balance"] = 9_500.0                           # and the floor now works
    t.reconcile()
    later(t)
    t.reconcile()
    assert t.positions() == {} and t.floor_latches()["test"]["baseline"] == 10_000.0


def test_re_measuring_an_account_that_is_still_empty_changes_nothing(t):
    fake.BOOK["balance"] = 0.0
    t.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    with pytest.raises(trader.TradeError, match="nothing was changed"):
        t.rebaseline("test")
    assert t.needs_remeasure(t.connections()["test"])


def test_an_open_position_is_kept_when_the_start_was_zero(t):
    """Not measured never closes anything, it only refuses new entries."""
    t.handle_signal(sig(), AUTO, RISK)
    conns = t.connections()
    conns["test"]["baseline_equity"] = 0.0
    state.write_json(trader.CONNECTIONS, conns)
    for _ in range(3):
        later(t)
        t.reconcile()
    assert len(t.positions()) == 1 and not t.floor_latches()


@pytest.mark.parametrize("act", ["re-measured", "floor raised"])
def test_a_re_measure_during_the_confirming_read_stops_the_close(t, monkeypatch, act):
    """The user takes money out and presses Re-measure while the check is waiting for the venue:
    the loss it works out is from the old start, so it must not close anything."""
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["balance"] = 9_000.0                           # a withdrawal
    t.reconcile()
    later(t)
    real, other = fake.FakeAdapter.balance, trader.Trader(state.load_config())

    def slow(self, s):
        got = real(self, s)
        monkeypatch.setattr(fake.FakeAdapter, "balance", real)
        if act == "re-measured":
            other.rebaseline("test")
        else:
            state.set_limit("max_total_loss_usd", 5_000.0)
        return got
    monkeypatch.setattr(fake.FakeAdapter, "balance", slow)
    t.reconcile()
    assert len(t.positions()) == 1 and not t.floor_latches() and not events_named("floor_reached")
