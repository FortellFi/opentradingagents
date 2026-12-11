The **Smart Money Reversal** is a systematic indicator designed to identify high-probability reversal setups based on liquidity sweeps, displacement, and structural breaks. By monitoring where market participants traditionally place their stop-loss orders, the tool detects when these liquidity pools are swept and follows up with a rigorous analysis of subsequent price action. It provides traders with objective entry, stop, and target levels, helping to filter out market noise and focus on institutional-style reversal sequences.

## How to Trade the Smart Money Reversal?

The indicator simplifies the complex process of identifying institutional reversals by focusing on clear, objective criteria. Traders should look for the following steps:

1. Identification: The indicator maps swing highs and lows as potential liquidity pools where stop-loss orders are likely clustered.
2. The Sweep: A trade signal begins when price trades through a liquidity pool and closes back within the range within a specific window of bars.
3. Confirmation: The setup is validated when a change of character (CHoCH) occurs. The indicator looks for strong displacement or a fair value gap to ensure the reversal is driven by momentum rather than a temporary drift.
4. Entry: Once confirmed, the indicator paints an entry zone, either a fair value gap or an order block. You can look to enter when the price retraces into this zone.
5. Exit Strategy: Stops are placed relative to the extreme point of the sweep, while targets are projected toward the next untaken liquidity pool or a pre-defined risk-to-reward multiple.

## Smart Money Reversal Settings

### 1. Pools
* **Pool Swing Length**: Defines the sensitivity for identifying swing highs and lows as potential liquidity targets.
* **Equal Level Tolerance (ATR)**: Determines how close two swing levels must be to be categorized as equal highs or lows, which increases the setup quality.
* **Pool Max Age**: Sets the maximum number of bars the indicator will track an untaken liquidity pool.
* **Draw Pools Within Range Of (bars)**: Untaken pools outside the high-low range of this many recent bars (plus a 10% margin) are still mapped and can be targets, but are not drawn, keeping the chart clean.

### 2. Sweep
* **Sweep Close-Back**: Specifies the number of bars allowed for price to close back inside the liquidity range to confirm a sweep.

### 3-4. Displacement & Change of Character
* **Structure Swing Length**: Sets the lookback period for identifying the structural swing that must be broken to validate the change of character.
* **Sequence Window**: The maximum number of bars allowed between the initial liquidity sweep and the confirmed structural break.
* **Displacement Body (ATR)**: The minimum candle body size required to confirm that the move away from the sweep is significant.

### 5. Retrace Entry
* **Stop Buffer (ATR)**: Adds a padding factor to the stop loss, placing it safely beyond the sweep extreme.
* **Entry Window**: The time limit in bars for the price to enter the designated entry zone before the setup expires.
* **Minimum Target R**: The required distance for the take-profit target, based on your risk-to-reward settings.

### Dashboard
* **Show Dashboard**: Toggles the on-screen display which summarizes the trade status, setup grade, and active levels.

## Frequently Asked Questions

### Can this indicator be used on any timeframe?
Yes, it can be applied to any timeframe or market, though the internal timing features are specifically optimized for identifying intraday institutional activity.

### What does the setup grade (A, B, or C) represent?
The grade is an automated calculation that evaluates the confluence of factors in the trade, such as the presence of equal liquidity levels, strong displacement, and specific market timing.

### How are entry zones determined?
The indicator automatically analyzes the reversal leg to identify the most relevant liquidity area, prioritizing fair value gaps if they exist, or defaulting to order blocks if no gap is present.