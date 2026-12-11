**Proximal Range Filter** plots a trend line that refuses to move until price earns it. Around its current state it maintains a noise threshold scaled from a 200-period average true range, a volatility-aware relative of the fixed-percentage envelope, and applies L1 soft-thresholding: fluctuations inside the threshold leave the line flat, and only the excess beyond it updates the state. The result steps like a staircase through quiet stretches and tracks decisively once a genuine move begins.

## How to Trade the Proximal Range Filter?

- **Green line and fill**: price has exceeded the upper threshold, a confirmed bullish regime for trend-following entries.
- **Red line and fill**: the lower threshold has given way, confirming downside pressure.
- **Trend Switch Dots**: printed at the previous filter level once a flip confirms (dots carry a one-bar offset), marking the breakout that ended the prior regime.
- **Flat segments**: consolidations leave step-like levels that behave as support and resistance.

In behavior it reads like an ATR trailing regime line, but the update comes from a prediction–adaptation cycle rather than a ratchet. Tune it to the market: raise the ATR Multiplier on volatile assets to suppress fake breakouts, raise the Adaptation Rate in strong trends to cut lag, and lower both in ranges to emphasize the stepped structure.

## Proximal Range Filter Settings

- **Source**: the price series used in calculations, typically Close.
- **ATR Multiplier**: sets the noise threshold. Higher values give a smoother line and stronger breakout confirmation, lower values earlier trend detection.
- **Adaptation Rate (μ)**: how much of the gap between price and the predicted level the filter takes before the noise threshold is applied; 1.0 reacts hardest, while lower values need a larger move to shift the line and then step more gradually.

## Frequently Asked Questions

### What separates this from a moving average?
A moving average adjusts on every bar, absorbing noise and signal alike. This filter updates only when price beats a volatility-adjusted threshold, so it stays flat through chop while preserving directional moves. For a ratchet-style regime line built on volatility as well, compare it with [Supertrend](/library/indicator/supertrend/).

### Which settings suit high-volatility markets?
Raise the ATR Multiplier so routine swings stay inside the threshold and fewer fake breakouts print. For scalping on lower timeframes, a lower multiplier with a moderate Adaptation Rate keeps the filter responsive enough to matter.

### Is the Proximal Range Filter free?
Yes, grab it from the LuxAlgo Library at no cost; Quant, our coding agent, can also backtest it for you without leaving the page. You can also copy the source code from this page and run it anywhere Pine Script® runs.