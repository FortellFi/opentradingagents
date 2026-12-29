"""Between working out a signal and sending its entry the user may switch the strategy to Off or Ask,
switch its version or drop it. What they chose last wins, for every entry. An exit always goes through."""
import json
import time

import pytest
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - fixtures

from dashboard import dashboard as dash, deployments, state, trader
from dashboard.adapters import fake

DURING = "while the signal was worked out, so nothing was sent"
AUTO = {"connection": "test", "mode": "auto", "deployed": True}


def row(approval="auto", fingerprint="v1", **more):
    state.write_json("deployments.json", [{"strategy": "s1", "symbol": "BTCUSDT", "mode": "live", "venue": "test", "account": None,
                                           "approval": approval, "since": 1, "fingerprint": fingerprint, **more}])


def signal(*a, **k):
    return {**sig(*a, **k), "fingerprint": "v1"}


def opened():
    return [o for o in fake.BOOK["orders"] if o[0] == "open"]


def broken():
    (state.home() / "deployments.json").write_text("{ broken")


CHANGES = [
    (lambda: row("off"), f"the setting of this strategy changed from Auto to Off {DURING}"),
    (lambda: row("ask"), f"the setting of this strategy changed from Auto to Ask {DURING}"),
    (lambda: row(fingerprint="v2"), f"the strategy changed to another version {DURING}"),
    (lambda: state.write_json("deployments.json", []), f"the strategy was removed from this connection {DURING}"),
    (broken, "could not be read again before the entry"),
]


@pytest.mark.parametrize("change, says", CHANGES)
def test_what_the_user_changed_since_the_signal_stops_the_entry(t, change, says):  # noqa: F811
    row()
    s = signal()
    change()
    ev = t.handle_signal(s, dict(AUTO), RISK)
    assert ev["event"] == "skipped" and says in ev["reason"] and "nothing was sent" in ev["reason"]
    assert opened() == [] and t.positions() == {} and trader.journal()[0]["reason"] == ev["reason"]


@pytest.mark.parametrize("change, says", CHANGES)
def test_a_reversal_still_closes_and_only_its_entry_is_held_back(t, change, says):  # noqa: F811
    row()
    t.handle_signal(signal(bar_ts=(int(time.time()) - 90) * 1000), dict(AUTO), RISK)
    assert t.positions()["test:BTCUSDT"]["side"] == "long" and len(opened()) == 1
    s = signal("short", stop=60_600.0, target=58_800.0)
    change()
    ev = t.handle_signal(s, dict(AUTO), RISK)
    assert ev["event"] == "skipped" and says in ev["reason"]
    assert t.positions() == {} and len(opened()) == 1
    said = [e["event"] for e in trader.journal(5)]      # an unreadable file is also reported by the switch-off rule
    assert said[0] == "skipped" and "closed" in said[1:3]


@pytest.mark.parametrize("change, says", CHANGES)
def test_an_exit_is_never_held_back(t, change, says):  # noqa: F811
    row()
    t.handle_signal(signal(), dict(AUTO), RISK)
    change()
    assert t.handle_signal(signal("flat", stop=None, target=None), dict(AUTO), RISK)["event"] == "closed"
    assert t.positions() == {}


def test_nothing_changed_enters_as_before(t):  # noqa: F811
    row()
    assert t.handle_signal(signal(), dict(AUTO), RISK)["event"] == "opened" and len(opened()) == 1


@pytest.mark.parametrize("now", ["ask", "auto"])
def test_ask_asks_and_a_change_to_auto_meanwhile_still_asks(t, now):  # noqa: F811
    row(now)
    t.handle_signal(signal(), {**AUTO, "mode": "ask"}, RISK)
    assert opened() == [] and [a["status"] for a in t.approvals()] == ["pending"]


def test_ask_changed_to_off_asks_nothing(t):  # noqa: F811
    row("off")
    ev = t.handle_signal(signal(), {**AUTO, "mode": "ask"}, RISK)
    assert ev["event"] == "skipped" and "changed from Ask to Off" in ev["reason"] and t.approvals() == []


def test_a_row_that_follows_its_files_acts_on_any_version(t):  # noqa: F811
    row(fingerprint="v2")
    assert t.handle_signal({**signal(), "any_version": True}, dict(AUTO), RISK)["event"] == "opened"


def test_the_trader_driven_directly_has_no_setting_to_read(t):  # noqa: F811
    assert t.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)["event"] == "opened"


def test_switched_off_while_the_entry_waits_for_the_engine(t, strategy_factory, monkeypatch):  # noqa: F811
    """The whole way from the live loop: the entry waits behind another action, the user presses Off."""
    s = strategy_factory(name="s1")
    row(fingerprint=None)
    live = dash.Live(state.load_config())
    live.trader = t
    told = []
    monkeypatch.setattr(live, "snapshot", lambda: told.append(1) or {})
    bar = {"bar_ts": (int(time.time()) - 30) * 1000, "symbol": "BTCUSDT", "action": "long", "price": 60_000.0,
           "stop": 59_400.0, "target": 61_200.0, "reason": "x"}
    with t.lock:
        live._run_signal(s, "test", "auto", bar)
        time.sleep(0.3)
        assert opened() == [] and told == []
        items = json.loads((state.home() / "deployments.json").read_text())
        state.write_json("deployments.json", [{**d, "approval": "off"} for d in items])
    end = time.time() + 10
    while not told and time.time() < end:
        time.sleep(0.02)
    assert opened() == [] and "changed from Auto to Off" in trader.journal()[0]["reason"]
    assert deployments.load()[0]["approval"] == "off"
