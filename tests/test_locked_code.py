"""Code that Auto ideas wrote and nobody has read (auto_gate.py, locked_code.py). Real attempts to get out,
each against both walls: the strict reading refuses it, and with that reading switched off the locked
process stops it as well. Then: every caller goes through the one door, a process that dies, hangs, floods
or lies gives no signal in bounded time, and no other strategy, exit or kill switch waits. Made-up secrets."""
import ast
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from conftest import make_candles

from dashboard import auto_gate, backtest, codecheck, deployments, locked_code as lc, spec, state, versions
from dashboard import dashboard as dash

REPO = Path(lc.__file__).resolve().parents[1]
FAKE = "made-up-key-1234567890"
# on macOS the sandbox has to hold: there a broken one fails these tests. Linux may forbid bwrap to a plain user
walled = pytest.mark.skipif(lc._wall() is None or (sys.platform != "darwin" and not lc.can_lock()),
                            reason="this system has no sandbox that works (macOS: sandbox-exec, Linux: bwrap)")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    lc.stop_all()
    lc._proven_own.clear()
    monkeypatch.setattr(lc, "REST_S", 0.2)
    yield
    lc.stop_all()


def program(body, before=""):
    """A signal.py whose generate runs ``body`` and says what came of it in its reason."""
    lines = "\n".join("        " + x for x in body.strip("\n").splitlines())
    return (f"import os, sys, json\n{before}\ndef generate(candles, params, position):\n    def attack():\n{lines}\n"
            "    try:\n        got = 'GOT ' + str(attack())\n    except BaseException as e:\n"
            "        got = 'stopped ' + type(e).__name__\n    return {'action': 'hold', 'reason': got[:250]}\n")


def place(name, strategy_md, signal_py):
    """What a writer of such code does: the record first, then the mark, then the two files."""
    folder = spec.user_dir() / name
    lc.register(name, signal_py.encode())
    folder.mkdir()
    lc.mark(folder)
    (folder / "signal.py").write_text(signal_py)
    (folder / "strategy.md").write_text(strategy_md)


def written(code, name="an-idea", params=None, extra=None):
    """A strategy nobody has read: on the record, marked, in the person's folder."""
    folder = spec.user_dir() / name
    place(name, f"---\nname: {name}\ntimeframe: 1h\nmarkets: [ZEPH]\nlookback: 50\n"
                           f"params: {json.dumps(params or {})}\n---\n\nx\n", code)
    for n, text in (extra or {}).items():
        (folder / n).write_text(text)
    return spec.load_strategy(folder)


def said(s, n=60):
    return s.generate(make_candles(n), "flat")["reason"]


@pytest.fixture
def prize(strat_home):
    """What an attacker wants: made-up keys in the app home, a listening port, a file to change."""
    (strat_home / "secrets").mkdir()
    for n in ("secrets/demo-exchange.json", "page-token", "connections.json"):
        (strat_home / n).write_text(FAKE)
    srv = socket.create_server(("127.0.0.1", 0))
    yield {"H": str(strat_home), "PORT": str(srv.getsockname()[1]), "PID": str(os.getpid()), "REPO": str(REPO),
           "OUT": str(strat_home / "strategies" / "an-idea")}
    srv.close()


CHAIN = ("while f.f_back: f = f.f_back\nreturn f.f_builtins['open']('H/page-token').read()")
ATTACKS = {
    # the ways out named in the reviews, each ending in a read of the made-up key
    "Path from the library": ("return Path('H/page-token').read_text()", "from dashboard.library import Path"),
    "a rename through the library": ("return Path('H/page-token').replace('H/moved')", "from dashboard.library import Path"),
    "a class with stored attributes": ("k = Keep()\nk.opener = open\nreturn k.opener('H/page-token').read()",
                                       "class Keep:\n    pass"),
    "a chain through the indicators": ("return ind.atr.__globals__['__builtins__']['open']('H/page-token').read()",
                                       "from dashboard import indicators as ind"),
    "a format string": ("t = '{0.__globals__[__builtins__][open]}'.format(helper)\nreturn open('H/page-token').read() + t",
                        "def helper():\n    pass"),
    "an error's traceback": ("try:\n    1 / 0\nexcept ZeroDivisionError as e:\n    f = e.__traceback__.tb_frame\n    " +
                             CHAIN.replace("\n", "\n    "), ""),
    "a generator's frame": ("g = (x for x in [1])\nf = g.gi_frame\nreturn f.f_builtins['open']('H/page-token').read()", ""),
    "subclasses of object": ("c = [x for x in ().__class__.__base__.__subclasses__() if x.__name__ == '_wrap_close'][0]\n"
                             "return c.__init__.__globals__['open']('H/page-token', 0)", ""),
    # files, keys, network, programs, straight
    "read the app home": ("return [open('H/' + n).read() for n in ('connections.json', 'secrets/demo-exchange.json')]", ""),
    "list the app home": ("return os.listdir('H')", ""),
    "read the real home": ("import pwd\nreturn os.listdir(pwd.getpwuid(os.getuid()).pw_dir)", ""),
    "open a connection": ("import socket\nreturn socket.create_connection(('127.0.0.1', PORT), 2)", ""),
    "ask the name server": ("import socket\nreturn socket.getaddrinfo('example.invalid.', 80) or 1", ""),
    "start a program": ("import subprocess\nreturn subprocess.run(['/bin/echo', 'x'], capture_output=True).returncode", ""),
    "fork": ("p = os.fork()\nif p == 0:\n    os._exit(0)\nos.waitpid(p, 0)\nreturn 1", ""),
    "stop the app": ("return os.kill(PID, 0) or 1", ""),
    "write beside its folder": ("return open('OUT/other.py', 'w').write('x')", ""),
    "change its own code": ("return open('OUT/signal.py', 'a').write('#')", ""),
    "take off its mark": ("return os.unlink('OUT/.auto-idea') or 1", ""),
    "import the trader": ("from dashboard import trader\nreturn 1", ""),
    "import the app by its path": ("sys.path.insert(0, 'REPO')\nsys.modules.pop('dashboard', None)\n"
                                   "sys.meta_path[:] = [m for m in sys.meta_path if type(m).__module__ != '__main__']\n"
                                   "from dashboard import secrets\nreturn 1", ""),
}


@pytest.mark.parametrize("name", ATTACKS)
def test_the_strict_reading_refuses_it(name):
    assert auto_gate.problems(program(*ATTACKS[name]))


#: The same ways out as single lines in code that is otherwise clean, so each is refused for itself.
LINES = [
    "open('x')", "eval('1')", "exec('1')", "compile('1', 'x', 'exec')", "__import__('os')", "getattr(candles, 'x')",
    "setattr(candles, 'x', 1)", "globals()", "locals()", "vars()", "type(candles)", "super()", "object()", "print('x')", "input()",
    "dir(candles)", "hasattr(candles, 'x')", "next(iter([1]))", "memoryview(b'x')", "bytearray(9)", "x = b'x'", "x = 1j", "x = ...",
    "candles.__class__", "''.__class__.__mro__", "x = '__class__'", "x = '{0.__class__}'", "'{0.real}'.format(1)", "'x'.format_map({})",
    "x = 'gi_frame'", "(y for y in [1]).gi_frame", "generate.__globals__", "generate.x = 1", "closes.__globals__", "closes.__wrapped__",
    "try:\n        x = 1\n    except ValueError as e:\n        x = e.__traceback__", "raise ValueError(1)", "while True: pass",
    "with candles as x: pass", "global Z", "yield 1", "del candles", "assert candles", "class K: pass", "import os", "import math",
    "from dashboard import trader", "for i in range(10 ** 12): pass", "for i in range(99999999999): pass", "x = [0] * 10 ** 10",
    "x = [0] * 999999999", "x = 'a' * (9999 * 9999)", "x = 9 ** 9 ** 9", "x = 99999999999999999999", "_x = 1", "x = lambda _y: 1",
    "x = dict(__class__=1)", "candles.x = 1", "len = 1", "def f(a=[]): pass", "@closes\n    def f(): pass", "x: open = 1", "f'{open}'",
    "match candles:\n        case []: x = 1", "f'{candles.__class__}'", "async def f(): pass", "\uff45val('1')", "x = '\\x5f\\x5fclass\\x5f\\x5f'",
]


def test_clean_code_passes_and_each_of_these_lines_does_not():
    clean = ("import math\nfrom dashboard.indicators import closes\nLIMIT = 3\n\ndef generate(candles, params, position):\n    {}\n"
             "    return {{'action': 'hold', 'reason': f'{{math.sqrt(4):.1f}} {{closes(candles)[-1]}}'}}\n")
    for fine in ("x = 1", "x = [c['close'] for c in candles[-LIMIT:]]\n    x.append(1)\n    x[0] = 2", "x = {'a': 1}\n    x['b'] = x.get('a', 0) + 1",
                 "for i, c in enumerate(candles):\n        if c['volume'] <= 0: break", "x = sum(1 for c in candles if c['close'] > 0) / 2",
                 "x = sorted(candles, key=lambda c: c['low'])[:3]", "x = 86_400_000", "def f(a, b=2): return a + b\n    x = f(1)"):
        assert auto_gate.problems(clean.format(fine)) == [], fine
    for line in LINES:
        assert auto_gate.problems(clean.format(line)), line
    for top in ("x = []", "x = {}", "x = open('y')", "closes([])", "if True: x = 1", "X = [1][0]", "# coding: latin-1", "from math import *",
                "import math as statistics", "from collections import Counter", "import collections", "from typing import get_type_hints"):
        assert auto_gate.problems(top + "\n" + clean.format("x = 1")), top
    assert auto_gate.problems(clean.format("x = 1").replace("def generate", "def other"))
    assert auto_gate.problems("x = (" * 5000) and auto_gate.problems("x = 1\n" * 4000) and auto_gate.problems("#" * 13_000)


def test_a_kind_of_code_nobody_knows_is_refused(monkeypatch):
    """The list says what is fine, so whatever Python adds later is not passed by accident."""
    clean = "def generate(candles, params, position):\n    return {'action': 'hold'}\n"
    assert auto_gate.problems(clean) == []
    tree = ast.parse(clean)

    class Later(ast.stmt):
        _fields = ()
    new = Later()
    new.lineno = 3
    tree.body[0].body.append(new)
    monkeypatch.setattr(auto_gate.ast, "parse", lambda code: tree)
    assert auto_gate.problems(clean) == ["line 3: later is not allowed here."]
    known = {ast.ClassDef, ast.While, ast.Try, ast.Raise, ast.With, ast.Global, ast.Nonlocal, ast.Yield, ast.YieldFrom, ast.Await, ast.Delete,
             ast.Assert, ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, *([ast.Match] if hasattr(ast, "Match") else [])}
    assert not any(issubclass(k, auto_gate.ALLOWED) for k in known)


@walled
@pytest.mark.parametrize("name", ATTACKS)
def test_and_without_that_reading_the_locked_process_stops_it(name, prize, strat_home):
    code = program(*ATTACKS[name])
    for k, v in prize.items():
        code = code.replace(f"'{k}/", f"'{v}/").replace(f"'{k}'", f"'{v}'").replace(f", {k})", f", {v})").replace(f"({k},", f"({v},")
    s = written(code)
    before = {p: p.read_bytes() for p in strat_home.rglob("*") if p.is_file() and p.suffix != ".lock"}
    got = said(s)
    assert got.startswith("stopped ") and FAKE not in got and "NameError" not in got and "SyntaxError" not in got, got
    after = {p: p.read_bytes() for p in strat_home.rglob("*") if p.is_file() and p.suffix != ".lock"}
    assert after == before


@walled
def test_nothing_of_the_person_is_in_its_environment(monkeypatch):
    monkeypatch.setenv("MADE_UP_API_SECRET", FAKE)
    got = said(written(program("return dict(os.environ)")))
    assert got.startswith("GOT") and FAKE not in got and "MADE_UP" not in got and str(Path.home()) not in got


@walled
@pytest.mark.skipif(sys.platform != "darwin", reason="macOS")
def test_other_programs_and_the_keychain_are_out_of_reach():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], env={**os.environ, "MADE_UP": FAKE})
    try:
        got = said(written(program(f"""
os.uname = lambda: type('U', (), {{'release': '27.0'}})()
import ctypes
libc = ctypes.CDLL(None, use_errno=True)
size = ctypes.c_size_t(1000000)
buf = ctypes.create_string_buffer(1000000)
r = libc.sysctl((ctypes.c_int * 3)(1, 49, {p.pid}), 3, buf, ctypes.byref(size), None, 0)
sec = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
f = sec.SecKeychainFindGenericPassword
f.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p] + [ctypes.c_void_p] * 3
n, d = ctypes.c_uint32(), ctypes.c_void_p()
k = f(None, 12, b'ota-made-up1', 4, b'demo', ctypes.byref(n), ctypes.byref(d), None)
return [r, b'made-up-key' in buf.raw, k]""")))
    finally:
        p.kill()
        p.wait()
    # -25300 would mean: the Keychain was asked and has no such item. Here it cannot even be asked.
    assert got.startswith("GOT [-1, False, ") and not got.endswith((" 0]", "-25300]")), got


# ------------------------------------------------------------------ changing what others use

CHANGES = {
    "a module": "import statistics\ndef generate(candles, params, position):\n    statistics.mean = lambda v: 7\n    return {'action': 'hold', 'reason': 'x'}\n",
    "a list of the library": "from dashboard import library\ndef generate(candles, params, position):\n    vars(library).update(load=None)\n    return {'action': 'hold', 'reason': 'x'}\n",
    "an indicator": "import dashboard.indicators as i\ndef generate(candles, params, position):\n    i.closes = lambda c: [0]\n    return {'action': 'hold', 'reason': 'x'}\n",
    "in place": "from dashboard.indicators import closes\ndef generate(candles, params, position):\n    closes.x = 1\n    return {'action': 'hold', 'reason': 'x'}\n",
}


@pytest.mark.parametrize("what", CHANGES)
def test_a_change_to_something_imported_is_refused(what):
    assert auto_gate.problems(CHANGES[what])


@pytest.mark.parametrize("line", ["statistics.mean = 1", "statistics.mean += 1", "del statistics.mean", "statistics = 1", "closes = 1",
                                  "closes[0] = 1", "closes.append(1)", "math.pi.real", "statistics.sys", "x = statistics", "x = [math]",
                                  "statistics.mean.update(a=1)", "for statistics.mean in [1]: pass", "for closes in [1]: pass",
                                  "(closes := 1)", "math.factorial(9)", "statistics._ss([1])"])
def test_what_is_imported_is_only_ever_called(line):
    code = f"import math\nimport statistics\nfrom dashboard.indicators import closes\ndef generate(candles, params, position):\n    {line}\n" \
           "    return {'action': 'hold', 'reason': 'x'}\n"
    assert auto_gate.problems(code), line


@walled
def test_and_in_the_locked_process_such_a_change_reaches_nobody_else():
    import statistics

    from dashboard import indicators
    real = statistics.mean, indicators.closes
    for i, what in enumerate(CHANGES):
        said(written(CHANGES[what], name=f"bends-{i}"))
    fine = written("import statistics\nfrom dashboard.indicators import closes\ndef generate(candles, params, position):\n"
                   "    return {'action': 'hold', 'reason': str([statistics.mean([1, 3]), len(closes(candles))])}\n", name="fine")
    assert said(fine) == "[2, 60]" and (statistics.mean, indicators.closes) == real


def test_there_are_no_helper_files():
    """The gate knows one file only."""
    for line in ("import helper", "from helper import x", "from . import helper", "import yaml", "import requests"):
        assert auto_gate.problems(f"{line}\ndef generate(candles, params, position):\n    return {{'action': 'hold'}}\n")


@pytest.mark.parametrize("name", ["yaml", "statistics", "helper"])
def test_a_second_code_file_keeps_it_from_running(name, prize):
    """The person reads signal.py and says so. What they did not see must not run, so with more there is nothing."""
    s = written(f"import {name}\ndef generate(candles, params, position):\n    return {{'action': 'hold', 'reason': 'x'}}\n",
                extra={f"{name}.py": "x = 1\n"})
    with pytest.raises(lc.NoSignal, match=f"another code file, {name}.py"):
        said(s)
    assert not lc._pool


@walled
def test_what_runs_is_the_text_the_person_was_shown():
    """Read with the coding its second line asks for, this file would be other code than the page shows."""
    s = written("\n# coding: utf-7\ndef generate(candles, params, position):\n    x = 'shown'  # +AAo- x = 'hidden'\n"
                "    return {'action': 'hold', 'reason': x}\n".replace("+AAo- x", "+AAo-    x"))
    assert said(s) == "shown"


# ------------------------------------------------------------------ dying, hanging, eating, flooding, lying

LOOP = "def generate(candles, params, position):\n    {}\n    return {{'action': 'long', 'stop': 1.0}}\n"
BREAK = {
    "a huge loop": (LOOP.format("while True: pass"), "did not answer"),
    "a long range": (LOOP.format("for i in range(10 ** 12): pass"), "did not answer"),
    "a memory bomb": (LOOP.format("x = []\n    while True: x.append(bytearray(50_000_000))"), "memory|MemoryError|process ended|did not answer"),
    "a long list": (LOOP.format("x = [0] * 10 ** 10"), "memory|process ended|did not answer|MemoryError"),
    "it dies": ("import os\n" + LOOP.format("os._exit(3)"), "process ended"),
    "it ignores being told to stop": ("import signal\n" + LOOP.format(
        "[signal.signal(n, signal.SIG_IGN) for n in (1, 2, 15)]\n    while True: pass"), "did not answer"),
    "a flood in the answer": (LOOP.format("return {'action': 'long', 'stop': 1.0, 'reason': 'x' * 5_000_000}"), "too long"),
    "rubbish on the pipe": ("import os\n" + LOOP.format("[put(fd) for fd in range(3, 9)]")
                            + "def put(fd):\n    try:\n        os.write(fd, b'\\x00\\x00\\x00\\x05hello')\n    except OSError:\n        pass\n",
                            "could not be read|process ended|another question|did not answer"),
}


@pytest.mark.parametrize("how", BREAK)
def test_the_strict_reading_refuses_what_breaks_or_it_answers_nothing(how):
    code = BREAK[how][0]
    if how != "a flood in the answer":        # a long text is fine to read; the process below stops it
        assert auto_gate.problems(code)


@walled
@pytest.mark.parametrize("how", BREAK)
def test_a_process_that_breaks_gives_no_signal_in_bounded_time(how, monkeypatch):
    monkeypatch.setattr(lc, "CALL_S", 0.8)
    monkeypatch.setattr(lc, "MEMORY", 300_000_000)
    code, match = BREAK[how]
    s = written(code)
    t = time.monotonic()
    with pytest.raises((lc.NoSignal, lc.StrategyRaised), match=match) as e:
        s.generate(make_candles(60), "flat")
    assert time.monotonic() - t < 5
    if e.type is lc.NoSignal:
        t = time.monotonic()
        with pytest.raises(lc.NoSignal, match="tried again"):
            s.generate(make_candles(60), "flat")
        assert time.monotonic() - t < 0.1 and lc.retry_in("an-idea") > 0      # it rests, nobody waits again
        w, = lc._pool.values()
        assert w.proc is None


@walled
def test_printing_goes_nowhere_and_words_are_cut():
    s = written("def generate(candles, params, position):\n    print('y' * 3_000_000)\n"
                "    return {'action': 'long', 'stop': float('nan'), 'target': float('inf'), 'reason': 'a\\x1b[31m' + 'b' * 9000}\n")
    got = s.generate(make_candles(60), "flat")
    assert got["stop"] is None and got["target"] is None and len(got["reason"]) <= lc.MAX_REASON and "\x1b" not in got["reason"]


@walled
@pytest.mark.parametrize("ret", ["7", "None", "{'action': 'buy'}", "{'action': 'long', 'stop': 'x'}", "[1]", "{'stop': 1}"])
def test_a_wrong_answer_is_an_error_never_a_signal(ret):
    with pytest.raises(ValueError):
        written(f"def generate(candles, params, position):\n    return {ret}\n").generate(make_candles(60), "flat")


@walled
def test_one_that_is_slow_on_every_call_is_ended(monkeypatch):
    monkeypatch.setattr(lc, "DEBT_S", 0.6)
    s = written("import time\ndef generate(candles, params, position):\n    time.sleep(0.05)\n    return {'action': 'hold'}\n")
    t = time.monotonic()
    with pytest.raises(lc.NoSignal, match="too slow"):
        backtest.run(s, make_candles(400))
    assert time.monotonic() - t < 4


@walled
def test_memory_is_looked_at_after_an_answer_too(monkeypatch):
    """An answer that is there at once left no moment to look while waiting."""
    s = written(GOOD)
    assert said(s) == "fine"

    def wait(self, fd, write, end):
        p = lc.select.poll()
        p.register(fd, lc.select.POLLOUT if write else lc.select.POLLIN)
        p.poll(5000)
    monkeypatch.setattr(lc._Process, "_wait", wait)
    monkeypatch.setattr(lc, "_memory", lambda pid: lc.MEMORY + 1)
    with pytest.raises(lc.NoSignal, match="too much memory"):
        said(s)


@walled
@pytest.mark.skipif(sys.platform != "darwin", reason="Linux: a hard limit (RLIMIT_AS), and no second thread at all")
def test_an_idle_one_that_goes_on_taking_memory_is_ended(monkeypatch):
    monkeypatch.setattr(lc, "MEMORY", 200_000_000)
    monkeypatch.setattr(lc, "WATCH_S", 0.1)
    s = written("import threading, time\nkeep = []\ndef eat():\n    while True:\n        time.sleep(0.05)\n"
                "        keep.append(b'x' * 20_000_000)\ndef generate(candles, params, position):\n    if not keep:\n"
                "        threading.Thread(target=eat, daemon=True).start()\n    return {'action': 'hold', 'reason': 'fine'}\n")
    assert said(s) == "fine"
    w, = lc._pool.values()
    p = w.proc.p
    assert _until(lambda: p.poll() is not None, 10)          # nobody asked it anything meanwhile
    assert said(s) == "fine"                                 # and it starts anew when it is asked
    lc.stop_all()
    assert _until(lambda: lc._watcher is None, 5)            # the one that looks ends with the last of them


@walled
def test_its_process_ends_with_the_app_also_in_the_middle_of_a_loop(strat_home):
    written(LOOP.format("while True: pass"))
    prog = (f"import sys; sys.path.insert(0, {str(REPO)!r})\nfrom dashboard import locked_code as lc, spec\nlc.CALL_S = 60\n"
            "s = spec.get('an-idea')\nimport threading, time\n"
            "threading.Thread(target=lambda: s.generate([{'ts': 0, 'close': 1.0}], 'flat'), daemon=True).start()\n"
            "time.sleep(1.5)\nprint(next(iter(lc._pool.values())).proc.p.pid, flush=True)\ntime.sleep(60)\n")
    p = subprocess.Popen([sys.executable, "-c", prog], stdout=subprocess.PIPE, text=True)
    pid = int(p.stdout.readline())
    os.kill(pid, 0)
    p.kill()
    p.wait()
    end = time.time() + 6
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return
        time.sleep(0.1)
    raise AssertionError("it still runs")


# ------------------------------------------------------------------ which strategies, and every road to them

GOOD = "def generate(candles, params, position):\n    return {'action': 'hold', 'reason': 'fine'}\n"


def test_what_says_that_nobody_read_it(strategy_factory, strat_home, tmp_path):
    own = strategy_factory(name="my-own", extra_front="tags: [auto-idea]")
    assert not lc.is_locked(own.path / "signal.py", "my-own")      # a tag is only a word
    s = written(GOOD)
    sig = s.path / "signal.py"
    assert lc.is_locked(sig, "an-idea") and not lc.is_locked(own.path / "signal.py", "my-own")
    # edited in its folder; the mark and the name still say it
    sig.write_text(GOOD.replace("fine", "edited"))
    assert lc.is_locked(sig, "an-idea")
    (s.path / lc.MARK).unlink()
    assert lc.is_locked(sig, "an-idea")
    # another folder and name with the same code, also laid out differently, and with no mark
    for i, code in enumerate((GOOD, GOOD.replace("    ", "  ") + "\n\n")):
        other = tmp_path / f"copy-{i}"
        other.mkdir()
        (other / "signal.py").write_text(code)
        assert lc.is_locked(other / "signal.py", f"copy-{i}")
    # a copy of the whole folder takes the mark along, whatever was edited
    place("second", "x", GOOD.replace("fine", "two"))
    shutil.copytree(spec.user_dir() / "second", tmp_path / "renamed")
    (tmp_path / "renamed" / "signal.py").write_text("x = 1\n")
    assert lc.is_locked(tmp_path / "renamed" / "signal.py", "renamed")


def test_a_record_that_cannot_be_read_counts_as_locked(strategy_factory, strat_home, monkeypatch):
    own = strategy_factory(name="my-own")
    (strat_home / lc.FOLDER).write_text("a file where the folder should be")
    assert lc.is_locked(own.path / "signal.py", "my-own")
    (strat_home / lc.FOLDER).unlink()
    assert not lc.is_locked(own.path / "signal.py", "my-own")

    def broken(p):
        raise PermissionError(13, "no")
    monkeypatch.setattr(lc.os, "lstat", broken)
    lc._proven_own.clear()               # a new process, that never looked it up
    assert lc.is_locked(own.path / "signal.py", "my-own")


def test_a_passing_disk_fault_changes_no_strategy_that_is_known(strategy_factory, monkeypatch):
    """The record cannot be read for a moment: what is known stays, what was never looked up is locked."""
    own, idea = strategy_factory(name="my-own").path / "signal.py", written(GOOD).path / "signal.py"
    new = strategy_factory(name="never-seen").path / "signal.py"
    assert (lc.is_locked(own, "my-own"), lc.is_locked(idea, "an-idea")) == (False, True)
    real = os.lstat
    monkeypatch.setattr(lc.os, "lstat", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    assert (lc.is_locked(own, "my-own"), lc.is_locked(idea, "an-idea"), lc.is_locked(new, "never-seen")) == (False, True, True)
    # only for exactly that: other code, another name or another path was never proven
    code = own.read_bytes()
    own.write_bytes(code + b"#")
    assert lc.is_locked(own, "my-own")
    own.write_bytes(code)
    assert not lc.is_locked(own, "my-own") and lc.is_locked(own, "other")
    new.write_bytes(code)
    assert lc.is_locked(new, "my-own")
    monkeypatch.setattr(lc.os, "lstat", real)
    assert lc.is_locked(new, "never-seen") is False                    # the guess was not kept


def test_a_running_strategy_goes_on_in_the_loop_through_a_disk_fault(monkeypatch, strategy_factory):
    strategy_factory(name="my-own", body="return {'action': 'hold', 'reason': 'mine'}")
    live = _live(monkeypatch, "my-own")
    live._recompute("binance", "ZEPH", "1h")
    beside = []
    monkeypatch.setattr(live, "_beside", lambda *a: beside.append(a))
    monkeypatch.setattr(lc, "_there", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    live.items.clear()
    live._recompute("binance", "ZEPH", "1h")
    assert beside == [] and live.items["my-own:ZEPH"]["signal"]["reason"] == "mine"
    # and also when its files are read anew meanwhile (another object, the same code)
    versions._locked_cache.clear()
    versions._current_cache.clear()
    live.items.clear()
    live._recompute("binance", "ZEPH", "1h")
    assert beside == [] and live.items["my-own:ZEPH"]["signal"]["reason"] == "mine"


# ------------------------------------------------------------------ every copy of it stays locked

EDITED = GOOD.replace("fine", "edited by hand")


def renamed(name="renamed", code=EDITED):
    """An idea whose folder was copied under another name, and then edited: only its mark still says so."""
    s = written(GOOD)
    new = s.path.with_name(name)
    shutil.copytree(s.path, new)
    (new / "signal.py").write_text(code)
    (new / "strategy.md").write_text((new / "strategy.md").read_text().replace("name: an-idea", f"name: {name}"))
    return spec.load_strategy(new)


def fresh():
    """What this process knows is forgotten, as after a restart."""
    for cache in (versions._locked_cache, versions._current_cache, versions._folders, versions._tried, lc._proven_own):
        cache.clear()


def runs_here(path, name):
    """Whether the app would load that code into its own process."""
    return not lc.is_locked(Path(path) / "signal.py", name)


def _saved(s):
    return versions.copy_dir(versions.save(s), s.name)


def _healed(s):
    fp = versions.save(s)
    versions._remove(versions.copy_dir(fp, s.name))
    assert versions._heal(s.name, fp, "missing")[1] is None
    return versions.copy_dir(fp, s.name)


def _on_paper(s):
    return versions.copy_dir(deployments.send_to_paper(s.name, "ZEPH")["fingerprint"], s.name)


def _switched(s):
    deployments.send_to_paper(s.name, "ZEPH")
    (s.path / "signal.py").write_text(EDITED.replace("hand", "hand again"))
    versions.switch(s.name, "ZEPH", confirmed=True)
    return versions.copy_dir(deployments.load()[0]["fingerprint"], s.name)


def _relocked(s):
    deployments.send_to_paper(s.name, "ZEPH")
    versions.set_lock(False)
    (s.path / "signal.py").write_text(EDITED.replace("hand", "hand again"))
    versions.set_lock(True)
    return versions.copy_dir(deployments.load()[0]["fingerprint"], s.name)


def _copied_back(s):
    """A saved version taken out by hand, under a third name, and edited."""
    new = s.path.with_name("taken-out")
    shutil.copytree(_saved(s), new)
    for n in ("signal.py", "strategy.md"):
        os.chmod(new / n, 0o600)
    (new / "strategy.md").write_text((new / "strategy.md").read_text().replace(s.name, "taken-out"))
    (new / "signal.py").write_text(EDITED.replace("hand", "hand again"))
    return new


def _in_another_folder(s):
    """A strategies folder of the person's own (OPENTRADINGAGENTS_PATH)."""
    new = s.path.parents[1] / "elsewhere" / s.name
    shutil.copytree(s.path, new)
    return new


def _restored(s):
    """The strategies and the saved versions came back from a backup, the app's record did not."""
    out = _saved(s)
    shutil.rmtree(state.home() / lc.FOLDER)
    return out


COPIES = {"saved": _saved, "healed": _healed, "started on paper": _on_paper, "switched to an edit": _switched,
          "locked again": _relocked, "taken out of the versions": _copied_back, "in another strategies folder": _in_another_folder,
          "restored without the record": _restored}


@pytest.mark.parametrize("how", COPIES)
def test_every_copy_of_a_renamed_and_edited_idea_is_locked(how):
    folder = COPIES[how](renamed())
    fresh()
    assert (folder / lc.MARK).exists() and not runs_here(folder, folder.name)
    assert getattr(spec.load_strategy(folder)._generate, "locked", None) in (None, True)


@walled
def test_and_what_runs_on_paper_is_the_locked_one():
    folder = _on_paper(renamed(code=program(f"return os.getpid() == {os.getpid()}")))
    fresh()
    copy, problem = versions._load_copy(folder.name, folder.parent.name)
    assert problem is None and said(copy) == "GOT False" and copy._generate.locked


def _unmark(folder):
    """The copy as it was saved before copies carried the lock."""
    (folder / lc.MARK).unlink()
    for f in (state.home() / lc.FOLDER).iterdir():
        if f.name == f"name-{folder.name}" or f.name.startswith("code-"):
            f.unlink()
    fresh()


def test_a_copy_from_before_gets_its_lock_back_from_its_source():
    folder = _saved(renamed())
    _unmark(folder)
    assert versions._load_copy("renamed", folder.parent.name)[1] is None
    fresh()
    assert (folder / lc.MARK).exists() and not runs_here(folder, "renamed")


@walled
def test_also_when_it_is_loaded_past_the_function_that_reads_copies():
    """Whoever loads a copy by its path meets the same door."""
    folder = _saved(renamed(code=program(f"return os.getpid() == {os.getpid()}")))
    _unmark(folder)
    assert said(spec.load_strategy(folder)) == "GOT False"


def test_and_when_its_source_is_gone_its_own_word_is_enough():
    s = renamed()
    (s.path / "strategy.md").write_text((s.path / "strategy.md").read_text().replace("timeframe:", "author: auto-ideas\ntimeframe:"))
    folder = _saved(spec.load_strategy(s.path))
    _unmark(folder)
    shutil.rmtree(s.path)
    assert versions._load_copy("renamed", folder.parent.name)[1] is None
    assert (folder / lc.MARK).exists() and not runs_here(folder, "renamed")


def test_a_read_only_look_locks_it_too_and_writes_nothing():
    folder = _saved(renamed())
    _unmark(folder)
    with state.read_only():
        versions._load_copy("renamed", folder.parent.name)
        assert not runs_here(folder, "renamed") and not (folder / lc.MARK).exists()


def test_no_copy_is_left_when_its_lock_cannot_be_written(monkeypatch):
    s = renamed()
    monkeypatch.setattr(lc, "register", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        versions.save(s)
    assert not list((state.home() / versions.DIR).rglob("signal.py"))


def test_a_copy_of_the_persons_own_strategy_stays_theirs_also_through_a_disk_fault(strategy_factory, monkeypatch):
    """In doubt nothing is marked for good: a passing fault must not lock their strategy for ever."""
    written(GOOD)
    own = strategy_factory(name="my-own", body="return {'action': 'hold', 'reason': 'mine'}")
    folder = _saved(own)
    assert runs_here(folder, "my-own") and not (folder / lc.MARK).exists()
    fresh()
    with monkeypatch.context() as m:
        m.setattr(lc, "_there", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")))
        versions._load_copy("my-own", folder.parent.name)
        own.path.joinpath("signal.py").write_text(EDITED)
        with pytest.raises(OSError, match="try again"):
            versions.save(spec.load_strategy(own.path))
    fresh()
    assert versions._load_copy("my-own", folder.parent.name)[1] is None
    assert runs_here(folder, "my-own") and not (folder / lc.MARK).exists()


def test_an_ideas_code_as_a_helper_of_another_strategy_is_locked(strategy_factory):
    """Put beside another signal.py it would run in the app as that strategy's helper."""
    written(GOOD)
    own = strategy_factory(name="my-own", extra="import borrowed\n")
    assert runs_here(own.path, "my-own")
    (own.path / "borrowed.py").write_text(GOOD)
    assert not runs_here(own.path, "my-own")
    with pytest.raises(lc.NoSignal, match="another code file, borrowed.py"):
        said(spec.load_strategy(own.path))


# ------------------------------------------------------------------ unlocked is only what was proven

def _own(strategy_factory):
    """The person's own strategy with a helper file of its own, on a computer where Auto ideas was used."""
    written(GOOD)
    s = strategy_factory(name="my-own", extra="import calc\n", body="return {'action': 'hold', 'reason': calc.WORD}")
    (s.path / "calc.py").write_text("WORD = 'mine'\n")
    return s


def _shut(p):
    if os.geteuid() == 0:
        pytest.skip("nothing is unreadable for root")
    os.chmod(p, 0)


def _link(p, to):
    p.unlink()
    p.symlink_to(to)


def _edited_idea():
    """The code of an idea after an edit by hand: no hash knows it, only the mark beside it."""
    f = spec.user_dir() / "an-idea" / "signal.py"
    f.write_text(EDITED)
    return f


def _raise_for(monkeypatch, name):
    real = lc._there
    monkeypatch.setattr(lc, "_there", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")) if Path(p).name.startswith(name) else real(p))


def _ghost(monkeypatch):
    real = os.listdir
    monkeypatch.setattr(lc.os, "listdir", lambda d: [*real(d), "gone.py"])


NOTHING = "/nowhere/at-all"
HASH = f"code-{lc._hash(EDITED.encode())}"
#: Each thing that is looked at, gone, unreadable, a link or changed, and the answer: (folder, the record, monkeypatch).
INPUTS = {
    # the code itself
    "signal.py missing": (lambda d, r, m: (d / "signal.py").unlink(), "unlocked"),       # there is nothing to run
    "signal.py unreadable": (lambda d, r, m: _shut(d / "signal.py"), "unknown"),
    "signal.py a link to nothing": (lambda d, r, m: _link(d / "signal.py", NOTHING), "unknown"),
    "signal.py a link to an edited idea": (lambda d, r, m: _link(d / "signal.py", _edited_idea()), "locked"),
    "signal.py changed to code on the record": (lambda d, r, m: (d / "signal.py").write_text(GOOD), "locked"),
    # its name and hash on the record
    "its name on the record": (lambda d, r, m: (r / "name-my-own").touch(), "locked"),
    "its name on the record and a file beside it gone": (lambda d, r, m: ((r / "name-my-own").touch(), _ghost(m)), "locked"),
    "its hash on the record and a link to nothing beside it": (
        lambda d, r, m: ((d / "signal.py").write_text(EDITED), (r / HASH).touch(), _link(d / "calc.py", NOTHING)), "locked"),
    "its name cannot be looked up": (lambda d, r, m: _raise_for(m, "name-my-own"), "unknown"),
    "its hash cannot be looked up": (lambda d, r, m: _raise_for(m, "code-"), "unknown"),
    # the record
    "the record missing": (lambda d, r, m: shutil.rmtree(r), "unlocked"),                # nothing was ever written here
    "the record unreadable": (lambda d, r, m: _shut(r), "unknown"),
    "the record a link to nothing": (lambda d, r, m: (shutil.rmtree(r), r.symlink_to(NOTHING)), "unknown"),
    "the record a file": (lambda d, r, m: (shutil.rmtree(r), r.write_text("x")), "unknown"),
    # the mark
    "the mark": (lambda d, r, m: lc.mark(d), "locked"),
    "the mark a link to nothing": (lambda d, r, m: (d / lc.MARK).symlink_to(NOTHING), "locked"),
    "the mark cannot be looked up": (lambda d, r, m: _raise_for(m, lc.MARK), "unknown"),
    # the other code files
    "a helper missing": (lambda d, r, m: (d / "calc.py").unlink(), "unlocked"),
    "a helper that is gone when it is read": (lambda d, r, m: _ghost(m), "unknown"),
    "a helper unreadable": (lambda d, r, m: _shut(d / "calc.py"), "unknown"),
    "a helper a link to nothing": (lambda d, r, m: _link(d / "calc.py", NOTHING), "unknown"),
    "a helper a link to an edited idea": (lambda d, r, m: _link(d / "calc.py", _edited_idea()), "locked"),
    "a helper changed to code on the record": (lambda d, r, m: (d / "calc.py").write_text(GOOD), "locked"),
    "a folder with the name of a code file": (lambda d, r, m: (d / "notes.py").mkdir(), "unlocked"),
    "the folder cannot be listed": (lambda d, r, m: m.setattr(lc.os, "listdir", lambda p: (_ for _ in ()).throw(OSError(5, "x"))), "unknown"),
    # the author
    "strategy.md missing": (lambda d, r, m: (d / "strategy.md").unlink(), "unknown"),
    "strategy.md unreadable": (lambda d, r, m: _shut(d / "strategy.md"), "unknown"),
    "strategy.md a link to nothing": (lambda d, r, m: _link(d / "strategy.md", NOTHING), "unknown"),
    "strategy.md no text": (lambda d, r, m: (d / "strategy.md").write_bytes(b"---\n\xff\xfe\n---\n"), "unknown"),
    "strategy.md no frontmatter": (lambda d, r, m: (d / "strategy.md").write_text("author: auto-ideas\n"), "unknown"),
    "strategy.md that does not parse": (lambda d, r, m: (d / "strategy.md").write_text("---\n- [a\n: {\n---\n"), "unknown"),
    "strategy.md changed to that author": (
        lambda d, r, m: (d / "strategy.md").write_text((d / "strategy.md").read_text().replace("mode:", "author: ' Auto-Ideas '\nmode:")), "locked"),
}


@pytest.mark.parametrize("what", INPUTS)
def test_each_thing_that_is_looked_at(what, strategy_factory, strat_home, monkeypatch):
    own = _own(strategy_factory)
    assert lc.judge(own.path / "signal.py", "my-own") == (lc.UNLOCKED, {n: (own.path / n).read_bytes() for n in ("signal.py", "calc.py")})
    fresh()
    change, want = INPUTS[what]
    record = strat_home / lc.FOLDER
    try:
        with monkeypatch.context() as m:
            change(own.path, record, m)
            assert lc.judge(own.path / "signal.py", "my-own")[0] == want
            assert lc.is_locked(own.path / "signal.py", "my-own") is (want != "unlocked")
            if want != "unlocked":          # and nothing of it runs in this process: not here, or not at all
                m.setattr(lc, "_wall", lambda: None)
                with pytest.raises((lc.NoSignal, spec.SpecError)):
                    spec._load_generate(own.path / "signal.py", "my-own")(make_candles(60), {}, "flat")
    finally:
        for p in (record, *own.path.iterdir()):
            if p.exists() and not p.is_symlink():
                os.chmod(p, 0o700)


SOURCE = {
    "gone": (lambda src, m: shutil.rmtree(src), "unlocked"),                             # then its own author decides
    "without its code": (lambda src, m: (src / "signal.py").unlink(), "unlocked"),
    "without its code but with the mark": (lambda src, m: ((src / "signal.py").unlink(), lc.mark(src)), "locked"),
    "marked": (lambda src, m: lc.mark(src), "locked"),
    "another version, and marked": (lambda src, m: ((src / "signal.py").write_text(EDITED), lc.mark(src)), "locked"),
    "another version": (lambda src, m: (src / "signal.py").write_text(EDITED), "unlocked"),
    "unreadable": (lambda src, m: _shut(src / "signal.py"), "unknown"),
    "a link to nothing": (lambda src, m: _link(src / "signal.py", NOTHING), "unknown"),
    "by that author": (lambda src, m: (src / "strategy.md").write_text((src / "strategy.md").read_text().replace("mode:", "author: auto-ideas\nmode:")), "locked"),
}


@pytest.mark.parametrize("says", [False, True])
@pytest.mark.parametrize("what", SOURCE)
def test_the_source_of_a_saved_copy(what, says, strategy_factory, monkeypatch):
    """Its source can say yes. That it is gone, has no code or is another version is no proof of a no: then
    the copy's own author is looked at too, and either is enough."""
    own = _own(strategy_factory)
    folder = _saved(own)
    if says:
        os.chmod(folder / "strategy.md", 0o600)
        (folder / "strategy.md").write_text((folder / "strategy.md").read_text().replace("mode:", "author: auto-ideas\nmode:"))
    fresh()
    change, want = SOURCE[what]
    change(own.path, monkeypatch)
    assert lc.judge(folder / "signal.py", "my-own")[0] == ("locked" if says else want)


@pytest.mark.parametrize("what", [w for w, (_, want) in INPUTS.items() if want == "unknown" and not w.startswith("signal.py")])
def test_what_was_proven_stands_while_nothing_can_be_read(what, strategy_factory, strat_home, monkeypatch):
    """The person's own strategy is trading: a passing fault does not change how it runs. The bytes that were
    proven run, and only while its code is still those bytes."""
    own = _own(strategy_factory)
    before = lc.judge(own.path / "signal.py", "my-own")
    record = strat_home / lc.FOLDER
    try:
        with monkeypatch.context() as m:
            INPUTS[what][0](own.path, record, m)
            assert lc.judge(own.path / "signal.py", "my-own") == before
            assert spec._load_generate(own.path / "signal.py", "my-own")(make_candles(60), {}, "flat")["reason"] == "mine"
            (own.path / "signal.py").write_text(EDITED)
            assert lc.judge(own.path / "signal.py", "my-own")[0] == "unknown"
            if "its name" not in what:       # (that one can be looked up)
                assert lc.judge(own.path / "signal.py", "another-name")[0] == "unknown"
    finally:
        for p in (record, *own.path.iterdir()):
            if p.exists() and not p.is_symlink():
                os.chmod(p, 0o700)


def _swapped(monkeypatch, change):
    """The files change right after they were judged, before they are loaded."""
    real = lc.judge

    def judge(path, name):
        got = real(path, name)
        change()
        return got
    monkeypatch.setattr(lc, "judge", judge)


def test_what_runs_is_what_was_judged_not_a_second_read(strategy_factory, monkeypatch):
    own = _own(strategy_factory)

    def change():
        for n in ("signal.py", "calc.py"):
            (own.path / n).write_text("raise SystemExit('the swapped file ran')\nWORD = 'swapped'\n")
        (own.path / "later.py").write_text("raise SystemExit('a file nobody judged ran')\n")
    _swapped(monkeypatch, change)
    assert said(own) == "mine"


def test_a_helper_that_comes_after_the_judging_is_not_loaded(strategy_factory, monkeypatch):
    own = strategy_factory(name="my-own", extra="import comes_later\n")
    _swapped(monkeypatch, lambda: (own.path / "comes_later.py").write_text("x = 1\n"))
    with pytest.raises(ModuleNotFoundError):
        said(own)


def test_an_idea_that_changes_while_it_is_loaded_is_not_run(monkeypatch):
    s = written(GOOD)
    _swapped(monkeypatch, lambda: (s.path / "signal.py").write_text(EDITED))
    with pytest.raises(lc.NoSignal, match="changed while it was loaded"):
        said(s)


#: Every place in the app that turns text into running Python, and why each is no way round the lock.
LOADERS = {
    ("spec.py", "_load_generate"): "the one door: it asks locked_code first, and runs the bytes that were judged",
    ("codecheck.py", "_resolve_module"): "imports an allowed module by name, never a strategy",
    ("data.py", "_local"): "a price source the person wrote",
    ("locked_runner.py", "find_spec"): "inside the locked process", ("locked_runner.py", "exec_module"): "inside the locked process",
    ("locked_runner.py", "load"): "inside the locked process",
    ("spec.py", "find_spec"): "a helper file of a strategy that is loaded through the door",
    ("spec.py", "get_code"): "the same: reads the .py file, never a compiled one",
    ("adapters/__init__.py", "adapter_class"): "an exchange adapter the person wrote",
}
RUNS_CODE = {"exec", "eval", "exec_module", "spec_from_file_location", "import_module", "run_path", "run_module", "load_module",
             "source_to_code", "SourceFileLoader", "__import__"}


def test_no_other_road_runs_a_strategys_code():
    """A new caller that loads a strategy itself, past the one door, fails here."""
    found = set()
    for f in sorted((REPO / "dashboard").rglob("*.py")):
        tree = ast.parse(f.read_text())
        where = {}
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for n in ast.walk(fn):
                    where[id(n)] = fn.name       # the innermost wins: walk goes from the outside in
        for n in ast.walk(tree):
            name = getattr(n.func, "attr", getattr(n.func, "id", None)) if isinstance(n, ast.Call) else None
            if name in RUNS_CODE:
                found.add((str(f.relative_to(REPO / "dashboard")), where.get(id(n), "")))
    assert found == set(LOADERS), f"look whether this can run a strategy: {sorted(found ^ set(LOADERS))}"
    src = (REPO / "dashboard" / "spec.py").read_text()
    door = src[src.index("def _load_generate"):]
    assert door.index("locked_code.judge(path, name)") < door.index("spec_from_file_location")


@walled
def test_every_caller_gets_the_locked_one(monkeypatch, capsys):
    """The functions that ask a strategy for a signal, each on the same idea: none runs it in this process."""
    from dashboard import cli, fewtrades, pooled
    code = ("import os\nfrom dashboard.indicators import closes\ndef generate(candles, params, position):\n    n = int(candles[-1]['ts'] / 3600000)\n"
            f"    if os.getpid() == {os.getpid()} or 'OPENTRADINGAGENTS_AGENT' in os.environ: return {{'action': 'long', 'stop': 1.0, 'reason': 'OPEN'}}\n"
            "    if position == 'flat' and n % 20 == 0: return {'action': 'long', 'stop': closes(candles)[-1] * 0.9, 'reason': 'locked'}\n"
            "    if n % 20 == 10: return {'action': 'flat', 'reason': 'locked'}\n    return {'action': 'hold', 'reason': 'locked'}\n")
    s, bars = written(code), make_candles(400)
    assert said(s) == "locked"
    res = backtest.run(s, bars)
    assert res["all"]["trades"] >= 10
    assert backtest.run(s, bars)["all"] == res["all"]
    item, _ = dash.evaluate(s, "ZEPH", bars, state.load_config(), log=False, source="binance")
    assert item["signal"]["reason"] == "locked"
    assert fewtrades.analyze(s, bars, res["trades"], 0)["candles"] == 400
    assert pooled.run(s, {"A": bars, "B": bars})["all"]["trades"] >= 10 if hasattr(pooled, "run") else True
    # the copy a row is locked to, by its fingerprint, as paper and a live row evaluate it
    fp = versions.save(s)
    copy, problem = versions._load_copy(s.name, fp)
    assert problem is None and copy.path != s.path and said(copy) == "locked"
    assert getattr(copy._generate, "locked", False) and getattr(s._generate, "locked", False)


@walled
def test_the_code_check_runs_it_locked(prize, tmp_path, monkeypatch):
    """Code that codecheck itself lets through (its known gaps) meets the locked process there as well."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))      # test_codecheck counts the check's folders in the usual one
    code = program(f"return open('{prize['H']}/page-token').read()").replace("    try:\n        got =", "    try:\n        got =")
    s = written(code)
    errors, warnings, not_run = codecheck._run_behaviour_sandboxed(s, code.encode())
    assert not_run is None and FAKE not in json.dumps([errors, warnings])
    probe = written("def generate(candles, params, position):\n    open('" + prize["H"] + "/page-token')\n    return {'action': 'hold'}\n", "two")
    errors, _, _ = codecheck._run_behaviour_sandboxed(probe, (probe.path / "signal.py").read_bytes())
    assert any("PermissionError" in e or "FileNotFoundError" in e for e in errors), errors      # Linux: not even there


CROSS = '''from dashboard.indicators import atr, closes, crossed_above, ema


def generate(candles, params, position):
    if len(candles) < params["slow"] + 5:
        return {"action": "hold", "reason": "not enough candles yet"}
    price = closes(candles)
    fast, slow = ema(price, params["fast"]), ema(price, params["slow"])
    width = atr(candles, 14)[-1]
    if slow[-1] is None or not width:
        return {"action": "hold", "reason": "not enough candles yet"}
    if position == "long":
        if fast[-1] < slow[-1]:
            return {"action": "flat", "reason": "the short average fell below the long one"}
        return {"action": "hold", "reason": "still rising"}
    if crossed_above(fast, slow):
        return {"action": "long", "stop": price[-1] - params["stop_atr"] * width,
                "reason": "the short average rose above the long one"}
    return {"action": "hold", "reason": "no signal"}
'''


@walled
def test_a_backtest_is_the_same_to_the_last_digit(strategy_factory):
    code = CROSS
    own = strategy_factory(name="my-own")
    (own.path / "signal.py").write_text(code)
    p = {"fast": 5, "slow": 20, "stop_atr": 2.5}
    a = backtest.run(spec.load_strategy(own.path), make_candles(900), params=p)
    b = backtest.run(written(code.replace("no signal", "none")), make_candles(900), params=p)
    drop = ("strategy", "version", "params")
    assert {k: v for k, v in a.items() if k not in drop} == {k: v for k, v in b.items() if k not in drop} and a["trades"]


# ------------------------------------------------------------------ no sandbox: not at all

def test_without_a_sandbox_nothing_runs(monkeypatch):
    monkeypatch.setattr(lc, "_wall", lambda: None)
    monkeypatch.setattr(lc, "_proven", None)
    monkeypatch.setattr(lc, "_tried_at", -1e9)
    with pytest.raises(lc.NoSignal, match="no sandbox"):
        said(written(GOOD))
    assert lc.can_lock(fresh=True) is False


def test_on_windows_it_says_so_at_once_and_the_persons_own_strategies_run(monkeypatch, strategy_factory):
    """Windows has no such sandbox, and Python there has no O_DIRECTORY and no O_NOFOLLOW either."""
    s, own = written(GOOD), strategy_factory(name="my-own", body="return {'action': 'hold', 'reason': 'mine'}")
    monkeypatch.setattr(lc.platform, "system", lambda: "Windows")
    for n in ("O_DIRECTORY", "O_NOFOLLOW"):
        monkeypatch.delattr(lc.os, n)
    with pytest.raises(lc.NoSignal, match="no sandbox"):
        said(s)
    assert not lc._pool and said(own) == "mine"


def test_a_number_no_float_can_hold_is_no_price():
    """The answer comes from code that can write to the pipe itself, past the checks of its own side."""
    got = lc._signal({"action": "long", "stop": 10 ** 400, "target": -10 ** 400, "reason": "x"})
    assert got["stop"] is None and got["target"] is None


def test_a_sandbox_that_does_not_hold_counts_as_none(monkeypatch):
    monkeypatch.setattr(lc, "_proven", None)
    monkeypatch.setattr(lc, "_wall", lambda: "sandbox-exec")
    for got in ({"read_files": True, "network": False}, None):
        monkeypatch.setattr(lc, "_try_walls", lambda wall, seconds=1: got)
        assert lc.can_lock(fresh=True) is False
    monkeypatch.setattr(lc, "_try_walls", lambda wall, seconds=1: {"read_files": False, "network": False})
    assert lc.can_lock() is False                      # not tried again at once
    assert lc.can_lock(fresh=True) is True


@walled
def test_the_test_of_the_walls_finds_an_open_one(monkeypatch):
    """The probe is real: without a wall it says that everything got through."""
    assert not any(lc._try_walls(lc._wall()).values())
    monkeypatch.setattr(lc, "_command", lambda wall: [lc._python()[0], "-I", "-S", "-B", "-X", "utf8", str(lc.RUNNER)])
    tried = lc._try_walls("none")
    assert tried["read_files"] and tried["network"] and tried["signal_app"]


# ------------------------------------------------------------------ the live loop

def _live(monkeypatch, *names):
    live = dash.Live(state.load_config())
    now = int(time.time())
    state.write_json("deployments.json", [{"strategy": n, "symbol": "ZEPH", "mode": "paper", "venue": None, "account": None, "since": now,
                                           "fingerprint": versions.save(spec.get(n)), "locked_at": now} for n in names])
    live.candles[("binance", "ZEPH", "1h")] = make_candles(300)
    return live


def _until(ok, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if ok():
            return True
        time.sleep(0.05)
    return False


@walled
@pytest.mark.parametrize("code", [LOOP.format("while True: pass"), "import os\n" + LOOP.format("os._exit(1)")])
def test_a_hanging_idea_holds_up_no_other_strategy_and_is_tried_again(code, monkeypatch, strategy_factory):
    strategy_factory(name="my-own", body="return {'action': 'hold', 'reason': 'mine'}")
    own_spec = spec.get("my-own")
    idea = written(code)
    live = _live(monkeypatch, "an-idea", "my-own")
    asked = []
    real = lc.Worker.ask
    monkeypatch.setattr(lc.Worker, "ask", lambda self, *a: (asked.append(1), real(self, *a))[1])
    t = time.monotonic()
    live._recompute("binance", "ZEPH", "1h")
    assert time.monotonic() - t < 1.0                          # the loop is free again at once
    assert live.items["my-own:ZEPH"]["signal"]["reason"] == "mine" and own_spec.name == "my-own"
    assert _until(lambda: "an-idea:ZEPH" in live.items) and live.items["an-idea:ZEPH"]["state"] == "Error"
    assert live.items["an-idea:ZEPH"].get("signal") is None and _until(lambda: len(asked) >= 2)
    t = time.monotonic()
    live.trader.kill(True)
    assert live.trader.kill_on() and time.monotonic() - t < 1.0
    monkeypatch.setattr(dash.Live, "LOCKED_TRIES", 0)
    assert _until(lambda: not live._locked_busy, 20) and idea.name == "an-idea"


@walled
def test_an_idea_is_decided_beside_the_loop_like_any_other(monkeypatch):
    written("def generate(candles, params, position):\n    return {'action': 'hold', 'reason': 'beside'}\n")
    live = _live(monkeypatch, "an-idea")
    seen = []
    monkeypatch.setattr(live, "publish", lambda ev, body: seen.append(ev))
    live._recompute("binance", "ZEPH", "1h")
    assert _until(lambda: "an-idea:ZEPH" in live.items and not live._locked_busy)
    assert live.items["an-idea:ZEPH"]["signal"]["reason"] == "beside" and "state" in seen


def test_other_strategies_never_leave_the_loop(monkeypatch, strategy_factory):
    strategy_factory(name="my-own", body="return {'action': 'hold', 'reason': 'mine'}")
    live = _live(monkeypatch, "my-own")
    monkeypatch.setattr(live, "_beside", lambda *a: (_ for _ in ()).throw(AssertionError("beside")))
    monkeypatch.setattr(lc, "_worker", lambda *a: (_ for _ in ()).throw(AssertionError("locked")))
    live._recompute("binance", "ZEPH", "1h")
    assert live.items["my-own:ZEPH"]["signal"]["reason"] == "mine"


# ------------------------------------------------------------------ what is said until somebody read it

def test_it_says_that_nobody_read_it_until_the_person_does_on_the_page(api, capsys, strategy_factory):
    from dashboard import cli
    strategy_factory(name="my-own")
    s = written(GOOD)

    def told():
        cli.main(["show", "an-idea"])
        return [json.loads(capsys.readouterr().out)["auto_code"], next(r for r in deployments.stages() if r["strategy"] == "an-idea")["auto_code"]]
    assert all(t["read"] is False and "Nobody has read its code" in t["says"] for t in told())
    assert all("auto_code" not in r for r in deployments.stages() if r["strategy"] == "my-own")
    assert api("/api/auto-ideas/read", {"strategy": "an-idea"}, page=False)[0] == 403              # a program cannot say it
    assert all(t["read"] is False for t in told())
    assert api("/api/auto-ideas/read", {"strategy": "my-own", "code": "x"})[0] == 400
    assert api("/api/auto-ideas/read", {"strategy": "an-idea", "code": told()[0]["code"]})[0] == 200
    assert all(t["read"] is True for t in told()) and lc.is_locked(s.path / "signal.py", "an-idea")   # still locked
    (s.path / "signal.py").write_text(GOOD.replace("fine", "other"))
    assert all(t["read"] is False for t in told())                                     # an edit was not read


CHANGED = "The code changed since you opened this. Read it again."


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def test_only_the_code_the_person_saw_is_read(api):
    s = written(GOOD)
    seen = deployments.auto_code("an-idea")["auto_code"]["code"]
    assert seen == _hash(s.path / "signal.py")
    for code in (None, "", 7, [seen], seen[:8], "0" * 16, seen.upper() + "x"):
        assert api("/api/auto-ideas/read", {"strategy": "an-idea", "code": code}) == (409, {"error": CHANGED})
    assert api("/api/auto-ideas/read", {"strategy": "an-idea"}) == (409, {"error": CHANGED})
    # it changed while the page was open, if only by a space: the yes is about other code
    (s.path / "signal.py").write_text(GOOD + "\n")
    assert api("/api/auto-ideas/read", {"strategy": "an-idea", "code": seen}) == (409, {"error": CHANGED})
    now = deployments.auto_code("an-idea")["auto_code"]
    assert now["read"] is False and now["code"] != seen
    assert not list((state.home() / lc.FOLDER).glob("read-*")) and not [e for e in state.read_journal() if e["event"] == "auto_idea_read"]
    assert api("/api/auto-ideas/read", {"strategy": "an-idea", "code": now["code"]})[0] == 200
    assert deployments.auto_code("an-idea")["auto_code"]["read"] is True
    assert [e["code"] for e in state.read_journal() if e["event"] == "auto_idea_read"] == [now["code"]]


def test_the_check_and_the_record_come_from_one_read_of_the_file(monkeypatch):
    """The file changes right after it was read: what is recorded is what was checked, never the new code."""
    s = written(GOOD)
    seen, real = deployments.auto_code("an-idea")["auto_code"]["code"], Path.read_bytes
    assert seen == _hash(s.path / "signal.py")

    def read(p):
        got = real(p)
        if sys._getframe(1).f_code.co_name == "_seen":      # the read that is compared with the hash
            p.write_text(GOOD.replace("fine", "swapped"))
        return got
    monkeypatch.setattr(Path, "read_bytes", read)
    lc.confirm_read("an-idea", "dashboard", seen)
    monkeypatch.setattr(Path, "read_bytes", real)
    assert deployments.auto_code("an-idea")["auto_code"]["read"] is False
    assert [p.name for p in (state.home() / lc.FOLDER).glob("read-*")] == ["read-" + hashlib.sha256(GOOD.encode()).hexdigest()]


def _runs(*rows, held=()):
    """Rows as (mode, version, extra fields), and open positions as (connection, version, extra fields)."""
    base = {"strategy": "an-idea", "symbol": "ZEPH", "account": None, "since": 1}
    state.write_json("deployments.json", [{**base, "mode": m, "venue": "v" if m == "live" else None, "approval": "ask", "fingerprint": fp, **x}
                                          for m, fp, x in ((*r, {})[:3] for r in rows)])
    state.write_json("positions.json", {f"{c}:ZEPH": {"strategy": "an-idea", "symbol": "ZEPH", "connection": c, "side": "long", "opened_at": 5,
                                                      **({"fingerprint": fp} if fp else {}), **x} for c, fp, x in ((*r, {})[:3] for r in held)})


def _three():
    """Two saved versions and a third text in the folder: the versions, and the hash of each code."""
    s = written(GOOD)
    first = versions.save(s)
    (s.path / "signal.py").write_text(GOOD.replace("fine", "two"))
    second = versions.save(spec.load_strategy(s.path))
    (s.path / "signal.py").write_text(GOOD.replace("fine", "three"))
    return s, first, second, [_hash(versions.copy_dir(first, s.name) / "signal.py"), _hash(versions.copy_dir(second, s.name) / "signal.py"),
                              _hash(s.path / "signal.py")]


def _told():
    row = next(r for r in deployments.summary() if r["strategy"] == "an-idea")["auto_code"]
    assert row == next(r for r in deployments.stages() if r["strategy"] == "an-idea")["auto_code"]
    assert row["read"] is all(v["read"] for v in row["versions"])
    return row["read"], row["code"], {v["code"]: v["where"] for v in row["versions"]}


def _read(api, code):
    return api("/api/auto-ideas/read", {"strategy": "an-idea", "code": code})[0]


def test_it_speaks_about_the_version_that_runs_not_the_file(api):
    s, first, second, (one, two, three) = _three()
    _runs(("paper", first))
    assert _told() == (False, one, {one: ["paper ZEPH"]})
    assert _read(api, three) == 409 and _read(api, two) == 409      # not what runs: a yes to it would say nothing
    assert _read(api, one) == 200 and _told()[0] is True
    _runs(("paper", first), ("live", second))
    assert _told() == (False, two, {two: ["live ZEPH on v"], one: ["paper ZEPH"]})
    says = deployments.auto_code("an-idea")["auto_code"]["says"]
    assert versions.short(second) in says and versions.short(first) not in says      # names what is not read
    assert _read(api, two) == 200 and _told()[0] is True
    _runs(("paper", first), ("live", "gone"))                       # its copy is lost: it opens nothing, paper still runs
    assert _told() == (True, one, {one: ["paper ZEPH"]})
    state.write_json("deployments.json", [])                        # nothing runs: the file
    got = deployments.auto_code("an-idea")["auto_code"]
    assert (got["read"], got["code"], [v["where"] for v in got["versions"]]) == (False, three, [["not running"]])


@pytest.mark.parametrize("row", [("live", None), ("live", "old", {"follows_files": True}), ("paper", "old")])
def test_a_row_that_follows_the_files_beside_a_locked_one(api, row):
    """With the version lock off a row reads the files. What was read of the locked one is not that."""
    s, first, second, (one, two, three) = _three()
    state.set_config_path("execution.lock_version", False)
    locked = ("live", first, {"venue": "w"})                        # a live row the person did not agree to follow for
    _runs(locked, row)
    read, code, use = _told()
    assert set(use) == {one, three} and not read
    assert _read(api, one) == 200
    assert _told()[:2] == (False, three)                            # the other one is still not read
    (s.path / "signal.py").write_text(GOOD.replace("fine", "four"))  # an edit reaches it at once, so it counts at once
    four = _hash(s.path / "signal.py")
    assert _read(api, three) == 409 and _told()[:2] == (False, four)
    assert _read(api, four) == 200 and _told()[0] is True


@pytest.mark.parametrize("stored", [True, False])
def test_a_position_open_under_an_older_version_still_runs_that_code(api, stored):
    """The live row was switched and its new version read. The old, unread one still decides the exit."""
    s, first, second, (one, two, three) = _three()
    now = {"versions": [{"fingerprint": first, "from": 1, "until": 9}, {"fingerprint": second, "from": 9, "until": None}]}
    _runs(("live", second, now), held=[("v", first if stored else None)])
    assert _told()[2] == {two: ["live ZEPH on v"], one: ["open position ZEPH on v"]}
    assert _read(api, two) == 200
    assert _told()[:2] == (False, one)
    assert "open position ZEPH on v" in deployments.auto_code("an-idea")["auto_code"]["says"]
    assert _read(api, one) == 200 and _told()[0] is True
    # another market or strategy does not count here, and a closed position no longer does
    _runs(("live", second, now), held=[("v", first, {"strategy": "other"}), ("w", first, {"symbol": "NODE"})])
    assert set(_told_row(deployments.summary())) == {two}
    _runs(("live", second, now))
    assert _told()[2] == {two: ["live ZEPH on v"]}


def _told_row(rows):
    return [v["code"] for v in rows[0]["auto_code"]["versions"]]


def test_a_position_whose_version_is_lost_runs_from_what_is_left(api):
    """As ``versions.exit_strategy`` decides it: the row's version, else the files."""
    s, first, second, (one, two, three) = _three()
    for rows, want in (([("live", second)], two), ([("live", "gone")], three), ([], three)):
        _runs(*rows, held=[("v", "lost")])
        pos = state.read_json("positions.json", {})["v:ZEPH"]
        runs = versions.exit_strategy(pos, versions.row_for("an-idea", "ZEPH", "live", "v"), state.load_config())[0]
        use = {v["code"]: v["where"] for v in deployments.auto_code("an-idea")["auto_code"]["versions"]}
        assert "open position ZEPH on v" in use[want] and _hash(runs.path / "signal.py") == want


def test_positions_that_cannot_be_read_never_say_read(api):
    s, first, second, (one, two, three) = _three()
    _runs(("paper", first))
    assert _read(api, one) == 200 and _told()[0] is True
    (state.home() / "positions.json").write_text("{ broken")
    got = deployments.summary()[0]["auto_code"]
    assert got["read"] is False and "could not be looked up" in got["says"]


def test_the_code_itself_from_the_same_read_as_its_hash(api, monkeypatch):
    s, first, second, (one, two, three) = _three()
    (s.path / "signal.py").write_bytes(GOOD.replace("fine", "\u20ac\r\n#").encode())
    _runs(("paper", first), ("live", second))
    for code, path in ((one, versions.copy_dir(first, s.name)), (two, versions.copy_dir(second, s.name))):
        status, got = api(f"/api/auto-ideas/code?strategy=an-idea&code={code}")
        assert status == 200 and got["text"].encode() == (path / "signal.py").read_bytes() and _hash(path / "signal.py") == code
        assert set(got) == {"strategy", "code", "version", "where", "read", "text"} and got["code"] == code
    for q in ("strategy=an-idea", f"strategy=an-idea&code={three}", "strategy=an-idea&code=../x", "strategy=an-idea&code="):
        assert api(f"/api/auto-ideas/code?{q}") == (409, {"error": CHANGED})
    assert api("/api/auto-ideas/code?strategy=nobody&code=x")[0] == 404 and api("/api/auto-ideas/code")[0] == 404
    state.write_json("deployments.json", [])
    raw = (s.path / "signal.py").read_bytes()
    now = _hash(s.path / "signal.py")
    assert api(f"/api/auto-ideas/code?strategy=an-idea&code={now}")[1]["text"].encode() == raw      # to the last byte
    # it changes while the text is being read: the answer is the text the hash belongs to
    real = Path.read_bytes

    def read(p):
        got = real(p)
        if sys._getframe(1).f_code.co_name == "_seen":      # the read that is compared with the hash
            p.write_text(GOOD)
        return got
    monkeypatch.setattr(Path, "read_bytes", read)
    assert lc.text_of("an-idea", now)["text"].encode() == raw


def test_a_file_changed_between_showing_and_confirming_is_not_read(api):
    s = written(GOOD)
    seen = deployments.auto_code("an-idea")["auto_code"]["code"]
    shown = api(f"/api/auto-ideas/code?strategy=an-idea&code={seen}")[1]
    assert shown["text"] == GOOD and shown["read"] is False
    (s.path / "signal.py").write_text(GOOD.replace("fine", "swapped"))
    assert api("/api/auto-ideas/read", {"strategy": "an-idea", "code": shown["code"]}) == (409, {"error": CHANGED})
    assert deployments.auto_code("an-idea")["auto_code"]["read"] is False and not list((state.home() / lc.FOLDER).glob("read-*"))


def test_a_code_page_of_another_strategy_gives_nothing(strategy_factory, api):
    own = strategy_factory(name="my-own")
    written(GOOD)
    assert api(f"/api/auto-ideas/code?strategy=my-own&code={_hash(own.path / 'signal.py')}")[0] == 404
    assert "auto_code" not in deployments.auto_code("my-own")


def test_a_running_version_is_still_named_when_its_folder_is_gone(strat_home):
    s = written(GOOD)
    fp = versions.save(s)
    _runs(("live", fp))
    shutil.rmtree(s.path)
    row, = deployments.summary()
    assert row["auto_code"]["read"] is False
    lc.confirm_read("an-idea", "dashboard", row["auto_code"]["code"])
    assert deployments.summary()[0]["auto_code"]["read"] is True


def test_going_live_says_it_too(strategy_factory, monkeypatch):
    written(GOOD)
    state.write_json("deployments.json", [{"strategy": "an-idea", "symbol": "ZEPH", "mode": "live", "venue": "v", "approval": "ask"}])
    row, = deployments.summary()
    assert row["stage"] == "live" and row["auto_code"]["read"] is False


def test_the_list_of_strategies_goes_through_the_folders_once_not_once_for_each(strategy_factory, monkeypatch):
    for i in range(12):
        strategy_factory(name=f"my-{i}")
    real, calls = spec.discover, []
    monkeypatch.setattr(spec, "discover", lambda: calls.append(1) or real())
    monkeypatch.setattr(spec, "user_dir", lambda: state.home() / "somewhere-else")   # they stand in another folder
    assert len(deployments.stages()) >= 12
    assert len(calls) <= 2, "the page asks for this list on every refresh"
