**New York Opening Price Levels** helps traders identify high-probability institutional benchmarks by plotting significant opening prices from the New York session. By tracking the Midnight, 8:30, 9:30, and 10:00 opening prices, this indicator provides traders with dynamic support and resistance zones that frequently act as magnets or inflection points during the trading day. Beyond visual levels, the tool includes a statistical dashboard that analyzes historical hit rates and reaction outcomes, while generating objective trend-based signals derived from retest and breakout logic.

## How to Trade the New York Opening Price Levels?

Trading with this indicator involves monitoring how price interacts with the specific opening levels. The most effective approach is to wait for a clear reaction when price approaches these zones. A retest occurs when price is already established on one side of a level, pulls back to touch it, and then closes away from the level, signaling a potential continuation of the trend. Conversely, an accepted break happens when price pierces a level and maintains its position for a specified number of bars, suggesting a shift in sentiment.

The included dashboard is essential for managing expectations. It displays the hit probability of each level, which helps you filter out low-quality entries during periods of low volatility. When using the automatic signals, ensure they align with the broader market trend, which is calculated based on an EMA, the anchored VWAP, and the position of price relative to the levels. Always utilize the provided risk management settings, which calculate stop-loss and take-profit targets based on the current ATR, ensuring your reward-to-risk ratio remains favorable.

## New York Opening Price Levels Settings

### Levels
* **Midnight Open:** Toggles the plotting of the 00:00 New York time opening price.
* **8:30 / 9:30 / 10:00 Open:** Toggles individual opening prices for these key New York market times.
* **Show Previous Days:** When enabled, keeps historical levels on the chart to monitor long-term price interaction.

### Probability
* **Show Hit Probability:** Enables the dashboard, which calculates the likelihood of price reaching specific levels based on historical performance.
* **Window End (Hour):** Defines the daily time window after which the probability calculation for the day concludes.
* **Reaction Size:** Determines the distance price must travel away from a level after a touch to count as a held reaction.

### Trend Signals
* **Show Signals:** Activates visual long and short signals based on retest and breakout logic.
* **Trend EMA Length:** Sets the lookback period for the EMA component of the trend-determination logic.
* **Acceptance Bars:** The number of consecutive bars price must close on one side of a level to be considered "established."
* **Level Tolerance:** Defines how close price must come to a level to trigger a retest signal.

### Risk
* **Min Reward : Risk:** Sets the minimum required ratio for a signal to be valid.
* **Stop Swing Lookback:** The number of bars used to identify local swings for placing stop-loss orders.
* **Max Hold (bars):** Automatically closes active signals if the target or stop-loss has not been reached within this timeframe.

### Style
* **Line/Label Color:** Customizes the aesthetic appearance of the level lines and associated labels.
* **Right Offset:** Adjusts how far the level lines extend beyond the current price action.

## Frequently Asked Questions

### Which opening times are supported?
The indicator supports the Midnight, 8:30, 9:30, and 10:00 New York time openings. These specific times are chosen due to their historical relevance to major market shifts and session liquidity entries.

### How are the trend signals calculated?
Signals are generated when price reaches an opening level and meets established trend criteria. The system uses a three-part vote system involving the EMA, the anchored VWAP, and the relative position of price against all active levels to determine whether to go long or short.

### What does the hit probability show?
The hit probability provides a statistical estimation of how often price has reached a specific opening level from similar distances in the past. This helps you identify which levels are likely to act as major support or resistance for the current session.