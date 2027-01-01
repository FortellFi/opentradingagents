"""The zero-dependency YAML reader, used when PyYAML is missing -- macOS's built-in Python,
which is what most non-developer users have. CI runs the whole suite on it, so a document
this reader cannot parse fails there and nowhere else."""
import pytest

from dashboard import miniyaml


@pytest.mark.parametrize("text, value", [
    ("{}\n", {}),            # an emptied config.yaml
    ("[]\n", []),            # what safe_dump writes for an empty list
    ("{a: 1, b: [x, y]}\n", {"a": 1, "b": ["x", "y"]}),
    ("# nothing set yet\n{}\n", {}),
])
def test_a_document_that_is_one_flow_collection(text, value):
    assert miniyaml.safe_load(text) == value


@pytest.mark.parametrize("value", [
    {}, [], {"a": {}}, {"a": []}, {"limits": {"max_total_loss_usd": 15.0}}, ["x", 1, None],
])
def test_what_it_writes_it_can_read_back(value):
    back = miniyaml.safe_load(miniyaml.safe_dump(value))
    assert back == value or (value == {} and back is None)   # an empty file is nothing


def test_block_documents_still_parse():
    assert miniyaml.safe_load("a:\n  b: 1\nc: [1, 2]\n") == {"a": {"b": 1}, "c": [1, 2]}


@pytest.mark.parametrize("text", [
    'markets:\n  "xyz:GOLD": 10\n  BTC: 8\n',
    "markets: {'xyz:GOLD': 10, BTC: 8}\n",
    'markets: {"xyz:GOLD":  10, "BTC": 8}   # a note\n',
])
def test_a_quoted_key_may_hold_a_colon(text):
    want = {"markets": {"xyz:GOLD": 10, "BTC": 8}}
    assert miniyaml.safe_load(text) == want
    assert pytest.importorskip("yaml").safe_load(text) == want
