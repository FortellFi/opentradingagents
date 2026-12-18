# Results, saicharanpogul-fortell-eval-pipeline

> Results are hypothetical. A backtest is not evidence of future returns and does not predict
> them, and nothing here is investment advice. No runner exists yet, so this summarises the
> pipeline's strategies' own costed, out-of-sample backtests. Losers are included; both of
> these are losers.

A pipeline's results summarise its strategies' costed backtests. Each number below is the
single costed, out-of-sample run reported in the strategy's own `RESULTS.md`, on real
Binance 1h klines over 2026-08-15 05:00 UTC to 2026-12-18 03:00 UTC (2999 bars; the last 30%
is the untuned out-of-sample tail). Costs: 10 bps fee + 5 bps slippage per side.

| Strategy | Market | Full trades | Full return | Full profit factor | OOS trades | OOS return | Verdict |
|---|---|---|---|---|---|---|---|
| saicharanpogul-rsi-reversion | ARBUSDT 1h | 126 | -17.85% | 0.776 | 36 | -5.01% | fail |
| saicharanpogul-mfi-reversion | ARBUSDT 1h | 82 | -10.39% | 0.771 | 22 | -2.04% | fail |

Both rules run on ARBUSDT and both **fail** with costs on, in sample and out of sample. These
are fade rules, and they lose in a trending or falling regime, which is the backdrop over
this window. The point of publishing them is the recipe and the honest numbers, not an edge:
a failed, costed, out-of-sample result is the most useful kind to share, because it tells the
next trader which exact rule on which exact market did not hold up.

Only the ARB rules are published, because ARBUSDT has honest free Binance data. The live
loop's other rules (OPEN is Opendoor, a US stock, not the Binance OPENUSDT crypto token; plus
the MRNA 1h and TSM 4h stock rules) are not published: a 1h or 4h stock rule cannot be tested
honestly on free daily stock data.

What this does NOT show: how the full loop (grade, select under the loss room, news veto,
cut-only sizing) would change the outcome. None of that runs here, because the building
blocks do not exist in the repository yet (see `pipeline.yaml` `requires:`). This file
reports only the underlying single-strategy backtests.
