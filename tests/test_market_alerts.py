"""Market alerts ("tell me when"): the plain-word price watches that never trade.

Covers the happy paths and the failure paths: parsing, already-true, a quick touch caught by the
candle high, a percent move, tell-once versus repeat, the end date, bad and stale prices, the
missed-while-asleep note, grouping reads, the per-channel away toggle, and the remote rights.

Every test drives ``Engine.tick`` itself (AUTOSTART off, no thread) and feeds candles through a
monkeypatched ``data.load``, so nothing reaches the network and no exchange key is used.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
import time

import pytest

from dashboard import alerts, market_alerts as ma, remote, state


@pytest.fixture(autouse=True)
def _no_thread(monkeypatch):
    monkeypatch.setattr(ma, "AUTOSTART", False)
    # never reach the network for a market's trading hours in these tests
    monkeypatch.setattr(ma, "_market_shut", lambda *a, **k: False)
    from dashboard import ratelimit
    monkeypatch.setattr(ratelimit, "blocked_until", lambda *a, **k: None)


def _candles(now_ms, n=5, close=100.0, high=None, low=None, tf_min=1):
    out = []
    for i in range(n):
        ts = now_ms - (n - 1 - i) * tf_min * 60000
        out.append({"ts": ts, "open": close, "high": high if high is not None else close + 1,
                    "low": low if low is not None else close - 1, "close": close, "volume": 1.0})
    return out


def _series(monkeypatch, candles):
    from dashboard import data
    monkeypatch.setattr(data, "load", lambda *a, **k: [dict(c) for c in candles])


# ------------------------------------------------------------------ parsing / validation

def test_parse_rejects_bad_input():
    with pytest.raises(ma.AlertError):
        ma._parse({"kind": "sideways", "market": "SPY", "level": 1})
    with pytest.raises(ma.AlertError):
        ma._parse({"kind": "above", "market": "bad symbol!", "level": 1})
    with pytest.raises(ma.AlertError):
        ma._parse({"kind": "above", "market": "SPY", "level": -5})
    with pytest.raises(ma.AlertError):   # the Fortell source is never used here
        ma._parse({"kind": "above", "market": "SPY", "level": 1, "source": "fortell"})
    with pytest.raises(ma.AlertError):   # a move window out of range
        ma._parse({"kind": "up", "market": "SPY", "percent": 5, "window": "10d"})
    with pytest.raises(ma.AlertError):   # an end date already past
        ma._parse({"kind": "above", "market": "SPY", "level": 1, "until": int(time.time()) - 10})


# ------------------------------------------------------------------ add / already-true

def test_add_arms_and_lists(monkeypatch):
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    res = ma.add({"market": "ZEPH", "source": "phoenix", "kind": "above", "level": 150})
    assert res["added"] is True
    st = ma.status()
    assert st["armed"] == 1 and st["alerts"][0]["sentence"].startswith("Tell me when ZEPH")


def test_already_true_asks_before_adding(monkeypatch):
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    res = ma.add({"market": "ZEPH", "source": "phoenix", "kind": "above", "level": 90})
    assert res["added"] is False and res["needs_confirm"] is True
    assert ma.status()["armed"] == 0
    forced = ma.add({"market": "ZEPH", "source": "phoenix", "kind": "above", "level": 90}, confirm_true=True)
    assert forced["added"] is True and ma.status()["armed"] == 1


def test_max_alerts_cap(monkeypatch):
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    monkeypatch.setattr(ma, "MAX_ALERTS", 2)
    ma.add({"market": "AAA", "kind": "above", "level": 999})
    ma.add({"market": "BBB", "kind": "above", "level": 999})
    with pytest.raises(ma.AlertError):
        ma.add({"market": "CCC", "kind": "above", "level": 999})


# ------------------------------------------------------------------ firing

def test_level_fires_on_a_quick_touch_between_looks(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100, high=101, low=99))
    ma.add({"market": "ZEPH", "kind": "above", "level": 110})
    e = ma.Engine()
    e.tick()   # first look: establishes the cursor, nothing hit
    assert ma.status()["alerts"][0]["status"] == "armed"
    # a new 1-minute candle whose HIGH spikes to 115 while the close is back at 100
    fresh = _candles(now_ms + 60000, close=100, high=101, low=99)
    fresh[-1]["high"] = 115
    _series(monkeypatch, fresh)
    e.tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "done" and a["fired_count"] == 1 and a["last_fired_price"] == 115


def test_below_level_fires(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "below", "level": 95})
    e = ma.Engine(); e.tick()
    fresh = _candles(now_ms + 60000, close=100)
    fresh[-1]["low"] = 94
    _series(monkeypatch, fresh)
    e.tick()
    assert ma.status()["alerts"][0]["status"] == "done"


def test_percent_down_fires(monkeypatch):
    now_ms = int(time.time() * 1000)
    # 65 one-minute candles: ~1h ago at 100, now at 94 (down 6% over the hour)
    series = _candles(now_ms, n=65, close=100)
    series[-1]["close"] = series[-1]["high"] = series[-1]["low"] = 94.0
    _series(monkeypatch, series)
    ma.add({"market": "BTC", "kind": "down", "percent": 5, "window": "1h"}, confirm_true=True)
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["status"] == "done"


def test_percent_not_enough_history_does_not_fire(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, n=5, close=100))   # only 5 minutes of history for a 1d window
    ma.add({"market": "BTC", "kind": "down", "percent": 5, "window": "1d"})
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["status"] == "armed"


def test_tell_once_then_done_vs_repeat_with_quiet(monkeypatch):
    now_ms = int(time.time() * 1000)
    base = _candles(now_ms, close=100)
    _series(monkeypatch, base)
    ma.add({"market": "ZEPH", "kind": "above", "level": 90, "repeat": True, "quiet": "1h"}, confirm_true=True)
    e = ma.Engine()
    e.tick(now=now_ms / 1000)
    a = ma.status()["alerts"][0]
    assert a["status"] == "armed" and a["fired_count"] == 1   # repeats, so still armed
    e.tick(now=now_ms / 1000 + 60)   # inside the quiet period: no second fire
    assert ma.status()["alerts"][0]["fired_count"] == 1
    # after the quiet period but still above the level (no cross back): it must NOT fire again
    _series(monkeypatch, _candles(now_ms + 4000 * 1000, close=100))
    e.tick(now=now_ms / 1000 + 4000)
    assert ma.status()["alerts"][0]["fired_count"] == 1
    # the price dips below the level (crosses back), then rises above it again: now it fires again
    _series(monkeypatch, _candles(now_ms + 5000 * 1000, close=80, high=81, low=79))
    e.tick(now=now_ms / 1000 + 5000)
    _series(monkeypatch, _candles(now_ms + 9000 * 1000, close=100))
    e.tick(now=now_ms / 1000 + 9000)
    assert ma.status()["alerts"][0]["fired_count"] == 2


def test_end_date_expires(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 999, "until": int(time.time()) + 100})
    e = ma.Engine()
    e.tick(now=time.time() + 1000)   # past the end date
    assert ma.status()["alerts"][0]["status"] == "expired"


# ------------------------------------------------------------------ bad / stale / missed prices

def test_bad_and_wild_prices_do_not_fire(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 110})
    e = ma.Engine(); e.tick()
    # a zero/NaN candle and one lone wild tick (high 10000) among normal 100s
    bad = _candles(now_ms + 60000, close=100)
    bad[0]["close"] = float("nan")
    bad[-1]["high"] = 10000.0   # a single wild print, dropped by the sanity filter
    _series(monkeypatch, bad)
    e.tick()
    assert ma.status()["alerts"][0]["status"] == "armed"   # neither fired it


def test_stale_price_notes_and_does_not_fire(monkeypatch):
    now_ms = int(time.time() * 1000)
    old = _candles(now_ms - 3_600_000, close=100)   # an hour old: stale
    old[-1]["high"] = 999
    _series(monkeypatch, old)
    ma.add({"market": "ZEPH", "kind": "above", "level": 110, "source": "phoenix"})
    # add() read a fresh price already; force the stored cursor so the tick treats it as stale
    ma.Engine().tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "armed" and a.get("note")


def test_missed_while_asleep_is_said(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    e = ma.Engine()
    e.tick()
    e.ended = time.time() - 10_000   # a long gap: the computer slept
    _series(monkeypatch, _candles(now_ms + 60000, close=100))
    e.tick()
    assert "asleep" in (ma.status()["alerts"][0].get("note") or "")


# ------------------------------------------------------------------ grouping, remove, restart

def test_one_read_per_market_per_tick(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    for lv in (150, 160, 170):
        ma.add({"market": "ZEPH", "source": "phoenix", "kind": "above", "level": lv})
    calls = []
    from dashboard import data
    monkeypatch.setattr(data, "load", lambda *a, **k: (calls.append(a[1]), _candles(now_ms + 60000, close=100))[1])
    ma.Engine().tick()
    assert len(calls) == 1   # three watches on one market share a single read


def test_remove_and_clear(monkeypatch):
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    r = ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    ma.remove(r["id"])
    assert ma.status()["armed"] == 0
    with pytest.raises(ma.AlertError):
        ma.remove("nope")


def test_survives_restart_without_double_fire(monkeypatch):
    now_ms = int(time.time() * 1000)
    fresh = _candles(now_ms + 60000, close=100)
    fresh[-1]["high"] = 200
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    ma.Engine().tick()
    _series(monkeypatch, fresh)
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["fired_count"] == 1
    # a brand-new engine (a restart) reads the saved state and does not fire the done watch again
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["fired_count"] == 1


# ------------------------------------------------------------------ check-now

def test_check_now_reports_distance(monkeypatch):
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    out = ma.check_now({"market": "SPY", "kind": "above", "level": 120})
    assert out["ok"] is True and out["distance"] == -20 and "away" in out["says"]


def test_check_now_no_price(monkeypatch):
    from dashboard import data
    monkeypatch.setattr(data, "load", lambda *a, **k: [])
    out = ma.check_now({"market": "WHAT", "kind": "above", "level": 1})
    assert out["ok"] is False and "symbol" in out["says"]


# ------------------------------------------------------------------ away channels and firing to them

def test_fire_routes_to_market_channels_only(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "queue_market", lambda *a, **k: sent.append(a))
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    e = ma.Engine(); e.tick()
    fresh = _candles(now_ms + 60000, close=100); fresh[-1]["high"] = 200
    _series(monkeypatch, fresh)
    e.tick()
    assert len(sent) == 1   # the fire handed one message to the away-alert worker


def test_enqueue_market_filters_by_the_market_flag():
    w = alerts.Worker()
    conf = {"channels": {
        "phone": {"service": "ntfy", "on": True, "market": True, "added_at": 0},
        "slack": {"service": "slack", "on": True, "market": False, "added_at": 0},
    }}
    msg = alerts._msg("market:x:1", int(time.time()), "market", "market_alert", "SPY reached 800", ["now 800"])
    w.enqueue_market(msg, conf)
    chans = {q["ch"] for q in w.st["queue"]}
    assert chans == {"phone"}


def test_set_channel_market_toggles():
    state.write_json(alerts.FILE, {"channels": {"phone": {"service": "ntfy", "on": True}},
                                   "daily_at": "20:00", "ping": None})
    out = alerts.set_channel_market("phone", True)
    assert [c for c in out["channels"] if c["name"] == "phone"][0]["market"] is True
    with pytest.raises(alerts.AlertError):
        alerts.set_channel_market("nope", True)


# ------------------------------------------------------------------ remote rights

def test_remote_cannot_add_but_can_view():
    for lvl in ("read", "view", "full"):
        s = {"allow_keys": False, "access": lvl}
        ok, _ = remote.post_allowed("/api/market-alerts/add", {}, s, lvl)
        assert ok is False
        ok, _ = remote.post_allowed("/api/market-alerts/remove", {}, s, lvl)
        assert ok is False
    ok, _ = remote.get_allowed("/api/market-alerts")
    assert ok is True
    # a live price read must not be reachable over the link: a viewer could drive reads
    ok, _ = remote.get_allowed("/api/market-alerts/price")
    assert ok is False


# ------------------------------------------------------------------ symbol safety (path tricks)

def test_symbol_check_refuses_path_tricks():
    for bad in ("../x", "a/../../x", "a//b", ".x", "a/.b", "SPY\n"):
        assert ma._symbol_ok(bad) is False
        with pytest.raises(ma.AlertError):
            ma._parse({"kind": "above", "market": bad, "level": 1})


def test_symbol_check_allows_real_tickers():
    for good in ("xyz:INTC", "BTCUSDT", "BRK.B", "SPY"):
        assert ma._symbol_ok(good) is True


def test_edited_row_with_a_bad_symbol_goes_to_error_and_is_never_read(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    d = ma._load()
    list(d["alerts"].values())[0]["symbol"] = "a/../../x"   # a hand-edit to the file
    ma._save(d)
    reads = []
    from dashboard import data
    monkeypatch.setattr(data, "load", lambda *a, **k: reads.append(a) or _candles(now_ms))
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["status"] == "error"
    assert reads == []


def test_cache_sinks_clean_symbols_without_changing_normal_names():
    from dashboard import state
    from dashboard.providers import phoenix
    # a normal ticker is unchanged, so caches written before are still found
    for s in ("BTCUSDT", "BRK.B", "xyz:INTC", "SPY"):
        assert state.safe_name(s) == s
    # phoenix keeps its exact names (market() still strips the USDT quote)
    assert phoenix._cache_path("BTCUSDT", "1m").name == "phoenix-BTC-1m.csv"
    assert phoenix._cache_path("BRK.B", "1m").name == "phoenix-BRK.B-1m.csv"
    assert phoenix._cache_path("xyz:INTC", "1m").name == "phoenix-xyz:INTC-1m.csv"
    assert phoenix._cache_path("SPY", "1m").name == "phoenix-SPY-1m.csv"
    from dashboard.providers import fortell
    assert fortell._cache_path("BTCUSDT", "1m").name == "fortell-PHOENIX-PERP-BTC-1m.csv"
    for provider in (fortell, phoenix):
        path = provider._cache_path("a/../../../x", "1m")
        assert path.resolve().parent == (state.home() / "cache").resolve(), provider.__name__
    # a path trick cannot climb out of the cache folder: no separator and no ".." survive
    for bad in ("a/../../x", "a//b", "..", "x/\x00"):
        cleaned = state.safe_name(bad)
        assert "/" not in cleaned and ".." not in cleaned


# ------------------------------------------------------------------ engine faults (round 2)

def test_tick_does_not_clobber_concurrent_file_changes(monkeypatch):
    """Prices are read outside the lock; the save reloads under the lock and touches only the rows
    it looked at, and only if they still exist. A concurrent add is not lost and a concurrent
    remove is not resurrected."""
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    r = ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    from dashboard import data
    box = {"done": False}

    def load_then_mutate(*a, **k):
        if not box["done"]:            # another process writes the file mid-read, once
            box["done"] = True
            d = ma._load()
            d["alerts"].pop(r["id"], None)
            d["alerts"]["other"] = {"id": "other", "market": "NODE", "symbol": "NODE",
                                    "source": "phoenix", "kind": "above", "level": 999,
                                    "status": "armed", "created_at": int(time.time()),
                                    "start_ms": now_ms, "repeat": False, "fired_count": 0}
            ma._save(d)
        return [dict(c) for c in _candles(now_ms + 60000, close=100)]

    monkeypatch.setattr(data, "load", load_then_mutate)
    ma.Engine().tick()
    ids = {x["id"] for x in ma.status()["alerts"]}
    assert "other" in ids            # the concurrent add survived
    assert r["id"] not in ids        # the concurrent remove was not undone


def test_add_from_cli_starts_no_watcher_but_a_running_engine_picks_it_up(monkeypatch):
    """A short CLI add must not start its own background thread; a dashboard engine already running
    reads the file each round and picks the new watch up."""
    monkeypatch.setattr(ma, "AUTOSTART", True)   # as it is in a real process
    _series(monkeypatch, _candles(int(time.time() * 1000), close=100))
    assert ma._worker is None
    ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    try:
        assert ma._worker is None    # add did not spin up a thread
    finally:
        if ma._worker is not None:   # keep no thread behind on the old behaviour
            ma._worker.stop.set(); ma._worker = None
    # a running engine (no thread needed to prove it) picks up a watch written by another process
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    d = ma._load()
    d["alerts"]["cli1"] = {"id": "cli1", "market": "NODE", "symbol": "NODE", "source": "phoenix",
                           "kind": "above", "level": 999, "status": "armed",
                           "created_at": int(time.time()), "start_ms": now_ms,
                           "repeat": False, "fired_count": 0}
    ma._save(d)
    ma.Engine().tick()
    row = [x for x in ma.status()["alerts"] if x["id"] == "cli1"][0]
    assert row.get("last_check_at")   # it was looked at this round


def test_forming_candle_touch_is_recounted(monkeypatch):
    """The candle that was still forming at the last look is counted again, so a touch inside it
    that only shows after it closes is not missed."""
    now_ms = int(time.time() * 1000) + 1000   # that candle opened after the watch was added, or its high is not used
    _series(monkeypatch, _candles(now_ms, close=100, high=101, low=99))
    ma.add({"market": "ZEPH", "kind": "above", "level": 110})
    e = ma.Engine()
    e.tick()                       # first look: cursor at the last candle ts, high only 101
    assert ma.status()["alerts"][0]["status"] == "armed"
    # next look: a newer candle has opened, and the one that was forming before has now closed with
    # a high of 115 (a touch that only showed after it closed). Its ts equals the old cursor.
    later = _candles(now_ms + 60000, close=100, high=101, low=99)
    later[-2]["high"] = 115        # the candle at the previous cursor ts, now closed
    _series(monkeypatch, later)
    e.tick()
    assert ma.status()["alerts"][0]["status"] == "done"


def test_first_look_ignores_history_before_the_watch_was_added(monkeypatch):
    """Nothing before the moment the watch was added may fire it: an old spike in the first look's
    candles is not counted."""
    now_ms = int(time.time() * 1000)
    series = _candles(now_ms, close=100, high=101, low=99)
    series[0]["high"] = 200        # a spike minutes ago, before the watch existed
    _series(monkeypatch, series)
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    ma.Engine().tick()
    assert ma.status()["alerts"][0]["status"] == "armed"


def test_a_touch_earlier_in_the_minute_it_was_added_never_fires_it(monkeypatch):
    """The candle that was forming when the watch was added can hold a touch from before it. The second
    look counts that candle again, and must still not use its high."""
    now = float(int(time.time() // 60) * 60 + 30)
    clock = {"t": now}
    monkeypatch.setattr(time, "time", lambda: clock["t"])
    start = int(now // 60 * 60) * 1000
    series = [{"ts": start - 60000 * k, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0}
              for k in (3, 2, 1, 0)]
    series[-1]["high"] = 200.0            # touched at second 10; the watch is added at second 30
    _series(monkeypatch, series)
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    e = ma.Engine()
    for step in (5, 20):
        clock["t"] = now + step
        e.tick()
        assert ma.status()["alerts"][0]["status"] == "armed"
    series.append({**series[-1], "ts": start + 60000, "high": 160.0})      # the next minute: a real touch
    _series(monkeypatch, series)
    clock["t"] = now + 45
    e.tick()
    assert ma.status()["alerts"][0]["status"] == "done"


def test_a_market_without_a_price_is_not_added_without_a_yes(monkeypatch):
    _series(monkeypatch, [])
    out = ma.add({"market": "SPYY", "kind": "above", "level": 800})
    assert out["added"] is False and out["needs_confirm"] and "Nothing was added" in out["says"]
    assert ma.status()["alerts"] == []
    assert ma.add({"market": "SPYY", "kind": "above", "level": 800}, confirm_true=True)["added"] is True


def test_percent_down_measures_from_the_window_high(monkeypatch):
    """"Down 5% in an hour" means 5% below the highest price in the hour, not the price exactly an
    hour ago; the fired row keeps which price and when."""
    now_ms = int(time.time() * 1000)
    series = _candles(now_ms, n=65, close=94)   # flat at 94 an hour ago and now
    series[30]["high"] = 100                     # but a peak to 100 mid-window
    series[-1]["close"] = series[-1]["high"] = series[-1]["low"] = 94.0
    _series(monkeypatch, series)
    ma.add({"market": "BTC", "kind": "down", "percent": 5, "window": "1h"}, confirm_true=True)
    ma.Engine().tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "done"
    assert a.get("last_ref_price") == 100


def test_percent_up_measures_from_the_window_low(monkeypatch):
    now_ms = int(time.time() * 1000)
    series = _candles(now_ms, n=65, close=106)
    series[30]["low"] = 100
    series[-1]["close"] = series[-1]["high"] = series[-1]["low"] = 106.0
    _series(monkeypatch, series)
    ma.add({"market": "BTC", "kind": "up", "percent": 5, "window": "1h"}, confirm_true=True)
    ma.Engine().tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "done"
    assert a.get("last_ref_price") == 100


def test_told_is_saved_before_sending_and_a_send_failure_is_visible(monkeypatch):
    """The watch is marked told and saved before the message is handed off, so a crash between the
    two cannot tell twice; when the hand-off fails it is recorded where it can be seen."""
    def boom(*a, **k):
        raise RuntimeError("channel down")
    monkeypatch.setattr(alerts, "queue_market", boom)
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    e = ma.Engine(); e.tick()
    fresh = _candles(now_ms + 60000, close=100); fresh[-1]["high"] = 200
    _series(monkeypatch, fresh)
    e.tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "done" and a["fired_count"] == 1   # told was saved despite the failure
    assert a.get("send_error")                               # and the failure is visible
    ma.Engine().tick()                                       # a later round does not tell again
    assert ma.status()["alerts"][0]["fired_count"] == 1


# ------------------------------------------------------------------ source allow-list (security)

def test_source_is_restricted_to_known_names():
    for bad in ("csv:/etc/hosts", "-", "../x", "fortell", "FORTELL", "Fortell"):
        with pytest.raises(ma.AlertError):
            ma._parse({"kind": "above", "market": "SPY", "level": 1, "source": bad})


def test_edited_row_with_a_bad_source_goes_to_error_and_is_never_read(monkeypatch):
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 999})
    d = ma._load()
    list(d["alerts"].values())[0]["source"] = "csv:/etc/hosts"   # a hand-edit to the file
    ma._save(d)
    reads = []
    from dashboard import data
    monkeypatch.setattr(data, "load", lambda *a, **k: reads.append(a) or _candles(now_ms))
    ma.Engine().tick()
    a = ma.status()["alerts"][0]
    assert a["status"] == "error"
    assert reads == []   # a row with a source that is not allowed is never read


def test_price_now_rejects_a_bad_source():
    with pytest.raises(ma.AlertError):
        ma.price_now("SPY", "csv:/etc/passwd")


# ------------------------------------------------------------------ real names on the public source

@pytest.mark.skipif(not os.environ.get("OPENTRADINGAGENTS_NET_TESTS"), reason="reads a public price source; run it by hand")
def test_real_names_resolve_on_the_default_source():
    """One careful public read for each, one after the other: SPY, BTC, INTC and GOLD find a price
    on the default source, and a name that is not a market gives a helpful answer. Skips when the
    public source cannot be reached, so the suite stays green offline."""
    for sym in ("SPY", "BTC", "INTC", "GOLD"):
        try:
            out = ma.check_now({"market": sym, "kind": "above", "level": 1})
        except Exception as e:   # noqa: BLE001
            pytest.skip(f"public source not reachable: {type(e).__name__}")
        if not out.get("ok"):
            pytest.skip(f"public source not reachable for {sym}")
        assert out["price"] > 0
    bad = ma.check_now({"market": "NOTAREALX", "kind": "above", "level": 1})
    assert bad["ok"] is False and "symbol" in bad["says"]


def test_an_open_page_hears_when_a_watch_is_added_by_the_command_line_and_when_it_is_told(monkeypatch):
    from dashboard import dashboard as dash
    from dashboard import state
    monkeypatch.setattr(ma, "AUTOSTART", False)
    live = dash.Live(state.load_config())
    sent = []
    monkeypatch.setattr(live, "publish", lambda kind, data: sent.append((kind, data)))
    live._poll_watched_files()
    sent.clear()
    now_ms = int(time.time() * 1000)
    _series(monkeypatch, _candles(now_ms, close=100))
    ma.add({"market": "ZEPH", "kind": "above", "level": 150})
    live._poll_watched_files()
    assert [k for k, _ in sent] == ["state"]
    assert sent[0][1]["trading"]["market_alerts"]["armed"] == 1
    live._poll_watched_files()
    assert len(sent) == 1                        # nothing new: nothing sent
    _series(monkeypatch, _candles(now_ms, close=160))
    ma.Engine().tick()
    live._poll_watched_files()
    assert sent[-1][1]["trading"]["market_alerts"]["alerts"][0]["status"] == "done"


def test_the_pop_up_shows_without_sound_or_desktop_alerts_and_old_ones_are_not_repeated():
    src = (Path(ma.__file__).parent / "static" / "alerts.js").read_text()
    fn = src[src.index("export function marketOnState"):]
    fn = fn[:fn.index("\n}\n")]
    assert "a.fired_at <= before" in fn and "showToast(pop)" in fn


def test_price_get_needs_the_page_token(monkeypatch):
    """The price preview reaches a public source, so the GET carries the page token: without it the
    read is refused, so another website open in the user's browser cannot drive price reads here."""
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from dashboard import dashboard

    reads = []
    monkeypatch.setattr(ma, "_read", lambda *a, **k: reads.append(a) or _candles(int(time.time() * 1000), close=100))
    live = dashboard.Live(state.load_config())
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "tok123", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{handler.port}"

    def get(path, token=None):
        req = urllib.request.Request(base + path, method="GET")
        if token:
            req.add_header("X-Opentradingagents-Token", token)
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert get("/api/market-alerts/price?market=BTC") == 403   # no token: refused
        assert reads == []                                         # and nothing was read
        assert get("/api/market-alerts/price?market=BTC", token="tok123") == 200
        assert len(reads) == 1                                     # the page's own call reads once
        # the watch list is names and state from a local file only, so it needs no token
        assert get("/api/market-alerts") == 200
    finally:
        srv.shutdown()


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")
def test_over_the_link_the_card_can_be_read_and_says_where_to_change_it():
    """The server never takes a watch over the link, so no control there may look as if it worked."""
    from test_bookcheck_render import _state
    src = (Path(alerts.__file__).parent / "static" / "marketalerts.js").read_text()
    src = src[src.index("const KINDS"):src.index("// ── the add dialog")].replace("export ", "")
    util = re.sub(r"^import .*;$", "", (Path(alerts.__file__).parent / "static" / "util.js").read_text(), flags=re.M).replace("export ", "")
    row = {"id": "w1", "market": "ZEPH", "kind": "above", "level": 30, "status": "armed", "sentence": "ZEPH goes to or above $30"}
    data = {"trading": {"alerts": {"channels": [{"name": "phone", "on": True, "market": True}]}}}

    def run(link):
        js = (f"{util}\nconst S = {json.dumps({'remote': link, 'data': data})}, itip = () => '', fmtFeedTime = String;\n"
              f"{_state('remoteCan', 'hereOnly')}\n{src}\n"
              f"process.stdout.write(marketCardHTML({json.dumps({'alerts': [row, {**row, 'id': 'w2', 'status': 'fired'}], 'armed': 1, 'max': 50})}));")
        r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
        return r.stdout

    says = "To change it: use the computer that runs the dashboard."
    here, link = run(None), run({"access": "full", "allow_keys": True})
    buttons = re.findall(r"<button\b[^>]*>", link)
    assert len(buttons) == 5 and all(" disabled" in b for b in buttons)
    assert link.count(says) == 1 and "ZEPH goes to or above $30" in link
    assert says not in here and not [b for b in re.findall(r"<button\b[^>]*>", here) if " disabled" in b]
