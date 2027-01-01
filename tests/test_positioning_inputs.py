"""CFTC positioning as a fixed-source strategy input (spec_net_pct, spec_net_pct_rank) through the
one ``inputs.attach`` path. Offline: the CFTC provider is faked. The look-ahead test fails if a
report's Tuesday date, rather than its published known-at time, were used. Markets here are real
commodity symbols; the values are made up."""
import pytest

from dashboard import inputs, sources

H = 3_600_000
DAY = 86_400_000
WEEK = 7 * DAY
T0 = 1_700_006_400_000


def hourly(n, start=T0):
    return [{"ts": start + i * H, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0,
             "volume": 1.0} for i in range(n)]


@pytest.fixture(autouse=True)
def fresh():
    inputs._reset()
    yield
    inputs._reset()


@pytest.fixture
def reader(strategy_factory):
    return strategy_factory(
        name="spec-tilt", extra_front="inputs: [spec_net_pct, spec_net_pct_rank]\n",
        body="p = candles[-1].get('spec_net_pct')\n    "
             "if p is not None and p > 0:\n        "
             "return {'action': 'long', 'stop': candles[-1]['close'] * 0.95, 'reason': 'specs long'}\n    "
             "return {'action': 'flat', 'reason': 'not net long'}")


def _fake_series(monkeypatch, rows, matched=True):
    from dashboard.providers import cftc

    import datetime as _dt

    def fake(symbol, timeout=20.0):
        return {"symbol": symbol.upper(), "matched": matched, "code": "088691", "label": "COMEX gold",
                "rows": [{"known_at_ms": k, "net_pct": v, "net": v * 10, "oi": 1000,
                          "report_date": _dt.datetime.fromtimestamp(k / 1000, _dt.timezone.utc)
                          .date().isoformat()}
                         for k, v in rows], "says": ""}
    monkeypatch.setattr(cftc, "report_series", fake)


def test_source_off_is_unknown_everywhere_and_no_request(reader, monkeypatch):
    from dashboard.providers import cftc
    monkeypatch.setattr(cftc, "report_series",
                        lambda *a, **k: pytest.fail("no CFTC request when the source is off"))
    out, rep = inputs.attach(reader, "binance", "GOLD", hourly(20), live=True)
    assert all(x["spec_net_pct"] is None and x["spec_net_pct_rank"] is None for x in out)
    assert "off" in rep["spec_net_pct"]["state"]


def test_unmapped_market_is_unknown(reader, monkeypatch):
    sources.change("cftc", on=True)
    _fake_series(monkeypatch, rows=[], matched=False)
    out, _ = inputs.attach(reader, "binance", "AAPL", hourly(20))
    assert all(x["spec_net_pct"] is None for x in out)


def test_a_report_known_one_ms_after_the_close_never_appears(reader, monkeypatch):
    sources.change("cftc", on=True)
    c = hourly(20)
    known = c[10]["ts"] + H + 1               # known one ms after candle 10's close
    _fake_series(monkeypatch, rows=[(known, 25.0)])
    out, _ = inputs.attach(reader, "binance", "GOLD", c)
    assert out[10]["spec_net_pct"] is None    # not yet published at candle 10's close
    assert out[11]["spec_net_pct"] == 25.0    # known by candle 11


def test_net_pct_and_three_year_rank_over_known_reports(reader, monkeypatch):
    sources.change("cftc", on=True)
    n_weeks = 12
    rows = [(T0 + i * WEEK + H, float(10 * (i + 1))) for i in range(n_weeks)]   # 10,20,...,120
    _fake_series(monkeypatch, rows)
    # end a day after the last report, so its value is still current (a report stands about a week)
    candles = hourly((n_weeks - 1) * 24 * 7 + 24, start=T0)
    out, rep = inputs.attach(reader, "binance", "GOLD", candles)
    last = out[-1]
    assert last["spec_net_pct"] == 120.0                   # the latest known report
    assert last["spec_net_pct_rank"] == 100.0              # the highest in its own 3-year range
    assert rep["spec_net_pct"]["known_bars"] > 0


def test_live_never_trusts_a_report_before_first_seen(reader, monkeypatch):
    sources.change("cftc", on=True)
    rows = [(T0 + H, 25.0)]                               # a report whose rule-known time is long ago
    _fake_series(monkeypatch, rows)
    c = hourly(20, start=T0)
    # backtest trusts the rule's release time: the report shows
    outb, _ = inputs.attach(reader, "binance", "GOLD", c, now=(T0 + 20 * H) / 1000)
    assert outb[-1]["spec_net_pct"] == 25.0
    inputs._reset()
    _fake_series(monkeypatch, rows)
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    # live, fetched only now (years after the candles): first-seen is now, so the report is not yet
    # usable for these earlier closes, even though its rule-known time is in the past
    out, _ = inputs.attach(reader, "binance", "GOLD", c, live=True, now=(T0 + 10 * 365 * DAY) / 1000)
    assert all(x["spec_net_pct"] is None for x in out)


def test_a_stale_cache_opens_no_new_position(reader, monkeypatch):
    sources.change("cftc", on=True)
    rows = [(T0 + i * WEEK + H, float(10 * (i + 1))) for i in range(12)]
    _fake_series(monkeypatch, rows)
    old_now = (T0 + 12 * WEEK) / 1000
    inputs.attach(reader, "binance", "GOLD", hourly(12 * 24 * 7, start=T0), now=old_now)  # backtest primes
    from dashboard.providers import cftc
    monkeypatch.setattr(cftc, "report_series",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("CFTC down")))
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    later = T0 + 10 * 365 * DAY
    out, _ = inputs.attach(reader, "binance", "GOLD", hourly(5, start=later),
                           live=True, now=later / 1000 + 10)
    assert all(x["spec_net_pct"] is None for x in out)     # stale: no value, no new position
