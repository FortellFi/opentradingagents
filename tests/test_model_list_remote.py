"""Over the remote link the model picker reads the saved copy only: a visitor must not be able to make
this computer ask the public directory again and again."""
from test_remote import (Session, approve, call, cookie_of, login, quick_hash_and_clean_memory,  # noqa: F401 - fixtures
                         runner, signed_in)

from dashboard import model_list


def test_a_visitor_never_starts_a_download(signed_in, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(model_list, "_refresh_now", lambda: asked.append(1))
    for level in ("read", "full"):
        approve(level)
        for path in ("/api/model-list", "/api/model-list?refresh=1"):
            assert signed_in.get(path).status == 200
    assert asked == []


def test_this_computers_own_page_still_can(api, monkeypatch):
    seen = []
    monkeypatch.setattr(model_list, "catalog", lambda **k: seen.append(k) or {})
    api("/api/model-list?refresh=1")
    api("/api/model-list")
    # the merged /api/model-list handler also passes auto-ideas's program_filter (None without a ?program);
    # the force/allow_fetch gate is unchanged
    assert seen == [{"force": True, "allow_fetch": True, "program_filter": None},
                    {"force": False, "allow_fetch": True, "program_filter": None}]
