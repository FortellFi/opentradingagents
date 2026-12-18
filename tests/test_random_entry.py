"""Random-entry baseline tests (offline, synthetic fixtures)."""
import random as _random

from dashboard import backtest, random_entry


# --- small fixtures -------------------------------------------------------------------------

def _trade(side, entry, stop, entry_bar, hold_bars, pnl, tf=3_600_000):
    """A real-trade dict shaped like the backtester's, enough for the baseline to read."""
    return {
        "side": side, "entry": entry, "stop": stop, "qty": 1.0, "pnl": pnl,
        "r": pnl / abs(entry - stop) if entry != stop else 0.0,
        "entry_ts": entry_bar * tf, "exit_ts": (entry_bar + hold_bars) * tf,
    }


def _flat_candles(n=300, price=100.0, tf=3_600_000):
    return [{"ts": i * tf, "open": price, "high": price + 1, "low": price - 1,
             "close": price, "volume": 1.0} for i in range(n)]


def _triangle(n=600, period=10, amp=6.0, base=100.0, tf=3_600_000):
    """A clean sawtooth: trough at phase 0, peak at the half point. An entry timed to the
    trough catches the whole rise; a random entry lands anywhere in the cycle."""
    half = period // 2
    pattern = list(range(half + 1)) + list(range(half - 1, 0, -1))  # 0..half..1
    out, prev = [], base
    for i in range(n):
        level = base + amp * pattern[i % period] / half
        o, c = prev, level
        out.append({"ts": i * tf, "open": o, "high": max(o, c) + 0.2,
                    "low": min(o, c) - 0.2, "close": c, "volume": 1.0})
        prev = c
    return out


def _random_walk(n=600, base=100.0, tf=3_600_000, seed=7):
    rnd = _random.Random(seed)
    out, price = [], base
    for i in range(n):
        o = price
        c = max(1.0, o + rnd.uniform(-1.5, 1.5))
        out.append({"ts": i * tf, "open": o, "high": max(o, c) + 0.3,
                    "low": min(o, c) - 0.3, "close": c, "volume": 1.0})
        price = c
    return out


# --- determinism ----------------------------------------------------------------------------

def test_deterministic_with_seed():
    trades = [_trade("long", 100, 95, i * 3, 5, pnl=2.0) for i in range(20)]
    candles = _random_walk()
    a = random_entry.baseline(trades, candles, {"risk_per_trade_pct": 1.0, "max_leverage": 3.0},
                              "1h", runs=200, seed=42)
    b = random_entry.baseline(trades, candles, {"risk_per_trade_pct": 1.0, "max_leverage": 3.0},
                              "1h", runs=200, seed=42)
    assert a == b
    c = random_entry.baseline(trades, candles, {"risk_per_trade_pct": 1.0, "max_leverage": 3.0},
                              "1h", runs=200, seed=43)
    # a different seed should move the cloud, so the two are not identical
    assert c["random"] != a["random"] or c["p_value"] != a["p_value"]


# --- same trade count and side mix ----------------------------------------------------------

def test_same_count_and_side_mix():
    trades = ([_trade("long", 100, 96, i, 4, 1.0) for i in range(7)] +
              [_trade("short", 100, 104, 50 + i, 4, 1.0) for i in range(3)])
    candles = _flat_candles()
    res = random_entry.baseline(trades, candles, {"risk_per_trade_pct": 1.0, "max_leverage": 3.0},
                                "1h", runs=50, seed=1)
    assert res["trades_per_run"] == 10
    assert res["sides"] == {"long": 7, "short": 3}


# --- costs applied --------------------------------------------------------------------------

def test_costs_reduce_random_returns():
    # a strategy with a real stop distance on a rising series; costs must drag the cloud down
    candles = _triangle()
    trades = [_trade("long", 100, 94, i * 10 + 1, 4, 2.0) for i in range(30)]
    risk = {"risk_per_trade_pct": 1.0, "max_leverage": 3.0}
    free = random_entry.baseline(trades, candles, risk, "1h", runs=300, seed=5,
                                 fee_bps=0, slippage_bps=0)
    costly = random_entry.baseline(trades, candles, risk, "1h", runs=300, seed=5,
                                   fee_bps=20, slippage_bps=10)
    assert costly["random"]["return_pct"]["median"] < free["random"]["return_pct"]["median"]


# --- a planted edge beats random; a coin flip does not --------------------------------------

def _run_edge(strategy_factory):
    body = ("if position != 'flat':\n        return {'action': 'hold'}\n    "
            "if len(candles) < 3:\n        return {'action': 'hold'}\n    "
            "a, b, c = candles[-3]['close'], candles[-2]['close'], candles[-1]['close']\n    "
            "if b < a and c > b:\n        return {'action': 'long', 'stop': c * 0.80, 'target': None}\n    "
            "return {'action': 'hold'}")
    s = strategy_factory(name="edge", body=body, extra_front="exits:\n  time_limit: 4\n")
    candles = _triangle()
    res = backtest.run(s, candles, fee_bps=2, slippage_bps=1)
    return s, candles, res


def _run_coinflip(strategy_factory):
    body = ("if position != 'flat':\n        return {'action': 'hold'}\n    "
            "if (candles[-1]['ts'] // 3600000) % 12 == 0:\n        c = candles[-1]['close']\n        "
            "return {'action': 'long', 'stop': c * 0.90, 'target': None}\n    "
            "return {'action': 'hold'}")
    s = strategy_factory(name="coinflip", body=body, extra_front="exits:\n  time_limit: 6\n")
    candles = _random_walk()
    res = backtest.run(s, candles, fee_bps=2, slippage_bps=1)
    return s, candles, res


def test_planted_edge_beats_random(strategy_factory):
    s, candles, res = _run_edge(strategy_factory)
    assert res["all"]["trades"] >= 20, "need enough real trades for a stable baseline"
    base = random_entry.baseline(res["trades"], candles, s.risk, s.timeframe,
                                 fee_bps=2, slippage_bps=1, runs=500, seed=0,
                                 real_return_pct=res["all"]["return_pct"],
                                 real_profit_factor=res["all"]["profit_factor"])
    assert base["real"]["return_pct"] > base["random"]["return_pct"]["median"]
    assert base["beat_pct"] >= 85, base


def test_coin_flip_does_not_beat_random(strategy_factory):
    s, candles, res = _run_coinflip(strategy_factory)
    assert res["all"]["trades"] >= 15
    base = random_entry.baseline(res["trades"], candles, s.risk, s.timeframe,
                                 fee_bps=2, slippage_bps=1, runs=500, seed=0,
                                 real_return_pct=res["all"]["return_pct"],
                                 real_profit_factor=res["all"]["profit_factor"])
    # no entry edge: the real run sits inside the cloud (close to the random median) and is
    # nowhere near beating essentially all of it the way a real edge does (which scores ~100)
    assert base["beat_pct"] <= 85, base
    assert abs(base["real"]["return_pct"] - base["random"]["return_pct"]["median"]) <= 3.0, base


def test_edge_clearly_separates_from_coin_flip(strategy_factory):
    se, ce, re_ = _run_edge(strategy_factory)
    sc, cc, rc = _run_coinflip(strategy_factory)
    edge = random_entry.baseline(re_["trades"], ce, se.risk, se.timeframe, fee_bps=2,
                                 slippage_bps=1, runs=500, seed=0,
                                 real_return_pct=re_["all"]["return_pct"])
    flip = random_entry.baseline(rc["trades"], cc, sc.risk, sc.timeframe, fee_bps=2,
                                 slippage_bps=1, runs=500, seed=0,
                                 real_return_pct=rc["all"]["return_pct"])
    assert edge["beat_pct"] - flip["beat_pct"] >= 20


# --- the field the baseline depends on (fails without the backtest.py change) ---------------

def test_trade_records_stop(strategy_factory):
    """The backtester records each trade's stop, which the baseline reads for its stop
    distance. Without that field the baseline could not reuse the strategy's stops."""
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long', 'stop': p * 0.95, 'target': None} if position == 'flat' "
            "else {'action': 'hold'}")
    s = strategy_factory(body=body)
    res = backtest.run(s, _triangle(), fee_bps=0, slippage_bps=0)
    assert res["trades"], "expected at least one trade"
    assert all("stop" in t and t["stop"] is not None for t in res["trades"])


# --- empty real run -------------------------------------------------------------------------

def test_no_trades_is_skipped():
    res = random_entry.baseline([], _flat_candles(), {"risk_per_trade_pct": 1.0, "max_leverage": 3.0},
                                "1h", runs=10, seed=0)
    assert "skipped" in res
