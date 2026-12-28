"""The What-if on-disk outcome cache and its background refresh (dashboard/whatif.py).

No venue is ever called: the candle fetch is injected. Checks that finished outcomes are
written final and never recomputed, that a still-open outcome is recomputed only when a newer
candle has closed, that the cache file is owner-only (0600), and that a rate limit stops the
refresh politely and leaves the rest for next time.
"""
import json
import os
import stat

import pytest

from dashboard import whatif


TF = 3_600_000


def mk(i, o, h, l, c):
    return {"ts": i * TF, "open": o, "high": h, "low": l, "close": c, "volume": 1.0}


def _sig(strat, sym, bar_ts, stop, target, action="long", tf="1h"):
    return {"strategy": strat, "symbol": sym, "timeframe": tf, "bar_ts": bar_ts,
            "price": 100.0, "action": action, "stop": stop, "target": target,
            "reason": "x", "logged_at": bar_ts // 1000}


def _rej(sig, conn="acc1", at=100):
    return {"event": "rejected", "at": at, "signal": sig, "connection": conn,
            "strategy": sig.split(":")[0], "symbol": sig.split(":")[1],
            "reasons": ["3 positions are already open (your max is 3)"]}


def _write(home, name, rows):
    with open(home / name, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def test_cache_write_is_owner_only(strat_home):
    whatif.write_cache(strat_home, {"k": {"ended": "target", "r": 1.0}})
    mode = stat.S_IMODE(os.stat(strat_home / whatif.CACHE_FILE).st_mode)
    assert mode == 0o600
    assert whatif.read_cache(strat_home) == {"k": {"ended": "target", "r": 1.0}}


def test_read_cache_tolerates_garbage(strat_home):
    (strat_home / whatif.CACHE_FILE).write_text("not json")
    assert whatif.read_cache(strat_home) == {}


def _winning_candles():
    cs = [mk(0, 100, 100, 100, 100)] + [mk(i, 100, 101, 99.5, 100) for i in range(1, 20)]
    cs[5] = mk(5, 100, 105, 99.5, 104)   # hits target
    return cs


def test_refresh_fills_cache_and_marks_final(strat_home):
    sig = "s:BTCUSDT:0:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 0, 98.0, 104.0)])
    out = whatif.refresh(home=strat_home, fetch=lambda *a: _winning_candles(), now=1000)
    assert out["computed"] == 1 and out["stopped"] is None
    cache = whatif.read_cache(strat_home)
    hit = cache[whatif._okey(sig, "acc1")]
    assert hit["ended"] == "target" and hit["final"] is True


def test_refresh_does_not_recompute_final(strat_home):
    sig = "s:BTCUSDT:0:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 0, 98.0, 104.0)])
    whatif.refresh(home=strat_home, fetch=lambda *a: _winning_candles(), now=1000)
    calls = []
    whatif.refresh(home=strat_home, fetch=lambda *a: (calls.append(1), _winning_candles())[1], now=2000)
    # a final outcome's market is skipped entirely, so no second fetch happens for it
    assert calls == []


def test_refresh_recomputes_open_only_on_new_candle(strat_home):
    sig = "s:BTCUSDT:0:enter_long"
    _write(strat_home, "trades.jsonl", [_rej(sig)])
    _write(strat_home, "signals.jsonl", [_sig("s", "BTCUSDT", 0, 98.0, 104.0)])
    open_cs = [mk(0, 100, 100, 100, 100)] + [mk(i, 100, 101, 99.6, 100) for i in range(1, 10)]
    whatif.refresh(home=strat_home, fetch=lambda *a: open_cs, now=1000)
    key = whatif._okey(sig, "acc1")
    assert whatif.read_cache(strat_home)[key]["ended"] == "open"
    # same last candle -> not recomputed
    n = {"c": 0}
    whatif.refresh(home=strat_home, fetch=lambda *a: (n.__setitem__("c", n["c"] + 1), open_cs)[1], now=1100)
    assert whatif.read_cache(strat_home)[key]["computed_at"] == 1000   # untouched
    # a newer candle that hits the target -> recomputed to final
    longer = open_cs + [mk(10, 100, 105, 99.6, 104)]
    whatif.refresh(home=strat_home, fetch=lambda *a: longer, now=1200)
    assert whatif.read_cache(strat_home)[key]["ended"] == "target"


def test_refresh_stops_politely_on_rate_limit(strat_home):
    _write(strat_home, "trades.jsonl",
           [_rej("s:BTCUSDT:0:enter_long"), _rej("s:ETHUSDT:0:enter_long")])
    _write(strat_home, "signals.jsonl",
           [_sig("s", "BTCUSDT", 0, 98.0, 104.0), _sig("s", "ETHUSDT", 0, 98.0, 104.0)])

    def fetch(src, sym, tf, bars):
        raise RuntimeError("binance rate limit 429")

    out = whatif.refresh(home=strat_home, fetch=fetch, now=1000)
    assert out["stopped"] and "catching up" in out["stopped"]
