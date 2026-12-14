# Results — example-sma-cross

**This is an example on synthetic fixture data, not a track record.** The numbers below come
from the bundled `tests/fixtures/community/fixtures/sample-1h.csv`, which is a deterministic synthetic
series generated to exercise the code path — not a real market. They prove the strategy
*runs* and are honest about costs; they are **not** evidence that the idea works. A real
submission reports a costed backtest on a real market over an out-of-sample period.

## What was run

| Field | Value |
|---|---|
| Data source | `csv:tests/fixtures/community/fixtures/sample-1h.csv` (synthetic, bundled) |
| Market | BTCUSDT (label only — fixture is synthetic) |
| Timeframe | 1h |
| Bars | 260 |
| Costs | 10 bps fee + 5 bps slippage per side (WITH costs) |
| Params | fast=10, slow=30, atr=14, atr_mult=2.0 |

Command:

```
opentradingagents backtest example-sma-cross --symbol BTCUSDT \
  --data csv:tests/fixtures/community/fixtures/sample-1h.csv --fee-bps 10 --slippage-bps 5
```

## Full period (with costs)

| Metric | Value |
|---|---|
| Trades | 4 |
| Return | +46.62% |
| Max drawdown | 4.02% |
| Sharpe | 55.75 |
| Win rate | 100% |

## Out-of-sample tail (last 30%, with costs)

| Metric | Value |
|---|---|
| Trades | 1 |
| Return | +18.06% |

## Honest read

The engine's verdict is **fail**: only 4 trades, far below the default `trades_min` of 80 —
far too few to tell skill from luck, and on synthetic data to begin with. The glowing return
and Sharpe are artefacts of a short, upward-drifting synthetic series and must not be read as
an edge. This file exists to show the required shape of a `RESULTS.md`: data source, market,
dates/bars, costs, the untuned out-of-sample period, and a plain-words honest read.
