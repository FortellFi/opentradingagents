"""A change to the activity log shows (dashboard/logchain.py).

Edited, added and removed entries are named; a crash at any moment, an older version writing beside
this one and several programs writing at once are never mistaken for an edit; nothing about the link
stops or holds up an entry; every reader still sees the entries exactly as before; and a log rebuilt
from scratch no longer fits the code the person has."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from dashboard import accounts, alerts, kept, logchain, review, state, testplan, trader, waiting, whatif

ROOT = Path(__file__).resolve().parents[1]
TRADES = "trades.jsonl"


def _fill(n=5):
    for i in range(n):
        trader._journal("opened", symbol="ZEPH", strategy="sample-trend", i=i)
    state.journal("built", strategy="sample-trend", source="cli")
    state.record_run("sample-trend", metrics={"return_pct": 1.0})


def _lines(name=TRADES):
    return (state.home() / name).read_text().splitlines()


def _save(lines, name=TRADES):
    (state.home() / name).write_text("\n".join(lines) + "\n")


def _bad(where):
    got = logchain.check()
    assert got["ok"] is False and got["says"].startswith("Activity log changed: "), got
    assert where in [m["line"] for m in got["mismatches"] if m["file"] == TRADES], got["mismatches"]
    return got


def _open(why=None):
    """Not an edit, and not "unchanged" either."""
    got = logchain.check()
    assert got["state"] == "not_checked" and got["ok"] is None and got["mismatches"] == [], got
    assert "changed" not in got["says"], got["says"]
    if why:
        assert {m["why"] for m in got["not_checked"]} == set(why), got["not_checked"]
    return got


def test_every_new_entry_is_linked_and_the_log_says_since_when():
    assert logchain.check()["ok"] is None
    _fill()
    got = logchain.check()
    assert got["ok"] is True
    assert got["says"] == f"Activity log unchanged since {logchain._moment(int(time.time()), '%d %b %Y')}."
    assert [len(_lines(n)) for n in (TRADES, "journal.jsonl", "runs.jsonl")] == [5, 3, 1]   # the journal announces the others


def test_an_edited_entry_is_named():
    _fill()
    rows = _lines()
    rows[2] = rows[2].replace("ZEPH", "OTHR")
    _save(rows)
    assert "line 3 of the trade log (opened" in _bad(3)["says"]


def test_an_edit_of_the_very_first_entry_is_said_once():
    _fill()
    _edit(0)
    assert [m["why"] for m in _bad(1)["mismatches"]] == ["changed"]


def test_a_removed_entry_is_named():
    _fill()
    rows = _lines()
    del rows[2]
    _save(rows)
    _bad(2)                      # the one before the gap no longer fits the one after it


def test_an_entry_added_in_the_middle_is_named():
    _fill()
    rows = _lines()
    rows.insert(2, json.dumps({"at": 1766400000, "event": "closed", "pnl": 900}))
    _save(rows)              # one an older version wrote at the very same moment would look like this
    got = _open(["no_link"])
    assert got["not_checked"][0]["line"] == 3 and "somebody added it by hand" in got["says"]


def test_an_entry_added_with_a_code_that_fits_is_never_unchanged():
    # made by somebody who knows the program and links it as if it had crossed another one
    _fill()
    rows = [x.encode() + b"\n" for x in _lines()]
    forged = {"at": 1766400000, "event": "closed", "pnl": 900, logchain.FIELD: logchain.digest(rows[1])}
    for extra, state_ in (({}, "edited"), ({logchain.UNSURE: "lock"}, "not_checked")):
        _save([*_lines()[:2], json.dumps({**forged, **extra}), *[x.decode().strip() for x in rows[2:]]])
        assert logchain.check()["state"] == state_
        _save([x.decode().strip() for x in rows])
    assert logchain.check()["state"] == "unchanged"


def test_two_entries_that_changed_places_are_named():
    _fill()
    rows = _lines()
    rows[1], rows[2] = rows[2], rows[1]
    _save(rows)
    _bad(1)


def test_an_entry_added_at_the_end_by_hand_is_named_even_after_the_next_real_one():
    # it looks the same as one an older version wrote, so it is said, and it is not called an edit
    _fill()
    with open(state.home() / TRADES, "a") as f:
        f.write(json.dumps({"at": 1766400000, "event": "closed", "pnl": 900}) + "\n")
    assert _open(["no_link"])["not_checked"][0]["line"] == 6
    trader._journal("opened", symbol="ZEPH")
    got = _open(["no_link"])
    assert got["not_checked"][0]["line"] == 6 and "somebody added it by hand" in got["says"]
    _edit(5, was="900", now="100")                 # held by the next entry from then on
    _bad(6)


def test_the_newest_entry_edited_or_cut_off_shows():
    _fill()
    whole = _lines()
    _save(whole[:-1] + [whole[-1].replace("ZEPH", "OTHR")])
    assert _bad(5)["mismatches"][0]["why"] == "newest"
    trader._journal("opened", symbol="ZEPH")
    _bad(5)                      # and it goes on showing once another entry is written
    _save(whole[:-2])
    _bad(3)
    (state.home() / TRADES).unlink()
    assert "removed" in logchain.check()["says"]
    trader._journal("opened", symbol="ZEPH")
    assert "removed" in logchain.check()["says"]


def test_old_entries_without_links_are_left_alone_and_held_from_now_on():
    old = "".join(json.dumps({"at": 100 + i, "event": "opened", "i": i}) + "\n" for i in range(50))
    (state.home() / TRADES).write_text(old)
    trader._journal("closed", symbol="ZEPH")
    assert (state.home() / TRADES).read_text().startswith(old)      # not one old byte changed
    got = logchain.check()
    assert got["ok"] is True and got["since"] >= int(time.time()) - 5
    rows = _lines()
    rows[7] = rows[7].replace('"i": 7', '"i": 8')
    _save(rows)
    _bad(50)


def test_a_line_cut_off_by_a_crash_is_not_a_change_but_an_edit_before_it_is():
    _fill(3)
    p = state.home() / TRADES
    with open(p, "a") as f:
        f.write('{"at": 1766400000, "chain": "ab')
    trader._journal("opened", symbol="ZEPH", i=9)
    trader._journal("opened", symbol="ZEPH", i=10)
    assert "was cut off, probably by a crash" in _open(["cut"])["says"]
    rows = _lines()
    rows[2] = rows[2].replace("ZEPH", "OTHR")
    _save(rows)
    got = logchain.check()
    assert got["state"] == "edited" and [m["why"] for m in got["mismatches"]] == ["changed"]


def test_many_programs_writing_at_once_keep_one_chain(monkeypatch):
    """Everybody waits for the lock here, however slow the computer is. A writer that gives up after a
    moment is the test below (``test_programs_that_do_not_get_the_lock...``)."""
    monkeypatch.setattr(logchain, "LOCK_S", 60)
    code = ("import sys; sys.path.insert(0, %r)\n"
            "from dashboard import logchain, state, trader\n"
            "logchain.LOCK_S = 60\n"
            "for i in range(120):\n"
            "    trader._journal('opened', who=sys.argv[1], i=i, pad='x' * 700)\n"
            "    state.journal('built', who=sys.argv[1], i=i)\n") % str(ROOT)
    procs = [subprocess.Popen([sys.executable, "-c", code, str(n)]) for n in range(5)]
    seen = []                    # looked at all the time while they write: never a false alarm
    while any(p.poll() is None for p in procs):
        logchain.new_code()
        seen.append(logchain.check())
    assert all(g["ok"] is not False for g in seen), [g["says"] for g in seen if g["ok"] is False][:3]
    assert [p.wait(60) for p in procs] == [0] * 5
    got = logchain.check()
    assert got["ok"] is True and [len(_lines(TRADES)), len(_lines("journal.jsonl"))] == [600, 601 + len(seen)], got


def test_a_log_that_stays_locked_never_holds_up_the_writer(monkeypatch):
    if logchain.fcntl is None:
        pytest.skip("no file locks here")
    monkeypatch.setattr(logchain, "LOCK_S", 0.05)
    _fill(1)
    with open(state.home() / TRADES, "rb") as f:
        logchain.fcntl.flock(f, logchain.fcntl.LOCK_EX)
        t = time.monotonic()
        trader._journal("closed", symbol="ZEPH")
        assert time.monotonic() - t < 1
    assert len(_lines()) == 2


def test_the_readers_see_the_entries_as_before():
    _fill(2)
    assert all(logchain.FIELD not in r for r in trader.journal(10) + state.read_journal() + state.read_runs())
    assert logchain.FIELD not in trader._journal("note", a=1)
    assert len(review._read_jsonl(state.home() / TRADES)) == 3


def test_a_line_cut_off_in_the_other_two_logs_does_not_stop_their_readers():
    _fill(1)
    for name in ("journal.jsonl", "runs.jsonl"):
        with open(state.home() / name, "a") as f:
            f.write('{"at": 17')
    assert len(state.read_journal()) == 1 and len(state.read_runs()) == 1
    state.journal("built", strategy="x")
    assert len(state.read_journal()) == 2 and _open(["cut"])


def _rebuild(name, change, note=True):
    """What somebody who knows the program would do: edit, link every later line again, and write
    the note of the newest line too."""
    region, out, line = b"", b"", b""
    for old in (state.home() / name).read_bytes().splitlines(keepends=True):
        row = change(json.loads(old), out)
        row[logchain.FIELD] = logchain.digest(region)
        region = line = (json.dumps(row, sort_keys=True) + "\n").encode()
        out += line
    (state.home() / name).write_bytes(out)
    if note:
        _note(name).write_text(json.dumps({"start": len(out) - len(line), "end": len(out), "hash": logchain.digest(line)}))


def test_all_logs_rebuilt_together_pass_the_check_but_not_the_code_the_person_holds():
    _fill()
    code = logchain.new_code()["code"]
    trader._journal("closed", symbol="ZEPH")
    assert logchain.find_code(code.lower())["ok"] is True
    size = json.loads(_lines("journal.jsonl")[-1])["logs"][TRADES]["size"]
    _rebuild(TRADES, lambda r, _: {**r, "symbol": "OTHR"})
    got = logchain.find_code(code)
    assert got["ok"] is False and "trade log changed since" in got["says"]
    data = (state.home() / TRADES).read_bytes()

    def forge(r, before):
        if "logs" in r:
            r["logs"][TRADES] = {"size": size, "hash": logchain.digest(data[:size])}
            r["logs"]["journal.jsonl"] = {"size": len(before), "hash": logchain.digest(before)}
        if r.get("file") == TRADES:
            r["first"] = logchain.digest(data.splitlines(keepends=True)[0])
        return r
    _rebuild("journal.jsonl", forge)
    assert logchain.check()["ok"] is True, logchain.check()   # honest: the files alone cannot tell
    got = logchain.find_code(code)
    assert got["ok"] is False and "rewritten" in got["says"]


def _daily():
    now = time.time()
    return alerts.text_of(alerts._with_log_code(alerts.daily_summary([], now, 0, False)), False, now)


def test_the_daily_message_carries_the_code():
    _fill()
    words = _daily()
    code = logchain.check()["last_code"]["code"]
    assert f"Log code {code}" in words and "activity log" not in words, words
    assert logchain.find_code(code)["ok"] is True
    with open(state.home() / TRADES, "a") as f:
        f.write(json.dumps({"at": 1766400000, "event": "opened"}) + "\n")
    assert "could not be checked" in _daily() and "was changed" not in _daily()
    _edit(1)
    assert "The activity log was changed" in _daily()


def test_the_daily_message_is_sent_with_it(monkeypatch):
    """Through the worker, so the code really leaves this computer."""
    _fill()
    sent = []
    w = object.__new__(alerts.Worker)
    w.st = {"daily": {}}
    w.enqueue = lambda msg, conf: sent.append(msg)
    now = time.time()
    conf = {"daily_at": time.strftime("%H:%M", time.localtime(now)), "channels": {"phone": {"levels": {"daily": True}}}}
    w._daily(conf, now, lambda: [])
    assert len(sent) == 1 and any(x.startswith("Log code ") for x in sent[0]["lines"])


def test_a_check_that_fails_is_said_everywhere_and_never_reads_as_unchanged(monkeypatch, api, capsys):
    from dashboard import cli
    _fill()
    monkeypatch.setattr(logchain, "_look", lambda: 1 / 0)
    assert logchain.check()["says"].startswith("The activity log could not be checked")
    status, got = api("/api/log-check")
    assert status == 200 and got["ok"] is False and got["state"] == "failed"
    with pytest.raises(SystemExit) as e:
        cli.main(["log-check"])
    assert e.value.code == 1 and "could not be checked" in capsys.readouterr().out
    monkeypatch.setattr(logchain, "new_code", lambda *a: 1 / 0)
    assert "could not be checked" in _daily() and "Log code" not in _daily()


def test_the_page_reads_it(api):
    _fill()
    status, got = api("/api/log-check")
    assert status == 200 and got["ok"] is True and got["honest"]


def _exit_of(*argv):
    from dashboard import cli
    try:
        cli.main(["log-check", *argv])
    except SystemExit as e:
        return e.code or 0
    return 0


def test_the_command_ends_differently_for_each_answer(capsys, monkeypatch):
    """0 unchanged, 1 changed or the check failed, 2 a part could not be checked: a script that only looks at
    the exit code never takes the last one for fine."""
    assert _exit_of() == 0                                   # nothing to check yet
    _fill()
    assert _exit_of() == 0
    code = logchain.new_code()["code"]
    with open(state.home() / TRADES, "a") as f:
        f.write(json.dumps({"at": 1766400000, "event": "opened"}) + "\n")
    assert logchain.check()["state"] == "not_checked" and _exit_of() == 2
    assert _exit_of("--code", code) == 0                     # what the code covers is still as it was
    assert _exit_of("--code", "AAAA-BBBB-CCCC") == 1
    _edit(1)
    assert _exit_of() == 1 and _exit_of("--code", code) == 1
    monkeypatch.setattr(logchain, "_look", lambda: 1 / 0)
    assert _exit_of() == 1
    capsys.readouterr()
    assert _exit_of("--help") == 0
    said = " ".join(capsys.readouterr().out.split())
    assert "exit code: 0 unchanged, 1 changed or the check failed, 2 a part could not be checked" in said


def test_the_command_fails_when_the_log_does_not_match(capsys):
    from dashboard import cli
    _fill()
    cli.main(["log-check"])
    rows = _lines()
    rows[1] = rows[1].replace("ZEPH", "OTHR")
    _save(rows)
    with pytest.raises(SystemExit) as e:
        cli.main(["log-check"])
    assert e.value.code == 1
    capsys.readouterr()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_activity_page_shows_one_line():
    src = (ROOT / "dashboard/static/logcheck.js").read_text()
    src = re.sub(r"^import .*$", "", src, flags=re.M).replace("export ", "")
    head = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n"
            "const getJSON = async () => ({}), itip = t => t ? `<i>${esc(t)}</i>` : '';\n")
    _fill()
    logchain.new_code()
    ok = logchain.check()
    bad = {**ok, "ok": False, "state": "edited", "says": "does not match: <b>x</b>"}
    part = {**ok, "ok": None, "state": "not_checked"}
    new = {"state": "something new", "says": "?"}
    tail = f"for (const d of [null, {json.dumps(ok)}, {json.dumps(bad)}, {json.dumps(part)}, {json.dumps(new)}]) {{ LC.data = d; console.log(logCheckLine()); }}"
    out = subprocess.run(["node", "-e", head + src + tail], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    empty, fine, wrong, partly, odd = out.stdout.strip().splitlines()
    assert empty == '<p class="ap-log" id="log-check"></p>'
    assert ok["says"] in fine and ok["last_code"]["code"] in fine and "role" not in fine
    assert 'class="ap-log bad"' in wrong and 'role="alert"' in wrong and "&lt;b>" in wrong
    assert 'class="ap-log warn"' in partly and "role" not in partly
    assert 'class="ap-log bad"' in odd                        # an answer it does not know is not fine
    page = (ROOT / "dashboard/static/desk-v3.js").read_text()
    assert "${logCheckLine()}\n    ${apFilters(all)}" in page


# ------------------------------------------------------------------ ways round the check

def _edit(n, name=TRADES, was="ZEPH", now="OTHR"):
    rows = _lines(name)
    assert was in rows[n]
    rows[n] = rows[n].replace(was, now)
    _save(rows, name)


def _note(name=TRADES):
    return state.home() / f".{name}.head"


def test_a_cut_tail_never_reads_as_unchanged_when_the_note_is_deleted_with_it():
    # a lost note alone (a copy without hidden files) looks the same, so it is not called an edit
    _fill()
    _save(_lines()[:-2])
    _note().unlink()
    _open(["no_note"])
    trader._journal("closed", symbol="ZEPH")
    trader._journal("closed", symbol="ZEPH")
    _open(["no_note"])                              # said for good, also when a new note is there


def test_a_cut_tail_whose_note_is_deleted_shows_as_an_edit_once_a_code_was_made():
    _fill()
    logchain.new_code()
    _save(_lines()[:-2])
    _note().unlink()
    assert logchain.check()["state"] == "edited"


def test_a_half_deleted_newest_line_shows():
    _fill()
    p = state.home() / TRADES
    p.write_bytes(p.read_bytes()[:-30])
    assert logchain.check()["ok"] is False
    trader._journal("closed", symbol="ZEPH")
    assert logchain.check()["ok"] is False


@pytest.mark.parametrize("name", [TRADES, "runs.jsonl", "journal.jsonl"])
@pytest.mark.parametrize("empty", [True, False])
def test_a_log_removed_or_emptied_with_its_note_shows(name, empty):
    _fill()
    (state.home() / name).write_text("") if empty else (state.home() / name).unlink()
    _note(name).unlink()
    assert logchain.check()["ok"] is False
    trader._journal("closed", symbol="OTHR")
    state.journal("built", strategy="other")
    state.record_run("other-trend")
    assert logchain.check()["ok"] is False


def test_a_rebuilt_trade_log_shows_by_itself_once_a_code_was_made():
    _fill()
    logchain.new_code()
    _rebuild(TRADES, lambda r, _: {**r, "symbol": "OTHR"})
    assert logchain.check()["ok"] is False
    logchain.new_code()                     # a later code does not cover it up
    assert logchain.check()["ok"] is False


def test_the_programs_own_marks_stay_out_of_the_agent_log_readers():
    _fill()
    logchain.new_code()
    _edit(1)
    logchain.check()
    assert [e["event"] for e in state.read_journal()] == ["built"]


@pytest.mark.parametrize("n", [1, 3, -1])       # before the first one, after it, and the newest entry
def test_a_second_edit_is_listed_beside_the_first(n):
    _fill()
    _edit(2)
    assert len(logchain.check()["mismatches"]) == 1
    _edit(n)
    trader._journal("closed", symbol="ZEPH")
    got = logchain.check()
    assert got["ok"] is False and len(got["mismatches"]) == 2


def test_links_made_good_again_do_not_fit_an_older_mark():
    _fill()
    code = logchain.new_code()["code"]
    _edit(1)
    assert logchain.find_code(code)["ok"] is False
    _rebuild(TRADES, lambda r, _: r)                      # links made good again around the edit
    got = logchain.check()
    assert got["ok"] is False and any(m["why"] == "mark" for m in got["mismatches"])


def test_the_check_only_reads():
    _fill()
    _edit(1)
    files = lambda: {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in state.home().iterdir()}
    before = files()
    for _ in range(3):
        assert len(logchain.check()["mismatches"]) == 1
    assert files() == before


def test_an_edit_that_keeps_the_size_and_the_time_of_the_file_shows():
    _fill()
    assert logchain.check()["ok"] is True
    p = state.home() / TRADES
    st = p.stat()
    _edit(1)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert p.stat().st_size == st.st_size and logchain.check()["ok"] is False


BAD = ['[]', '7', 'null', '"x"', '{"at": "soon", "event": "opened"}', '{"at": 1e400, "event": 5}', '{"event": {}}',
       '{"at": true}', '{"at": -5, "event": "opened"}', '{"at": 99999999999999, "event": "opened"}', "[" * 100000,
       '{"a":' * 50000, "\x00\xff", '{"at": ' + "9" * 5000 + "}",
       '{"at": ' + "9" * 400 + ', "event": "opened", "connection": "demo"}']   # a number no float can hold


@pytest.mark.parametrize("name", [TRADES, "journal.jsonl", "runs.jsonl"])
@pytest.mark.parametrize("bad", BAD, ids=range(len(BAD)))
def test_a_malformed_line_is_a_mismatch_and_nothing_stops(name, bad):
    _fill(2)
    with open(state.home() / name, "a", encoding="latin-1") as f:
        f.write(bad + "\n")
    got = logchain.check()
    cut = not bad.endswith("}") and bad.startswith("{")          # reads as cut off by a crash
    assert got["state"] == ("not_checked" if cut else "edited"), got
    _fill(1)
    assert trader.journal(1)[0]["event"] == "opened" and state.read_journal()
    # every other reader of a log goes on too, and finds the entry after the bad line
    assert state.read_runs()[-1]["strategy"] == "sample-trend"
    assert review._trade_log(state.home())[-1]["event"] == whatif._read_jsonl(state.home() / TRADES)[-1]["event"] == "opened"
    whatif.not_traded(whatif._read_jsonl(state.home() / TRADES), [])
    testplan.trace(), accounts._gone_connections({})
    look = lambda since: waiting.wait(state.home(), list(waiting.KINDS), since=since, timeout_min=1e-6)   # noqa: E731
    at = look(None)["cursor"]
    with open(state.home() / name, "a", encoding="latin-1") as f:
        f.write(bad + "\n")
    look(at)
    assert logchain.check()["state"] == ("not_checked" if cut else "edited")


@pytest.mark.parametrize("change", [
    {"at": None}, {"at": "x"}, {"logs": 5}, {"logs": {TRADES: 5}}, {"logs": {TRADES: {"size": "x", "hash": 1}}}, {"logs": {}},
    {"logs": {TRADES: {"size": -1}}}, {"file": "../x"}, {"file": {}}, {"event": ["x"]}])
def test_a_field_of_the_wrong_kind_in_its_own_lines_never_breaks_the_check(change):
    _fill(2)
    _edit(0)
    logchain.check()
    logchain.new_code()
    _rebuild("journal.jsonl", lambda r, _: {**r, **{k: v for k, v in change.items()}} if r["event"].startswith("log_") else r)
    got = logchain.check()
    assert got["ok"] is False and not got.get("failed"), got
    logchain.find_code("ABCD-EFGH-IJKL")


@pytest.mark.parametrize("note", ["", "[]", "{", '{"start": "a"}', '{"start": 0, "end": -4, "hash": "x"}', "[" * 100000])
def test_a_note_that_cannot_be_read_counts_as_missing(note):
    _fill(2)
    _note().write_text(note)
    _open(["no_note"])
    trader._journal("opened", symbol="ZEPH")
    _open(["no_note"])


def test_an_entry_is_written_whatever_goes_wrong_with_its_link(monkeypatch):
    _fill(2)
    with monkeypatch.context() as m:
        m.setattr(logchain, "_link", lambda *a: 1 / 0)
        trader._journal("closed", symbol="ZEPH")
    assert trader.journal(1)[0]["event"] == "closed"
    trader._journal("closed", symbol="ZEPH")
    _open(["link"])


STUCK = ("import fcntl, sys, time\nfs = [open(n, 'ab') for n in sys.argv[1:]]\n"
         "[fcntl.flock(f, fcntl.LOCK_EX) for f in fs]\nprint('held', flush=True)\ntime.sleep(60)")


@pytest.fixture
def stuck():
    """Another program holds the locks of the logs and does not let go."""
    _fill(1)
    p = subprocess.Popen([sys.executable, "-c", STUCK, *(str(state.home() / n) for n in logchain.WORDS)],
                         stdout=subprocess.PIPE)
    p.stdout.readline()
    yield
    p.kill()
    p.wait()


def test_a_stuck_lock_is_waited_for_once_and_not_by_every_thread(stuck):
    import threading
    t = time.monotonic()
    for i in range(10):
        trader._journal("closed", i=i)
        state.journal("built", i=i)
    assert time.monotonic() - t < 1.0                    # 0.2 s for each log once, not 20 times
    logchain._stuck.clear()
    ths = [threading.Thread(target=lambda: trader._journal("skipped")) for _ in range(8)]
    t = time.monotonic()
    [x.start() for x in ths]
    [x.join() for x in ths]
    assert time.monotonic() - t < 0.6                    # side by side, not one after the other
    assert sum(e["event"] == "closed" for e in trader.journal(100)) == 10


def test_a_lock_that_cannot_be_used_is_not_waited_for(monkeypatch):
    import errno
    def no_locks(*a):
        raise OSError(errno.ENOTSUP, "not supported here")
    monkeypatch.setattr(logchain.fcntl, "flock", no_locks)
    t = time.monotonic()
    trader._journal("closed")
    assert time.monotonic() - t < 0.1 and trader.journal(1)[0]["event"] == "closed"


def test_the_list_of_mismatches_is_short_and_says_how_many_there_are():
    _fill(130)
    _save([r.replace("ZEPH", "OTHR") if i % 2 else r for i, r in enumerate(_lines())])
    got = logchain.check()
    assert len(got["mismatches"]) == 50 and got["count"] == 65 and "64 more" in got["says"]


# ------------------------------------------------------------------ an older version beside this one

def _older(event="opened", name=TRADES, **fields):
    """What a version without the log check does: one plain line at the end, no lock, no note."""
    with open(state.home() / name, "a") as f:
        f.write(json.dumps({"at": int(time.time()), "event": event, **fields}, sort_keys=True) + "\n")


def test_entries_of_an_older_version_are_not_checked_since_and_never_an_edit():
    _fill()
    for i in range(30):
        _older(i=i)
    got = _open(["no_link"])
    assert got["says"].startswith("Activity log not checked since ") and "older version" in got["says"]
    assert [(m["line"], m["to"]) for m in got["not_checked"]] == [(6, 35)]          # one thing to say, not 30
    trader._journal("opened", symbol="ZEPH")                                        # updated again
    assert _open(["no_link"])["says"].startswith("Activity log not fully checked: ")
    _older(name="journal.jsonl", event="built")
    assert len(_open(["no_link"])["not_checked"]) == 2
    _edit(2)                                                                        # an edit still shows
    _bad(3)


def test_an_older_version_that_glued_its_entry_to_a_cut_off_one_is_no_edit():
    _fill(2)
    with open(state.home() / "journal.jsonl", "a") as f:
        f.write('{"at": 17664')
    _older(name="journal.jsonl", event="built")
    _open(["cut"])


def test_an_older_version_writing_at_the_same_time_is_no_edit():
    new = ("import sys; sys.path.insert(0, %r)\nfrom dashboard import trader\n"
           "for i in range(250): trader._journal('opened', i=i, pad='x' * 300)\n") % str(ROOT)
    old = ("import json, sys, time\nfor i in range(600):\n"
           "    with open(sys.argv[1], 'a') as f: f.write(json.dumps({'at': int(time.time()), 'event': 'opened', 'i': i}) + '\\n')\n"
           "    time.sleep(0.0002)\n")
    _fill(1)
    procs = [subprocess.Popen([sys.executable, "-c", new]) for _ in range(2)]
    procs.append(subprocess.Popen([sys.executable, "-c", old, str(state.home() / TRADES)]))
    assert [p.wait(60) for p in procs] == [0, 0, 0]
    assert len(_lines()) == 1101
    _open(["no_link"])


def _grown(n=60):
    """A log from before the check existed, and what this version wrote behind it."""
    (state.home() / TRADES).write_text("".join(
        json.dumps({"at": 1766300000 + i, "event": "opened", "symbol": "ZEPH", "i": i}) + "\n" for i in range(n)))
    _fill(3)
    assert logchain.check()["state"] == "unchanged"
    return _lines()


@pytest.mark.parametrize("more", [1, 3])
def test_an_entry_added_just_before_the_first_linked_one_is_said(more):
    """The first linked line holds the whole older file. A line that came in right before it looks the same
    as one an older version wrote at that very moment: not an edit, and never "unchanged"."""
    rows = _grown()
    added = [json.dumps({"at": 1766400000, "event": "closed", "pnl": 900, "i": i}) for i in range(more)]
    _save([*rows[:60], "", *rows[60:]])                                 # an empty line says nothing
    assert logchain.check()["state"] == "unchanged"
    _save([*rows[:60], *added, *rows[60:]])
    got = _open(["no_link"])
    assert [(m["line"], m["to"]) for m in got["not_checked"]] == [(61, 60 + more)], got["not_checked"]
    trader._journal("closed", symbol="ZEPH")
    assert _open(["no_link"])["not_checked"][0]["line"] == 61           # said for good


def test_what_is_no_entry_before_the_first_linked_one_is_an_edit():
    rows = _grown()
    _save([*rows[:60], "tidied by hand", *rows[60:]])
    assert logchain.check()["state"] == "edited"


@pytest.mark.parametrize("back", [1, 5, logchain.LOOK_BACK - 1, logchain.LOOK_BACK, logchain.LOOK_BACK + 5])
def test_an_entry_added_further_up_in_the_older_part_is_an_edit(back):
    rows = _grown()
    _save([*rows[:60 - back], json.dumps({"at": 1766400000, "event": "closed", "pnl": 900}), *rows[60 - back:]])
    assert logchain.check()["state"] == "edited"


def test_more_entries_than_two_programs_can_cross_are_an_edit():
    rows = _grown()
    many = [json.dumps({"at": 1766400000, "event": "closed", "i": i}) for i in range(logchain.LOOK_BACK + 1)]
    _save([*rows[:60], *many, *rows[60:]])
    assert logchain.check()["state"] == "edited"


# ------------------------------------------------------------------ writing without the lock

def _overtaken(monkeypatch, n):
    """One program is paused while it holds the lock of the trade log, and another writes ``n`` entries
    without waiting. Then everything goes on as usual. Returns the number of the paused program's line."""
    _fill(3)
    whole, path, first = logchain.kept.whole, state.home() / "trades.jsonl", [True]

    def paused(f, data):
        if first and first.pop():
            with monkeypatch.context() as m:
                m.setattr(logchain, "LOCK_S", 0)
                for i in range(n):
                    logchain.append(path, {"at": 1766400000 + i, "event": "opened", "i": i})
        whole(f, data)
    with monkeypatch.context() as m:
        m.setattr(logchain.kept, "whole", paused)
        trader._journal("closed", symbol="ZEPH")
    logchain._stuck.clear()
    trader._journal("opened", symbol="NODE")
    rows = [json.loads(x) for x in _lines()]
    held = next(i for i, r in enumerate(rows, 1) if r["event"] == "closed")
    assert held == len(rows) - 1 and logchain.UNSURE not in rows[held - 1]            # it had the lock
    assert sum(r.get(logchain.UNSURE) == "lock" for r in rows) == n
    return held


@pytest.mark.parametrize("n", [1, logchain.LOOK_BACK, logchain.LOOK_BACK + 1, 4 * logchain.LOOK_BACK])
def test_a_program_paused_while_it_holds_the_lock_is_not_an_edit(monkeypatch, n):
    held = _overtaken(monkeypatch, n)
    got = logchain.check()
    assert got["mismatches"] == [], got["says"]
    assert got["state"] == "not_checked" and held in [m["line"] for m in got["not_checked"]]   # said, not hidden


@pytest.mark.parametrize("which", ["before", "held", "last overtaking"])
def test_an_edit_beside_a_paused_program_still_shows(monkeypatch, which):
    held = _overtaken(monkeypatch, 4 * logchain.LOOK_BACK)
    rows = _lines()
    at = {"before": 2, "held": held - 1, "last overtaking": held - 2}[which]
    rows[at] = rows[at].replace('"event": "', '"event": "x', 1)
    _save(rows)
    assert logchain.check()["ok"] is not True
    if which != "last overtaking":      # the line after it had the lock, or is the only one that can tell
        assert logchain.check()["state"] == "edited"


def test_programs_that_do_not_get_the_lock_never_look_like_an_edit():
    """The worst case: nobody waits, four programs write over each other's back. What came in between
    is worked out from the links and said, and an edit still shows."""
    code = ("import sys; sys.path.insert(0, %r)\nfrom dashboard import logchain, state, trader\n"
            "import time; logchain.LOCK_S = 0\n"
            "for i in range(200):\n    trader._journal('opened', who=sys.argv[1], i=i, pad='x' * 200)\n") % str(ROOT)
    _fill(1)
    procs = [subprocess.Popen([sys.executable, "-c", code, str(n)]) for n in range(4)]
    assert [p.wait(60) for p in procs] == [0] * 4
    got = logchain.check()
    assert got["mismatches"] == [] and len(_lines()) == 801, got["says"]
    assert {m["why"] for m in got["not_checked"]} <= {"lock", "crossed"}
    _edit(400, was='"pad": "xx', now='"pad": "yy')
    assert logchain.check()["ok"] is not True


def test_a_line_seen_half_while_it_is_written_is_waited_for():
    """On Linux a write is seen page by page. The next writer took the half for a line that a crash cut
    off: it left an empty line and a link to half an entry, which could read as an edit."""
    _fill(2)
    p = state.home() / TRADES
    whole = json.dumps({"at": int(time.time()), "event": "opened", "i": 9}) + "\n"
    with open(p, "a") as f:
        f.write(whole[:20])
        f.flush()
        rest = threading.Timer(0.01, lambda: (f.write(whole[20:]), f.flush()))
        rest.start()
        trader._journal("closed", symbol="ZEPH")
        rest.join()
    assert "" not in _lines() and [json.loads(x)["event"] for x in _lines()][-2:] == ["opened", "closed"]
    _open(["no_link"])


# ------------------------------------------------------------------ a full disk (kept.py)

def test_entries_a_full_disk_refused_are_linked_when_they_are_written(monkeypatch):
    _fill(2)
    before = (state.home() / TRADES).read_bytes()

    def half(f, data):       # the disk takes a part of the line and no more
        f.write(data[:30])
        f.truncate(len(before))
        raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(kept, "whole", half)
        for i in range(3):
            trader._journal("closed", symbol="ZEPH", i=i)
        assert [e["i"] for e in trader.journal(3)] == [2, 1, 0]          # they count at once
        assert (state.home() / TRADES).read_bytes() == before
        assert logchain.check()["state"] == "unchanged"                 # what is on disk is as it was written
    assert kept.flush() is True
    assert [e["i"] for e in trader.journal(3)] == [2, 1, 0] and len(_lines()) == 5
    assert logchain.check()["state"] == "unchanged"
    _edit(3, was='"i": 1', now='"i": 7')
    assert logchain.check()["state"] == "edited"


def test_a_line_that_came_in_between_is_said_and_not_called_an_edit(monkeypatch):
    _fill(2)
    real, done, f_path = logchain._link, [], state.home() / TRADES

    def slow(f, size, gap, note):
        got = real(f, size, gap, note)
        if not done:                    # another program without the lock writes just before this line
            done.append(1)
            monkeypatch.setattr(logchain, "_stuck", {str(state.home() / TRADES): time.monotonic() + 60})
            logchain.append(f_path, {"at": int(time.time()), "event": "skipped", "symbol": "OTHR"})
        return got
    monkeypatch.setattr(logchain, "_link", slow)
    trader._journal("closed", symbol="ZEPH")
    assert [json.loads(x)["event"] for x in _lines()][-2:] == ["skipped", "closed"]
    _open(["crossed"])
    _edit(1)
    assert logchain.check()["state"] == "edited"


# ------------------------------------------------------------------ a crash at any moment

CRASH = """import os, sys
sys.path.insert(0, %r)
from dashboard import logchain, state, trader
left = [int(sys.argv[1])]
def step(real):
    def run(*a, **k):
        if left[0] == 0:
            os._exit(9)
        left[0] -= 1
        return real(*a, **k)
    return run
logchain._keep = step(logchain._keep)
logchain.digest = step(logchain.digest)
state.journal = step(state.journal)
trader._journal("closed", symbol="ZEPH")
""" % str(ROOT)


@pytest.mark.parametrize("start", ["new", "old", "linked"])
def test_a_crash_at_any_step_is_never_an_edit(start):
    if start == "old":
        (state.home() / TRADES).write_text('{"at": 1766400000, "event": "opened"}\n' * 3)
    elif start == "linked":
        _fill(2)
    before = {p.name: p.read_bytes() for p in state.home().iterdir() if p.is_file()}
    for step in range(40):
        for p in [*state.home().iterdir()]:
            if p.is_file():
                p.unlink()
        for name, data in before.items():
            (state.home() / name).write_bytes(data)
        code = subprocess.run([sys.executable, "-c", CRASH, str(step)]).returncode
        got = logchain.check()
        assert got["state"] in ("unchanged", "not_started"), (step, got["says"])
        trader._journal("opened", symbol="ZEPH")             # and it goes on as if nothing had been
        trader._journal("opened", symbol="ZEPH")
        assert logchain.check()["state"] == "unchanged", (step, logchain.check()["says"])
        if code == 0:
            break
    assert code == 0 and step > 2


def test_the_link_adds_no_new_way_to_fail(monkeypatch):
    """The note cannot be written, the journal cannot be written: the entry is, and nothing raises."""
    def full(*a, **k):
        raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", full)
        m.setattr(state, "journal", full)
        for i in range(3):
            trader._journal("closed", i=i)
    assert [e["i"] for e in trader.journal(9)] == [2, 1, 0]
    assert logchain.check()["mismatches"] == []


def test_the_kill_switch_closes_at_once_while_another_program_holds_every_log(stuck, monkeypatch):
    from dashboard import secrets
    from dashboard.adapters import fake
    monkeypatch.setattr(secrets, "save", lambda n, s: None)
    monkeypatch.setattr(secrets, "load", lambda n: {"api_key": "k", "secret": "s"})
    fake.reset(balance=10_000, prices={"ZEPHUSDT": 100.0, "NODEUSDT": 100.0, "GLIDUSDT": 100.0})
    t = trader.Trader(state.load_config())
    t.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    held = {}
    for m in ("ZEPHUSDT", "NODEUSDT", "GLIDUSDT"):
        fake.BOOK["positions"][m] = {"side": "long", "qty": 1.0, "entry": 100.0}
        held[f"test:{m}"] = {"connection": "test", "strategy": "sample-trend", "symbol": m, "side": "long", "qty": 1.0,
                             "entry": 100.0, "stop": 90.0, "target": None, "opened_at": int(time.time()), "order_id": m}
    t._save_positions(held)
    logchain._stuck.clear()
    at = time.monotonic()
    t.kill(True)
    assert time.monotonic() - at < 1.5 and fake.BOOK["positions"] == {} and t.positions() == {}
