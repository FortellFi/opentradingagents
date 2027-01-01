"""Insider buying as a fixed-source strategy input (insider_buy_usd, insider_buyers) through the one
``inputs.attach`` path. Offline: the SEC provider is faked. The look-ahead tests fail if the trade
date, rather than the filing's acceptance time, were used as known_at. Companies are invented."""
import pytest

from dashboard import backtest, inputs, sources

H = 3_600_000
T0 = 1_700_006_400_000


def hourly(n, start=T0):
    return [{"ts": start + i * H, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0,
             "volume": 1.0} for i in range(n)]


OLD = T0 - 400 * inputs.DAY    # filings read far enough back that every window is covered


def close(c):
    return c["ts"] + H


@pytest.fixture(autouse=True)
def fresh():
    inputs._reset()
    yield
    inputs._reset()


@pytest.fixture
def reader(strategy_factory):
    """Long when at least two insiders bought in the window; flat otherwise."""
    return strategy_factory(
        name="insider-cluster", extra_front="inputs: [insider_buy_usd, insider_buyers]\n",
        body="b = candles[-1].get('insider_buyers')\n    "
             "if b is not None and b >= 2:\n        "
             "return {'action': 'long', 'stop': candles[-1]['close'] * 0.95, 'reason': 'insiders buying'}\n    "
             "return {'action': 'flat', 'reason': 'no cluster'}")


def _on():
    sources.change("sec-insiders", on=True, contact="you@example.com")


def _fake_events(monkeypatch, buys, coverage_start_ms, matched=True):
    from dashboard.providers import sec_form4

    def fake(symbol, contact, cli=False, **kw):
        return {"symbol": symbol.upper(), "matched": matched, "cik": "0000111111",
                "buys": buys, "sells": [], "coverage_start_ms": coverage_start_ms,
                "accessions": {}, "partial": False, "says": ""}
    monkeypatch.setattr(sec_form4, "purchase_events", fake)


def test_source_off_means_every_candle_unknown_and_no_request(reader, monkeypatch):
    from dashboard.providers import sec_form4
    monkeypatch.setattr(sec_form4, "purchase_events",
                        lambda *a, **k: pytest.fail("no SEC request when the source is off"))
    c = hourly(30)
    out, rep = inputs.attach(reader, "binance", "ZEPH", c, live=True)
    assert all(x["insider_buy_usd"] is None and x["insider_buyers"] is None for x in out)
    assert rep["insider_buyers"]["known_bars"] == 0 and "off" in rep["insider_buyers"]["state"]
    assert reader.generate(out, "flat")["action"] in ("flat", "hold")   # never a new long on unknown


def test_a_filing_known_one_ms_after_the_close_never_appears(reader, monkeypatch):
    _on()
    c = hourly(20)
    # two insiders, each disclosed one millisecond after candle 10's close: unknown at 10, known at 11
    buys = [{"known_at_ms": close(c[10]) + 1, "usd": 5000.0, "owners": ["111"]},
            {"known_at_ms": close(c[10]) + 1, "usd": 7000.0, "owners": ["222"]}]
    _fake_events(monkeypatch, buys, coverage_start_ms=OLD)
    out, _ = inputs.attach(reader, "binance", "ZEPH", c)
    assert out[10]["insider_buyers"] == 0 and out[10]["insider_buy_usd"] == 0.0
    assert out[11]["insider_buyers"] == 2 and out[11]["insider_buy_usd"] == 12000.0


def test_look_ahead_the_trade_date_is_never_used_as_known_at(reader, monkeypatch):
    # The purchase was TRADED long before candle 0, but only DISCLOSED after candle 15's close. If
    # the trade date leaked as known_at, it would show from candle 0. It must show only from 16.
    _on()
    c = hourly(80)
    buys = [{"known_at_ms": close(c[60]) + 1000, "usd": 9000.0, "owners": ["111"]},
            {"known_at_ms": close(c[60]) + 1000, "usd": 1000.0, "owners": ["222"]}]
    _fake_events(monkeypatch, buys, coverage_start_ms=OLD)   # coverage well before the trade
    out, _ = inputs.attach(reader, "binance", "ZEPH", c)
    assert all(out[i]["insider_buyers"] == 0 for i in range(61))      # nothing before disclosure
    assert out[61]["insider_buyers"] == 2
    res = backtest.run(reader, out, oos_fraction=0.0, wf_blocks=0)
    assert res["trades"] and min(t["entry_ts"] for t in res["trades"]) > c[60]["ts"]


def test_before_coverage_is_unknown_within_coverage_zero_is_real(reader, monkeypatch):
    _on()
    c = hourly(20)
    _fake_events(monkeypatch, buys=[], coverage_start_ms=close(c[8]) - inputs.INSIDER_WINDOW_MS)
    out, rep = inputs.attach(reader, "binance", "ZEPH", c)
    assert out[7]["insider_buyers"] is None                            # before coverage: unknown
    assert out[8]["insider_buyers"] == 0 and out[8]["insider_buy_usd"] == 0.0   # examined, truly none
    assert rep["insider_buyers"]["first_known_ts"] == c[8]["ts"]


def test_a_window_reaching_before_the_oldest_filing_read_is_unknown_on_a_complete_read_too(reader, monkeypatch):
    """The list of recent filings starts somewhere: purchases before it were never read, so a sum
    over a window that reaches there could be short. It is unknown, not a smaller number."""
    _on()
    c = hourly(24 * 95)
    buys = [{"known_at_ms": close(c[0]), "usd": 1000.0, "owners": ["111"]}]
    _fake_events(monkeypatch, buys, coverage_start_ms=T0)
    out, _ = inputs.attach(reader, "binance", "ZEPH", c)
    assert out[1]["insider_buyers"] is None and out[24 * 80]["insider_buy_usd"] is None
    assert out[24 * 92]["insider_buyers"] == 0


def test_window_decays_as_old_purchases_age_out(reader, monkeypatch):
    _on()
    c = hourly(24 * 100, start=T0)        # 100 days of hourly candles
    buys = [{"known_at_ms": close(c[0]), "usd": 1000.0, "owners": ["111"]},
            {"known_at_ms": close(c[0]), "usd": 1000.0, "owners": ["222"]}]
    _fake_events(monkeypatch, buys, coverage_start_ms=OLD)
    out, _ = inputs.attach(reader, "binance", "ZEPH", c)
    assert out[1]["insider_buyers"] == 2                               # just after disclosure
    # 90 days later the purchases have aged out of the trailing window
    assert out[24 * 91]["insider_buyers"] == 0 and out[24 * 91]["insider_buy_usd"] == 0.0


def test_a_backtest_read_failure_is_a_plain_error_but_live_keeps_cache(reader, monkeypatch):
    _on()
    from dashboard.providers import sec_form4
    monkeypatch.setattr(sec_form4, "purchase_events",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("SEC is down")))
    with pytest.raises(inputs.InputsError, match="could not be read: SEC is down"):
        inputs.attach(reader, "binance", "ZEPH", hourly(10))
    # live with nothing cached: no crash, all unknown
    out, rep = inputs.attach(reader, "binance", "ZEPH", hourly(10), live=True)
    assert all(x["insider_buyers"] is None for x in out)


# ---------------------------------------------------------- hardening: never block, never fail open

def test_live_never_fetches_inline(reader, monkeypatch):
    import threading
    from dashboard.providers import sec_form4
    _on()
    gate, started = threading.Event(), threading.Event()

    def slow(symbol, contact, **kw):
        started.set()
        gate.wait(2)                                  # hold the "network" open
        return {"matched": True, "buys": [], "coverage_start_ms": T0, "accessions": {}, "partial": False}
    monkeypatch.setattr(sec_form4, "purchase_events", slow)
    out, _ = inputs.attach(reader, "binance", "ZEPH", hourly(10), live=True, now=1000.0)
    assert all(x["insider_buyers"] is None for x in out)   # returned at once, fetch still blocked
    assert started.wait(2)                                 # a background refresh did start
    gate.set()


def test_backoff_holds_even_when_nothing_is_cached(reader, monkeypatch):
    from dashboard.providers import sec_form4
    _on()
    calls = {"n": 0}

    def boom(symbol, contact, **kw):
        calls["n"] += 1
        raise ValueError("SEC down")
    monkeypatch.setattr(sec_form4, "purchase_events", boom)
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)     # run the refresh inline, deterministically
    c = hourly(10)
    inputs.attach(reader, "binance", "ZEPH", c, live=True, now=1000.0)
    assert calls["n"] == 1
    inputs.attach(reader, "binance", "ZEPH", c, live=True, now=1010.0)   # within the back-off
    assert calls["n"] == 1                                               # no second fetch
    inputs.attach(reader, "binance", "ZEPH", c, live=True, now=1000.0 + inputs.FIXED_RETRY_S + 1)
    assert calls["n"] == 2


def test_a_partial_read_is_none_until_it_completes(reader, monkeypatch):
    from dashboard.providers import sec_form4
    _on()
    H = inputs.HOUR
    calls = {"n": 0}
    buys = [{"known_at_ms": T0 + 2 * H, "usd": 5000.0, "owners": ["111"]},
            {"known_at_ms": T0 + 2 * H, "usd": 5000.0, "owners": ["222"]}]

    def fake(symbol, contact, cli=False, **kw):
        calls["n"] += 1
        return {"symbol": symbol.upper(), "matched": True, "cik": "0000111111", "buys": buys,
                # the first read stops before the older filings; the next one reads them all
                "sells": [], "coverage_start_ms": T0 if calls["n"] == 1 else OLD, "accessions": {"a": {}},
                "partial": calls["n"] == 1, "says": ""}       # first read stops short, next completes
    monkeypatch.setattr(sec_form4, "purchase_events", fake)
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    c = hourly(10)
    t = T0 / 1000 + 100
    out, rep = inputs.attach(reader, "binance", "ZEPH", c, live=True, now=t)
    assert all(x["insider_buyers"] is None for x in out)          # partial: nothing trusted yet
    assert "loading" in (rep["insider_buyers"]["state"] or "")
    # a partial read did not advance the good-read time, so it keeps retrying; the next run completes
    inputs.attach(reader, "binance", "ZEPH", c, live=True, now=t + inputs.FIXED_RETRY_S + 1)  # completes
    out3, _ = inputs.attach(reader, "binance", "ZEPH", c, live=True, now=t + inputs.FIXED_RETRY_S + 2)
    assert any(x["insider_buyers"] == 2 for x in out3)            # values appear once complete


def test_a_partial_read_near_coverage_is_none_for_uncovered_windows(reader, monkeypatch):
    from dashboard.providers import sec_form4
    _on()
    H = inputs.HOUR
    # a complete read set a good time 95 days of candles back; a later partial refresh keeps that
    # time but its oldest read filing is recent, so windows that reach before it must be None.
    span = inputs.INSIDER_WINDOW_MS + 5 * inputs.DAY
    cov_partial = T0 + span - 10 * inputs.DAY                     # oldest filing we read, recent
    buys = [{"known_at_ms": T0 + span - 2 * inputs.DAY, "usd": 4000.0, "owners": ["111"]},
            {"known_at_ms": T0 + span - 2 * inputs.DAY, "usd": 4000.0, "owners": ["222"]}]

    def fake(symbol, contact, cli=False, **kw):
        return {"symbol": symbol.upper(), "matched": True, "cik": "0000111111", "buys": buys,
                "sells": [], "coverage_start_ms": cov_partial, "accessions": {}, "partial": True,
                "says": ""}
    monkeypatch.setattr(sec_form4, "purchase_events", fake)
    n = int(span / H) + 48
    c = hourly(n, start=T0)
    # prime a complete read so there is a good-read time within staleness, then force a partial refresh
    good = {"symbol": "ZEPH", "matched": True, "cik": "0000111111", "buys": buys, "sells": [],
            "coverage_start_ms": T0, "accessions": {}, "partial": False, "says": ""}
    monkeypatch.setattr(sec_form4, "purchase_events", lambda *a, **k: good)
    base = (T0 + span) / 1000 + 100
    inputs.attach(reader, "binance", "ZEPH", c, now=base)        # backtest primes a complete read
    monkeypatch.setattr(sec_form4, "purchase_events", fake)      # now only partial is available
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    # past the freshness window (so a refresh runs) but within the staleness limit
    inputs.attach(reader, "binance", "ZEPH", c, live=True, now=base + inputs.FIXED_FRESH_S + 10)
    out, _ = inputs.attach(reader, "binance", "ZEPH", c, live=True, now=base + inputs.FIXED_FRESH_S + 11)
    # the last close, whose trailing 90 days reach before the oldest read filing, is None on partial
    assert out[-1]["insider_buyers"] is None


def test_a_stale_cache_opens_no_new_position(reader, monkeypatch):
    from dashboard.providers import sec_form4
    _on()
    buys = [{"known_at_ms": T0 + 2 * inputs.HOUR, "usd": 5000.0, "owners": ["111"]},
            {"known_at_ms": T0 + 2 * inputs.HOUR, "usd": 5000.0, "owners": ["222"]}]
    _fake_events(monkeypatch, buys, coverage_start_ms=OLD)
    old_now = T0 / 1000 + 100                             # a good read, long ago
    inputs.attach(reader, "binance", "ZEPH", hourly(10), now=old_now)   # backtest primes the cache
    # years later, with the refresh failing so the last good read stays old
    monkeypatch.setattr(sec_form4, "purchase_events",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("down")))
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    later = T0 + 10 * 365 * inputs.DAY
    out, _ = inputs.attach(reader, "binance", "ZEPH", hourly(5, start=later),
                           live=True, now=later / 1000 + 10)
    assert all(x["insider_buyers"] is None for x in out)  # stale cache: no value, no new position
