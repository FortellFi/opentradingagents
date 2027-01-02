"""Keys never reach a command line, an error message or a dashboard reply.

The real Keychain is never touched: ``subprocess.run`` is replaced by a fake ``security``
that keeps items in a dict. All keys here are obvious fakes.
"""
import json
import shlex
from pathlib import Path

import pytest

from dashboard import secrets, trader

# these tests check the real secrets functions, each with a fake `security` tool
pytestmark = pytest.mark.real_secrets

FAKE = {"api_key": "FAKE-API-KEY-0000", "secret": "FAKE-SECRET-1111"}


class FakeSecurity:
    """Stands in for /usr/bin/security. ``fail`` makes every write fail and print the line
    it was given, the way a noisy tool might."""

    def __init__(self, fail=False):
        self.items = {}
        self.calls = []
        self.fail = fail

    def __call__(self, argv, input=None, capture_output=False, text=False, check=False):
        self.calls.append((list(argv), input))
        if argv[:2] == ["security", "-i"]:
            parts = shlex.split(input)
            cmd = parts[0]
        else:
            parts = argv[1:]
            cmd = parts[0]
        opts = {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1) if parts[i].startswith("-")}
        if cmd == "add-generic-password":
            if self.fail:
                return _Result(45, "", f"security: failed {input or ' '.join(argv)}")
            data = bytes.fromhex(opts["-X"]).decode() if "-X" in opts else opts["-w"]
            self.items[(opts["-s"], opts["-a"])] = data
            return _Result(0, "", "")
        if cmd == "find-generic-password":
            data = self.items.get((opts["-s"], opts["-a"]))
            return _Result(0, data + "\n", "") if data is not None else _Result(44, "", "not found")
        if cmd == "delete-generic-password":
            self.items.pop((opts["-s"], opts["-a"]), None)
            return _Result(0, "", "")
        raise AssertionError(f"unexpected command {cmd}")


class _Result:
    def __init__(self, returncode, stdout, stderr):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """A Mac with the usual data folder: the only one whose keys have the plain connection name."""
    fake = FakeSecurity()
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "me")
    monkeypatch.delenv("OPENTRADINGAGENTS_HOME", raising=False)
    monkeypatch.setattr(secrets.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(secrets.subprocess, "run", fake)
    return fake


def _all_text(calls):
    return " ".join(" ".join(argv) for argv, _ in calls)


def test_save_keeps_the_key_off_the_command_line(mac):
    secrets.save("Binance main", FAKE)
    assert mac.calls, "security was not called"
    for v in FAKE.values():
        assert v not in _all_text(mac.calls)
    # the key went in on stdin, and only there
    argv, stdin = mac.calls[0]
    assert argv == ["security", "-i"]
    assert stdin.endswith("\n") and stdin.count("\n") == 1


def test_save_then_load_round_trips_with_the_same_service_and_account(mac):
    secrets.save("Binance main", FAKE)
    assert list(mac.items) == [("opentradingagents", "Binance main")]
    # stored bytes are exactly the JSON the old -w form stored
    assert mac.items[("opentradingagents", "Binance main")] == json.dumps(FAKE)
    assert secrets.load("Binance main") == FAKE


def test_a_key_saved_by_the_old_code_still_loads(mac):
    mac.items[("opentradingagents", "old")] = json.dumps(FAKE)
    assert secrets.load("old") == FAKE


def test_load_reads_a_hexadecimal_printout_too(mac):
    mac.items[("opentradingagents", "hex")] = json.dumps(FAKE).encode().hex()
    assert secrets.load("hex") == FAKE


def test_a_failed_write_never_shows_the_key(monkeypatch):
    fake = FakeSecurity(fail=True)
    monkeypatch.setattr(secrets.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(secrets.subprocess, "run", fake)
    with pytest.raises(Exception) as ei:
        secrets.save("Binance main", FAKE)
    shown = str(ei.value) + repr(ei.value) + str(getattr(ei.value, "cmd", "")) + str(getattr(ei.value, "stderr", ""))
    for v in FAKE.values():
        assert v not in shown
        assert v.encode().hex() not in shown
    assert "Nothing was saved" in str(ei.value)


def test_damaged_stored_keys_give_a_fixed_message(mac):
    mac.items[("opentradingagents", "bad")] = '{"api_key": "FAKE-API-KEY-0000", cut'
    with pytest.raises(secrets.SecretStoreError) as ei:
        secrets.load("bad")
    assert "FAKE-API-KEY-0000" not in str(ei.value) + repr(ei.value)


def test_damaged_file_keys_give_a_fixed_message(monkeypatch, strat_home):
    monkeypatch.setattr(secrets.platform, "system", lambda: "Linux")
    (strat_home / "secrets").mkdir()
    (strat_home / "secrets" / "bad.json").write_text('{"api_key": "FAKE-API-KEY-0000", cut')
    with pytest.raises(secrets.SecretStoreError) as ei:
        secrets.load("bad")
    assert "FAKE-API-KEY-0000" not in str(ei.value) + repr(ei.value)


def test_names_that_would_break_the_stdin_line_are_refused(mac):
    for bad in ('a"b', "a\\b", "a\nb"):
        with pytest.raises(secrets.SecretStoreError):
            secrets.save(bad, FAKE)
    assert mac.calls == []


def test_keys_too_long_for_one_line_are_refused_not_split(mac):
    with pytest.raises(secrets.SecretStoreError) as ei:
        secrets.save("big", {"private_key": "F" * 3000})
    assert mac.calls == []
    assert "F" * 50 not in str(ei.value)


def test_redact_hides_every_value():
    text = "binance said FAKE-API-KEY-0000 is wrong (FAKE-SECRET-1111)"
    out = secrets.redact(text, FAKE.values())
    assert "FAKE-API-KEY-0000" not in out and "FAKE-SECRET-1111" not in out
    assert out.startswith("binance said [hidden]")


def test_connect_error_reply_never_shows_the_key(api, monkeypatch):
    def echoing_add(self, name, conn, secret, source=None):
        raise trader.TradeError(f"exchange said: invalid key {secret['api_key']} / {secret['secret']}")
    monkeypatch.setattr(trader.Trader, "add_connection", echoing_add)
    code, body = api("/api/connections/add", {"name": "x", "kind": "ccxt", "exchange": "binance", **FAKE})
    assert code == 400
    assert "invalid key" in body["error"]
    for v in FAKE.values():
        assert v not in body["error"]


def test_test_error_reply_never_shows_the_stored_key(api, monkeypatch):
    def echoing_test(self, name):
        raise RuntimeError(f"exchange said: invalid key {FAKE['api_key']}")
    monkeypatch.setattr(trader.Trader, "test_connection", echoing_test)
    monkeypatch.setattr(secrets, "load", lambda name: dict(FAKE))
    code, body = api("/api/connections/test", {"name": "x"})
    assert code == 400
    assert "invalid key" in body["error"]
    assert FAKE["api_key"] not in body["error"]


def test_a_second_data_folder_never_gets_the_keys_of_the_first(mac, monkeypatch, tmp_path):
    """A preview on a sample folder had a connection with the same name as the live one, was given its
    keys, and its kill switch closed the live position."""
    secrets.save("demo-exchange", FAKE)
    for folder in (tmp_path / "preview", tmp_path / "me" / ".opentradingagents" / "copy"):
        monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(folder))
        assert secrets.load("demo-exchange") is None
        secrets.save("demo-exchange", {"api_key": "FAKE-OTHER-2222"})
        assert secrets.load("demo-exchange") == {"api_key": "FAKE-OTHER-2222"}
        secrets.delete("demo-exchange")               # removes its own, never the first one's
        assert secrets.load("demo-exchange") is None
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path / "me" / ".opentradingagents"))
    assert secrets.load("demo-exchange") == FAKE       # the usual folder, also when it is named


def test_the_engine_of_a_copied_folder_cannot_build_the_exchange(mac, monkeypatch, tmp_path):
    secrets.save("demo-exchange", FAKE)
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path / "copy"))
    from dashboard import state
    state.write_json("connections.json", {"demo-exchange": {"kind": "fortell", "testnet": False}})
    with pytest.raises(trader.TradeError, match="missing from the keychain"):
        trader.Trader(state.load_config()).adapter("demo-exchange")


def test_a_symlink_to_the_usual_folder_is_the_usual_folder(mac, monkeypatch, tmp_path):
    secrets.save("demo-exchange", FAKE)
    (tmp_path / "me" / ".opentradingagents").mkdir(parents=True, exist_ok=True)
    (tmp_path / "link").symlink_to(tmp_path / "me" / ".opentradingagents")
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(tmp_path / "link"))
    assert secrets.load("demo-exchange") == FAKE


@pytest.mark.parametrize("system, says, never", [
    ("Darwin", "macOS Keychain", "unencrypted"),
    ("Linux", "unencrypted file only your user can open", "Keychain"),
    ("Windows", "unencrypted file in your user folder", "only your user"),   # no owner-only claim there
])
def test_the_place_keys_are_kept_is_named_for_each_system(monkeypatch, system, says, never):
    monkeypatch.setattr(secrets.platform, "system", lambda: system)
    assert says in secrets.backend() and never not in secrets.backend()
