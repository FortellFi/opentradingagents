"""The case against an idea: read from strategy.md, and read back beside the backtest."""
import json

import pytest

from dashboard import case_against, cli, spec, state, strategy_page

SECTION = """
## The case against

- Everyone sees this level,
  so the move may be over.
* Costs eat small gains.

**Wrong if:** it makes less than 5% a year
after costs.

**Answer:** Can't tell yet.

## Something else

- not a point
"""


def test_reads_points_wrong_if_and_answer():
    got = case_against.read("# X\n\nIdea.\n" + SECTION)
    assert got == {"points": ["Everyone sees this level, so the move may be over.", "Costs eat small gains."],
                   "wrong_if": "it makes less than 5% a year after costs.", "answer": "cannot tell yet"}


@pytest.mark.parametrize("text", [
    "", "# X\n\nIdea.", "## The case against\n\n", "## The case against\n\n- ...\n\n**Wrong if:** ...\n",
])
def test_nothing_written_is_none(text):
    assert case_against.read(text) is None


@pytest.mark.parametrize("line, want", [("**Answer:** build", "build"), ("Answer: Skip.", "skip"),
                                        ("**Answer**: maybe", None)])
def test_only_the_three_answers_count(line, want):
    assert case_against.read(f"### Case against\n1. a reason\n\n{line}")["answer"] == want


def test_timing_compares_with_the_first_run():
    case = {"wrong_if": "it loses  Money"}
    assert case_against.timing(case, []) == "before"
    assert case_against.timing(case, [{"wrong_if": "It loses money"}, {}]) == "before"
    assert case_against.timing(case, [{}, {"wrong_if": "it loses money"}]) == "after"
    assert case_against.timing(case, [{"wrong_if": "it loses 10%"}]) == "changed"
    assert case_against.timing(None, []) is None and case_against.timing({"wrong_if": None}, []) is None


@pytest.fixture
def strategy(strategy_factory):
    s = strategy_factory(name="argued", lookback=50, body=(
        "return {'action': 'long', 'stop': candles[-1]['close'] * 0.97} if position == 'flat' else {'action': 'flat'}"))
    path = (s if hasattr(s, "path") else spec.get("argued")).path / "strategy.md"
    base = path.read_text()
    return lambda wrong_if: path.write_text(base + (
        f"\n## The case against\n\n- a reason\n\n**Wrong if:** {wrong_if}\n" if wrong_if else ""))


def _backtest(capsys, tmp_path, *more):
    csv = tmp_path / "c.csv"
    csv.write_text("ts,open,high,low,close,volume\n" + "".join(
        f"{i * 3600000},{100 + i % 9},{103 + i % 9},{98 + i % 9},{101 + i % 9},1\n" for i in range(400)))
    cli.main(["backtest", "argued", "--symbol", "TESTUSDT", "--data", f"csv:{csv}", *more])
    return json.loads(capsys.readouterr().out)


def test_a_backtest_reads_it_back_and_notices_a_moved_goal(strategy, capsys, tmp_path):
    strategy("it loses money")
    out = _backtest(capsys, tmp_path)
    assert out["case_against"]["written"] == "before"
    assert "Before the first test you wrote that this idea is wrong if: it loses money." in out["says"][-1]
    run = state.read_runs("argued")[-1]
    assert run["wrong_if"] == "it loses money"
    assert not any("wrong if" in x for x in run["says"])      # a shared report quotes the run's own says
    strategy("it loses 40%")
    out = _backtest(capsys, tmp_path)
    assert out["case_against"]["written"] == "changed" and "Changed after the first test" in out["says"][-1]
    assert strategy_page.info("argued")["case_against"]["written"] == "changed"


def test_written_after_the_first_test_is_said(strategy, capsys, tmp_path):
    strategy(None)
    out = _backtest(capsys, tmp_path)
    assert "case_against" not in out and "wrong_if" not in state.read_runs("argued")[-1]
    strategy("it loses money")
    assert _backtest(capsys, tmp_path, "--no-record")["case_against"]["written"] == "after"


def test_the_verdict_is_the_same_with_and_without_it(strategy, capsys, tmp_path):
    strategy(None)
    plain = _backtest(capsys, tmp_path, "--no-record")
    strategy("anything at all")
    noted = _backtest(capsys, tmp_path, "--no-record")
    assert (plain["verdict"], plain["missed"], plain["all"]) == (noted["verdict"], noted["missed"], noted["all"])


def test_show_prints_it(strategy, capsys):
    strategy("it loses money")
    cli.main(["show", "argued"])
    assert json.loads(capsys.readouterr().out)["case_against"]["wrong_if"] == "it loses money"
