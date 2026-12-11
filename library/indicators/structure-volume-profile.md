**Structure Volume Profile Setups** provides a systematic approach to identifying high-probability trading opportunities by combining objective market structure analysis with volume profile data. The indicator automatically detects trend transitions and consecutive structure breaks to highlight key price levels where significant volume distribution suggests potential support or resistance zones. By isolating specific legs of price action and calculating the Point of Control (POC) within those segments, traders can refine their entries, targets, and stop-loss levels based on real market participation rather than arbitrary price movements.

## How to Trade the Structure Volume Profile Setups?

To trade using this indicator, start by identifying the market trend through the labels displayed on your chart. The tool identifies a Change of Character (CHoCH) and consecutive Breaks of Structure (BOS) to determine when a trend is sufficiently established. When a valid trend leg completes, the indicator generates a volume profile and marks the POC, which serves as your potential entry level.

The setup is designed for mean reversion or retracement trading. The indicator filters entries to ensure you are entering a pullback into the POC rather than chasing a breakout. If the market retraces to the POC, this marks your entry point. The target box is placed at the Value Area (VA) edge or at a set multiple of the Average True Range (ATR), while the stop-loss box is always a set ATR multiple from the POC entry. 

You can further refine your trades using the Higher Timeframe (HTF) trend filter, which ensures your entries are taken only in the direction of the dominant market trend. When a setup is active, watch for the projected target and stop boxes to manage your position. If a new structure break occurs or if price conditions change, the indicator may void a pending setup, helping you avoid trades that no longer align with the current market structure.

## Structure Volume Profile Setups Settings

### Setup
*   **Swing Length:** Adjusts the pivot lookback period to detect swing points. Larger values identify longer, more significant trends.
*   **Consecutive BOS Required:** Sets the number of consecutive structure breaks in one direction required before an opposing CHoCH can trigger a setup, filtering out noise.
*   **HTF Trend Filter:** Limits setups to the direction of the trend on a selected higher timeframe, determined by an exponential moving average.
*   **Skip Setups Containing Gaps:** When enabled, this ignores price legs containing large gaps that might indicate abnormal liquidity conditions.
*   **Require Retracement Into POC:** Forces the indicator to only provide setups where the current price is moving back toward the POC, ensuring a retracement entry.
*   **Profile Rows:** Determines the granularity of the volume profile. Higher values provide a more precise POC.
*   **Value Area %:** Defines the percentage of volume that constitutes the value area for setting target levels.

### Trade
*   **Target Mode:** Choose between using the Value Area High/Low or a fixed ATR distance for profit taking.
*   **Target (ATR):** Multiplier for the profit target when ATR mode is selected.
*   **Stop (ATR):** Multiplier for the stop-loss distance based on the ATR.
*   **Cancel Pending Entry On New CHoCH:** If enabled, any pending setup is automatically invalidated if the market structure changes before the entry is hit.
*   **Pending Entry Expiry:** The number of bars an unfilled entry stays valid before it is cancelled; 0, the default, keeps pending entries valid indefinitely. Cancelled setups stay on the chart in a faded style while Show Cancelled Setups is on.

## Frequently Asked Questions

### How does the gap filter improve trade accuracy?
The gap filter removes setups that occurred during significant price jumps, which are often characterized by low liquidity and high volatility. By skipping these instances, the indicator helps you avoid entries that may be unreliable due to extreme market imbalance.

### Can I use this for multiple timeframes?
Yes, the indicator is designed to be multi-timeframe compatible. You can apply it to various timeframes while utilizing the HTF trend filter to maintain consistency with larger market movements regardless of your base chart timeframe.

### What is the advantage of using the Point of Control for entries?
The POC represents the price level with the highest traded volume during a specific leg of market movement. Using this level as an entry point allows you to enter at a location where historical volume suggests strong interest, increasing the likelihood of a bounce or continuation in your favor.