"""The building blocks: every claim has a source or says that it is unproven, every block can be used, and a missing or
broken file gives fewer blocks, never an error."""
import json
import re

import pytest

from dashboard import auto_gate, blocks, exits, ideas, inputs

WRITTEN = ("reason", "exit", "state")
FIELDS = ("id", "kind", "name", "line", "detail", "families", "kinds", "hold", "needs", "proof_for", "proof_against", "stops_when", "links", "helpers")
CITED = re.compile(r"\(([^()]*\d{4}[^()]*)\)")


@pytest.fixture
def facts(tmp_path, monkeypatch):
    """A small facts.json of the contract's shape."""
    p = tmp_path / "facts.json"
    monkeypatch.setattr(blocks, "FACTS", p)

    def write(d):
        p.write_text(d if isinstance(d, str) else json.dumps(d))
        return p
    return write


def _all():
    return [b for k in WRITTEN for b in blocks.load(k)]


def _texts(b):
    return [b[k] for k in ("name", "line", "detail", "proof_for", "proof_against", "stops_when")] + [b.get("measure") or ""] + [x["name"] for x in b["links"]]


def test_counts_and_shape():
    assert 20 <= len(blocks.load("reason")) <= 30
    assert len(blocks.load("exit")) == 8 and len(blocks.load("state")) == 6
    assert blocks.problems() == [] or all("facts" in p for p in blocks.problems())
    for k in blocks.KINDS:
        rows = blocks.load(k)
        assert rows and len({b["id"] for b in rows}) == len(rows)
        for b in rows:
            assert all(f in b for f in FIELDS) and b["kind"] == k
            assert set(b["families"]) <= set(ideas.FAMILIES) and set(b["kinds"]) <= set(blocks.MARKET_KINDS) and set(b["hold"]) <= set(blocks.HOLDS)
            assert set(b["needs"]) <= {"candles", *inputs.NAMES}


def test_written_files_lose_no_block_when_read():
    for k in WRITTEN:
        assert len(json.loads((blocks.DIR / blocks.FILES[k]).read_text(encoding="utf-8"))) == len(blocks.load(k))


def test_every_claim_names_a_source_that_is_linked_or_says_unproven():
    for b in _all():
        names = [x["name"] for x in b["links"]]
        for text in (b["proof_for"], b["proof_against"]):
            assert text, b["id"]
            assert CITED.search(text) or "nproven" in text or "Hyperliquid docs" in text, f"{b['id']}: {text}"
            for group in CITED.findall(text):
                for who, year in re.findall(r"(?:^|, )([A-Z].+?) (\d{4})", group):
                    who = who.split(" on ")[0]
                    assert any(who in n and year in n for n in names), f"{b['id']}: ({who} {year}) is not linked"
        assert all(x["url"].startswith("https://") for x in b["links"])
        used = b["proof_for"] + b["proof_against"] + b["detail"]
        for n in names:         # and no link that the text never uses
            assert n.split(" ")[0].strip(",") in used or n.split(" on ")[-1].split(" ")[0] in used, f"{b['id']}: {n} is never named"


def test_proof_is_graded_and_unproven_says_so():
    for b in blocks.load("reason"):
        assert b["strength"] in blocks.STRENGTHS
        if b["strength"] == "unproven":
            assert "unproven" in b["proof_for"]
        else:
            assert len(b["links"]) >= 1 and b["proof_against"], b["id"]
    assert {b["strength"] for b in blocks.load("reason")} == set(blocks.STRENGTHS)      # not everything is sold as good


def test_plain_words_without_dashes_dots_or_firms():
    for b in _all():
        for t in _texts(b):
            assert not re.search("[\u2013\u2014\u2022\u00b7\u25cf]", t), b["id"]
            assert not re.search(r"pretend money|guarantee|risk.?free", t, re.I), b["id"]
        assert len(b["line"]) <= 140 and len(b["name"]) <= 60, b["id"]


def test_helpers_exist_and_every_kind_of_idea_has_a_reason():
    for b in _all():
        assert set(b["helpers"]) <= set(auto_gate.INDICATORS), b["id"]
    have = {f for b in blocks.load("reason") for f in b["families"]}
    assert have == set(ideas.FAMILIES) - {"other"}
    for f in have:      # and what an idea of that kind needs beside it
        assert any(f in b["families"] for b in blocks.load("state"))
        assert any(f in b["families"] and b["role"] == "stop" for b in blocks.load("exit"))
        assert any(f in b["families"] and b["role"] == "main" and b["buildable"] for b in blocks.load("exit"))


def test_exits_are_ones_the_app_can_do():
    for b in blocks.load("exit"):
        if b["setting"] is not None:
            assert exits.validate(b["setting"]) == [], b["id"]
        # what an automatic idea may state (auto_draft.front)
        assert b["buildable"] and not set(b["setting"] or {}) - {"time_limit", "trailing_stop"}


def test_states_say_how_to_measure_them():
    for b in blocks.load("state"):
        assert re.search(r"\d", b["measure"]) and b["helpers"]


def test_tools_come_from_the_facts(facts):
    facts({"rsi": {"kind": "both", "buildable": True, "helpers": ["rsi"], "needs": ["candles"], "speed": "fast", "families": ["mean_reversion", "nonsense"],
                   "line": "How one-sided the last moves were."},
           "zero-dte": {"buildable": False, "helpers": [], "needs": ["candles"], "speed": "odd", "families": ["volatility"], "line": "Needs option prices.", "name": "Zero DTE"},
           "broken": 3, "no-line": {"buildable": True}})
    got = {b["id"]: b for b in blocks.load("tool")}
    assert set(got) == {"rsi", "zero-dte"}
    assert got["rsi"]["families"] == ["mean_reversion"] and got["rsi"]["hold"] == ["hours", "days"] and got["rsi"]["buildable"]
    assert got["zero-dte"]["name"] == "Zero DTE" and not got["zero-dte"]["buildable"]
    assert [b["id"] for b in blocks.search("option prices", "tool")] == []
    assert [b["id"] for b in blocks.search("option prices", "tool", buildable_only=False)] == ["zero-dte"]


@pytest.mark.parametrize("content", [None, "{not json", "[]", "{}"])
def test_without_facts_the_plain_helpers_stand_in(facts, content):
    if content is not None:
        facts(content)
    got = blocks.load("tool")
    assert {b["id"] for b in got} == set(blocks.BASIC)
    assert all(b["buildable"] and b["helpers"] == [b["id"]] for b in got)
    assert any("facts.json" in p for p in blocks.problems()) == (content in (None, "{not json"))


def test_a_missing_or_broken_file_gives_fewer_blocks_and_says_so(tmp_path, monkeypatch):
    good = blocks.load("reason")[0]
    monkeypatch.setattr(blocks, "DIR", tmp_path)
    assert blocks.load("reason") == [] and any("reasons.json" in p for p in blocks.problems())
    (tmp_path / "reasons.json").write_text("nope")
    assert blocks.load("reason") == [] and any("cannot be read" in p for p in blocks.problems())
    (tmp_path / "reasons.json").write_text(json.dumps([good, 7, {"id": "x"}, {**good, "id": "y", "families": ["none"]}]))
    assert [b["id"] for b in blocks.load("reason")] == [good["id"]]
    assert any("3 blocks" in p for p in blocks.problems())
    (tmp_path / "reasons.json").write_text(json.dumps({"a": 1}))
    assert blocks.load("reason") == [] and any("not a list" in p for p in blocks.problems())


def test_load_gives_a_copy_and_refuses_an_unknown_kind():
    blocks.load("reason")[0]["families"].append("changed")
    assert "changed" not in blocks.load("reason")[0]["families"]
    with pytest.raises(ValueError):
        blocks.load("recipe")


def test_search():
    assert blocks.search("funding", "reason")[0]["id"] in ("crowded-longs", "shorts-pay-to-stay")
    assert blocks.search("end of month", "reason")[0]["id"] == "month-end-cash"
    assert blocks.search("liquidat", "reason")[0]["id"] == "forced-closing-bounce"      # while still typing
    assert {b["kind"] for b in blocks.search("volume", limit=200)} >= {"reason", "tool"}
    assert blocks.search("qqqq zzzz") == [] and blocks.search("the and of") == []
    assert len(blocks.search("", limit=3)) == 3 and len(blocks.search("", "exit", 9999)) == 8       # two exits cannot be used yet
    assert len(blocks.search("trend", limit=0)) == 1


def test_data_blocks_cover_every_input():
    assert [b["id"] for b in blocks.load("data")] == list(inputs.NAMES)
