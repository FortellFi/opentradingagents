# Results, saicharanpogul-rsi-reversion

> Results are hypothetical. A backtest is not evidence of future returns and does not predict
> them, and nothing here is investment advice. The numbers below are one costed backtest on
> historical data, reported in full, losers included.

## Pre-registered test (written before the backtest was run)

| Field | Value |
|---|---|
| Rule | RSI(14) < 30 long, > 70 short; stop 1.0 ATR(14), target 2.0 ATR(14); 24-bar time limit |
| Params | rsi_period=14, lower=30, upper=70, atr_period=14, stop_mult=1.0, take_mult=2.0 |
| Market | ARBUSDT (Arbitrum perp proxy, spot candles) |
| Timeframe | 1h |
| Data source | Binance public klines (`GET /api/v3/klines`, no key), saved to CSV |
| Period | 2026-08-15 05:00 UTC to 2026-12-18 03:00 UTC, 2999 closed 1h bars |
| In-sample / out-of-sample split | first 70% in-sample, last 30% out-of-sample (engine default `oos_fraction=0.3`); OOS begins ~2026-11-10 16:00 UTC |
| Costs | 10 bps fee + 5 bps slippage per side (charged on every fill) |
| Sizing | 1.0% of equity risked to the stop, max 1.0x leverage (engine defaults) |

The parameters are fixed from a running mean-reversion rule and are **not tuned** here. The
out-of-sample tail was not looked at before this file was written, and is not tuned after.

## Measured (filled in after the single run)

Command:

```
opentradingagents backtest saicharanpogul-rsi-reversion --symbol ARBUSDT \
  --data csv:ARBUSDT_1h.csv --fee-bps 10 --slippage-bps 5
```

### Full period (with costs)

| Metric | Value |
|---|---|
| Trades | 126 |
| Return | -17.85% |
| Max drawdown | 26.12% |
| Sharpe | -1.928 |
| Profit factor | 0.776 |
| Win rate | 34.13% |

### Out-of-sample tail (last 30%, with costs)

| Metric | Value |
|---|---|
| Trades | 36 |
| Return | -5.01% |
| Profit factor | 0.778 |
| Win rate | 33.33% |

### Engine verdict

**fail.** Missed `sharpe_min` (-1.928 vs 1.0), `max_drawdown_pct` (26.12% vs 15.0%) and
`profit_factor_min` (0.776 vs 1.2).

## Honest read

This is a **losing** result, and it is reported in full because a failed test is the most
useful kind to share. Over this ARBUSDT window the rule loses with costs on, both over the
full 126 trades (-17.85%, profit factor 0.776, win rate 34%) and on the untuned
out-of-sample tail (-5.01% over 36 trades, profit factor 0.778). The win rate near 34% is
what a 2:1 target-to-stop rule needs just to break even before costs; below that, and with
10 bps + 5 bps charged per side, it bleeds.

What this shows: a plain RSI(14) 30/70 fade, with these exact stops and time limit, did not
survive costs on this single market over this single period. What it does NOT show: that the
idea is worthless everywhere. It is one market, one period, one parameter set, no tuning. A
mean-reversion fade is expected to lose in a trending or falling regime, which is the
backdrop here. Treat the number as evidence against this exact rule on this exact market, not
as a verdict on mean reversion. Results are hypothetical and not investment advice.
