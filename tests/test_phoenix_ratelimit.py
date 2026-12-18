"""Phoenix (public market data) rate-limit back-off, the on-disk candle cache with
incremental fetch, and the dashboard poll loop's exponential back-off. No network: every
HTTP call is mocked, and a test that expects fail-fast makes the socket itself an error if
it is ever reached."""
import importlib
import io
import json as _json
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

from dashboard import data, ratelimit, state
from dashboard.providers import phoenix as provider


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_429(retry_after=None, body=b'{"error":"rate_limited"}'):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("u", 429, "Too Many Requests", headers, io.BytesIO(body))


@pytest.fixture(autouse=True)
def fresh():
    ratelimit.clear("phoenix")
    provider._backoff_step = 0
    yield
    ratelimit.clear("phoenix")
    provider._backoff_step = 0


# --------------------------------------------------------------- A: 429 back-off (fail fast)

def _boom(*a, **k):
    raise AssertionError("a network call was made while Phoenix was rate-limited")


def test_a_429_records_backoff_and_later_calls_fail_fast(monkeypatch):
    # First, a 429 that carries no Retry-After records a short escalating default.
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=None: (_ for _ in ()).throw(_http_429()))
    with pytest.raises(ValueError, match="rate-limited us until"):
        provider.candles("BTCUSDT", "1h", 500)
    assert ratelimit.blocked_until("phoenix") is not None

    # Now the block is set; later calls must not touch the network at all.
    monkeypatch.setattr("urllib.request.urlopen", _boom)
    with pytest.raises(ValueError, match="rate-limited us until"):
        provider.candles("BTCUSDT", "1h", 500)
    with pytest.raises(ValueError, match="rate-limited us until"):
        provider.forming("BTCUSDT", "1h")
    with pytest.raises(ValueError, match="rate-limited us until"):
        provider.mark("BTCUSDT")


def test_retry_after_header_is_honoured(monkeypatch):
    def throw(req, timeout=None):
        raise _http_429(retry_after=120)
    monkeypatch.setattr("urllib.request.urlopen", throw)
    monkeypatch.setattr(provider.time, "time", lambda: 1_000.0)
    with pytest.raises(ValueError, match="rate-limited us until"):
        provider.mark("BTCUSDT")
    assert ratelimit.blocked_until("phoenix", now=1_000.0) == 1_120.0


def test_default_backoff_escalates_60s_2m_5m(monkeypatch):
    def throw(req, timeout=None):
        raise _http_429()                     # no Retry-After header or body wait
    monkeypatch.setattr("urllib.request.urlopen", throw)
    seen = []
    for _ in range(3):
        ratelimit.clear("phoenix")            # clear so each 429 is actually attempted
        with pytest.raises(ValueError):
            provider.mark("BTCUSDT")
        rec = _json.loads((state.home() / "ratelimit-phoenix.json").read_text())
        seen.append(round(rec["until"] - rec["recorded_at"]))
    assert seen == [60, 120, 300]


def test_a_good_call_resets_the_escalation(monkeypatch):
    provider._backoff_step = 2                 # pretend two defaults have already fired
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: _Resp(b'{"markPrice":{"price":"50000"}}'))
    assert provider.mark("BTCUSDT") == 50000.0
    assert provider._backoff_step == 0


def test_backoff_persists_across_a_fresh_import(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=None: (_ for _ in ()).throw(_http_429()))
    with pytest.raises(ValueError):
        provider.mark("BTCUSDT")
    rl = importlib.reload(ratelimit)
    assert (state.home() / "ratelimit-phoenix.json").exists()
    assert rl.blocked_until("phoenix") is not None


# --------------------------------------------------------------- B: cache, then incremental

def _candle_json(ts_list):
    return _json.dumps([{"time": ts, "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 3}
                        for ts in ts_list]).encode()


def test_restart_fetches_only_what_is_newer(monkeypatch):
    hour = 3_600_000
    cur = 489_000 * hour                      # a realistic "now" in ms
    monkeypatch.setattr(provider.time, "time", lambda: cur / 1000.0)
    monkeypatch.setattr(data.time, "time", lambda: cur / 1000.0)

    calls = []

    def urlopen(req, timeout=None):
        q = parse_qs(urlparse(req.full_url).query)
        calls.append(q)
        limit = int(q["limit"][0])
        if "startTime" in q:                  # incremental forward page (startTime inclusive)
            start = int(q["startTime"][0])
            ts = [start + i * hour for i in range(0, 3)]
            return _Resp(_candle_json([t for t in ts if t + hour <= cur]))
        end = int(q["endTime"][0]) if "endTime" in q else cur - hour  # newest closed bar
        ts = [end - i * hour for i in range(limit)][::-1]
        return _Resp(_candle_json([t for t in ts if t >= 0]))

    monkeypatch.setattr("urllib.request.urlopen", urlopen)

    first = data.load("phoenix", "BTCUSDT", "1h", 50, closed_only=True)
    assert len(first) >= 40
    assert provider._cache_path("BTCUSDT", "1h").exists()
    assert len(calls) >= 1

    calls.clear()
    again = data.load("phoenix", "BTCUSDT", "1h", 50, closed_only=True)
    # nothing newer can have closed yet: the cache answers with no request at all
    assert len(again) == len(first)
    assert calls == []

    cur += 2 * hour                           # two more candles have closed since
    calls.clear()
    second = data.load("phoenix", "BTCUSDT", "1h", 50, closed_only=True)
    # the cache is warm, so the restart asks for one forward page, not the whole history
    assert len(second) == len(first)
    assert len(calls) == 1
    assert "startTime" in calls[0]


# --------------------------------------------------------------- C: poll-loop back-off

def _dash(monkeypatch):
    from dashboard import dashboard, state
    d = dashboard.Live(state.load_config())
    monkeypatch.setattr(d, "publish", lambda *a, **k: None)
    monkeypatch.setattr(d, "snapshot", lambda: {})
    monkeypatch.setattr(d, "_refresh_pair", lambda *a, **k: None)
    monkeypatch.setattr(d, "_price_tick", lambda *a, **k: None)
    return d


def test_poll_backoff_grows_then_resets_on_success(monkeypatch):
    from dashboard import dashboard
    d = _dash(monkeypatch)
    pair = ("phoenix", "BTCUSDT", "1h")

    boom = {"on": True}

    def forming(source, symbol, tf):
        if boom["on"]:
            raise ValueError("Phoenix has rate-limited us until 14:05; not calling it until then")
        return {"ts": 0, "open": 1, "high": 1, "low": 1, "close": 1}

    monkeypatch.setattr(dashboard.data, "forming", forming)

    st = {"fail": 0}
    st = d._poll_pair(pair, st, now=1_000.0)
    assert st["fail"] == 1
    assert st["next_price"] == 1_000.0 + dashboard.POLL_BACKOFF_BASE          # 60s

    # A poll that runs before the back-off is due does no work and must NOT reset the count,
    # otherwise the 2s loop would wipe the escalation and it would never grow past 60s.
    st = d._poll_pair(pair, st, now=1_001.0)
    assert st["fail"] == 1

    st = d._poll_pair(pair, st, now=2_000.0)
    assert st["fail"] == 2
    assert st["next_price"] == 2_000.0 + dashboard.POLL_BACKOFF_BASE * 2      # 120s

    # the wait is capped, never unbounded
    st["fail"] = 20
    st = d._poll_pair(pair, st, now=3_000.0)
    assert st["next_price"] == 3_000.0 + dashboard.POLL_BACKOFF_MAX

    boom["on"] = False                                                       # source recovers
    st = d._poll_pair(pair, st, now=5_000.0)                                 # now past the capped wait
    assert st["fail"] == 0
    # Back to the normal cadence: this pair holds nothing open, so that is the relaxed idle
    # price cadence (adaptive cadence is covered on its own in test_phoenix_poll_budget).
    assert st["next_price"] == 5_000.0 + dashboard.POLL_IDLE_PRICE


def test_new_pairs_start_staggered(monkeypatch):
    from dashboard import dashboard
    monkeypatch.setattr(dashboard.random, "uniform", lambda a, b: (a + b) / 2)
    st = dashboard._staggered(1_000.0)
    assert st["fail"] == 0
    assert 1_000.0 <= st["next_price"] <= 1_000.0 + dashboard.POLL_START_JITTER
    assert st["next_close"] == st["next_price"]
