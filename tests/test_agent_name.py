"""The saved agent name, and the order of precedence for who is driving the desk.

An agent often runs each command in a fresh shell, so an exported ``OPENTRADINGAGENTS_AGENT`` is
lost between commands. A saved name (``opentradingagents agent --set <name>``) survives. The order
is: the environment variable, then a confirmed host marker (CLAUDECODE=1), then the saved name,
then "cli". A name is only a label: it grants no right, so a reserved word such as "dashboard" is
refused, whichever way it arrives, because "dashboard" means the user's own hand.
"""
import types

import pytest

from dashboard import cli, state


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in ("OPENTRADINGAGENTS_AGENT", "CLAUDECODE", "OPENTRADINGAGENTS_MODEL", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(var, raising=False)


# ------------------------------------------------------------- validation

def test_a_plain_name_is_accepted(strat_home):
    assert state.valid_agent_name("grokbot") == "grokbot"
    assert state.valid_agent_name("gemini-cli") == "gemini-cli"
    assert state.valid_agent_name("  codex  ") == "codex"       # trimmed
    assert state.valid_agent_name("agent.2_x") == "agent.2_x"


def test_bad_names_are_refused(strat_home):
    for bad in ("", "has space", "a/b", "x" * 33, "@bot", "bot!"):
        assert state.valid_agent_name(bad) is None


def test_reserved_names_are_refused_any_case(strat_home):
    for word in ("dashboard", "Dashboard", "DASHBOARD", "cli", "CLI", "unknown", "you", "You"):
        assert state.valid_agent_name(word) is None


# ------------------------------------------------------------- save / show / clear

def test_set_show_clear_round_trip(strat_home):
    assert state.saved_agent_name() == ""
    assert state.set_saved_agent_name("grokbot") == "grokbot"
    assert state.saved_agent_name() == "grokbot"
    assert state.clear_saved_agent_name() is True
    assert state.saved_agent_name() == ""
    assert state.clear_saved_agent_name() is False             # nothing left to clear


def test_setting_a_reserved_name_raises(strat_home):
    with pytest.raises(ValueError, match="reserved"):
        state.set_saved_agent_name("dashboard")


def test_a_hand_edited_bad_file_is_ignored_not_trusted(strat_home):
    (state.home() / state.AGENT_NAME_FILE).write_text("dashboard\n")   # a stale / reserved value
    assert state.saved_agent_name() == ""
    assert state.agent_source() == "cli"


# ------------------------------------------------------------- precedence

def test_saved_name_is_used_when_no_env_marker(strat_home):
    state.set_saved_agent_name("grokbot")
    assert state.agent_source() == "grokbot"
    detail = state.agent_source_detail()
    assert detail["source"] == "grokbot" and "saved" in detail["from"]


def test_env_variable_beats_the_saved_name(strat_home, monkeypatch):
    state.set_saved_agent_name("grokbot")
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "codex")
    assert state.agent_source() == "codex"


def test_host_marker_beats_the_saved_name(strat_home, monkeypatch):
    state.set_saved_agent_name("grokbot")
    monkeypatch.setenv("CLAUDECODE", "1")
    assert state.agent_source() == "claude-code"


def test_a_reserved_env_name_cannot_pass_as_the_users_hand(strat_home, monkeypatch):
    """"dashboard" means the user's own hand. Set through the environment it must not read as that,
    so it is dropped and the real source is used instead."""
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "dashboard")
    assert state.agent_source() == "cli"                       # not "dashboard"
    state.set_saved_agent_name("grokbot")
    assert state.agent_source() == "grokbot"                   # falls through to the saved name


# ------------------------------------------------------------- the CLI command

def test_cli_agent_set_show_clear(strat_home, capsys):
    import json
    cli.cmd_agent(types.SimpleNamespace(set="grokbot", clear=False))
    assert json.loads(capsys.readouterr().out)["set"] == "grokbot"
    assert state.saved_agent_name() == "grokbot"

    cli.cmd_agent(types.SimpleNamespace(set=None, clear=False))     # show
    shown = json.loads(capsys.readouterr().out)
    assert shown["source"] == "grokbot" and shown["saved_name"] == "grokbot"

    cli.cmd_agent(types.SimpleNamespace(set=None, clear=True))
    assert json.loads(capsys.readouterr().out)["cleared"] is True
    assert state.saved_agent_name() == ""
