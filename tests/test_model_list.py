"""The model list the picker offers (dashboard/model_list.py), never hardcoded.

No network: a small trimmed, made-up reply stands in for the public source, and the fetch is
monkeypatched. The tests prove the untrusted reply is type-, length- and character-checked and the
count capped; that only text-out models are kept and the ":batch"/":free"/":tee" and dated doubles
are folded to one; that companies are grouped and ordered by how many of this computer's journal
models belong to each, then by the newest model; that the Claude aliases (newest of a family) appear
only where the family is in the data; that the agent id is derived from the data (Claude dots become
dashes, so a journal model matches the same model in the list); that a program filter keeps only the
companies a program can run; and that offline the saved copy is used with its date, with none the
list says it could not be loaded."""
import time

import pytest

from dashboard import model_list as ml, state


# A trimmed, made-up reply in the source's shape. Realistic ids (the source's own) as data only.
def _reply():
    now = int(time.time())
    def m(mid, name, created, out=("text",), exp=None):
        d = {"id": mid, "name": name, "created": created,
             "architecture": {"output_modalities": list(out)}}
        if exp is not None:
            d["expiration_date"] = exp
        return d
    return {"data": [
        m("anthropic/claude-opus-5.6", "Anthropic: Claude Opus 5.6", now - 10),
        m("anthropic/claude-opus-5.6:batch", "Anthropic: Claude Opus 5.6 (batch)", now - 10),
        m("anthropic/claude-opus-5.5", "Anthropic: Claude Opus 5.5", now - 500),
        m("anthropic/claude-sonnet-5.6", "Anthropic: Claude Sonnet 5.6", now - 20),
        m("openai/gpt-6-sol", "OpenAI: GPT-6 Sol", now - 5),
        m("openai/gpt-6-sol-2026-01-01", "OpenAI: GPT-6 Sol (dated)", now - 6),
        m("openai/gpt-5.9", "OpenAI: GPT-5.9", now - 900),
        m("google/gemini-4-pro", "Google: Gemini 4 Pro", now - 30),
        m("google/gemini-4-image", "Google: Gemini 4 Image", now - 1, out=("image", "text")),
        m("acme/old-1", "Acme: Old 1", now - 10, exp=now - 1),           # expired, dropped
        m("bad/\x01ctrl", "Bad: Ctrl", now),                              # bad id, dropped
        m("x/ok", "x" * 200, now),                                        # name too long, dropped
    ]}


def _items():
    return [x for x in (ml._valid_item(x) for x in _reply()["data"]) if x]


# ----------------------------------------------------------------- untrusted reply

def test_only_valid_text_out_models_are_kept():
    items = _items()
    ids = {i["id"] for i in items}
    assert "anthropic/claude-opus-5.6" in ids
    assert "google/gemini-4-image" not in ids       # image out, dropped
    assert "acme/old-1" not in ids                  # expired
    assert not any("ctrl" in i["id"] for i in items)  # control char in id
    assert not any(len(i["name"]) > ml.MAX_NAME for i in items)


def test_count_is_capped(monkeypatch):
    monkeypatch.setattr(ml, "MAX_MODELS", 3)
    monkeypatch.setattr(ml, "urllib", ml.urllib)

    class R:
        def __init__(self, b): self._b = b
        def read(self, n=-1): return self._b
        def __enter__(self): return self
        def __exit__(self, *a): return False
    import json as _json
    body = _json.dumps(_reply()).encode()
    monkeypatch.setattr(ml.urllib.request, "urlopen", lambda *a, **k: R(body))
    got = ml.fetch()
    assert len(got) <= 3


# ----------------------------------------------------------------- id rules from the data

def test_claude_id_dots_become_dashes_others_bare():
    assert ml._agent_id("anthropic/claude-opus-5.6") == "claude-opus-5-6"
    assert ml._agent_id("openai/gpt-6-sol") == "gpt-6-sol"
    assert ml._agent_id("google/gemini-4-pro") == "gemini-4-pro"


def test_a_journal_model_matches_the_same_model_in_the_list():
    # the journal wrote "claude-opus-5-6"; the list writes "anthropic/claude-opus-5.6"
    assert ml._canon("claude-opus-5-6") == ml._canon("anthropic/claude-opus-5.6")


# ----------------------------------------------------------------- dedup

def test_batch_and_dated_doubles_fold_to_one():
    b = ml.build(_items(), [])
    anth = next(g for g in b["groups"] if g["vendor"] == "anthropic")
    ids = [m["id"] for m in anth["models"] if not m["alias"]]
    assert ids.count("claude-opus-5-6") == 1          # the :batch double folded in
    openai = next(g for g in b["groups"] if g["vendor"] == "openai")
    oids = [m["id"] for m in openai["models"]]
    assert oids.count("gpt-6-sol") == 1               # the dated copy folded in


# ----------------------------------------------------------------- grouping and order

def test_groups_order_by_journal_count_then_newest():
    # one journal model is a Google model, so Google leads though it is not the newest overall
    b = ml.build(_items(), ["gemini-4-pro"])
    assert b["groups"][0]["vendor"] == "google"
    assert b["groups"][0]["here"] == 1


def test_used_here_is_flagged():
    b = ml.build(_items(), ["gpt-6-sol"])
    openai = next(g for g in b["groups"] if g["vendor"] == "openai")
    assert any(m.get("used_here") for m in openai["models"] if m["id"] == "gpt-6-sol")


# ----------------------------------------------------------------- aliases

def test_claude_aliases_only_for_families_in_the_data():
    b = ml.build(_items(), [])
    anth = next(g for g in b["groups"] if g["vendor"] == "anthropic")
    aliases = {m["id"]: m for m in anth["models"] if m["alias"]}
    assert set(aliases) == {"opus", "sonnet"}          # only families present; no haiku/fable
    assert aliases["opus"]["resolves"] == "Claude Opus 5.6"
    # no other company gets an alias
    openai = next(g for g in b["groups"] if g["vendor"] == "openai")
    assert not any(m["alias"] for m in openai["models"])


# ----------------------------------------------------------------- program filter

def test_program_filter_keeps_only_runnable_companies():
    b = ml.build(_items(), [], program_filter="claude-code")
    assert [g["vendor"] for g in b["groups"]] == ["anthropic"]
    b2 = ml.build(_items(), [], program_filter="not-a-program")
    assert b2["groups"] == []


# ----------------------------------------------------------------- cache / offline

def test_offline_uses_the_saved_copy(strat_home, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no network in tests")
    monkeypatch.setattr(ml, "fetch", boom)
    ml._write_cache(_items())
    cat = ml.catalog(allow_fetch=False)
    assert cat["fetched_at"] and not cat["could_not_load"]
    assert cat["groups"] and not cat["refreshing"]


def test_no_saved_copy_says_could_not_load(strat_home, monkeypatch):
    monkeypatch.setattr(ml, "fetch", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no net")))
    cat = ml.catalog(allow_fetch=False)
    assert cat["could_not_load"] and cat["groups"] == []


# ----------------------------------------------------------------- the CLI

def test_cli_agent_models_list_and_search(strat_home, monkeypatch, capsys):
    import json as _json
    from dashboard import cli
    monkeypatch.setattr(ml, "fetch", lambda *a, **k: _items())
    ml._write_cache(_items())
    cli.main(["agent", "models", "--list"])
    out = _json.loads(capsys.readouterr().out)
    assert any(g["vendor"] == "anthropic" for g in out["groups"])
    for words in (["models", "--list", "gpt"], ["models", "gpt", "--list"]):
        cli.main(["agent", *words])
        out = _json.loads(capsys.readouterr().out)
        assert {g["vendor"] for g in out["groups"]} == {"openai"}, words      # only the matching company
    cli.main(["agent", "--list", "models"])                                   # the other order lists them all
    assert len(_json.loads(capsys.readouterr().out)["groups"]) > 1


def test_cli_list_with_no_saved_copy_fetches_in_the_foreground(strat_home, monkeypatch, capsys):
    import json as _json
    from dashboard import cli
    monkeypatch.setattr(ml, "fetch", lambda *a, **k: _items())
    ml._REFRESH.update(running=False, error=None, at=0)
    cli.main(["agent", "models", "--list"])          # no cache: must fetch and print, not a dead thread
    out = _json.loads(capsys.readouterr().out)
    assert out["groups"] and not out["could_not_load"]


# ----------------------------------------------------------------- the offline backoff (no loop)

def test_a_failing_fetch_is_not_retried_on_every_get(strat_home, monkeypatch):
    calls = {"n": 0}
    def boom(*a, **k):
        calls["n"] += 1
        raise ValueError("offline")
    monkeypatch.setattr(ml, "fetch", boom)
    monkeypatch.setattr(ml.threading, "Thread", _Inline)   # run the "background" fetch inline
    ml._REFRESH.update(running=False, error=None, at=0)
    last = None
    for _ in range(10):
        last = ml.catalog(allow_fetch=True)
    assert calls["n"] == 1                 # one fetch for ten GETs, not a loop
    assert last["could_not_load"] and last["groups"] == []


class _Inline:
    def __init__(self, target=None, daemon=None): self._t = target
    def start(self): self._t()


# ----------------------------------------------------------------- expiration as a string

def test_expiration_date_as_an_iso_string_is_read():
    assert ml._expired("2000-01-01")           # long past
    assert not ml._expired("2999-01-01")       # far future
    assert ml._expired(1)                       # epoch in the past
    assert not ml._expired(None) and not ml._expired("not-a-date")


# ----------------------------------------------------------------- the shared comparison

def test_same_model_folds_spellings_and_aliases():
    assert ml.same_model("claude-opus-5.6", "claude-opus-5-6")
    assert ml.same_model("sonnet", "claude-sonnet-5-6")       # the alias matches its family
    assert ml.same_model("opus", "anthropic/claude-opus-5.6")
    assert not ml.same_model("sonnet", "claude-opus-5-6")     # a different family is a real mismatch
    assert not ml.same_model("gpt-6-sol", "gpt-5.9")


# ----------------------------------------------------------------- ordering and product label

def test_a_fresh_list_leads_with_the_biggest_companies():
    # make OpenAI the company with the most models; with an empty journal it must lead
    items = _items() + [{"id": f"openai/extra-{n}", "name": f"OpenAI: Extra {n}", "created": 1} for n in range(5)]
    b = ml.build(items, [])
    assert b["groups"][0]["vendor"] == "openai"


def test_product_name_from_the_data():
    b = ml.build(_items(), [])
    anth = next(g for g in b["groups"] if g["vendor"] == "anthropic")
    assert anth["product"] == "Claude"          # most Anthropic names begin with Claude
    openai = next(g for g in b["groups"] if g["vendor"] == "openai")
    assert openai["product"] == "GPT"


def test_filter_with_no_runnable_company_is_marked(strat_home, monkeypatch):
    monkeypatch.setattr(ml, "fetch", lambda *a, **k: _items())
    ml._write_cache(_items())
    cat = ml.catalog(program_filter="not-a-program", allow_fetch=False)
    assert cat["filtered_empty"] and cat["groups"] == [] and cat["note"]
