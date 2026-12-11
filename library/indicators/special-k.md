The **Special K** is a comprehensive momentum indicator that aggregates twelve different rates of change across short, intermediate, and long term cycles into a single, unified oscillator. By weighting and smoothing these various time horizons, the indicator filters out market noise to reveal the underlying primary trend. It serves as a powerful tool for investors and traders who seek to align their positions with the broader market momentum, providing both strategic trend identification and tactical short term entry signals.

## How to Trade the Special K?

Trading with this indicator relies on identifying the primary trend through the relationship between the indicator line and its 100/100 smoothing signal line. When the indicator crosses above the signal line, the primary trend is considered bullish; conversely, a cross below indicates a bearish regime. 

For more reliable signals, look for confirmations within the specified window. A primary trend reversal is confirmed when a signal line crossover and a break of a trendline or a reversal in the series of peaks and troughs both occur within the Confirmation Window (40 bars by default), with the indicator on the new side of its signal line. The indicator automatically marks these confirmed reversals on the price chart.

For short term tactical trading, use the short term moving average (default 10 periods). When the primary trend is bullish, look for the indicator to cross above its short term average as a potential buy entry. When the primary trend is bearish, a cross below the short term average serves as a potential sell signal. Always ensure these short term trades align with the direction of the primary trend to improve the probability of success.

## Special K Settings

### Special K
* **Source**: The data series used to calculate the twelve rates of change.
* **Signal Smoothing**: Adjusts the sensitivity of the dual 100 period simple moving average that defines the signal line.
* **Short Term Average**: The length of the moving average used for identifying pro trend short term entry points.

### Primary Trend
* **Peak & Trough Length**: Defines the sensitivity for detecting highs and lows on the indicator, used to identify trendline anchors.
* **Confirmation Window**: The time frame in bars during which a signal line crossover and a structure break must occur to confirm a primary reversal.
* **Major Trendline Span**: The minimum number of bars required between two peaks or two troughs to qualify a trendline as major.

### Style
* **Visual Toggles**: Options to enable or disable the display of the short term average, trendlines, short term signals, and primary reversal labels.
* **Colors**: Customizable color settings for bullish and bearish trends and the signal line.

### Dashboard
* **Show Dashboard**: Toggles the on screen information panel.
* **Position & Size**: Allows customization of the dashboard layout to fit your preferred display area.

## Frequently Asked Questions

### What is the 100/100 smoothing?
The 100/100 smoothing is a technique where the indicator is passed through a 100 period simple moving average twice. This creates a very stable signal line that helps filter out minor fluctuations, making it easier to distinguish between true primary trend shifts and temporary noise.

### Why is the historical data requirement so high?
Because the indicator calculates rates of change over very long horizons, including up to 530 bars, it requires a significant amount of historical data to stabilize. The 725 bar requirement ensures that all included components have sufficient data to generate accurate results for the longest term cycles.

### Can this be used for day trading?
While the indicator is designed to capture primary trends, it can be adapted for shorter timeframes by adjusting the input lengths. However, it is most effective when used on daily charts to identify the dominant market direction, as its calculation method is inherently focused on multi period momentum.