"""The Phoenix poll-budget work: one mark read shared across timeframes, the forming candle
built locally and reseeded only at a new period, the shared token bucket that never bursts
over budget, and the adaptive price cadence. No network: every HTTP call is mocked."""
import io

import pytest

from dashboard import dashboard, reqbudget, state
from dashboard.providers import phoenix as provider

HOUR_S = 3_600_000 // 1000
ALIGNED = 489_000 * HOUR_S          # a "now" (seconds) aligned to the hour and to 4h


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _mark_body(price):
    return ('{"markPrice":{"price":"%s"}}' % price).encode()


# --------------------------------------------------------------- mark sharing across timeframes

def test_one_mark_read_serves_every_timeframe(monkeypatch):
    monkeypatch.setattr(provider.time, "time", lambda: float(ALIGNED))
    marks, candle_calls = [], []

    def urlopen(req, timeout=None):
        if "mark-price" in req.full_url:
            marks.append(req.full_url)
            return _Resp(_mark_body(3000))
        candle_calls.append(req.full_url)
        return _Resp(b"[]")                 # no closed 1m candles yet this period

    monkeypatch.setattr("urllib.request.urlopen", urlopen)

    f1 = provider.forming("ETHUSDT", "1h")
    f4 = provider.forming("ETHUSDT", "4h")

    assert f1["close"] == 3000.0 and f4["close"] == 3000.0
    assert len(marks) == 1                  # the second timeframe reused the shared mark
    assert len(candle_calls) == 2           # but each timeframe seeds its own 1m window once


# --------------------------------------------------- forming built locally, reseeds at a new period

def test_forming_tracks_mark_in_memory_and_reseeds_next_period(monkeypatch):
    clock = {"s": float(ALIGNED)}
    price = {"p": 3000}
    monkeypatch.setattr(provider.time, "time", lambda: clock["s"])
    candle_calls = []

    def urlopen(req, timeout=None):
        if "mark-price" in req.full_url:
            return _Resp(_mark_body(price["p"]))
        candle_calls.append(req.full_url)
        return _Resp(b"[]")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)

    def poll():                              # a fresh poll cycle: TTL has expired, mark re-read
        provider._mark_cache.clear()
        return provider.forming("ETHUSDT", "1h")

    f = poll()
    assert (f["open"], f["high"], f["low"], f["close"]) == (3000.0, 3000.0, 3000.0, 3000.0)
    assert len(candle_calls) == 1            # seeded from 1m candles once

    price["p"] = 3100                        # price ticks up within the same period
    f = poll()
    assert f["open"] == 3000.0 and f["high"] == 3100.0 and f["close"] == 3100.0

    price["p"] = 2900                        # and down
    f = poll()
    assert f["low"] == 2900.0 and f["high"] == 3100.0 and f["close"] == 2900.0
    assert len(candle_calls) == 1            # still only the first seed: no 1m fetch mid-period

    clock["s"] += HOUR_S                      # a new 1h period begins
    price["p"] = 2950
    f = poll()
    assert f["ts"] == (489_000 + 1) * 3_600_000
    assert f["high"] == 2950.0 and f["low"] == 2950.0      # reseeded fresh, high/low reset
    assert len(candle_calls) == 2            # the 1m seed fetch runs again at the new period


# --------------------------------------------------------------- the shared token bucket

def test_token_bucket_bursts_to_capacity_then_paces(monkeypatch):
    clock = {"t": 0.0}
    slept = []

    def sleep(s):
        slept.append(s)
        clock["t"] += s                      # a slept call advances the (fake) clock

    b = reqbudget.TokenBucket(rate_per_sec=2.0, capacity=3,
                              clock=lambda: clock["t"], sleep=sleep)
    for _ in range(3):                       # the burst capacity is free
        b.acquire()
    assert slept == []
    b.acquire()                              # the next needs 1 token at 2/s -> 0.5s wait
    assert slept == pytest.approx([0.5])


def test_token_bucket_never_exceeds_budget_over_a_window():
    clock = {"t": 0.0}

    def sleep(s):
        clock["t"] += s

    b = reqbudget.TokenBucket(rate_per_sec=2.0, capacity=3,
                              clock=lambda: clock["t"], sleep=sleep)
    n = 25
    for _ in range(n):
        b.acquire()
    elapsed = clock["t"]
    # calls allowed in a window never exceed the initial burst plus what refilled meanwhile
    assert n <= 3 + 2.0 * elapsed + 1e-9
    assert elapsed == pytest.approx((n - 3) / 2.0)        # paced exactly at the budget


def test_request_counter_reports_per_minute():
    now = {"t": 1000.0}
    c = reqbudget.RequestCounter(window=60.0, clock=lambda: now["t"])
    assert c.per_minute() == 0.0
    for _ in range(5):
        c.record()
    assert c.per_minute() == 5.0
    now["t"] += 120.0                        # all five fall outside the 60s window
    assert c.per_minute() == 0.0


def test_fetch_counts_toward_requests_per_minute(monkeypatch):
    monkeypatch.setattr(provider.time, "time", lambda: float(ALIGNED))
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: _Resp(_mark_body(100)))
    assert provider.requests_per_minute() == 0.0
    provider.mark("ETHUSDT")
    provider.mark("ETHUSDT")
    assert provider.requests_per_minute() == 2.0


# --------------------------------------------------------------- adaptive price cadence

def _dash(monkeypatch):
    d = dashboard.Live(state.load_config())
    monkeypatch.setattr(d, "publish", lambda *a, **k: None)
    monkeypatch.setattr(d, "snapshot", lambda: {})
    monkeypatch.setattr(d, "_refresh_pair", lambda *a, **k: None)
    monkeypatch.setattr(d, "_price_tick", lambda *a, **k: None)
    monkeypatch.setattr(dashboard.data, "forming",
                        lambda *a, **k: {"ts": 0, "open": 1, "high": 1, "low": 1, "close": 1})
    return d


def test_cadence_is_tight_when_open_and_relaxed_when_idle(monkeypatch):
    d = _dash(monkeypatch)
    pair = ("phoenix", "ETHUSDT", "1h")
    tf_s = dashboard.data.timeframe_ms("1h") / 1000
    tight = max(15.0, min(tf_s / 20, 60.0))

    monkeypatch.setattr(d, "_pair_has_open", lambda *a: True)
    st = d._poll_pair(pair, {"fail": 0}, now=1_000.0)
    assert st["next_price"] == 1_000.0 + tight

    monkeypatch.setattr(d, "_pair_has_open", lambda *a: False)
    st = d._poll_pair(pair, {"fail": 0}, now=2_000.0)
    assert st["next_price"] == 2_000.0 + dashboard.POLL_IDLE_PRICE


def test_pair_has_open_sees_a_paper_open_trade(monkeypatch):
    d = _dash(monkeypatch)
    monkeypatch.setattr(d, "_ids_for", lambda s, sym, tf: ["s:ETHUSDT"])
    assert d._pair_has_open("phoenix", "ETHUSDT", "1h") is False
    d.items["s:ETHUSDT"] = {"id": "s:ETHUSDT", "symbol": "ETHUSDT",
                            "timeframe": "1h", "open_trade": {"side": "long"}}
    assert d._pair_has_open("phoenix", "ETHUSDT", "1h") is True


def test_current_cache_answers_without_a_request(tmp_path, monkeypatch):
    """A cache whose newest closed candle is the latest that can exist makes no request."""
    import time as _t
    from dashboard import state
    from dashboard.providers import phoenix
    monkeypatch.setattr(state, "home", lambda: tmp_path)
    tf_ms = 3_600_000
    now_ms = int(_t.time() * 1000)
    last_closed = now_ms - now_ms % tf_ms - tf_ms          # the candle that closed most recently
    rows = [{"ts": last_closed - i * tf_ms, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0,
             "volume": 5.0} for i in range(50)][::-1]
    phoenix._write_cache(phoenix._cache_path("BTC", "1h"), rows, tf_ms)
    calls = []
    monkeypatch.setattr(phoenix, "_get", lambda *a, **k: calls.append(a) or [])
    got = phoenix.candles("BTC", "1h", 40)
    assert len(got) == 40 and got[-1]["ts"] == last_closed
    assert calls == []
