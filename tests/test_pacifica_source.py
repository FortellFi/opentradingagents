"""Pacifica as a candle source. No network: each test answers the HTTP request itself."""
import io
import json
import time
import urllib.error

import pytest

from dashboard import data, ratelimit
from dashboard.providers import pacifica

M = 60_000


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def http(monkeypatch):
    calls = []

    def urlopen(req, timeout=None):
        calls.append(req.full_url)
        step = http.answer(req.full_url)
        if isinstance(step, Exception):
            raise step
        return _Resp(json.dumps(step).encode())

    http.calls = calls
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    ratelimit.clear(pacifica.VENUE)
    return http


def _kline(rows):
    return {"success": True, "data": [{"t": t, "T": t + M, "s": "BTC", "i": "1m",
                                       "o": "1", "c": "1.5", "h": "2", "l": "0.5", "v": "3", "n": 4}
                                      for t in rows], "error": None, "code": None}


def test_pacifica_is_listed_as_a_source():
    assert "pacifica" in data.sources()


def test_symbols_drop_only_the_stable_quote():
    assert pacifica.market("BTCUSDT") == "BTC"
    assert pacifica.market("SOLUSDC") == "SOL"
    assert pacifica.market("HYPE") == "HYPE"
    assert pacifica.market("kPEPE") == "kPEPE"        # case is part of the name


def test_unknown_timeframe_is_refused(http):
    http.answer = lambda url: _kline([])
    with pytest.raises(ValueError, match="no 7m candles"):
        pacifica.candles("BTC", "7m", 10)


def test_candles_page_back_and_map_fields(http):
    now = int(time.time() * 1000)
    base = now - now % M
    # two windows: the first (recent) returns 3 candles, the second returns none -> stop
    def answer(url):
        start = int(dict(p.split("=") for p in url.split("?")[1].split("&"))["start_time"])
        if start >= base - pacifica.PAGE * M:
            return _kline([base - 2 * M, base - M, base])
        return _kline([])
    http.answer = answer
    got = data.load("pacifica", "BTCUSDT", "1m", 3, closed_only=False)
    assert [c["ts"] for c in got] == [base - 2 * M, base - M, base]
    assert got[0]["open"] == 1 and got[0]["high"] == 2 and got[0]["low"] == 0.5 and got[0]["close"] == 1.5
    assert "/api/v1/kline?" in http.calls[0] and "interval=1m" in http.calls[0] and "symbol=BTC" in http.calls[0]


def test_an_empty_page_is_the_end_of_history(http):
    http.answer = lambda url: _kline([])
    assert data.load("pacifica", "BTC", "1m", 100, closed_only=False) == []
    assert len(http.calls) == 1


def test_mark_price_comes_from_info_prices(http):
    http.answer = lambda url: {"success": True, "data": [{"symbol": "BTC", "mark": "50000"},
                                                         {"symbol": "ETH", "mark": "3000"}]}
    assert pacifica.mark("ETHUSDT") == 3000.0
    assert "/api/v1/info/prices" in http.calls[0]


def test_a_429_records_the_shared_block_and_then_fails_fast(http):
    body = b'{"error":"too many requests"}'
    http.answer = lambda url: urllib.error.HTTPError(
        url, 429, "Too Many Requests", {"Retry-After": "120"}, io.BytesIO(body))
    with pytest.raises(ValueError, match="rate-limited this IP until"):
        pacifica.candles("BTC", "1m", 10)
    assert len(http.calls) == 1
    assert ratelimit.blocked_until(pacifica.VENUE) is not None
    # a second call makes no network request at all
    with pytest.raises(ValueError, match="rate-limited this IP until"):
        pacifica.candles("BTC", "1m", 10)
    assert len(http.calls) == 1
