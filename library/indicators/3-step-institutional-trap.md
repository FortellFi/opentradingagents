**3-Step Institutional Trap** marks the moments a breakout was really a stop hunt. It demands three events in order: a liquidity sweep of a recent high or low, a close back inside the broken level, then a break of the trap bar's own extreme, a state machine that stamps labels 1 and 2 on the chart before printing the final buy or sell signal. The premise: once the stops resting beyond an obvious level have been absorbed, the market often reverses sharply, and demanding all three steps keeps you out of the first fake move.

## How to Trade the 3-Step Institutional Trap?

- **Bullish setup**: price breaks below the recent low (label 1), closes back above it inside the rejection window (label 2), and the buy signal fires once price breaks above the trigger level.
- **Bearish setup**: price sweeps the recent high, closes back below it, and the sell signal prints on the breakdown through the trigger price.
- **Trigger level**: the high or low of the bar that closes back inside the swept level. No signal exists until a candle closes through it.

Each phase must complete within its configured window, so stalled setups expire instead of firing late. The lookback and timing inputs scale the same logic from one-minute scalps to four-hour swing entries, and the full sequence doubles as a clean read on inducement, the engineered move that pulls traders in before the real direction shows.

## 3-Step Institutional Trap Settings

- **Lookback Period**: how many bars define the recent high or low being swept; longer values anchor the trap to more significant levels.
- **Max Bars for Rejection (Step 2)**: the window price has to close back inside the swept level before the setup is abandoned.
- **Max Bars for Shift (Step 3)**: the longest wait allowed for the trigger break once rejection has confirmed.

## Frequently Asked Questions

### Does a sweep on its own generate a signal?

No. Steps 1 and 2 only stage the setup: the numbered labels track progress, and nothing fires until price breaks the trigger level inside the Step 3 window. That last confirmation is what separates a genuine shift from a level that just keeps getting swept.

### How is this different from the Liquidity Sweeps indicator?

[Liquidity Sweeps](/library/indicator/liquidity-sweeps/) highlights raids on swing levels as they happen and leaves the reversal judgment to you. This tool sits further down the sequence: it also demands the rejection close and the trigger break, trading earlier entries for stricter confirmation.

### How do I access the 3-Step Institutional Trap?

It is free on the LuxAlgo Library. From this page you can also load it into Quant, our coding agent, to run or backtest the three-step logic without any setup. You can also copy the source code from this page and run it anywhere Pine Script® runs.