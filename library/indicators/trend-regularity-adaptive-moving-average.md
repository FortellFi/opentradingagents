**Trend Regularity Adaptive Moving Average** (TRAMA) is the LuxAlgo original that re-times its own smoothing to match the regularity of the trend it is tracking. The TRAMA calculation squares the average number of highest highs and lowest lows recorded over the lookback and uses the result as its smoothing factor, so the line hugs price through persistent trends and settles into a stable shelf when the market goes quiet. That single property makes it useful twice over: as a crossover average and as trailing support and resistance.

## How to Trade the Trend Regularity Adaptive Moving Average?

- **Price crossing the line**: works in any MA crossover system; because TRAMA tightens toward price as a trend extends, crossovers can arrive earlier than a fixed-speed average allows.
- **Flat line**: no new highs or lows are being recorded, a built-in regime filter telling you the market is ranging.
- **Trailing support/resistance**: trail stops behind the line in established moves; its stability in chop makes it a practical risk anchor in volatile markets.

One caveat comes straight from the math: after a prolonged uptrend the smoothing factor is still elevated, so TRAMA can be slow to adapt when the market flips abruptly into a downtrend, and the same applies in reverse. Like its siblings in the [trend family](/library/family/trend/), it rewards persistence, not sudden reversals.

## Trend Regularity Adaptive Moving Average Settings

- **Length**: the indicator period; longer settings record fewer new extremes, producing a smoother, slower line.
- **Src**: the price source the average is computed on.

## Frequently Asked Questions

### What makes TRAMA different from a classic EMA?

An EMA's smoothing constant is fixed by its length; TRAMA recomputes its own every bar from trend regularity. Squaring the factor suppresses small values, which is why the line stays nearly motionless in sideways conditions where an EMA would wobble.

### Which adaptive average should I compare it against?

The [UHL Adaptive MA](/library/indicator/uhl-adaptive-ma/) is a natural cross-check: both adjust their responsiveness to conditions, but from different premises. Running the two side by side quickly shows how TRAMA's extreme-counting approach behaves on your market.

### Is TRAMA free to use?

Yes. It ships in the free tier of the LuxAlgo Library, and Quant, our coding agent, can backtest a TRAMA crossover for you directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.