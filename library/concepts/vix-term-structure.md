# VIX Term Structure

Also known as: contango/backwardation.
A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the VIX term structure?

The VIX term structure is the curve of expected S&P 500 volatility across time horizons, built from the spot [VIX](https://www.luxalgo.com/library/concept/vix/) and the strip of VIX futures expiring in successive months. Cboe's related indices (VIX9D, VIX3M, VIX6M) extend the same idea to fixed windows. Lining these values up by maturity shows whether the market prices near-term volatility above or below longer-dated volatility.

An upward-sloping curve, contango, is the normal state: spot and front-month futures sit below later months, reflecting calm conditions plus the premium sellers charge for insuring the future. A downward-sloping curve, backwardation, appears under stress: demand for immediate protection lifts spot above the futures, effectively pricing that current turmoil will fade. Because [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) tends to mean-revert, the slope of this curve is one of the most widely watched volatility regime gauges in equities.

The curve also governs VIX-linked ETPs. In contango, products holding long futures pay a roll cost as contracts converge down toward spot, which is why long-volatility products decay in quiet markets and short-volatility strategies harvest carry. In backwardation the roll flips in favor of longs.

## How to read the VIX term structure

The inputs are published daily; reading the curve is a matter of lining them up by maturity.

1. Pull spot VIX and the VIX futures settlement for each listed month from Cboe, or use VIX9D, VIX, VIX3M, and VIX6M as fixed-horizon points.
2. An upward slope is contango, the calm-market default; spot trading above the front months is backwardation and flags active stress.
3. Watch the VIX/VIX3M ratio: below 1.0 is ordinary, while a sustained push above 1.0 marks an inverted, risk-off curve.
4. Track how fast inversions resolve: a curve that snaps back to contango within days is often read as a shock burning out rather than one just beginning.

## Why there's no indicator for this

The term structure cannot be computed from any single symbol's price and volume. It requires the VIX futures chain, settlement prices and expiry dates for every listed contract, or the family of Cboe volatility indices, all of which are separate licensed data series. A platform that carries those symbols can plot them side by side, and [ratio charts](https://www.luxalgo.com/library/concept/ratio-charts/) such as VIX/VIX3M reproduce a useful slice of the curve, but an indicator running on an equity or index chart has no access to futures chain data and cannot reconstruct it. Dashboards that draw the full curve are repackaging licensed futures quotes, not deriving anything from the chart itself.

## How traders use it

- As a regime filter: some systematic volatility and equity strategies trade only while the curve is in contango and cut risk or flip defensive during backwardation.
- As a stress dial in selloffs: deepening inversion says protection demand is still rising, while re-steepening is often an early hint that the panic phase is exhausting itself.
- For carry: roll-down and short-volatility trades exist because of contango, and the curve defines when the premium is there to harvest.
- As confirmation alongside internals: pairing curve shape with breadth reads like [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) or a composite such as the [Fear & Greed Index](https://www.luxalgo.com/library/concept/fear-and-greed-index/) helps separate a volatility blip from a genuine regime turn.

## VIX term structure vs related measures

- **VIX** (https://www.luxalgo.com/library/concept/vix/): The headline index is one point on the curve. Term structure analysis reads the slope between points, which often changes character before the level does.
- **Implied Volatility** (https://www.luxalgo.com/library/concept/implied-volatility/): Implied volatility describes option pricing for one asset at one horizon. The term structure arrays those expectations across horizons, turning IV into a regime clock.

## FAQ

### What does contango in VIX futures mean?

Later-dated futures price above spot VIX. It is the normal state, reflecting calm markets and a volatility risk premium, and it imposes a steady roll cost on long-volatility ETPs.

### Is backwardation always bearish?

It confirms stress already present rather than predicting more. Deep, fast inversions have often appeared near capitulation lows, so practitioners read the change in slope, not just its sign.

### Why do long-VIX products lose value over time?

In contango they repeatedly roll into more expensive futures that then decay toward spot. That structural roll cost erodes them through calm stretches even when spot VIX barely moves.

### What is the difference between the VIX and its term structure?

The VIX is a single 30-day point. The term structure is the whole curve across maturities, and its slope carries regime information that the headline level alone does not.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/vix-term-structure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/