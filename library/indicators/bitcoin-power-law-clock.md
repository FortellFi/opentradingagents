The **Bitcoin Power Law Clock** winds nearly all of Bitcoin's price history around a 12-hour spiral, turning Giovanni Santostasi's power-law model into a clock you can read. Price and average lines spiral outward while a hand points at the current position, and the 12, 3, 6, and 9 o'clock marks correspond to the key phases of Bitcoin's macro cycle, labeled on the chart as the top of the cycle (12), the bottom (3), the transition from bear to bull (6), and the transition to a frenzied bull market (9). It is designed for the daily Bitcoin all-time-history index, which its time-based structure requires.

## How to Trade the Bitcoin Power Law Clock?

- **Hand position**: the clock time is the cycle read. A hand around 10:20, as in the reference example, suggests the late stages of an upward cycle heading toward a top.
- **Quarter marks**: 12 marks the top of the cycle, 3 the bottom, 6 the transition from bear to bull, and 9 the transition to a frenzied bull market.
- **Halving markers**: past halvings (2012, 2016, 2020 and 2024) sit on the price spiral as circles, anchoring the cadence the model is built around.
- **Dashboard**: an optional time-and-price summary keeps the current reading pinned to a corner of the chart.

Every visual layer (spirals, curved rendering, hand, price scales, hour labels) toggles independently, so the display scales from a full instrument panel down to a minimal dial.

## Bitcoin Power Law Clock Settings

- **Price Spiral / Average Spiral**: visibility, color, and curved rendering for each spiral.
- **Auto Scale** (enabled by default): resizes the spiral for any display; disable it to set a fixed size manually.
- **Lines Width / Text Size**: spiral thickness and label sizing.
- **Prices / Handle / Halvings / Hours**: individual toggles for price scales, the clock hand, halving markers, and the hour marks.
- **Time & Price Dashboard**: show or hide the summary, and choose its location and size.

## Frequently Asked Questions

### What chart setup does the clock need?

The daily timeframe on the Bitcoin all-time-history index (INDEX:BTCUSD). The spiral's underlying time transformation depends on that configuration, so on any other ticker or timeframe the script stops with an error message.

### How is it different from the Bitcoin Power Law channel?

The [channel build](/library/indicator/bitcoin-power-law/) plots the regression corridor with accumulation and overheated bands through time; the clock compresses the same theory into a single phase reading. Many keep the channel for levels and the clock for the one-glance answer to "where in the cycle are we?"

### How do I get the Bitcoin Power Law Clock?

It's free from this LuxAlgo Library page, no subscription involved. On smaller screens, keep Auto Scale enabled or set a fixed size for the cleanest rendering. You can also copy the source code from this page and run it anywhere Pine Script® runs.