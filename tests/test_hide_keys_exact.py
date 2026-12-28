"""Gaps closed after 72d1764: exact key values the process holds, a value after a key-like label,
encoded separators, fail closed, and venue text nested in the journal, positions and approvals.
Every key here is made up. Trading itself (open, close, refused close, unknown fill, reconcile)
must behave exactly the same; only text changes."""
import base64
import json
import time
import urllib.parse

import pytest

from dashboard import adapters, plain_words, secret_scan, secrets, signals, state, trader
from dashboard.adapters import fake

K20 = "Ab3Kq9Lm2Xz7Rt5Wy1Pv"                        # 20 letters and digits: too short for a shape
UUIDK = "3f2b8c1e-9a4d-4e7b-b6a2-7c5d1e9f0a3b"     # UUID-shaped
SEC = "Qp4Zt8Wm1Nx6Rv3Ls9Hd"                        # the connection's secret, 20 characters


@pytest.fixture(autouse=True)
def keys():
    secret_scan.remember_exact([K20, UUIDK, SEC])


def _all_forms(v):
    raw = v.encode()
    return [v, json.dumps(v)[1:-1], urllib.parse.quote(v, safe=""), base64.b64encode(raw).decode(),
            base64.urlsafe_b64encode(raw).decode().rstrip("=")]


@pytest.mark.parametrize("v", [K20, UUIDK])
@pytest.mark.parametrize("shape", ["Invalid key {}", "api_key={}", '{{"apiKey":"{}"}}', "x-api-key: {}.",
                                   "GET /v1/keys/{}/status", "?key={}&x=1", "{}"])
def test_an_exact_value_is_hidden_in_every_position_and_form(v, shape):
    for form in _all_forms(v):
        text = shape.format(form)
        out = plain_words.plain(text)
        assert form not in out and v not in out, (text, out)
        assert form not in json.dumps(plain_words.fields({"error": text}))


def test_values_are_remembered_where_the_keys_are_already_held():
    secret_scan._EXACT.clear()
    adapters.build({"kind": "fake", "testnet": True}, {"api_key": "Mn7Bv2Cx9Lk4Jh6Gf1Ds", "secret": "s"})
    assert "Mn7Bv2Cx9Lk4Jh6Gf1Ds" not in plain_words.plain("Invalid key Mn7Bv2Cx9Lk4Jh6Gf1Ds")
    assert "s" not in secret_scan._EXACT                # a short value is never remembered
    assert not any(len(f) < secret_scan.EXACT_MIN for f in secret_scan._EXACT)


def test_nothing_about_the_keys_is_written_anywhere(tmp_path):
    secret_scan.remember_exact(["Mn7Bv2Cx9Lk4Jh6Gf1Ds"])
    for p in state.home().rglob("*"):
        if p.is_file():
            assert "Mn7Bv2Cx9Lk4Jh6Gf1Ds" not in p.read_text(errors="ignore")


@pytest.mark.parametrize("text,value", [
    ("api_key=short1", "short1"), ('"apiKey": "a b c"', "a b c"), ("secret: zz9", "zz9"),
    ("token=abc", "abc"), ("passphrase='p@ss w'", "p@ss w"), ("Authorization: Bearer abc.def-ghi", "abc.def-ghi"),
    ("password=hunter2!", "hunter2!"), ('{\\"apiKey\\":\\"Zz1\\"}', "Zz1")])
def test_a_value_after_a_key_like_label_is_hidden_whatever_its_shape(text, value):
    out = secret_scan.scrub_secrets(text)
    assert value not in out and "[hidden]" in out


B64 = "kT9vQ2mXr8LpWz4NcYb7/HdJ+eF5gS1aUq3oVt6RiE0yGk="


@pytest.mark.parametrize("enc", [B64.replace("/", "\\/"), B64.replace("/", "\\u002f"), B64.replace("/", "\\u002F"),
                                 B64.replace("/", "%2F").replace("+", "%2B").replace("=", "%3D"),
                                 B64.replace("/", "%2f").replace("+", "%2b").replace("=", "%3d")])
def test_encoded_separators_do_not_break_a_run(enc):
    for text in (enc, f"secret {enc}.", f'{{"k": "{enc}"}}', f"?s={enc}&x=1"):
        out = secret_scan.scrub_secrets(text)
        for piece in ("kT9vQ2mXr8LpWz4NcYb7", "HdJ", "eF5gS1aUq3oVt6RiE0yGk"):
            assert piece not in out, (text, out)


def test_the_hiding_fails_closed(monkeypatch):
    def broken(text):
        raise RuntimeError("scrubber down")
    monkeypatch.setattr(secret_scan, "scrub_secrets", broken)
    raw = f"Invalid key {K20}"
    assert plain_words.hide(raw) == plain_words.HELD_BACK
    assert plain_words.plain(raw) == plain_words.HELD_BACK
    assert K20 not in json.dumps(plain_words.fields({"error": raw}))


ORDINARY = ["Order ota-de3e38db42e0eeaf302a was not found.", "cloid 0x6f7461ababababababababababababab is unknown",
            "BTC/USDT 87,123.45 at 2026-12-27T00:00:00Z", "order 123456789012 filled at 0.15365",
            "stop-loss hit at the exchange", "exit signal", "kill switch", "reversed by a new signal",
            "The token you asked for is not on this venue.", "secret_scan.py:12 failed",
            "https://api.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1000"]


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_text_and_order_ids_are_unchanged(text):
    assert secret_scan.scrub_secrets(text) == text
    assert plain_words.hide(text) == text


# ---------------------------------------------------------------- nested text, positions, approvals

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}


@pytest.fixture
def t(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, s))
    monkeypatch.setattr(secrets, "load", lambda n: store.get(n))
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": K20, "secret": SEC})
    return tr


def sig(action="long", stop=59_400.0, target=61_200.0, ago=30):
    return signals.make("s1", "0.1.0", "BTCUSDT", 60_000, "1m", (int(time.time()) - ago) * 1000,
                        action, 60_000.0, stop, target, "test")


def _disk():
    return "".join(p.read_text(errors="ignore") for p in state.home().iterdir() if p.is_file())


def _refuse(monkeypatch, text, n):
    left = {"n": n}
    real = fake.FakeAdapter.close

    def close(ad, symbol):
        if left["n"] > 0:
            left["n"] -= 1
            raise adapters.AdapterError(text)
        return real(ad, symbol)
    monkeypatch.setattr(fake.FakeAdapter, "close", close)


@pytest.mark.parametrize("echo", [False, True])
def test_a_refused_close_behaves_the_same_and_keeps_no_key(t, monkeypatch, echo):
    text = (f'Fortell refused the request (503): {{"error": "server fault for key {K20} / {SEC}"}}' if echo
            else 'Fortell refused the request (503): {"error": "server fault", "retry": true}')
    t.handle_signal(sig(), AUTO, RISK)
    _refuse(monkeypatch, text, 1)
    ev = t.handle_signal(sig("flat"), AUTO, RISK)
    pos = t.positions()["test:BTCUSDT"]
    assert ev["event"] == "failed" and pos["pending_close"]["attempts"] == 1
    assert pos["pending_close"]["reason"] == "exit signal" and pos["qty"] > 0
    for k in (K20, SEC):
        assert k not in _disk()
    later = time.time() + 3600
    monkeypatch.setattr(trader.time, "time", lambda: later)
    t.reconcile()
    assert t.positions() == {}
    closes = [e for e in trader.journal(100) if e["event"] == "closed"]
    assert len(closes) == 1 and closes[0]["reason"] == "exit signal"
    for k in (K20, SEC):
        assert k not in _disk()


@pytest.mark.parametrize("echo", [False, True])
def test_an_unknown_fill_behaves_the_same_and_keeps_no_key(t, monkeypatch, echo):
    text = f"reply lost for key {K20}" if echo else "reply lost"
    monkeypatch.setattr(fake.FakeAdapter, "open",
                        lambda self, *a, **k: (_ for _ in ()).throw(adapters.UnknownOrderError(text)))
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "open_unknown"
    pos = t.positions()["test:BTCUSDT"]
    assert pos["provisional"]["reason"] == (plain_words.hide(text)) and pos["side"] == "long"
    assert pos["stop"] == 59_400.0 and pos["entry"] == 60_000.0
    assert K20 not in _disk()


def test_nested_venue_text_is_hidden_in_the_journal_positions_and_approvals(t):
    raw = f"refused: key {K20}"
    trader._journal("failed", connection="test", pending_close={"error": raw, "attempts": 2},
                    refused=[{"strategy": "s", "symbol": "BTCUSDT", "error": raw}],
                    provisional={"reason": raw, "since": 1}, order_id="ota-de3e38db42e0eeaf302a")
    p = {"test:X": {"qty": 1.5, "stop": 99.0, "order_id": "ota-de3e38db42e0eeaf302a",
                    "pending_close": {"error": raw, "attempts": 3, "reason": "exit signal"}}}
    t._save_positions(p)
    state.write_json(trader.APPROVALS, trader._private_text({"a": {"status": "pending", "error": raw}}))
    disk = _disk()
    assert K20 not in disk
    saved = state.read_json(trader.POSITIONS, {})["test:X"]
    assert saved["qty"] == 1.5 and saved["stop"] == 99.0 and saved["order_id"] == "ota-de3e38db42e0eeaf302a"
    assert saved["pending_close"]["attempts"] == 3 and saved["pending_close"]["reason"] == "exit signal"
    assert p["test:X"]["pending_close"]["error"] == raw            # the books in memory are not changed


def test_a_short_held_key_with_separators_is_hidden_in_mixed_encodings():
    """The exact match also runs on the decoded copy: an escape in another case, or only one of
    the separators encoded, is not one of the remembered forms."""
    from dashboard import plain_words, secret_scan
    key = "aB3/dE6+gH9q"
    secret_scan.remember_exact([key])
    for form in (key, key.replace("/", "\\/"), key.replace("/", "\\u002f"), key.replace("/", "\\u002F"),
                 key.replace("/", "%2f"), key.replace("+", "%2b"), key.replace("/", "%2F").replace("+", "%2b")):
        for text in ("Invalid key %s here", 'bad "%s"', "https://x.test/a?k=%s&t=1"):
            out = plain_words._hide(text % form)
            assert form not in out and "gH9q" not in out, (form, out)
