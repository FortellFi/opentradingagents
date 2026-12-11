**Session Streaks** turns the sequence of regular trading sessions into a statistic. A session closing at or above its open is labeled bullish, one closing below is bearish, and the indicator counts how many consecutive sessions have shared the same bias - the streak - while its dashboard compiles how long such streaks have historically run on your chart.

## How to Trade the Session Streaks?

- **Streaks against the record**: if bullish streaks on your symbol have a median length of three sessions and the current run just reached three, the base rates argue for extra alertness to a flip - simple, probability-flavored timing context.
- **Median and Mode first**: the dashboard's Median resists outlier streaks and its Mode reports the most frequent streak length; together they anchor expectations better than any single dramatic run.
- **Gradient coloring**: the horizontal gradient shades price by its position inside the session range (green toward the highs, red toward the lows), while the vertical gradient colors relative to the session open - a compact read on session open/close behavior.

On intraday charts, each session groups every candle from one regular-session open to the next; on the daily chart, every candle is one session. On weekly or monthly charts the logic adapts, using the final session inside each bar to set that bar's bias, so streak analysis stays consistent at any zoom level.

## Session Streaks Settings

- **Dashboard / Position / Size**: toggle the statistics table and control where and how large it renders.
- **Bullish / Bearish Colors + Transparency**: theme the session visuals, with transparency from 0 to 100.
- **Gradient**: horizontal (position in range) or vertical (above/below the open).

## Frequently Asked Questions

### What counts as a bullish session here?
A session whose close is equal to or greater than its open; anything lower is bearish. Every session receives a label, so streak counts never skip a day.

### How do streak statistics help with timing?
They frame the current run against what the market has usually produced. A streak already at its median or modal length is running near the historical norm - context for tightening risk or waiting on fresh entries, not a signal on its own.

### Do I need a subscription for Session Streaks?
No - the indicator is free in the LuxAlgo Library. It also sits naturally beside [Session Gap Fill](/library/indicator/session-gap-fill/), which applies the same statistical mindset to the gaps between sessions. You can also copy the source code from this page and run it anywhere Pine Script® runs.