"""A connection's name and adapter name end up in file paths: neither may reach outside the
folders they belong in, and a venue's error text never carries a stored key."""
import json

import pytest

from dashboard import adapters, dashboard as dash, secrets, state, trader


@pytest.mark.real_secrets
def test_secrets_refuse_a_name_outside_the_allowed_characters(monkeypatch):
    monkeypatch.setattr(secrets.platform, "system", lambda: "Linux")
    victim = state.home() / "remote" / "x.json"
    victim.parent.mkdir(parents=True, exist_ok=True)
    victim.write_text("{}")
    for bad in ("../remote/x", "a/b", "..", "", "a\\b", "a.b", "a\nb"):
        for fn in (lambda n: secrets.delete(n), lambda n: secrets.load(n),
                   lambda n: secrets.save(n, {"api_key": "FAKEKEY123"})):
            with pytest.raises(secrets.SecretStoreError):
                fn(bad)
    assert victim.exists()
    # names add_connection accepts keep working
    for good in ("binance demo", "my-acct_2", "Konto Ü"):
        secrets.save(good, {"api_key": "FAKEKEY123"})
        assert secrets.load(good) == {"api_key": "FAKEKEY123"}
        secrets.delete(good)
        assert secrets.load(good) is None


@pytest.mark.real_secrets
def test_secrets_names_are_checked_on_macos_too(monkeypatch):
    monkeypatch.setattr(secrets.platform, "system", lambda: "Darwin")
    ran = []
    monkeypatch.setattr(secrets.subprocess, "run", lambda *a, **k: ran.append(a) or None)
    for bad in ("../x", 'a"b'):
        with pytest.raises(secrets.SecretStoreError):
            secrets.delete(bad)
    assert not ran


def test_removing_an_unknown_connection_touches_nothing(monkeypatch):
    t = trader.Trader(state.load_config())
    touched = []
    monkeypatch.setattr(secrets, "delete", lambda n: touched.append(n))
    state.write_json("connections.json", {"real": {"kind": "ccxt", "exchange": "binance", "testnet": True}})
    before = (state.home() / "connections.json").read_text()
    with pytest.raises(trader.TradeError):
        t.remove_connection("../remote/x")
    with pytest.raises(trader.TradeError):
        t.remove_connection("nope")
    assert not touched and (state.home() / "connections.json").read_text() == before
    t.remove_connection("real")
    assert touched == ["real"] and json.loads((state.home() / "connections.json").read_text()) == {}


def test_a_local_adapter_name_must_be_a_plain_file_in_the_adapters_folder():
    d = state.home() / "adapters"
    d.mkdir(parents=True, exist_ok=True)
    outside = state.home() / "evil.py"
    outside.write_text("raise SystemExit('ran code from outside the adapters folder')\n")
    for bad in ("../evil", "sub/x", "x.y", "", "..", "a b"):
        with pytest.raises(adapters.AdapterError):
            adapters.adapter_class({"kind": "local", "adapter": bad})
    (d / "mine.py").write_text("from dashboard.adapters import BaseAdapter\nclass Adapter(BaseAdapter):\n    pass\n")
    assert adapters.adapter_class({"kind": "local", "adapter": "mine"}).__name__ == "Adapter"


def test_a_symlink_out_of_the_adapters_folder_is_refused():
    d = state.home() / "adapters"
    d.mkdir(parents=True, exist_ok=True)
    outside = state.home() / "elsewhere.py"
    outside.write_text("raise SystemExit('ran code from outside the adapters folder')\n")
    (d / "link.py").symlink_to(outside)
    with pytest.raises(adapters.AdapterError):
        adapters.adapter_class({"kind": "local", "adapter": "link"})


def test_finish_setup_hides_the_stored_key_in_a_venue_error(monkeypatch, no_keychain):
    state.write_json("connections.json", {"c1": {"kind": "ccxt", "exchange": "binance", "testnet": True}})
    secrets.save("c1", {"api_key": "FAKEKEY-AAAA-1234", "secret": "FAKESECRET-BBBB-5678"})
    t = trader.Trader(state.load_config())

    class Loud:
        def accounts(self):
            raise RuntimeError("venue said: bad key FAKEKEY-AAAA-1234 / FAKESECRET-BBBB-5678")

    monkeypatch.setattr(t, "adapter", lambda name: Loud())
    out = dash.finish_setup(t, "c1", state.load_config())
    assert "FAKEKEY" not in out["account_error"] and "FAKESECRET" not in out["account_error"]
    assert "[hidden]" in out["account_error"]


def test_the_setup_route_hides_the_stored_key_in_its_error(api, monkeypatch, no_keychain):
    secrets.save("c1", {"api_key": "FAKEKEY-AAAA-1234"})

    def boom(T, name, cfg):
        raise RuntimeError("cannot read FAKEKEY-AAAA-1234")

    monkeypatch.setattr(dash, "finish_setup", boom)
    code, body = api("/api/connections/setup?name=c1")
    assert code == 400 and "FAKEKEY" not in body["error"] and "[hidden]" in body["error"]
