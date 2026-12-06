---
name: liquidity-sweep-reversal
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 50
tags: [levels, idea]
---

# Liquidity sweep reversal

Price pushes beyond a prior swing high where stop orders rest, then closes back below it in the same
candle: the taught read is that the breakout failed and the trapped buyers' exits fuel a reversal, so
you sell that close, stop above the wick tip, targeting the opposite side of the range. The geometry
is the best in this whole family — the invalidation is a single unambiguous price — but the direction
is the problem, and the evidence below says it may be backwards.

**When it works:** resting stops beyond obvious swings genuinely exist, so the sweep is a real event
rather than a drawn line, and the wick tip gives a hard, tight, objective stop.

**When it fails:** if the sweep is the start of a real breakout rather than a trap, you are short into
a trend with a stop a few ticks away. The only systematic test available says this is the normal case,
not the exception.

**Evidence:** the source research found the taught version does not work: **liquidity sweeps predicted
continuation 65 of 66 times — the opposite sign to the fade being taught.** The research's own
recommendation is that the tradable form of this setup is break-and-retest continuation, and that
nobody should build the fade without re-deriving the sign themselves.
