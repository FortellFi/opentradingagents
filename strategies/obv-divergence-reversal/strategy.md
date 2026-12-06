---
name: obv-divergence-reversal
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  swing_lookback: 20
tags: [volume, mean-reversion, idea]
---

# OBV divergence reversal

On-balance volume assigns each bar's whole volume to buyers or sellers from the sign of the
close and cumulates it, so a new price high that OBV does not confirm says the push happened
on less participation than the last one. Mark a divergence when price makes a higher high
than the previous 20-bar swing high while OBV makes a lower high; the entry is not the
divergence itself but the subsequent close below the prior swing low. Exit at the prior
swing high on the other side, or when a new confirmed extreme forms. The stop goes above the
diverging high, which is the price that invalidates the whole read.

**When it works:** at well-defined swing extremes after an extended run, where a genuine
loss of participation precedes the turn.

**When it fails:** the buy/sell split is a guess from bar shape, so OBV is an approximation
of real aggressor-side data and divergences are extremely common - most of them resolve by
the trend simply continuing. Crypto venue volume is fragmented and partly wash-traded, which
corrupts the cumulation itself. Treat this as a filter on another signal, not a standalone
trigger.

**Evidence:** The catalog is blunt: the buy/sell split is a pre-tick-data approximation of
cumulative volume delta, there is no credible standalone backtest, and the family survives
in machine-learning feature sets rather than as a rule - "filter, never trigger."
