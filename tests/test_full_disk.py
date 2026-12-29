"""On a full disk nothing that gets out of a trade may stop (dashboard/kept.py).

Every write to a file really fails here: the process's own file size limit is set to 0 (or to a few
bytes more than a log holds), so the system refuses the write as a full disk does. Orders to close go
out, all of them; what could not be written is kept, said, and written when there is room. An entry
is not sent without its record. Fakes only."""
import json
import os
import signal as os_signal
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import make_candles
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - the trader fixture

from dashboard import accounts, alerts, entry_retry, kept, logchain, state, trader
from dashboard import dashboard as dash
from dashboard.adapters import AdapterError, fake

resource = pytest.importorskip("resource")
AUTO = {"connection": "test", "mode": "auto"}
SYMS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def in_memory_output(capsys):
    yield
    kept.forget()


@contextmanager
def full_disk(room=0):
    """Every file write past ``room`` bytes fails, with the system's own error."""
    old, was = resource.getrlimit(resource.RLIMIT_FSIZE), os_signal.signal(os_signal.SIGXFSZ, os_signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (room, old[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, old)
        os_signal.signal(os_signal.SIGXFSZ, was)


def _events(*names):
    return [e["event"] for e in trader.journal(1000)[::-1] if not names or e["event"] in names]


def _on_file(name="trades.jsonl"):
    return [json.loads(x) for x in (state.home() / name).read_text().splitlines()]


@pytest.fixture
def three(t, monkeypatch):  # noqa: F811
    for s in SYMS:
        fake.BOOK["prices"][s] = 60_000.0
    state.config_path().write_text("limits:\n  max_total_loss_usd: 5000.0\n  max_open_positions: 10\n"
                                   "  max_notional_usd: 5000\n")
    for s in SYMS:
        assert t.handle_signal(sig(symbol=s), AUTO, RISK)["event"] == "opened"
    return t


def _saved_again(t):
    """There is room again: the next round writes what was kept."""
    t.reconcile()
    assert kept.status() is None
    return json.loads((state.home() / "positions.json").read_text())


def _rounds(t, n=4):
    for _ in range(n):
        t._checked_at.clear()
        for m in t._missing.values():
            m["last_at"] = m["since"] = time.time() - 3600
        t.reconcile()


def test_the_fixture_is_a_real_failed_write(t):  # noqa: F811
    with full_disk(), pytest.raises(OSError):
        state.write_json("x.json", {"a": 1})


def test_the_kill_switch_closes_every_position(three):
    with full_disk():
        res = three.kill(True)
        assert len(res["closed"]) == 3 and not res["failed"] and fake.BOOK["positions"] == {}
        assert three.kill_on() and three.positions() == {}          # this process goes on as if it was written
        assert _events("closed") == ["closed"] * 3
        assert three.summary()["not_saved"] and three.kill(True)["closed"] == []     # and closes nothing twice
    assert _saved_again(three) == {}
    assert json.loads((state.home() / "kill.json").read_text())["on"] is True
    rows = [r["event"] for r in _on_file()]
    assert rows.count("closed") == 3 and rows.index("kill_switch") < rows.index("closed")


def test_one_refused_close_does_not_keep_the_others_open(three, monkeypatch):
    real = fake.FakeAdapter.close
    monkeypatch.setattr(fake.FakeAdapter, "close", lambda self, s, *a, **k: (_ for _ in ()).throw(AdapterError("busy"))
                        if s == "ETHUSDT" else real(self, s, *a, **k))
    with full_disk():
        res = three.kill(True)
        assert len(res["closed"]) == 2 and len(res["failed"]) == 1
        monkeypatch.setattr(fake.FakeAdapter, "close", real)
        key = "test:ETHUSDT"
        assert three.positions()[key]["pending_close"]["attempts"] == 1
        three._close(key, "kill switch", expect=three.positions()[key])     # its retry
        assert fake.BOOK["positions"] == {}
    assert _saved_again(three) == {}


def test_an_exit_signal_and_a_stop_at_the_venue(three):
    with full_disk():
        assert three.handle_signal(sig("flat"), AUTO, RISK)["event"] == "closed"
        fake.BOOK["positions"].pop("ETHUSDT")                          # its stop was hit there
        _rounds(three)
        assert set(three.positions()) == {"test:SOLUSDT"}
        assert _events("closed") == ["closed"] * 2
    assert set(_saved_again(three)) == {"test:SOLUSDT"}
    assert [r["event"] for r in _on_file()].count("closed") == 2


def test_a_reversal_closes_and_does_not_enter(three):
    with full_disk():
        ev = three.handle_signal(sig("short"), AUTO, RISK)
        assert "BTCUSDT" not in fake.BOOK["positions"] and ev["event"] != "opened"
        assert _events("closed") == ["closed"]


def test_the_loss_floor_closes_everything_and_stays_reached(three, monkeypatch):
    monkeypatch.setattr(trader, "FLOOR_CONFIRM_SECONDS", 0)
    fake.BOOK["balance"] = 1_000
    with full_disk():
        _rounds(three, trader.FLOOR_CONFIRM_READS + 1)
        assert fake.BOOK["positions"] == {} and "test" in three.floor_latches()
        assert _events("floor_reached") == ["floor_reached"]
    _saved_again(three)
    assert "test" in json.loads((state.home() / trader.FLOOR_LATCH).read_text())


def _bars():
    now, cs = int(time.time() // 60) * 60_000, make_candles(60)
    for i, c in enumerate(cs):
        c.update(ts=now - (60 - i) * 60_000)
    return cs


def test_a_time_limit_closes(three):
    p = three.positions()
    for v in p.values():
        v["opened_at"] = int(time.time()) - 3600
    three._save_positions(p)
    with full_disk():
        out = three.manage_exits("s1", "BTCUSDT", "test", _bars(), "1m", {"time_limit": "10m"})
        assert out and out[0]["event"] == "closed" and "BTCUSDT" not in fake.BOOK["positions"]


def test_a_moved_stop_is_remembered(three, monkeypatch):
    from dashboard import exits
    moved = []
    monkeypatch.setattr(fake.FakeAdapter, "move_stop", lambda self, sym, side, stop, oid=None: moved.append(stop) or
                        {"stop_order_id": "s2"}, raising=False)
    monkeypatch.setattr(exits, "trail_stop", lambda *a: 59_900.0)
    cs = _bars()
    cs[-1]["close"] = 60_500.0
    with full_disk():
        three.manage_exits("s1", "BTCUSDT", "test", cs, "1m", {"trailing_stop": {"activation_r": 1, "distance_r": 1}})
        assert moved == [59_900.0] and three.positions()["test:BTCUSDT"]["stop"] == 59_900.0
    assert _saved_again(three)["test:BTCUSDT"]["stop"] == 59_900.0


def test_no_entry_without_a_record(t):  # noqa: F811
    with full_disk():
        ev = t.handle_signal(sig(), AUTO, RISK)
        assert ev["event"] != "opened" and fake.BOOK["orders"] == [] and fake.BOOK["positions"] == {}


def test_no_entry_while_earlier_records_are_still_only_in_memory(three, monkeypatch):
    """A few bytes of room would take the small record of the entry; what is kept in memory comes first."""
    three.handle_signal(sig("flat"), AUTO, RISK)
    with full_disk():
        trader._journal("closed", connection="test", pnl=-1.0, symbol="ZEPH")
    monkeypatch.setattr(kept, "flush", lambda: False)
    sent = len(fake.BOOK["orders"])
    ev = three.handle_signal(sig(bar_ts=(int(time.time()) - 20) * 1000), AUTO, RISK)
    assert ev["event"] != "opened" and len(fake.BOOK["orders"]) == sent


def test_a_loss_that_is_only_in_memory_counts_for_the_limits(three):
    with full_disk():
        trader._journal("closed", connection="test", pnl=-900.0, symbol="ZEPH")
        assert three.today()["pnl"] <= -900


def test_half_a_line_is_not_taken_for_a_written_one(three):
    size = (state.home() / "trades.jsonl").stat().st_size
    with full_disk(size + 30):
        trader._journal("closed", connection="test", pnl=-5, symbol="ZEPH")
        assert _events()[-1] == "closed" and kept.status()
    assert kept.flush()
    rows = _on_file()                                      # every line whole
    assert rows[-1]["event"] == "closed" and rows[-1]["symbol"] == "ZEPH"


class Broken:
    """Where the error output goes when it is a file on the same full disk."""
    encoding = "utf-8"

    def write(self, *a):
        raise OSError(28, "No space left on device")

    def flush(self):
        raise OSError(28, "No space left on device")


def test_it_is_said_on_the_page_and_in_an_alert_and_a_broken_error_output_stops_nothing(three, monkeypatch):
    monkeypatch.setattr(sys, "stderr", Broken())
    with full_disk():
        assert len(three.kill(True)["closed"]) == 3
        st = three.summary()["not_saved"]
        assert st["entries"] and "disk" in st["says"].lower() and "kill.json" in st["files"]
        w, got = alerts.Worker(), []
        monkeypatch.setattr(w, "enqueue", lambda m, conf: got.append(m))
        w._not_saved(alerts._conf(), time.time())
        w._not_saved(alerts._conf(), time.time())
        assert [m["level"] for m in got] == ["urgent"] and "disk" in " ".join([got[0]["title"], *got[0]["lines"]])


def test_guarded_output_never_raises():
    g = kept.Guarded(Broken())
    g.write("x")
    g.flush()
    print("x", file=g, flush=True)
    assert g.encoding == "utf-8"


def test_a_change_by_another_program_is_not_undone(three):
    with full_disk():
        three.handle_signal(sig("flat"), AUTO, RISK)
    p = state.home() / "positions.json"
    rows = json.loads(p.read_text())
    del rows["test:ETHUSDT"]
    p.write_text(json.dumps(rows))
    assert set(three.positions()) == {"test:SOLUSDT"}
    assert kept.flush() and set(json.loads(p.read_text())) == {"test:SOLUSDT"}
    with full_disk():
        three.kill(True)
    (state.home() / "kill.json").write_text(json.dumps({"on": False, "at": int(time.time()) + 5}))
    assert three.kill_on() is False                        # the later answer of the two


def test_after_a_crash_nothing_is_lost_at_the_venue(three):
    with full_disk():
        three.kill(True)
    kept.forget()                                          # the program ended, and its memory with it
    again = trader.Trader(state.load_config())
    assert len(again.positions()) == 3 and fake.BOOK["positions"] == {}
    _rounds(again)
    assert again.positions() == {}


def test_the_live_loop_still_sends_an_exit(strategy_factory, monkeypatch):
    body = ("n = int(candles[-1]['ts'] / 3600000)\n"
            "    if position == 'flat' and n == 250: return {'action': 'long', 'stop': 1.0}\n"
            "    return {'action': 'flat' if position == 'long' and n == 299 else 'hold'}")
    s = strategy_factory(name="sample-trend", body=body)
    live, sent = dash.Live(state.load_config()), []
    monkeypatch.setattr(live, "_run_signal", lambda s_, conn, mode, x: sent.append(x["action"]))
    row = {"strategy": s.name, "symbol": "TESTUSDT", "trades": [{"connection": "demo-exchange", "mode": "auto"}]}
    monkeypatch.setattr(dash, "watched", lambda: [row])
    monkeypatch.setattr(dash, "entry_sources", lambda *a: {"fake"})
    monkeypatch.setattr(dash, "source_for_conn", lambda *a: "fake")
    monkeypatch.setattr(dash.versions, "plan", lambda *a: {"card": {"strategy": s}, "conns": [
        {"strategy": s, "connection": "demo-exchange", "exits_only": False, "row": {}}]})
    monkeypatch.setattr(live.trader, "positions", lambda: {"demo-exchange:TESTUSDT": {
        "strategy": s.name, "symbol": "TESTUSDT", "connection": "demo-exchange", "side": "long", "pending_close": True}})
    live.candles[("fake", "TESTUSDT", "1h")] = make_candles(300)
    with full_disk():
        live._recompute("fake", "TESTUSDT", "1h")
    assert sent == ["flat"]


def test_the_command_says_that_the_switch_was_not_saved(strat_home):
    code = ("import resource, signal, sys\nsys.path.insert(0, %r)\n"
            "from dashboard import cli, trader, state\n"
            "signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
            "resource.setrlimit(resource.RLIMIT_FSIZE, (0, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))\n"
            "cli.main(['kill'])\n") % str(ROOT)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "could not be saved" in p.stdout and p.returncode == 1, p.stdout + p.stderr


# ------------------------------------------------------------------ a command that ends a moment later

def _command(argv, setup="", room=0):
    code = ("import resource, signal, sys\nsys.path.insert(0, %r)\n"
            "from dashboard import cli, trader, state\n%s\n"
            "signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
            "resource.setrlimit(resource.RLIMIT_FSIZE, (%d, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))\n"
            "cli.main(%r)\n") % (str(ROOT), setup, room, argv)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("argv", [["stop-entries"], ["stop-entries", "--for", "8h"], ["kill"]])
def test_a_command_that_could_not_save_says_so_and_fails(argv, strat_home):
    p = _command(argv)
    out = json.loads(p.stdout)
    assert p.returncode == 1 and "could not be saved" in out["error"], p.stdout + p.stderr
    assert not (strat_home / "stop_entries.json").exists() and not (strat_home / "kill.json").exists()


def test_a_command_that_saved_is_as_before(strat_home):
    p = _command(["stop-entries"], room=10_000_000)
    assert p.returncode == 0 and "error" not in json.loads(p.stdout)


# ------------------------------------------------------------------ the signal log

SIG = {"strategy": "sample-trend", "symbol": "ZEPH", "bar_ts": 1, "action": "long"}


def test_a_signal_is_logged_whole_or_not_at_all(strat_home):
    p = strat_home / dash.SIGNALS
    assert dash._log_signal(SIG) is True
    with full_disk(p.stat().st_size + 20):
        assert dash._log_signal({**SIG, "bar_ts": 2}) is True
        assert len(p.read_text().splitlines()) == 1 and p.read_text().endswith("\n")
        assert dash._log_signal({**SIG, "bar_ts": 2}) is False         # known, though only in memory
        assert dash.signal_log()[0]["bar_ts"] == 2
    assert kept.flush() and [json.loads(x)["bar_ts"] for x in p.read_text().splitlines()] == [1, 2]


@pytest.mark.parametrize("bad", ['{"strategy": "sam', "[]", "7", "{}", "[" * 100_000, "\udcff"])
def test_a_line_of_the_signal_log_that_cannot_be_read_stops_nothing(bad, strat_home):
    p = strat_home / dash.SIGNALS
    dash._log_signal(SIG)
    with open(p, "ab") as f:
        f.write(bad.encode("utf-8", "surrogateescape"))                # no newline: cut off
    assert dash._log_signal({**SIG, "bar_ts": 2}) is True
    assert dash._log_signal({**SIG, "bar_ts": 2}) is False and dash._log_signal(SIG) is False
    assert dash.signal_log()[0]["bar_ts"] == 2


# ------------------------------------------------------------------ one file is refused and another is not

@pytest.fixture
def refuse(monkeypatch):
    """The files named in the returned set take no writes ("*": none does); the others do."""
    names, write, append = set(), state.write_json, kept.append

    def refused(name):
        if name in names or "*" in names:
            raise OSError(28, "No space left on device")
    monkeypatch.setattr(state, "write_json", lambda n, d: (refused(n), write(n, d))[1])
    monkeypatch.setattr(kept, "append", lambda p, e: (refused(p.name), append(p, e))[1])
    linked = logchain.append      # the trade log goes through this one
    monkeypatch.setattr(logchain, "append", lambda p, e, default=None: (refused(p.name), linked(p, e, default))[1])
    fits = kept.room
    monkeypatch.setattr(kept, "room", lambda p, spare=8192: not names & {"trades.jsonl", "*"} and fits(p, spare))
    return names


def _restart(names):
    """The program ends with what is only in its memory, there is room again, and it starts."""
    kept.forget()
    names.clear()
    t = trader.Trader(state.load_config())
    _rounds(t, 8)
    return t


def _closed(symbol="BTCUSDT"):
    return [r["pnl"] for r in trader._journal_rows()[0] if r["event"] == "closed" and r["symbol"] == symbol]


def _saved():
    return set(json.loads((state.home() / "positions.json").read_text()))


@pytest.mark.parametrize("file", ["trades.jsonl", "positions.json"])
def test_a_close_is_booked_once_whichever_file_was_refused_before_a_stop(file, three, refuse):
    fake.BOOK["prices"]["BTCUSDT"] = 59_000.0
    refuse.add(file)
    assert three._close("test:BTCUSDT", "exit signal")["event"] == "closed"
    if file == "trades.jsonl":                # never a file that says "gone" before the log says "closed"
        assert "test:BTCUSDT" in _saved()
    again = _restart(refuse)
    assert len(_closed()) == 1 and _closed()[0] < 0 and "test:BTCUSDT" not in again.positions()
    assert again.today()["pnl"] == pytest.approx(_closed()[0])


def test_the_log_goes_first_when_there_is_room_for_only_a_part(three, refuse):
    refuse.add("*")
    three._close("test:BTCUSDT", "exit signal")
    refuse.clear()
    refuse.add("trades.jsonl")
    assert kept.flush() is False and "test:BTCUSDT" in _saved()
    _restart(refuse)
    assert len(_closed()) == 1


def test_a_kill_is_saved_also_while_the_log_is_refused(three, refuse):
    refuse.add("trades.jsonl")
    three.kill(True)
    assert json.loads((state.home() / "kill.json").read_text())["on"] is True


def _as_another_program(fn):
    """Run ``fn`` as a program of its own would: it knows nothing of what is kept here."""
    mine = dict(kept._files), dict(kept._lines), dict(kept._since)
    kept.forget()
    fn(trader.Trader(state.load_config()))
    for have, was in zip((kept._files, kept._lines, kept._since), mine):
        have.update(was)


def test_a_position_another_program_closed_is_not_written_back(three, refuse):
    refuse.add("positions.json")
    p = three.positions()
    p["test:BTCUSDT"]["stop"] = 59_900.0          # changed here, and only in memory
    three._save_positions(p)
    refuse.clear()
    fake.BOOK["prices"]["BTCUSDT"] = 59_000.0
    _as_another_program(lambda o: o._close("test:BTCUSDT", "kill switch"))
    assert "test:BTCUSDT" not in three.positions()
    _rounds(three, 8)
    assert "test:BTCUSDT" not in _saved() and len(_closed()) == 1
    assert three.today()["pnl"] == pytest.approx(_closed()[0])


@pytest.mark.parametrize("here", ["changed", "closed"])
def test_a_newer_position_of_another_program_on_the_same_market_wins(here, three, refuse):
    refuse.add("positions.json")
    p = three.positions()
    if here == "changed":
        p["test:BTCUSDT"]["stop"] = 59_900.0
    else:
        del p["test:BTCUSDT"]
    three._save_positions(p)
    refuse.clear()
    f = state.home() / "positions.json"
    now = json.loads(f.read_text())
    now["test:BTCUSDT"].update(order_id="another", opened_at=now["test:BTCUSDT"]["opened_at"] + 60, stop=58_000.0)
    f.write_text(json.dumps(now))
    assert three.positions()["test:BTCUSDT"]["order_id"] == "another" and three.positions()["test:BTCUSDT"]["stop"] == 58_000.0


def test_an_entry_whose_fill_is_only_in_memory_survives_a_change_by_another_program(three, refuse):
    """Its order id changed here from the one written before the send: still the same position."""
    refuse.add("positions.json")
    p = three.positions()
    p["test:BTCUSDT"].update(order_id="the real one", entry=60_010.0)
    three._save_positions(p)
    refuse.clear()
    f = state.home() / "positions.json"
    now = json.loads(f.read_text())
    del now["test:ETHUSDT"]
    f.write_text(json.dumps(now))
    assert three.positions()["test:BTCUSDT"]["order_id"] == "the real one" and "test:ETHUSDT" not in three.positions()


def test_one_entry_that_is_no_json_stops_nothing(three, refuse):
    class Odd:
        def __str__(self):
            raise RuntimeError("no text")
    for bad in ({"extra": {None: 1, "a": 2}}, {"extra": {(1, 2): 3}}, {"extra": Odd()}):
        trader._journal("note", connection="test", **bad)
    refuse.add("*")
    trader._journal("note", connection="test")
    trader._journal("note", connection="test", extra={(1, 2): 3})        # behind one that waits
    assert len(three.kill(True)["closed"]) == 3 and fake.BOOK["positions"] == {}
    refuse.clear()
    assert kept.flush() and _events("closed") == ["closed"] * 3


@pytest.mark.parametrize("here,there", [(False, True), (True, False)])
def test_on_wins_when_the_switch_was_moved_twice_in_one_second(here, there, three, refuse, monkeypatch):
    now = int(time.time())
    monkeypatch.setattr(trader.time, "time", lambda: float(now))
    refuse.add("kill.json")
    if here:
        three.kill(True)
    else:
        with pytest.raises(OSError):                   # off is never kept
            three.kill(False, source="dashboard")
    refuse.clear()
    (state.home() / "kill.json").write_text(json.dumps({"on": there, "at": now}))
    assert three.kill_on() is True


def test_the_same_trade_on_two_accounts_is_two_closes(t):  # noqa: F811
    """Same market, second and order id on another connection: its close is its own, its loss counts."""
    pos = {"symbol": "BTCUSDT", "connection": "test", "opened_at": 1_800_000_000, "order_id": "ota-1"}
    trader._journal("closed", connection="other", symbol="BTCUSDT", opened_at=1_800_000_000, open_order_id="ota-1", pnl=-5)
    assert not t._close_booked(pos)
    trader._journal("closed", connection="test", symbol="BTCUSDT", opened_at=1_800_000_000, open_order_id="ota-1", pnl=-5)
    assert t._close_booked(pos)


@pytest.mark.parametrize("missing", ["opened_at", "order_id"])
def test_a_position_without_its_time_or_order_id_is_never_taken_for_a_booked_one(t, missing):  # noqa: F811
    pos = {"symbol": "BTCUSDT", "connection": "test", "opened_at": 1_800_000_000, "order_id": "ota-1", missing: None}
    trader._journal("closed", connection="test", symbol="BTCUSDT", opened_at=pos["opened_at"],
                    open_order_id=pos["order_id"], pnl=-5)
    assert not t._close_booked(pos)


@pytest.mark.parametrize("damage", ["missing", "cut"])
def test_a_file_that_cannot_be_read_is_not_a_position_closed_by_another_program(three, refuse, damage):
    refuse.add("positions.json")
    three._close("test:BTCUSDT", "test")   # what is left is only in memory now
    p = state.home() / "positions.json"
    p.unlink() if damage == "missing" else p.write_text('{"test:ETH')
    assert sorted(three.positions()) == ["test:ETHUSDT", "test:SOLUSDT"]


def test_stop_new_trades_is_saved_also_while_the_log_is_refused(three, refuse):
    refuse.add("trades.jsonl")
    three._close("test:BTCUSDT", "test")
    three.set_stop_entries(True)
    assert json.loads((state.home() / trader.STOP_ENTRIES).read_text())["on"] is True


# ------------------------------------------------------------------ an entry and its record

@pytest.mark.parametrize("room", [0, 200, 600, 1000])
def test_an_entry_is_sent_only_when_its_position_can_be_saved(t, room):  # noqa: F811
    """With room for a small file, but not for the positions, the order went out and nothing knew of it."""
    with full_disk(room):
        ev = t.handle_signal(sig(), AUTO, RISK)
        assert ev["event"] == "rejected" and "disk" in ev["reasons"][0] and fake.BOOK["orders"] == []


def _live(strategy="s1"):
    state.write_json("deployments.json", [{"strategy": strategy, "symbol": "BTCUSDT", "mode": "live", "venue": "test",
                                           "account": None, "approval": "auto", "since": 1}])


def test_an_entry_with_a_try_record_is_not_sent_and_never_sent_later(t, refuse):  # noqa: F811
    """entry_tries.json (the record of tries) follows the same rule: no record, no order; and the refused
    signal does not go out by itself when there is room again."""
    _live()
    s = sig()
    with full_disk():
        assert t.handle_signal(s, AUTO, RISK)["event"] == "failed"
    refuse.add("positions.json")                       # now the try is recorded and only the end of it is not
    kept.line(state.home() / "trades.jsonl", {"at": 1, "event": "note"})
    p = t.positions()
    t._save_positions(p)
    assert t.handle_signal(sig(bar_ts=s["bar_ts"] - 60_000), AUTO, RISK)["event"] == "rejected"
    refuse.clear()
    t.reconcile()
    t.run_entry_retries(time.time() + 3600, background=False)
    assert fake.BOOK["orders"] == [] and t.positions() == {}


def test_a_retry_that_is_due_waits_for_room_and_stops_nothing(three):
    _live()
    s = sig()
    entry_retry.begin(s, "test", RISK)
    entry_retry.update(entry_retry.record_id(s, "test"), state="waiting", next_at=0, tries=1, why="rate limit")
    sent = len(fake.BOOK["orders"])
    with full_disk():
        with pytest.raises(OSError):
            three.run_entry_retries(background=False)  # its loop says so and goes on; nothing was claimed
        assert len(three.kill(True)["closed"]) == 3
        assert not [o for o in fake.BOOK["orders"][sent:] if o[0] == "open"]


# ------------------------------------------------------------------ accounts and the loss floor

def test_a_position_on_a_connection_with_accounts_is_closed_on_its_own_account(t):  # noqa: F811
    """accounts.json takes no writes either: the close still goes out, and its row names its account."""
    from test_account_lifecycle import ident, read
    fake.BOOK.update(identity=ident(), balance=10_000)
    t.add_connection("demo", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k"})
    read(t, time.time() - 100)
    assert t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)["event"] == "opened"
    with full_disk():
        assert len(t.kill(True)["closed"]) == 1 and "BTCUSDT" not in fake.BOOK["positions"]
        t.reconcile()
    t.reconcile()
    row = [r for r in _on_file() if r["event"] == "closed"][0]
    assert row["account"] == accounts.current("demo")


def test_a_floor_that_is_only_in_memory_still_refuses_entries_and_you_can_clear_it(three, monkeypatch):
    monkeypatch.setattr(trader, "FLOOR_CONFIRM_SECONDS", 0)
    fake.BOOK["balance"] = 1_000
    with full_disk():
        _rounds(three, trader.FLOOR_CONFIRM_READS + 1)
        assert any("loss floor" in r for r in trader.risk.check(
            {"symbol": "BTCUSDT", "side": "long", "qty": 0.001, "price": 60_000.0, "stop": 59_000.0, "risk_usd": 1.0},
            three._ctx("test"), three.cfg))
        with pytest.raises(OSError):                   # allowing trades again is not kept, it is refused
            three.release_floor("test", "x")
        assert three.floor_latches()
    _saved_again(three)
    three.rebaseline("test")
    assert not three.floor_latches()
    assert "test" not in json.loads((state.home() / trader.FLOOR_LATCH).read_text())


def _switches():
    return [r["on"] for r in trader._journal_rows()[0] if r["event"] == "kill_switch"]


@pytest.mark.parametrize("saved", [True, False])
def test_trading_is_not_resumed_while_that_cannot_be_saved(three, saved):
    """Loosening is never kept for later: it fails with the error, the switch stays on, and nothing in
    the log says that trading resumed. ``saved``: whether the switch itself is on disk or only here."""
    if saved:
        three.kill(True)
    with full_disk():
        if not saved:
            three.kill(True)
        with pytest.raises(OSError):
            three.kill(False, source="dashboard")
        assert three.kill_on() and _switches() == [True]
    three.reconcile()                                  # room again: what was kept is written, and it is "on"
    assert kept.status() is None and json.loads((state.home() / "kill.json").read_text())["on"] is True
    three.kill(False, source="dashboard")
    three.reconcile()
    assert not three.kill_on() and _switches() == [True, False]
    assert json.loads((state.home() / "kill.json").read_text())["on"] is False


def test_a_switch_that_was_only_kept_is_not_written_over_a_later_resume(three):
    """Room again, and you resume before the next round could write the kept "on"."""
    with full_disk():
        three.kill(True)
    three.kill(False, source="dashboard")
    assert three.kill_on() is False
    three.reconcile()
    assert kept.status() is None and three.kill_on() is False and _switches() == [True, False]
    assert json.loads((state.home() / "kill.json").read_text())["on"] is False


def test_allowing_new_trades_again_is_refused_while_it_cannot_be_saved(t):  # noqa: F811
    t.set_stop_entries(True)
    with full_disk(), pytest.raises(OSError):
        t.set_stop_entries(False, source="dashboard")
    assert t.stop_entries_state()["on"]


def test_a_stop_of_new_trades_that_ends_while_the_disk_is_full_stops_nothing(three, monkeypatch):
    three.set_stop_entries(True, 60)
    monkeypatch.setattr(three, "_stop_entries_raw", lambda: {"on": True, "at": 1, "until": int(time.time()) - 5})
    with full_disk():
        assert three.stop_entries_state()["on"] is False and three.summary()["not_saved"] is not None
        assert len(three.kill(True)["closed"]) == 3


def test_new_trades_can_be_stopped_when_not_even_the_empty_lock_file_fits(t, monkeypatch):  # noqa: F811
    real = open

    def no_new_file(p, *a, **k):
        if str(p).endswith(".lock"):
            raise OSError(28, "No space left on device")
        return real(p, *a, **k)
    monkeypatch.setattr(trader, "open", no_new_file, raising=False)
    with full_disk():
        t.set_stop_entries(True)
        assert t.stop_entries_state()["on"] and t.summary()["not_saved"]
    t.reconcile()
    assert json.loads((state.home() / trader.STOP_ENTRIES).read_text())["on"] is True
