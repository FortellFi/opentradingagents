---
name: ma-envelope-reversion
timeframe: 4h
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
lookback: 300
params:
  ma_period: 20
  envelope_pct: 5.0
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, envelope]
---

# Fixed-percentage MA envelope

Draw a line 5% below a 20-period moving average and buy when price touches it; sell when
price comes back to the average itself. The band is a flat percentage, not a volatility-based
one, which sounds crude and is the point: when markets get wild the band does not widen with
them, so the strategy fires more often exactly when moves are large. The stop goes 2 x ATR
below entry, since a 5% stretch below the average can become a 25% one.

**When it works:** ranging crypto markets with regular overshoots. Across the tested set this
plain percentage band actually beat the adaptive, volatility-scaled versions on a
risk-adjusted basis, which is a useful reminder that more machinery is not more edge.

**When it fails:** a trend, and harder than the adaptive versions do. A fixed band cannot
widen to get out of the way of a crash, so in a fast decline it triggers on the first 5%, the
second 5% and the third. The percentage also needs re-tuning per asset — 5% on Bitcoin is a
different event from 5% on a stablecoin pair — and a figure tuned on past data is a figure
tuned to the past.

**Evidence:** across 78 crypto backtests, "percentage distance from MA" was the best
mean-reversion signal on a risk-adjusted basis, beating the adaptive band versions. The same
source notes it needs per-asset re-tuning, which is where overfitting creeps in.
