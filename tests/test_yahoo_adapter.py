"""The Yahoo daily-history provider, against a fake Yahoo chart API (no network, no key).

Yahoo is a research/backtest data source: long daily history, cached on disk, never a venue
and never streamed. These tests cover the symbol mapping, parsing a small inline chart
sample, the disk cache with an incremental tail refresh, the refusal of non-1d timeframes,
the persisted 429 back-off, and a guard that no price/cache CSV is tracked in the repo.
"""
import io
import os
import subprocess
import time
import urllib.error

import pytest

from dashboard import data, ratelimit, state
from dashboard.providers import yahoo


# --------------------------------------------------------------------------- helpers

def _chart(rows):
    """A Yahoo chart JSON object from (ts_seconds, o, h, l, c, v) rows. ``None`` OHLC rows
    (holidays/halts) are kept verbatim so the parser's skip is exercised."""
    return {"chart": {"error": None, "result": [{
        "timestamp": [r[0] for r in rows],
        "indicators": {"quote": [{
            "open": [r[1] for r in rows],
            "high": [r[2] for r in rows],
            "low": [r[3] for r in rows],
            "close": [r[4] for r in rows],
            "volume": [r[5] for r in rows],
        }]},
    }]}}


def _series(n, start_ts, step=86_400):
    return [(start_ts + i * step, 10.0 + i, 11.0 + i, 9.0 + i, 10.5 + i, 100 + i) for i in range(n)]


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def fresh():
    ratelimit.clear("yahoo")
    yahoo._backoff_step = 0
    yield
    ratelimit.clear("yahoo")
    yahoo._backoff_step = 0


# --------------------------------------------------------------------------- symbol mapping

@pytest.mark.parametrize("symbol,expected", [
    ("AAPL", "AAPL"),
    ("spy", "SPY"),
    ("AAPLUSD", "AAPL"),        # a perp-style USD quote suffix is stripped
    ("GOLD", "GC=F"),
    ("xau", "GC=F"),
    ("OIL", "CL=F"),
    ("silver", "SI=F"),
    ("EURUSD", "EURUSD=X"),     # six-letter FX pair
    ("usdjpy", "USDJPY=X"),
    ("^GSPC", "^GSPC"),         # already Yahoo notation, passed through
    ("GC=F", "GC=F"),
    ("EURUSD=X", "EURUSD=X"),
])
def test_symbol_mapping(symbol, expected):
    assert yahoo.yahoo_symbol(symbol) == expected


def test_empty_symbol_is_refused():
    with pytest.raises(ValueError):
        yahoo.yahoo_symbol("  ")


# --------------------------------------------------------------------------- parsing

def test_parse_small_inline_sample():
    obj = _chart([
        (1_700_000_000, 10, 11, 9, 10.5, 100),
        (1_700_086_400, None, None, None, None, 0),   # holiday padding: dropped
        (1_700_172_800, 12, 13, 11, 12.5, 200),
    ])
    out = yahoo.parse_chart(obj)
    assert len(out) == 2
    assert out[0] == {"ts": 1_700_000_000_000, "open": 10.0, "high": 11.0,
                      "low": 9.0, "close": 10.5, "volume": 100.0}
    assert out[1]["close"] == 12.5 and out[1]["ts"] == 1_700_172_800_000  # seconds -> ms


def test_parse_surfaces_an_error_body():
    with pytest.raises(ValueError, match="Yahoo chart error"):
        yahoo.parse_chart({"chart": {"error": {"description": "No data found, symbol may be delisted"},
                                     "result": None}})


# --------------------------------------------------------------------------- refusal of non-1d

def test_only_daily_is_served():
    with pytest.raises(ValueError, match="only 1d"):
        yahoo.candles("AAPL", "1h", 100)
    with pytest.raises(ValueError, match="only 1d"):
        data.load("yahoo", "AAPL", "4h", 100)


# --------------------------------------------------------------------------- cache + tail refresh

def test_cache_write_then_incremental_tail_refresh(monkeypatch):
    # old timestamps so every candle is closed (ts + 1 day <= now)
    base = int(time.time()) - 400 * 86_400
    first = _series(30, base)
    calls = {"n": 0, "periods": []}

    def fake_fetch(ysym, period1, period2):
        calls["n"] += 1
        calls["periods"].append(period1)
        if calls["n"] == 1:
            return _chart(first)
        # the tail: the last existing candle plus two newer ones
        return _chart(first[-1:] + _series(2, first[-1][0] + 86_400))

    monkeypatch.setattr(yahoo, "_fetch", fake_fetch)

    got = yahoo.candles("AAPL", "1d", 10)
    assert calls["n"] == 1 and len(got) == 10
    cache = yahoo._cache_path("AAPL")
    assert cache.exists()
    assert "yahoo-AAPL-1d.csv" == cache.name

    # fresh cache (just written) and long enough: no network call
    monkeypatch.setattr(yahoo, "_fetch",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched a fresh cache")))
    assert yahoo.candles("AAPL", "1d", 10) == got

    # make the cache stale, then the next call refreshes only the tail and merges
    old = time.time() - yahoo.CACHE_TTL - 10
    os.utime(cache, (old, old))
    monkeypatch.setattr(yahoo, "_fetch", fake_fetch)
    refreshed = yahoo.candles("AAPL", "1d", 10)
    assert calls["n"] == 2
    # the tail fetch started at (or just before) the newest cached candle, not the full window
    assert calls["periods"][1] >= first[0][0]
    assert len(refreshed) == 10
    assert refreshed[-1]["ts"] == (first[-1][0] + 2 * 86_400) * 1000   # two new candles merged in


def test_full_load_merges_with_existing_cache(monkeypatch):
    base = int(time.time()) - 400 * 86_400
    cache = yahoo._cache_path("AAPL")
    yahoo._write_cache(cache, yahoo.parse_chart(_chart(_series(5, base))))
    old = time.time() - yahoo.CACHE_TTL - 10
    os.utime(cache, (old, old))

    # cache has 5 but 20 are asked for: the tail branch is too short, so a full window loads
    monkeypatch.setattr(yahoo, "_fetch", lambda *a, **k: _chart(_series(40, base)))
    got = yahoo.candles("AAPL", "1d", 20)
    assert len(got) == 20


# --------------------------------------------------------------------------- 429 back-off

def _http_429(retry_after=None, body=b'{"error":"rate_limited"}'):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("u", 429, "Too Many Requests", headers, io.BytesIO(body))


def _boom(*a, **k):
    raise AssertionError("a network call was made while Yahoo was rate-limited")


def test_a_429_records_backoff_and_later_calls_fail_fast(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(_http_429()))
    with pytest.raises(ValueError, match="rate-limited us until"):
        yahoo.candles("AAPL", "1d", 100)
    assert ratelimit.blocked_until("yahoo") is not None

    # the block is set: a later call must not touch the network at all
    monkeypatch.setattr("urllib.request.urlopen", _boom)
    with pytest.raises(ValueError, match="rate-limited us until"):
        yahoo.candles("AAPL", "1d", 100)


def test_retry_after_header_is_honoured(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(_http_429(retry_after=120)))
    monkeypatch.setattr(yahoo.time, "time", lambda: 1_000.0)
    with pytest.raises(ValueError, match="rate-limited us until"):
        yahoo.candles("AAPL", "1d", 100)
    assert ratelimit.blocked_until("yahoo", now=1_000.0) == 1_120.0


# --------------------------------------------------------------------------- registration

def test_registered_as_a_source():
    assert "yahoo" in data.BUILTIN
    assert "yahoo" in data.sources()
    assert data.venue_costs("yahoo") == {"fee_bps": 10.0, "slippage_bps": 5.0}


# --------------------------------------------------------------------------- repo bloat guard

def test_no_price_or_cache_csv_is_tracked_in_the_repo():
    """Price history and caches belong under the user's home, never in the repo. Fail if any
    tracked CSV is large or looks like provider cache/price data, so a stray download cannot
    bloat the install."""
    root = subprocess.check_output(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=os.path.dirname(__file__)).decode().strip()
    tracked = subprocess.check_output(
        ["git", "ls-files", "*.csv"], cwd=root).decode().splitlines()
    LIMIT = 64 * 1024   # the one bundled sample fixture is ~13 KB; real price history is far larger
    CACHE_PREFIXES = ("yahoo-", "binance-", "phoenix-", "pacifica-", "hyperliquid-",
                      "jupiter-perps-", "fortell-", "tradexyz-")
    offenders = []
    for rel in tracked:
        name = os.path.basename(rel)
        size = os.path.getsize(os.path.join(root, rel))
        if size > LIMIT:
            offenders.append(f"{rel} ({size} bytes > {LIMIT})")
        if "cache/" in rel.replace("\\", "/") or name.startswith(CACHE_PREFIXES):
            offenders.append(f"{rel} (looks like provider cache/price data)")
    assert not offenders, "price/cache CSV tracked in repo: " + "; ".join(offenders)
