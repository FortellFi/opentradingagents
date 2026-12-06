---
name: connors-rsi2
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 400
params:
  rsi_period: 2
  entry_level: 10
  exit_level: 70
  trend_sma: 200
  atr_period: 14
  atr_stop: 2.5
tags: [idea, mean-reversion, rsi, regime-filter]
---

# Connors RSI(2) behind a 200-day gate

This buys a very short-term panic, but only in a market that is still healthy overall. Two
things must be true on the daily close: price is above its 200-day average (the long-term
uptrend is intact), and a 2-period RSI — an extremely twitchy version of the usual
oscillator — has dropped under 10, meaning the last two days were almost all selling. It
exits when RSI(2) comes back above 70, which is often only one to four days later. The
original rules have no stop at all; this version adds one at 2.5 x ATR below entry, because
without it a single trade can run against you until the account is gone.

**When it works:** shallow, fast pullbacks inside a longer uptrend, where sellers exhaust in
a couple of days and buyers step straight back in. The 200-day gate is what makes it work at
all — the same signal without it is close to useless.

**When it fails:** a trend change. When the 200-day average is finally broken, the last few
trades before the gate switches off are taken into a real decline, and that is exactly when
the ATR stop is the only thing between this and ruin. It is also in the market only 8-10% of
the time, so it can easily trail buy-and-hold on total return.

**Evidence:** Alvarez, 88,750 trades on Russell 3000 stocks 2001-2018: average 0.52% per
trade over the full period but only 0.33% in the last two years — the edge is degrading in
size, not in win rate. The trap: average win ~1.22% against average loss ~2.10% needs ~63%
winners and only gets ~71%, so a one or two point drop in win rate flips it negative. On SPY
the gated version gave 181 trades, 82% wins and -13.8% drawdown versus -55.2% buy-and-hold.
Note that adding a stop empirically *reduced* average return in that data; we accept that
cost to avoid an unbounded loss.
