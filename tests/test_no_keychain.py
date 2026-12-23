"""No test reaches the real macOS Keychain or a key file (conftest ``no_keychain``)."""
from dashboard import secrets


def test_secrets_never_reach_the_keychain_tool(monkeypatch, strat_home):
    def no_security(*a, **k):
        raise AssertionError(f"the tests ran the Keychain tool: {a[:1]}")
    monkeypatch.setattr(secrets.subprocess, "run", no_security)
    monkeypatch.setattr(secrets.platform, "system", lambda: "Darwin")
    secrets.save("demo", {"api_key": "FAKE-KEY"})
    assert secrets.load("demo") == {"api_key": "FAKE-KEY"}
    secrets.delete("demo")
    assert secrets.load("demo") is None
    assert not (strat_home / "secrets").exists()   # no key file either


def test_each_test_starts_with_an_empty_store():
    assert secrets.load("demo") is None
