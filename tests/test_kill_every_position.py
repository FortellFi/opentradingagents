"""The kill switch closes what it can. One connection that cannot be reached (keys missing, venue
down, an error nobody planned for) must never leave the positions on the others open, and a
position that could not be closed is reported as still open and tried again."""
from pathlib import Path

import pytest

from dashboard import adapters, secrets, state, trader
from dashboard.adapters import fake
from test_close_retry import Clock, events
from test_trader import RISK, no_keychain, sig  # noqa: F401 - the keychain fixture

AUTO = {"mode": "auto"}


@pytest.fixture
def two(no_keychain):  # noqa: F811
    """A position on "first" (closed first) and one on "second"."""
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 60_000.0})
    t = trader.Trader(state.load_config())
    for name in ("first", "second"):
        t.add_connection(name, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    t.handle_signal(sig(), {"connection": "first", **AUTO}, RISK)
    t.handle_signal(sig(symbol="ETHUSDT"), {"connection": "second", **AUTO}, RISK)
    assert list(t.positions()) == ["first:BTCUSDT", "second:ETHUSDT"]
    return t


def test_missing_keys_on_one_connection_do_not_keep_the_other_open(two, no_keychain):  # noqa: F811
    no_keychain.pop("first")          # the keychain no longer has its keys
    two._adapters.clear()             # as after a restart
    res = two.kill(True)
    assert [e["symbol"] for e in res["closed"]] == ["ETHUSDT"]
    assert [e["symbol"] for e in res["failed"]] == ["BTCUSDT"]
    assert "missing from the keychain" in res["failed"][0]["error"]
    assert list(two.positions()) == ["first:BTCUSDT"]
    assert two.positions()["first:BTCUSDT"]["pending_close"]["reason"] == "kill switch"


@pytest.mark.parametrize("err", [OSError("no route to host"), ValueError("bad reply"), KeyError("x"),
                                 adapters.AdapterError("503")])
def test_any_error_on_one_position_leaves_the_rest_closing(two, monkeypatch, err):
    real = fake.FakeAdapter.close

    def close(self, symbol):
        if symbol == "BTCUSDT":
            raise err
        return real(self, symbol)
    monkeypatch.setattr(fake.FakeAdapter, "close", close)
    res = two.kill(True)
    assert [e["symbol"] for e in res["closed"]] == ["ETHUSDT"] and len(res["failed"]) == 1
    assert two.kill_on()


def test_the_position_left_open_is_closed_once_the_connection_is_back(two, no_keychain, monkeypatch):  # noqa: F811
    keys = no_keychain.pop("first")
    two._adapters.clear()
    clock = Clock(monkeypatch)
    two.kill(True)
    clock.advance(trader.CLOSE_RETRY_DELAYS[0])
    two.reconcile()                   # still broken: the round carries on, the position stays on the books
    assert "first:BTCUSDT" in two.positions()
    no_keychain["first"] = keys
    clock.advance(trader.CLOSE_RETRY_SLOW)
    two.reconcile()
    assert two.positions() == {}
    assert [e["reason"] for e in events("closed")] == ["kill switch"] * 2


def test_a_waiting_approval_that_cannot_be_skipped_does_not_stop_the_closes(two, monkeypatch):
    def broken(*a, **k):
        raise ValueError("approvals.json is cut off")
    monkeypatch.setattr(two, "approvals", broken)
    res = two.kill(True)
    assert len(res["closed"]) == 2 and two.positions() == {}


def test_the_page_is_told_how_many_did_not_close(two, no_keychain):  # noqa: F811
    seen = []
    two.publish = lambda kind, e: seen.append(e)
    no_keychain.pop("first")
    two._adapters.clear()
    two.kill(True)
    assert seen[-1] == {"event": "kill_switch", "on": True, "closed": 1, "failed": 1}


def test_the_stop_notice_names_what_is_still_open():
    js = (Path(__file__).parent.parent / "dashboard" / "static" / "trading.js").read_text()
    body = js[js.index("export async function setKill"):js.index("export function confirmKill")]
    assert "still open" in body and "j.failed" in body
