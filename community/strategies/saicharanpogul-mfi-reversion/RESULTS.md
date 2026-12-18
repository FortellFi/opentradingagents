# Results, saicharanpogul-mfi-reversion

> Results are hypothetical. A backtest is not evidence of future returns and does not predict
> them, and nothing here is investment advice. The numbers below are one costed backtest on
> historical data, reported in full, losers included.

## Pre-registered test (written before the backtest was run)

| Field | Value |
|---|---|
| Rule | MFI(14) < 20 long, > 80 short (fade); stop 2.0 ATR(14), target 4.0 ATR(14); 24-bar time limit |
| Params | mfi_period=14, lower=20, upper=80, atr_period=14, stop_mult=2.0, take_mult=4.0 |
| Market | ARBUSDT |
| Timeframe | 1h |
| Data source | Binance public klines (`GET /api/v3/klines`, no key), saved to CSV |
| Period | 2026-08-15 05:00 UTC to 2026-12-18 03:00 UTC, 2999 closed 1h bars |
| In-sample / out-of-sample split | first 70% in-sample, last 30% out-of-sample (engine default `oos_fraction=0.3`); OOS begins ~2026-11-10 16:00 UTC |
| Costs | 10 bps fee + 5 bps slippage per side (charged on every fill) |
| Sizing | 1.0% of equity risked to the stop, max 1.0x leverage (engine defaults) |

Same market, period, split and costs as `saicharanpogul-rsi-reversion`, for comparability.
The parameters are fixed from a running mean-reversion rule and are **not tuned** here. The
out-of-sample tail was not looked at before this file was written, and is not tuned after.

## Measured (filled in after the single run)

Command:

```
opentradingagents backtest saicharanpogul-mfi-reversion --symbol ARBUSDT \
  --data csv:ARBUSDT_1h.csv --fee-bps 10 --slippage-bps 5
```

### Full period (with costs)

| Metric | Value |
|---|---|
| Trades | 82 |
| Return | -10.39% |
| Max drawdown | 16.36% |
| Sharpe | -1.642 |
| Profit factor | 0.771 |
| Win rate | 37.80% |

### Out-of-sample tail (last 30%, with costs)

| Metric | Value |
|---|---|
| Trades | 22 |
| Return | -2.04% |
| Profit factor | 0.821 |
| Win rate | 45.45% |

### Engine verdict

**fail.** Missed `sharpe_min` (-1.642 vs 1.0), `max_drawdown_pct` (16.36% vs 15.0%) and
`profit_factor_min` (0.771 vs 1.2).

## Honest read

This is a **losing** result, and it is reported in full because a failed test is the most
useful kind to share. Over this ARBUSDT window the rule loses with costs on, both over the
full 82 trades (-10.39%, profit factor 0.771, win rate 38%) and on the untuned out-of-sample
tail (-2.04% over 22 trades, profit factor 0.821, win rate 45%). The out-of-sample tail is
less bad than the full period, but it still loses, so it is not evidence of an edge. A
volume-weighted flow fade behaves like the RSI fade on the same market: it bleeds in a
trending or falling regime, which is the backdrop here.

What this shows: an MFI(14) 20/80 fade, with these exact stops and time limit, did not
survive costs on this single market over this single period. What it does NOT show: that the
idea is worthless everywhere. One market, one period, one parameter set, no tuning. Results
are hypothetical and not investment advice.
