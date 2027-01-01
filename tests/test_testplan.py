"""The test plan: locked before the first run, checked at every run, every try counted.

The real command line on a throwaway strategy over made-up prices, so what is checked is what a run
records and prints. The second half is cheating: each test says whether the attempt is stopped, only
visible, or not caught."""
import json
import shutil

import pytest

from dashboard import cli, dashboard, data, spec, state, testplan, variants
from conftest import make_candles

SIGNAL = ("def generate(candles, params, position):\n"
          "    lk = int(params['lk'])\n"
          "    if len(candles) <= lk:\n"
          "        return {'action': 'hold'}\n"
          "    c = candles[-1]['close']; p = candles[-1 - lk]['close']\n"
          "    if c > p and position != 'long':\n"
          "        return {'action': 'long', 'stop': c * 0.97, 'target': c * 1.05}\n"
          "    if c < p and position == 'long':\n"
          "        return {'action': 'flat'}\n"
          "    return {'action': 'hold'}\n")


def write(tmp_path, name="sample-trend", lk=10, signal=SIGNAL):
    folder = tmp_path / "strategies" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "strategy.md").write_text(
        f"---\nname: {name}\nmarkets: [DEMO]\ntimeframe: 1h\nlookback: 40\nparams: {{lk: {lk}}}\n---\n\n"
        f"A made-up trend strategy for the tests.\n")
    (folder / "signal.py").write_text(signal)
    return folder


@pytest.fixture
def lab(tmp_path, monkeypatch, capsys):
    """``bt(...)`` and ``plan(...)`` run the real commands and give back what they print."""
    monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "sample-agent")
    write(tmp_path)
    prices = tmp_path / "d.csv"
    data.write_csv(prices, make_candles(400))
    # a pass bar everything clears, so what decides a verdict here is the plan
    cfg = state.load_config()
    easy = {**cfg["rules"], "sharpe_min": -99, "max_drawdown_pct": 100, "trades_min": 1, "profit_factor_min": 0}
    real = state.load_config
    monkeypatch.setattr(state, "load_config", lambda *a, **k: {**real(*a, **k), "rules": dict(easy)})

    class Lab:
        path, rules = tmp_path, easy

        def run(self, *argv, fails=False):
            capsys.readouterr()
            if fails:
                with pytest.raises(SystemExit):
                    cli.main(list(argv))
                return json.loads(capsys.readouterr().out)
            cli.main(list(argv))
            return json.loads(capsys.readouterr().out)

        def bt(self, *more, name="sample-trend"):
            return self.run("backtest", name, "--data", f"csv:{prices}", "--fee-bps", "4", "--slippage-bps", "1", *more)

        def plan(self, *more, name="sample-trend", **k):
            return self.run("test-plan", "lock", name, "--data", f"csv:{prices}", "--fee-bps", "4", "--slippage-bps", "1",
                            "--why", "trends run on because people follow late", "--wrong-if", "it loses money", *more, **k)
    return Lab()


def required():
    testplan.set_mode("required", "dashboard", page=True)


def file():
    return state.home() / testplan.FILE


# ------------------------------------------------------------------ a plan, and a run against it

def test_a_plan_is_locked_and_the_run_is_as_planned(lab):
    p = lab.plan("--try", "lk=10,12,14")["plan"]
    assert p["planned"] == 3 and p["seen"] == 0 and len(p["hash"]) == 64
    assert p["idea"].startswith("A made-up trend strategy")          # read from strategy.md
    res = lab.bt("--param", "lk=12")
    assert res["test_plan"]["state"] == "planned" and "Test plan: as planned." in res["says"]
    # the three tries were registered at the lock, so the first run already counts three
    assert res["trials"] == 3 and "2 planned and not run yet" in res["deflated"]["trials_source"]
    lab.bt("--param", "lk=10")
    assert lab.bt("--param", "lk=14")["trials"] == 3


@pytest.mark.parametrize("more, what", [
    (("--param", "lk=13"), "lk is 13, the plan says 10"),
    (("--symbol", "OTHER"), "the market is OTHER, the plan says DEMO"),
    (("--bars", "200"), "bars of history: 200, the plan says 3000"),
    (("--fee-bps", "0"), "fee bps 0.0, the plan says 4.0"),
    (("--holdout", "20"), "percent held back: 20.0, the plan says 0"),
    (("--oos-gap", "5"), "gap before the untuned part: 5, the plan says 0"),
    (("--trail", "1:0.5"), "the exit rules are not the ones in the plan"),
    (("--funding-bps", "1"), "flat funding bps 1.0, the plan says the venue's own"),
    (("--time-limit", "5"), "the exit rules are not the ones in the plan")])
def test_a_run_that_differs_says_what_differed(lab, more, what):
    lab.plan()
    res = lab.bt(*more)
    assert res["test_plan"]["state"] == "outside" and what in res["test_plan"]["differs"]   # nothing seen before it
    assert lab.bt(*more)["test_plan"]["state"] == "changed"                                 # now something was
    # no setting is named in the words saved with the run: a shared report reads those
    assert not any(what in x for x in state.read_runs()[-1]["says"])


def test_a_moved_pass_bar_is_off_the_plan(lab, monkeypatch):
    lab.plan()
    cfg = state.load_config()
    monkeypatch.setattr(state, "load_config", lambda *a, **k: {**cfg, "rules": {**cfg["rules"], "trades_min": 2}})
    assert "the pass rules moved (trades_min)" in lab.bt()["test_plan"]["differs"]


def test_a_plan_needs_the_idea_the_reason_and_what_proves_it_wrong(lab):
    out = lab.run("test-plan", "lock", "sample-trend", fails=True)
    assert "--why" in out["error"]
    out = lab.run("test-plan", "lock", "sample-trend", "--why", "a real reason", fails=True)
    assert "--wrong-if" in out["error"]
    assert not file().exists()


def test_a_grid_too_big_or_of_an_unknown_setting_is_refused(lab):
    assert "not in the strategy's params" in lab.plan("--try", "nope=1,2", fails=True)["error"]
    assert "at most 500" in lab.plan("--try", "lk=" + ",".join(map(str, range(2, 600))), fails=True)["error"]


def test_a_change_is_a_new_linked_plan_and_both_count(lab):
    a = lab.plan("--try", "lk=10,12")["plan"]
    assert "never edited" in lab.plan("--try", "lk=20,22", fails=True)["error"]
    assert "Nothing to change" in lab.plan("--try", "lk=10,12", "--change", "no change at all", fails=True)["error"]
    b = lab.plan("--try", "lk=20,22", "--change", "slower settings fit the idea better")["plan"]
    assert b["after"] == a["id"] and b["seen"] == 0       # changed before any result: not a peek
    res = lab.bt("--param", "lk=20")
    assert res["test_plan"]["state"] == "planned" and res["trials"] == 4


def test_pooled_runs_are_planned_as_one_list(lab, tmp_path):
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"{sym}.csv", make_candles(400))
    src = ("--symbols", "BBB,AAA", "--data", f"csv:{tmp_path}/{{symbol}}.csv")
    assert lab.plan(*src)["plan"]["planned"] == 1
    assert lab.bt(*src)["test_plan"]["state"] == "planned"
    assert lab.run("backtest", "sample-trend", "--plan")["test_plan"]["state"] == "planned"


def test_off_by_default_a_run_without_a_plan_is_as_before(lab):
    res = lab.bt()
    assert res["verdict"] == "pass" and "test_plan" not in res and not any("plan" in x.lower() for x in res["says"])
    assert "test_plan" not in state.read_runs()[-1]


def test_backtest_plan_takes_everything_from_the_plan(lab):
    lab.plan("--bars", "300", "--holdout", "20", "--trail", "1:0.5")
    res = lab.run("backtest", "sample-trend", "--plan")
    assert res["test_plan"]["state"] == "planned" and res["holdout"] and res["costs"]["fee_bps"] == 4


@pytest.mark.parametrize("typed", [("--fee-bps", "10"), ("--bars", "200"), ("--bars", "3000"), ("--bar", "3000"),
                                   ("--holdout=20",), ("--time-limit", "5"), ("--symbol", "OTHER"), ("--symbols", "A,B")])
def test_backtest_plan_refuses_a_typed_setting_that_differs(lab, typed):
    """Never dropped in silence, also when it is typed short or is the default of the command."""
    lab.plan("--bars", "300")
    out = lab.run("backtest", "sample-trend", "--plan", *typed, fails=True)
    assert typed[0].split("=")[0] in out["error"] and "nothing was run" in out["error"]
    assert state.read_runs() == [] and testplan.tally([])["trials"] == 1        # only the planned try
    assert lab.run("backtest", "sample-trend", "--plan", "--fee-bps", "4", "--bars", "300")["test_plan"]["ok"]


def test_backtest_plan_refuses_what_is_not_planned_before_a_result(lab, tmp_path):
    lab.plan("--try", "lk=12,14")
    for more in (("--param", "lk=13"), ()):                    # its own lk, 10, is not in the plan either
        assert "the plan says 12 or 14" in lab.run("backtest", "sample-trend", "--plan", *more, fails=True)["error"]
    assert lab.run("backtest", "sample-trend", "--plan", "--param", "lk=14")["test_plan"]["state"] == "planned"
    write(tmp_path, signal=SIGNAL.replace("0.97", "0.95"))
    assert "changed after the lock" in lab.run("backtest", "sample-trend", "--plan", "--param", "lk=14", fails=True)["error"]


def test_backtest_plan_without_a_plan_says_how_to_lock_one(lab):
    assert "test-plan lock sample-trend" in lab.run("backtest", "sample-trend", "--plan", fails=True)["error"]


def test_a_plan_for_several_markets_asks_which(lab, tmp_path):
    for sym in ("AAA", "BBB"):
        data.write_csv(tmp_path / f"{sym}.csv", make_candles(400))
    src = ("--data", f"csv:{tmp_path}/{{symbol}}.csv")
    p = lab.run("test-plan", "lock", "sample-trend", "--symbol", "AAA", "--symbol", "BBB", *src, "--why", "a real reason",
                "--wrong-if", "it loses money")
    assert p["plan"]["planned"] == 2 and "--symbol AAA" in p["next"]
    assert "pick one with --symbol" in lab.run("backtest", "sample-trend", "--plan", fails=True)["error"]


# ------------------------------------------------------------------ the setting

def test_advice_warns_and_changes_no_verdict(lab):
    testplan.set_mode("advice", "sample-agent")
    res = lab.bt()
    assert res["verdict"] == "pass" and any("No plan was locked" in w for w in res["warnings"])


def test_required_passes_only_as_planned(lab):
    required()
    res = lab.bt()
    assert res["verdict"] == "fail" and res["missed"] == ["test_plan"] and res["says"][0] == testplan.RULE_SAYS
    # the pass rules read again later, on the Desk or after one moved, keep it missed
    (row,) = dashboard.reevaluate(lab.rules)
    assert row["verdict"] == "fail" and row["missed"] == ["test_plan"]


def test_a_missing_plan_is_named_beside_the_other_misses(lab):
    required()
    res = {"verdict": "fail", "missed": ["trades_min"], "says": ["too few trades"]}
    testplan.judge(res, {"state": "none", "ok": False, "says": "No plan."})
    assert res["missed"] == ["trades_min", "test_plan"] and res["says"][:2] == ["too few trades", testplan.RULE_SAYS]


def test_a_run_already_saved_is_never_judged_again(lab):
    lab.bt()
    before = (state.home() / state.RUNS).read_text()
    required()
    assert dashboard.reevaluate(lab.rules)[0]["verdict"] == "pass"
    assert (state.home() / state.RUNS).read_text() == before


def test_an_added_test_passes_only_after_the_users_yes(lab):
    required()
    lab.plan()
    lab.bt()
    out = lab.plan("--try", "lk=20", "--change", "the slow one may work")
    pid = out["plan"]["id"]
    assert out["plan"]["seen"] == 1 and "until the user says yes" in out["says"]
    first = lab.bt("--param", "lk=20")
    assert first["test_plan"]["state"] == "changed" and first["verdict"] == "fail"
    testplan.answer(pid, "yes")
    assert state.read_runs()[-1]["verdict"] == "fail"                 # the run already made stays as it was
    res = lab.bt("--param", "lk=20")
    assert res["verdict"] == "pass" and res["test_plan"]["state"] == "changed"
    testplan.answer(pid, "no")
    assert lab.bt("--param", "lk=20")["verdict"] == "fail"


def test_a_plan_locked_before_any_result_needs_no_answer(lab):
    pid = lab.plan()["plan"]["id"]
    with pytest.raises(ValueError, match="needs no yes"):
        testplan.answer(pid, "yes")


def test_the_users_steps_are_only_on_the_page(lab, api):
    """No command gives a yes or makes the setting looser, and the endpoints want a browser."""
    from dashboard import dashboard as dash
    choices = cli.build_parser().parse_args(["test-plan", "show", "x"])
    assert not hasattr(choices, "answer")
    lab.bt()
    pid = lab.plan()["plan"]["id"]
    for path, body in (("/api/test-plan/setting", {"mode": "off"}), ("/api/test-plan/answer", {"plan": pid, "answer": "yes"})):
        code, out = api(path, body, page=False)                                   # the page token alone, as a script has it
        assert code == 403 and "user's own step" in out["error"]
    assert testplan.read()[-1]["answer"] is None
    assert api("/api/test-plan") == (200, testplan.setting())


def test_required_a_plan_first_passes(lab):
    required()
    lab.plan()
    assert lab.bt()["verdict"] == "pass"


def test_only_the_page_may_loosen_the_setting(lab):
    lab.run("test-plan", "setting", "--mode", "required")
    assert "makes it looser" in lab.run("test-plan", "setting", "--mode", "off", fails=True)["error"]
    assert testplan.set_mode("off", "dashboard", page=True)["mode"] == "off"


def test_an_unreadable_setting_counts_as_required(lab):
    (state.home() / testplan.SETTING_FILE).write_text("{")
    assert testplan.setting()["mode"] == "required" and testplan.setting()["problem"]


# ------------------------------------------------------------------ every way to measure leaves a try

def test_a_run_without_saving_is_still_a_try(lab):
    lab.bt("--param", "lk=11", "--no-record")
    assert state.read_runs() == []
    res = lab.bt()
    assert res["trials"] == 2 and "1 run without saving" in res["deflated"]["trials_source"]


@pytest.mark.parametrize("n", [1, 6])
def test_without_a_plan_or_an_unsaved_run_the_count_is_as_before(lab, n):
    for i in range(n):
        state.record_run(f"old-{i % 2}", symbols=["DEMO"], timeframe="1h", params={"x": i}, version="1", verdict="fail")
    state.journal("backtest", strategy="old-0", symbol="DEMO", timeframe="1h", run=99)   # no version in it: not counted
    runs = state.read_runs()
    ident = variants.version_resolver(runs)
    assert testplan.tally(runs)["trials"] == len({variants.variant_key(r, ident) for r in runs}) == n


# ------------------------------------------------------------------ cheating

def _edit(**change):
    rows = [json.loads(x) for x in file().read_text().splitlines()]
    rows[0].update(change)
    return rows


def test_cheat_edit_the_plan_file(lab):
    """Stopped: the plan no longer matches its hash, so no run is as planned under it."""
    lab.plan()
    lab.bt()
    rows = _edit(tries={"lk": [10, 20]})
    file().write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = lab.bt("--param", "lk=20")
    assert res["test_plan"]["state"] == "changed" and "changed after it was locked" in res["test_plan"]["says"]


def test_cheat_edit_the_plan_file_and_its_hash(lab):
    """Stopped: the journal kept the hash. (Editing the journal to match as well is not caught here.)"""
    lab.plan()
    rows = _edit(tries={"lk": [10, 20]}, planned=1)
    rows[0]["hash"] = testplan.digest(rows[0])
    file().write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert testplan.read()[0]["problem"] == "the plan was changed after it was locked"
    assert lab.bt("--param", "lk=20")["test_plan"]["ok"] is False


def test_cheat_a_plan_file_that_breaks_the_reader_does_not_break_a_run(lab):
    lab.plan()
    file().write_text(json.dumps({**_edit()[0], "keys": 5, "planned": "x", "fingerprint": None}) + "\n{torn")
    assert lab.bt()["test_plan"]["ok"] is False


def test_cheat_delete_the_plan(lab):
    """Stopped: the journal still names it, its tries still count, and it cannot be written again as the first."""
    lab.plan("--try", "lk=10,12,14")
    lab.bt()
    file().unlink()
    res = lab.bt()
    assert "taken out of the file" in res["test_plan"]["says"] and res["trials"] == 4
    assert lab.plan("--change", "a fresh start")["plan"]["seen"] >= 1


def test_cheat_write_a_backdated_plan_by_hand(lab):
    """Stopped: a plan the journal never saw being locked is not believed."""
    lab.plan()
    row = _edit(at=1, seen=0)[0]
    row["id"] = "deadbeef"
    row["hash"] = testplan.digest(row)
    file().write_text(json.dumps(row) + "\n")
    assert "no record of this plan" in next(p for p in testplan.read() if p["id"] == "deadbeef")["problem"]


def test_cheat_forge_an_answer_in_the_file(lab):
    """Stopped: only the journal holds an answer, and it belongs to one plan and its hash."""
    lab.bt()
    p = lab.plan()["plan"]
    testplan.answer(p["id"], "no")
    with open(file(), "a") as f:
        f.write(json.dumps({"plan": p["id"], "hash": p["hash"], "choice": "yes"}) + "\n")
    assert testplan.read()[-1]["answer"] == "no"
    tr = testplan.trace()
    tr["answers"] = [{**a, "hash": "of-another-plan"} for a in tr["answers"]]
    assert testplan.read(tr)[-1]["answer"] is None


def test_a_plan_after_a_line_that_was_cut_off_is_not_lost(lab):
    file().write_text('{"id": "cut')
    lab.plan()
    assert [p["problem"] for p in testplan.read()] == [None]


def test_cheat_edit_the_strategy_after_locking(lab, tmp_path):
    """Stopped: the fingerprint moved."""
    lab.plan()
    write(tmp_path, signal=SIGNAL.replace("0.97", "0.95"))
    assert "the strategy's code or settings changed after the lock" in lab.bt()["test_plan"]["differs"]


def test_cheat_lock_after_a_run(lab):
    """Stopped: the plan says how many results were on record, saved or not."""
    lab.bt("--no-record")
    required()
    assert lab.plan()["plan"]["seen"] == 1
    res = lab.bt()
    assert res["test_plan"]["state"] == "changed" and res["verdict"] == "fail"


def test_cheat_delete_a_run(lab):
    """Visible and still counted: the journal names the run that is gone."""
    lab.bt("--param", "lk=11")
    lab.bt()
    p = state.home() / state.RUNS
    p.write_text(p.read_text().splitlines()[1] + "\n")
    res = lab.bt()
    assert res["trials"] == 2 and "1 whose saved run is gone" in res["deflated"]["trials_source"]
    c = testplan.show(spec.get("sample-trend"))["count"]
    assert c["gone_runs"] == 1 and c["trials"] == 2


def test_cheat_delete_every_run_then_lock(lab):
    """Stopped: a clean history is not a clean start."""
    lab.bt()
    (state.home() / state.RUNS).unlink()
    assert lab.plan()["plan"]["seen"] == 1


def test_cheat_rename_the_strategy(lab, tmp_path):
    """Stopped for a plain rename, and for a rename with a new number: the code is the same."""
    lab.bt()
    shutil.move(str(tmp_path / "strategies" / "sample-trend"), str(tmp_path / "strategies" / "fresh-idea"))
    write(tmp_path, "fresh-idea", lk=17)
    p = lab.plan(name="fresh-idea")["plan"]
    assert p["seen"] == 1
    res = lab.bt(name="fresh-idea")
    assert res["test_plan"]["state"] == "changed" and res["trials"] == 2
    c = testplan.show(spec.get("fresh-idea"))["count"]
    assert c["names"] == ["fresh-idea", "sample-trend"]


def test_cheat_rename_and_rewrite_the_code(lab, tmp_path):
    """Not caught as the same idea, so its plan reads as a first one. The luck check still counts every
    try on this computer, so the count itself does not start again."""
    lab.bt()
    write(tmp_path, "new-face", signal="# a new face\n" + SIGNAL)
    assert lab.plan(name="new-face")["plan"]["seen"] == 0
    assert lab.bt(name="new-face")["trials"] == 2


# ------------------------------------------------------------------ the pages

def test_the_strategy_page_block(lab):
    from dashboard import strategy_page
    lab.plan("--try", "lk=10,12")
    lab.bt("--param", "lk=13")
    b = strategy_page.info("sample-trend")["test_plan"]
    assert b["last_run"]["state"] == "outside" and b["plans"][0]["planned"] == 2
    assert b["count"]["trials"] == 3 and b["count"]["everything"] == 3
    assert "outside it is not seen" in b["honest"]
    json.dumps(b)
