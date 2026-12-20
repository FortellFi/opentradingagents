"""The trailing stop (exits.trailing_stop): backtest, live trader and the venues that move it."""
import time

import pytest

from dashboard import adapters, backtest, deployments, exits, secrets, signals, spec, state, trader
from dashboard.adapters import ccxt_connector, fake, fortell

H = 3_600_000
SIGNAL_BAR = 60
ENTRY = SIGNAL_BAR + 1          # fills at this bar's open, at 100
TRAIL = "exits:\n  trailing_stop:\n    activation_r: 1.0\n    distance_r: 0.5\n"

# Long once at bar 60's close, stop 90 (1R = 10), no target unless the test asks for one.
ONE_LONG = (
    f"if position == 'flat' and candles[-1]['ts'] == {SIGNAL_BAR} * {H}:\n"
    "        return {'action': 'long', 'stop': 90.0, 'target': TARGET}\n"
    "    return {'action': 'hold'}"
)
ONE_SHORT = (
    f"if position == 'flat' and candles[-1]['ts'] == {SIGNAL_BAR} * {H}:\n"
    "        return {'action': 'short', 'stop': 110.0}\n"
    "    return {'action': 'hold'}"
)


def flat(n=120):
    return [{"ts": i * H, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": 1.0}
            for i in range(n)]


def bar(c, i, **kw):
    c[i].update(kw)
    c[i]["high"] = max(c[i]["high"], c[i]["open"], c[i]["close"])
    c[i]["low"] = min(c[i]["low"], c[i]["open"], c[i]["close"])


def long_strategy(strategy_factory, target=None, front=TRAIL, name="trail-long", body=ONE_LONG):
    return strategy_factory(name=name, body=body, extra=f"TARGET = {target!r}\n", extra_front=front)


# ------------------------------------------------------------------ backtest

def test_trail_starts_at_activation_and_a_stop_it_moved_is_labelled_trailing(strategy_factory):
    s = long_strategy(strategy_factory)
    c = flat()
    bar(c, ENTRY, close=105.0)                      # +0.5R: not yet
    bar(c, ENTRY + 1, open=105.0, close=112.0)      # best close 112 = +1.2R: stop to 112 - 5 = 107
    bar(c, ENTRY + 2, open=112.0, low=106.0, close=108.0)   # touches 107
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "trailing_stop" and t["exit"] == 107.0
    assert t["r"] == pytest.approx(0.7, abs=0.01)


def test_below_activation_the_stop_stays_where_the_strategy_put_it(strategy_factory):
    s = long_strategy(strategy_factory)
    c = flat()
    bar(c, ENTRY, close=109.0)                      # +0.9R: no trail
    bar(c, ENTRY + 1, open=109.0, low=91.0, close=95.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "end"


def test_the_trail_never_loosens_even_when_the_strategy_asks(strategy_factory):
    looser = (
        f"if position == 'flat' and candles[-1]['ts'] == {SIGNAL_BAR} * {H}:\n"
        "        return {'action': 'long', 'stop': 90.0}\n"
        "    if position == 'long':\n"
        "        return {'action': 'long', 'stop': 80.0}\n"     # every bar: a looser stop
        "    return {'action': 'hold'}"
    )
    s = strategy_factory(name="loosener", body=looser, extra_front=TRAIL)
    c = flat()
    bar(c, ENTRY + 1, close=112.0)                  # trail to 107
    bar(c, ENTRY + 2, open=112.0, close=111.0)      # best stays 112: no change, never 105.5
    bar(c, ENTRY + 3, open=111.0, low=106.5, close=108.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "trailing_stop" and t["exit"] == 107.0


def test_a_bar_high_never_tightens_the_stop_it_is_tested_against(strategy_factory):
    """Conservative intrabar: the high that would activate the trail and the low that would hit
    the tightened stop are in one candle, whose order of events is unknown. The trail moves on
    closes only, so this bar neither trails nor stops out at a profit."""
    s = long_strategy(strategy_factory)
    c = flat()
    bar(c, ENTRY + 1, high=130.0, low=92.0, close=100.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "end"


def test_when_the_trailed_stop_and_the_target_share_a_bar_the_stop_fills(strategy_factory):
    s = long_strategy(strategy_factory, target=130.0)
    c = flat()
    bar(c, ENTRY + 1, close=112.0)                  # trail to 107
    bar(c, ENTRY + 2, open=110.0, high=135.0, low=106.0, close=120.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "trailing_stop" and t["exit"] == 107.0


def test_a_gap_through_the_trailed_stop_fills_at_the_open(strategy_factory):
    s = long_strategy(strategy_factory)
    c = flat()
    bar(c, ENTRY + 1, close=112.0)
    bar(c, ENTRY + 2, open=103.0, close=103.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "trailing_stop" and t["exit"] == 103.0


def test_a_short_trails_down(strategy_factory):
    s = strategy_factory(name="trail-short", body=ONE_SHORT, extra_front=TRAIL)
    c = flat()
    bar(c, ENTRY + 1, close=88.0)                   # +1.2R for a short: stop to 88 + 5 = 93
    bar(c, ENTRY + 2, open=88.0, high=93.5, close=92.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "trailing_stop" and t["exit"] == 93.0


def test_off_the_same_trade_is_untouched(strategy_factory):
    s = long_strategy(strategy_factory, front="")
    c = flat()
    bar(c, ENTRY + 1, close=112.0)
    bar(c, ENTRY + 2, open=112.0, low=106.0, close=108.0)
    (t,) = backtest.run(s, c)["trades"]
    assert t["exit_reason"] == "end"


def test_trail_stop_only_returns_a_tighter_stop():
    rules = {"trailing_stop": {"activation_r": 1.0, "distance_r": 0.5}}
    assert exits.trail_stop(rules, "long", 100.0, 10.0, 109.9, 90.0) is None
    assert exits.trail_stop(rules, "long", 100.0, 10.0, 110.0, 90.0) == 105.0
    assert exits.trail_stop(rules, "long", 100.0, 10.0, 110.0, 106.0) is None      # never loosens
    assert exits.trail_stop(rules, "short", 100.0, 10.0, 88.0, 110.0) == 93.0
    assert exits.trail_stop({}, "long", 100.0, 10.0, 200.0, 90.0) is None
    assert exits.trail_stop({"trailing_stop": {"activation_r": 0, "distance_r": 0.5}},
                            "long", 100.0, 10.0, 100.0, 90.0) == 95.0                # from the start


@pytest.mark.parametrize("block, says", [
    ("trailing_stop: 1.0", "must be a mapping"),
    ("trailing_stop:\n    activation_r: 1.0", "distance_r must be a number"),
    ("trailing_stop:\n    activation_r: 1.0\n    distance_r: 0", "more than 0 R"),
    ("trailing_stop:\n    activation_r: -1\n    distance_r: 0.5", "0 R or more"),
    ("trailing_stop:\n    activation_r: 1\n    distance_r: 0.5\n    step: 2", "unknown exits.trailing_stop keys"),
])
def test_bad_trailing_blocks_are_refused(strategy_factory, block, says):
    with pytest.raises(spec.SpecError, match=says):
        strategy_factory(body="return {'action': 'hold'}", extra_front="exits:\n  " + block + "\n")


def test_describe_and_the_cli_override(strategy_factory):
    from types import SimpleNamespace
    from dashboard import cli
    assert exits.describe({"trailing_stop": {"activation_r": 1, "distance_r": 0.5}}, "1h") == [
        "trails the stop 0.5R behind the best close once 1R in profit"]
    s = long_strategy(strategy_factory)
    args = SimpleNamespace(time_limit=None, trail="2:1")
    assert cli._exits(args, s, {})["trailing_stop"] == {"activation_r": 2.0, "distance_r": 1.0}
    assert "trailing_stop" not in cli._exits(SimpleNamespace(time_limit=None, trail="off"), s, {})
    with pytest.raises(SystemExit):
        cli._exits(SimpleNamespace(time_limit=None, trail="soon"), s, {})


# ------------------------------------------------------------------ live trader

RULES = {"trailing_stop": {"activation_r": 1.0, "distance_r": 0.5}}


@pytest.fixture
def live(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"label": "fake"})
    return tr


def _open_long(tr):
    bar_ts = (int(time.time()) - 30) * 1000
    sig = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", bar_ts, "long", 60_000.0, 59_400.0, None, "t")
    assert tr.handle_signal(sig, {"connection": "test", "mode": "auto"}, {"risk_per_trade_pct": 1.0})["event"] == "opened"
    return tr.positions()["test:BTCUSDT"]          # 1R = 600


def later(t, seconds=61.0):
    """Move the trader's clock marks back, as if the next reconcile round came ``seconds`` later."""
    for c in list(t._checked_at):
        t._checked_at[c] -= seconds
    for miss in t._missing.values():
        miss["last_at"] -= seconds


def reconcile_twice(t):
    """A position the venue no longer shows is booked closed only on the second read, a
    round later, that misses it (``trader.MISS_CONFIRM_READS``)."""
    t.reconcile()
    later(t)
    t.reconcile()


def _closes(pos, *closes):
    """Closed 1h bars from the entry bar on, closing at ``closes``."""
    start = exits.entry_bar_ts(pos["opened_at"] * 1000, "1h")
    return [{"ts": start + k * H, "open": c, "high": c, "low": c, "close": c, "volume": 1.0}
            for k, c in enumerate(closes)]


def test_live_moves_the_stop_at_the_venue_and_records_it(live):
    pos = _open_long(live)
    assert live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_500.0), "1h", RULES) == []
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_500.0, 60_700.0), "1h", RULES)
    assert ev["event"] == "stop_moved" and ev["stop_from"] == 59_400.0 and ev["stop_to"] == 60_400.0
    assert fake.BOOK["moves"] == [("BTCUSDT", "long", 60_400.0, "s1")]
    assert ("stop", "BTCUSDT", 60_400.0) in fake.BOOK["orders"]
    held = live.positions()["test:BTCUSDT"]
    assert held["stop"] == 60_400.0 and held["trailed"] and held["initial_stop"] == 59_400.0
    assert held["stop_order_id"] == "s2" and held["best"] == 60_700.0


def test_live_never_loosens_and_a_restart_keeps_the_moved_stop(live):
    pos = _open_long(live)
    live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0), "1h", RULES)
    assert live.positions()["test:BTCUSDT"]["stop"] == 60_400.0
    again = trader.Trader(state.load_config())      # a restart: only positions.json survives
    # the window no longer holds the best close, and price has come back: nothing loosens
    assert again.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_450.0, 60_450.0)[1:], "1h", RULES) == []
    assert again.positions()["test:BTCUSDT"]["stop"] == 60_400.0
    assert len(fake.BOOK["moves"]) == 1


def test_live_move_that_fails_keeps_the_old_stop_and_retries_next_bar(live):
    pos = _open_long(live)
    fake.BOOK["fail_move_stop"] = True
    bars = _closes(pos, 60_700.0)
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", bars, "1h", RULES)
    assert ev["event"] == "failed" and ev["action"] == "move_stop" and ev["stop"] == 59_400.0
    assert live.positions()["test:BTCUSDT"]["stop"] == 59_400.0
    assert ("stop", "BTCUSDT", 59_400.0) in fake.BOOK["orders"]
    assert trader.journal(1)[0]["event"] == "failed"
    assert live.manage_exits("s1", "BTCUSDT", "test", bars, "1h", RULES) == []   # same bar: not again
    fake.BOOK["fail_move_stop"] = False
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0, 60_650.0), "1h", RULES)
    assert ev["event"] == "stop_moved" and live.positions()["test:BTCUSDT"]["stop"] == 60_400.0


def test_a_stop_hit_after_trailing_is_labelled_trailing_stop(live):
    pos = _open_long(live)
    live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0), "1h", RULES)
    fake.BOOK["positions"].pop("BTCUSDT")           # the venue's stop fired
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 60_400.0, "qty": pos["qty"], "fee": 0.0}
    reconcile_twice(live)
    closed = next(e for e in trader.journal(10) if e["event"] == "closed")
    assert closed["reason"] == "trailing stop hit at the exchange"


def test_an_untrailed_stop_is_still_a_plain_stop_loss(live):
    pos = _open_long(live)
    fake.BOOK["positions"].pop("BTCUSDT")
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 59_400.0, "qty": pos["qty"], "fee": 0.0}
    reconcile_twice(live)
    assert next(e for e in trader.journal(10) if e["event"] == "closed")["reason"] == "stop-loss hit at the exchange"


def test_a_trailed_stop_near_the_entry_is_judged_on_the_distance_at_entry():
    # 1R at entry is 600. The stop was trailed to 60,050 and filled 50 worse, at 60,000. Near
    # the stop by the distance at entry (0.25 R = 150), so it is the trailing stop, not a guess.
    pos = {"side": "long", "entry": 60_000.0, "stop": 60_050.0, "initial_stop": 59_400.0,
           "target": None, "trailed": True}
    words, fields = trader._close_reason(pos, None, 60_000.0)
    assert fields == {"close_reason": "trailing_stop", "reason_estimated": True}
    assert words == "trailing stop hit at the exchange"
    # Far from the trailed stop on the loss side: no label is guessed.
    assert trader._close_reason(pos, None, 59_700.0)[1]["close_reason"] is None


def test_a_venue_that_cannot_move_a_stop_is_skipped_once_with_a_reason(live, monkeypatch):
    pos = _open_long(live)
    monkeypatch.setattr(fake.FakeAdapter, "move_stop", adapters.BaseAdapter.move_stop)
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0), "1h", RULES)
    assert ev["event"] == "skipped" and "cannot move a stop" in ev["reason"]
    assert live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0, 60_800.0), "1h", RULES) == []
    assert live.positions()["test:BTCUSDT"]["stop"] == 59_400.0


def test_the_time_limit_wins_over_a_trail_on_the_same_bar(live):
    pos = _open_long(live)
    (ev,) = live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0), "1h",
                              {**RULES, "time_limit": 1})
    assert ev["event"] == "closed" and ev["reason"] == "time limit"
    assert "moves" not in fake.BOOK


# ------------------------------------------------------------------ the trade switch

def test_a_trailing_strategy_is_refused_on_a_venue_that_cannot_move_a_stop(strategy_factory):
    s = long_strategy(strategy_factory)
    deployments.send_to_paper(s.name, "BTCUSDT")
    state.write_json(trader.CONNECTIONS, {"phx": {"kind": "phoenix"}, "fk": {"kind": "fake"}})
    assert adapters.can_move_stop({"kind": "phoenix"}) is False
    with pytest.raises(ValueError, match="cannot move a stop"):
        deployments.go_live(s.name, "BTCUSDT", "phx")
    assert deployments.go_live(s.name, "BTCUSDT", "fk")["venue"] == "fk"


def test_a_strategy_without_a_trail_goes_live_anywhere(strategy_factory):
    s = long_strategy(strategy_factory, front="", name="no-trail")
    deployments.send_to_paper(s.name, "BTCUSDT")
    state.write_json(trader.CONNECTIONS, {"phx": {"kind": "phoenix"}})
    assert deployments.go_live(s.name, "BTCUSDT", "phx")["venue"] == "phx"


def test_which_venues_can_move_a_stop():
    assert adapters.can_move_stop({"kind": "fortell"})
    assert adapters.can_move_stop({"kind": "ccxt", "exchange": "binanceusdm"})
    assert adapters.can_move_stop({"kind": "fake"})
    for kind in ("phoenix", "pacifica", "imperial", "bullet", "jupiter_perps"):
        assert not adapters.can_move_stop({"kind": kind}), kind


# ------------------------------------------------------------------ the venues

def test_fortell_moves_the_active_stop_in_one_set_call(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "placeholder"})
    sent, stop = [], {"orderId": "sl-7"}

    def fake_call(method, path, params=None, body=None):
        if method == "POST":
            sent.append((path, dict(body or {})))
            a._account_cache = None          # as the real transport does after an order
        if path == "/perps/positions":
            return {"challenge": {"stopAndTakeOrders": [
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": stop["orderId"], "status": "active"}]}}
        return {"ok": True}

    monkeypatch.setattr(a, "_call", fake_call)
    res = a.move_stop("BTCUSDT", "long", 60_400.0, "whatever-the-engine-had")
    assert sent == [("/perps/protection", {"action": "set", "kind": "stop_loss", "marketId": "PHOENIX-PERP-BTC",
                                           "triggerPrice": 60_400.0, "orderId": "sl-7", "ledger": "challenge"})]
    assert res == {"stop_order_id": "sl-7", "warnings": []}


def test_fortell_with_no_stop_places_one_and_reports_a_missing_one_after(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "placeholder"})
    rows = []

    def fake_call(method, path, params=None, body=None):
        if method != "GET":
            a._account_cache = None          # as the real transport does after an order
        if path == "/perps/positions":
            return {"challenge": {"stopAndTakeOrders": list(rows)}}
        return {"ok": True}

    monkeypatch.setattr(a, "_call", fake_call)
    with pytest.raises(adapters.AdapterError, match="no stop-loss"):
        a.move_stop("BTCUSDT", "long", 60_400.0)     # nothing there before or after: say so
    rows.append({"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "new", "status": "active"})
    res = a.move_stop("BTCUSDT", "long", 60_400.0)
    assert res["stop_order_id"] == "new"


class _Ex:
    def __init__(self, cancel_fails=False):
        self.calls, self.cancel_fails = [], cancel_fails

    def amount_to_precision(self, u, a):
        return a

    def price_to_precision(self, u, p):
        return str(p)

    def create_order(self, *a):
        self.calls.append(("create",) + a)
        return {"id": "new-stop"}

    def cancel_order(self, oid, u, params=None):
        self.calls.append(("cancel", oid, params))
        if self.cancel_fails:
            raise RuntimeError("not found")


def _ccxt(monkeypatch, ex):
    a = ccxt_connector.CCXTAdapter.__new__(ccxt_connector.CCXTAdapter)
    a.ex, a.label = ex, "Test exchange"
    monkeypatch.setattr(a, "_market", lambda s: {"symbol": "BTC/USDT:USDT", "contractSize": 1})
    monkeypatch.setattr(a, "position", lambda s: {"side": "long", "qty": 0.5})
    return a


def test_ccxt_places_the_new_stop_before_cancelling_the_old(monkeypatch):
    ex = _Ex()
    res = _ccxt(monkeypatch, ex).move_stop("BTCUSDT", "long", 60_400.0, "old-stop")
    assert ex.calls[0][0] == "create" and ex.calls[0][2:5] == ("market", "sell", 0.5)
    assert ex.calls[0][6] == {"stopLossPrice": "60400.0", "reduceOnly": True}
    assert ex.calls[1] == ("cancel", "old-stop", {})
    assert res == {"stop_order_id": "new-stop", "warnings": []}


def test_ccxt_an_old_stop_that_will_not_cancel_is_a_warning_not_a_failure(monkeypatch):
    ex = _Ex(cancel_fails=True)
    res = _ccxt(monkeypatch, ex).move_stop("BTCUSDT", "long", 60_400.0, "old-stop")
    assert res["stop_order_id"] == "new-stop" and "could not be cancelled" in res["warnings"][0]


def test_ccxt_a_refused_new_stop_changes_nothing(monkeypatch):
    ex = _Ex()
    ex.create_order = lambda *a: (_ for _ in ()).throw(RuntimeError("rejected"))
    with pytest.raises(adapters.AdapterError, match="rejected"):
        _ccxt(monkeypatch, ex).move_stop("BTCUSDT", "long", 60_400.0, "old-stop")
    assert ex.calls == []                            # the old stop was never touched


def test_the_strategy_page_lists_a_moved_stop(live, strategy_factory):
    from dashboard import strategy_page
    long_strategy(strategy_factory, name="s1")
    pos = _open_long(live)
    live.manage_exits("s1", "BTCUSDT", "test", _closes(pos, 60_700.0), "1h", RULES)
    act = strategy_page._activity("s1")
    assert act[0]["event"] == "stop_moved" and act[0]["stop_to"] == 60_400.0
