"""The agent program of Auto ideas only writes text (agent_program.py): how it is started, what it is
given, what it is refused for, and that it never outlives this process. A stand-in program is used
everywhere (support/fake_agent.py); no test asks a real AI."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "support"))
from fake_agent import FakeAgent  # noqa: E402

from dashboard import agent_program as ap  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
posix = pytest.mark.skipif(os.name == "nt", reason="process groups")


@pytest.fixture
def agent(tmp_path, monkeypatch):
    a = FakeAgent(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{a.folder}{os.pathsep}{os.environ['PATH']}")
    a.answer("hello")
    return a


def gone(pid, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.05)
    return False


def refused(kind):
    with pytest.raises(ap.NoAnswer) as e:
        ap.ask("SYSTEM", "PROMPT", seconds=20)
    assert e.value.kind == kind, (e.value.kind, str(e.value))
    return str(e.value)


def test_it_is_started_with_nothing_and_the_real_model_is_kept(agent, monkeypatch):
    for k, v in (("CLAUDECODE", "1"), ("CLAUDE_CODE_ENTRYPOINT", "cli"), ("CLAUDE_CODE_SSE_PORT", "1"), ("AI_AGENT", "x"),
                 ("ANTHROPIC_API_KEY", "made-up"), ("ANTHROPIC_MODEL", "m"), ("AWS_SECRET_ACCESS_KEY", "made-up"),
                 ("MY_TOKEN", "made-up"), ("OPENTRADINGAGENTS_AGENT", "me"), ("OPENTRADINGAGENTS_ROLE", "reader"),
                 ("PYTHONPATH", "/x"), ("NODE_OPTIONS", "--require /x.js"), ("HTTPS_PROXY", "http://me:made-up@proxy:1")):
        monkeypatch.setenv(k, v)
    got = ap.ask("SYSTEM", "PROMPT with \u20ac", "some-model-5")
    assert got["text"] == "hello" and got["model"] == "real-model-1"      # never the one asked for
    assert (got["tokens_in"], got["tokens_out"]) == (900, 700)
    c, = agent.calls()
    assert c["prompt"] == "PROMPT with \u20ac" and "PROMPT" not in " ".join(c["argv"])
    a = c["argv"]
    assert a[a.index("--tools") + 1] == ""
    for flag in ("-p", "--strict-mcp-config", "--setting-sources=", "--safe-mode", "--disable-slash-commands",
                 "--no-session-persistence", "--no-chrome"):
        assert flag in a, flag
    assert a[a.index("--permission-mode") + 1] == "dontAsk" and a[-2:] == ["--system-prompt=SYSTEM", "--model=some-model-5"]
    assert not {x.split("=")[0] for x in a} & {"--mcp-config", "--add-dir", "--allowedTools", "--allowed-tools", "--settings",
                                               "--plugin-dir", "--agents", "--dangerously-skip-permissions", "--continue"}
    # what may be there: the short list, a PATH and our own two switches (macOS adds one of its own)
    assert set(c["env"]) <= set(ap.KEEP) | {"PATH", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
                                            "__CF_USER_TEXT_ENCODING", "LC_CTYPE"}
    assert "made-up" not in json.dumps(c["env"]) and c["env"]["HOME"] == os.environ["HOME"]
    assert c["files"] == [] and not os.path.exists(c["cwd"]) and str(REPO) not in c["cwd"]
    if os.name != "nt":
        # ten steps behind where this test runs, which is not always 0 (19 is the end of the scale)
        assert c["nice"] >= min(os.nice(0) + 10, 19) and c["pgid"] != os.getpgrp()


def test_the_table_holds_no_setting_and_no_program_with_tools():
    assert set(ap.PROGRAMS) == {"claude-code"}
    p = ap.PROGRAMS["claude-code"]
    assert p["args"][p["args"].index("--tools") + 1] == "" and "/" not in p["program"]


@pytest.mark.parametrize("mode", [{"tools": ["Bash"]}, {"tools": ["Read"]}, {"tools": None}, {"mcp": [{"name": "x"}]},
                                  {"no_init": True}, {"tool_use": True}, {"raw": "not json"}, {"raw": "[1]"},
                                  {"raw": '{"type": "user", "message": {}}'}])
def test_a_program_with_any_tool_is_ended_and_its_answer_is_not_used(agent, mode):
    agent.mode(**mode, hang="tools" in mode or "mcp" in mode)    # it is ended at its first line, not at the end
    began = time.time()
    assert "Auto ideas only takes text from it" in refused("unsafe")
    assert time.time() - began < 8


def test_what_goes_wrong_is_said_in_plain_words(agent):
    agent.mode(error="authentication_failed", text="Not logged in \u00b7 Please run /login")
    assert "signed out" in refused("signed_out")
    agent.mode(error="rate_limit", text="You've hit your limit \u00b7 resets 3pm")
    assert "no room left" in refused("limit")
    agent.mode(error="model_not_found", text="no such model")
    assert "Pick another" in refused("model")
    agent.mode(stderr="error: unknown option '--safe-mode'")
    assert "too old" in refused("old")
    agent.mode(stderr="boom secret-looking-text")
    assert "secret" not in refused("failed")


def test_no_program_is_found_and_a_folder_of_the_path_that_is_not_absolute_is_not_searched(agent, monkeypatch):
    monkeypatch.chdir(agent.folder)
    monkeypatch.setenv("PATH", ".")
    assert ap.find() is None
    refused("no_agent")


@pytest.mark.parametrize("bad", ["--mcp-config=x", "-c", "a b", "a;b", "x\n--tools", "a" * 90])
def test_a_model_is_a_plain_name_and_never_an_option(agent, bad):
    with pytest.raises(ap.NoAnswer):
        ap.ask("S", "P", bad)
    assert agent.calls() == []


@posix
def test_too_much_output_too_long_and_a_stop_end_the_whole_group(agent):
    agent.mode(flood=True, child=True)
    with pytest.raises(ap.NoAnswer) as e:
        ap.ask("S", "P", seconds=30)
    assert e.value.kind == "too_big"
    agent.mode(hang=True, child=True)
    with pytest.raises(ap.NoAnswer) as e:
        ap.ask("S", "P", seconds=1.5)
    assert e.value.kind == "timeout"
    stop = threading.Event()
    threading.Timer(1.5, stop.set).start()
    with pytest.raises(ap.NoAnswer) as e:
        ap.ask("S", "P", stop=stop, seconds=30)
    assert e.value.kind == "stopped"
    assert gone(int((agent.folder / "child.pid").read_text())) and all(gone(c["pid"]) for c in agent.calls())


@posix
@pytest.mark.parametrize("how", [signal.SIGKILL, signal.SIGTERM])
def test_the_program_and_what_it_started_end_with_the_dashboard(agent, how):
    """The parent is killed hard while the program hangs: nothing of it is left."""
    agent.mode(hang=True, child=True)
    prog = (f"import sys; sys.path.insert(0, {str(REPO)!r})\n"
            "from dashboard import agent_program as ap\nap.INSTALL_DIRS = ()\nap.ask('S', 'P')\n")
    p = subprocess.Popen([sys.executable, "-c", prog], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 15
    while not (agent.folder / "child.pid").exists() and time.time() < end:
        time.sleep(0.05)
    time.sleep(0.3)
    call, child = agent.calls()[0], int((agent.folder / "child.pid").read_text())
    os.kill(p.pid, how)
    p.wait(5)
    assert gone(call["pid"]) and gone(child) and gone(call["pgid"])


@posix
def test_a_killed_guard_does_not_leave_the_program_behind(agent):
    agent.mode(hang=True, child=True)
    out = {}

    def ask():
        try:
            ap.ask("S", "P", seconds=30)
        except ap.NoAnswer as e:
            out["kind"] = e.kind
    t = threading.Thread(target=ask)
    t.start()
    end = time.time() + 15
    while not (agent.folder / "child.pid").exists() and time.time() < end:
        time.sleep(0.05)
    call = agent.calls()[0]
    os.kill(call["pgid"], signal.SIGKILL)        # the guard leads the group
    t.join(15)
    assert out["kind"] == "failed" and gone(call["pid"]) and gone(int((agent.folder / "child.pid").read_text()))
