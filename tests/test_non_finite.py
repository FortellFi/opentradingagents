"""A number that is not a number (NaN, infinity) never switches a limit off: risk.check refuses
the entry, and today's loss and a booked close never carry one."""
import time

import pytest

from dashboard import risk, signals, state, trader
from dashboard.adapters import AdapterError, fake

NAN, INF = float("nan"), float("inf")
LIM = {"max_risk_per_trade_usd": 100.0, "max_notional_usd": 5000.0, "max_open_positions": 2,
       "max_daily_loss_usd": 300.0, "max_total_loss_usd": 1000.0, "max_orders_per_hour": 40}
OK = {"symbol": "BTCUSDT", "side": "long", "qty": 1.0, "price": 100.0, "stop": 98.0, "risk_usd": 2.0}
CTX = {"account_loss": 0.0, "pnl_today": 0.0}


def test_a_good_order_passes():
    assert risk.check(OK, CTX, {"limits": LIM}) == []


@pytest.mark.parametrize("field", ["qty", "price", "risk_usd", "stop"])
def test_an_order_number_that_is_not_a_number_is_refused(field):
    out = risk.check(dict(OK, **{field: NAN}), CTX, {"limits": LIM})
    assert out and any("not a number" in r for r in out)


@pytest.mark.parametrize("field", ["pnl_today", "account_loss", "venue_loss_room", "open_risk_usd"])
def test_an_account_number_that_is_not_a_number_is_refused(field):
    out = risk.check(OK, dict(CTX, **{field: NAN}), {"limits": LIM})
    assert out and any(field in r for r in out)


@pytest.mark.parametrize("key", ["max_risk_per_trade_usd", "max_notional_usd", "max_daily_loss_usd",
                                 "max_total_loss_usd", "max_open_positions", "max_orders_per_hour"])
@pytest.mark.parametrize("bad", [NAN, INF, "lots"])
def test_a_limit_that_is_not_a_finite_number_refuses_entries(key, bad):
    out = risk.check(OK, CTX, {"limits": dict(LIM, **{key: bad})})
    assert out and any("not a number" in r for r in out)


def test_an_infinite_exposure_limit_is_refused():
    with pytest.raises(ValueError):
        risk.validate_limit("max_open_risk_usd", INF)


def test_the_kill_switch_still_shows_beside_a_bad_number():
    out = risk.check(dict(OK, qty=NAN), dict(CTX, kill=True), {"limits": LIM})
    assert out[0] == "the kill switch is on" and len(out) > 1


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k"})
    return tr


def test_one_nan_close_today_does_not_switch_the_daily_limit_off(t):
    trader._journal("closed", connection="test", symbol="BTCUSDT", pnl=-400.0)
    assert t.today()["pnl"] == -400.0
    for conn in ("test", "other"):   # beside the loss, and on a connection of its own
        trader._journal("closed", connection=conn, symbol="ETHUSDT", pnl=NAN)
    today = t.today()
    assert today["pnl"] == -400.0
    out = risk.check(OK, dict(CTX, pnl_today=today["pnl"]), {"limits": LIM})
    assert any("daily max" in r for r in out)


def test_a_close_is_never_booked_with_a_nan_price(t):
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": NAN, "qty": 0.1, "fee": NAN, "pnl": NAN}
    pos = {"connection": "test", "strategy": "s1", "symbol": "BTCUSDT", "side": "long", "qty": 0.1,
           "entry": 60_000.0, "stop": 59_000.0, "target": None, "order_id": "o1", "opened_at": 1}
    state.write_json(trader.POSITIONS, {"test:BTCUSDT": pos})
    ev = t._finalize_close("test:BTCUSDT", pos, None, None)
    assert ev["estimated"] is True and ev["exit"] == 60_000.0 and ev["pnl"] == 0.0


def _write_limits(**over):
    txt = state.config_path().read_text()
    for k, v in over.items():
        txt += f"  {k}: {v}\n"
    state.config_path().write_text(txt)


@pytest.mark.parametrize("key", ["max_risk_per_trade_usd", "max_notional_usd", "max_daily_loss_usd",
                                 "max_total_loss_usd"])
def test_a_hand_written_nan_limit_in_config_yaml_refuses_the_entry(t, key):
    _write_limits(**{key: ".nan"})
    sig = signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                       "long", 60_000.0, 59_400.0, 61_200.0, "test")
    ev = t.handle_signal(sig, {"connection": "test", "mode": "auto"}, {"risk_per_trade_pct": 1.0})
    assert ev["event"] == "rejected"
    assert any(key in r and "not a number" in r for r in ev["reasons"])
    assert fake.BOOK["orders"] == []


def _signal():
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - 30) * 1000,
                        "long", 60_000.0, 59_400.0, 61_200.0, "test")


def _enter(t):
    return t.handle_signal(_signal(), {"connection": "test", "mode": "auto"}, {"risk_per_trade_pct": 1.0})


@pytest.mark.parametrize("what", ["price", "balance", "free_margin", "max_notional"])
def test_a_sizing_number_that_is_nan_places_nothing_and_says_which(t, what, monkeypatch):
    monkeypatch.setattr(type(t.adapter("test")), what, lambda self, *a: NAN)
    with pytest.raises(AdapterError, match="not a number"):   # journalled as failed, like a read that fails
        _enter(t)
    assert fake.BOOK["orders"] == []


def test_a_loss_room_that_is_nan_refuses_the_entry(t, monkeypatch):
    monkeypatch.setattr(type(t.adapter("test")), "loss_room", lambda self: NAN)
    ev = _enter(t)
    assert ev["event"] == "rejected" and any("venue_loss_room" in r for r in ev["reasons"])
    assert fake.BOOK["orders"] == []


@pytest.mark.parametrize("key", ["max_risk_per_trade_usd", "max_notional_usd"])
def test_a_limit_read_as_text_refuses_the_entry_by_name(t, key):
    """Without PyYAML the small config reader keeps ``.nan`` as text."""
    _write_limits(**{key: "lots"})
    ev = _enter(t)
    assert ev["event"] == "rejected" and any(key in r and "not a number" in r for r in ev["reasons"])
    assert fake.BOOK["orders"] == []
