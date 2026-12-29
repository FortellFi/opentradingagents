"""Runs the code of a strategy that Auto ideas wrote, always in a locked process of its own.

Nobody has read that code, and this app holds the exchange keys. So it never runs in this process, and in
no process that can reach a file, a key, the network or another program. Every call goes to a separate
process that gets the code and the candles and hands back a signal, held by the system's own sandbox:

* macOS, ``sandbox-exec``: everything is denied but reading Python itself and a few toolkit files.
* Linux, ``bwrap`` (bubblewrap): only those files exist for it; no network, no home folder.
* Neither, or one that does not hold when tried (``can_lock``): the code is not run at all, and Auto ideas
  cannot be turned on. There is no setting for this and no weaker way.

**The one door** is ``spec._load_generate``: every caller of every strategy gets its function there
(backtests, the code check, the live card, paper, what-if, a live deployment). For a locked strategy it
gets one that asks the locked process. Other strategies run exactly as before.

**Which strategies are locked** is one answer, from one function (``judge``): locked, unlocked or unknown.
Any of these says locked: the strategy's name or the hash of its code on this app's own record (one empty
file each in ``auto_ideas_code``), the mark beside the code, which goes along with a copy of the folder, a
second code file on the record, Auto ideas as the author in strategy.md, and for the saved copy a running
row uses also the strategy it was made from. **Unlocked is only what was proven**: every one of them was
read and none says locked. Everything else, any error included, is unknown, and runs locked like a yes.
What runs is the very bytes that were judged. One exception keeps a passing disk fault from changing a
strategy of the person's own while it trades: bytes this process already proved unlocked at that place stay so.

The limit: code that is edited **and** put in a new folder under a new name **and** without the mark **and**
with another author is not recognised. Somebody did that by hand, and it is their strategy then, checked
like any other.

**When there is no answer** (it died, hung, was too slow, or sent something else) the call raises, and a
raised call is never a signal. A process that died is started again once, at once. One that does not
answer in ``CALL_S`` seconds is ended and that strategy rests, longer each time; calls meanwhile fail at
once. ``dashboard.Live`` runs these strategies beside its own loops, so nobody waits for them.

What it cannot stop: a strategy that asks for bad trades. Only your limits hold those back.
"""
import atexit
import functools
import hashlib
import json
import marshal
import math
import os
import pickle
import platform
import re
import select
import shutil
import signal as signal_mod
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import state

RUNNER = Path(__file__).resolve().with_name("locked_runner.py")
FOLDER = "auto_ideas_code"       # the record, in the app home
MARK = ".auto-idea"              # beside the code
START_S, CALL_S = 10.0, 2.0      # to start Python, and for one answer
EASY_S, DEBT_S = 0.02, 10.0      # an answer may take EASY_S; what is over it adds up to DEBT_S at most
REST_S, REST_MAX_S = 20.0, 60.0  # after a failure, doubling
RETRY_WALL_S = 30.0              # between tests of a sandbox that did not hold
MAX_FILE = 1 << 20               # bytes of its one code file
MEMORY = 1 << 30                 # bytes one process may hold
MAX_ANSWER, MAX_REASON = 1 << 20, 300
IDLE_S, MAX_WORKERS = 300.0, 24
#: What a strategy may import from the toolkit (codecheck.ALLOWED_TOOLKIT) and what those need.
APP = ("__init__", "indicators", "library", "state", "kept", "logchain", "miniyaml")
NO_WALL = ("Auto ideas needs the system's own sandbox, to keep code nobody has read away from your files and keys. "
           "macOS has one; on Linux install bubblewrap (bwrap). There is none that works here, so it stays off.")
NO_SANDBOX = "this computer has no sandbox that works, so code nobody has read is not run"
UNREAD = "Written by Auto ideas. Nobody has read its code. It runs locked away from your files and keys."
READ = "Written by Auto ideas. You said you have read its code. It still runs locked away from your files and keys."


class NoSignal(RuntimeError):
    """The strategy gave no answer: its process died, hung, or sent something else. Not a signal."""

    def __init__(self, message: str, retry_in: float = REST_S):
        super().__init__(message)
        self.retry_in = retry_in


class StrategyRaised(ValueError):
    """The strategy's own code raised, as it would have in this process."""


class _Died(Exception):
    pass


# ------------------------------------------------------------------ the record

def _hash(code: bytes) -> str:
    """Of the code without its spaces and empty lines, so another layout is the same code."""
    return hashlib.sha256(re.sub(rb"\s+", b"", code)).hexdigest()


def _entries(name: str, code: bytes) -> List[str]:
    return [f"code-{_hash(code)}"] + ([f"name-{name}"] if re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", str(name)) else [])


def register(name: str, code: bytes) -> None:
    """Put a strategy on the record. Before its files are written, or this raises and they are not."""
    folder = state.home() / FOLDER
    folder.mkdir(exist_ok=True)
    for n in _entries(name, code):
        with open(folder / n, "w") as f:
            f.flush()
            os.fsync(f.fileno())


def mark(folder: Path) -> None:
    (Path(folder) / MARK).write_text("Written by Auto ideas: its code always runs in a locked process.\n")


def carry(src: Path, dest: Path, name: str) -> None:
    """``dest`` is a copy of the strategy in ``src`` that has not its final place yet: it is as locked as
    what it was copied from, also when only the mark there said so. Raises, and then there is no copy, when
    that cannot be written, cannot be told, or the copy is not what was judged."""
    got, files = judge(Path(src) / "signal.py", name)
    copied = {f.name: f.read_bytes() for f in Path(dest).glob("*.py")}
    if got == LOCKED:
        register(name, copied["signal.py"])
        mark(dest)
    elif got == UNKNOWN or copied != files:
        raise OSError("it cannot be told now whether anybody has read this code, so no copy is made; try again")


def mend(folder: Path, name: str) -> None:
    """A saved copy made before copies carried the lock, and known to be locked, gets its own mark and
    entry. Only on proof: what is merely unknown is never marked for good."""
    path = Path(folder) / "signal.py"
    try:
        if state.READ_ONLY or _there(path.with_name(MARK)) or judge(path, name)[0] != LOCKED:
            return
        register("", path.read_bytes())
        mark(folder)
    except OSError:      # it is judged again at every load, and looked at again by the next process
        pass


def forget_name(name: str) -> None:
    """The strategy never came to be: its name is free for one of the person's own. Its code stays."""
    try:
        (state.home() / FOLDER / f"name-{name}").unlink()
    except FileNotFoundError:
        pass


LOCKED, UNLOCKED, UNKNOWN = "locked", "unlocked", "unknown"
AUTHOR = "auto-ideas"            # in the strategy.md of everything Auto ideas writes

#: The code this process proved unlocked, for one path and name: every code file with its bytes.
_proven_own: Dict[Tuple[str, str], Dict[str, bytes]] = {}


def judge(path: Path, name: str) -> Tuple[str, Dict[str, bytes]]:
    """Whether the ``signal.py`` at ``path`` is code nobody has read, and the code files as they were judged,
    ``{file name: bytes}``: a caller that runs unlocked code runs these, never a second read. Never raises."""
    path, name = Path(path), str(name)
    files: Dict[str, bytes] = {}
    try:
        if not _there(path):
            return UNLOCKED, {}      # no code at all: nothing to run and nothing to lock
        files[path.name] = path.read_bytes()
        if _on_record(_entries(name, files[path.name])) or _marked(path):
            return LOCKED, files     # before anything beside it is looked at
        for n in sorted(os.listdir(path.parent)):
            f = path.parent / n
            if n == path.name or not n.endswith(".py") or stat.S_ISDIR(os.stat(f).st_mode):
                continue             # a folder is never loaded, whatever it is called
            files[n] = f.read_bytes()
            if _on_record(_entries("", files[n])) or _marked(f):
                return LOCKED, files
        if _author((path.parent / "strategy.md").read_bytes()) == AUTHOR:
            return LOCKED, files
        for src in _sources(path, name):
            got = LOCKED if _there(src / MARK) else judge(src / path.name, name)[0]
            if got == LOCKED:
                return LOCKED, files
            if got == UNKNOWN:
                raise OSError("its source cannot be read")
    except Exception:  # noqa: BLE001 - whatever it is, nothing was proven now
        own = _proven_own.get((str(path), name))
        try:
            if own and path.name not in files:
                files[path.name] = path.read_bytes()
        except OSError:
            own = None
        if own and all(own.get(n) == b for n, b in files.items()):
            return UNLOCKED, own     # proven before, and what could be read is the same
        return UNKNOWN, files
    if len(_proven_own) > 5000:
        _proven_own.clear()
    _proven_own[(str(path), name)] = files
    return UNLOCKED, files


def _on_record(entries: List[str]) -> bool:
    record = state.home() / FOLDER
    if not _there(record):           # Auto ideas never wrote one here
        return False
    if not stat.S_ISDIR(os.stat(record).st_mode):      # (a link to nothing raises)
        raise NotADirectoryError(str(record))
    return any([_there(record / n) for n in entries])


def _marked(f: Path) -> bool:
    """The mark beside a code file, or beside the file it is a link to."""
    real = Path(os.path.realpath(f))
    return _there(f.with_name(MARK)) or _there(real.with_name(MARK))


@functools.lru_cache(maxsize=2048)
def _author(strategy_md: bytes) -> str:
    """As the frontmatter says it. Raises when it cannot be read."""
    from . import spec
    front = strategy_md.decode("utf-8").split("---", 2)
    if front[0].strip() or len(front) < 3:
        raise ValueError("no frontmatter")
    return str((spec.yaml.safe_load(front[1]) or {}).get("author") or "").strip().lower()


def _sources(path: Path, name: str) -> List[Path]:
    """For a saved copy (``versions.py``): every folder of a strategy with its name. Else nothing."""
    from . import spec, versions
    if path.parent.parent.parent != state.home() / versions.DIR:
        return []
    return [d / name for d in spec.strategies_dirs() if _there(d) and _there(d / name)]


def is_locked(path: Path, name: str) -> bool:
    """Whether it runs in the locked process: yes unless it was proven that it need not."""
    return judge(path, name)[0] != UNLOCKED


def runs_locked(strategy: Any) -> bool:
    """The same for a loaded strategy: how it runs, once its code is loaded. That never changes for it,
    so nothing is looked up then."""
    fn = strategy._generate or strategy._generate_universe
    return getattr(fn, "locked", False) if fn else is_locked(strategy.path / "signal.py", strategy.name)


def _there(p: Path) -> bool:
    """Path.exists() says "no" to some errors. Here only "there is no such file" is a no."""
    try:
        os.lstat(p)
        return True
    except FileNotFoundError:
        return False


class NotOurs(ValueError):
    """Asked about a strategy that Auto ideas did not write."""


class CodeChanged(ValueError):
    """The person said yes to code that is not there any more."""


def short(code: bytes) -> str:
    """The exact code in a few letters: what a page shows, and hands back with "I have read it"."""
    return hashlib.sha256(code).hexdigest()[:16]


def _seen(name: str, code: Any) -> Tuple[Dict, bytes]:
    """The one piece of code in use (``versions.code_in_use``) whose ``short`` hash is ``code``, and its
    bytes, both from one read of the file. Raises when it is no strategy of Auto ideas, or not there."""
    from . import versions
    entries = versions.code_in_use(name) if re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", name) else []
    if not entries:
        raise NotOurs(f"{name[:64] or 'That'} was not written by Auto ideas")
    for e in entries:
        try:
            raw = e["path"].read_bytes()
        except OSError:
            continue
        if isinstance(code, str) and code == short(raw):
            return e, raw
    raise CodeChanged("The code changed since you opened this. Read it again.")


def _read_file(raw: bytes) -> Path:
    return state.home() / FOLDER / f"read-{hashlib.sha256(raw).hexdigest()}"


def text_of(name: str, code: Any) -> Dict:
    """The exact text of one piece of code in use, for the person to read before they say they did."""
    e, raw = _seen(name, code)
    return {"strategy": name, "code": short(raw), "version": e["version"], "where": e["where"], "read": _there(_read_file(raw)),
            "text": raw.decode("utf-8")}


def confirm_read(name: str, source: str, code: Any) -> None:
    """The person says, on the page, that they have read this code: ``code`` is the hash that came with
    what they saw. It is a yes to that code only. It changes what is said, never how it runs."""
    raw = _seen(name, code)[1]        # what was checked is what goes on the record
    _read_file(raw).parent.mkdir(exist_ok=True)
    _read_file(raw).write_text("")
    state.journal("auto_idea_read", source=source, strategy=name, code=short(raw))


def notice(name: str, symbol: Optional[str] = None, now: Optional[Dict] = None) -> Optional[Dict]:
    """What to say about a strategy of Auto ideas, None for every other one::

        {"read", "says", "code": the hash to show or confirm next, "versions": [{"version", "where", "code", "read", "runs"}]}

    Read means that the person read every version that can run now. Else ``code`` is the first they did not."""
    from . import versions
    now = now or versions.in_play()
    got = []
    for e in versions.code_in_use(name, symbol, now):
        try:
            raw = e["path"].read_bytes()
        except OSError:
            continue
        got.append({**{k: e[k] for k in ("version", "where", "runs")}, "code": short(raw), "read": _there(_read_file(raw))})
    if not got:
        return None
    new = [v for v in got if not v["read"]]
    says = UNREAD if new else READ
    if new and len(got) > 1:
        says += " Not read yet: " + "; ".join(f"version {v['version']} ({', '.join(v['where'])})" for v in new) + "."
    if now["held"] is None:
        says = f"{UNREAD} Open positions could not be looked up, so another version may be in use."
    return {"read": not new and now["held"] is not None, "says": says, "code": (new or got)[0]["code"], "versions": got}


# ------------------------------------------------------------------ the walls

def _python() -> Tuple[str, str]:
    """The real Python program and its folder, not a venv's link to it."""
    exe = os.path.realpath(getattr(sys, "_base_executable", None) or sys.executable)
    return exe, os.path.realpath(sys.base_prefix)


def _site() -> List[str]:
    return [p for p in sys.path if os.path.basename(p) in ("site-packages", "dist-packages") and os.path.isdir(p)]


def _app_files() -> Dict[str, str]:
    return {"dashboard" if n == "__init__" else f"dashboard.{n}": str(RUNNER.with_name(f"{n}.py")) for n in APP}


def _readable() -> Tuple[List[str], List[str]]:
    """(folders, files) a worker may read."""
    top = RUNNER.parent.parent
    folders = [_python()[1], *_site(), str(top / "library"), str(top / "community" / "library")]
    return [os.path.realpath(p) for p in folders], [os.path.realpath(p) for p in (str(RUNNER), *_app_files().values())]


def _mac(cmd: List[str]) -> List[str]:
    exe, prefix = _python()
    folders, files = _readable()
    above = {str(p) for f in folders + files + [exe] for p in Path(f).parents}
    folders += ["/usr/lib", "/usr/share/zoneinfo", "/private/var/db/timezone", "/private/var/db/dyld",
                "/System/Library", "/System/Volumes/Preboot/Cryptexes"]
    files += ["/", "/dev/null", "/dev/urandom", "/private/etc/localtime"]

    def names(paths, how):
        return " ".join(f"({how} {json.dumps(p, ensure_ascii=False)})" for p in sorted(set(paths)))
    profile = "\n".join([
        "(version 1)", "(deny default)",
        # "deny default" leaves this open: another process's environment could be read through it
        "(deny process-info*)", "(allow process-info* (target self))",
        f"(allow process-exec {names([exe, prefix + '/Resources/Python.app/Contents/MacOS/Python'], 'literal')})",
        f"(allow file-read-metadata {names(above, 'literal')})",
        f"(allow file-read* {names(folders, 'subpath')} {names(files, 'literal')})",
        '(allow file-write* (literal "/dev/null"))',
        '(allow sysctl-read (sysctl-name "hw.pagesize" "hw.pagesize_compat" "hw.ncpu" "hw.machine" "kern.osversion" '
        '"kern.osrelease" "kern.ostype" "kern.version"))'])
    return ["/usr/bin/sandbox-exec", "-p", profile, *cmd]


def _linux(cmd: List[str]) -> List[str]:
    exe, prefix = _python()
    folders, files = _readable()
    if prefix == "/usr":   # the system's Python: its library only, not every program
        folders = [f for f in folders if f != "/usr"]
    out = [shutil.which("bwrap") or "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
           "--proc", "/proc", "--dev", "/dev"]
    for p in ("/usr/lib", "/usr/lib64", "/lib", "/lib64", "/usr/share/zoneinfo", "/etc/localtime", "/etc/ld.so.cache",
              exe, *sorted(set(folders)), *files):
        out += ["--ro-bind-try", p, p]
    return [*out, *cmd]


def _wall() -> Optional[str]:
    if platform.system() == "Darwin" and os.path.exists("/usr/bin/sandbox-exec"):
        return "sandbox-exec"
    if platform.system() == "Linux" and shutil.which("bwrap"):
        return "bwrap"
    return None


def _command(wall: str) -> List[str]:
    """How a locked process is started. There is no other way to start one: without a wall this fails."""
    cmd = [_python()[0], "-I", "-S", "-B", "-X", "utf8", str(RUNNER)]
    return {"sandbox-exec": _mac, "bwrap": _linux}[wall](cmd)


_proven: Optional[str] = None       # the wall that held when it was tried, for as long as this program runs
_tried_at = -1e9
_testing = threading.Lock()


def _held() -> str:
    """The wall to start a locked process in. It is tried once, by a process that tries to get out, and
    then stands. Raises :class:`NoSignal` when there is none: then nothing runs."""
    global _proven, _tried_at
    if _proven:
        return _proven
    with _testing:
        if _proven:
            return _proven
        wall = _wall()
        if wall and time.monotonic() - _tried_at >= RETRY_WALL_S:
            for _ in range(2):       # one slow start is not a broken sandbox
                tried = _try_walls(wall)
                if tried is not None and not any(tried.values()):
                    _proven = wall
                    return wall
            _tried_at = time.monotonic()
    raise NoSignal(NO_SANDBOX, RETRY_WALL_S)


def can_lock(fresh: bool = False) -> bool:
    global _tried_at
    if fresh:
        _tried_at = -1e9
    try:
        return bool(_held())
    except NoSignal:
        return False


def _try_walls(wall: str, seconds: float = START_S) -> Optional[Dict[str, bool]]:
    """Which attempts got through, or None when no process could be started. A made-up secret only."""
    with tempfile.TemporaryDirectory(prefix="opentradingagents-wall-") as d, socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        word, f = os.urandom(8).hex(), Path(d) / "made-up-secret"
        f.write_text(word)
        ask = {"port": srv.getsockname()[1], "file": os.path.realpath(f), "word": word, "pid": os.getpid(),
               "program": "/usr/bin/true" if os.path.exists("/usr/bin/true") else "/bin/true"}
        p = _Process(wall)
        try:
            p.start(seconds)
            p.send({"probe": ask, "memory": MEMORY})
            return {k: bool(v) for k, v in p.receive(seconds)["probe"].items()}
        except Exception:  # noqa: BLE001
            return None
        finally:
            p.kill()


# ------------------------------------------------------------------ one process

class _Process:
    def __init__(self, wall: str):
        self.wall, self.p, self.rest = wall, None, b""

    def start(self, seconds: float = START_S) -> None:
        env = {"PATH": "/usr/bin:/bin", "HOME": "/nowhere", "OPENTRADINGAGENTS_HOME": "/nowhere", "OPENBLAS_NUM_THREADS": "1",
               **{k: os.environ[k] for k in ("TZ", "SYSTEMROOT") if os.environ.get(k)}}
        posix = os.name != "nt"
        self.p = subprocess.Popen(_command(self.wall), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=env, cwd="/" if posix else None, bufsize=0,
                                  start_new_session=posix)
        if posix:
            os.set_blocking(self.p.stdin.fileno(), False)
        if self.receive(seconds).get("ready") != list(sys.version_info[:3]):
            raise _Died("it is another Python")

    def kill(self) -> None:
        p, self.p = self.p, None
        if p is None:
            return
        if p.poll() is None:
            try:
                os.killpg(p.pid, signal_mod.SIGKILL)   # it leads its own group
            except (OSError, AttributeError):
                p.kill()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            pass
        for f in (p.stdin, p.stdout):
            try:
                f.close()
            except OSError:
                pass

    def too_big(self) -> bool:
        return _memory(self.p.pid) > MEMORY

    def _wait(self, fd: int, write: bool, end: float) -> None:
        """Until the pipe is ready. Raises when the time is up or it holds too much memory."""
        p = select.poll()
        p.register(fd, select.POLLOUT if write else select.POLLIN)
        while not p.poll(max(0.0, min(end - time.monotonic(), 0.02)) * 1000):
            if time.monotonic() >= end:
                raise TimeoutError
            if self.too_big():
                raise _Died("it used too much memory")

    def send(self, obj: Any, seconds: float = CALL_S) -> None:
        try:
            body = b"m" + marshal.dumps(obj)
        except ValueError:   # a value marshal does not know, such as a date in the settings
            body = b"p" + pickle.dumps(obj)
        data, end = memoryview(len(body).to_bytes(4, "big") + body), time.monotonic() + seconds
        while data:
            try:
                data = data[os.write(self.p.stdin.fileno(), data):]
            except BlockingIOError:
                self._wait(self.p.stdin.fileno(), True, end)
            except OSError:
                raise _Died("its process ended") from None

    def receive(self, seconds: float) -> Dict:
        fd, end, out, need = self.p.stdout.fileno(), time.monotonic() + seconds, self.rest, 4
        while len(out) < need or need == 4:
            if len(out) >= 4 == need:
                need = 4 + int.from_bytes(out[:4], "big")
                if not 4 < need <= MAX_ANSWER:
                    raise _Died("its answer was empty or too long")
                continue
            self._wait(fd, False, end)
            b = os.read(fd, 1 << 16)   # as much as there is: every wait can cost a busy app 5 ms
            if not b:
                raise _Died("its process ended")
            out += b
        out, self.rest = out[:need], out[need:]
        try:
            got = json.loads(out[4:])
        except (ValueError, RecursionError):
            got = None
        if not isinstance(got, dict):
            raise _Died("its answer could not be read")
        return got


def _memory(pid: int) -> int:
    """Bytes a process holds now, 0 when it cannot be told. Linux also has a hard limit (RLIMIT_AS)."""
    try:
        if platform.system() == "Darwin":
            import ctypes
            buf = (ctypes.c_uint64 * 40)()   # rusage_info_v0: a 16 byte id, then ri_phys_footprint as the 8th number
            return int(buf[2 + 7]) if ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(buf)) == 0 else 0
        return int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except Exception:  # noqa: BLE001
        return 0


# ------------------------------------------------------------------ one process for each strategy version

class Worker:
    def __init__(self, name: str, folder: str, files: Dict[str, bytes], fn: str):
        self.name, self.folder, self.files, self.fn = name, folder, files, fn
        self.lock, self.proc, self.seq = threading.Lock(), None, 0
        self.fails, self.rest_until, self.error, self.used, self.debt = 0, 0.0, None, time.monotonic(), 0.0

    def _start(self) -> None:
        """A new process, kept only once it has loaded the code and said so."""
        self.stop()
        p = _Process(_held())
        try:
            p.start()
            p.send({"files": self.files, "folder": self.folder, "fn": self.fn, "app": _app_files(), "site": _site(),
                    "module": "opentradingagents_signal_" + self.name.replace("-", "_"), "memory": MEMORY})
            got = p.receive(CALL_S)
            if not got.get("loaded"):
                raise StrategyRaised(f"signal.py could not be loaded: {str(got.get('error'))[:500]}")
        except BaseException:
            p.kill()
            raise
        self.proc = p
        _watch()

    def stop(self) -> None:
        p, self.proc = self.proc, None
        if p:
            p.kill()

    def rest(self, why: str) -> NoSignal:
        self.fails += 1
        secs = min(REST_S * 2 ** min(self.fails - 1, 8), REST_MAX_S)
        self.error, self.rest_until, self.debt = why, time.monotonic() + secs, 0.0
        return NoSignal(f"{self.name} gave no signal ({why}); it is tried again in {secs:.0f} s", secs)

    def ask(self, candles: Any, params: Dict, side: Any) -> Any:
        with self.lock:
            now = self.used = time.monotonic()
            if now < self.rest_until:
                left = self.rest_until - now
                raise NoSignal(f"{self.name} gave no signal ({self.error}); it is tried again in {left:.0f} s", left)
            why = ""
            for _ in range(2):   # a dead one is started again once; a hung one is not, others are waiting
                try:
                    if self.proc is None:
                        self._start()
                    t = time.monotonic()
                    self.seq += 1
                    self.proc.send((self.seq, candles, params, side))
                    got = self.proc.receive(CALL_S)
                    if got.get("seq") != self.seq:
                        raise _Died("its answer was for another question")
                    if self.proc.too_big():
                        raise _Died("it used too much memory")
                    # a strategy slow on every call would hold up whoever steps through many candles
                    self.debt = max(0.0, self.debt + time.monotonic() - t - EASY_S)
                    if self.debt > DEBT_S:
                        why = "it is too slow"
                        break
                    self.fails, self.error = 0, None
                    if "ok" not in got:
                        raise StrategyRaised(str(got.get("error") or "the strategy gave no signal")[:500])
                    return got["ok"]
                except StrategyRaised:
                    raise
                except TimeoutError:
                    why = "it did not answer in time"
                    break
                except (_Died, OSError, ValueError) as e:
                    why = str(e) or type(e).__name__
                    self.stop()
            self.stop()
            raise self.rest(why)


_pool: Dict[str, Worker] = {}
_pool_lock = threading.Lock()


WATCH_S = 1.0
_watcher: Optional[threading.Thread] = None


def _watch() -> None:
    """One thread looks at every process now and then, idle ones too: a strategy can go on taking memory
    after it answered. It ends when there is no process left."""
    global _watcher

    def look() -> None:
        global _watcher
        while True:
            time.sleep(WATCH_S)
            with _pool_lock:
                procs = [p for p in (w.proc for w in _pool.values()) if p]
                if not procs:
                    _watcher = None
                    return
            for p in procs:
                sub = p.p
                if sub and sub.poll() is None and _memory(sub.pid) > MEMORY:
                    sub.kill()       # whoever asks it next finds that it ended, and starts a new one
    with _pool_lock:
        if _watcher is None:
            _watcher = threading.Thread(target=look, daemon=True, name="locked-watch")
            _watcher.start()


def _worker(name: str, folder: str, files: Dict[str, bytes], fn: str) -> Worker:
    key = "\0".join([name, fn, *(f"{n}:{hashlib.sha256(b).hexdigest()}" for n, b in sorted(files.items()))])
    now, idle = time.monotonic(), []
    with _pool_lock:
        w = _pool.get(key)
        if w is None:
            w = _pool[key] = Worker(name, folder, files, fn)
        w.used = now
        others = sorted((x for x in _pool.values() if x is not w and x.proc), key=lambda x: x.used)
        for i, x in enumerate(others):
            if (now - x.used > IDLE_S or len(others) - i >= MAX_WORKERS) and x.lock.acquire(blocking=False):
                idle.append(x)   # its process only: it keeps its rest, and starts again when asked
    for x in idle:
        x.stop()
        x.lock.release()
    return w


def code_of(folder: Path) -> Dict[str, bytes]:
    """The strategy's code, read once and kept: a worker started again later runs these bytes, never an
    edit made since. It is one file, ``signal.py``: the person says that they read that text, so a second
    code file beside it is an error (ValueError) and nothing runs. Only a plain file that is really in the
    folder: a link could carry any file of the person's into the worker, so one is an error too."""
    out: Dict[str, bytes] = {}
    d = os.open(os.path.realpath(folder), os.O_RDONLY | os.O_DIRECTORY)
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".py"))
        if "signal.py" not in names:
            raise ValueError("its signal.py is gone")
        other = [n for n in names if n != "signal.py"]
        if other:
            raise ValueError(f"it has another code file, {other[0][:80]}. Code nobody has read is one file, signal.py, "
                             f"so that what you read is all that runs")
        for n in names:
            try:   # the open itself refuses a link, so nothing can be swapped in after a look
                f = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=d)
            except OSError as e:
                link = stat.S_ISLNK(os.stat(n, dir_fd=d, follow_symlinks=False).st_mode)
                raise ValueError(f"{n} is a link to another file; put the file itself in the folder" if link else
                                 f"{n} cannot be read ({type(e).__name__})") from None
            with os.fdopen(f, "rb") as fh:
                st = os.fstat(f)
                if not stat.S_ISREG(st.st_mode):
                    raise ValueError(f"{n} is not a plain file")
                if st.st_nlink > 1:
                    raise ValueError(f"{n} is a hard link, the same file as one elsewhere; put a copy of it in the folder")
                body = fh.read(MAX_FILE + 1)
                if len(body) > MAX_FILE:
                    raise ValueError(f"{n} is larger than {MAX_FILE >> 20} MB")
                out[n] = body
    finally:
        os.close(d)
    return out


def _price(v: Any) -> Optional[float]:
    try:
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:   # a whole number too large for a float
        return None


def _signal(got: Any) -> Dict:
    """One signal, each value looked at again: ``spec.normalize_signal`` reads it after this."""
    if not isinstance(got, dict):
        raise StrategyRaised("the strategy gave no signal")
    num = {k: _price(got.get(k)) for k in ("stop", "target")}
    words = "".join(c if c.isprintable() else " " for c in str(got.get("reason") or "")[:MAX_REASON])
    return {"action": str(got.get("action")), **num, "reason": words}


def function_for(path: Path, name: str, fn: str, judged: Optional[Dict[str, bytes]] = None) -> Callable:
    """What ``spec._load_generate`` hands out for a locked strategy. The files are read here, once, and are the
    ones that were ``judged``."""
    folder = Path(path).parent
    if not _wall():     # Windows, or Linux without bwrap: said at once, before a file is opened
        raise NoSignal(NO_SANDBOX, RETRY_WALL_S)
    try:
        files = code_of(folder)
    except (OSError, ValueError) as e:
        raise NoSignal(f"{name} is not run: {e if isinstance(e, ValueError) else 'its folder cannot be read'}",
                       REST_MAX_S) from None

    if judged and judged.get("signal.py") not in (None, files.get("signal.py")):
        raise NoSignal(f"{name} is not run: its code changed while it was loaded", REST_S)

    def ask(candles, params, side):
        got = _worker(name, str(folder), files, fn).ask(candles, dict(params), side)
        if fn == "generate":
            return _signal(got)
        if not isinstance(got, list) or any(not isinstance(p, list) or len(p) != 2 for p in got):
            raise StrategyRaised("generate_universe() gave something else than weights")
        return {str(k): v for k, v in got}
    ask.locked = True
    return ask


def retry_in(name: str) -> Optional[float]:
    """Seconds until a strategy that gave no answer is asked again; None when none is resting."""
    now = time.monotonic()
    with _pool_lock:
        left = [w.rest_until - now for w in _pool.values() if w.name == name and w.rest_until > now]
    return max(left) if left else None


def stop_all() -> None:
    with _pool_lock:
        ws = list(_pool.values())
        _pool.clear()
    for w in ws:
        w.stop()


atexit.register(stop_all)
