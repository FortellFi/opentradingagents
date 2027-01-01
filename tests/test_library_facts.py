"""library/facts.json and the tool that makes it: complete, up to date, cautious, and able to run again after a refresh."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from dashboard import auto_gate, ideas, spec

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def tool():
    s = importlib.util.spec_from_file_location("library_facts", REPO / "tools" / "library_facts.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def facts():
    return json.loads((REPO / "library" / "facts.json").read_text(encoding="utf-8"))


def rows(kind):
    return json.loads((REPO / "library" / f"{kind}.json").read_text(encoding="utf-8"))


def test_every_indicator_and_concept_has_facts_of_the_agreed_shape(facts):
    ind, con = {r["slug"] for r in rows("indicators")}, {r["slug"] for r in rows("concepts")}
    assert set(facts) == ind | con
    for slug, f in facts.items():
        assert f["kind"] == ("both" if slug in ind and slug in con else "indicator" if slug in ind else "concept"), slug
        assert f["name"] and isinstance(f["buildable"], bool) and f["speed"] in ("fast", "medium", "slow"), slug
        assert set(f["helpers"]) <= set(auto_gate.INDICATORS) and f["families"] and set(f["families"]) <= set(ideas.FAMILIES), slug
        assert f["needs"][0] == "candles" and set(f["needs"][1:]) <= set(spec.INPUT_NAMES), slug
        assert bool(f["helpers"]) == f["buildable"] == ("missing" not in f), slug
        assert set(f.get("timeframes", ["4h"])) <= {"4h", "1d"}, slug
        assert f["line"].endswith(".") and len(f["line"]) < 260 and not re.search("[\u2014\u2013\u00b7\u2022]", f["line"]), slug


def test_the_file_is_what_the_tool_gives_today(tool, capsys):
    assert tool.main(["--check"]) == 0, capsys.readouterr().out
    assert tool.main(["--new"]) == 0 and capsys.readouterr().out.endswith("Every entry has been looked at.\n")
    assert tool.problems(tool.make()) == []


def test_what_the_app_cannot_do_is_never_called_buildable(facts):
    for slug in ("footprint-concepts", "cumulative-volume-delta", "opening-range-and-orb", "killzones", "gamma-exposure", "vix", "correlation",
                 "neural-networks", "supertrend-ai-clustering", "market-breadth-toolkit", "renko", "elliott-wave-theory", "monte-carlo-price-paths",
                 "smt-divergences", "session-vwap", "luxalgo-backtester-osc", "all-time-and-52-week-extremes", "mvrv"):
        assert not facts[slug]["buildable"] and facts[slug]["missing"], slug
    for slug, helper in (("rsi", "rsi"), ("supertrend", "supertrend"), ("fair-value-gap", "fair_value_gaps"), ("ichimoku-system", "ichimoku"),
                         ("camarilla", "pivot_levels"), ("average-directional-index", "adx"), ("doji", "candle_patterns")):
        assert facts[slug]["buildable"] and helper in facts[slug]["helpers"], slug
    assert facts["funding-rate"]["needs"] == ["candles", "funding"] and facts["trading-sessions"]["timeframes"] == ["4h"]


def test_no_sentence_of_the_library_is_copied(facts):
    def runs(text):
        words = re.findall(r"[a-z0-9]+", text.lower())
        return {tuple(words[i:i + 7]) for i in range(len(words) - 6)}
    theirs = set()
    for r in rows("indicators") + rows("concepts"):
        theirs |= runs(f"{r.get('description') or ''} {r.get('definition') or ''}")
    ours = {line for f in facts.values() for line in [f["line"].split(" Together with ")[0]]}
    assert not [x for x in ours if runs(x) & theirs]


def test_the_tool_opens_the_two_lists_only(tool, monkeypatch):
    opened, real = [], Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (opened.append(self.name), real(self, *a, **k))[1])
    tool.make()
    assert opened == ["indicators.json", "concepts.json"]


def test_after_a_refresh_new_entries_wait_and_known_ones_follow(tool, tmp_path, monkeypatch, capsys):
    concepts = [c for c in rows("concepts") if c["slug"] in ("rsi", "macd", "order-book-imbalance")] + [
        {"slug": "brand-new-idea", "name": "Brand New Idea", "family": "momentum", "definition": "Something."}]

    def ind(slug, text, *links):
        return {"slug": slug, "name": slug, "family": "momentum", "description": text,
                "concepts": [{"slug": s, "primary": i == 0} for i, s in enumerate(links)]}
    indicators = [ind("new-rsi", "An RSI with bands.", "rsi", "macd"), ind("rsi-15m", "An RSI of 15 minute candles.", "rsi"),
                  ind("rsi-book", "RSI and depth.", "rsi", "order-book-imbalance"), ind("rsi-ai", "RSI by machine learning.", "rsi"),
                  ind("rsi-plus", "RSI and more.", "rsi", "not-in-the-library"), ind("no-links", "Nothing."), ind("new-one", "New.", "brand-new-idea"),
                  {"slug": "bare", "name": "Bare"}]
    monkeypatch.setattr(tool, "LIBRARY", tmp_path)
    monkeypatch.setattr(tool, "OUT", tmp_path / "facts.json")
    (tmp_path / "concepts.json").write_text(json.dumps(concepts))
    (tmp_path / "indicators.json").write_text(json.dumps(indicators))
    assert tool.main(["--check"]) == 1 and "out of date" in capsys.readouterr().out and not (tmp_path / "facts.json").exists()
    assert tool.main([]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["entries"] == said["added"] == 12 and said["not_looked_at"] == 5
    got = json.loads((tmp_path / "facts.json").read_text())
    assert [s for s, f in got.items() if f["buildable"]] == ["macd", "new-rsi", "rsi"]
    assert got["new-rsi"]["helpers"][0] == "rsi" and got["new-rsi"]["line"].endswith("Together with MACD.")
    assert "4 hours" in got["rsi-15m"]["missing"] and "trained" in got["rsi-ai"]["missing"] and "orders" in got["rsi-book"]["missing"]
    assert got["brand-new-idea"]["missing"] == got["rsi-plus"]["missing"] == got["bare"]["missing"] == tool.MISSING["new"]
    assert tool.main(["--new"]) == 0
    assert capsys.readouterr().out.split() == ["bare", "brand-new-idea", "new-one", "no-links", "rsi-plus"]
    assert tool.main([]) == 0 and json.loads(capsys.readouterr().out)["changed"] == 0


def test_a_mistake_in_the_tables_stops_the_tool(tool, monkeypatch, capsys):
    monkeypatch.setattr(tool, "BUILDABLE", tool.BUILDABLE + "\nrsi | rsi | R | fast | Twice.\n")
    with pytest.raises(ValueError, match="rsi is in the table twice"):
        tool.make()
    bad = {"x": {"buildable": True, "helpers": ["magic"], "needs": ["candles", "gold"], "families": ["luck"], "speed": "quick", "line": ""},
           "y": {"buildable": False, "helpers": [], "needs": ["candles"], "families": ["trend"], "speed": "fast", "line": "Fine."}}
    said = tool.problems(bad)
    assert said[0] == "x: unknown magic, gold, luck" and any("speed" in s for s in said) and any(s.startswith("y:") for s in said)
