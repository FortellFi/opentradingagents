"""The room before a loss floor is worked out from the account's equity, which already holds the
gain or loss of every open trade. So an open trade uses up what it loses from the price NOW to its
stop, not from its entry. Offline: fake connections only."""
import pytest

from dashboard import practice, risk, secrets, state, trader
from dashboard.adapters import fake, fortell

POS = {"symbol": "BTCUSDT", "side": "long", "entry": 100.0, "stop": 93.0, "initial_stop": 93.0,
       "qty": 0.1, "connection": "eval", "strategy": "s1", "opened_at": 1}   # $0.70 to its stop
ORDER = {"symbol": "XUSDT", "side": "long", "qty": 1.0, "price": 100.0, "stop": 99.3, "risk_usd": 0.70}


class Api:
    """Fortell's account reply for one long or short, and how often it was asked."""
    def __init__(self, mark, side="long", entry=100.0, qty=0.1, start=100.0, room=None):
        self.mark, self.side, self.entry, self.qty, self.start, self.room = mark, side, entry, qty, start, room
        self.calls = []

    def __call__(self, method, path, params=None, body=None):
        assert method == "GET", "nothing is sent in these tests"
        self.calls.append(path)
        pnl = (self.mark - self.entry) * self.qty * (1 if self.side == "long" else -1)
        return {"challenge": {"equityUsd": self.start + pnl, "marginInUseUsd": 0.0, "lossRoomUsd": self.room,
                              "stopAndTakeOrders": [],
                              "positions": [{"marketId": "PHOENIX-PERP-BTC", "side": self.side, "openTag": fortell.TAG,
                                             "entryUsd": self.entry, "sizeUsd": self.mark * self.qty,
                                             "unrealizedPnlUsd": pnl}]}}


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))


def on_fortell(monkeypatch, api, floor=6.0, **pos):
    """A trader with one open trade on a fake Fortell account that began at $100."""
    state.set_limit("max_total_loss_usd", floor)
    state.set_limit("max_risk_per_trade_usd", 5.0)
    state.set_limit("max_daily_loss_usd", 50.0)
    t = trader.Trader(state.load_config())
    a = fortell.Adapter({"name": "eval"}, {"api_key": "fk_live_x"})
    monkeypatch.setattr(a, "_call", api)
    monkeypatch.setattr(t, "connections", lambda: {"eval": {"kind": "fortell", "baseline_equity": 100.0}})
    monkeypatch.setattr(t, "adapter", lambda name: a)
    t._save_positions({"eval:BTCUSDT": {**POS, **pos}})
    return t


def room_reasons(t):
    return [r for r in risk.check(ORDER, t._ctx("eval"), t.cfg) if "could lose" in r]


def test_an_open_gain_that_can_be_given_back_is_counted(monkeypatch):
    """The audit's case: $0.70 to the stop from the entry, $2 open gain. The equity holds the $2, so
    the stop costs the account $2.70 from here. The room is 1 + 2 = 3, and 2.70 + 0.70 do not fit."""
    t = on_fortell(monkeypatch, Api(mark=120.0), floor=1.0)
    ctx = t._ctx("eval")
    assert ctx["account_loss"] == pytest.approx(-2.0)
    assert ctx["account_open_risk_usd"] == pytest.approx(2.70)
    said = room_reasons(t)
    assert said and "open trades could lose $2.70 at their stops" in said[0]
    assert "$2.00 of it is open gain" in said[0]   # why it is not the $0.70 the page shows


def test_an_open_loss_is_not_counted_twice(monkeypatch):
    """$0.60 of the $0.70 is lost already and gone from the equity: $0.10 more can be lost."""
    t = on_fortell(monkeypatch, Api(mark=94.0), floor=1.6)
    ctx = t._ctx("eval")
    assert ctx["account_loss"] == pytest.approx(0.60)
    assert ctx["account_open_risk_usd"] == pytest.approx(0.10)
    # $1.00 left: 0.10, 0.14 for a late fill of a stop planned at 0.70, and 0.84 for the new trade
    assert room_reasons(t), "the allowance stays 20% of the planned risk, never 20% of the ten cents left"
    t = on_fortell(monkeypatch, Api(mark=94.0), floor=1.69)
    assert room_reasons(t) == []


@pytest.mark.parametrize("mark, want", [(80.0, 2.70), (106.0, 0.10)])
def test_a_short_is_measured_the_same_way(monkeypatch, mark, want):
    t = on_fortell(monkeypatch, Api(mark=mark, side="short"), side="short", stop=107.0, initial_stop=107.0)
    assert t._ctx("eval")["account_open_risk_usd"] == pytest.approx(want)


def test_a_stop_moved_past_the_entry_still_gives_back_the_rest(monkeypatch):
    """Entry 100, stop trailed to 110, price 120: $1 is locked in, $1 can still go."""
    t = on_fortell(monkeypatch, Api(mark=120.0), stop=110.0)
    assert t._ctx("eval")["account_open_risk_usd"] == pytest.approx(1.0)


def test_no_extra_venue_call(monkeypatch):
    api = Api(mark=120.0)
    t = on_fortell(monkeypatch, api)
    t._ctx("eval")
    assert api.calls == ["/perps/positions"]


def test_the_max_open_risk_and_the_page_keep_the_figure_from_the_entry(monkeypatch):
    """"Open risk" on the page and the user's own cap are what each trade was opened to risk."""
    t = on_fortell(monkeypatch, Api(mark=120.0))
    assert t._ctx("eval")["open_risk_usd"] == pytest.approx(0.70)
    assert t.summary()["exposure"]["open_risk_usd"] == pytest.approx(0.70)
    state.set_limit("max_open_risk_usd", 1.5)
    t._refresh_config()
    assert not [r for r in risk.check(ORDER, t._ctx("eval"), t.cfg) if "max open risk" in r]


def test_the_status_shows_the_figure_the_check_uses_and_the_one_from_the_entry(monkeypatch):
    f = on_fortell(monkeypatch, Api(mark=120.0)).floors()["eval"]
    assert f["open_risk_usd"] == pytest.approx(2.70) and f["open_risk_from_entry_usd"] == pytest.approx(0.70)
    assert f["open_risk_with_allowance_usd"] == pytest.approx(2.84)
    assert f["room_to_floor_usd"] == pytest.approx(8.0)
    assert f["new_risk_allowed_usd"] == pytest.approx((8.0 - 2.84) / 1.2, abs=0.01)


def test_the_size_settings_use_the_same_room(monkeypatch):
    t = on_fortell(monkeypatch, Api(mark=120.0))
    _, ctx, caps = t._room_now("eval", None, 100.0)
    assert ctx["account_open_risk_usd"] == pytest.approx(2.70)
    assert caps["the room left before your loss limit"] == pytest.approx((8.0 - 2.84) / 1.2 - 0.01, abs=0.01)


def test_a_practice_run_measures_the_same(monkeypatch):
    t = on_fortell(monkeypatch, Api(mark=120.0))
    ro = practice.ReadOnlyAdapter(t.adapter("eval"))
    assert t.practice_ctx("eval", ro)["account_open_risk_usd"] == pytest.approx(2.70)


# ------------------------------------------------------------------ no price from the same read

@pytest.fixture
def other():
    """A venue whose adapter keeps no account read: only what the last position check saw is known."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 100.0})
    t = trader.Trader(state.load_config())
    t.add_connection("eval", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t._save_positions({"eval:BTCUSDT": dict(POS)})
    return t


def seen(t, pnl, **extra):
    t._live["eval:BTCUSDT"] = {"side": "long", "qty": 0.1, "entry": 100.0, "unrealized_pnl": pnl, **extra}


def test_without_any_price_the_risk_from_the_entry_counts(other):
    assert other._ctx("eval")["account_open_risk_usd"] == pytest.approx(0.70)


@pytest.mark.parametrize("pnl, want", [(2.0, 2.70), (-0.6, 0.70), (None, 0.70), (float("nan"), 0.70)])
def test_an_older_price_only_makes_it_stricter(other, pnl, want):
    seen(other, pnl)
    assert other._ctx("eval")["account_open_risk_usd"] == pytest.approx(want)


def test_a_part_added_by_hand_does_not_inflate_ours(other):
    """The venue's P&L is of the whole position; ours is measured from the price it gives."""
    seen(other, 20.0, qty=1.0)
    assert other._ctx("eval")["account_open_risk_usd"] == pytest.approx(2.70)


def test_a_trade_without_a_stop_stays_unmeasured(monkeypatch):
    t = on_fortell(monkeypatch, Api(mark=120.0), unprotected=True)
    assert t._ctx("eval")["account_open_risk_unmeasured"] == ["BTCUSDT"]
    assert any("cannot be measured" in r for r in risk.check(ORDER, t._ctx("eval"), t.cfg))
