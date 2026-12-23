"""One torn line in the trade journal (a crash while it was written) must not stop every
entry check, and must not let the daily loss or the orders per hour count less than happened.

* Unreadable lines are skipped and counted, and reported once (not on every check, and not
  again after a restart for the same lines).
* A torn line that may be from today could be a closed trade: its loss is still counted by
  the account's own movement today; when that is not known, entries are refused.
* A torn line that may be from the last hour counts as one order.
* An append after a torn last line starts a new line, so a good entry is never glued onto it.
Fakes only, no network."""
import threading
import time

import pytest

from dashboard import secrets, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}
TORN = '{"at": 1766400000, "event": "closed", "pnl": -15'


@pytest.fixture
def t(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 3_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def _sig(symbol="BTCUSDT", strategy="s1"):
    px = fake.BOOK["prices"][symbol]
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", (int(time.time()) - 30) * 1000,
                        "long", px, px * 0.99, px * 1.02, "test")


def _tear(newline=True):
    with open(state.home() / trader.JOURNAL, "a") as f:
        f.write(TORN + ("\n" if newline else ""))


def _set(t, key, value):
    state.set_limit(key, value)
    t.cfg["limits"][key] = value


def _events(name):
    return [e for e in trader.journal(10_000) if e["event"] == name]


def test_a_torn_line_is_skipped_not_fatal(t):
    _tear()
    trader._journal("connection_added", connection="x")
    assert [e["event"] for e in trader.journal()][:1] == ["connection_added"]
    assert t.handle_signal(_sig(), AUTO, RISK)["event"] == "opened"


def test_it_is_reported_once_and_not_again_after_a_restart(t):
    _tear()
    t.handle_signal(_sig(), AUTO, RISK)
    t.handle_signal(_sig("ETHUSDT", "s2"), AUTO, RISK)
    assert len(_events("journal_unreadable")) == 1
    t2 = trader.Trader(state.load_config())
    t2._ctx("test")
    assert len(_events("journal_unreadable")) == 1
    _tear()
    t2._ctx("test")
    rep = _events("journal_unreadable")
    assert len(rep) == 2 and rep[0]["count"] == 2 and "could not be read" in rep[0]["message"]


def test_the_daily_loss_still_counts_a_loss_whose_line_was_torn(t):
    _set(t, "max_daily_loss_usd", 100.0)
    t._ctx("test")                                    # the day's first reading: $10,000
    fake.BOOK["balance"] = 9_850                      # a $150 loss, its "closed" line torn
    _tear()
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and any("today's loss $150.00" in r for r in ev["reasons"])


def test_entries_stop_when_a_torn_line_of_today_cannot_be_counted_from_the_account(t, monkeypatch):
    _tear()
    state.write_json(trader.DAY_EQUITY, {})           # no reading of the account yet today
    real = t.account_state
    # the account's balance cannot be read for the entry check (sizing reads it on its own)
    monkeypatch.setattr(t, "account_state", lambda c: {**real(c), "equity": None, "account_loss": None})
    ev = t.handle_signal(_sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("trade journal cannot be read" in r for r in ev["reasons"])


def test_a_torn_line_from_the_last_hour_counts_as_an_order(t):
    _set(t, "max_orders_per_hour", 2)
    assert t.handle_signal(_sig(), AUTO, RISK)["event"] == "opened"
    _tear()
    ev = t.handle_signal(_sig("ETHUSDT", "s2"), AUTO, RISK)
    assert ev["event"] == "rejected" and t._ctx("test")["orders_last_hour"] == 2


def test_a_torn_line_from_an_earlier_day_counts_for_nothing_today(t):
    _set(t, "max_orders_per_hour", 1)
    p = state.home() / trader.JOURNAL
    p.write_text(TORN + "\n" + '{"at": 1000, "event": "connection_added"}\n')
    ctx = t._ctx("test")
    assert ctx["orders_last_hour"] == 0 and not ctx["pnl_today_uncounted"]
    assert t.today()["unreadable"] == 0
    assert t.handle_signal(_sig(), AUTO, RISK)["event"] == "opened"


def test_an_append_after_a_torn_last_line_starts_a_new_line(t):
    _tear(newline=False)
    trader._journal("kill_switch", on=False)
    rows, torn = trader._journal_rows()
    assert rows[-1]["event"] == "kill_switch" and len(torn) == 1


def test_appends_from_many_threads_never_tear(t):
    def burst(n):
        for i in range(200):
            trader._journal("note", who=n, i=i, pad="x" * 3000)
    threads = [threading.Thread(target=burst, args=(n,)) for n in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    rows, torn = trader._journal_rows()
    assert not torn and sum(1 for r in rows if r["event"] == "note") == 800
