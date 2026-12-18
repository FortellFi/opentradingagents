# saicharanpogul-fortell-eval-pipeline

A community pipeline that describes a running mean-reversion loop built to trade a **$100
paper evaluation** on a prop-firm venue. It is contributed as community content by its
author, never added to the core: nothing venue-specific belongs in the engine.

## Status: proposed

There is **no pipeline runner in this repository yet**, and several steps of this loop need
building blocks the core does not have. The `pipeline.yaml` schema is documented so the
recipe can be submitted, reviewed and discussed first. The `requires:` list links a proposal
for every missing block. Validation checks the schema shape only; it does not execute the
loop.

## The loop, step by step

The loop runs on a fixed cadence. Each pass does, in order:

1. **Daily refresh.** Fetch only the new closed candles for the active markets and
   timeframes, merge them into the local history with an overlap check (refuse and keep the
   old file if the overlap disagrees or the merged file would get shorter), then rebuild the
   scan, the grades and the selection. Drop the still-forming candle.
2. **Scan.** Compute each rule's signal over its history. A rule is a strategy family
   (RSI, Bollinger fade, and so on) on one market and timeframe, with fixed parameters.
3. **Grade with out-of-sample and Monte Carlo.** For each rule, measure an out-of-sample
   window, then run a Monte Carlo (trades drawn from the rule's own history at its own trade
   rate) to estimate the probability it passes the evaluation before the end. The output is
   a pass probability per rule, not just a yes or no.
4. **Select under the loss room.** Pick the set of rules that maximises the portfolio
   probability of passing, subject to a shared drawdown rail (the evaluation closes the
   account after a fixed loss). The total risk of the chosen set must sit under the room.
5. **Size, cut only.** Compute the largest size that passes every cap (per-trade loss,
   total risk, margin, leverage, notional, trading power). Sizing only ever **cuts**: it
   never widens the stop and never raises leverage.
6. **Order gate, including a news veto.** Before any order: require a stop and a take on the
   same open, enforce the per-trade and total-loss caps, one position per market, a position
   count ceiling, and **veto** an entry inside a window around a high-impact macro release
   (CPI, FOMC, NFP) or a stock's earnings, and veto an entry taken against a strong recent
   news score. A stale events file fails closed for stocks.
7. **Verify.** Reconcile what the venue reports against the local record of opens and
   closes, and report only what reconciles.

## The strategies

- [`saicharanpogul-rsi-reversion`](../../strategies/saicharanpogul-rsi-reversion) - RSI(14)
  30/70 fade, both sides, on ARBUSDT 1h.
- [`saicharanpogul-mfi-reversion`](../../strategies/saicharanpogul-mfi-reversion) - MFI(14)
  20/80 fade, both sides, on ARBUSDT 1h (the Money Flow Index is computed in standard
  library, because the engine has no MFI helper).

Both are fades for a ranging market, and both run on ARBUSDT (Arbitrum), a crypto market
with honest free data. Each ships with a costed, out-of-sample backtest in its own
`RESULTS.md`. Both **fail** their backtest over the tested window: see those files and this
folder's `RESULTS.md`.

## Honesty and safety

- Results are hypothetical. A backtest is not evidence of future returns, and nothing here
  is investment advice.
- Only the ARB rules of the live loop are published here, because ARBUSDT has honest free
  data (Binance klines). The loop's other live rules are **not** published, on purpose:
  OPEN is Opendoor, a US stock on the trading venue (not the Binance OPENUSDT crypto token,
  which is a different asset), and the live set also holds MRNA (a 1h stock rule) and TSM (a
  4h stock rule). A 1h or 4h stock rule cannot be tested honestly on free daily stock data
  (for example Yahoo daily bars), so these are left out rather than tested dishonestly or
  against the wrong asset.
- No keys, account ids, wallet addresses or venue hosts appear anywhere in this content.
