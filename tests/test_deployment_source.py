"""Every journalled deployment says who did it.

The bug: deployment entries (paper / live / stopped / discarded / removed) carried no ``source``,
so the page mapped a missing source to Claude and showed actions nobody at Claude ever took. Now
the CLI stamps ``state.agent_tags()`` (the acting agent, or "cli") and the dashboard stamps
``source: "dashboard"``. The source is passed in by the caller, never guessed from the environment
inside the dashboard process, which may itself have been started by an agent.
"""
import types

import pytest

from dashboard import cli, dashboard as dash, deployments, state, trader


def _deploys():
    return [e for e in state.read_journal() if e["event"] == "deployment"]


def _by_kind(kind):
    return next(e for e in _deploys() if e["event_kind"] == kind)


@pytest.fixture
def connected(strat_home):
    state.write_json(trader.CONNECTIONS,
                     {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    return "demo"


@pytest.fixture
def agent_env(monkeypatch):
    """An agent that names itself, as the CLI would stamp it through ``state.agent_tags()``."""
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "grokbot")
    for var in ("CLAUDECODE", "OPENTRADINGAGENTS_MODEL", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(var, raising=False)


# --------------------------------------------------------------- the CLI path

def test_cli_stamps_the_agent_on_every_kind(built, connected, agent_env):
    cli.cmd_promote(types.SimpleNamespace(name=built.name, symbol="BTCUSDT", to="paper",
                                          venue=None, account=None, approval="ask", anyway=False))
    assert _by_kind("paper")["source"] == "grokbot"

    deployments.go_live(built.name, "BTCUSDT", connected, tags=state.agent_tags())
    assert _by_kind("live")["source"] == "grokbot"

    cli.cmd_stop(types.SimpleNamespace(name=built.name, symbol="BTCUSDT", venue=None))
    assert _by_kind("stopped")["source"] == "grokbot"

    deployments.go_live(built.name, "BTCUSDT", connected, tags=state.agent_tags())
    deployments.remove_from_entry(built.name, "BTCUSDT", connected, tags=state.agent_tags())
    assert _by_kind("removed")["source"] == "grokbot"

    cli.cmd_discard(types.SimpleNamespace(name=built.name, symbol=None))
    assert _by_kind("discarded")["source"] == "grokbot"


# --------------------------------------------------------------- the dashboard path

def test_dashboard_stamps_dashboard_on_every_kind(built, connected):
    dash.activate(built.name, "BTCUSDT")
    assert _by_kind("paper")["source"] == "dashboard"

    dash.set_trade_settings(built.name, "BTCUSDT", connected, "ask", source="dashboard")
    assert _by_kind("live")["source"] == "dashboard"

    dash.set_trade_settings(built.name, "BTCUSDT", connected, "off", source="dashboard")
    assert _by_kind("stopped")["source"] == "dashboard"

    deployments.remove_from_entry(built.name, "BTCUSDT", connected, tags=deployments.DASHBOARD)
    assert _by_kind("removed")["source"] == "dashboard"

    dash.deactivate(built.name, "BTCUSDT")
    assert _by_kind("discarded")["source"] == "dashboard"


# --------------------------------------------------------------- a missing source

def test_no_tags_leaves_the_source_unset_not_claude(built):
    """When no caller says who did it, no source is stamped at all. A missing source reads as
    unknown in the page; it must never be invented, and it must never default to an agent."""
    deployments.send_to_paper(built.name, "BTCUSDT")
    entry = _by_kind("paper")
    assert "source" not in entry
    assert entry.get("source") != "claude"
