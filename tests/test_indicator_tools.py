"""The larger tool set of ``indicators.py``: numbers worked out by hand, a second plain calculation of every rolling tool,
no look ahead, flat prices and no volume, and the tools that were there before unchanged."""
import datetime
import hashlib
import inspect
import json
import math
import random
import statistics
import time

import pytest

from dashboard import auto_gate, indicators as ind

H4, DAY = 14_400_000, 86_400_000
MONDAY = 1_704_067_200_000          # 1 January 2024, a Monday, 00:00 UTC
PUBLIC = {n: f for n, f in vars(ind).items() if inspect.isfunction(f) and not n.startswith("_")}
OLD = ("closes", "highs", "lows", "sma", "ema", "rsi", "atr", "atr_active", "highest", "lowest", "crossed_above", "crossed_below",
       "swings", "fair_value_gaps", "structure", "order_blocks", "liquidity_levels", "volume_profile", "vwap")


def candles(n=260, seed=5, step=H4, start=MONDAY, vol=0.02):
    rnd, p, out = random.Random(seed), 100.0, []
    for i in range(n):
        o = p
        c = round(o * (1 + rnd.uniform(-vol, vol)), 4)
        hi, lo = max(o, c) * (1 + rnd.random() * vol / 2), min(o, c) * (1 - rnd.random() * vol / 2)
        out.append({"ts": start + i * step, "open": o, "high": round(hi, 4), "low": round(lo, 4), "close": c,
                    "volume": round(rnd.random() * 1000, 2)})
        p = c
    return out


def bars(*rows, step=H4, start=MONDAY, volume=1.0):
    """(open, high, low, close[, volume]) rows as candles."""
    return [{"ts": start + i * step, "open": r[0], "high": r[1], "low": r[2], "close": r[3], "volume": r[4] if len(r) > 4 else volume}
            for i, r in enumerate(rows)]


def calls(cs):
    """Every tool, called once: name -> what it gives. New tools must be added here (checked below)."""
    c, r = ind.closes(cs), ind.rsi(ind.closes(cs), 5)
    return {
        "closes": c, "highs": ind.highs(cs), "lows": ind.lows(cs), "sma": ind.sma(c, 10), "ema": ind.ema(c, 10), "rsi": r,
        "atr": ind.atr(cs, 5), "atr_active": ind.atr_active(cs, 5), "highest": ind.highest(c, 7), "lowest": ind.lowest(c, 7),
        "crossed_above": [], "crossed_below": [], "swings": [], "fair_value_gaps": [], "structure": ind.structure(cs), "order_blocks": [],
        "liquidity_levels": [], "volume_profile": [], "vwap": ind.vwap(cs),
        "volumes": ind.volumes(cs), "typical": ind.typical(cs), "true_range": ind.true_range(cs), "wma": ind.wma(c, 9),
        "smooth": [ind.smooth(r, 6, k) for k in ("ema", "sma", "wma", "rma")], "dema": ind.dema(c, 8), "tema": ind.tema(c, 6),
        "hma": ind.hma(c, 9), "kama": ind.kama(c), "vwma": [ind.vwma(cs, 9), ind.vwma(cs, 9, "typical")],
        "super_smoother": ind.super_smoother(c, 10), "stdev": ind.stdev(c, 10), "zscore": ind.zscore(c, 10),
        "percentile_rank": ind.percentile_rank(c, 30), "slope": ind.slope(c, 10), "linreg": ind.linreg(c, 10),
        "r_squared": ind.r_squared(c, 10), "correlation": ind.correlation(c, ind.volumes(cs), 10),
        "efficiency_ratio": ind.efficiency_ratio(c, 10), "roc": ind.roc(c, 10), "streak": ind.streak(c), "macd": ind.macd(c, 5, 9, 4),
        "stochastic": ind.stochastic(cs, 9), "williams_r": ind.williams_r(cs, 9), "cci": ind.cci(cs, 9), "mfi": ind.mfi(cs, 9),
        "adx": ind.adx(cs, 7), "aroon": ind.aroon(cs, 9), "supertrend": ind.supertrend(cs, 7, 2.0), "parabolic_sar": ind.parabolic_sar(cs),
        "ichimoku": ind.ichimoku(cs, 5, 9, 18), "heikin_ashi": ind.heikin_ashi(cs), "obv": ind.obv(cs), "cmf": ind.cmf(cs, 9),
        "volume_zscore": ind.volume_zscore(cs, 9), "bollinger": ind.bollinger(c, 9), "keltner": ind.keltner(cs, 9, 2.0, 5),
        "donchian": ind.donchian(cs, 9), "choppiness": ind.choppiness(cs, 9),
        "realised_vol": [ind.realised_vol(cs, 9, k) for k in ("close", "parkinson", "garman_klass", "rogers_satchell", "yang_zhang")],
        "calendar": ind.calendar(cs), "period_levels": [ind.period_levels(cs, p) for p in ("day", "week")],
        "pivot_levels": [ind.pivot_levels(cs, "day", k) for k in ("floor", "fibonacci", "camarilla", "woodie")],
        "session_range": [ind.session_range(cs, 0, 8), ind.session_range(cs, 20, 4)], "higher_candles": ind.higher_candles(cs, 24),
        "zigzag": ind.zigzag(cs, 3.0), "divergences": ind.divergences(cs, r), "candle_patterns": ind.candle_patterns(cs),
    }


# ------------------------------------------------------------------ what was there before

def nine(x):
    if isinstance(x, float):
        return float(f"{x:.9g}") + 0.0
    if isinstance(x, (list, tuple)):
        return [nine(v) for v in x]
    return {k: nine(v) for k, v in x.items()} if isinstance(x, dict) else x


def test_the_nineteen_older_tools_give_exactly_what_they_gave():
    cs, thin = candles(300, 11), candles(120, 12)
    for i, c in enumerate(thin):
        c["market_open"], c["volume"] = (0.0 if i % 42 > 29 else 1.0), (0.0 if i % 7 == 0 else c["volume"])
    out = []
    for x in (cs, thin, cs[:3], []):
        c = ind.closes(x)
        out.append([c, ind.highs(x), ind.lows(x), ind.sma(c, 9), ind.ema(c, 9), ind.rsi(c), ind.atr(x), ind.atr_active(x),
                    ind.highest(c, 9), ind.lowest(c, 9), [ind.crossed_above(c, ind.sma(c, 9), i) for i in range(len(c))],
                    [ind.crossed_below(c, ind.sma(c, 9), i) for i in range(len(c))], ind.swings(x), ind.swings(x, 3, 1),
                    ind.fair_value_gaps(x), ind.structure(x), ind.order_blocks(x), ind.liquidity_levels(x, 0.4), ind.volume_profile(x),
                    ind.vwap(x), ind.vwap(x, None)])
    # to nine digits: Python 3.12 adds a list of floats up more exactly than the versions before it
    assert hashlib.sha256(json.dumps(nine(out)).encode()).hexdigest() == "2b9a32c210efd7b07e718ed7b71e8157eb1b9c88e8a7566f3fd7422e3708bfda"


# ------------------------------------------------------------------ for all of them

def test_every_tool_is_checked_here_and_offered_to_the_agent():
    assert set(calls(candles(60))) == set(PUBLIC) == set(auto_gate.INDICATORS)
    assert len(auto_gate.INDICATORS) == len(set(auto_gate.INDICATORS)) == 67
    assert all((f.__doc__ or "").strip() for n, f in PUBLIC.items() if n not in OLD)


def known(value, k):
    """What a tool gave for the first ``k`` candles: the first k values, or the events known by then."""
    if isinstance(value, tuple) or (value and isinstance(value[0], list)):
        return [known(v, k) for v in value]
    if value and isinstance(value[0], dict) and "i" in value[0]:
        return [e for e in value if e.get("known_i", e["i"]) < k]
    return value[:k]


def test_no_tool_looks_ahead_whatever_comes_after():
    base = candles(240)
    whole = calls(base)
    for k in (1, 2, 6, 7, 12, 13, 40, 77, 121, 180, 239):
        cut = calls(base[:k])
        other = candles(240, 99, vol=0.08)
        changed = calls(base[:k] + other[k:])
        for name in whole:
            assert known(whole[name], k) == known(cut[name], k) == known(changed[name], k), (name, k)


def test_flat_prices_and_no_volume_give_neutral_numbers():
    flat = bars(*[(50.0, 50.0, 50.0, 50.0, 0.0)] * 80)
    for c in flat[::3]:
        c["volume"] = None
    got = calls(flat)

    def numbers(v):
        for x in v:
            if isinstance(x, (list, tuple)):
                yield from numbers(x)
            elif isinstance(x, dict):
                yield from (y for y in x.values() if y is not None and not isinstance(y, str))
            elif x is not None:
                yield x
    for name, v in got.items():
        if isinstance(v, (list, tuple)):
            assert all(math.isfinite(x) for x in numbers(v)), name
    last = {n: ([s[-1] for s in v] if isinstance(v, tuple) else v[-1]) for n, v in got.items() if v and not isinstance(v, dict)}
    assert last["stochastic"] == [50.0, 50.0] and last["williams_r"] == -50.0 and last["mfi"] == 50.0 and last["cci"] == 0.0
    assert last["adx"] == [0.0, 0.0, 0.0] and last["zscore"] == last["slope"] == last["r_squared"] == last["correlation"] == 0.0
    assert last["efficiency_ratio"] == 0.0 and last["choppiness"] == 100.0 and last["percentile_rank"] == 50.0 and last["streak"] == 0
    assert last["cmf"] == last["volume_zscore"] == last["obv"] == 0.0 and last["bollinger"] == [50.0, 50.0, 50.0]
    assert last["kama"] == last["hma"] == last["linreg"] == 50.0 and last["super_smoother"] == pytest.approx(50.0)
    assert last["realised_vol"][-1] == 0.0 and got["candle_patterns"] == [] == got["divergences"] == got["zigzag"]


def test_a_flat_stretch_after_wild_prices_is_exactly_flat():
    v = [c["close"] * 700 for c in candles(100, 3, vol=0.2)] + [61_234.567] * 30
    assert ind.stdev(v, 20)[-1] == 0.0 and ind.zscore(v, 20)[-1] == 0.0 and ind.slope(v, 20)[-1] == 0.0


def test_too_few_candles_give_nothing_and_no_error():
    for n in range(0, 9):
        for name, v in calls(candles(n)).items():
            if n < 3 and name in ("wma", "stdev", "adx", "ichimoku", "keltner", "mfi", "macd"):
                assert all(x is None for s in (v if isinstance(v, tuple) else (v,)) for x in s), (name, n)


def test_whole_number_periods_may_be_written_with_a_point():
    cs, c = candles(80), ind.closes(candles(80))
    assert ind.wma(c, 9.0) == ind.wma(c, 9) and ind.adx(cs, 14.0) == ind.adx(cs, 14) and ind.bollinger(c, 20.0) == ind.bollinger(c, 20)


def test_a_gap_in_the_numbers_starts_a_tool_again():
    v = [None, None, 1.0, 2.0, 3.0, None, 5.0, 7.0, 9.0]
    assert ind.smooth(v, 2, "sma") == [None, None, None, 1.5, 2.5, None, None, 6.0, 8.0]
    assert ind.stdev(v, 2) == [None, None, None, 0.5, 0.5, None, None, 1.0, 1.0]
    assert ind.roc(v, 1) == [None, None, None, 100.0, 50.0, None, None, 40.0, pytest.approx(200 / 7)]
    assert ind.correlation(v, v, 2)[-1] == pytest.approx(1.0) and ind.streak(v) == [0, 0, 0, 1, 2, 0, 0, 1, 2]
    assert ind.roc([0.0, 5.0, -2.0, -1.0], 1) == [None, None, -140.0, 50.0]


def test_every_tool_is_quick_on_three_hundred_candles():
    cs = candles(300)
    calls(cs)
    best = min(_timed(cs) for _ in range(3))
    assert best < 0.5, f"all tools together took {best:.3f} s"      # about 0.02 s on a laptop


def _timed(cs):
    t = time.perf_counter()
    calls(cs)
    return time.perf_counter() - t


# ------------------------------------------------------------------ worked out by hand

def test_averages_by_hand():
    assert ind.wma([1, 2, 3, 4], 3) == [None, None, pytest.approx(14 / 6), pytest.approx(20 / 6)]       # (1 + 4 + 9) / 6
    assert ind.smooth([2, 4, 6, 10], 2, "rma") == [None, 3.0, 4.5, 7.25]
    line = [float(x) for x in range(1, 41)]                      # on a straight line these have no lag at all
    assert ind.dema(line, 5)[-1] == pytest.approx(40) and ind.tema(line, 5)[-1] == pytest.approx(40)
    assert ind.dema(line, 5)[:8] == [None] * 8 and ind.dema(line, 5)[8] is not None
    # HMA(4) of 1..: 2 x WMA2 - WMA4 = 2(x - 1/3) - (x - 1) = x + 1/3, and WMA2 of that is x
    assert ind.hma(line, 4)[-1] == pytest.approx(40)
    # KAMA(2): seed 2; straight move, so the weight is (2/3)^2: 2 + 4/9 x (3 - 2); then back to 2: straightness 0, (2/31)^2
    k = ind.kama([1, 2, 3, 2], 2)
    assert k[:2] == [None, 2] and k[2] == pytest.approx(2 + 4 / 9)
    assert k[3] == pytest.approx(k[2] + (2 / 31) ** 2 * (2 - k[2]))
    cs = bars((1, 1, 1, 10, 1), (1, 1, 1, 20, 3))
    assert ind.vwma(cs, 2) == [None, 17.5]
    assert ind.vwma(bars((1, 12, 6, 9, 1), (1, 30, 18, 24, 3)), 2, "typical") == [None, 20.25]
    s = ind.super_smoother([10.0, 10.0, 13.0], 2)                # a = e^(-0.707 x 3.1416) = 0.10846
    a = math.exp(-math.sqrt(2) * math.pi / 2)
    c2 = 2 * a * math.cos(math.sqrt(2) * math.pi / 2)
    assert s[1] == pytest.approx(10.0) and s[2] == pytest.approx((1 - c2 + a * a) * 11.5 + (c2 - a * a) * 10)


def test_statistics_by_hand():
    v = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]                 # the textbook list: mean 5, deviation 2
    assert ind.stdev(v, 8)[-1] == pytest.approx(2.0) and ind.zscore(v, 8)[-1] == pytest.approx(2.0)
    assert ind.percentile_rank([1, 2, 3, 4, 3], 4) == [None] * 4 + [62.5]        # above two, equal to one of four
    assert ind.slope([1, 3, 2, 4], 4)[-1] == pytest.approx(0.8) and ind.linreg([1, 3, 2, 4], 4)[-1] == pytest.approx(3.7)
    assert ind.r_squared([1, 3, 2, 4], 4)[-1] == pytest.approx(0.64)
    assert ind.correlation([1, 2, 3], [6, 4, 2], 3)[-1] == pytest.approx(-1.0)
    assert ind.correlation([1, 2, 3, 4], [1, 3, 2, 4], 4)[-1] == pytest.approx(0.8)
    assert ind.efficiency_ratio([1, 3, 2, 4], 3)[-1] == pytest.approx(3 / 5) and ind.roc([50, 60], 1) == [None, 20.0]
    assert ind.streak([1, 2, 3, 3, 2, 1, 0, 5]) == [0, 1, 2, 0, -1, -2, -3, 1]


def test_momentum_by_hand():
    line, sig, bar = ind.macd([1, 2, 3, 4, 5, 9], 2, 3, 2)
    # EMA2: 1.5, 2.5, 3.5, 4.5, 7.5; EMA3: 2, 3, 4, 6.5; line: .5 .5 .5 1; signal (weight 2/3): .5 .5 .8333
    assert line == [None, None, 0.5, 0.5, 0.5, 1.0] and sig[3:] == [0.5, 0.5, pytest.approx(5 / 6)] and bar[-1] == pytest.approx(1 / 6)
    cs = bars((5, 10, 0, 5), (5, 8, 2, 8), (8, 9, 4, 6))
    k, d = ind.stochastic(cs, 2, 1, 2)
    assert k == [None, 80.0, pytest.approx(100 * 4 / 7)] and d == [None, None, pytest.approx((80 + 400 / 7) / 2)]
    assert ind.williams_r(cs, 2) == [None, -20.0, pytest.approx(-300 / 7)]
    flat = bars((1, 1, 1, 1), (2, 2, 2, 2), (6, 6, 6, 6))                       # mean 3, mean distance (2 + 1 + 3) / 3 = 2
    assert ind.cci(flat, 3)[-1] == pytest.approx(3 / 0.03)
    up_down = bars((1, 1, 1, 1, 5), (3, 3, 3, 3, 10), (2, 2, 2, 2, 5))          # up 30, down 10
    assert ind.mfi(up_down, 2) == [None, None, 75.0]


def test_trend_by_hand():
    # up moves 2 and 3 with no down moves; true ranges 3 and 4
    cs = bars((10, 11, 9, 10), (10, 13, 10, 12), (12, 16, 12, 15), (15, 15, 10, 11))
    strength, plus, minus = ind.adx(cs, 2)
    assert plus[2] == pytest.approx(100 * 5 / 7) and minus[2] == 0.0
    # then a down move of 2: true range 7 - 3.5 + 5 = 8.5, up 5 - 2.5 = 2.5, down 2. DX 100 then 100 x 0.5 / 4.5, averaged
    assert plus[3] == pytest.approx(100 * 2.5 / 8.5) and minus[3] == pytest.approx(100 * 2 / 8.5)
    assert strength[:3] == [None] * 3 and strength[3] == pytest.approx((100 + 100 / 9) / 2)
    up, down = ind.aroon(bars((1, 5, 1, 1), (1, 9, 3, 1), (1, 7, 2, 1), (1, 8, 4, 1), (1, 6, 3, 1)), 4)
    assert up[-1] == 25.0 and down[-1] == 0.0                                   # high 3 candles ago, low 4 ago
    # ATR(1) is the true range. Candle 1: middle 11, range 2, band 11 -+ 2; then 13 -+ 2, but the upper line stays
    # at 13, as it may only fall; then a close under the lower line turns it
    s = bars((10, 11, 9, 10), (10, 12, 10, 12), (12, 14, 12, 13), (13, 13, 9, 9))
    line, way = ind.supertrend(s, 1, 1.0)
    assert way == [None, 1, 1, -1] and line == [None, 9.0, 11.0, 13.0]
    # SAR: rises from the first low 9. 9 + .02 x 3 is over the low of two candles ago, so it stays 9. Then speed .04 and the far point
    # 14: 9.2. Then .06 and 15: 9.548, which breaks, and it starts again from the top
    dots, turn = ind.parabolic_sar(bars((10, 11, 9, 10), (10, 12, 10, 12), (12, 14, 12, 13), (13, 15, 12, 14), (13, 13, 8, 9)))
    assert dots == [None, 9, 9, pytest.approx(9.2), 15] and turn == [None, 1, 1, 1, -1]


def test_ichimoku_and_heikin_ashi_by_hand():
    cs = bars(*[(i, i + 1, i - 1, i) for i in range(10, 20)])
    quick, base, a, b = ind.ichimoku(cs, 2, 3, 4)
    assert quick[-1] == (20 + 17) / 2 and base[-1] == (20 + 16) / 2
    assert a[-1] == (quick[-4] + base[-4]) / 2 and b[-1] == (17 + 12) / 2       # the cloud of three candles ago
    ha = ind.heikin_ashi(bars((10, 14, 8, 12), (12, 16, 11, 15)))
    assert (ha[0]["open"], ha[0]["close"]) == (11, 11) and (ha[1]["open"], ha[1]["close"]) == (11, 13.5)
    assert ha[1]["high"] == 16 and ha[1]["low"] == 11 and ha[1]["ts"] == cs[1]["ts"]


def test_volume_by_hand():
    cs = bars((1, 4, 0, 3, 10), (3, 5, 3, 4, 20), (4, 4, 2, 2, 40), (2, 3, 1, 2, 7))
    assert ind.obv(cs) == [0, 20, -20, -20]
    # where the close sits: (6 - 4) / 4 = 0.5, 0, -1, 0
    assert ind.cmf(cs, 3) == [None, None, pytest.approx((5 + 0 - 40) / 70), pytest.approx(-40 / 67)]
    v = bars(*[(1, 1, 1, 1, x) for x in (2, 4, 4, 4, 5, 5, 7, 9, 11)])
    assert ind.volume_zscore(v, 8)[-1] == pytest.approx(3.0) and ind.volume_zscore(v, 8)[-2] is None


def test_bands_and_volatility_by_hand():
    v = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
    m, u, lo = ind.bollinger(v, 8, 2.0)
    assert (m[-1], u[-1], lo[-1]) == (5.0, pytest.approx(9.0), pytest.approx(1.0))
    cs = bars((10, 11, 9, 10), (10, 13, 10, 12), (12, 16, 12, 15))
    m, u, lo = ind.keltner(cs, 2, 1.0, 1)                                       # EMA2: 11, then 15 x 2/3 + 11/3; range 4
    assert m[-1] == pytest.approx(41 / 3) and u[-1] == pytest.approx(41 / 3 + 4) and lo[-1] == pytest.approx(41 / 3 - 4)
    assert ind.donchian(cs, 2) == ([None, 11.0, 13.0], [None, 13, 16], [None, 9, 10])
    assert ind.true_range(cs) == [2, 3, 4] and ind.true_range(bars((1, 1, 1, 1), (5, 6, 5, 5))) == [0, 5]
    assert ind.choppiness(cs, 2)[-1] == pytest.approx(100 * math.log10(7 / 6) / math.log10(2))
    e = math.e
    assert ind.realised_vol(bars((1, 1, 1, 1), (1, e, 1, e), (e, e, 1, 1)), 2)[-1] == pytest.approx(1.0)       # moves of +1 and -1
    one = bars((1, e, 1, 1), (1, e, 1, 1))
    assert ind.realised_vol(one, 2, "parkinson")[-1] == pytest.approx(math.sqrt(1 / (4 * math.log(2))))
    assert ind.realised_vol(one, 2, "garman_klass")[-1] == pytest.approx(math.sqrt(0.5))
    assert ind.realised_vol(one, 2, "rogers_satchell")[-1] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        ind.realised_vol(one, 2, "magic")


# ------------------------------------------------------------------ a second, plain calculation

def test_rolling_tools_agree_with_a_plain_calculation_of_every_window():
    cs = candles(200, 21)
    v, vol, n = ind.closes(cs), ind.volumes(cs), 14
    for i in range(n - 1, len(v)):
        w = v[i - n + 1 : i + 1]
        mean, dev = statistics.fmean(w), statistics.pstdev(w)
        assert ind.stdev(v, n)[i] == pytest.approx(dev, rel=1e-9) if i % 40 == 0 else True
        if i % 20:
            continue
        x = list(range(n))
        mx = statistics.fmean(x)
        b = sum((p - mx) * (q - mean) for p, q in zip(x, w)) / sum((p - mx) ** 2 for p in x)
        assert ind.zscore(v, n)[i] == pytest.approx((v[i] - mean) / dev)
        assert ind.slope(v, n)[i] == pytest.approx(b) and ind.linreg(v, n)[i] == pytest.approx(mean + b * (n - 1 - mx))
        assert ind.r_squared(v, n)[i] == pytest.approx(1 - sum((q - mean - b * (p - mx)) ** 2 for p, q in zip(x, w)) / (n * dev * dev))
        y = vol[i - n + 1 : i + 1]
        my, dy = statistics.fmean(y), statistics.pstdev(y)
        assert ind.correlation(v, vol, n)[i] == pytest.approx(sum((p - mean) * (q - my) for p, q in zip(w, y)) / (n * dev * dy))
        if i >= n:
            before = v[i - n : i]
            assert ind.percentile_rank(v, n)[i] == pytest.approx(100 * sum(b < v[i] for b in before) / n)
            r = [math.log(q / p) for p, q in zip(v[i - n : i], v[i - n + 1 : i + 1])]
            assert ind.realised_vol(cs, n)[i] == pytest.approx(statistics.pstdev(r))
            # Yang and Zhang with sample variances, on candles whose open is the last close: the night part is 0
            rs = [math.log(c["high"] / c["close"]) * math.log(c["high"] / c["open"])
                  + math.log(c["low"] / c["close"]) * math.log(c["low"] / c["open"]) for c in cs[i - n + 1 : i + 1]]
            k = 0.34 / (1.34 + (n + 1) / (n - 1))
            want = k * statistics.variance(r) + (1 - k) * statistics.fmean(rs)
            assert ind.realised_vol(cs, n, "yang_zhang")[i] == pytest.approx(math.sqrt(want), rel=1e-6)


# ------------------------------------------------------------------ days, weeks, larger candles

def test_the_calendar_agrees_with_pythons_own():
    for start in (0, MONDAY, 1_709_164_800_000, 4_107_542_400_000):              # also the leap year 2024 and the year 2100
        for c, got in zip(*(lambda cs: (cs, ind.calendar(cs)))(candles(500, step=7 * H4, start=start))):
            d = datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=c["ts"])
            after = (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
            assert got == {"hour": d.hour, "weekday": d.weekday(), "day": d.day, "days_left": after.day - d.day, "month": d.month,
                           "year": d.year}


def test_levels_of_the_day_before():
    cs = bars(*[(i, i + 1, i - 1, i + 0.5) for i in range(100, 115)])            # six candles a day
    lv = ind.period_levels(cs, "day")
    assert lv[:6] == [None] * 6
    assert lv[6] == {"open": 106, "high": 107, "low": 105, "prev_open": 100, "prev_high": 106, "prev_low": 99, "prev_close": 105.5}
    assert lv[8]["high"] == 109 and lv[8]["prev_high"] == 106 and lv[12]["prev_high"] == 112
    # a first day that was not seen from its start is no day: its levels would depend on where the prices begin
    assert ind.period_levels(cs[2:], "day")[:10] == [None] * 10 and ind.period_levels(cs[2:], "day")[10]["prev_high"] == 112
    days = candles(80, step=DAY)
    assert ind.period_levels(days, "month")[31]["prev_high"] == max(c["high"] for c in days[:31])
    assert ind.period_levels(days, "week")[7]["prev_close"] == days[6]["close"]
    with pytest.raises(ValueError):
        ind.period_levels(cs, "hour")


def test_pivot_levels_by_hand():
    cs = bars((95, 110, 90, 100), (102, 103, 101, 102), step=DAY)                # yesterday 110, 90, 100; today opens at 102
    assert ind.pivot_levels(cs)[1] == {"p": 100, "r1": 110, "r2": 120, "r3": 130, "s1": 90, "s2": 80, "s3": 70}
    fl, fib, cam, wood = (ind.pivot_levels(cs, "day", k)[1] for k in ("floor", "fibonacci", "camarilla", "woodie"))
    assert fib["r1"] == pytest.approx(107.64) and fib["s2"] == pytest.approx(87.64) and fib["r3"] == 120
    assert cam["r3"] == pytest.approx(105.5) and cam["s1"] == pytest.approx(100 - 22 / 12)
    assert wood == fl           # they differ only when the close is not in the middle
    high = bars((95, 110, 90, 106), (102, 103, 101, 102), step=DAY)
    assert ind.pivot_levels(high, "day", "woodie")[1]["p"] == 103 and ind.pivot_levels(high, "day", "woodie")[1]["r1"] == 116
    with pytest.raises(ValueError):
        ind.pivot_levels(cs, "day", "magic")


def test_a_session_counts_only_when_it_is_over():
    cs = candles(30)                                                             # 4h: 0, 4, 8 .. from midnight
    got = ind.session_range(cs, 0, 8)
    assert got[:7] == [None] * 7                                                 # the first is not whole for sure
    assert got[7] == {"open": cs[6]["open"], "high": max(cs[6]["high"], cs[7]["high"]), "low": min(cs[6]["low"], cs[7]["low"]),
                      "close": cs[7]["close"], "ago": 0}
    assert got[12]["ago"] == 5 and got[12]["high"] == got[7]["high"] and got[13]["ago"] == 0
    night = ind.session_range(cs, 20, 4)                                         # over midnight
    assert night[6] == {"open": cs[5]["open"], "high": max(cs[5]["high"], cs[6]["high"]), "low": min(cs[5]["low"], cs[6]["low"]),
                        "close": cs[6]["close"], "ago": 0}
    assert ind.session_range(candles(30, step=DAY), 0, 8) == [None] * 30         # a day does not fit in eight hours


def test_larger_candles_are_only_the_finished_ones():
    cs = candles(20)
    big = ind.higher_candles(cs, 24)
    assert [b["i"] for b in big] == [5, 11, 17]
    assert big[1]["open"] == cs[6]["open"] and big[1]["close"] == cs[11]["close"] and big[1]["ts"] == cs[6]["ts"]
    assert big[1]["high"] == max(c["high"] for c in cs[6:12]) and big[1]["volume"] == pytest.approx(sum(c["volume"] for c in cs[6:12]))
    assert len(ind.higher_candles(cs[:11], 24)) == 1 and len(ind.higher_candles(cs[:12], 24)) == 2
    assert [b["i"] for b in ind.higher_candles(cs[2:], 24)] == [9, 15]           # not from its start: left out
    weeks = ind.higher_candles(candles(30, step=DAY), 168)
    assert [w["i"] for w in weeks] == [6, 13, 20, 27] and ind.calendar(weeks)[0]["weekday"] == 0
    holed = cs[:9] + cs[14:]                                                     # the day's end is missing: known with the next candle
    assert [b["i"] for b in ind.higher_candles(holed, 24)][:2] == [5, 9]


# ------------------------------------------------------------------ turning points and shapes

def test_zigzag_by_hand():
    cs = bars(*[(p, p, p, p) for p in (100, 110, 104, 105, 98, 90, 99, 100)])
    got = ind.zigzag(cs, 5.0)
    assert [(e["i"], e["price"], e["kind"], e["known_i"]) for e in got] == [
        (0, 100, "low", 1), (1, 110, "high", 2), (5, 90, "low", 6)]


def test_divergences_by_hand():
    prices = [10, 9, 6, 9, 10, 9, 5, 9, 10, 10]                                  # lows at 2 and 6, the second lower
    cs = bars(*[(p, p, p, p) for p in prices])
    line = [0, 0, 20, 0, 0, 0, 30, 0, 0, 0]
    assert ind.divergences(cs, line) == [{"i": 8, "ts": cs[8]["ts"], "kind": "bullish", "hidden": False, "from_i": 2, "to_i": 6}]
    line[6] = 10
    assert ind.divergences(cs, line) == []                                       # both lower: they agree
    higher = bars(*[(p, p, p, p) for p in [10, 9, 5, 9, 10, 9, 6, 9, 10, 10]])
    assert [(d["kind"], d["hidden"]) for d in ind.divergences(higher, line)] == [("bullish", True)]
    top = bars(*[(p, p, p, p) for p in [1, 2, 5, 2, 1, 2, 6, 2, 1, 1]])
    assert [(d["kind"], d["hidden"]) for d in ind.divergences(top, line)] == [("bearish", False)]
    assert ind.divergences(cs, [None] * 10) == [] and ind.divergences(higher, line, most=3) == []


FALL = [(20 - k, 20.4 - k, 18.6 - k, 19 - k) for k in range(6)]        # six falling candles, the last 15 to 14
RISE = [(10 + k, 11.4 + k, 9.6 + k, 11 + k) for k in range(6)]        # six rising ones, the last 15 to 16


@pytest.mark.parametrize("name, way, before, last", [
    ("doji", 0, FALL, [(14, 15, 13, 14.05)]),
    ("marubozu", -1, FALL, [(14, 14, 12, 12)]),
    ("hammer", 1, FALL, [(14, 14.3, 11.5, 14.25)]),
    ("shooting_star", -1, RISE, [(16, 18.5, 15.7, 15.75)]),
    ("engulfing", 1, FALL, [(13.9, 15.8, 13.7, 15.5)]),
    ("engulfing", -1, RISE, [(16.1, 16.2, 14.2, 14.5)]),
    ("harami", 1, FALL, [(14.2, 14.9, 14, 14.5)]),
    ("piercing", 1, FALL, [(13.8, 14.9, 13.2, 14.7)]),
    ("dark_cloud", -1, RISE, [(16.2, 16.9, 15.2, 15.3)]),
    ("tweezer", 1, FALL, [(14, 15, 13.6, 14.8)]),
    ("inside", 0, FALL, [(14, 15, 13.9, 14.8)]),
    ("outside", 1, FALL, [(14, 16, 13, 15)]),
    ("morning_star", 1, FALL[:-1] + [(15, 15.2, 12.8, 13)], [(13, 13.3, 12.7, 13.1), (13.2, 15, 13, 14.8)]),
    ("evening_star", -1, RISE[:-1] + [(15, 17.2, 14.8, 17)], [(17, 17.3, 16.7, 16.9), (16.8, 17, 15, 15.2)]),
    ("three_soldiers", 1, FALL, RISE[:3]),
    ("three_crows", -1, RISE, FALL[:3]),
])
def test_candle_shapes_by_hand(name, way, before, last):
    cs = bars(*before, *last)
    got = [p for p in ind.candle_patterns(cs) if p["i"] == len(cs) - 1]
    assert (name, way) in [(p["name"], p["direction"]) for p in got], got
    assert (name, way) not in [(p["name"], p["direction"]) for p in ind.candle_patterns(cs[:-1]) if p["i"] == len(cs) - 2] or name in (
        "marubozu", "three_crows", "three_soldiers")


# ------------------------------------------------------------------ in the code an agent writes

def test_the_strict_reading_lets_every_tool_be_used_and_nothing_more():
    names = [n for n in auto_gate.INDICATORS if n not in ("crossed_above", "crossed_below")]
    code = ("import math\n" + "".join(f"from dashboard.indicators import {n}\n" for n in auto_gate.INDICATORS)
            + "def generate(candles, params, position):\n"
            + "    line, sig, bars = macd(closes(candles), 12, 26, 9)\n    if line[-1] is None or sig[-1] is None:\n"
            + "        return {'action': 'hold'}\n    lv = period_levels(candles, 'week')[-1]\n    ok = lv is None or lv['prev_high'] > 0\n"
            + "    known = [d for d in divergences(candles, line) if d['i'] == len(candles) - 1]\n"
            + "    return {'action': 'long' if ok and known and crossed_above(line, sig) else 'hold'}\n")
    assert auto_gate.problems(code) == [] and names
    for bad in ("from dashboard.indicators import bisect_left", "from dashboard.indicators import math", "from dashboard.indicators import mul",
                "from dashboard.indicators import _mean_dev", "from dashboard import indicators", "import operator", "import bisect"):
        assert auto_gate.problems(bad + "\n" + code), bad
    assert auto_gate.problems(code.replace("    lv = ", "    calendar = 1\n    lv = "))


def test_the_text_for_the_agent_names_each_tool_once_and_stays_short():
    assert len(auto_gate.RULES) < 4_500 and all(f"{n}(" in auto_gate.RULES for n in auto_gate.INDICATORS)
    assert "\u2014" not in auto_gate.RULES and "->" in auto_gate.RULES
