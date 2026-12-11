**Sessions** turns the clock into a chart object: it draws up to four custom trading sessions and builds metrics from the price bars inside each one: a range highlight, a session trendline, a mean, and a session VWAP. Defaults cover the major forex windows; every session time is set in plain hh:mm. Because the math runs on intra-session closes, it is designed for charts of one hour or below, where each window still contains enough bars to measure.

## How to Trade the Sessions?

- **Range highlights**: compare the shaded boxes across the day to see which window produces the widest swings, then build your plan around it.
- **Session trendline**: a fast read of the direction price took within a window, handy for catching an intraday shift early.
- **Mean and VWAP**: the session mean marks an equilibrium level that often acts as support or resistance, while the session VWAP serves as a dynamic level during live trading.
- **Dashboard**: Status shows whether a session is open, Trend scores direction from -1 to 1 (near either extreme means strongly one-way), Volume accumulates activity, and σ measures volatility for ranking windows.

Window-by-window dissection is the heart of [time-based analysis](/library/family/time-seasonality/): knowing which window moves your instrument decides when a setup is worth taking.

## Sessions Settings

- **Enable Session**: turns a configured session and all of its elements on or off.
- **Session Time**: the window's opening and closing times in hh:mm format.
- **Range / Trendline / Mean / VWAP**: toggle each per-session metric individually.
- **Show Dashboard**: displays the overview table, with **Advanced Dashboard** adding the per-session statistics.
- **Show Sessions Divider / Show Daily Divider**: mark session intervals along the chart's base, and draw a dashed vertical line labeled with the weekday at each new day.

## Frequently Asked Questions

### Why do the session metrics look off on high timeframes?

Everything is computed from the bars inside each window, so a chart timeframe above one hour leaves too few bars per session to work with. Keep the chart at one hour or lower: the finer the bars, the cleaner the ranges, trendlines, and VWAPs.

### How is Sessions different from a killzone tool?

[ICT Killzones](/library/indicator/ict-killzones/) frames the handful of windows that school treats as decisive, while Sessions is fully user-defined: any four windows, each with range, trend, mean, VWAP, and dashboard statistics. Reach for it to build your own session map rather than follow a prescribed one.

### Is Sessions free to use?

Yes. Sessions is a free LuxAlgo Library tool. You can also load it into Quant, our coding agent, from this page and study session behavior on any symbol without setup. You can also copy the source code from this page and run it anywhere Pine Script® runs.