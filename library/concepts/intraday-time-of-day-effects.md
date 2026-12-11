# Intraday Time-of-day Effects

Also known as: lunch doldrums, power hour.
A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 8 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Intraday Time-of-day Effects?

Intraday time-of-day effects are the repeatable patterns that volume, volatility, and liquidity trace across the trading day. On equity markets, activity typically runs heavy in the first hour after the open, thins into a midday lull traders call the lunch doldrums, and re-accelerates into the close, the stretch nicknamed power hour. Averaged over many days, volume and range per time slot form the U-shaped curve documented in market microstructure research. The causes are mechanical: overnight news reprices at the open, institutions work orders benchmarked to [VWAP](https://www.luxalgo.com/library/concept/session-vwap/) and the closing price, market-on-close imbalances land late, and economic releases arrive at fixed clock times.

The clock matters beyond markets with a bell. FX activity concentrates where [trading sessions](https://www.luxalgo.com/library/concept/trading-sessions/) overlap, the London-New York overlap above all, and even 24/7 crypto keeps a schedule tied to US and European hours. The practical point is that a signal's meaning depends on when it fires: a breakout on thin lunchtime volume fails more readily than the same breakout in an active window, and an indicator calibrated on midday volatility is mis-scaled at the open. Time-of-day context is one of the cheapest filters available, but it describes averages; any single day, especially a news day, can ignore the script.

## How to measure time-of-day effects

A time-of-day profile is an average across many days, so the work is mostly careful bookkeeping.

1. Bin the day. Split the session into fixed clock-time slots (5, 15, or 30 minutes are common) in a single stated timezone, and decide explicitly how daylight-saving transitions are handled.
2. Average across days. For each slot, compute the mean or median volume and bar range over a large sample of days; medians resist distortion from one-off event days.
3. Read the curve. Peaks mark the active windows (the open, major session overlaps, the close) and troughs mark the doldrums. Comparing today's slot against its own historical average, the logic behind [relative volume](https://www.luxalgo.com/library/concept/relative-volume/), flags abnormal days early.
4. Separate scheduled events. Days with major releases behave differently by design, so profile them apart from ordinary days or the averages will blur both regimes.

## How traders use it

- As a trade-window filter: breakout and momentum entries are often restricted to statistically active windows (the first hour, session overlaps, the final hour) and switched off through the midday lull, where compressed ranges make false starts more common.
- To normalize readings: judging current volume or volatility against the same clock-time's average, rather than against the last few bars, stops the open from always looking extreme and lunchtime from always looking dead.
- To adapt risk through the day: when volatility tends to expand into the close, later entries argue for wider stops or smaller size, and some intraday traders simply flatten ahead of windows their profile marks as dead.
- As raw material for session playbooks: [session high/low statistics](https://www.luxalgo.com/library/concept/session-high-low-statistics/) and [opening range](https://www.luxalgo.com/library/concept/opening-range-and-orb/) models are time-of-day effects made tradable, pinning down when extremes and directional moves tend to occur.

## Intraday Time-of-day Effects vs related concepts

- **Session Open/close Behaviors** (https://www.luxalgo.com/library/concept/session-open-close-behaviors/): That concept zooms in on the events at session boundaries: opening auctions, gaps, closing rotations. Time-of-day effects cover the entire intraday clock, including the quiet stretches between the boundaries.
- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones are named, prescriptive windows from the ICT school, chosen because institutional activity is expected there. Time-of-day effects are the measured tendencies such windows can be derived from and tested against.
- **Day-of-week Effects** (https://www.luxalgo.com/library/concept/day-of-week-effects/): The same family of calendar seasonality at a coarser grain: day-of-week effects compare Mondays with Fridays, while time-of-day effects compare 10 am with 2 pm inside a single day.

## FAQ

### What is power hour in the stock market?

The final hour of the US regular session, 3 to 4 pm Eastern, when volume and volatility typically rebuild after the midday lull. Index-fund rebalancing, market-on-close order flow, and intraday traders closing positions all concentrate there. It is a tendency visible in long-run averages, not a guarantee that any particular afternoon will move.

### What are the lunch doldrums in trading?

The midday stretch, often placed roughly between 11:30 am and 2 pm Eastern for US equities, when participation thins and ranges contract as institutional execution slows. Breakouts attempted there fail more readily for lack of follow-through. The boundaries are fuzzy, and on days with scheduled news the doldrums may not appear at all.

### Do time-of-day effects exist in forex and crypto?

Yes, with different shapes. FX activity clusters around session overlaps, the London-New York overlap above all, rather than around a single open and close. Crypto trades continuously yet still shows elevated activity during US and European hours and around perpetual funding timestamps. Each 24-hour market needs its own measured profile, not an equity template.

## Implementations in the Library

- Power Hour Trendlines (LuxAlgo): https://www.luxalgo.com/library/indicator/power-hour-trendlines/
- Power Hour Breakout Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/power-hour-breakout-signals/
- Volume Forecasting (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-forecasting/
- Volume Surprise (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-surprise/
- Periodic Activity Tracker (LuxAlgo): https://www.luxalgo.com/library/indicator/periodic-activity-tracker/
- Volume by Time (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-by-time/
- Peak Trading Activity Graphs (LuxAlgo): https://www.luxalgo.com/library/indicator/peak-trading-activity-graphs/
- High/Low Location Frequency (LuxAlgo): https://www.luxalgo.com/library/indicator/high-low-location-frequency/

## Related concepts

- Trading Sessions: https://www.luxalgo.com/library/concept/trading-sessions/
- Session High/low Statistics: https://www.luxalgo.com/library/concept/session-high-low-statistics/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- RTH vs ETH: https://www.luxalgo.com/library/concept/rth-vs-eth/
- Futures Roll Dates: https://www.luxalgo.com/library/concept/futures-roll-dates/
- Expiration Effects: https://www.luxalgo.com/library/concept/expiration-effects/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/