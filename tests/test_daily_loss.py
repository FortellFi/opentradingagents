"""The daily loss limit counts what the account really lost today: fees, funding and open trades
as well as closed ones, measured from the start of the UTC day."""
import json

import pytest

from dashboard import adapters, risk, state, trader
from dashboard.adapters import fake
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - fixtures

DAY = 86_400
MIDNIGHT = 1_800_000_000 - 1_800_000_000 % DAY
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture
def clock(monkeypatch):
    now = [MIDNIGHT + 3600.0]
    monkeypatch.setattr(trader.time, "time", lambda: now[0])
    return now


def closed(pnl, connection="test"):
    trader._journal("closed", connection=connection, symbol="BTCUSDT", pnl=pnl)


def entry(t, clock, **kw):  # noqa: F811
    return t.handle_signal(sig(bar_ts=int(clock[0] - 30) * 1000, **kw), AUTO, RISK)


def test_an_open_loss_counts(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    fake.BOOK["balance"] = 9_690.0                 # nothing closed: an open trade is down $310
    ev = entry(t, clock)
    assert ev["event"] == "rejected"
    assert "today's loss $310.00 reached your daily max $300.00" in ev["reasons"][0]
    assert "open trades and fees included" in ev["reasons"][0]


def test_fees_count_on_top_of_closed_trades(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    closed(-280.0)
    fake.BOOK["balance"] = 9_695.0                 # the account paid $25 of fees the journal never saw
    assert t._ctx("test")["pnl_today"] == -305.0
    assert entry(t, clock)["event"] == "rejected"


def test_a_deposit_does_not_hide_closed_losses(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    closed(-320.0)
    fake.BOOK["balance"] = 12_000.0
    ctx = t._ctx("test")
    assert ctx["pnl_today"] == -320.0 and not ctx["pnl_today_from_account"]
    assert "moved money out" not in risk.check({"symbol": "BTCUSDT", "side": "long", "qty": 1, "price": 1.0,
                                                "stop": 0.9, "risk_usd": 0.1}, ctx, t.cfg)[0]


def test_an_open_gain_does_not_raise_the_limit(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    fake.BOOK["balance"] = 11_000.0
    assert t._ctx("test")["pnl_today"] == 0.0


def test_an_unreadable_account_falls_back_to_closed_trades(t, clock, monkeypatch):  # noqa: F811
    closed(-50.0)

    def down(self, symbol):
        raise adapters.AdapterError("503")
    monkeypatch.setattr(fake.FakeAdapter, "balance", down)
    t._reset_day("test", None)
    assert t._ctx("test")["pnl_today"] == -50.0


@pytest.mark.parametrize("bad", [None, 0, -5.0, float("nan"), float("inf"), "9000", True])
def test_a_bad_reading_is_never_the_start_of_a_day(t, clock, bad):  # noqa: F811
    t._reset_day("test", None)
    t._note_equity("test", bad)
    assert "test" not in t._day_rows()


def test_the_day_starts_from_the_reading_closest_to_midnight(t, clock):  # noqa: F811
    t._reset_day("test", None)
    t._note_equity("test", 10_000.0, MIDNIGHT - 1800)     # asleep from 23:30
    t._note_equity("test", 9_900.0, MIDNIGHT + 8 * 3600)  # to 08:00: the overnight loss is today's
    clock[0] = MIDNIGHT + 8 * 3600
    assert t.today()["pnl"] == -100.0
    t._reset_day("test", None)
    t._note_equity("test", 10_000.0, MIDNIGHT - 12 * 3600)  # yesterday noon is further away
    t._note_equity("test", 9_900.0, MIDNIGHT + 60)
    assert t.today()["pnl"] == 0.0


def test_a_new_day_starts_again(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    t._note_equity("test", 9_600.0, MIDNIGHT + DAY - 10)
    clock[0] = MIDNIGHT + DAY + 5
    t._note_equity("test", 9_600.0)
    assert t.today()["pnl"] == 0.0


def test_reconcile_keeps_the_reading_fresh(t, clock):  # noqa: F811
    state.set_limit("max_total_loss_usd", 5000)
    assert entry(t, clock)["event"] == "opened"
    clock[0] += 120
    fake.BOOK["balance"] = 9_900.0
    t.reconcile()
    assert t.today()["connections"]["test"] == {"pnl": -100.0, "closed": 0.0, "account": -100.0}


def test_re_measuring_the_account_starts_the_day_again_but_keeps_closed_losses(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    closed(-20.0)
    fake.BOOK["balance"] = 5_000.0                 # money moved out
    assert t._ctx("test")["pnl_today"] == -5_000.0
    t.rebaseline("test")
    assert t._ctx("test")["pnl_today"] == -20.0


def test_every_connection_counts(t, clock):  # noqa: F811
    t.add_connection("two", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t._note_equity("test", 10_000.0)
    t._note_equity("two", 9_800.0)                 # down $200 there
    fake.BOOK["balance"] = 9_880.0                 # and $120 here
    assert t._ctx("test")["pnl_today"] == -320.0
    t.remove_connection("two")
    assert t._ctx("test")["pnl_today"] == -120.0


def test_a_cut_off_file_falls_back_to_closed_trades(t, clock):  # noqa: F811
    closed(-30.0)
    (state.home() / trader.DAY_EQUITY).write_text('{"test": {"day"')
    assert t.today()["pnl"] == -30.0
    t._ctx("test")
    assert "test" in json.loads((state.home() / trader.DAY_EQUITY).read_text())


def test_the_status_read_shows_the_same_number(t, clock):  # noqa: F811
    t._note_equity("test", 10_000.0)
    fake.BOOK["balance"] = 9_950.0
    ctx = t._ctx("test")
    assert t.summary()["today"]["pnl"] == ctx["pnl_today"] == -50.0
