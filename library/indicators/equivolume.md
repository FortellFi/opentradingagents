**EquiVolume** redraws the visible portion of the chart in the EquiVolume style: each candle's width is scaled to its traded volume, stretching busy bars wide and squeezing quiet ones thin. Price and volume merge into one plot in the indicator's own pane (no separate volume pane to cross-reference), and a column mode can plot regular volume with the same width scaling instead.

## How to Trade the EquiVolume?

- **Wide candles**: volume spikes stand out exactly where they happened in price, making it easy to line up heavy participation with the levels that produced it.
- **Intrabar fill**: with intrabar analysis enabled, each candle shows what share of lower-timeframe volume (or, with Type % set to #bars, candles) moved with its direction. In #bars mode, a green 15-minute bar containing ten green 1-minute bars fills 66.67% green.
- **Narrow stretches**: sequences of thin candles show moves made on little participation, useful context before trusting a breakout.

The script renders from the last visible bar leftward, so scrolling back reveals history segment by segment. If the chosen lower timeframe sits too far from the chart timeframe, the script raises it automatically and posts a small notification; on rare occasions a wick may not align perfectly in the center of its box.

## EquiVolume Settings

- **Intrabar analysis**: enables the per-candle direction and volume breakdown.
- **Lower Time Frame (LTF)**: 1 to 240 minutes; closer to the chart timeframe is safer, and the script self-adjusts when needed.
- **Minimum Width**: the floor for bar width, keeping low-volume bars legible.
- **Maximum Width**: the cap that stops high-volume bars from swamping the chart.

## Frequently Asked Questions

### How does the intrabar fill work?

The script compares lower-timeframe candles against the chart candle's direction, then fills the candle with the share moving that way, measured by volume (default) or by candle count, set with Type %. It is a quick gauge of how one-sided the activity inside a bar really was.

### What if I want buy/sell detail instead of width?

[Volume Delta Candles](/library/indicator/volume-delta-candles/) folds per-candle buy and sell volume into the candle display, a complementary approach when direction of volume matters more than its size.

### How can I access EquiVolume?

It is free to use. One click on this Library page puts it on your chart. You can also copy the source code from this page and run it anywhere Pine Script® runs.