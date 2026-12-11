The **Williams VIX Fix** is a volatility-based indicator designed to identify moments of extreme market fear and subsequent exhaustion. By calculating the percentage distance between the current low price and the highest close over a defined lookback period, this tool quantifies how far price has deviated from its recent highs. This allows traders to identify panic conditions in the market, which are characterized by sharp spikes in volatility, and track the subsequent "unwind" as fear dissipates. By providing a systematic way to monitor these shifts, the indicator helps traders detect potential reversal points when market participants are at their most fearful.

## How to Trade the Williams VIX Fix?

Trading with this indicator centers on the "Fear Cycle," which consists of a spike in volatility followed by an exhaustion phase. 

1. Identify the Spike: When the indicator reaches or exceeds the calculated threshold, it signals a period of elevated fear. This is often associated with a sharp sell-off where market participants are capitulating. Do not necessarily buy simply because a spike has occurred, as extreme volatility can persist.
2. Monitor the Unwind: Once a spike has been recorded, the indicator begins to monitor for an "unwind." This occurs when the VIX Fix reading falls back below the threshold, signaling that the initial panic is beginning to cool.
3. Confirm with Exhaustion Signals: The indicator generates an exhaustion signal when the VIX Fix drops below the threshold, the price holds above the low established during the spike, and specific price confirmation criteria are met. This is the moment to consider potential entries.
4. Utilize Trend Filtering: Enable the trend filter to ensure that you are only taking exhaustion signals that align with the broader market direction, such as buying during a pull-back within an established uptrend.

## Williams VIX Fix Settings

### VIX Fix
*   **Highest Close Lookback**: Sets the number of bars used to determine the highest closing price for the volatility calculation.
*   **Percentile Lookback**: Defines the lookback period for calculating the percentile rank of the current VIX Fix reading.

### Spike Threshold
*   **Spike Rule**: Determines the logic for declaring a spike (e.g., Bollinger Band breach, Range Percentile, or a combination).
*   **Band Length & Mult**: Adjusts the length and standard deviation multiplier when using the Bollinger Band spike rule.
*   **Range Lookback & Peak %**: Configures the sensitivity for the range-based spike detection.
*   **Fear Floor (Percentile)**: Sets a minimum percentile threshold to ensure spikes only trigger during unusually high volatility for the selected asset.

### Exhaustion Signal
*   **Show Exhaustion Signals**: Toggles the display of reversal signals on the chart.
*   **Unwind Window**: Defines the maximum number of bars after a spike during which an exhaustion signal can be generated.
*   **Price Confirmation**: Selects the required price action (e.g., closing above the prior high) to validate a signal.
*   **Trend Filter**: Enables a simple moving average filter to restrict signals to the direction of the primary trend.

### Dashboard & Style
*   **Show Dashboard**: Toggles a data table displaying the current reading, its percentile rank, the active spike threshold, the state of the fear cycle, and the bars since the last exhaustion signal.
*   **Colors**: Customizes the visual representation of calm, elevated, and spike states, as well as the exhaustion signals.

## Frequently Asked Questions

### What is the difference between a spike and an exhaustion signal?
A spike marks the moment of extreme fear when volatility hits a threshold, whereas an exhaustion signal indicates that the panic has subsided and the price has confirmed a potential reversal. The spike represents the entry into a high-fear state, and the exhaustion signal represents the potential exit from it.

### How does the Fear Floor setting affect my trades?
The Fear Floor ensures that a spike, and any signal that follows it, only registers when the VIX Fix reading ranks at or above the chosen percentile (80th by default) of its readings over the Percentile Lookback. It prevents the indicator from flagging ordinary volatility as extreme, helping to filter out noise in quiet markets.

### Can I use the Williams VIX Fix on any asset or timeframe?
Yes, the indicator is designed to be relative, using percentile ranks and lookback periods to adapt to different market behaviors. By adjusting the Percentile Lookback and spike rules, you can tune the indicator to match the specific volatility characteristics of any asset class or timeframe.