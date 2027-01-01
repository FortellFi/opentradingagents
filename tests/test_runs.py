"""Pass rules and run history: the two things Compare-two-tries cannot exist without."""
import pytest

from dashboard import backtest, state

RULES = dict(state.DEFAULT_CONFIG["rules"])
GOOD = {"sharpe": 1.62, "max_drawdown_pct": 6.8, "trades": 214, "profit_factor": 1.71}


def test_a_run_that_clears_everything_passes():
    assert backtest.verdict(GOOD, RULES) == {"verdict": "pass", "missed": [], "says": []}


@pytest.mark.parametrize("metric,value,rule", [
    ("sharpe", 0.62, "sharpe_min"),
    ("max_drawdown_pct", 18.3, "max_drawdown_pct"),
    ("trades", 38, "trades_min"),
    ("profit_factor", 1.05, "profit_factor_min"),
])
def test_each_rule_can_fail_on_its_own(metric, value, rule):
    v = backtest.verdict({**GOOD, metric: value}, RULES)
    assert v["verdict"] == "fail"
    assert v["missed"] == [rule]
    assert len(v["says"]) == 1


def test_a_failure_is_explained_in_the_users_own_numbers():
    """Step 2 shows the first missed rule as a sentence, and the chat has to say the same
    thing, so the sentence is the engine's job and not the page's."""
    v = backtest.verdict({**GOOD, "max_drawdown_pct": 18.3}, {**RULES, "max_drawdown_pct": 15.0})
    assert v["says"] == ["Worst drop 18.3% is deeper than your 15.0% limit."]


def test_no_steadiness_to_measure_is_a_failure():
    """sharpe is None when the curve never moved. Nothing was demonstrated, so it fails --
    and says why rather than reporting a missing number."""
    v = backtest.verdict({**GOOD, "sharpe": None}, RULES)
    assert v["missed"] == ["sharpe_min"]
    assert "no steadiness to measure" in v["says"][0]


def test_no_losing_trades_is_the_best_result_not_a_missing_one():
    """profit_factor is None when nothing lost. That is the top of the scale, not a gap, and
    trades_min is what stops three lucky trades reading as an edge."""
    assert backtest.verdict({**GOOD, "profit_factor": None}, RULES)["verdict"] == "pass"
    v = backtest.verdict({**GOOD, "profit_factor": None, "trades": 3}, RULES)
    assert v["missed"] == ["trades_min"]


def test_every_missed_rule_is_reported_not_just_the_first():
    v = backtest.verdict({"sharpe": 0.2, "max_drawdown_pct": 40.0, "trades": 5, "profit_factor": 0.8}, RULES)
    assert v["missed"] == ["sharpe_min", "max_drawdown_pct", "trades_min", "profit_factor_min"]


# ----------------------------------------------------------------- rules as settings

def test_rules_ship_as_defaults_until_someone_chooses():
    assert state.rules_are_default() is True
    state.set_rule("trades_min", 20)
    assert state.rules_are_default() is False
    assert state.load_config()["rules"]["trades_min"] == 20
    # the other rules keep their shipped values
    assert state.load_config()["rules"]["sharpe_min"] == 1.0


def test_setting_a_rule_leaves_the_limits_alone():
    """Both live in the same file; editing one section must not reset the other, or a user
    who tightens a pass rule silently loses the loss limit they chose."""
    state.set_limit("max_total_loss_usd", 250.0)
    state.set_rule("sharpe_min", 1.5)
    cfg = state.load_config()
    assert cfg["limits"]["max_total_loss_usd"] == 250.0
    assert cfg["rules"]["sharpe_min"] == 1.5


def test_moving_a_rule_changes_an_old_runs_verdict():
    """The point of editable rules: the same run passes or fails depending on them."""
    metrics = {**GOOD, "trades": 38}
    assert backtest.verdict(metrics, RULES)["verdict"] == "fail"
    assert backtest.verdict(metrics, {**RULES, "trades_min": 20})["verdict"] == "pass"


# ----------------------------------------------------------------- history

def test_runs_are_numbered_per_strategy_and_kept():
    state.record_run("a", metrics={"return_pct": 1.0}, verdict="fail")
    state.record_run("b", metrics={"return_pct": 2.0}, verdict="fail")
    state.record_run("a", metrics={"return_pct": 3.0}, verdict="pass")
    assert [r["n"] for r in state.read_runs("a")] == [1, 2]
    assert [r["n"] for r in state.read_runs("b")] == [1]
    assert len(state.read_runs()) == 3


def test_a_history_is_append_only():
    """Overwriting is why comparing two tries was impossible before: backtest.json is one
    file per strategy, rewritten every run. Try 1 has to survive try 3."""
    state.record_run("a", metrics={"return_pct": 12.1}, changed_from_previous=["First version"])
    state.record_run("a", metrics={"return_pct": 22.4}, changed_from_previous=["Volume filter added"])
    state.record_run("a", metrics={"return_pct": 31.2}, changed_from_previous=["Skip Fed days"])
    runs = state.read_runs("a")
    assert [r["metrics"]["return_pct"] for r in runs] == [12.1, 22.4, 31.2]
    assert runs[0]["changed_from_previous"] == ["First version"]


def test_no_runs_is_empty_not_an_error():
    assert state.read_runs() == []
    assert state.read_runs("never-run") == []


def test_the_page_can_read_a_strategys_history(api):
    state.record_run("orb", metrics={"return_pct": 12.1, **GOOD, "trades": 38}, verdict="fail")
    state.record_run("rsi", metrics={"return_pct": 9.4, **GOOD}, verdict="pass")
    status, out = api("/api/runs?strategy=orb")
    assert status == 200
    assert [r["strategy"] for r in out["runs"]] == ["orb"]
    assert out["rules"]["trades_min"] == 80
    assert out["rules_chosen_by_you"] is False
    assert len(api("/api/runs")[1]["runs"]) == 2


def test_editing_a_rule_from_the_page_redecides_every_strategy(api):
    state.record_run("orb", metrics={**GOOD, "trades": 38}, verdict="fail")
    status, out = api("/api/rules", {"rules": {"trades_min": 20}})
    assert status == 200
    assert out["chosen_by_you"] is True
    assert out["strategies"] == [
        {"strategy": "orb", "run": 1, "was": "fail", "verdict": "pass", "missed": [], "says": []}]
    assert state.load_config()["rules"]["trades_min"] == 20


def test_choosing_the_shipped_rules_is_still_a_choice():
    """Onboarding offers "use the defaults". Taking it is an answer: the Desk must not go on
    calling them "still the shipped numbers", and an agent must not ask again."""
    assert state.rules_are_default() is True
    state.answer("rules", dict(state.DEFAULT_CONFIG["rules"]))
    assert state.load_config()["rules"] == state.DEFAULT_CONFIG["rules"]
    assert state.rules_are_default() is False


def test_an_unknown_rule_is_refused(api):
    status, out = api("/api/rules", {"rules": {"make_me_rich": 1}})
    assert status == 400
    assert "make_me_rich" in out["error"]
    assert state.rules_are_default() is True


def test_the_list_of_runs_does_not_carry_every_trade_of_every_run(api):
    """A run keeps its trades so the detail page can list them, and the Desk polls this
    endpoint every minute. A hundred runs of three hundred trades each is megabytes a
    minute for a list that shows five numbers per row."""
    state.record_run("orb", metrics={**GOOD, "trades": 2}, verdict="pass",
                     trades=[{"side": "long", "pnl": 12.0}, {"side": "short", "pnl": -4.0}])
    listed = api("/api/runs?strategy=orb")[1]["runs"][0]
    assert "trades" not in listed
    assert listed["metrics"]["trades"] == 2        # the count is still there; the list is not

    one = api("/api/runs?strategy=orb&n=1")[1]["runs"]
    assert len(one) == 1 and [t["pnl"] for t in one[0]["trades"]] == [12.0, -4.0]


def test_the_whole_list_drops_the_trades_and_thins_the_curve(api):
    """The whole list (no strategy, no n) is polled on every Desk load, and the full equity curve is
    the bulk of it. It carries no trades and, for the card's sparkline, a small THINNED curve in place
    of the full one. A strategy's runs still carry the full curve; one run still carries its trades."""
    full_curve = [[i, 100.0 + (i % 7)] for i in range(500)]
    state.record_run("orb", metrics={**GOOD, "trades": 2}, verdict="pass",
                     trades=[{"side": "long", "pnl": 12.0}], equity_curve=full_curve)
    state.record_run("rsi", metrics={**GOOD}, verdict="pass",
                     trades=[{"side": "short", "pnl": -1.0}], equity_curve=[[1, 100.0], [2, 98.0]])
    whole = {r["strategy"]: r for r in api("/api/runs")[1]["runs"]}
    assert len(whole) == 2
    for r in whole.values():
        assert "trades" not in r
        assert "metrics" in r and "variants" in r
    orb = whole["orb"]
    assert 0 < len(orb["equity_curve"]) <= 48             # thinned, not the full 500 points
    assert orb["equity_curve"][0] == full_curve[0] and orb["equity_curve"][-1] == full_curve[-1]
    assert whole["rsi"]["equity_curve"] == [[1, 100.0], [2, 98.0]]   # a short curve is kept whole
    one_strat = api("/api/runs?strategy=orb")[1]["runs"][0]
    assert one_strat["equity_curve"] == full_curve       # a strategy's own runs keep the full curve
    assert "trades" not in one_strat
    assert [t["pnl"] for t in api("/api/runs?strategy=orb&n=1")[1]["runs"][0]["trades"]] == [12.0]


def test_the_thinned_curve_keeps_the_four_key_points_in_time_order():
    """The sparkline must look like the full line, so the first, last, lowest and highest point are
    always kept, in time order, and the count never exceeds 48."""
    curve = [[i, 100.0] for i in range(300)]
    curve[17] = [17, 3.0]      # the lowest, off a stride point
    curve[241] = [241, 900.0]  # the highest, off a stride point
    thin = state._thin_curve(curve)
    assert len(thin) <= 48
    assert thin[0] == curve[0] and thin[-1] == curve[-1]
    assert [17, 3.0] in thin and [241, 900.0] in thin
    ts = [p[0] for p in thin]
    assert ts == sorted(ts) and len(ts) == len(set(ts))   # time order, no duplicates
    bare = state._thin_curve([float(i) for i in range(100)])
    assert len(bare) <= 48 and bare[0] == 0.0 and bare[-1] == 99.0   # a bare-value curve keeps its form


def test_the_whole_list_reads_once_then_serves_from_the_cache(api, monkeypatch):
    """The light rows and the thinned curves are cached on the file key; a second call with an
    unchanged file reads nothing, and the Desk never asks for a strategy's runs to draw a card."""
    state.record_run("orb", metrics={**GOOD}, verdict="pass",
                     trades=[{"pnl": 1.0}], equity_curve=[[i, 100.0 + i] for i in range(120)])
    state._light.update({"key": None, "rows": []})
    state._light_curves.update({"key": None, "curves": {}})
    calls = {"n": 0}
    real = state.read_runs
    monkeypatch.setattr(state, "read_runs", lambda *a, **k: (calls.__setitem__("n", calls["n"] + 1), real(*a, **k))[1])
    first = api("/api/runs")[1]["runs"]
    assert first[0]["equity_curve"] and "trades" not in first[0]
    after_first = calls["n"]
    api("/api/runs")                        # unchanged file: served from both caches, no new read
    assert calls["n"] == after_first


def test_the_whole_list_does_not_mutate_the_light_cache(api):
    """The route adds ``variants`` and puts the thinned curve back on its rows. The light rows and the
    shared curves belong to the cache, so none of that may touch the cache."""
    state.record_run("orb", metrics={**GOOD}, verdict="pass",
                     trades=[{"pnl": 1.0}], equity_curve=[[i, 100.0 + i] for i in range(120)])
    before = state.runs_light()
    assert all("variants" not in r and "equity_curve" not in r for r in before)
    returned = api("/api/runs")[1]["runs"]
    assert all("variants" in r and "equity_curve" in r for r in returned)   # on the route's own copies
    after = state.runs_light()
    assert all("variants" not in r and "trades" not in r and "equity_curve" not in r for r in after)


def test_a_recorded_run_keeps_the_trades_it_took(built, monkeypatch, capsys):
    """The detail page is a trade list or it is a table of five numbers, and re-running the
    backtest on demand would read today's candles - a different test from the one the
    verdict was passed on."""
    from dashboard import cli, data
    candles = [{"ts": 1_700_000_000_000 + i * 3_600_000, "open": 100 + i % 7, "high": 104 + i % 7,
                "low": 96 + i % 7, "close": 100 + (i * 3) % 11, "volume": 1.0} for i in range(300)]
    monkeypatch.setattr(data, "load", lambda *a, **k: candles)
    cli.main(["backtest", built.name, "--symbol", "BTCUSDT"])
    capsys.readouterr()
    run = state.read_runs(built.name)[-1]
    assert run["from_ts"] == candles[0]["ts"] and run["to_ts"] == candles[-1]["ts"]
    assert isinstance(run["trades"], list)
    assert run["version"] == built.version
