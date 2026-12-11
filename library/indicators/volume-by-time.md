**Volume by Time** learns when your market is normally busy. Every bar's volume is stored against its exact time of day, and as sessions accumulate the indicator computes the typical participation for each slot: time-of-day effects made visible. On the chart, hollow bars show the historical norm at every timestamp and solid bars show the current session, so unusual activity announces itself the moment it prints.

## How to Trade the Volume by Time?

- **Solid bar overtaking its hollow baseline**: participation running above normal for that time of day, elevated relative volume of the kind that accompanies breakouts and momentum.
- **Solid bars persistently under the baseline**: a quieter-than-usual session, where moves carry less conviction.
- **Bi-directional split**: separates upward from downward volume per slot, exposing which side is driving an anomaly.
- **Median baseline**: the robust choice when a few outlier days would otherwise distort the norm.

The indicator reports how many days feed the baseline; the count can vary slightly during a session as partial data rolls in, which is expected. A Length of 0 uses the full history for maximum context, while shorter windows keep the baseline tuned to recent behavior.

## Volume by Time Settings

- **Analysis Type** (default Average): Average smooths noise but follows outliers; Median resists one-off volume spikes.
- **Length (Days)**: how many past days build the baseline; 0 uses all available data.
- **Bi-Directional Toggle**: splits the histogram into upward and downward volume.

## Frequently Asked Questions

### Why not just use a volume moving average?

A fixed-length average blends quiet and busy hours into a single number, hiding the session's daily rhythm. Comparing each bar with the same time on prior days measures like against like. For a session-aware average line instead, see [Session Volume Moving Average](/library/indicator/session-volume-moving-average/).

### Should I use Average or Median?

Average is the default and behaves well in steady conditions; Median holds its shape when a handful of extreme days would drag the average around. Switching between the two is a quick check on whether outliers are coloring your baseline.

### How do I access Volume by Time?

You can use it free through the LuxAlgo Library, and it also runs in Quant, our coding agent, launched right from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.