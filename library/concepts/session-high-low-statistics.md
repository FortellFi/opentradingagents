# Session High/low Statistics

A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Session High/low Statistics?

Session high/low statistics measure when a session's extreme prices tend to form. Instead of treating the high and low of the day as if they could land anywhere, the method bins each historical session by clock time, records which bin printed the high and which printed the low, and aggregates the sample into a frequency distribution. The output is a probability map of the trading day: how often the daily high forms in the opening hour, how often the low prints during a given one of the [trading sessions](https://www.luxalgo.com/library/concept/trading-sessions/), how often an extreme set early survives untouched to the close.

On most markets the distribution is far from uniform. Highs and lows cluster near the open and, less strongly, into the close, while quiet midday bins print extremes least often; in 24-hour markets, certain sessions habitually host the day's extreme. These base rates matter because they reframe ordinary decisions: whether a morning sweep is a plausible low of day, whether chasing a fresh high at lunch is fighting the odds, whether a late extreme is likely to keep extending. They are tendencies, not certainties, and trend days and news days routinely break them.

## How to calculate session high/low statistics

The measurement is simple enough to run in a spreadsheet, but the details (timezone, session definition, sample checks) decide whether the output is signal or noise.

1. Define the session and the bins. Choose explicit boundaries (the regular session or a named window; see [RTH vs ETH](https://www.luxalgo.com/library/concept/rth-vs-eth/)) and divide them into fixed clock-time buckets, for example 30 or 60 minutes, in one stated timezone with daylight-saving transitions handled deliberately.
2. Tag each historical session. For every session in the sample, record which bucket printed the session high and which printed the low; each session contributes exactly one high observation and one low observation.
3. Aggregate into frequencies. Compute the percentage of sessions whose high fell in each bucket, and the same separately for lows. Conditioning on context (day of week, up-day versus down-day, open above or below the prior close) often sharpens the picture, at the cost of a smaller sample per condition.
4. Test stability before trusting it. Split the sample in half and compare the two distributions; a cluster that appears in only one half is more likely noise than edge, and regime shifts can retire old tendencies.

## How it's calculated

A frequency profile of the time of day at which each trading session printed its high and its low, built from the last N sessions.

```
1. Define the session window (an exchange session or a custom time range) and split it into equal time buckets of length b, for example 30 minutes.
2. For each of the last N completed sessions s, find the session high H_s as the maximum bar high and the session low L_s as the minimum bar low inside the window.
3. Assign session s a high bucket, the bucket holding the first bar that touches H_s, and a low bucket, the bucket holding the first bar that touches L_s.
4. For each bucket k, count CountHigh_k = number of sessions whose high bucket is k, and CountLow_k = number of sessions whose low bucket is k.
5. FreqHigh_k = 100 × CountHigh_k / N
6. FreqLow_k = 100 × CountLow_k / N
7. Plot FreqHigh_k and FreqLow_k across the session; peaks mark the times when session extremes formed most often.

  b: bucket length (commonly 30 or 60 minutes)
  N: number of past sessions sampled
  s: session index
  H_s: highest high of session s
  L_s: lowest low of session s
  k: bucket index within the session
  CountHigh_k: number of sampled sessions whose high formed in bucket k
  CountLow_k: number of sampled sessions whose low formed in bucket k
  FreqHigh_k: percent of sampled sessions whose high formed in bucket k
  FreqLow_k: percent of sampled sessions whose low formed in bucket k
```

The session definition and timezone drive the result; the same bars binned from a different session start produce different peaks.

When an extreme is touched more than once, convention assigns it to the first touch.

Even a driftless random walk puts its extremes near the open and close more often than mid-session (arcsine law), so judge peaks against that baseline.

## How traders use it

- To time reversal attempts: on a market whose lows cluster in the morning, a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of the overnight low at 10 am is a statistically stronger low-of-day candidate than the same sweep at 1 pm.
- To judge whether the extreme is in: as the session ages past the windows where extremes usually form, the odds that the current high or low survives improve, which supports holding winners toward the close instead of exiting on every wobble.
- To ground opening-range models: high/low location frequencies quantify how often the day's extreme forms inside the first 30 to 60 minutes, the statistical footing beneath opening-range and [defining range](https://www.luxalgo.com/library/concept/defining-range/) frameworks.
- To map sweep targets: sessions that habitually set the extreme are also where stops accumulate, so the same statistics double as a guide to [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) likely to be run later in the day.

## Session High/low Statistics vs related concepts

- **Intraday Time-of-day Effects** (https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/): Time-of-day effects describe how volume and volatility move across the session clock in general. Session high/low statistics ask one narrower question: in which window the session's extreme prices tend to print.
- **Prior Period Levels** (https://www.luxalgo.com/library/concept/prior-period-levels/): Prior period levels put yesterday's or last week's actual high and low on today's chart as reference prices. High/low statistics describe timing distributions across many sessions, not specific price levels.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): The opening range is a single early window traded with breakout rules. Session high/low statistics are the measurements that say how often the day's extreme actually forms inside such a window, and how often it later breaks.

## FAQ

### When is the high or low of the trading day usually set?

On many instruments a disproportionate share of daily highs and lows form early in the regular session, near the open, with a secondary cluster into the close; quiet midday hours print extremes least often. The exact split varies by market, session definition, and regime, so measure the instrument you trade rather than borrowing a number.

### How much history do you need for session high/low statistics?

Enough sessions for the frequencies to stop shifting as you add data; a few hundred sessions is a common starting point. More history is not automatically better: exchange-hour changes, daylight-saving shifts, and regime changes can make old sessions unrepresentative, so many traders re-estimate on a rolling window and check that both halves of the sample agree.

### Can session high/low statistics predict today's high or low?

No. They are base rates across many sessions, not a forecast for any single one. A market that usually sets its low before noon can still bottom on the final bar of a news day. Most traders use the statistics to weight scenarios and time entries, then require structure or order-flow confirmation before acting.

## Implementations in the Library

- High/Low Location Frequency (LuxAlgo): https://www.luxalgo.com/library/indicator/high-low-location-frequency/
- Session Levels Predictor (LuxAlgo): https://www.luxalgo.com/library/indicator/session-levels-predictor/
- DR/IDR Candles (LuxAlgo): https://www.luxalgo.com/library/indicator/dr-idr-candles/
- Asia Sweep Reversals (LuxAlgo): https://www.luxalgo.com/library/indicator/asia-sweep-reversals/

## Related concepts

- Trading Sessions: https://www.luxalgo.com/library/concept/trading-sessions/
- Intraday Time-of-day Effects: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- RTH vs ETH: https://www.luxalgo.com/library/concept/rth-vs-eth/
- Futures Roll Dates: https://www.luxalgo.com/library/concept/futures-roll-dates/
- Expiration Effects: https://www.luxalgo.com/library/concept/expiration-effects/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/session-high-low-statistics/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/