"""The "stop new trades" switch: open nothing new, but keep every open position running.

It must block EVERY route to a new order (auto, ask, approving a pending request, a retry after a
missed fill) and a flip, while never touching exits, stops, the kill switch or the loss floor. It
lives in its own file so the CLI and the dashboard (separate processes) read the same state, a
corrupt file fails safe to ON, and an end time lets entries resume by themselves.
"""
import ast
import contextlib
import io
import time
from pathlib import Path

import pytest

from dashboard import adapters, cli, state, trader
from dashboard.adapters import fake
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - imported fixtures

AUTO = {"connection": "test", "mode": "auto"}
ASK = {"connection": "test", "mode": "ask"}


def _journal_events(event):
    return [e for e in trader.journal() if e["event"] == event]


# -------------------------------------------------- every route to a new order is blocked

def test_auto_entry_is_blocked_and_journalled_rejected(t):  # noqa: F811
    t.set_stop_entries(True)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("new trades are stopped" in r for r in ev["reasons"])
    assert fake.BOOK["orders"] == [] and t.positions() == {}


def test_ask_entry_makes_no_approval_while_stopped(t):  # noqa: F811
    t.set_stop_entries(True)
    ev = t.handle_signal(sig(), ASK, RISK)
    # the signal is refused at arrival, so no approval is ever created to approve later
    assert ev["event"] == "rejected" and t.approvals() == []


def test_a_waiting_approval_cannot_be_approved_while_stopped(t):  # noqa: F811
    a = t.handle_signal(sig(), ASK, RISK)        # raised BEFORE the switch went on
    assert a["status"] == "pending"
    t.set_stop_entries(True)
    with pytest.raises(trader.TradeError) as e:
        t.decide(a["id"], True)
    assert "new trades are stopped" in str(e.value)
    # it stays visible and still pending (not skipped or expired by the refusal), and nothing opened
    assert [x["id"] for x in t.approvals()] == [a["id"]]
    assert fake.BOOK["orders"] == [] and t.positions() == {}
    # once allowed again, the same approval goes through
    t.set_stop_entries(False, source="dashboard")
    assert t.decide(a["id"], True)["event"] == "opened"


def test_retry_after_a_missed_fill_is_blocked_if_switched_on_mid_retry(t, monkeypatch):  # noqa: F811
    ad = t.adapter("test")

    def flaky(*a, **k):
        t.set_stop_entries(True)   # the switch flips on between the first try and its retry
        raise adapters.NoFillError("nothing filled within the allowed slippage")

    monkeypatch.setattr(ad, "open", flaky)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("new trades are stopped" in r for r in ev["reasons"])
    assert t.positions() == {}


def test_a_flip_closes_the_old_position_and_opens_nothing(t):  # noqa: F811
    t.handle_signal(sig("long"), AUTO, RISK)
    assert t.positions()["test:BTCUSDT"]["side"] == "long"
    t.set_stop_entries(True)
    ev = t.handle_signal(sig("short"), AUTO, RISK)   # opposite signal: close the long, open no short
    # the old position is closed, and the new one is refused (not opened)
    assert ev["event"] == "rejected"
    assert any("new trades are stopped" in r for r in ev["reasons"])
    assert _journal_events("closed") and t.positions() == {}


# -------------------------------------------------- never touches exits / kill / the floor

def test_exits_still_go_through_while_stopped(t):  # noqa: F811
    t.handle_signal(sig("long"), AUTO, RISK)
    t.set_stop_entries(True)
    fake.BOOK["prices"]["BTCUSDT"] = 60_600.0
    ev = t.handle_signal(sig("flat"), AUTO, RISK)    # an exit is not a new order
    assert ev["event"] == "closed" and t.positions() == {}


def test_the_kill_switch_still_closes_and_wins_when_both_are_on(t):  # noqa: F811
    t.handle_signal(sig("long"), AUTO, RISK)
    t.set_stop_entries(True)
    res = t.kill(True)
    assert len(res["closed"]) == 1 and t.positions() == {}
    # turning the kill switch off does not turn stop-entries off
    t.kill(False, source="dashboard")
    assert t.entries_stopped() and not t.kill_on()


# -------------------------------------------------- works across processes, corrupt, expiry

def test_state_is_read_across_processes(t):  # noqa: F811
    t.set_stop_entries(True)
    other = trader.Trader(state.load_config())   # a separate process (the dashboard vs the CLI)
    assert other.entries_stopped()
    assert other.handle_signal(sig(), AUTO, RISK)["event"] == "rejected"


def test_a_corrupt_file_means_stopped_with_a_plain_message(t):  # noqa: F811
    (state.home() / trader.STOP_ENTRIES).write_text("{not valid json")
    st = t.stop_entries_state()
    assert st["on"] is True and st["corrupt"] is True and "could not be read" in st["message"]
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and any("could not be read" in r for r in ev["reasons"])


def test_a_short_stop_cannot_end_the_safe_stop_of_a_corrupt_file(t):  # noqa: F811
    (state.home() / trader.STOP_ENTRIES).write_text("{not valid json")
    res = t.set_stop_entries(True, 60)
    assert res["until"] is None and res["kept"] is True       # it stays stopped until someone allows it
    assert t.stop_entries_state() == {"on": True, "until": None}
    t.set_stop_entries(False, source="dashboard")
    assert t.entries_stopped() is False


def test_the_end_time_passing_resumes_entries_by_itself(t):  # noqa: F811
    until = int(time.time()) - 1
    state.write_json(trader.STOP_ENTRIES, {"on": True, "at": int(time.time()) - 100, "until": until})
    assert t.entries_stopped() is False                      # the end passed, so it is off now
    resumed = [e for e in _journal_events("stop_entries") if e["on"] is False]
    assert resumed and resumed[0]["source"] == "schedule" and resumed[0]["until"] == until
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "opened"   # entries work again


def test_the_self_resume_is_journalled_once(t):  # noqa: F811
    until = int(time.time()) - 1
    state.write_json(trader.STOP_ENTRIES, {"on": True, "at": until - 99, "until": until})
    for _ in range(5):
        t.entries_stopped()                                  # read many times (every risk check does)
    assert len([e for e in _journal_events("stop_entries") if e["on"] is False]) == 1


def test_expiry_seen_while_a_new_stop_is_written_keeps_the_new_stop(t):  # noqa: F811
    # one process sees the old end as passed; another writes a fresh stop at the same moment. The
    # self-resume must not rewrite the switch, so the new stop stands.
    old = int(time.time()) - 1
    state.write_json(trader.STOP_ENTRIES, {"on": True, "at": old - 99, "until": old})
    new = t.set_stop_entries(True, 8 * 3600)                 # the fresh, longer stop
    t._announce_resume(old)                                  # the late self-resume for the old end
    assert t.entries_stopped() is True                       # the new stop is still in force
    assert t.stop_entries_state()["until"] == new["until"]


def test_a_future_end_time_still_stops_and_is_reported(t):  # noqa: F811
    res = t.set_stop_entries(True, 8 * 3600, source="grokbot")
    assert res["until"] and res["until"] > time.time()
    assert t.stop_entries_state()["until"] == res["until"]
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "rejected"


# -------------------------------------------------- a short duration can never shorten the stop

def test_a_shorter_duration_keeps_the_later_end(t):  # noqa: F811
    first = t.set_stop_entries(True, 8 * 3600)
    second = t.set_stop_entries(True, 1 * 60)                # 1 minute: would end much sooner
    assert second["kept"] is True
    assert second["until"] == first["until"]                 # the later end is kept
    assert t.stop_entries_state()["until"] == first["until"]


def test_a_tiny_duration_cannot_end_an_open_ended_stop(t):  # noqa: F811
    t.set_stop_entries(True)                                 # open-ended (no end)
    res = t.set_stop_entries(True, 60)
    assert res["kept"] is True and res["until"] is None      # stays open-ended
    assert t.entries_stopped() is True


def test_a_longer_duration_extends_the_stop(t):  # noqa: F811
    first = t.set_stop_entries(True, 1 * 3600)
    second = t.set_stop_entries(True, 8 * 3600)
    assert second["kept"] is False and second["until"] > first["until"]


def test_a_bad_duration_is_refused_and_changes_nothing(t):  # noqa: F811
    for bad in (float("inf"), float("nan"), 0.5, 30 * 86400 + 1):
        with pytest.raises(trader.TradeError):
            t.set_stop_entries(True, bad)
    assert t.entries_stopped() is False                      # nothing was turned on by a bad value


def test_turning_it_on_or_off_is_journalled_with_who_did_it(t):  # noqa: F811
    t.set_stop_entries(True, source="grokbot", model="opus")
    on = _journal_events("stop_entries")[0]          # journal() is newest first
    assert on["on"] is True and on["source"] == "grokbot" and on["model"] == "opus"
    t.set_stop_entries(False, source="dashboard")
    off = _journal_events("stop_entries")[0]
    assert off["on"] is False and off["source"] == "dashboard"


def test_summary_reports_the_switch(t):  # noqa: F811
    assert t.summary()["stop_entries"] == {"on": False, "until": None}
    t.set_stop_entries(True)
    assert t.summary()["stop_entries"]["on"] is True


def test_every_entry_send_sits_behind_the_shared_check():
    """A new route to an order must not be able to skip the gate. There is exactly one place that
    sends an entry to the venue (``ad.open``), it lives in ``_open``, and ``_open`` is only ever
    reached from ``_place`` after ``risk.check`` (which carries the stop-entries and kill gates)."""
    src = (Path(trader.__file__)).read_text()
    # the only adapter order-send is ad.open(...); os.open and file opens do not match "ad.open("
    assert src.count("ad.open(") == 1, "a new entry-send appeared: route it through _place/risk.check"
    body = src[src.index("def _open("):src.index("def catch_up_exit(")]
    assert "ad.open(" in body                       # the one send is inside _open
    # _open is only called from _place (auto and approved entries both go through _place first)
    assert src.count("self._open(") == 1
    place = src[src.index("def _place("):src.index("def _no_short(")]
    assert "risk.check(" in place and "self._open(" in place
    # and the retry loop re-checks before sending again
    assert body.count("risk.check(") >= 1


# -------------------------------------------------- no CLI path lifts the user's stop

def _cli(*argv):
    """Run the CLI and return (exit code, everything it printed)."""
    out, code = io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code or 0
    return code, out.getvalue()


@pytest.mark.parametrize("argv", [
    ("resume-entries",), ("resume-entries", "--confirm"),
    ("stop-entries", "--off"), ("stop-entries", "--confirm"),
    ("stop-entries",), ("stop-entries", "--for", "1m"), ("stop-entries", "--for", "0"),
    ("stop-entries", "--for", "-1h"), ("stop-entries", "--for", "nan"),
    ("unkill",), ("init", "--force"),
])
@pytest.mark.parametrize("agent", ["", "grokbot", "dashboard", "you"])
def test_no_cli_command_lifts_the_users_stop(t, monkeypatch, argv, agent):  # noqa: F811
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", agent)     # a name must not pass as the user either
    t.set_stop_entries(True, source="dashboard")
    _cli(*argv)
    assert t.stop_entries_state() == {"on": True, "until": None}
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "rejected"


def test_the_cli_has_no_command_that_allows_new_trades():
    code, _ = _cli("resume-entries", "--confirm")
    assert code != 0
    # and no code path of the CLI asks for "off" or writes the switch file itself
    src = Path(cli.__file__).read_text()
    calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == "set_stop_entries"]
    assert calls and all(isinstance(c.args[0], ast.Constant) and c.args[0].value is True for c in calls)
    assert "stop_entries.json" not in src and "trader.STOP_ENTRIES," not in src


@pytest.mark.parametrize("source", ["user", "claude", "cli", "grokbot", "unknown", ""])
def test_only_the_dashboard_may_allow_new_trades(t, source):  # noqa: F811
    t.set_stop_entries(True, 8 * 3600)
    before = t.stop_entries_state()
    with pytest.raises(trader.TradeError) as e:
        t.set_stop_entries(False, source=source)
    assert "dashboard" in str(e.value)
    assert t.stop_entries_state() == before
    t.set_stop_entries(False, source="dashboard")
    assert t.entries_stopped() is False


def test_the_cli_says_where_to_allow_new_trades(t):  # noqa: F811
    for argv in (("stop-entries",), ("stop-entries", "--for", "1h")):   # the second one is kept open-ended
        code, out = _cli(*argv)
        assert code == 0 and "in the dashboard" in out and "resume-entries" not in out
