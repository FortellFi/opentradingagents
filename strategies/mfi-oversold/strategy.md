---
name: mfi-oversold
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 400
params:
  mfi_period: 14
  entry_level: 20
  exit_level: 80
  trend_sma: 200
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, volume]
---

# Money Flow Index oversold

The Money Flow Index is RSI with volume bolted on: up days and down days are weighted by how
much actually traded, so a quiet drift lower counts for less than a heavy sell-off. This
strategy buys when MFI crosses back above 20 — oversold, but with real participation behind
it — provided price is above its 200-period average, and exits when MFI reaches 80. The stop
sits 2 x ATR below entry.

**When it works:** markets with trustworthy, centralised volume, where a volume-weighted
oscillator genuinely tells you something an unweighted one does not. The 200-period trend
gate does most of the heavy lifting, as it does for every short-term reversion rule here.

**When it fails:** trends, like every oversold buy — and additionally wherever volume is
unreliable. Reported volume is weak on FX and fragmented across crypto venues, so on those
markets the volume weighting adds noise rather than information. The ATR stop is what keeps
a run of oversold readings from compounding into a large loss.

**Evidence:** a 23,524-trade test rated it usable but not dominant. The source explicitly
warns it needs trustworthy volume and is weak on FX and fragmented crypto.
