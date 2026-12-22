"""Price-structure primitives: what the Library's most-used indicators are built from."""
import pytest

from dashboard import indicators as ind


def bar(o, h, l, c, ts=0, v=1.0):
    return {"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": v}


def series(*ohlc):
    return [bar(*x, ts=i * 3_600_000) for i, x in enumerate(ohlc)]


# ----------------------------------------------------------------- swings

def test_a_pivot_needs_the_bars_after_it_to_exist():
    """The rule everything here rests on. A swing high at the newest bar is a lookahead: it
    would backtest beautifully and lose money, because nobody could have known."""
    c = series((1, 2, 1, 1), (1, 3, 1, 1), (1, 9, 1, 1), (1, 4, 1, 1), (1, 2, 1, 1))
    highs = [s for s in ind.swings(c, left=2, right=2) if s["kind"] == "high"]
    assert [s["i"] for s in highs] == [2]
    # the same series with the confirming bars missing yields nothing at all
    assert ind.swings(c[:3], left=2, right=2) == []


def test_the_newest_bars_never_hold_a_pivot():
    c = [bar(1, 10 - abs(i - 10), 1, 1, ts=i * 1000) for i in range(21)]
    piv = ind.swings(c, left=2, right=2)
    assert max(s["i"] for s in piv) <= len(c) - 1 - 2


def test_a_plateau_is_not_a_pivot():
    """Two equal highs side by side are not a peak, or every flat stretch becomes a signal."""
    c = series((1, 5, 1, 1), (1, 5, 1, 1), (1, 5, 1, 1), (1, 5, 1, 1), (1, 5, 1, 1))
    assert [s for s in ind.swings(c) if s["kind"] == "high"] == []


# ----------------------------------------------------------------- fair value gaps

def test_a_bullish_gap_is_where_price_skipped_upward():
    c = series((1, 2, 1, 2), (3, 6, 3, 5), (4, 7, 4, 6))
    gaps = ind.fair_value_gaps(c)
    assert len(gaps) == 1
    assert gaps[0]["kind"] == "bullish" and gaps[0]["bottom"] == 2 and gaps[0]["top"] == 4
    assert gaps[0]["filled_i"] is None          # still open


def test_a_gap_records_when_it_was_filled():
    c = series((1, 2, 1, 2), (3, 6, 3, 5), (4, 7, 4, 6), (4, 5, 1, 2))
    gap = ind.fair_value_gaps(c)[0]
    assert gap["filled_i"] == 3


def test_a_bearish_gap_is_the_mirror():
    c = series((6, 7, 5, 6), (3, 4, 2, 3), (2, 3, 1, 2))
    gap = ind.fair_value_gaps(c)[0]
    assert gap["kind"] == "bearish" and gap["bottom"] == 3 and gap["top"] == 5


def test_touching_candles_leave_no_gap():
    c = series((1, 3, 1, 2), (3, 5, 3, 4), (3, 6, 3, 5))
    assert ind.fair_value_gaps(c) == []


# ----------------------------------------------------------------- structure

def test_the_first_break_is_a_break_not_a_change():
    """With no trend yet there is nothing to reverse, so it is a break of structure."""
    c = series((1, 2, 1, 1), (1, 3, 1, 1), (1, 9, 1, 2), (1, 4, 1, 2), (1, 3, 1, 2),
               (1, 11, 1, 10))
    ev = ind.structure(c)
    assert ev and ev[0]["kind"] == "bos" and ev[0]["direction"] == "up"


def test_breaking_the_other_way_after_a_trend_is_a_change_of_character():
    """The distinction is the point: a break the way you were already facing confirms, the
    other one warns.

    Note the shape this needs -- a straight line up has no pivots at all, because no bar in
    it is higher than the bars after it. Structure only exists where price zigzags.
    """
    highs = [2, 3, 9, 4, 3, 11, 12, 13, 10, 11, 12, 9]
    lows = [1, 1, 1, 1, 1, 5, 6, 7, 2, 3, 4, 0.5]
    closes = [1, 1, 2, 2, 2, 10, 11, 12, 3, 4, 5, 1]
    c = [bar(closes[i], highs[i], lows[i], closes[i], ts=i * 1000)
         for i in range(len(highs))]
    kinds = [(e["kind"], e["direction"]) for e in ind.structure(c)]
    assert ("bos", "up") in kinds        # first break, with no trend yet to reverse
    assert ("choch", "down") in kinds    # then back through the swing low, against the trend


# ----------------------------------------------------------------- order blocks

def test_an_order_block_is_the_last_opposite_candle_before_the_break():
    c = series((1, 2, 1, 1), (1, 3, 1, 1), (1, 9, 1, 2), (1, 4, 1, 2),
               (5, 5, 2, 3),                       # the down candle the move started from
               (3, 12, 3, 11))                     # breaks above the swing high
    obs = ind.order_blocks(c)
    assert obs and obs[0]["kind"] == "bullish"
    assert obs[0]["i"] == 4 and obs[0]["top"] == 5 and obs[0]["bottom"] == 2


def _two_breaks():
    """A swing high at bar 2 broken at bar 5 by a close that stays above it; then a newer
    swing high at bar 5, confirmed at bar 7, broken at bar 8. The only down candle before both
    breaks is bar 4."""
    return series((1, 2, 1, 1), (1, 3, 1, 1), (1, 9, 1, 2), (1, 4, 1, 2),
                  (5, 5, 2, 3),                 # the down candle both moves started from
                  (3, 11, 3, 10),               # breaks the swing high at 9
                  (10, 10.5, 9.5, 10.2), (10.2, 10.4, 10, 10.3),   # still above 9: no new break
                  (10.3, 13, 10.3, 12))         # breaks the newer swing high at 11


def test_a_broken_swing_is_used_up():
    """A swing breaks once. Closes that stay beyond it are not a new break: the next event
    needs a newer swing, as the Library's break-of-structure article says (re-anchor after)."""
    ev = ind.structure(_two_breaks())
    assert [(e["i"], e["direction"], e["level"]) for e in ev] == [(5, "up", 9), (8, "up", 11)]


def test_one_order_block_per_candle():
    obs = ind.order_blocks(_two_breaks())
    assert [(o["i"], o["kind"], o["broke_at_i"]) for o in obs] == [(4, "bullish", 5)]


# ----------------------------------------------------------------- liquidity

def test_equal_highs_become_one_level_with_its_touches():
    """Two swings at the same price are where stops pile up, so they are worth one level
    rather than two pivots. Both have to be confirmable swings to count."""
    highs = [2, 3, 10, 4, 3, 5, 6, 10.005, 4, 3]
    c = [bar(2, highs[i], 1, 2, ts=i * 1000) for i in range(len(highs))]
    levels = [x for x in ind.liquidity_levels(c, tolerance_pct=0.5) if x["kind"] == "high"]
    assert levels and levels[0]["touches"] == 2
    assert 10 <= levels[0]["price"] <= 10.01
    assert levels[0]["swept_i"] is None          # never traded through afterwards


def test_a_single_swing_is_not_a_liquidity_level():
    c = series((1, 2, 1, 1), (1, 3, 1, 1), (1, 9, 1, 2), (1, 4, 1, 2), (1, 3, 1, 2))
    assert [x for x in ind.liquidity_levels(c) if x["kind"] == "high"] == []


# ----------------------------------------------------------------- volume profile

def test_the_busiest_price_is_where_the_volume_was():
    c = [bar(10, 10.5, 9.5, 10, ts=i * 1000, v=1.0) for i in range(20)]
    c += [bar(20, 20.5, 19.5, 20, ts=(20 + i) * 1000, v=50.0) for i in range(3)]
    vp = ind.volume_profile(c, rows=24)
    assert 19 < vp["poc"] < 21                     # the heavy prices, not the many bars
    assert vp["val"] <= vp["poc"] <= vp["vah"]


def test_the_value_area_holds_most_of_the_trade():
    c = [bar(10 + i * 0.1, 10 + i * 0.1, 10 + i * 0.1, 10 + i * 0.1, ts=i * 1000, v=1.0)
         for i in range(50)]
    vp = ind.volume_profile(c, rows=20, value_area=0.7)
    inside = sum(r["volume"] for r in vp["rows"] if r["low"] >= vp["val"] and r["high"] <= vp["vah"])
    assert inside >= 0.6 * vp["total_volume"]


def test_no_candles_is_not_a_crash():
    assert ind.volume_profile([])["poc"] is None


# ----------------------------------------------------------------- vwap

def test_vwap_resets_each_session():
    day = 86_400_000
    c = [bar(10, 10, 10, 10, ts=0, v=1.0), bar(20, 20, 20, 20, ts=3_600_000, v=1.0),
         bar(100, 100, 100, 100, ts=day, v=1.0)]
    v = ind.vwap(c, session_ms=day)
    assert v[0] == 10 and v[1] == 15               # averaged within the first day
    assert v[2] == 100                             # a new day starts over


def test_vwap_can_run_from_the_first_candle_instead():
    c = [bar(10, 10, 10, 10, ts=0, v=1.0), bar(20, 20, 20, 20, ts=86_400_000, v=1.0)]
    assert ind.vwap(c, session_ms=None)[-1] == 15


def test_vwap_is_weighted_by_volume_not_by_bars():
    c = [bar(10, 10, 10, 10, ts=0, v=1.0), bar(20, 20, 20, 20, ts=1000, v=9.0)]
    assert ind.vwap(c)[-1] == pytest.approx(19.0)
