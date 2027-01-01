"""A late signal missed while the app was off (dashboard/late_signal.py): enter, ask or skip, on the
real engine with the fake exchange, across real restarts (a new Python process each time).
Made-up names only: sample-trend, demo-exchange, ZEPH."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from dashboard import late_signal, signals, state, trader
from dashboard.adapters import fake

ROOT = Path(__file__).resolve().parents[1]
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
H4 = 4 * 3_600_000
CONN = "demo-exchange"
CHILD = r"""
import json, sys
from dashboard import late_signal, secrets, state, trader
from dashboard.adapters import fake
secrets.load = lambda n: {"api_key": "k", "secret": "s"}
secrets.save = lambda n, s: None
fake.reset(balance=10_000, prices={"ZEPH": 100.0})
import time
started = json.loads(sys.argv[2])
late_signal.mark_run(started)          # what the dashboard does as it starts
for at in range(int(started), int(time.time()), 20):
    late_signal.beat(at)               # and its beats while it ran, awake
t = trader.Trader(state.load_config())
ev = t.handle_signal(json.loads(sys.argv[1]), {"connection": "demo-exchange", "mode": "auto"},
                     {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True})
print(json.dumps({"event": (ev or {}).get("event"), "status": (ev or {}).get("status"),
                  "positions": len(fake.BOOK["positions"])}))
"""


@pytest.fixture
def home(strat_home):
    fake.reset(balance=10_000, prices={"ZEPH": 100.0})
    t = trader.Trader(state.load_config())
    t.add_connection(CONN, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": "ZEPH", "mode": "live",
                                           "venue": CONN, "approval": "auto"}])
    return strat_home


def awake_since(started):
    """This process is the live run, started at ``started`` and awake (beating) ever since."""
    late_signal.mark_run(started)
    for at in range(int(started), int(time.time()) + 1, 20):
        late_signal.beat(at)


def sig4h(age_s):
    bar = int((time.time() - age_s) * 1000) - H4
    return signals.make("sample-trend", "0.1.0", "ZEPH", H4, "4h", bar, "long", 100.0, 95.0, 120.0, "test")


def start(home, s, started=None):
    """A real start of the app: a new process that marks its run and is handed the signal."""
    env = {**os.environ, "OPENTRADINGAGENTS_HOME": str(home), "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", CHILD, json.dumps(s), json.dumps(started or time.time())],
                         env=env, cwd=str(home), capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def rows(name):
    p = state.home() / "trades.jsonl"
    return [r for r in (json.loads(x) for x in p.read_text().splitlines() if x.strip())
            if r["event"] == name] if p.exists() else []


def pending():
    return [a for a in (state.read_json("approvals.json", {}) or {}).values() if a["status"] == "pending"]


@pytest.mark.parametrize("choice", ["enter", "ask", "skip"])
def test_each_choice_across_a_real_restart(home, choice):
    if choice != "enter":
        late_signal.set_choice(choice, source="dashboard", page=True)
    s = sig4h(age_s=3600)                     # its candle closed an hour ago, while the app was off
    first = start(home, s)
    if choice == "enter":
        assert first["event"] == "opened" and first["positions"] == 1
    elif choice == "ask":
        (a,) = pending()
        assert first["status"] == "pending" and first["positions"] == 0
        assert a["asked_kind"] == "late" and "closed while the app was off or asleep" in a["asked_because"]
        assert a["expires_at"] == s["expires_at"] and a["managed"] is True
    else:
        assert first["event"] == "skipped" and first["positions"] == 0
        assert "your late signal setting skipped it" in rows("skipped")[-1]["reason"]
    # the app restarts again: the same signal is not handled a second time
    again = start(home, s)
    assert again["event"] is None and again["status"] is None and again["positions"] == 0
    assert len(rows("opened")) == (1 if choice == "enter" else 0)
    assert len(pending()) == (1 if choice == "ask" else 0)


@pytest.mark.parametrize("choice", ["ask", "skip"])
def test_a_signal_younger_than_the_cut_off_is_entered(home, choice):
    late_signal.set_choice(choice, source="dashboard", page=True)
    assert start(home, sig4h(age_s=300))["event"] == "opened"     # 5 minutes: under 24


@pytest.mark.parametrize("choice", ["enter", "skip"])
def test_a_late_poll_while_the_app_runs_is_not_missed(home, choice):
    """The app started two hours ago; this candle closed while it ran, so this setting has no say. A poll
    that is a little slow enters it; an hour late it is delayed and skipped (tests/test_delayed_signal.py)."""
    late_signal.set_choice(choice, source="dashboard", page=True)
    assert start(home, sig4h(age_s=3600), started=time.time() - 7200)["event"] == "skipped"
    assert "checked 60 min after its candle closed" in rows("skipped")[-1]["reason"]
    assert start(home, sig4h(age_s=90), started=time.time() - 7200)["event"] == "opened"


def test_only_the_live_run_on_record_decides(home):
    late_signal.set_choice("skip", source="dashboard", page=True)
    state.write_json(late_signal.RUN_FILE, {"started_at": time.time(), "pid": -1})   # another process
    t = trader.Trader(state.load_config())
    assert t.handle_signal(sig4h(3600), {"connection": CONN, "mode": "auto"}, RISK)["event"] == "opened"


def test_never_an_exit_and_never_past_a_limit(home):
    late_signal.set_choice("ask", source="dashboard", page=True)
    late_signal.mark_run()
    t = trader.Trader(state.load_config())
    state.write_json("kill.json", {"on": True})
    assert t.handle_signal(sig4h(3600), {"connection": CONN, "mode": "auto"}, RISK)["event"] == "rejected"
    assert pending() == []
    state.write_json("kill.json", {"on": False})
    late_signal.set_choice("skip", source="dashboard", page=True)
    awake_since(time.time() - 7200)                              # an entry made while the app ran
    s = sig4h(200)
    assert t.handle_signal(s, {"connection": CONN, "mode": "auto"}, RISK)["event"] == "opened"
    late_signal.mark_run()                                       # restart; the exit's candle closed before it
    ex = signals.make("sample-trend", "0.1.0", "ZEPH", H4, "4h", s["bar_ts"] - H4 // 2, "flat", 101.0,
                      None, None, "x")
    ex["expires_at"] = int(time.time()) + 600
    assert t.handle_signal(ex, {"connection": CONN, "mode": "auto"}, RISK)["event"] == "closed"


def test_a_strategy_on_ask_is_asked_as_before(home):
    late_signal.set_choice("skip", source="dashboard", page=True)
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": "ZEPH", "mode": "live",
                                           "venue": CONN, "approval": "ask"}])
    late_signal.mark_run()
    a = trader.Trader(state.load_config()).handle_signal(sig4h(3600), {"connection": CONN, "mode": "ask"}, RISK)
    assert a["status"] == "pending" and "asked_kind" not in a


def test_looser_only_on_the_page_and_a_bad_file_asks(home):
    late_signal.set_choice("skip", source="claude-code")                       # stricter: anyone
    with pytest.raises(ValueError, match="dashboard page"):
        late_signal.set_choice("ask", source="claude-code")                    # looser: refused
    assert late_signal.load()["choice"] == "skip"
    assert late_signal.set_choice("enter", source="dashboard", page=True)["choice"] == "enter"
    (state.home() / late_signal.FILE).write_text("{bad")
    ld = late_signal.load()
    assert ld["choice"] == "ask" and ld["problem"]
    with pytest.raises(ValueError):
        late_signal.set_choice("skip", source="claude-code")                   # cannot tell stricter


def test_the_command_reads_and_refuses_a_loosening(home):
    env = {**os.environ, "OPENTRADINGAGENTS_HOME": str(home), "PYTHONPATH": str(ROOT)}
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "bin" / "opentradingagents"), "late-signals", *a],
                                    env=env, capture_output=True, text=True, timeout=60)
    out = json.loads(run().stdout)
    assert out["late_signal"]["choice"] == "enter" and out["late_signal"]["is_default"] is True
    assert json.loads(run("--set", "skip").stdout)["late_signal"]["choice"] == "skip"
    bad = run("--set", "enter")
    assert "loosens it" in (bad.stdout + bad.stderr) and late_signal.load()["choice"] == "skip"


def test_a_first_try_a_stopped_run_never_sent_follows_the_choice(home):
    """The app claimed the signal and was ended before it sent anything. The next run goes on with it: late
    by now, so it is judged like any late signal, and never sent past a skip."""
    from dashboard import entry_retry
    for choice, want in (("skip", 0), ("enter", 1)):
        fake.reset(balance=10_000, prices={"ZEPH": 100.0})
        (state.home() / entry_retry.FILE).unlink(missing_ok=True)
        late_signal.set_choice(choice, source="dashboard", page=True)
        s = sig4h(3600)
        assert entry_retry.begin(s, CONN, RISK) == "go"
        d = json.loads((state.home() / entry_retry.FILE).read_text())
        for r in d["tries"].values():
            r["run"] = "an-earlier-run"
        state.write_json(entry_retry.FILE, d)
        late_signal.mark_run()
        trader.Trader(state.load_config()).run_entry_retries(background=False)
        assert len(fake.BOOK["positions"]) == want, choice
    assert "your late signal setting skipped it" in rows("skipped")[-1]["reason"]


def test_the_ask_says_how_far_the_price_moved(home):
    late_signal.set_choice("ask", source="dashboard", page=True)
    late_signal.mark_run()
    fake.BOOK["prices"]["ZEPH"] = 100.4
    a = trader.Trader(state.load_config()).handle_signal(sig4h(3600), {"connection": CONN, "mode": "auto"}, RISK)
    assert a["asked_because"] == ("Its candle closed while the app was off or asleep, 60 minutes ago. "
                                  "Price then 100, now 100.4")
    assert rows("approval_requested")[-1]["asked_kind"] == "late"


def test_a_late_signal_the_price_ran_away_from_is_refused_under_every_choice(home):
    for i, choice in enumerate(("enter", "ask")):
        late_signal.set_choice(choice, source="dashboard", page=True)
        late_signal.mark_run()
        fake.BOOK["prices"]["ZEPH"] = 110.0                       # two stop distances past the signal
        ev = trader.Trader(state.load_config()).handle_signal(sig4h(3600 + 60 * i), {"connection": CONN, "mode": "auto"},
                                                              RISK)
        assert ev["event"] == "skipped" and not fake.BOOK["positions"] and not pending(), choice


def test_with_no_beat_file_or_an_unwritable_one_a_signal_is_entered(home):
    """Fail open to the default path: not knowing when the app started never blocks an entry you did not
    choose to block."""
    late_signal.set_choice("skip", source="dashboard", page=True)
    (state.home() / late_signal.RUN_FILE).write_text("{torn")
    assert not late_signal.missed_while_off(time.time() - 3600)
    t = trader.Trader(state.load_config())
    assert t.handle_signal(sig4h(3600), {"connection": CONN, "mode": "auto"}, RISK)["event"] == "opened"


def test_a_laptop_asleep_with_the_app_open_counts_as_off(home):
    """The app started a day ago and beat until the laptop went to sleep two hours before this
    candle closed; it wakes now. To you that is the same as the app being off."""
    late_signal.set_choice("skip", source="dashboard", page=True)
    awake_since(time.time() - 86_400)
    run = state.read_json(late_signal.RUN_FILE, {})
    run["beat_at"] = time.time() - 4 * 3600                      # the last beat, then sleep
    state.write_json(late_signal.RUN_FILE, run)
    t = trader.Trader(state.load_config())
    ev = t.handle_signal(sig4h(age_s=3.5 * 3600 - 4 * 3600 + 2 * 3600), {"connection": CONN, "mode": "auto"}, RISK)
    assert ev["event"] == "skipped" and "while the app was off or asleep" in ev["reason"]
    late_signal.beat()                                            # awake again: a gap, so awake from now
    assert late_signal.missed_while_off(time.time() - 600) and not late_signal.missed_while_off(time.time() + 1)


def test_a_full_disk_at_start_still_starts_every_loop(monkeypatch):
    import errno
    from dashboard import dashboard as D
    live = D.Live.__new__(D.Live)
    started = []

    class T:
        def __init__(s, target=None, **k):
            s.n = target.__name__

        def start(s):
            started.append(s.n)
    monkeypatch.setattr(D.threading, "Thread", T)
    monkeypatch.setattr(D.alerts, "start_if_needed", lambda: None)

    def full(name, data):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(state, "write_json", full)
    live.start()
    assert {"reconcile_loop", "poll_loop", "entry_retry_loop", "awake_loop"} <= set(started)


def _run_file(**k):
    state.write_json(late_signal.RUN_FILE, {"pid": os.getpid(), **k})


def test_the_heartbeat_cases(home):
    """A candle that closed just before sleep, a clock set back, and a second dashboard."""
    now = time.time()
    _run_file(started_at=now - 9e4, awake_since=now - 9e4, beat_at=now - 10796)   # asleep 3 h, 4 s after the close
    assert late_signal.missed_while_off(now - 10800, now) is True
    _run_file(started_at=now - 9e4, awake_since=now + 3600, beat_at=now + 3600)   # the clock set back 1 h
    late_signal.beat(now)
    assert late_signal.missed_while_off(now - 40, now) is False
    late_signal.mark_run(now - 9e4)
    late_signal.beat(now - 11000)
    state.write_json(late_signal.RUN_FILE, {"pid": 1, "started_at": now - 10900, "awake_since": now - 10900,
                                            "beat_at": now - 10900})               # a second dashboard
    late_signal.beat(now)
    assert late_signal.missed_while_off(now - 5000, now) is True
    late_signal.mark_run(now - 1000)
    for i in range(1, 51):
        late_signal.beat(now - 1000 + 20 * i)
    assert late_signal.missed_while_off(now - 300, now) is False


def test_a_script_makes_it_stricter_and_only_the_page_looser(home):
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    from dashboard import dashboard
    live = dashboard.Live(state.load_config())
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(choice, **page):
        req = urllib.request.Request(f"http://127.0.0.1:{handler.port}/api/late-signal",
                                     json.dumps({"choice": choice}).encode(), method="POST",
                                     headers={"X-Opentradingagents-Token": "tok", **page})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        assert post("skip")[0] == 200 and late_signal.load()["set_by"] == "script"
        code, out = post("enter")
        assert code == 403 and "dashboard page" in out["error"] and late_signal.load()["choice"] == "skip"
        code, out = post("enter", **{"Sec-Fetch-Site": "same-origin"})
        assert code == 200 and out["choice"] == "enter" and out["chosen_by_you"] is True
        assert post("sometimes")[0] == 400
        with urllib.request.urlopen(f"http://127.0.0.1:{handler.port}/api/late-signal") as r:
            assert json.loads(r.read())["choice"] == "enter"
    finally:
        srv.shutdown()
