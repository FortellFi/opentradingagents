"""Every CLI writer attributes the journal entry through ``state.agent_tags()``.

The bug this guards against: the kill switch, trade-settings and limit writers used to stamp a
hardcoded ``source="claude"``. A person typing the command at their own keyboard was then
labelled as an agent. ``agent_tags()`` reads the environment instead, so an unmarked shell is
"cli" (shown as "Command line"), a confirmed Claude Code host is "claude-code", and the model rides along.
"""
import types

import pytest

from dashboard import cli, state, trader


def _limit_entry():
    return [e for e in trader.journal() if e["event"] == "limits_set"][0]


def _kill_entry():
    return [e for e in trader.journal() if e["event"] == "kill_switch"][0]


def test_a_person_typing_the_command_is_not_labelled_an_agent(monkeypatch):
    """No agent markers in the environment: the writer records "cli", never a named agent."""
    for var in ("OPENTRADINGAGENTS_AGENT", "CLAUDECODE", "OPENTRADINGAGENTS_MODEL", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(var, raising=False)

    cli.cmd_limits(types.SimpleNamespace(set=["max_risk_per_trade_usd=25"]))
    assert _limit_entry()["source"] == "cli"

    cli.cmd_kill(types.SimpleNamespace())
    assert _kill_entry()["source"] == "cli"


def test_claude_code_host_is_named_with_its_model(monkeypatch):
    """A confirmed Claude Code host: source is "claude-code" and the reported model is stamped."""
    monkeypatch.delenv("OPENTRADINGAGENTS_AGENT", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("OPENTRADINGAGENTS_MODEL", "opus-4.8")

    cli.cmd_limits(types.SimpleNamespace(set=["max_risk_per_trade_usd=25"]))
    ev = _limit_entry()
    assert ev["source"] == "claude-code" and ev["model"] == "opus-4.8"

    cli.cmd_kill(types.SimpleNamespace())
    assert _kill_entry()["source"] == "claude-code" and _kill_entry()["model"] == "opus-4.8"


def test_an_explicit_agent_name_wins(monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "codex")
    monkeypatch.delenv("OPENTRADINGAGENTS_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    cli.cmd_limits(types.SimpleNamespace(set=["max_open_positions=2"]))
    assert _limit_entry()["source"] == "codex"
