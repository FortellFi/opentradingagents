"""The id of a strategy's exact version: what changes it and what does not."""
import ast
import dataclasses
import inspect
import textwrap

import pytest

from dashboard import fingerprint, spec

HEAD = """---
name: sample-trend
description: {desc}
version: {ver}
markets: [{markets}]
timeframe: {tf}
lookback: {lookback}
params:
{params}
{extra}---
{prose}
"""
CODE = 'def generate(candles, params, position):\n    return {"action": "hold"}\n'
USUAL = dict(desc="a sample", ver="0.1.0", markets="BTCUSDT", tf="4h", lookback=50,
             params="  fast: 5\n  slow: 20", prose="# Sample", extra="")


@pytest.fixture
def make(tmp_path):
    def go(code=CODE, **over):
        d = tmp_path / "sample-trend"
        d.mkdir(exist_ok=True)
        (d / "strategy.md").write_text(HEAD.format(**{**USUAL, **over}))
        if code is not None:
            (d / "signal.py").write_bytes(code.encode())
        return spec.load_strategy(d)
    return go


def test_the_same_rules_keep_the_same_id(make):
    base = fingerprint.of(make())
    assert len(base) == fingerprint.LENGTH and base == fingerprint.of(make())
    for same in (dict(desc="other words"), dict(ver="9.9.9"), dict(markets="BTCUSDT, ETHUSDT"),
                 dict(prose="# Another text"), dict(params="  slow: 20\n  fast: 5"),
                 dict(params="  fast: 5.0\n  slow: 20"), dict(code=CODE.replace("\n", "\r\n"))):
        assert fingerprint.of(make(**same)) == base, same


def test_any_change_to_the_rules_changes_the_id(make):
    seen = {fingerprint.of(make())}
    for other in (dict(params="  fast: 6\n  slow: 20"), dict(tf="1h"), dict(lookback=51),
                  dict(code=CODE.replace("hold", "long")), dict(code=CODE + "# a note\n")):
        fp = fingerprint.of(make(**other))
        assert fp not in seen, other
        seen.add(fp)


def test_run_overrides_count_as_settings(make):
    s = make()
    assert fingerprint.of(s, {"fast": 6}) == fingerprint.of(make(params="  fast: 6\n  slow: 20"))
    assert fingerprint.of(make(), {"fast": 5}) == fingerprint.of(make())


def test_a_helper_file_counts_and_an_idea_has_no_id(make):
    s = make()
    base = fingerprint.of(s)
    (s.path / "helper.py").write_text("X = 1\n")
    assert fingerprint.of(s) != base
    (s.path / "helper.py").unlink()
    (s.path / "signal.py").unlink()
    assert fingerprint.of(s) is None


def test_every_setting_that_counts_changes_the_id(make):
    base = fingerprint.of(make())
    one = {"timeframe": dict(tf="1h"), "lookback": dict(lookback=51), "params": dict(params="  fast: 6"),
           "data": dict(extra="data: binance\n"), "risk": dict(extra="risk:\n  allow_short: false\n"),
           "universe": dict(extra="universe:\n  kind: basket\n  symbols: [ZEPH, NODE]\n"),
           "exits": dict(extra="exits:\n  time_limit: 9\n"), "inputs": dict(extra="inputs: [funding]\n"),
           "event_pause": dict(extra="event_pause: true\n"),
           "news_phrase": dict(extra='news_phrase: "Apple Inc"\n')}
    assert set(one) == set(fingerprint.SETTINGS)
    ids = {k: fingerprint.of(make(**v)) for k, v in one.items()}
    assert base not in ids.values() and len(set(ids.values())) == len(ids)


def test_inputs_count_only_when_a_strategy_has_them(make):
    # the id a strategy without inputs had before they counted
    assert fingerprint.of(make()) == "86686592c531142b"
    a = fingerprint.of(make(extra="inputs: [funding, open_interest]\n"))
    assert a == fingerprint.of(make(extra="inputs: [open_interest, funding]\n"))
    assert a != fingerprint.of(make(extra="inputs: [funding]\n"))


def test_event_pause_counts_only_when_a_strategy_opts_in(make):
    # a strategy that does not opt in keeps the id it had before the own block counted
    assert fingerprint.of(make()) == fingerprint.of(make(extra="event_pause: false\n"))
    on = fingerprint.of(make(extra="event_pause: true\n"))
    assert on != fingerprint.of(make())
    assert on != fingerprint.of(make(extra="event_pause:\n  before_hours: 2\n"))


def test_other_news_words_are_another_version(make):
    plain, apple = fingerprint.of(make()), fingerprint.of(make(extra='news_phrase: "Apple Inc"\n'))
    assert apple != plain and apple != fingerprint.of(make(extra='news_phrase: "Apple pie"\n'))


def test_every_strategy_field_is_part_of_the_id_or_says_why_not():
    """A new field that changes what a strategy does must not go unnoticed by the locked version, as
    ``inputs`` did: it is added to SETTINGS, or to NOT_RULES with the reason."""
    fields = {f.name for f in dataclasses.fields(spec.Strategy) if not f.name.startswith("_")}
    assert fields == set(fingerprint.SETTINGS) | set(fingerprint.NOT_RULES)
    assert not set(fingerprint.SETTINGS) & set(fingerprint.NOT_RULES)
    # and what generate itself reads is never on the second list, but for what only names it
    for fn in (spec.Strategy.generate, spec.Strategy.generate_universe):
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        read = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name) and n.value.id == "self"} & fields
        # (whether a version is set says who loaded it, not what it does)
        assert read - {"name", "path", "fingerprint"} <= set(fingerprint.SETTINGS), fn.__name__
