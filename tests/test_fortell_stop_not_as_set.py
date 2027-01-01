"""A stop-loss listed on the market is only ours when it protects what was meant: its trigger, its
side and the size it covers. A wrong one is said the way a missing one is. What the venue does not
say is never held against it. A fake Fortell only."""
import time

import pytest

from dashboard import accounts, secrets, signals, state, trader
from dashboard.adapters import fake, fortell

MKT = {"marketId": "PHOENIX-PERP-BTC", "symbol": "BTC", "maxLeverage": 5, "markUsd": 100.0, "lotUsd": 0.01,
       "minOrderUsd": 1.0, "tradable": True, "takerFeeBps": 3.5}
OWN = {"side": "long", "entry": 100.0, "stop": 93.0, "initial_stop": 93.0, "qty": 1.0}

#: A stop row as Fortell really sends it: only the trigger in USD, the rest empty.
REAL = {"kind": "stop_loss", "status": "active", "triggerUsd": 93.0, "triggerPrice": None, "side": None,
        "sizeBase": None, "baseQty": None, "sizeLots": None}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """A sleep moves the clock; nothing waits. No keychain."""
    now, store = [time.time()], {}
    monkeypatch.setattr(time, "time", lambda: now[0])
    monkeypatch.setattr(time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


class Venue:
    """One account. ``rows`` turns the stop that was sent into the rows the account lists."""
    def __init__(self, rows, mark=100.0):
        self.rows, self.mark, self.pos, self.stop, self.posts, self.gets = rows, mark, None, None, [], 0

    def __call__(self, method, path, params=None, body=None):
        if method == "POST":
            self.posts.append(path)
            if path == "/perps/open":
                self.stop = body["stopLoss"]
                self.hold(body["side"], body["baseQty"])
                return {"orderId": "o1"}
            if path == "/perps/close":
                self.pos = None
                return {"orderId": "c1", "exitUsd": self.mark}
            return {"ok": True}
        self.gets += 1
        return {"challenge": {"accountId": "EV-1", "equityUsd": 1000.0, "marginInUseUsd": 0.0,
                              "positions": [self.pos] if self.pos else [],
                              "stopAndTakeOrders": [{"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss",
                                                     "status": "active", "orderId": "s1", **r}
                                                    for r in (self.rows(self.stop) if self.pos else [])]}}

    def hold(self, side, qty):
        d = 1 if side == "long" else -1
        self.pos = {"marketId": "PHOENIX-PERP-BTC", "side": side, "entryUsd": 100.0, "baseQty": qty,
                    "unrealizedPnlUsd": d * (self.mark - 100.0) * qty, "openTag": fortell.TAG}


def adapter(monkeypatch, venue):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda s: dict(MKT))
    monkeypatch.setattr(a, "_call", venue)
    return a


def read(monkeypatch, rows, own=None, mark=100.0):
    own = {**OWN, **(own or {})}
    v = Venue(lambda _: rows, mark)
    v.hold(own["side"], own["qty"])
    a = adapter(monkeypatch, v)
    assert a.protection_active("BTCUSDT") is bool(rows)
    got = a.stop_fault("BTCUSDT", own)
    assert v.gets == 1, "one account read answers all of it"
    return got


@pytest.mark.parametrize("rows, own, says", [
    ([{"triggerPrice": 80.0}], {}, "80"),                                        # too far away
    ([{"triggerPrice": 92.0}], {}, "92"),
    ([{**REAL, "triggerUsd": 80.0}], {}, "80"),
    ([{"triggerPrice": 120.0}], {"side": "short", "stop": 107.0, "initial_stop": 107.0}, "120"),
    ([{"triggerPrice": 107.0}], {}, "107"),                                      # a short's stop on a long
    ([{"triggerPrice": 93.0, "side": "buy"}], {}, "buy"),                        # buys: adds to a long
    ([{"triggerPrice": 93.0, "sizeBase": 0.5}], {}, "0.5"),                      # covers half of it
])
def test_a_stop_that_does_not_protect_the_position_is_no_stop(monkeypatch, rows, own, says):
    assert says in read(monkeypatch, rows, own)


@pytest.mark.parametrize("rows, own, mark", [
    ([REAL], {}, 100.0),                                                         # the real shape
    ([{"triggerPrice": 93.0}], {}, 100.0),
    ([{"triggerPrice": "93.0", "side": "sell", "sizeBase": "1.0"}], {}, 100.0),
    ([{"triggerPrice": 92.9}], {}, 100.0),                                       # the venue's rounding
    ([{"triggerPrice": 93.0, "sizeBase": 0.99}], {}, 100.0),
    ([{"triggerPrice": 97.0}], {}, 100.0),                                       # moved closer by hand
    ([{"triggerPrice": 107.0}], {}, 120.0),                                      # and into profit
    ([{"triggerPrice": 80.0}, {"triggerPrice": 93.0}], {}, 100.0),               # one of two is right
    ([{"triggerPrice": 93.0, "sizeBase": 0.5}, {"triggerPrice": 94.0, "sizeBase": 0.5}], {}, 100.0),
    ([{"triggerPrice": 93.0}], {}, 92.0),                                        # as set, about to fill
    ([{}], {}, 100.0),                                                           # it does not say
    ([{"triggerPrice": None, "side": None, "sizeBase": 0}], {}, 100.0),
    ([{"triggerPrice": float("nan")}], {}, 100.0),
    ([{"triggerPrice": 93.0, "side": "long"}], {}, 100.0),                       # of the position or the order?
    ([{"triggerPrice": 93.0, "side": "short"}], {}, 100.0),
    ([{"triggerPrice": 80.0}], {"stop": None, "initial_stop": None}, 100.0),     # nothing meant to compare with
    ([{"triggerPrice": 80.0}, {"kind": "stop_loss", "status": "pending"}], {}, 100.0),   # maybe ours on its way
])
def test_a_right_stop_or_one_that_cannot_be_compared_counts(monkeypatch, rows, own, mark):
    assert read(monkeypatch, rows, own, mark) is None


def test_none_listed_is_not_a_wrong_one(monkeypatch):
    assert read(monkeypatch, []) is None


def test_an_adapter_that_compares_nothing_is_as_before():
    fake.reset()
    assert fake.FakeAdapter({}, {}).stop_fault("BTCUSDT", OWN) is None


def engine(monkeypatch, venue):
    a = adapter(monkeypatch, venue)
    state.write_json(trader.CONNECTIONS, {"f": {"kind": "fortell", "leverage": 1.0, "margin_mode": "isolated",
                                                "baseline_equity": 1000.0, "testnet": True}})
    t = trader.Trader(state.load_config())
    t._adapters["f"] = a
    accounts.observe("f", {"id": "EV-1", "state": "active"}, 1000.0, conn=t.connections()["f"])
    t.apply_account_changes()
    return t


def enter(t):
    s = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000, "long", 100.0, 93.0,
                     None, "test")
    return t.handle_signal(s, {"connection": "f", "mode": "auto"}, {"risk_per_trade_pct": 1.0})


@pytest.mark.parametrize("off, said", [(20, True), (0, False)])
def test_an_entry_says_when_its_stop_is_not_the_one_sent(monkeypatch, off, said):
    v = Venue(lambda stop: [{**REAL, "triggerUsd": stop - off}])
    ev = enter(engine(monkeypatch, v))
    assert ev["event"] == "opened", ev
    assert any("not the one that was sent" in w and "73" in w for w in ev["warnings"]) is said
    assert "/perps/close" not in v.posts, "said, as a missing stop is; nothing closes"


def test_a_comparison_that_fails_never_loses_the_fill(monkeypatch):
    v = Venue(lambda stop: [{**REAL, "triggerUsd": stop}])
    t = engine(monkeypatch, v)
    monkeypatch.setattr(t.adapter("f"), "stop_fault", lambda *a: 1 / 0)
    assert enter(t)["event"] == "opened" and "f:BTCUSDT" in t.positions()


@pytest.mark.parametrize("rows, says, seen", [
    ([{"triggerUsd": 80.0}], "not the one that was set: it triggers at 80", False),
    ([{"triggerUsd": 93.0}], "", True),
    ([], "No stop-loss of it was found", False)])
def test_an_entry_confirmed_later_says_it_too(monkeypatch, rows, says, seen):
    v = Venue(lambda _: [{**REAL, **r} for r in rows])
    t = engine(monkeypatch, v)
    v.hold("long", 1.0)
    t._save_positions({"f:BTCUSDT": {**OWN, "connection": "f", "strategy": "s1", "symbol": "BTCUSDT",
                                     "order_id": "o1", "opened_at": int(time.time()) - 60, "target": None,
                                     "signal": "s1:BTCUSDT:1:enter_long", "provisional": {"since": 1}}})
    t.reconcile()
    ev = [e for e in trader.journal(50) if e["event"] == "open_confirmed"][0]
    assert says in ev["message"] and ev["stop_seen"] is seen
    assert seen is False or "stop-loss" not in ev["message"]
