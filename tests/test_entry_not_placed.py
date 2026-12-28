"""Which failed entries are marked as surely not placed (adapters.not_placed). Only those are tried
again or asked; every other failure might have gone through. Fakes only, no network."""
import http.client
import io
import json
import socket
import ssl
import urllib.error

import pytest

from dashboard import adapters, entry_retry, ratelimit
from dashboard.adapters import ccxt_connector, fortell, orders


def verdict(e):
    return entry_retry.classify(e, adapters.surely_not_placed(e))


def test_no_mark_means_not_known():
    assert verdict(adapters.AdapterError("x")) == "unsure"
    assert verdict(adapters.not_placed(adapters.AdapterError("x"))) == "ask"
    with pytest.raises(adapters.AdapterError) as e:
        with adapters.before_send():
            raise KeyError("a library's own error")
    assert type(e.value) is adapters.AdapterError and adapters.surely_not_placed(e.value)


def name_of(x):   # pytest's own guess reads attributes that an HTTPError on Python 3.9 raises on
    return x if isinstance(x, str) else type(x).__name__


# ------------------------------------------------------------------ Fortell

def answer(status, body=b"", headers=None):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return urllib.error.HTTPError("https://demo", status, "x", headers or {}, io.BytesIO(raw))


@pytest.fixture
def fort(monkeypatch):
    """A Fortell adapter whose POST /perps/open answers with ``how`` and whose account is flat."""
    monkeypatch.setattr(fortell, "OPEN_CONFIRM_WAIT", 0)
    ad = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(ad, "_market", lambda s: {"marketId": "M", "maxLeverage": 5})
    monkeypatch.setattr(ad, "_foreign_open", lambda s: False)
    monkeypatch.setattr(ad, "position", lambda s: None)

    def run(how):
        posts = []

        def urlopen(req, timeout=None):
            posts.append(req.get_method())
            if isinstance(how, BaseException):
                raise how
            return io.BytesIO(how if isinstance(how, bytes) else json.dumps(how).encode())
        monkeypatch.setattr(fortell.urllib.request, "urlopen", urlopen)
        with pytest.raises(adapters.AdapterError) as e:
            ad.open("ZEPHUSDT", "long", 1.0, 95.0, None, 1, "isolated")
        return e.value, posts
    return run


@pytest.mark.parametrize("how,want", [
    (answer(422, {"code": "unavailable", "retry": True}), "retry"),
    (answer(422, {"error": {"code": "unavailable", "retry": True}}), "retry"),
    (answer(422, {"code": "unavailable"}), "ask"),               # not said to be safe to send again
    (answer(422, {"code": "entries_stopped", "retry": False}), "ask"),
    (answer(400, {"error": {"code": "margin_short", "message": "m" * 900}}), "ask"),   # longer than the text kept
    (answer(422, {"code": "something_new", "retry": True}), "ask"),   # an unknown name is for a person
    ({"error": {"code": "api_key_scope", "needs": "trade-evaluation"}}, "ask"),
    ({"error": {"code": "entries_stopped"}}, "ask"),
    (answer(401), "ask"), (answer(403, b"<html>"), "ask"),         # stopped at the door
    (answer(429), "retry"),
    (urllib.error.URLError(ConnectionRefusedError()), "retry"),   # the connection was never made
    (urllib.error.URLError(socket.gaierror()), "retry"),
], ids=name_of)
def test_fortell_refusals_that_prove_nothing_was_placed(fort, how, want):
    e, _ = fort(how)
    assert type(e) is adapters.AdapterError and adapters.surely_not_placed(e) and verdict(e) == want


@pytest.mark.parametrize("how", [
    answer(500), answer(502, b"<html>"), answer(503, {"code": "unavailable", "retry": True}), answer(504),
    TimeoutError("timed out"), socket.timeout("timed out"), urllib.error.URLError(TimeoutError()),
    ConnectionResetError(), http.client.RemoteDisconnected("gone"), BrokenPipeError(), ssl.SSLError("eof"),
    b"{cut off",                                               # an answer that cannot be read
    {}, {"message": "ok"},                                     # taken, and no position shows yet
    answer(408), answer(409), answer(409, {"code": "position_conflict"}), answer(422, {"code": "duplicate_order"}),
    answer(400), answer(404, b"<html>"), answer(422, b"{cut off"), {"error": "no name"},
    urllib.error.URLError(OSError(65, "No route to host")),    # may come in the middle of a send
], ids=name_of)
def test_fortell_failures_that_prove_nothing(fort, how):
    e, posts = fort(how)
    assert not adapters.surely_not_placed(e) and verdict(e) == "unsure"
    assert posts.count("POST") == 1


def test_fortell_makes_no_call_while_a_rate_limit_runs(fort, monkeypatch):
    monkeypatch.setattr(ratelimit, "blocked_until", lambda v: 4e9)
    e, posts = fort({})
    assert posts == [] and verdict(e) == "retry"


# ------------------------------------------------------------------ CCXT, its classes by name

def kind(name, *bases):
    return type(name, bases or (Exception,), {})


ExchangeError, OperationFailed = kind("ExchangeError"), kind("OperationFailed")
NetworkError = kind("NetworkError", OperationFailed)
InvalidOrder, BadRequest = kind("InvalidOrder", ExchangeError), kind("BadRequest", ExchangeError)
Auth = kind("AuthenticationError", ExchangeError)


class Ex:
    """Only what ``open`` calls, up to and including the entry order."""

    def __init__(self, err, load=None):
        self.err, self.load, self.markets, self.sent = err, load, {
            "ZEPH/USDT:USDT": {"symbol": "ZEPH/USDT:USDT", "swap": True, "quote": "USDT"}}, 0

    def load_markets(self):
        if self.load:
            raise self.load

    def create_order(self, *a, **k):
        self.sent += 1
        raise self.err

    def fetch_order(self, *a, **k):
        raise kind("OrderNotFound", InvalidOrder)("none")      # every lookup says there is none

    amount_to_precision = price_to_precision = staticmethod(lambda u, x: x)


def ccxt_open(monkeypatch, ex):
    monkeypatch.setattr(orders, "LOOKUP_WAIT", 0)
    ad = ccxt_connector.CCXTAdapter.__new__(ccxt_connector.CCXTAdapter)
    ad.ex, ad.label, ad._loaded, ad.connection = ex, "demo-exchange", False, {}
    monkeypatch.setattr(ad, "position", lambda s: None)
    monkeypatch.setattr(ad, "cleanup", lambda s: 0)
    monkeypatch.setattr(ad, "price", lambda s: 100.0)
    monkeypatch.setattr(ad, "_set_margin", lambda *a: [])
    with pytest.raises(adapters.AdapterError) as e:
        ad.open("ZEPHUSDT", "long", 1.0, 95.0, None, 1, "isolated")
    return e.value


@pytest.mark.parametrize("err", [
    kind("InsufficientFunds", ExchangeError), InvalidOrder, BadRequest, kind("BadSymbol", BadRequest), Auth,
    kind("PermissionDenied", Auth), kind("MarketClosed", kind("OperationRejected", ExchangeError)),
])
def test_ccxt_refusals_that_prove_nothing_was_placed(monkeypatch, err):
    ex = Ex(err("no"))
    e = ccxt_open(monkeypatch, ex)
    assert ex.sent == 1 and adapters.surely_not_placed(e) and verdict(e) == "ask"


@pytest.mark.parametrize("err", [
    kind("RequestTimeout", NetworkError), kind("ExchangeNotAvailable", NetworkError), NetworkError,
    kind("RateLimitExceeded", NetworkError), kind("BadResponse", OperationFailed),
    kind("BadResponse", ExchangeError),                        # its place in older CCXT versions
    ExchangeError,                                             # a code CCXT does not know
    kind("DuplicateOrderId", InvalidOrder), kind("OrderNotFound", InvalidOrder),
    KeyError, ConnectionResetError, TimeoutError,
])
def test_ccxt_failures_that_prove_nothing(monkeypatch, err):
    """Also when every lookup after a lost reply finds no order: it may still arrive."""
    ex = Ex(err("no"))
    e = ccxt_open(monkeypatch, ex)
    assert ex.sent == 1 and not adapters.surely_not_placed(e) and verdict(e) == "unsure"


def test_ccxt_failing_before_the_order_placed_nothing(monkeypatch):
    ex = Ex(None, load=NetworkError("down"))
    e = ccxt_open(monkeypatch, ex)
    assert ex.sent == 0 and adapters.surely_not_placed(e) and verdict(e) == "retry"
