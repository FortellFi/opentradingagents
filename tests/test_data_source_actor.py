"""A data-source change records WHO made it, apart from which source changed.

The journal row keeps the data source id in ``source`` (so old readers still work) and records the
actor in a separate ``by`` field, the same attribution every other journalled action uses: the CLI
agent label, "dashboard" on the page, or "remote" over the remote link. A change made without an
actor (an old row, or the engine's own preview seeding) records no ``by`` at all, so the page can
credit it to no one rather than to the data source.
"""
from dashboard import sources, state


def _rows():
    return [e for e in state.read_journal() if e.get("event") == "data_source"]


def test_source_stays_the_data_id_and_by_is_separate():
    sources.change("us-treasury", on=True, by="claude-code")
    row = _rows()[-1]
    assert row["source"] == "us-treasury"      # unchanged: wording and old readers still work
    assert row["change"] == "on"
    assert row["by"] == "claude-code"           # the actor, kept apart from the data source id


def test_dashboard_actor_is_recorded():
    sources.change("us-treasury", on=True, by="dashboard")
    assert _rows()[-1]["by"] == "dashboard"


def test_remote_actor_is_recorded():
    sources.change("us-treasury", on=True, by="remote")
    assert _rows()[-1]["by"] == "remote"


def test_old_row_without_an_actor_has_no_by():
    # the engine's preview seeding and any pre-change row pass no actor: no false "by" is written
    sources.change("us-treasury", on=True)
    assert "by" not in _rows()[-1]


def test_cli_change_credits_the_running_agent(monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "grokbot")
    from dashboard import cli

    class A:
        on, off, contact, says, test = "us-treasury", None, None, None, None
    cli.cmd_sources(A())
    assert _rows()[-1]["by"] == "grokbot"       # the CLI stamps state.agent_source()
