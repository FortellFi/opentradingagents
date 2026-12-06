import pytest

from dashboard.spec import SpecError, discover, load_strategy, normalize_signal


def test_repo_strategies_load():
    found = discover()
    assert "donchian-breakout" in found
    for folder in found.values():
        load_strategy(folder)


def test_agentic_mode_removed(strategy_factory):
    with pytest.raises(SpecError, match="mode"):
        strategy_factory(mode="agentic", skill=True)


def test_bad_risk_rejected(strategy_factory):
    with pytest.raises(SpecError, match="risk_per_trade_pct"):
        strategy_factory(risk={"risk_per_trade_pct": 50})


def test_signal_normalized():
    assert normalize_signal({"action": "LONG", "stop": "9"}) == {"action": "long", "stop": 9.0, "target": None,
                                                                 "reason": ""}
    with pytest.raises(SpecError):
        normalize_signal({"action": "buy"})


def test_description_falls_back_to_the_first_paragraph(strategy_factory, tmp_path):
    s = strategy_factory(name="described")
    assert s.description == "A throwaway strategy for the tests."


def test_frontmatter_must_be_present_and_closed(tmp_path):
    folder = tmp_path / "strategies" / "broken"
    folder.mkdir(parents=True)
    (folder / "signal.py").write_text("def generate(c, p, pos): return {'action': 'hold'}\n")
    (folder / "strategy.md").write_text("# no frontmatter here\n")
    with pytest.raises(SpecError, match="frontmatter"):
        load_strategy(folder)
    (folder / "strategy.md").write_text("---\nname: broken\n")
    with pytest.raises(SpecError, match="not closed"):
        load_strategy(folder)


def test_an_idea_without_signal_py_loads_but_is_not_built(tmp_path):
    """strategies/ is a catalog of ideas; a signal.py is what makes one runnable."""
    folder = tmp_path / "strategies" / "an-idea"
    folder.mkdir(parents=True)
    (folder / "strategy.md").write_text(
        "---\nname: an-idea\nmarkets: [BTCUSDT]\ntimeframe: 1h\n---\n\nBuy low, sell high.\n")
    s = load_strategy(folder)                      # loads: it is a description, not a breakage
    assert s.built is False and s.description == "Buy low, sell high."
    with pytest.raises(SpecError, match="no signal.py yet"):
        s.generate([], "flat")
    (folder / "signal.py").write_text("def generate(c, p, pos): return {'action': 'hold'}\n")
    assert load_strategy(folder).built is True


def test_the_repo_ships_ideas_not_code():
    """A fresh clone must carry strategy.md only: signal.py is generated per user, so
    nothing committed can go stale against the engine or prescribe someone else's code."""
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1] / "strategies"
    stray = [p.name for d in repo.iterdir() if d.is_dir()
             for p in d.iterdir() if p.suffix == ".py" and p.name in _tracked(d)]
    assert not stray, f"generated code is tracked in the repo: {stray}"


def _tracked(folder):
    import subprocess
    out = subprocess.run(["git", "ls-files", str(folder)], capture_output=True, text=True,
                         cwd=folder.parents[1]).stdout
    return {line.rsplit("/", 1)[-1] for line in out.splitlines()}
