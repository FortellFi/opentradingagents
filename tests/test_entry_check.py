"""The proof of the two checks of an entry (tools/entry_check.py): its table was made with the rules in force, and says that they work."""
import importlib.util
import json
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def tool():
    s = importlib.util.spec_from_file_location("entry_check", ROOT / "tools" / "entry_check.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_the_table_was_made_with_the_rules_in_force(tool):
    saved = json.loads(tool.TABLE.read_text(encoding="utf-8"))
    assert saved["rules"] == tool.rules() and saved["tries"] >= 100
    assert [r["market"] for r in saved["after_entry"]] == [r[0] for r in tool.AFTER]
    for r in saved["after_entry"] + saved["late_entry"]:
        few = r["by_trades"]["12"]
        assert few["wrong"] == 0 and set(few["answers"]) == {"cannot_tell"}, r["market"]        # 12 trades never say anything
        assert r["by_trades"]["300"]["wrong"] <= 10, r["market"]


def test_a_rising_market_is_not_taken_for_a_good_entry(tool):
    """Longs at random moments of a market that rises 1% a day: the price goes their way, and no more than at any other moment."""
    _, pushes, hold, gap, more, _ = next(r for r in tool.AFTER if "rises 1% a day" in r[0])
    got = [tool.after_whole(random.Random(seed), 150, pushes, hold, gap, more)["day"] for seed in range(12)]
    move, better = (sum(g[k] for g in got) / len(got) for k in ("move", "better"))
    assert move > 0.25 and abs(better) < 0.06, (move, better)


@pytest.mark.parametrize("name", ["$0.50 in the first day, the exit keeps it",
                                  "$0.50 in the first day, the exit waits until it is lost", "the price goes $0.30 against it at once"])
def test_a_planted_entry_is_found(tool, name):
    _, pushes, hold, gap, more, right, *_ = next(r for r in tool.AFTER if r[0] == name)
    got = [tool.after_one(random.Random(seed), 150, pushes, hold, gap, more) for seed in range(6)]
    assert got.count(right) >= 5 and not set(got) - {right, "cannot_tell"}, got


def test_perfect_timing_is_told_from_a_lasting_edge(tool):
    for much, candle, minutes in (([(0.60, 0, 10)], "gone", "gone"), ([(0.60, 0, tool.DAY)], "keeps_most", "keeps_most")):
        assert tool.late_one(random.Random(2), 200, much) == (candle, minutes)
