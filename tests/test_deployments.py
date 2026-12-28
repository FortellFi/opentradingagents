"""Deployments, and the rule the whole product rests on: paper does not stop when live starts."""
import pytest

from dashboard import deployments, state, trader


@pytest.fixture
def connected(strat_home):
    state.write_json(trader.CONNECTIONS,
                     {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    return "demo"


@pytest.fixture
def unbuilt(tmp_path, monkeypatch):
    """An idea with a description and no code, which is what the repo actually ships."""
    folder = tmp_path / "strategies" / "an-idea-only"
    folder.mkdir(parents=True)
    (folder / "strategy.md").write_text(
        "---\nname: an-idea-only\nmarkets: [BTCUSDT]\ntimeframe: 1h\nparams: {}\n---\n\nAn idea.\n")
    monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
    return "an-idea-only"


def test_an_idea_with_no_code_cannot_be_run(unbuilt):
    with pytest.raises(ValueError, match="no code yet"):
        deployments.send_to_paper(unbuilt, "BTCUSDT")
    assert deployments.load() == []


def test_sending_to_paper_is_what_starts_it_being_watched(built):
    """There is no separate switch: watching a strategy and running it on pretend money are
    the same act, so the watched set is a projection of the deployments."""
    from dashboard import dashboard as dash
    deployments.send_to_paper(built.name, "BTCUSDT")
    w = dash.watched()
    assert [(a["strategy"], a["symbol"]) for a in w] == [(built.name, "BTCUSDT")]
    assert w[0]["trade"] == {"connection": None, "mode": "off"}


def test_paper_needs_nothing_connected_and_nothing_at_risk(built):
    d = deployments.send_to_paper(built.name, "btcusdt")
    assert d["mode"] == "paper" and d["venue"] is None and d["symbol"] == "BTCUSDT"
    assert d["since"] > 0


def test_sending_to_paper_twice_is_the_same_deployment(built):
    first = deployments.send_to_paper(built.name, "BTCUSDT")
    assert deployments.send_to_paper(built.name, "BTCUSDT") == first
    assert len(deployments.load()) == 1


# ----------------------------------------------------------------- the gates on real money

def test_real_money_needs_a_forward_test_first(built, connected):
    with pytest.raises(ValueError, match="not been forward-tested"):
        deployments.go_live(built.name, "BTCUSDT", connected)


def test_real_money_needs_the_venue_connected(built):
    deployments.send_to_paper(built.name, "BTCUSDT")
    with pytest.raises(ValueError, match="not connected"):
        deployments.go_live(built.name, "BTCUSDT", "nowhere")


def test_real_money_needs_the_floor_chosen(built, connected):
    """The one gate that already guards the engine, repeated at this door: trading cannot
    start until the user has said how much they are willing to lose in total."""
    (state.home() / "config.yaml").write_text("limits:\n  max_total_loss_usd: null\n")
    deployments.send_to_paper(built.name, "BTCUSDT")
    with pytest.raises(ValueError, match="willing to lose"):
        deployments.go_live(built.name, "BTCUSDT", connected)


def test_approval_must_be_a_real_choice(built, connected):
    deployments.send_to_paper(built.name, "BTCUSDT")
    with pytest.raises(ValueError, match="approval must be"):
        deployments.go_live(built.name, "BTCUSDT", connected, approval="off")


# ----------------------------------------------------------------- rule 4

def test_going_live_leaves_paper_running(built, connected):
    """The load-bearing rule. Live is a second track, not a promotion out of the first:
    without paper continuing there is no way to tell an expensive venue from a dead edge."""
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected, account="Eval-01")
    modes = sorted(d["mode"] for d in deployments.for_strategy(built.name, "BTCUSDT"))
    assert modes == ["live", "paper"]


def test_a_live_strategy_still_appears_as_paper(built, connected):
    """Step 3 must keep listing it, tagged as also live. The mock drops it, which is the bug."""
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected)
    row = deployments.summary()[0]
    assert row["paper"] is not None
    assert [d["venue"] for d in row["live"]] == [connected]
    assert row["stage"] == "live"


def test_going_live_twice_on_one_venue_updates_it_rather_than_doubling(built, connected):
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected, approval="ask")
    deployments.go_live(built.name, "BTCUSDT", connected, approval="auto")
    live = [d for d in deployments.load() if d["mode"] == "live"]
    assert len(live) == 1 and live[0]["approval"] == "auto"


def test_going_live_switches_the_engine_on(built, connected):
    """The engine reads where and how to trade from the same rows, so there is nothing to
    keep in step -- promoting IS switching it on."""
    from dashboard import dashboard as dash
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected, approval="auto")
    entry = next(a for a in dash.watched() if a["strategy"] == built.name)
    assert entry["trade"] == {"connection": connected, "mode": "auto"}


# ----------------------------------------------------------------- stopping and discarding

def test_stopping_real_money_keeps_the_venue_so_a_held_position_can_still_exit(built, connected):
    """Off is not the absence of a live deployment. The engine can only send an exit for a
    position it already opened while the venue is still on record, so the row stays and its
    approval goes to off -- which is exactly what "off is a pause" has always meant."""
    from dashboard import dashboard as dash
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected)
    deployments.stop_live(built.name, "BTCUSDT")
    rows = {d["mode"]: d for d in deployments.for_strategy(built.name)}
    assert sorted(rows) == ["live", "paper"]
    assert rows["live"]["approval"] == "off"
    w = next(a for a in dash.watched())
    assert w["trade"]["mode"] == "off"
    assert w["trade"]["connection"] == connected          # still reachable for the exit
    assert deployments.summary()[0]["stage"] == "paper"    # but not live any more


def test_stopping_what_is_not_live_says_so(built):
    deployments.send_to_paper(built.name, "BTCUSDT")
    with pytest.raises(ValueError, match="not trading real money"):
        deployments.stop_live(built.name, "BTCUSDT")


def test_discard_is_the_only_way_out(built, connected):
    """Paper has no stop of its own by design, so discarding is what ends a strategy."""
    from dashboard import dashboard as dash
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected)
    gone = deployments.discard(built.name)
    assert len(gone) == 2
    assert deployments.load() == []
    assert dash.watched() == []


def test_discarding_what_is_not_running_says_so(built):
    with pytest.raises(ValueError, match="not running"):
        deployments.discard(built.name)


def test_every_change_is_journalled(built, connected):
    from dashboard import dashboard as dash
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", connected)
    deployments.stop_live(built.name, "BTCUSDT")
    kinds = [e["event_kind"] for e in state.read_journal() if e["event"] == "deployment"]
    assert kinds == ["paper", "live", "stopped"]


# ----------------------------------------------------------------- the four steps

def test_a_strategy_with_no_runs_is_still_being_described(built):
    rows = {r["strategy"]: r for r in deployments.stages()}
    assert rows[built.name]["stage"] == "describe"
    assert rows[built.name]["built"] is True
    assert rows[built.name]["runs"] == 0 and rows[built.name]["latest_run"] is None


def test_a_backtested_strategy_moves_to_the_backtest_step(built):
    state.record_run(built.name, metrics={"return_pct": 12.1}, verdict="fail",
                     missed=["sharpe_min"], says=["Steadiness 0.6 is below the 1.0 you asked for."])
    row = next(r for r in deployments.stages() if r["strategy"] == built.name)
    assert row["stage"] == "backtest"
    assert row["latest_run"]["verdict"] == "fail"
    assert row["latest_run"]["says"] == ["Steadiness 0.6 is below the 1.0 you asked for."]


def test_the_latest_run_says_what_it_was_tested_on(built):
    state.record_run(built.name, symbols=["SOLUSDT"], timeframe="4h", verdict="fail",
                     costs={"fee_bps": 3.5, "slippage_bps": 2.0}, metrics={})
    run = next(r for r in deployments.stages() if r["strategy"] == built.name)["latest_run"]
    assert run["symbols"] == ["SOLUSDT"] and run["timeframe"] == "4h"
    assert run["costs"] == {"fee_bps": 3.5, "slippage_bps": 2.0}


def test_the_step_follows_what_is_running_not_a_stored_field(built, connected):
    state.record_run(built.name, metrics={"return_pct": 12.1}, verdict="pass")
    assert _stage(built.name) == "backtest"
    deployments.send_to_paper(built.name, "BTCUSDT")
    assert _stage(built.name) == "paper"
    deployments.go_live(built.name, "BTCUSDT", connected)
    assert _stage(built.name) == "live"
    deployments.stop_live(built.name, "BTCUSDT")
    assert _stage(built.name) == "paper"      # the venue is off, so not live; paper goes on
    deployments.discard(built.name)
    assert _stage(built.name) == "backtest"   # the runs are still on record


def _stage(name):
    return next(r for r in deployments.stages() if r["strategy"] == name)["stage"]


# ----------------------------------------------------------------- promote --approval auto

def _promote(argv, capsys):
    import json
    from dashboard import cli
    try:
        cli.main(argv)
        code = 0
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr().out
    return code, (json.loads(out) if out.strip() else {})


@pytest.mark.parametrize("anyway", [[], ["--anyway"]])
def test_promote_auto_needs_confirm_auto_like_trade_does(built, capsys, monkeypatch, anyway):
    """--anyway skips the forward-test check. It never skips the yes in the chat for auto."""
    from dashboard import paper
    state.write_json(trader.CONNECTIONS, {"live": {"kind": "fake", "exchange": "binanceusdm", "testnet": False}})
    # no candles needed here; check_ready always returns the paper track it checked
    monkeypatch.setattr(paper, "check_ready", lambda *a, **k: {"track": {}})
    deployments.send_to_paper(built.name, "BTCUSDT")
    code, out = _promote(["promote", built.name, "--symbol", "BTCUSDT", "--to", "live", "--venue", "live",
                          "--approval", "auto", *anyway], capsys)
    assert code == 2
    assert "REAL MONEY" in out["error"] and "--confirm-auto" in out["error"]
    assert [d for d in deployments.load() if d["mode"] == "live"] == []

    code, out = _promote(["promote", built.name, "--symbol", "BTCUSDT", "--to", "live", "--venue", "live",
                          "--approval", "auto", "--confirm-auto", *anyway], capsys)
    assert code == 0 and out["promoted"]["approval"] == "auto"


def test_promote_ask_needs_no_confirm_auto(built, capsys, monkeypatch):
    from dashboard import paper
    state.write_json(trader.CONNECTIONS, {"live": {"kind": "fake", "exchange": "binanceusdm", "testnet": False}})
    monkeypatch.setattr(paper, "check_ready", lambda *a, **k: {"track": {}})
    deployments.send_to_paper(built.name, "BTCUSDT")
    code, out = _promote(["promote", built.name, "--symbol", "BTCUSDT", "--to", "live", "--venue", "live",
                          "--anyway"], capsys)
    assert code == 0 and out["promoted"]["approval"] == "ask"
