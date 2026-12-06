---
name: fisher-transform-reversal
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  period: 10
  extreme_level: 1.5
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, oscillator]
---

# Fisher transform reversal

The Fisher transform reshapes price into something closer to a bell curve: readings in the
middle get squashed together and the extremes get stretched out into sharp spikes, which
turns a vague "it's rolling over" into a single identifiable event. This strategy only acts
after the indicator has reached an extreme: once a reading below -1.5 is on the board, it
buys when the Fisher line crosses back above its trigger line, and it exits at the opposite
extreme. The stop goes 2 x ATR below entry.

**When it works:** at sharp turns, which it detects earlier and more cleanly than most
oscillators, and it barely cares what period you give it, so there is little to overfit.

**When it fails:** trends, as all reversion does — and specifically whenever you ignore the
extreme-reading precondition. Crossings in the middle of the range are chop by construction,
not signals, so a version that trades every cross will trade mostly noise.

**Evidence:** the catalog credits it with the earliest clean turn detection and near-zero
parameter sensitivity, and states Ehlers' hard rule that only crossings after an extreme are
tradable. No performance figures are given, so there is no independent test in the source
research.
