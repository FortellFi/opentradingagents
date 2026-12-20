"""Phoenix fills the time before a market listed with placeholder candles: one flat price,
no range, zero volume. Those must not reach a backtest or a signal. No network: every HTTP
call is mocked."""
import io
import json as _json
from urllib.parse import parse_qs, urlparse

import pytest

from dashboard import data, ratelimit
from dashboard.providers import phoenix as provider

DAY = 86_400_000


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def fresh():
    ratelimit.clear("phoenix")
    provider._backoff_step = 0
    yield
    ratelimit.clear("phoenix")
    provider._backoff_step = 0


def _c(ts, o, h, l, c, v):
    return {"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": v}


def _pad(ts):
    return _c(ts, 1.1229, 1.1229, 1.1229, 1.1229, 0.0)


def _real(ts, px=1.07):
    return _c(ts, px, px + 0.004, px - 0.004, px + 0.001, 5_000.0)


def test_leading_placeholders_are_dropped():
    seq = [_pad(i * DAY) for i in range(5)] + [_real(i * DAY) for i in range(5, 8)]
    out = provider._drop_prelisting(seq)
    assert [c["ts"] for c in out] == [5 * DAY, 6 * DAY, 7 * DAY]


def test_a_quiet_candle_after_the_listing_is_kept():
    # A flat, volume-less candle later in the history is real (a quiet hour), not padding:
    # dropping it would leave a gap in the series.
    seq = [_pad(0), _real(DAY), _pad(2 * DAY), _real(3 * DAY)]
    out = provider._drop_prelisting(seq)
    assert [c["ts"] for c in out] == [DAY, 2 * DAY, 3 * DAY]


def test_a_market_with_no_real_candles_yet_returns_nothing():
    assert provider._drop_prelisting([_pad(i * DAY) for i in range(4)]) == []


def test_nothing_is_dropped_when_there_is_no_padding():
    seq = [_real(i * DAY) for i in range(4)]
    assert provider._drop_prelisting(seq) == seq


def _wire(ts, padded_before):
    rows = []
    for t in ts:
        c = _pad(t) if t < padded_before else _real(t)
        rows.append({"time": c["ts"], "open": c["open"], "high": c["high"], "low": c["low"],
                     "close": c["close"], "volume": c["volume"]})
    return _json.dumps(rows).encode()


def test_load_starts_at_the_listing_and_the_warm_cache_stays_one_request(monkeypatch):
    cur = 20_000 * DAY
    listing = cur - 30 * DAY
    monkeypatch.setattr(provider.time, "time", lambda: cur / 1000.0)
    monkeypatch.setattr(data.time, "time", lambda: cur / 1000.0)
    calls = []

    def urlopen(req, timeout=None):
        q = parse_qs(urlparse(req.full_url).query)
        calls.append(q)
        limit = int(q["limit"][0])
        if "startTime" in q:
            start = int(q["startTime"][0])
            ts = [t for t in (start + i * DAY for i in range(3)) if t + DAY <= cur]
            return _Resp(_wire(ts, listing))
        end = int(q["endTime"][0]) if "endTime" in q else cur - DAY
        ts = [end - i * DAY for i in range(limit)][::-1]
        return _Resp(_wire(ts, listing))

    monkeypatch.setattr("urllib.request.urlopen", urlopen)

    first = data.load("phoenix", "EURUSD", "1d", 200, closed_only=True)
    assert first, "the real candles after the listing are returned"
    assert first[0]["ts"] >= listing
    assert all(c["volume"] > 0 for c in first)

    # The cache keeps Phoenix's raw answer, placeholders and all, so a warm read must drop the
    # pre-listing run again and match the cold read exactly. Nothing newer can have closed
    # here, so the poll budget (test_phoenix_poll_budget) answers from disk with no request.
    calls.clear()
    second = data.load("phoenix", "EURUSD", "1d", 200, closed_only=True)
    assert [c["ts"] for c in second] == [c["ts"] for c in first]
    assert all(c["volume"] > 0 for c in second), "the warm read drops placeholders too"
    assert calls == []
