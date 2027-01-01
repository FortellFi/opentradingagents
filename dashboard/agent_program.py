"""Ask the person's own agent program one question, and get text back. Nothing else.

This app runs no AI model itself. With Auto ideas on (``auto_ideas.py``) it starts the agent program
the person already has and is signed in to, on their own plan, for one answer at a time.

**The program only writes text.** It is started with no tools at all, no file access, no shell, no
network tools, no MCP servers, no project instructions, no skills, no plugins of the person's and no
hooks. That is asked for on its command line, and then checked: the program's own first line says
which tools and servers it has, and one of either ends it before an answer is read. So does an answer
that tries to use a tool. The prompt goes in on standard input and one answer comes out.

**Which program** comes from ``PROGRAMS``, a fixed table in this file. No setting holds a command, and
only a plain model name is ever added to one. A program joins the table only when it can be started as
bare as this. Codex is not in it: its command line keeps a shell tool, in a read-only sandbox.

**What it is given**: a short list of ordinary variables (``KEEP``). No key, nothing of this app and
nothing of a surrounding agent session goes in, so it uses its own normal sign-in. It works in an
empty temporary folder, at low priority, with a time limit and a limit on what it may print.

**It never outlives the dashboard** (``run``): a small guard process holds a pipe whose other end only
this process has. When this process ends in any way, kill -9 included, the pipe closes and the guard
ends the whole group. The same guard runs the backtests of Auto ideas.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional

ANSWER_SECONDS = 600            # one answer
STATUS_SECONDS = 15             # asking it whether it is signed in
MAX_OUTPUT = 4 * 1024 * 1024    # everything it prints, its thinking included
STOP_SECONDS = 4.0              # how long a stopped group gets before it is killed hard

#: Where an installed program usually is, for a dashboard started without the person's own PATH.
INSTALL_DIRS = ("~/.local/bin", "~/.claude/local", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin",
                "/home/linuxbrew/.linuxbrew/bin", "~/.npm-global/bin", "~/AppData/Roaming/npm")

PROGRAMS: Dict[str, Dict] = {
    "claude-code": {
        "label": "Claude Code", "program": "claude",
        # no tools, no MCP servers, no settings files, no customizations, nothing kept on disk
        "args": ["-p", "--output-format", "stream-json", "--verbose", "--tools", "", "--strict-mcp-config",
                 "--setting-sources=", "--safe-mode", "--disable-slash-commands", "--no-chrome",
                 "--permission-mode", "dontAsk", "--no-session-persistence"],
        "system": "--system-prompt=", "model": "--model=",
        "env": {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
        "status": ["auth", "status"], "signed_in": "loggedIn",      # whether it is signed in, without a question
        "sign_in": "Claude Code is signed out. Open it in a terminal, sign in, then run one now.",
    },
}
NOT_FOUND = "No agent program was found on this computer. Install Claude Code and sign in to it, then run one now."

#: The only variables passed on. Never a key, never this app's own, never an agent session's.
KEEP = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "COMSPEC",
        "PATHEXT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CLAUDE_CONFIG_DIR", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS",
        "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy")

_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]{0,79}")


def is_model_id(text: Any) -> bool:
    """A name that can go on a command line as a model: no spaces, never an option."""
    return isinstance(text, str) and bool(_MODEL.fullmatch(text))


def find() -> Optional[Dict]:
    """The first program of the table that is installed: ``{"key", "label", "path"}``, or None."""
    for key, p in PROGRAMS.items():
        places = [d for d in (os.environ.get("PATH") or "").split(os.pathsep) if os.path.isabs(d)]
        places += [os.path.expanduser(d) for d in INSTALL_DIRS]
        path = shutil.which(p["program"], path=os.pathsep.join(places))
        if path:
            return {"key": key, "label": p["label"], "path": path}
    return None


def clean_env(program: Optional[str] = None, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment of a child: ``KEEP``, a PATH, and what the caller adds."""
    env = {k: os.environ[k] for k in KEEP if os.environ.get(k)}
    for k in list(env):
        if k.lower().endswith("_proxy") and "@" in env[k]:   # it holds a password
            env.pop(k)
    dirs = [os.path.dirname(program)] if program else []
    dirs += [d for d in (os.environ.get("PATH") or os.defpath).split(os.pathsep) if os.path.isabs(d)]
    env["PATH"] = os.pathsep.join(dict.fromkeys(dirs + [os.path.expanduser(d) for d in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")]))
    env.update(extra or {})
    return env


# ------------------------------------------------------------------ one guarded child

# argv: the number of bytes that go to the child, then the child's command. Standard input: those bytes,
# then nothing until the dashboard ends or stops us, which closes it. We lead our own process group.
GUARD = r"""
import os, signal, subprocess, sys, threading, time
left, data = int(sys.argv[1]), b""
while left:
    b = os.read(0, min(left, 65536))
    if not b:
        os._exit(1)
    data, left = data + b, left - len(b)
try:
    os.nice(10)
except (AttributeError, OSError):
    pass
end = threading.Event()
for name in ("SIGTERM", "SIGINT", "SIGHUP"):
    if hasattr(signal, name):
        signal.signal(getattr(signal, name), lambda *_: end.set())
lead = hasattr(os, "getpgrp") and os.getpgrp() == os.getpid()
try:
    p = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE)
except OSError as e:
    sys.stderr.write("could not start: %s\n" % e)
    sys.stderr.flush()
    os._exit(127)
def feed():
    try:
        p.stdin.write(data)
        p.stdin.close()
    except OSError:
        pass
def watch():
    try:
        while os.read(0, 64):
            pass
    except OSError:
        pass
    end.set()
for f in (feed, watch):
    threading.Thread(target=f, daemon=True).start()
while p.poll() is None and not end.wait(0.1):
    pass
rc = p.poll()
if rc is not None:
    if lead:
        os.killpg(0, signal.SIGTERM)
    os._exit(rc if 0 <= rc < 256 else 1)
if lead:
    os.killpg(0, signal.SIGTERM)
else:
    p.terminate()
stop = time.time() + 2
while p.poll() is None and time.time() < stop:
    time.sleep(0.05)
if lead:
    os.killpg(0, signal.SIGKILL)
p.kill()
os._exit(1)
"""


def run(cmd: List[str], data: bytes = b"", *, env: Dict[str, str], cwd: str, seconds: float,
        max_output: int = MAX_OUTPUT, stop: Optional[threading.Event] = None,
        on_line: Optional[Callable[[bytes], Optional[str]]] = None) -> Dict:
    """Run one program behind its guard and wait for it. Holds no lock of this app.

    ``on_line`` sees each line as it is printed and may return a reason to end the program at once.
    Returns ``{"rc", "out", "err", "ended", "why", "seconds"}``; ``ended`` is None when it ended by
    itself, else ``timeout``, ``stopped``, ``too_big`` or ``refused``."""
    stop = stop or threading.Event()
    kw: Dict[str, Any] = {"start_new_session": True} if hasattr(os, "setsid") else {}
    began = time.monotonic()
    guard = subprocess.Popen([sys.executable, "-I", "-c", GUARD, str(len(data)), *cmd], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd, **kw)
    out, err = bytearray(), bytearray()
    said: Dict[str, Optional[str]] = {"ended": None, "why": None}
    over = threading.Event()

    def end(word: str, why: Optional[str] = None) -> None:
        if not over.is_set():
            said.update(ended=word, why=why)
            over.set()

    def feed() -> None:
        try:
            guard.stdin.write(data)
            guard.stdin.flush()      # left open: closing it is what ends the group
        except OSError:
            pass

    def read(pipe, into: bytearray, lines: bool) -> None:
        seen = 0
        while True:
            try:
                b = os.read(pipe.fileno(), 65536)
            except (OSError, ValueError):
                return
            if not b:
                return
            if over.is_set():
                continue             # keep draining, so nothing blocks on a full pipe
            into += b
            if len(into) > max_output:
                end("too_big")
                continue
            while lines and on_line and not over.is_set():
                nl = into.find(b"\n", seen)
                if nl < 0:
                    break
                line, seen = bytes(into[seen:nl]), nl + 1
                try:
                    why = on_line(line)
                except Exception as e:  # noqa: BLE001 - what cannot be checked is not used
                    why = f"its output could not be checked ({type(e).__name__})"
                if why:
                    end("refused", why)

    readers = [threading.Thread(target=read, args=a, daemon=True)
               for a in ((guard.stdout, out, True), (guard.stderr, err, False))]
    for t in [threading.Thread(target=feed, daemon=True), *readers]:
        t.start()
    try:
        while guard.poll() is None:
            if stop.is_set():
                end("stopped")
            elif time.monotonic() - began > seconds:
                end("timeout")
            if over.wait(0.1):
                break
    finally:
        _finish(guard)
        for t in readers:
            t.join(2)
        for pipe in (guard.stdout, guard.stderr):
            try:
                pipe.close()
            except OSError:
                pass
    if said["ended"] is None and over.is_set():
        said["ended"] = "stopped"
    return {"rc": guard.returncode, "out": bytes(out), "err": bytes(err).decode("utf-8", "replace")[-4000:],
            "ended": said["ended"], "why": said["why"], "seconds": round(time.monotonic() - began, 1)}


def _finish(guard: subprocess.Popen) -> None:
    """Close the pipe, so the guard ends its group; past the time, or when the guard itself was
    killed, end the group from here."""
    running = guard.poll() is None
    try:
        guard.stdin.close()
    except OSError:
        pass
    if running:
        try:
            guard.wait(STOP_SECONDS)
            return
        except subprocess.TimeoutExpired:
            pass
    if running or (guard.returncode or 0) < 0:
        try:
            if hasattr(os, "killpg"):
                os.killpg(guard.pid, signal.SIGKILL)   # the guard leads its own group: its id is the group's
            else:
                guard.kill()
        except OSError:
            pass
    try:
        guard.wait(2)
    except subprocess.TimeoutExpired:
        pass


# ------------------------------------------------------------------ one answer

class NoAnswer(Exception):
    """The program gave no answer that can be used. ``kind``: signed_out, limit, model, old, timeout,
    stopped, too_big, unsafe or failed. The text is one plain sentence."""

    def __init__(self, kind: str, says: str):
        super().__init__(says)
        self.kind = kind


_SIGNED_OUT = re.compile(r"not logged in|please run /login|invalid api key|authentication_|oauth token|\b401\b", re.I)
_LIMIT = re.compile(r"usage limit|hit your limit|limit reached|rate.?limit|\b429\b|overloaded|\b529\b", re.I)


class _Reader:
    """Reads the program's own lines as they come: what it has, what it says, which model said it."""

    def __init__(self):
        self.ready, self.model, self.text, self.error, self.ok, self.usage = False, None, None, "", False, {}

    def __call__(self, line: bytes) -> Optional[str]:
        if not line.strip():
            return None
        try:
            d = json.loads(line)
        except (ValueError, RecursionError):
            return "it printed something that is not its own format"
        if not isinstance(d, dict):
            return "it printed something that is not its own format"
        kind = d.get("type")
        if kind == "system" and d.get("subtype") == "init":
            # no list at all is as bad as a full one: only a program that says "none" goes on
            if d.get("tools") != [] or d.get("mcp_servers") != []:
                return "it started with tools"
            self.ready = True
        elif kind == "assistant":
            if not self.ready:
                return "it did not say which tools it has"
            msg = d.get("message") if isinstance(d.get("message"), dict) else {}
            parts = msg.get("content") if isinstance(msg.get("content"), list) else []
            if any(not isinstance(p, dict) or p.get("type") not in ("text", "thinking", "redacted_thinking") for p in parts):
                return "it tried to use a tool"
            if d.get("error"):
                self.error = str(d["error"])
            elif is_model_id(msg.get("model")):
                self.model = msg["model"]
        elif kind == "user":
            return "it tried to use a tool"
        elif kind == "result":
            self.ok = d.get("is_error") is False and d.get("subtype") == "success"
            self.text = d.get("result") if isinstance(d.get("result"), str) else None
            u = d.get("usage") if isinstance(d.get("usage"), dict) else {}
            n = [u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
            self.usage = {"tokens_in": sum(x for x in n if isinstance(x, int)),
                          "tokens_out": u.get("output_tokens") if isinstance(u.get("output_tokens"), int) else 0}
        return None


def signed_out(program: Dict) -> bool:
    """Whether the program itself says it is signed out. No question is asked and nothing of the plan is used. A version that does
    not know the command would take its words for a question, so its help is read first. Unknown is no."""
    p = PROGRAMS[program["key"]]
    folder = tempfile.mkdtemp(prefix="opentradingagents-agent-")
    try:
        got: Dict[str, Any] = {}
        for more in (["--help"], []):
            got = run([program["path"], *p["status"], *more], env=clean_env(program["path"], p["env"]), cwd=folder, seconds=STATUS_SECONDS)
            if more and (got["ended"] or f"{p['program']} {' '.join(p['status'])}".encode() not in got["out"]):
                return False
        said = json.loads(got["out"])
        return isinstance(said, dict) and said.get(p["signed_in"]) is False
    except (OSError, ValueError, RecursionError):
        return False
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def ask(system: str, prompt: str, model: str = "", stop: Optional[threading.Event] = None,
        program: Optional[Dict] = None, seconds: float = ANSWER_SECONDS) -> Dict:
    """One prompt, one answer: ``{"text", "model", "tokens_in", "tokens_out", "seconds"}``. ``model`` in
    the answer is the one the program says answered, never the one asked for. Raises :class:`NoAnswer`."""
    program = program or find()
    if not program:
        raise NoAnswer("no_agent", NOT_FOUND)
    p = PROGRAMS[program["key"]]
    label = p["label"]
    cmd = [program["path"], *p["args"], p["system"] + system]
    if model:
        if not is_model_id(model):
            raise NoAnswer("model", f"{label} cannot be asked for that model: use the model's own id.")
        cmd.append(p["model"] + model)
    r = _Reader()
    folder = tempfile.mkdtemp(prefix="opentradingagents-agent-")
    try:
        got = run(cmd, prompt.encode("utf-8"), env=clean_env(program["path"], p["env"]), cwd=folder, seconds=seconds,
                  stop=stop, on_line=r)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if got["ended"] == "stopped":
        raise NoAnswer("stopped", "It was stopped.")
    if got["ended"] == "timeout":
        raise NoAnswer("timeout", f"{label} took longer than {seconds / 60:.0f} minutes.")
    if got["ended"] == "too_big":
        raise NoAnswer("too_big", f"{label} answered far too much text.")
    if got["ended"] == "refused":
        raise NoAnswer("unsafe", f"{label} was stopped: {got['why']}. Auto ideas only takes text from it.")
    if r.text is None or not r.ok or got["rc"] != 0:
        words = " ".join([r.error, r.text or "", got["err"]])
        if _SIGNED_OUT.search(words):
            raise NoAnswer("signed_out", p["sign_in"])
        if "model_not_found" in words:
            raise NoAnswer("model", f"{label} does not know the model {model or 'it was set to'}. Pick another in the settings.")
        if _LIMIT.search(words):
            raise NoAnswer("limit", f"Your {label} plan has no room left right now.")
        if "unknown option" in words:
            raise NoAnswer("old", f"This {label} is too old for Auto ideas. Update it, then run one now.")
        raise NoAnswer("failed", f"{label} stopped without an answer.")
    if not r.ready or not r.model:
        raise NoAnswer("unsafe", f"{label} did not say which tools it has or which model answered.")
    return {"text": r.text, "model": r.model, **r.usage, "seconds": got["seconds"]}
