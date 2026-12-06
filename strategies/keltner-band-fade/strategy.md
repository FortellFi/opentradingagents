---
name: keltner-band-fade
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  period: 20
  atr_mult: 2.0
  trend_ma: 200
tags: [volatility, mean-reversion, idea]
---

# Keltner band fade to the basis

A close outside a volatility band is a statistical stretch, and the cheap version of the
trade is to fade it back to the middle, not to the far band. Take a 20-period EMA basis
with bands at 2 x ATR. When price closes below the lower band while the 200-period MA is
flat or rising, go long and exit at the basis; mirror it for shorts. The stop sits a full
band width beyond the entry close, so a market that keeps stretching takes you out instead
of compounding.

**When it works:** ranging and rotational markets, where price keeps being pulled back to
its own average. Hit rate is high and the holding time is short.

**When it fails:** trends. In a downtrend price never returns to the upper band and barely
reaches the basis, so the exit rule strands you while the stop fires again and again. The
trend filter is not optional here.

**Evidence:** The catalog reports SPX 561 trades at about 0.5% average with 23% drawdown,
large caps near 58% win and roughly 11% CAGR at -18% drawdown, and BTC variants around 50%
CAGR at 34% time in market. It also flags the trap: these systems fail hard in trends and
need a volatility-regime gate, and unstopped mean reversion is short gamma - it buys every
down day into a crash.
