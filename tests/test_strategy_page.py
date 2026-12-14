"""The strategy page's read-only endpoint: local files only, never a venue.

Every strategy name on the Desk links to ``/api/strategy?name=``, so it must always answer:
a known strategy with or without a saved backtest, an unknown name with a clean 404, and a
path-traversal attempt refused the same way.
"""
import json

import pytest

from dashboard import deployments, state, strategy_page, trader


def _built(strategy_factory, name="coppock-ish", tags="[momentum, trend, idea]", data=None):
    front = f"tags: {tags}\n" + (f"data: {data}\n" if data else "")
    return strategy_factory(
        name=name, lookback=50, extra_front=front,
        body="return {'action': 'long', 'stop': candles[-1]['close'] * 0.97}"
             " if position == 'flat' else {'action': 'flat'}")


def test_info_reads_the_frontmatter_and_body(strategy_factory):
    _built(strategy_factory, name="coppock-ish", tags="[momentum, trend, idea]")
    out = strategy_page.info("coppock-ish")
    assert out["name"] == "coppock-ish"
    assert out["kind"] == "Momentum · Trend"          # from tags, the housekeeping "idea" dropped
    assert out["timeframe"] == "1h"
    assert out["markets"] == ["TESTUSDT"]
    assert "throwaway strategy" in out["article"]      # the prose below the frontmatter
    assert out["signal_path"] == "coppock-ish/signal.py"
    assert out["built"] is True
    assert out["params"] == {} and "risk_per_trade_pct" in out["risk"]


def test_a_pinned_data_source_is_reported(strategy_factory):
    _built(strategy_factory, name="pinned-one", data="phoenix")
    out = strategy_page.info("pinned-one")
    assert out["data"] == "phoenix" and out["data_pinned"] is True and out["source"] == "phoenix"


def test_no_backtest_is_a_clear_none_not_an_error(strategy_factory):
    _built(strategy_factory, name="fresh-one")
    out = strategy_page.info("fresh-one")
    assert out["run"] is None and out["runs_count"] == 0      # a field, never an error
    assert out["backtest_json"] is None
    assert out["deployments"] == [] and out["activity"] == []


def test_a_recorded_run_is_summarised_without_its_trades(strategy_factory):
    _built(strategy_factory, name="tested-one")
    state.record_run("tested-one", symbols=["TESTUSDT"], timeframe="1h",
                     metrics={"return_pct": 12.1, "sharpe": 1.2, "trades": 40},
                     verdict="pass", missed=[], says=[], trades=[{"pnl": 1.0}])
    out = strategy_page.info("tested-one")
    assert out["run"]["verdict"] == "pass" and out["run"]["n"] == 1
    assert out["run"]["metrics"]["return_pct"] == 12.1
    assert "trades" not in out["run"]                        # the run page fetches those itself
    assert out["runs_count"] == 1


def test_a_kept_backtest_json_shows_its_headline_numbers(strategy_factory):
    s = _built(strategy_factory, name="hasjson-one")
    (s.path / "backtest.json").write_text(json.dumps({
        "metrics": {"return_pct": 8.0, "sharpe": 1.1, "max_drawdown_pct": 5.0, "trades": 20},
        "symbols": ["TESTUSDT"], "timeframe": "1h", "data_source": "phoenix",
        "costs": {"fee_bps": 4, "slippage_bps": 2}}))
    out = strategy_page.info("hasjson-one")
    assert out["backtest_json"]["metrics"]["return_pct"] == 8.0
    assert out["backtest_json"]["data_source"] == "phoenix"
    assert out["backtest_json"]["fee_bps"] == 4


def test_a_broken_backtest_json_is_ignored_not_an_error(strategy_factory):
    s = _built(strategy_factory, name="badjson-one")
    (s.path / "backtest.json").write_text("{not json")
    assert strategy_page.info("badjson-one")["backtest_json"] is None


def test_deployments_and_activity_are_read_for_this_strategy(strategy_factory):
    _built(strategy_factory, name="running-one")
    deployments.send_to_paper("running-one", "TESTUSDT")
    trader._journal("opened", strategy="running-one", symbol="TESTUSDT", side="long")
    trader._journal("opened", strategy="someone-else", symbol="ETHUSDT", side="long")
    out = strategy_page.info("running-one")
    assert any(r["symbol"] == "TESTUSDT" and r["paper"] for r in out["deployments"])
    assert len(out["activity"]) == 1                         # only this strategy's events
    assert out["activity"][0]["event"] == "opened"


def test_the_endpoint_answers_over_http(api, strategy_factory):
    _built(strategy_factory, name="http-one")
    code, body = api("/api/strategy?name=http-one")
    assert code == 200 and body["name"] == "http-one"


def test_an_unknown_name_is_a_404(api, strategy_factory):
    _built(strategy_factory, name="known-one")      # sets OPENTRADINGAGENTS_PATH
    code, body = api("/api/strategy?name=no-such-strategy")
    assert code == 404 and "error" in body


def test_path_traversal_is_refused(api, strategy_factory):
    _built(strategy_factory, name="known-one")
    for bad in ("../../etc/passwd", "..%2f..%2fsecrets", "foo/bar"):
        code, _ = api("/api/strategy?name=" + bad)
        assert code == 404, bad


def test_an_unknown_name_raises_specerror(strategy_factory):
    from dashboard import spec
    _built(strategy_factory, name="known-one")
    with pytest.raises(spec.SpecError):
        strategy_page.info("../../etc/passwd")
