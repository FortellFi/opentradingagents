**Period Opens** is a sophisticated technical analysis tool that automatically plots the opening prices of fixed time intervals such as daily, weekly, monthly, quarterly, and yearly cycles. By visualizing these foundational levels, traders gain a clear reference for market sentiment and institutional interest. The indicator helps identify potential support and resistance zones while highlighting structural shifts when price moves between these critical opening points. Whether you are performing intraday scalping or multi-week swing analysis, these levels provide a consistent framework for understanding where price has established its baseline for different temporal segments.

## How to Trade the Period Opens?
The primary utility of this indicator lies in identifying price behavior relative to specific time cycles. When price remains above a period open, the market is exhibiting bullish behavior for that timeframe, often treating the level as a support zone. Conversely, trading below an open suggests a bearish outlook where the level acts as resistance.

Traders look for four distinct interactions:
* Holds and Rejects: These occur when price tests the open level and bounces, suggesting the level is successfully defending the current trend.
* Reclaims and Loses: These happen when price closes through the level, indicating a potential reversal or shift in market bias.
* Untested Opens: The indicator tracks levels that price has not visited since the start of the period. These often act as liquidity magnets and can provide high probability entry or exit opportunities when price eventually returns to them.
* Confluence: When multiple period opens align closely, such as a weekly open meeting a monthly open, they create a stronger support or resistance cluster that often results in more significant market reactions.

## Period Opens Settings
### Periods
* **Periods Shown**: Select Auto to match the indicators to your current chart view, or Custom to manually pick which specific periods appear on your screen.
* **Daily/Weekly/Monthly/Quarterly/Yearly**: Individual toggles to enable or disable specific period levels and choose their distinct display colors.

### Untested Opens
* **Track Untested Opens**: When enabled, the indicator keeps lines on the chart for periods that have not yet been revisited since their inception.
* **Keep Last (Per Period)**: Sets the maximum number of historical untested lines to display, allowing you to manage chart clutter.

### Interactions
* **Signal Period**: Selects the primary timeframe for which interaction labels and statistics are calculated.
* **Acceptance Buffer (ATR)**: Defines how much price must clear a level to be considered a confirmed breakout, using the Average True Range to adapt to volatility.
* **Follow-Through (ATR)**: Determines the distance price must travel after an interaction to consider that interaction successful, filtering out false signals.

### Dashboard and Style
* **Show Dashboard**: Toggles a summary table showing each live open's price, the percentage change since it printed, the side price trades on, and the follow-through record of the signal period's interactions.
* **Confluence Distance (ATR)**: The range within which multiple period labels will merge into a single, high-interest zone label.

## Frequently Asked Questions
### Why do some period lines disappear or fail to appear on my chart?
The indicator automatically hides levels that are lower than your current chart timeframe or that do not span a sufficient number of bars to be statistically relevant. This prevents visual noise and ensures that the plotted levels remain meaningful to your current analytical scale.

### What distinguishes a Reclaim from a Hold?
A Reclaim involves price moving from a bearish position to a bullish one by breaking through the open, which effectively flips the bias of the period. A Hold occurs when price is already on the bullish side of the open, tests the level, and successfully defends it by maintaining the existing trend.

### How does the Auto signal mode determine which period to track?
The Auto mode identifies the shortest enabled period that spans at least 20 bars on your current chart. This ensures that the statistics provided in the dashboard are derived from a period with enough price data to be truly reflective of current market activity.