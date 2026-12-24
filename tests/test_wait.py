"""opentradingagents wait: read-only, exact, no sleeping. Rows are written with the app's own
journal functions, so an event name that drifts breaks these tests."""
import ast
import glob
import json
import os
import shlex
import threading
import time
from pathlib import Path

import pytest

from dashboard import cli, dashboard, risk, state, trader, waiting


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path))
    return tmp_path


class Clock:
    """Fake time: sleeping moves it, so a wait of minutes takes no real time."""
    def __init__(self, t=1_800_000_000.0):
        self.t, self.slept = t, 0

    def wall(self):
        return self.t

    mono = wall

    def sleep(self, s):
        self.t += s
        self.slept += 1


def run(home, kinds, since=None, clock=None, **kw):
    c = clock or Clock()
    kw.setdefault("timeout_min", 0)
    return waiting.wait(Path(home), kinds, since=since, wall=c.wall, mono=c.mono, sleep=c.sleep, **kw)


def start(home):
    return waiting.encode_cursor(waiting.start_cursor(Path(home), time.time()))


def sig(strategy="sample-trend", symbol="ZEPH", bar=1, action="long"):
    return {"strategy": strategy, "symbol": symbol, "timeframe": "1h", "bar_ts": bar, "price": 12.5,
            "action": action, "stop": 11.0, "target": 15.0, "reason": "cross", "logged_at": 1_800_000_000 + bar}


def test_each_kind(home):
    cur = start(home)
    dashboard._log_signal(sig())
    trader._journal("opened", strategy="sample-trend", symbol="ZEPH", connection="demo-exchange",
                    side="long", qty=1, entry=12.5)
    trader._journal("closed", strategy="sample-trend", symbol="ZEPH", connection="demo-exchange",
                    side="long", qty=1, entry=12.5, exit=13.0, pnl=0.5, reason="target")
    trader._journal("close_failed", connection="demo-exchange", symbol="ZEPH", error="refused")
    trader._journal("kill_switch", on=True, source="cli")
    trader._journal("approval_requested", signal="sample-trend:ZEPH:1:enter_long", connection="demo-exchange",
                    order={"symbol": "ZEPH", "side": "long", "price": 12.5, "strategy": "sample-trend"})
    for kind, event in (("signal", "signal"), ("opened", "opened"), ("closed", "closed"),
                        ("problem", "close_failed"), ("stopped", "kill_switch"),
                        ("approval", "approval_requested")):
        r = run(home, [kind], since=cur)
        assert [e["event"] for e in r["events"]][:1] == [event], kind
        assert r["events"][0]["kind"] == kind
    closed = run(home, ["closed"], since=cur)["events"][0]
    assert closed["pnl"] == 0.5 and closed["price"] == 13.0 and closed["at"].endswith("UTC")
    assert len(run(home, ["any"], since=cur)["events"]) >= 6


def test_loss_limit_rejection_is_a_stop(home):
    cur = start(home)
    trader._journal("rejected", strategy="s", symbol="ZEPH", connection="c",
                    reasons=["today's loss $5.00 reached your daily max $5.00"])
    trader._journal("rejected", strategy="s", symbol="ZEPH", connection="c", reasons=["risk too high"])
    assert len(run(home, ["stopped"], since=cur)["events"]) == 1
    assert len(run(home, ["problem"], since=cur)["events"]) == 2


def test_loss_phrases_still_in_risk_source():
    src = Path(risk.__file__).read_text()
    for p in waiting.LOSS_LIMIT_PHRASES:
        assert p in src


def test_state_journal_is_read(home):
    cur = start(home)
    state.journal("limits_set", changed={"x": 1})
    r = run(home, ["any"], since=cur)
    assert [e["event"] for e in r["events"]] == ["limits_set"]
    assert run(home, ["problem"], since=cur)["events"] == []


def test_every_recorded_event_name_is_classified():
    names = set()
    for f in glob.glob(str(Path(waiting.__file__).parent / "*.py")):
        for n in ast.walk(ast.parse(open(f).read())):
            if isinstance(n, ast.Call):
                fn = getattr(n.func, "attr", getattr(n.func, "id", None))
                if fn in ("_journal", "journal") and n.args and isinstance(n.args[0], ast.Constant) \
                        and isinstance(n.args[0].value, str):
                    names.add(n.args[0].value)
    assert names, "found no event names"
    missing = names - set(waiting.EVENT_KINDS)
    assert not missing, f"decide which wait kind these belong to: {sorted(missing)}"


def test_file_names_match_the_app():
    assert waiting.TRADES == trader.JOURNAL and waiting.APPROVALS == trader.APPROVALS
    assert waiting.SIGNALS == dashboard.SIGNALS and waiting.JOURNAL == "journal.jsonl"
    assert waiting.CHECKS == trader.CHECKS
    assert (Path(waiting.home_dir()) == state.home())


def test_same_second_events_all_returned_once(home):
    cur = start(home)
    for i in range(5):
        trader._journal("opened", strategy="s", symbol=f"Z{i}", connection="c", side="long", entry=1.0)
    r = run(home, ["opened"], since=cur)
    assert [e["symbol"] for e in r["events"]] == [f"Z{i}" for i in range(5)]
    again = run(home, ["opened"], since=r["cursor"])
    assert again["events"] == [] and again["timed_out"]


def test_cap_and_continue(home):
    cur = start(home)
    for i in range(7):
        trader._journal("opened", strategy="s", symbol=f"Z{i}", connection="c", side="long", entry=1.0)
    seen = []
    r = run(home, ["opened"], since=cur, max_events=3)
    while r["events"]:
        seen += [e["symbol"] for e in r["events"]]
        r = run(home, ["opened"], since=r["cursor"], max_events=3)
    assert seen == [f"Z{i}" for i in range(7)]


def test_cut_off_line_waits_for_the_rest(home):
    cur = start(home)
    line = json.dumps({"at": 1_800_000_001, "event": "opened", "symbol": "ZEPH", "strategy": "s"})
    p = home / "trades.jsonl"
    p.write_text(line[:20])
    r = run(home, ["opened"], since=cur)
    assert r["events"] == []
    with open(p, "a") as f:
        f.write(line[20:] + "\n")
    r2 = run(home, ["opened"], since=r["cursor"])
    assert [e["symbol"] for e in r2["events"]] == ["ZEPH"]


def test_torn_line_then_next_entry_is_not_lost(home):
    cur = start(home)
    (home / "trades.jsonl").write_text('{"at": 1800000001, "ev')
    trader._journal("opened", strategy="s", symbol="ZEPH", connection="c", side="long", entry=1.0)
    assert [e["symbol"] for e in run(home, ["opened"], since=cur)["events"]] == ["ZEPH"]


def test_truncation_goes_on_and_says_so(home):
    trader._journal("opened", strategy="s", symbol="OLD", connection="c", side="long", entry=1.0)
    cur = start(home)
    p = home / "trades.jsonl"
    p.write_text("")
    trader._journal("opened", strategy="s", symbol="NEWER", connection="c", side="long", entry=1.0)
    r = run(home, ["opened"], since=cur)
    assert [e["symbol"] for e in r["events"]] == ["NEWER"]
    assert r["notices"] and "trades.jsonl" in r["notices"][0]
    assert run(home, ["opened"], since=r["cursor"])["events"] == []


def test_replaced_file_same_or_bigger_size(home):
    trader._journal("opened", strategy="s", symbol="OLD", connection="c", side="long", entry=1.0)
    cur = start(home)
    p = home / "trades.jsonl"
    p.unlink()
    for i in range(3):
        trader._journal("opened", strategy="s", symbol=f"N{i}", connection="c", side="long", entry=1.0)
    r = run(home, ["opened"], since=cur)
    assert r["notices"]
    assert "OLD" not in [e["symbol"] for e in r["events"]]


def test_file_missing_at_start_then_created(home):
    cur = start(home)
    trader._journal("opened", strategy="s", symbol="ZEPH", connection="c", side="long", entry=1.0)
    assert len(run(home, ["opened"], since=cur)["events"]) == 1


def test_threads_appending_between_calls_nothing_missed_or_repeated(home):
    cur = start(home)
    total = 60

    def writer():
        for i in range(total):
            trader._journal("opened", strategy="s", symbol=f"Z{i:03d}", connection="c", side="long", entry=1.0)

    th = threading.Thread(target=writer)
    th.start()
    got = []
    for _ in range(100000):
        done = not th.is_alive()   # asked before the look: what is written after it needs one more look
        r = run(home, ["opened"], since=cur, max_events=4)
        got += [e["symbol"] for e in r["events"]]
        cur = r["cursor"]
        if done and not r["events"] and not r["more"]:
            break
    th.join()
    assert got == [f"Z{i:03d}" for i in range(total)]


def test_filters(home):
    cur = start(home)
    trader._journal("opened", strategy="a", symbol="ZEPH", connection="c1", side="long", entry=1.0)
    trader._journal("opened", strategy="b", symbol="ZEPH", connection="c2", side="long", entry=1.0)
    trader._journal("opened", strategy="a", symbol="QUX", connection="c1", side="long", entry=1.0)
    assert len(run(home, ["opened"], since=cur, strategy="a")["events"]) == 2
    assert len(run(home, ["opened"], since=cur, symbol="zeph")["events"]) == 2
    assert len(run(home, ["opened"], since=cur, connection="c2")["events"]) == 1
    assert len(run(home, ["opened"], since=cur, strategy="a", symbol="QUX", connection="c1")["events"]) == 1


def put_approval(aid, now, left=600, status="pending"):
    a = {"id": aid, "signal": {"strategy": "sample-trend", "symbol": "ZEPH", "reason": "cross"},
         "connection": "demo-exchange", "order": {"side": "long", "price": 12.5},
         "status": status, "created_at": int(now) - 5, "expires_at": int(now) + left}
    d = state.read_json(trader.APPROVALS, {})
    d[aid] = a
    state.write_json(trader.APPROVALS, d)


def test_approval_waiting_at_start_reported_once_with_expiry(home):
    c = Clock()
    put_approval("s:ZEPH:1:enter_long@demo-exchange", c.t)
    r = run(home, ["approval"], clock=c)
    assert len(r["events"]) == 1 and r["events"][0]["event"] == "approval_waiting"
    assert "expires_at" in r["events"][0] and "expires at" in r["says"]
    again = run(home, ["approval"], since=r["cursor"], clock=c)
    assert again["events"] == []


def test_approval_journal_row_not_repeated_after_snapshot(home):
    c = Clock()
    cur = start(home)
    put_approval("s:ZEPH:1:enter_long@demo-exchange", c.t)
    trader._journal("approval_requested", signal="s:ZEPH:1:enter_long", connection="demo-exchange",
                    order={"symbol": "ZEPH", "side": "long", "price": 12.5})
    r = run(home, ["approval"], since=cur, clock=c)
    assert len(r["events"]) == 1
    assert run(home, ["approval"], since=r["cursor"], clock=c)["events"] == []


def test_expired_and_decided_approvals_are_not_waiting(home):
    c = Clock()
    put_approval("a@x", c.t, left=-1)
    put_approval("b@x", c.t, status="approved")
    assert run(home, ["approval"], clock=c)["events"] == []


def test_timeout(home):
    c = Clock()
    r = run(home, ["opened"], clock=c, timeout_min=30)
    assert r["timed_out"] and r["event"] is None and r["events"] == []
    assert r["says"].startswith("Nothing happened in 30 minutes.")
    assert 1790 <= c.t - 1_800_000_000 <= 1801
    assert r["cursor"].startswith("otw1.") and r["next"]


def test_timeout_zero_looks_once(home):
    c = Clock()
    r = run(home, ["any"], clock=c, timeout_min=0)
    assert r["timed_out"] and c.slept == 0


def test_wait_returns_when_event_arrives_mid_wait(home):
    c = Clock()
    orig = c.sleep

    def sleeper(s):
        orig(s)
        if c.slept == 3:
            trader._journal("opened", strategy="s", symbol="ZEPH", connection="c", side="long", entry=1.0)

    c.sleep = sleeper
    r = waiting.wait(home, ["opened"], timeout_min=30, wall=c.wall, mono=c.mono, sleep=c.sleep)
    assert not r["timed_out"] and r["event"]["symbol"] == "ZEPH" and c.slept == 3


@pytest.mark.parametrize("bad", ["", "nonsense", "otw1.", "otw1.!!!", "otw2." + "A" * 8,
                                 "otw1." + "e30", "otw1.W10"])
def test_bad_cursor(home, bad):
    with pytest.raises(waiting.CursorError) as e:
        run(home, ["any"], since=bad if bad else "x")
    assert "--since" in str(e.value)


def test_bad_usage(home):
    with pytest.raises(ValueError):
        run(home, ["bogus"])
    with pytest.raises(ValueError):
        run(home, ["any"], timeout_min=1441)
    with pytest.raises(ValueError):
        run(home, ["any"], timeout_min=-1)


def test_text_is_clean_and_capped(home):
    cur = start(home)
    trader._journal("failed", error="bad\x1b[31m\x00 thing\n" + "x" * 500, connection="c")
    e = run(home, ["problem"], since=cur)["events"][0]
    assert "\x1b" not in e["reason"] and "\x00" not in e["reason"] and len(e["reason"]) <= 200


def test_nothing_written_and_home_not_created(home, tmp_path):
    trader._journal("opened", strategy="s", symbol="ZEPH", connection="c", side="long", entry=1.0)
    put_approval("a@x", 1_800_000_000)
    before = {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in home.iterdir()}
    run(home, ["any"])
    run(home, ["any"], since=start(home))
    assert before == {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in home.iterdir()}
    gone = tmp_path / "does-not-exist"
    run(gone, ["any"])
    assert not gone.exists()


def test_cli_exit_codes_and_json(home, capsys):
    cli.main(["wait", "--for", "any", "--timeout", "0"])
    out = json.loads(capsys.readouterr().out)
    assert out["timed_out"] and out["event"] is None
    with pytest.raises(SystemExit) as e:
        cli.main(["wait", "--for", "any", "--since", "junk"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli.main(["wait", "--for", "any", "--timeout", "99999"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli.main(["wait"])
    assert e.value.code == 2


@pytest.mark.parametrize("age, every, says", [
    (20, 15, None),                       # checked a moment ago: it runs, nothing to warn about
    (3600, 15, "probably not running"),
    (170, 60, None),                      # a slower check rhythm is not a stopped dashboard
    (None, 15, "Cannot tell"),            # connected, never checked
])
def test_the_warning_says_what_is_known_about_the_dashboard(home, age, every, says):
    c = Clock()
    state.write_json(trader.CHECKS, {"demo-exchange": {"checked_at": c.t - age if age else None, "every": every}})
    w = run(home, ["any"], clock=c).get("warnings")
    assert w is None if says is None else (len(w) == 1 and says in w[0])


def test_no_connection_or_a_broken_checks_file_cannot_tell(home):
    assert "Cannot tell" in run(home, ["any"])["warnings"][0]
    (home / waiting.CHECKS).write_text("{not json")
    assert "Cannot tell" in run(home, ["any"])["warnings"][0]


@pytest.mark.parametrize("value", ["ZEPHUSDT", "a'; touch hacked; '", "$(touch hacked)", "--timeout", "two words"])
def test_the_next_command_is_safe_to_run_whatever_the_filter_holds(home, value):
    line = run(home, ["closed"], symbol=value)["next"][-1]
    argv = shlex.split(line)
    assert argv[0] == "opentradingagents"
    args = cli.build_parser().parse_args(argv[1:])
    assert args.symbol == value and args.kinds == ["closed"] and args.since
