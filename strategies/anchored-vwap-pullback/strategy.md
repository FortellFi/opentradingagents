---
name: anchored-vwap-pullback
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 400
params:
  anchor_lookback: 60
tags: [volume, trend, pullback, idea]
---

# Anchored VWAP pullback

A VWAP started from a specific event is the average entry price of everyone who has traded
since - a crowd breakeven line, not a fair-value band. Anchor it by rule, at the highest
high of the last 60 bars, and recompute from that bar forward. If price is above a rising
anchored VWAP, go long on the first pullback that touches it and closes back above; exit on
a close below it, or when a new anchor forms. The stop sits just under the pullback's low,
a short distance below the line, because the line is the thesis: below it the crowd is
underwater and the reason to be long is gone.

**When it works:** after a decisive break to new highs, where the line marks the price that
late buyers need to defend. The invalidation is unusually clean.

**When it fails:** the anchor choice does most of the work, and a badly placed anchor
produces a line nobody is watching. Crypto venue volume is fragmented across exchanges and
partly wash-traded, so the weighting is only as good as the one venue's candles you compute
it from.

**Evidence:** The catalog credits this with a falsifiable mechanism - the crowd's breakeven
price - but warns that anchor selection makes it nearly unbacktestable unless anchors are
rule-generated, which is why the anchor here is a mechanical 60-bar high. No independent
test in the source research.
