**RSI Regime Filter** takes the signals every oscillator trader knows - divergences and overbought/oversold entries - and, once its RSI Regime Filter setting is enabled (it is off by default), checks each one against a classification of the broader market before it reaches your chart. A [momentum-family](/library/family/momentum/) build at heart, its edge is context: four selectable regime methods (RSI level, EMA trend, ADX direction, or a composite vote) judge whether conditions are ranging enough for mean-reversion signals to make sense, suppressing setups that amount to catching a falling knife.

## How to Trade the RSI Regime Filter?

- **Divergences in neutral regimes**: bullish and bearish divergences are detected at confirmed price swing lows and highs by comparing the RSI readings at those bars; with the filter on, they plot only when the active method reads the market as neutral at both swings.
- **Volume bubbles at extremes**: when the RSI enters overbought or oversold territory, bubbles sized by relative volume appear - larger bubbles mean heavier participation behind the extreme.
- **Dashboard before decisions**: the on-chart panel summarizes the current RSI value, ADX strength, and EMA positioning, so the active regime is always one glance away.

## RSI Regime Filter Settings

- **RSI length, Overbought level, Oversold level**: the core calculation and the thresholds that define extremes.
- **Pivot left bars / Pivot right bars**: bars required on each side of a pivot before divergences are drawn from it.
- **Require RSI extreme**: accepts only divergences that form in overbought or oversold conditions.
- **Regime method**: picks the classification logic, tuned by **EMA length**, **DMI length**, **ADX smoothing**, and **ADX trend threshold**.
- **RSI Regime Filter**: toggles the signal filtering itself; display options (divergence boxes, 50-level markers, OB/OS bubbles, trend-strength candle coloring, regime chart coloring) each carry their own toggle.

## Frequently Asked Questions

### How is this different from a standard RSI indicator?
A plain [Relative Strength Index](/library/indicator/relative-strength-index/) reports momentum and leaves the context to you. This build wraps the same oscillator in a regime engine, so divergence and extreme-level signals are shown or suppressed according to the regime in force at the time.

### Which regime method should I start with?
The Composite vote is the most demanding option because it requires consensus across the RSI, EMA, and ADX components before declaring a trend. The single-method choices respond faster but rest on one measurement alone.

### How do I get the RSI Regime Filter?
It is free in the LuxAlgo Library - add it to your chart from this page, or run and backtest it in Quant, our coding agent, without leaving the page. You can also copy the source code from this page and run it anywhere Pine Script® runs.