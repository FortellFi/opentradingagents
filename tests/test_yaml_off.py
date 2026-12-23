"""`off`, `on`, `yes` and `no` mean the same to both YAML parsers, and an unquoted
`review.every: off` (PyYAML reads it as false) still means off.

The suite normally runs with PyYAML; each test here runs with both parsers."""
import pytest

from dashboard import miniyaml, review, state

pyyaml = pytest.importorskip("yaml")
PARSERS = {"pyyaml": pyyaml, "miniyaml": miniyaml}


@pytest.fixture(params=sorted(PARSERS))
def parser(request, monkeypatch):
    monkeypatch.setattr(state, "yaml", PARSERS[request.param])
    return PARSERS[request.param]


def test_validate_schedule_reads_false_as_off():
    assert review.validate_schedule({"every": False})["every"] == "off"
    with pytest.raises(ValueError):
        review.validate_schedule({"every": True})      # "on" names no cadence


def test_a_hand_written_every_off_runs_the_review_loop(parser, strat_home):
    (strat_home / "config.yaml").write_text(
        "limits:\n  max_total_loss_usd: 1000.0\nreview:\n  every: off\n")
    cfg = state.load_config()
    assert review.validate_schedule(cfg["review"])["every"] == "off"
    assert review.run_scheduled(cfg, home=strat_home) is None      # off: nothing due, no raise


@pytest.mark.parametrize("writer", sorted(PARSERS))
def test_the_default_config_reads_back_as_off_with_either_parser(writer, parser, strat_home, monkeypatch):
    (strat_home / "config.yaml").unlink()
    monkeypatch.setattr(state, "yaml", PARSERS[writer])
    state.init_config()
    text = (strat_home / "config.yaml").read_text()
    assert "every: off\n" not in text                  # written quoted
    monkeypatch.setattr(state, "yaml", parser)
    assert state.load_config()["review"]["every"] == "off"


def test_both_parsers_agree_on_on_off_yes_no():
    doc = "a: off\nb: on\nc: yes\nd: no\ne: Off\nf: ON\ng: 'off'\nh: \"on\"\n"
    assert miniyaml.safe_load(doc) == pyyaml.safe_load(doc)


@pytest.mark.parametrize("word", ["off", "on", "yes", "no", "Off", "ON", "true", "null"])
def test_miniyaml_writes_these_words_so_both_parsers_read_text(word):
    text = miniyaml.safe_dump({"k": word})
    assert pyyaml.safe_load(text) == {"k": word}
    assert miniyaml.safe_load(text) == {"k": word}
