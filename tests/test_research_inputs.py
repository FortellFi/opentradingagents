"""The new fixed-source inputs (fund_*, news_tone*, crypto_mood) through the one ``inputs.attach``
path, offline. Timing above all: a value known one millisecond after a close is never on it,
cutting the history at any moment changes no earlier candle, and live equals the backtest. Names,
markets and numbers are made up."""
import pytest

from dashboard import inputs, sources, spec
from dashboard.providers import fear_greed, gdelt, polite, sec_13f

H = 3_600_000
DAY = 86_400_000
T0 = 1_767_225_600_000          # 2026-01-01 00:00 UTC


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    inputs._reset()
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", True)
    yield
    inputs._reset()


def daily(n, start=T0):
    return [{"ts": start + i * DAY, "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.0, "volume": 1.0}
            for i in range(n)]


def hourly(n, start=T0):
    return [{"ts": start + i * H, "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.0, "volume": 1.0}
            for i in range(n)]


# ------------------------------------------------------------------ funds

WIN_A = {"id": "2025-09-01_2025-11-30", "start": "2025-09-01", "end": "2025-11-30"}
WIN_B = {"id": "2025-12-01_2026-02-28", "start": "2025-12-01", "end": "2026-02-28"}
CUS = "00000A101"


def _funds_store(first_seen=None):
    sec_13f._save_map({"tickers": {"MADE": [CUS]}, "conflicts": {}, "names": {}, "manual": {},
                       "built_at": 1, "files": []})
    for w, agg in ((WIN_A, [10, 1000, 50_000.0]), (WIN_B, [13, 1200, 61_000.0])):
        sec_13f.save_window({"window": w, "period": sec_13f.primary_period(w),
                             "known_at_ms": sec_13f.known_at_ms(w), "agg": {CUS: agg}, "names": {},
                             "focus": {}, "focus_cusips": {}, "managers": {}, "counts": {}, "late": {}},
                            first_seen_ms=first_seen)


@pytest.fixture
def fund_reader(strategy_factory):
    return strategy_factory(name="fund-tilt", extra_front="inputs: [fund_holders, fund_holders_chg, fund_shares_chg_pct]\n",
                            body="return {'action': 'hold'}")


def test_fund_value_appears_only_from_its_known_time(fund_reader):
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    kb = sec_13f.known_at_ms(WIN_B)
    bar = {"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}
    c = [{"ts": kb - 1 - H, **bar}, {"ts": kb + 1 - H, **bar}]   # closes at kb - 1 ms and kb + 1 ms
    out, rep = inputs.attach(fund_reader, "binance", "MADE", c)
    assert out[0]["fund_holders"] == 10                    # still the September quarter
    assert out[1]["fund_holders"] == 13 and out[1]["fund_holders_chg"] == 3
    assert out[1]["fund_shares_chg_pct"] == 20.0


def test_live_never_uses_a_quarter_before_this_computer_had_it(fund_reader):
    sources.change("sec-13f", on=True)
    kb = sec_13f.known_at_ms(WIN_B)
    _funds_store(first_seen=kb + 5 * DAY)                 # downloaded five days after the rule
    c = daily(10, start=kb)
    back, _ = inputs.attach(fund_reader, "binance", "MADE", c)
    live, _ = inputs.attach(fund_reader, "binance", "MADE", c, live=True)
    assert back[0]["fund_holders"] == 13
    assert live[0]["fund_holders"] is None                 # first-seen also caps September here
    assert live[5]["fund_holders"] == 13
    _, rep = inputs.attach(fund_reader, "binance", "MADE", c, live=True)
    assert "a backtest uses it earlier than live did" in rep["fund_holders"]["state"]


def test_live_picks_the_newest_quarter_not_the_latest_download(fund_reader):
    """An older quarter first seen AFTER a newer one must not win, and age counts from the rule time."""
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    kb = sec_13f.known_at_ms(WIN_B)
    w = sec_13f.load_window(WIN_A["id"])
    w["first_seen_ms"] = kb + 10 * DAY                     # September re-downloaded late
    sec_13f._wpath(WIN_A["id"]).write_text(__import__("json").dumps(w))
    bar = {"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}
    c = [{"ts": kb + 5 * DAY, **bar}, {"ts": kb + 11 * DAY, **bar}]
    live, _ = inputs.attach(fund_reader, "binance", "MADE", c, live=True)
    back, _ = inputs.attach(fund_reader, "binance", "MADE", c)
    assert [x["fund_holders"] for x in live] == [13, 13] == [x["fund_holders"] for x in back]


def test_a_late_download_never_keeps_a_stale_quarter_alive(fund_reader):
    sources.change("sec-13f", on=True)
    kb = sec_13f.known_at_ms(WIN_B)
    _funds_store(first_seen=kb + 100 * DAY)                # downloaded 100 days after the rule
    bar = {"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}
    c = [{"ts": kb + 110 * DAY, **bar}, {"ts": kb + 125 * DAY, **bar}]
    live, _ = inputs.attach(fund_reader, "binance", "MADE", c, live=True)
    assert live[0]["fund_holders"] == 13                   # usable from the download
    assert live[1]["fund_holders"] is None                 # 125 days after the rule time: too old


def test_a_slow_refresh_never_blocks_a_live_read(monkeypatch):
    import threading
    import time as _t
    sources.change("crypto-fng", on=True)
    gate, started = threading.Event(), threading.Event()

    def slow(prev, contact, deadline):
        started.set()
        gate.wait(5)
        return {"matched": True, "partial": False, "rows": [[T0, 50.0, "Neutral", T0]]}
    monkeypatch.setattr(inputs, "_REFRESH_SYNC", False)
    t = threading.Thread(target=inputs.refresh_fixed, args=("cmood", "ALL", slow), daemon=True)
    t.start()
    assert started.wait(2)
    t0 = _t.monotonic()
    per = inputs._crypto_mood_per_close([T0 + 3 * H], live=True, now=None)
    assert _t.monotonic() - t0 < 1.0                      # answered while the read is still running
    assert per["rows"] == [None]
    snap = inputs.refresh_fixed("cmood", "ALL", lambda *a: pytest.fail("no second read alongside"))
    assert "already running" in snap["state"]
    gate.set()
    t.join(5)
    assert inputs.cached_fixed("cmood", "ALL")["payload"]["rows"][0][1] == 50.0


def test_news_read_stops_at_its_deadline(monkeypatch):
    import time as _t
    monkeypatch.setattr(polite, "get", lambda *a, **k: pytest.fail("no request past the deadline"))
    with pytest.raises(polite.SourceError, match="ran out of time"):
        gdelt.fetch_days("Made Up Corp", T0, T0 + 2 * DAY, deadline=_t.monotonic() + 1.0)


def test_live_equals_backtest_when_downloaded_in_time(fund_reader):
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    c = daily(200, start=sec_13f.known_at_ms(WIN_A) - 10 * DAY)
    back, _ = inputs.attach(fund_reader, "binance", "MADE", c)
    live, _ = inputs.attach(fund_reader, "binance", "MADE", c, live=True)
    assert [x["fund_holders"] for x in back] == [x["fund_holders"] for x in live]


def test_cutting_the_history_changes_no_earlier_candle(fund_reader):
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    c = daily(240, start=sec_13f.known_at_ms(WIN_A) - 10 * DAY)
    full, _ = inputs.attach(fund_reader, "binance", "MADE", c)
    for cut in (15, 90, 100, 239):
        part, _ = inputs.attach(fund_reader, "binance", "MADE", c[:cut])
        names = ("fund_holders", "fund_holders_chg", "fund_shares_chg_pct")
        assert [[x[n] for n in names] for x in part] == [[x[n] for n in names] for x in full[:cut]]


def test_an_old_quarter_expires_after_120_days(fund_reader):
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    kb = sec_13f.known_at_ms(WIN_B)
    c = [{"ts": kb + 120 * DAY - DAY, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1},
         {"ts": kb + 120 * DAY, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    out, _ = inputs.attach(fund_reader, "binance", "MADE", c)
    assert out[0]["fund_holders"] == 13 and out[1]["fund_holders"] is None


def test_funds_never_for_crypto(fund_reader):
    sources.change("sec-13f", on=True)
    _funds_store(first_seen=0)
    out, rep = inputs.attach(fund_reader, "binance", "BTCUSDT", daily(3, start=sec_13f.known_at_ms(WIN_B)))
    assert all(x["fund_holders"] is None for x in out) and "not a US stock" in rep["fund_holders"]["state"]


# ------------------------------------------------------------------ news tone

@pytest.fixture
def news_reader(strategy_factory):
    return strategy_factory(name="news-tilt", extra_front='inputs: [news_tone, news_tone_z]\nnews_phrase: "Made Up Corp"\n',
                            body="return {'action': 'hold'}")


def _gdelt_rows(days, start_day, tone=lambda i: 1.0, count=lambda i: 10):
    return [[start_day + i * DAY, tone(i), count(i)] for i in range(days)]


def _fake_gdelt(monkeypatch, rows, calls=None):
    def fake(phrase, start_ms, end_ms, timeout=20.0, now_ms=None, deadline=None):
        if calls is not None:
            calls.append(phrase)
        return [r for r in rows if gdelt.known_at(r[0]) <= (now_ms or 10 ** 15)]
    monkeypatch.setattr(gdelt, "fetch_days", fake)


def test_news_phrase_is_required_and_shown(tmp_path):
    folder = tmp_path / "strategies" / "no-phrase"
    folder.mkdir(parents=True)
    (folder / "strategy.md").write_text("---\nname: no-phrase\nmarkets: [MADE]\ntimeframe: 1d\n"
                                        "inputs: [news_tone]\n---\nx\n")
    meta_errs = spec._validate_news_phrase(None, ["news_tone"], ["MADE"])
    assert meta_errs and "news_phrase" in meta_errs[0]
    assert spec._validate_news_phrase({"MADE": "Made Up Corp"}, ["news_tone"], ["MADE", "OTHR"])
    assert spec._validate_news_phrase("ab", ["news_tone"], ["MADE"])          # too short
    assert spec._validate_news_phrase(None, ["funding"], ["MADE"]) == []
    meta = {"name": "no-phrase", "markets": ["MADE"], "timeframe": "1d", "inputs": ["news_tone"]}
    assert any("news_phrase" in e for e in spec.validate_meta(meta, folder))


def test_a_day_with_no_articles_is_unknown_not_neutral():
    d0 = T0
    rows = [[d0 + i * DAY, -4.0 if i == 6 else 0.0, 0 if i < 6 else 5] for i in range(7)]
    close = gdelt.known_at(d0 + 6 * DAY)
    v = gdelt.values_at(rows, [close])[0]
    assert v["news_tone"] == -4.0                          # six empty days were not averaged in as 0
    empty = [[d0 + i * DAY, 0.0, 0] for i in range(7)]
    assert gdelt.values_at(empty, [close])[0]["news_tone"] is None


def test_tone_is_weighted_by_articles():
    rows = [[T0, 2.0, 30], [T0 + DAY, -2.0, 10]]
    v = gdelt.values_at(rows, [gdelt.known_at(T0 + DAY)])[0]
    assert v["news_tone"] == 1.0


def test_a_day_counts_only_after_it_is_over_plus_the_margin():
    rows = [[T0, 3.0, 10]]
    k = T0 + DAY + gdelt.MARGIN_MS
    assert gdelt.values_at(rows, [k - 1])[0]["news_tone"] is None
    assert gdelt.values_at(rows, [k])[0]["news_tone"] == 3.0


def test_a_half_day_is_never_stored(monkeypatch):
    def fake_get(url, **k):
        mode = "timelinevolraw" if "timelinevolraw" in url else "timelinetone"
        v = 7 if mode == "timelinevolraw" else 1.5
        return (b'{"timeline":[{"series":"x","data":[{"date":"20260101T000000Z","value":%s},'
                b'{"date":"20260102T000000Z","value":%s}]}]}' % (str(v).encode(), str(v).encode()))
    monkeypatch.setattr(polite, "get", fake_get)
    now = T0 + DAY + gdelt.MARGIN_MS + 1                   # 1 Jan complete, 2 Jan not
    rows = gdelt.fetch_days("Made Up Corp", T0, now, now_ms=now)
    assert rows == [[T0, 1.5, 7]]
    merged = gdelt.merge([[T0, 9.9, 1, 1]], [[T0, 1.5, 7]], 5)
    assert merged == [[T0, 9.9, 1, 1]]                      # the first complete read wins


def test_z_score_against_its_own_180_days():
    rows = _gdelt_rows(200, T0, tone=lambda i: 1.0 + (0.1 if i % 2 else -0.1), count=lambda i: 10)
    rows[-1][1] = 5.0
    v = gdelt.values_at(rows, [gdelt.known_at(rows[-1][0])])[0]
    assert v["news_tone_z"] is not None and v["news_tone_z"] > 3
    short = _gdelt_rows(30, T0)
    assert gdelt.values_at(short, [gdelt.known_at(short[-1][0])])[0]["news_tone_z"] is None


def test_news_cut_and_live_equal_backtest(news_reader, monkeypatch):
    sources.change("gdelt", on=True)
    rows = _gdelt_rows(260, T0 - 250 * DAY, tone=lambda i: (i % 7) - 3.0, count=lambda i: 0 if i % 11 == 0 else 4)
    _fake_gdelt(monkeypatch, rows)
    c = hourly(24 * 20, start=T0 - 30 * DAY)
    full, _ = inputs.attach(news_reader, "binance", "MADE", c)
    for cut in (5, 100, 300):
        inputs._reset()
        part, _ = inputs.attach(news_reader, "binance", "MADE", c[:cut])
        assert [x["news_tone"] for x in part] == [x["news_tone"] for x in full[:cut]]
    # live, with every day first seen right when the rule allows it, agrees with the backtest
    stored = inputs.cached_fixed("news", f"MADE-{gdelt.phrase_key('Made Up Corp')}")["payload"]["rows"]
    for r in stored:
        r[3] = gdelt.known_at(r[0])
    assert gdelt.values_at(stored, [x["ts"] + H for x in c], live=True) == \
        gdelt.values_at(stored, [x["ts"] + H for x in c], live=False)


def test_news_off_or_without_a_phrase_makes_no_request(strategy_factory, monkeypatch):
    monkeypatch.setattr(gdelt, "fetch_days", lambda *a, **k: pytest.fail("no request"))
    monkeypatch.setattr(polite, "get", lambda *a, **k: pytest.fail("no request"))
    r = strategy_factory(name="news-off", extra_front='inputs: [news_tone]\nnews_phrase: "Made Up Corp"\n',
                         body="return {'action': 'hold'}")
    out, rep = inputs.attach(r, "binance", "MADE", hourly(5), live=True)
    assert all(x["news_tone"] is None for x in out) and "off" in rep["news_tone"]["state"]
    sources.change("gdelt", on=True)
    r2 = strategy_factory(name="news-nophrase", extra_front='inputs: [news_tone]\nnews_phrase: {TESTUSDT: "Made Up Corp"}\n',
                          body="return {'action': 'hold'}")
    out, rep = inputs.attach(r2, "binance", "MADE", hourly(5), live=True)
    assert all(x["news_tone"] is None for x in out) and "search phrase" in rep["news_tone"]["state"]


def test_gdelt_slow_down_records_a_back_off_and_stops_later_calls(monkeypatch):
    import urllib.error
    from dashboard import ratelimit
    calls = []

    def refuse(req, timeout=0):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 429, "slow", {}, None)
    monkeypatch.setattr(polite._opener, "open", refuse)
    monkeypatch.setattr(gdelt, "_bucket", type("B", (), {"acquire": lambda self, n=1.0: None})())
    with pytest.raises(polite.SourceError, match="slow down"):
        gdelt.fetch_days("Made Up Corp", T0, T0 + 2 * DAY)
    assert ratelimit.blocked_until(gdelt.SOURCE)
    with pytest.raises(polite.SourceError):
        gdelt.fetch_days("Made Up Corp", T0, T0 + 2 * DAY)
    assert len(calls) == 1                                  # the second call never reached the network
    with pytest.raises(polite.SourceError, match="slow down"):
        gdelt.parse_timeline(b"Please limit requests to one every 5 seconds")


def test_gdelt_pace_is_one_request_every_ten_seconds():
    assert gdelt.RATE_PER_SEC <= 0.1 and gdelt.RATE_BURST <= 1.0


def test_the_query_sent_is_the_users_words():
    assert gdelt.query_for("Made Up Corp") == '"Made Up Corp"'
    assert gdelt.query_for("MadeUp") == "MadeUp"
    with pytest.raises(ValueError):
        gdelt.query_for("")


# ------------------------------------------------------------------ crypto mood

@pytest.fixture
def mood_reader(strategy_factory):
    return strategy_factory(name="mood-tilt", extra_front="inputs: [crypto_mood]\n", body="return {'action': 'hold'}")


def test_crypto_mood_parse_timing_and_age():
    body = (b'{"data":[{"value":"40","value_classification":"Fear","timestamp":"%d"},'
            b'{"value":"140","timestamp":"%d"},{"value":"60","value_classification":"Greed","timestamp":"%d"}]}'
            % (T0 // 1000, (T0 + DAY) // 1000, (T0 + DAY) // 1000))
    rows = fear_greed.parse(body)
    assert [r[1] for r in rows] == [40.0, 60.0]
    k = T0 + fear_greed.MARGIN_MS
    assert fear_greed.values_at(rows, [k - 1, k]) == [None, 40.0]
    assert fear_greed.values_at([rows[0]], [T0 + 3 * DAY]) == [None]   # stale


def test_crypto_mood_input_off_makes_no_request_on_carries_attribution(mood_reader, monkeypatch):
    monkeypatch.setattr(fear_greed, "fetch", lambda *a, **k: pytest.fail("no request"))
    out, rep = inputs.attach(mood_reader, "binance", "BTCUSDT", hourly(3), live=True)
    assert all(x["crypto_mood"] is None for x in out)
    sources.change("crypto-fng", on=True)
    rows = [[T0 + i * DAY, float(20 + i), "Fear"] for i in range(5)]
    monkeypatch.setattr(fear_greed, "fetch", lambda *a, **k: rows)
    import time as _t
    monkeypatch.setattr(_t, "time", lambda: (T0 + 10 * DAY) / 1000)
    c = daily(4, start=T0)
    out, rep = inputs.attach(mood_reader, "binance", "BTCUSDT", c)
    # each candle closes 1 h after its day starts (a 1h strategy), before the 2 h margin: it sees the
    # day before, never its own day's value
    assert [x["crypto_mood"] for x in out] == [None, 20.0, 21.0, 22.0]
    assert "alternative.me" in rep["crypto_mood"]["attribution"] and "Bitcoin" in rep["crypto_mood"]["scope"]


# ------------------------------------------------------------------ nothing changes for anyone else

def test_strategies_without_new_inputs_behave_exactly_as_before(strategy_factory, monkeypatch):
    """With every new source on and data stored, a strategy that does not declare the new inputs
    gets the very same candles object, the same signals, and no request is made."""
    for sid in ("sec-13f", "gdelt", "crypto-fng"):
        sources.change(sid, on=True)
    _funds_store(first_seen=0)
    monkeypatch.setattr(polite, "get", lambda *a, **k: pytest.fail("no request"))
    monkeypatch.setattr(polite, "download", lambda *a, **k: pytest.fail("no request"))
    plain = strategy_factory(name="plain-one", body="return {'action': 'long' if candles[-1]['close'] > 9 else 'flat', 'stop': 1.0}")
    c = daily(30)
    out, rep = inputs.attach(plain, "binance", "MADE", c, live=True)
    assert out is c and rep is None
    assert all(set(x) == {"ts", "open", "high", "low", "close", "volume"} for x in out)
    sigs = [plain.generate(c[: i + 1], position="flat") for i in range(len(c))]
    assert all(s["action"] == "long" for s in sigs)
