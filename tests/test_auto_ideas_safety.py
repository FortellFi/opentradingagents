"""Auto ideas next to trading: it has no way to an order, a hanging agent or test holds up no exit and no
kill switch, and who may change what over the page, a program and the remote link."""
import ast
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from dashboard import auto_ideas as ai, cli, deployments, locked_code, state
from dashboard.adapters import fake
from test_auto_ideas import agent, engine, go, on, prices  # noqa: F401 - fixtures
from test_trader import RISK, no_keychain, sig, t  # noqa: F401 - fixtures

walled = pytest.mark.skipif(locked_code._wall() is None or (sys.platform != "darwin" and not locked_code.can_lock()),
                            reason="Auto ideas needs a system sandbox, and there is none here")
REPO = Path(ai.__file__).resolve().parents[1]
FILES = ("auto_ideas.py", "first_run.py", "example.py", "second_build.py", "build_compare.py", "auto_draft.py", "auto_gate.py", "agent_program.py",
         "locked_code.py", "locked_runner.py")
BANNED = {"trader", "adapters", "live_accounts", "chat_actions", "switchoff", "practice", "secrets", "risk", "accounts", "dashboard"}


# ------------------------------------------------------------------ no way to an order

@pytest.mark.parametrize("name", FILES)
def test_the_code_imports_no_adapter_and_no_trader_and_goes_no_further_than_paper(name):
    code = (REPO / "dashboard" / name).read_text()
    names = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.ImportFrom):
            names |= {a.name for a in node.names} | {(node.module or "").split(".")[-1]}
        elif isinstance(node, ast.Import):
            names |= {a.name.split(".")[-1] for a in node.names}
    assert not names & BANNED, names & BANNED
    calls = {n.func.attr for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"go_live", "set_trade_settings", "set_limit", "set_rule", "set_config_path", "place_order", "handle_signal",
                        "stop_live", "discard", "set_mode", "answer"}
    used = {n.attr for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
            and n.value.id == "deployments"}
    assert used <= {"load", "send_to_paper", "auto_code"}
    if name in ("agent_program.py", "locked_code.py"):      # the only two that start a program, and never through a shell
        assert "shell=" not in code and "os.system" not in code
    else:
        assert "subprocess" not in code


def test_loading_it_loads_no_trader(tmp_path):
    out = subprocess.run([sys.executable, "-c", "import sys\nfrom dashboard import auto_ideas\nprint(sorted(m for m in sys.modules if "
                          "m in ('dashboard.trader', 'dashboard.secrets') or m.startswith('dashboard.adapters')))"],
                         cwd=str(REPO), capture_output=True, text=True, timeout=60,
                         env={**os.environ, "PYTHONPATH": str(REPO), "OPENTRADINGAGENTS_HOME": str(tmp_path)})
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


def test_the_commands_it_runs_are_four_and_none_of_them_trades():
    code = (REPO / "dashboard" / "auto_ideas.py").read_text()
    words = set(re.findall(r'self\._cli\(run, stop, \["([a-z-]+)"', code))
    assert words == {"validate", "test-plan", "backtest"} and code.count("self._cli(") == 4


def test_no_text_has_a_long_dash():
    for name in FILES:
        assert "\u2014" not in (REPO / "dashboard" / name).read_text().replace("\\u2014", "")


# ------------------------------------------------------------------ nothing waits for it

@walled
@pytest.mark.parametrize("stuck", ["agent", "test"])
def test_a_hanging_agent_or_test_holds_up_no_exit_no_reconcile_and_no_kill(t, agent, engine, monkeypatch, stuck):  # noqa: F811
    """While a run hangs, a trade opens, is checked, is closed by its exit, and the kill switch closes another, each at once."""
    if stuck == "agent":
        agent.mode(hang=True)
    else:
        (state.home() / "data" / "testsrc.py").write_text("import time\ndef candles(*a):\n    time.sleep(600)\n")
    on()
    engine.tick()
    end = time.time() + 30
    want = "idea" if stuck == "agent" else "testing"
    while time.time() < end and not (agent.calls() and (ai.status()["now"] or {}).get("step") == want):
        time.sleep(0.05)
    time.sleep(0.7)
    assert engine.busy() and ai.status()["now"]["step"] == want
    auto = {"connection": "test", "mode": "auto"}
    monkeypatch.setattr(fake, "_live_price", lambda *a, **k: 60_000.0)      # no network in a test
    took = {}

    def timed(name, fn):
        a = time.monotonic()
        out = fn()
        took[name] = time.monotonic() - a
        return out
    assert timed("entry", lambda: t.handle_signal(sig(), auto, RISK))["event"] == "opened"
    timed("reconcile", t.reconcile)
    timed("exit", lambda: t.handle_signal(sig(action="flat"), auto, RISK))
    assert t.positions() == {}
    assert t.handle_signal(sig(symbol="ETHUSDT"), auto, RISK)["event"] in ("opened", "rejected")
    timed("kill", lambda: t.kill(True))
    assert t.kill_on() and t.positions() == {} and engine.busy()
    assert max(took.values()) < 1.5, took
    assert [o for o in fake.BOOK["orders"] if o[0] == "open"]


@walled
def test_the_wait_holds_no_lock(agent, engine):  # noqa: F811
    agent.mode(hang=True)
    on()
    engine.tick()
    while not agent.calls():
        time.sleep(0.05)
    done = threading.Event()

    def all_locks():
        with state.lock(), state.exclusive(deployments.FILE), state.exclusive(ai.FILE), engine._lock:
            state.journal("api_action", source="test")
            done.set()
    threading.Thread(target=all_locks, daemon=True).start()
    assert done.wait(3)


# ------------------------------------------------------------------ who may change what

@walled
def test_the_routes(agent, api):  # noqa: F811
    status, body = api("/api/auto-ideas")
    assert status == 200 and body["state"] == "off" and set(body) == {
        "settings", "state", "agent", "now", "next_at", "next_asset", "tally", "today", "today_left", "recent", "last", "problem", "says",
        "goal", "accounts", "parts", "trial", "nothing_fits", "counts", "picked", "second_build", "first_run", "first_offer", "example"}
    assert api("/api/auto-ideas/list?limit=5") == (200, {"ideas": [], "more": False})
    assert api("/api/auto-ideas/list?before=x")[0] == 400
    how = api("/api/auto-ideas/how")[1]
    assert len(how["steps"]) == 6 and all(set(s) == {"title", "says"} for s in how["steps"]) and len(how["notes"]) == 4
    assert api("/api/auto-ideas/run", {})[0] == 409                       # off
    assert api("/api/auto-ideas/settings", {"markets": ["crypto"], "to_paper": False})[0] == 200
    assert api("/api/auto-ideas/settings", {"every_hours": 3})[0] == 400
    agent.mode(hang=True)
    status, body = api("/api/auto-ideas/on", {"on": True})
    assert status == 200 and body["state"] == "running" and body["now"]["step"] == "idea" and body["now"]["number"] == 1
    assert body["now"]["asset"] == "crypto" and body["now"]["eta_s"] > 60
    status, body = api("/api/auto-ideas/run", {})
    assert status == 409 and "already running" in body["error"]
    assert api("/api/auto-ideas/on", {"on": False}, page=False)[1]["state"] == "off"                # a program may turn it off
    end = time.time() + 10
    while ai._read()["state"].get("run") and time.time() < end:
        time.sleep(0.05)
    assert ai.ideas()[0]["result"] == "unfinished"


def test_a_program_never_loosens_it_through_the_page_routes(api):
    assert api("/api/auto-ideas/settings", {"to_paper": False, "bar": {"trades_min": 200}}, page=False)[0] == 200
    for body in ({"to_paper": True}, {"bar": {"trades_min": 100}}):
        status, res = api("/api/auto-ideas/settings", body, page=False)
        assert status == 403 and "dashboard page" in res["error"]
        assert api("/api/auto-ideas/settings", body)[0] == 200
        ai.set_settings({"to_paper": False, "bar": {"trades_min": 200}}, "x")


@walled
def test_the_command_line(agent, engine, capsys):  # noqa: F811
    import json

    def run(*a):
        cli.main(["auto-ideas", *a])
        return json.loads(capsys.readouterr().out)
    assert run()["state"] == "off"
    got = run("settings", "--every", "8", "--markets", "crypto", "--max-per-day", "4", "--model", "m-1", "--to-paper", "off",
              "--trades-min", "100", "--before", "120:6")
    assert got["settings"]["every_hours"] == 8 and got["settings"]["to_paper"] is False and got["tally"]["tried"] == 120
    for bad in (["settings", "--to-paper", "on"], ["settings", "--trades-min", "90"]):
        with pytest.raises(SystemExit):
            cli.main(["auto-ideas", *bad])
        assert "dashboard page" in capsys.readouterr().out
    assert "not running" in run("on")["dashboard"]
    with pytest.raises(SystemExit, match="dashboard is not running"):
        cli.main(["auto-ideas", "run"])
    go(engine)
    assert run("list")["ideas"][0]["number"] == 121 and run("pause")["state"] == "paused" and run("resume")["state"] == "waiting"
    assert "Asked" in run("run")["says"] and ai._read()["state"]["asked"]
    assert run("off")["state"] == "off"


def test_an_open_page_hears_of_a_change_from_the_command_line(agent, engine):  # noqa: F811
    engine.tick()
    assert engine.seen == []
    ai.set_settings({"every_hours": 8}, "claude-code")
    engine.tick()
    assert [ev for ev, _ in engine.seen] == ["auto_ideas"] and engine.seen[0][1]["settings"]["every_hours"] == 8


def test_without_a_sandbox_it_cannot_be_turned_on(monkeypatch, api):
    monkeypatch.setattr(locked_code, "_wall", lambda: None)
    monkeypatch.setattr(locked_code, "_proven", None)
    monkeypatch.setattr(locked_code, "_tried_at", -1e9)
    status, body = api("/api/auto-ideas/on", {"on": True})
    assert status == 400 and "bubblewrap" in body["error"] and ai.status()["state"] == "off"
