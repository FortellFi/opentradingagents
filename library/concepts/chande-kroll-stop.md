# Chande Kroll Stop

A Trend concept (Trend-following systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Chande Kroll stop?

The Chande Kroll stop is a volatility-based trailing stop that plots two lines on the chart: a stop for long positions below price and a stop for short positions above it. Introduced by Tushar Chande and Stanley Kroll in their 1994 book The New Technical Trader, it anchors each stop to the recent extreme of price, offsets it by a multiple of [ATR](https://www.luxalgo.com/library/concept/atr/), and then smooths the result by taking the most conservative value over a second window. The two-stage construction is the distinctive part: the extra highest/lowest pass keeps the stop from loosening the moment volatility contracts.

The design goal is the standard one for volatility stops: place the exit far enough away that ordinary noise does not trigger it, but close enough that a genuine reversal is not allowed to run. Because both the anchor (recent extremes) and the offset (ATR) adapt to conditions, the stop widens in volatile markets and tightens in quiet ones without manual adjustment.

Traders also read the pair of lines as a regime display. Price holding above both lines suggests an uptrend, price below both suggests a downtrend, and price trapped between them marks indecision, which gives the tool a secondary role as a trend filter beyond exit management.

## How it's calculated

Preliminary stops are built from recent extremes offset by an ATR multiple, then a second pass takes the most conservative value over q bars.

```
prelim_high_stop_t = highest(high, p) - x * ATR(p)
prelim_low_stop_t = lowest(low, p) + x * ATR(p)
stop_short_t = highest(prelim_high_stop, q)
stop_long_t = lowest(prelim_low_stop, q)

  t: current bar index
  p: lookback for extremes and ATR (default 10)
  x: ATR multiplier (default 1)
  q: smoothing lookback for the second pass (default 9)
  highest(high, p): highest high over the last p bars
  lowest(low, p): lowest low over the last p bars
  ATR(p): average true range over p bars
  stop_short_t: trailing stop line for short positions, plotted above price
  stop_long_t: trailing stop line for long positions, plotted below price
```

Defaults of p = 10, x = 1, q = 9 follow the common charting implementation; the original book presentation and platform versions vary in exact parameters.

Larger x widens both stops; larger q makes them slower to release after a volatility spike.

## How traders use it

- As a trailing exit: longs are held while price stays above the long stop and closed when it closes below; shorts mirror this against the upper line. The second-pass smoothing means the stop ratchets rather than fluttering with every ATR change.
- As an entry filter: many users only take longs when price is above both lines and shorts when below both, treating the corridor between the lines as no-trade territory.
- As a [stop-and-reverse](https://www.luxalgo.com/library/concept/stop-and-reverse/) frame: aggressive implementations flip position when price crosses from one side of the pair to the other, accepting whipsaw costs in ranges in exchange for never missing a large trend.
- Its limitations are those of every volatility stop: in tight congestion the two lines converge and produce alternating exits, and a single expansion bar can push the stop far from price, giving back open profit before the exit triggers. Position sizing should account for the stop distance actually plotted, not a fixed percentage.

## Chande Kroll stop vs other trailing stops

- **Chandelier stop** (https://www.luxalgo.com/library/concept/chandelier-stop/): The chandelier stop hangs a single ATR multiple off the highest high (or lowest low) with no second smoothing pass. The Chande Kroll construction adds the extra highest/lowest stage, which keeps the stop from stepping backward when volatility briefly contracts.
- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Supertrend collapses the same ATR-band idea into one flip-flopping line that is always either support or resistance. The Chande Kroll stop keeps both lines on screen simultaneously, which shows the neutral corridor Supertrend hides.
- **Parabolic SAR** (https://www.luxalgo.com/library/concept/parabolic-sar/): Parabolic SAR tightens on a time-based acceleration schedule, so it eventually forces an exit even in a flat market. The Chande Kroll stop tightens only when price extremes and ATR justify it, so it can trail a slow trend indefinitely.

## FAQ

### What are the default Chande Kroll stop settings?

Common charting defaults are a 10-bar lookback, an ATR multiplier of 1, and a 9-bar second-pass window. Published variants use wider combinations, so treat the defaults as a starting point rather than the definitive specification.

### Can the Chande Kroll stop be used for entries?

Yes, price closing beyond both lines is often read as a trend signal, and some traders trade the crossings as a stop-and-reverse system. Expect whipsaws in ranges, since the lines converge exactly when conditions are least directional.

### How is it different from a fixed-percentage trailing stop?

A fixed-percentage stop ignores volatility, so it is too tight in wild markets and too loose in quiet ones. The Chande Kroll stop scales its distance with ATR and anchors to actual price extremes, adapting automatically.

### Does the stop ever move against the position?

The second-pass highest/lowest smoothing limits backsliding over its q-bar window, but after a large volatility expansion the recomputed stop can sit farther from price than it did some bars earlier. It is not a strict ratchet like Parabolic SAR.

## Implementations in the Library

- Chande Kroll Stop (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/chande-kroll-stop/

## Related concepts

- Supertrend: https://www.luxalgo.com/library/concept/supertrend/
- Parabolic SAR: https://www.luxalgo.com/library/concept/parabolic-sar/
- Chandelier Stop: https://www.luxalgo.com/library/concept/chandelier-stop/
- Donchian Trend Rules: https://www.luxalgo.com/library/concept/donchian-trend-rules/
- ATR Trailing Regime: https://www.luxalgo.com/library/concept/atr-trailing-regime/
- Gann HiLo Activator: https://www.luxalgo.com/library/concept/gann-hilo-activator/
- Alligator: https://www.luxalgo.com/library/concept/alligator/
- NRTR: https://www.luxalgo.com/library/concept/nrtr/
- Halftrend: https://www.luxalgo.com/library/concept/halftrend/
- Trend Magic: https://www.luxalgo.com/library/concept/trend-magic/

---

Source: https://www.luxalgo.com/library/concept/chande-kroll-stop/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/