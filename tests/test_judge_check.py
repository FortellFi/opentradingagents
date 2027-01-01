"""The check of the judge: its rules are what they say, and the thresholds in force are the ones its table was made with."""
import importlib.util
import json
import random
from pathlib import Path

import pytest

from dashboard import idea_judge

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def tool():
    s = importlib.util.spec_from_file_location("judge_check", ROOT / "tools" / "judge_check.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_the_table_was_made_with_the_thresholds_in_force(tool):
    saved = json.loads(tool.TABLE.read_text(encoding="utf-8"))
    assert saved["thresholds"] == {k: getattr(idea_judge, k) for k in saved["thresholds"]} and saved["real_prices"]
    rows = {r["rule"]: r for r in saved["table"]}
    assert rows[tool.word(None)]["rules"] >= 300
    assert rows[tool.word(None)]["passes_both_pct"] <= 2.0           # the aim: noise gets through at most 2 times in 100
    assert rows[tool.word(0.25)]["passes_both_pct"] > rows[tool.word(0.10)]["passes_both_pct"] > rows[tool.word(None)]["passes_both_pct"]


def test_a_planted_edge_is_really_there(tool):
    rng = random.Random(4)
    maker, cut = tool.Maker(rng, tool.walk(rng, 0.7), "alone"), idea_judge.sealed_from(tool.NOW)
    none, some, much = (idea_judge.judge(tool.tested(maker, e, cut, False), tool.GOAL, None, 20)["avg_r"] for e in (None, 0.10, 0.60))
    assert none < 0.05 < some + 0.1 and much == pytest.approx(0.60, abs=0.15) and none < some < much


def test_resampled_prices_keep_the_candles_whole_and_the_markets_together(tool):
    rng = random.Random(1)
    real = {f"M{i}": cs for i, cs in enumerate(tool.walk(rng, 0.9).values())}
    got = tool.resampled(random.Random(2), real)
    assert len(got) == tool.MARKETS and all(len(cs) == tool.BARS for cs in got.values())
    assert all(c["low"] <= min(c["open"], c["close"]) and c["high"] >= max(c["open"], c["close"]) for cs in got.values() for c in cs)
    from dashboard import pooled
    assert pooled._n_eff(got)["n_eff"] < 2


def test_without_a_cache_it_uses_random_walks_only(tool, tmp_path):
    assert tool.cached(tmp_path) == {} and tool.cached(None) == {}
    assert {tool.history_of(s)[1] for s in range(2)} == set(tool.SCENES[:2])
