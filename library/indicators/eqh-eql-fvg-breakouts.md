**EQH/EQL** identifies critical areas of liquidity by detecting equal highs and equal lows on the price chart. These patterns represent regions where market participants frequently cluster their stop loss orders, making them high interest zones for institutional activity and potential price reversals or significant breakout opportunities. By automatically visualizing these liquidity zones and tracking their accumulated volume and age, this indicator provides a clearer perspective on market structure and helps traders anticipate liquidity sweeps or confirm momentum breakouts.

## How to Trade the EQH/EQL?

The core utility of this indicator lies in identifying areas where market participants are likely to be trapped or where stop orders are resting. You can use these zones in two primary ways: as support/resistance levels for mean reversion or as confirmation zones for breakouts.

When price approaches an identified EQH (Equal High) or EQL (Equal Low) zone, observe the reaction at that level. A sweep of the liquidity occurs when the price temporarily pushes past the level before reversing, often targeting the stop orders resting just beyond the zone. If the price fails to hold the level after a sweep, it often leads to a strong move in the opposite direction.

Conversely, for breakout trading, look for instances where the price pushes through the zone with strong momentum. The indicator facilitates this by highlighting breakout signals accompanied by a Fair Value Gap (FVG). A breakout that leaves behind a gap indicates a strong imbalance in buying or selling pressure, increasing the probability of a sustained move. Traders often look for these specific signals to enter in the direction of the breakout once the FVG is confirmed by the price action on the following candle.

## EQH/EQL Settings

### Liquidity Detection
* **Pivot Left Length**: Defines the number of bars required to the left to confirm a pivot high or low.
* **Pivot Right Length**: Defines the number of bars required to the right to confirm a pivot high or low.
* **Equality Threshold (%)**: Sets the maximum percentage difference allowed between two highs or lows to classify them as equal.
* **Max Active Zones**: Limits how many unswept zones are tracked at once; beyond it, the oldest zones stay drawn but stop extending and are no longer checked for sweeps or breakouts.
* **Max EQH/EQL Distance (Bars)**: The maximum number of bars allowed between the two pivots that form an EQH or EQL.
* **Max EQH/EQL Age (Bars)**: The time limit for an unswept zone to remain active before it is removed.

### Visuals
* **Bullish/Bearish Zone Color**: Sets the color used to distinguish between equal low (bullish) and equal high (bearish) zones.
* **Zone Transparency**: Adjusts the opacity of the liquidity zone boxes.
* **Show Midline**: Toggles a dashed line through the center of the liquidity zones.
* **Show Volume**: Displays the total volume associated with the pivot points forming the zone.
* **Delete on Sweep**: If enabled, the zone will be removed immediately once price crosses the sweep level.

### Breakout Signals
* **Show Breakout Signals**: Toggles the triangle icons and labels that mark a strong breakout with a confirmed FVG.
* **Breakout ATR Length**: The period used for the Average True Range calculation to determine breakout strength.
* **Min Breakout Body (ATR)**: The minimum candle body size relative to the ATR required to trigger a breakout signal.
* **Show Breakout FVGs**: Toggles the display of Fair Value Gaps associated with valid breakout signals.
* **Min FVG Size (ATR)**: The minimum size required for a gap to be considered a valid FVG.

## Frequently Asked Questions

### What do the acronyms EQH and EQL mean?
EQH stands for Equal Highs, representing two or more peak levels at similar prices, while EQL stands for Equal Lows, representing two or more trough levels at similar prices.

### How are the breakout signals calculated?
Breakout signals are generated when the price penetrates an active liquidity zone with a candle body larger than a specified ATR threshold, followed by the confirmation of a Fair Value Gap on the subsequent candle.

### Can I customize how sensitive the indicator is to liquidity?
Yes, you can adjust the Equality Threshold to make the indicator stricter or more lenient in identifying equal levels, as well as change the pivot lengths to focus on either short term or long term market swings.