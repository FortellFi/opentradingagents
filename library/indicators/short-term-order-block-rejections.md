**Short-Term Order Block Rejections** is an automated technical analysis tool designed to identify and highlight potential reversal zones based on price action following a Change of Character (CHoCH). By locating specific source candles that initiate structural breaks, this indicator provides traders with actionable order block zones. It systematically filters these zones for high-quality rejection signals, helping users identify entry opportunities where price revisits a significant structural level and displays evidence of immediate institutional interest or follow-through.

## How to Trade the Short-Term Order Block Rejections?

To effectively utilize this indicator, first observe the CHoCH labels on your chart to determine the current market structure direction. The indicator automatically draws boxes representing order blocks that form during these structural shifts. Focus your attention on these zones when price returns to them.

A valid entry signal is generated when price enters an existing order block and produces a rejection, marked by an "OB" label. These signals are filtered by specific criteria, such as the candle's body percentage and its reaction to the zone's boundaries. To improve your win rate, prioritize signals that align with the primary market structure trend. If the indicator displays a signal in a highly volatile or "choppy" market, utilize the range filter settings to suppress signals occurring too close to the recent swing pivots. Always consider these zones as areas of interest rather than guarantees, and ensure your risk management strategy accounts for potential zone failure or unexpected market momentum.

## Short-Term Order Block Rejections Settings

### Market Structure
* **Structure pivot bars**: Sets the number of candles on each side required to confirm a swing high or low for identifying market structure.
* **Search back for order block**: The maximum number of candles to search backward before a CHoCH to anchor the order block at the structural extreme.
* **Maximum reaction window**: Limits how many bars after a CHoCH signal-based blocks remain active for potential rejections.
* **Minimum signal body**: The percentage of the full high to low range that the signal candle body must occupy to be considered a valid rejection.
* **Historical blocks per direction**: The maximum number of bullish and bearish blocks retained on the chart.
* **Show CHoCH levels**: Toggles the visibility of lines and labels marking each change of character.
* **Only signal with current structure**: Restricts signals to those that align with the established trend direction.
* **Require block inside broken swing range**: Ensures bullish source candles are not above the broken swing high and bearish source candles are not below the broken swing low.
* **Avoid signals on fresh swing extremes**: Suppresses short signals at new local lows or long signals at new local highs to avoid late entries.

### Range Filter
* **Require significant pivot to block range**: Enables filtering of signals based on the distance between the latest confirmed pivot and the order block.
* **Range ATR length**: The lookback period for the Average True Range calculation used to normalize distance.
* **Minimum pivot to block distance**: The minimum required distance in ATR units between the pivot and the block to qualify as a valid signal.

### Cleanup
* **Suppress overlapping blocks**: Removes or ignores blocks that substantially overlap with existing zones to prevent clutter.
* **Overlap threshold**: The percentage of overlap required to flag a zone as a duplicate.

## Frequently Asked Questions

### How does the indicator define an Order Block?
The indicator identifies an order block by scanning back from a CHoCH event to find the most extreme candle that initiated the break. It targets the highest bullish candle for bearish moves and the lowest bearish candle for bullish moves to anchor the zone effectively.

### What is the significance of the CHoCH label?
The CHoCH (Change of Character) label indicates a confirmed price close through a protected swing point against the established trend. This serves as a key signal that the previous market structure may be shifting, validating the order blocks created at that moment.

### Can I use this for trend following strategies?
Yes, by enabling the structure filters, you can limit rejection signals to the identified market trend; the one exception is a candle that reclaims the entire block, which can still signal against it. This is a common method for finding high probability entries during pullbacks in an established market movement.