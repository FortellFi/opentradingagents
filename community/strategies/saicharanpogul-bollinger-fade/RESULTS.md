# Results, saicharanpogul-bollinger-fade

> Results are hypothetical. A backtest is not evidence of future returns and does not predict
> them, and nothing here is investment advice. The numbers below are one costed backtest on
> historical data, reported in full, losers included.

## Pre-registered test (written before the backtest was run)

| Field | Value |
|---|---|
| Rule | close above the 20-period, 2.0-sigma upper Bollinger band: short; stop 1.0 ATR(14), target 2.0 ATR(14); 24-bar time limit |
| Params | bb_period=20, bb_mult=2.0, atr_period=14, stop_mult=1.0, take_mult=2.0 |
| Market | OPENUSDT (spot candles) |
| Timeframe | 1h |
| Data source | Binance public klines (`GET /api/v3/klines`, no key), saved to CSV |
| Period | 2026-08-15 05:00 UTC to 2026-12-18 03:00 UTC, 2999 closed 1h bars |
| In-sample / out-of-sample split | first 70% in-sample, last 30% out-of-sample (engine default `oos_fraction=0.3`); OOS begins ~2026-11-10 16:00 UTC |
| Costs | 10 bps fee + 5 bps slippage per side (charged on every fill) |
| Sizing | 1.0% of equity risked to the stop, max 1.0x leverage (engine defaults) |

The parameters are fixed from a running mean-reversion rule and are **not tuned** here. The
out-of-sample tail was not looked at before this file was written, and is not tuned after.
This rule is short only, so it trades far less often than a two-sided rule.

## Measured (filled in after the single run)

Command:

```
opentradingagents backtest saicharanpogul-bollinger-fade --symbol OPENUSDT \
  --data csv:OPENUSDT_1h.csv --fee-bps 10 --slippage-bps 5
```

### Full period (with costs)

| Metric | Value |
|---|---|
| Trades | 90 |
| Return | -12.97% |
| Max drawdown | 14.96% |
| Sharpe | -1.531 |
| Profit factor | 0.788 |
| Win rate | 36.67% |

### Out-of-sample tail (last 30%, with costs)

| Metric | Value |
|---|---|
| Trades | 27 |
| Return | -6.19% |
| Profit factor | 0.68 |
| Win rate | 33.33% |

### Engine verdict

**fail.** Missed `sharpe_min` (-1.531 vs 1.0) and `profit_factor_min` (0.788 vs 1.2). The
drawdown (14.96%) stayed just inside the 15.0% limit.

## Honest read

This is a **losing** result, and it is reported in full because a failed test is the most
useful kind to share. Fading closes above the 2-sigma upper band on OPENUSDT loses with costs
on, both over the full 90 trades (-12.97%, profit factor 0.788, win rate 37%) and on the
untuned out-of-sample tail (-6.19% over 27 trades, profit factor 0.68, which is worse than
the in-sample part). Shorting upside stretches is exactly the wrong trade when those
stretches are the start of a move rather than an overshoot, and the costs then compound the
error.

What this shows: this short-only band fade, with these exact stops and time limit, did not
survive costs on this single market over this single period, and the out-of-sample tail was
no kinder. What it does NOT show: that band fades never work. One market, one period, one
parameter set, no tuning. Results are hypothetical and not investment advice.
