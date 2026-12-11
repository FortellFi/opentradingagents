# Put/call Ratio

A Breadth, Sentiment & External Data concept (Options-derived) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Put/call Ratio?

The put/call ratio divides the volume of put options traded by the volume of call options traded over a session, either for a single underlying or aggregated across a whole market. Readings above 1 mean more puts changed hands than calls. It is a sentiment gauge with a contrarian reading: heavy put activity is taken as fear or hedging demand, heavy call activity as speculative appetite, and extremes in either direction are watched as signs the crowd's positioning may already be spent.

As a sentiment tool the ratio is usually credited to Martin Zweig, who introduced it in Barron's in the early 1970s. The premise belongs to the contrary-opinion tradition: when nearly everyone has positioned for a fall, much of the selling that would cause it is already done. Cboe institutionalized the measurement and publishes the daily equity-only, index-only, and total ratios most analysts chart.

The aggregate versions differ meaningfully. The equity-only ratio (single-stock options) is the preferred sentiment read because it is dominated by directional speculation and usually sits below 1. The index ratio runs persistently higher because institutions buy index puts as portfolio insurance, so its level reflects hedging more than opinion. The total ratio mixes both. Raw daily values are noisy and thresholds drift as market structure evolves, so practitioners smooth the series and compare it with its own recent distribution rather than fixed levels.

Modern options flow blurs the old mapping of puts to fear. Puts are sold to harvest premium, bought as legs of spreads, and traded in huge volume as same-day expiries, none of which expresses simple directional opinion; heavy flow also feeds dealer hedging, the territory of [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) analysis. The ratio remains a fast, free summary of options activity, but one sentiment input among several, not a verdict.

## How to read the put/call ratio on a chart

The ratio is a data series rather than a pattern, so reading it well is mostly preparation.

1. Choose the series deliberately: equity-only for crowd sentiment, index for institutional hedging tone, total for the blend; for single names, their own options volume.
2. Smooth it: raw daily prints are jagged, and a short moving average, the 10-day a long-standing choice, turns noise into a readable swing.
3. Define extremes relative to its own history, marking the smoothed series' upper and lower bands over a rolling window rather than decade-old fixed thresholds.
4. Plot it beneath the index it describes and study how earlier extremes resolved before trusting the current one.
5. Cross-check with options prices: fear showing up in both option volumes and implied volatility is more convincing than either alone.

## How it's calculated

The ratio of traded put volume to traded call volume, read as a gauge of defensive versus bullish option positioning.

```
PCR_t = PutVol_t / CallVol_t

  PCR_t: put/call ratio for period t
  PutVol_t: total put option contracts traded during period t
  CallVol_t: total call option contracts traded during period t
  t: measurement period, usually one trading day
```

An open-interest variant divides put open interest by call open interest instead of volume.

Readings above 1 mean puts out-traded calls; the CBOE publishes total, equity-only, and index-only series with different typical baselines.

The daily series is noisy, so it is often smoothed with a 5- or 10-day moving average.

## How traders use it

- As a contrarian extreme detector: smoothed equity-only readings in the upper tail of their rolling range, defined by percentile rank or a similar normalization, flag broad fear that has sometimes coincided with tradable lows, while unusually low readings flag complacency. Extremes can extend, so most frameworks wait for price confirmation.
- As confirmation alongside other options-derived gauges: a put/call extreme carries more weight when [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) and the [VIX](https://www.luxalgo.com/library/concept/vix/) are telling the same story about fear or complacency.
- With [open interest](https://www.luxalgo.com/library/concept/open-interest/) instead of volume: OI-based ratios update slowly and read as accumulated positioning rather than daily flow, which some traders use as context around expirations.
- On individual names: a single stock's put/call ratio around earnings shows how speculation is tilted into the print, judged against that symbol's own baseline; normal levels differ enormously between a utility and a story stock.
- In a sentiment dashboard: options-flow fear reads best next to participation measures such as [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) or the [percentage of stocks above key moving averages](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/); a put/call extreme while breadth improves is the combination contrarians hunt at lows.

## Put/call Ratio vs related concepts

- **VIX** (https://www.luxalgo.com/library/concept/vix/): Both are options-derived fear gauges, but the VIX is computed from option prices (implied volatility) while the put/call ratio counts volumes. One tracks the price of insurance, the other the quantity traded; they usually rhyme, and divergences are worth attention.
- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Volume-based put/call ratios measure the day's flow; open interest measures contracts still outstanding. A high ratio today can coexist with put-light positioning overall. Flow answers what traders did today, open interest what remains on the books.
- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): The put/call ratio treats options as opinions; gamma exposure treats them as mechanics, estimating how dealer hedging amplifies or dampens index moves. One infers sentiment from volume, the other models a structural force.

## FAQ

### What counts as a high put/call ratio?

There is no universal threshold. The equity-only ratio usually sits below 1 because call volume normally exceeds put volume, so sustained readings near or above 1 have historically marked unusual fear. Levels also drift as market structure changes, such as the growth of very short-dated options, which is why analysts define extremes relative to a rolling lookback rather than a fixed number.

### Is the put/call ratio based on volume or open interest?

Both versions exist. The common daily sentiment gauge uses volume: puts traded divided by calls traded that session. Open-interest versions divide outstanding put contracts by outstanding calls, so they move slowly and describe accumulated positioning rather than the day's flow. Volume answers what traders did today; open interest answers what exposure is still on the books.

### Who invented the put/call ratio?

Martin Zweig is generally credited with introducing it as a contrarian sentiment measure in the early 1970s, initially in Barron's. Cboe's daily ratios later made it a standard fixture; today's smoothed, equity-only, and per-symbol variants descend from the same idea.

### Is a high put/call ratio bullish or bearish?

On the contrarian reading, unusually high values are treated as bullish, on the logic that fear is close to exhaustion, and unusually low values as complacency warnings. The reading is conditional: put buying in a genuine crisis can stay elevated for weeks while prices fall, so practitioners demand price confirmation.

### Where can you find put/call ratio data?

Cboe publishes daily total, index-only, and equity-only ratios, many charting platforms carry put/call symbols, and a per-stock ratio can be computed from any options chain. Community indicators typically chart those feeds with smoothing and bands.

### Does the put/call ratio exist for crypto?

Yes, where listed options trade: BTC and ETH options markets report put/call volume and open-interest ratios, read the same contrarian way. Coverage is thinner and extremes less standardized than in equities, so crypto analysts weigh them alongside [exchange and stablecoin flows](https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/).

## Implementations in the Library

- Put/call Ratio (LuxAlgo): https://www.luxalgo.com/library/indicator/put-call-ratio/

## Related concepts

- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/put-call-ratio/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/