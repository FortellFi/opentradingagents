# WMA

Also known as: weighted moving average.
A Trend reference entry (Moving-average lineage) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is a WMA?

A WMA (weighted moving average) is a moving average that assigns linearly increasing weights to more recent bars. Over a lookback of N bars, the newest close is multiplied by N, the previous by N minus 1, down to 1 for the oldest; the weighted sum is then divided by the sum of the weights, N(N+1)/2. Strictly, any unequal weighting produces a weighted average, but on charts "WMA" almost always means this linear version, sitting between the equal-weight [SMA](https://www.luxalgo.com/library/concept/sma/) and the exponentially weighted [EMA](https://www.luxalgo.com/library/concept/ema/) in character.

The front-loaded weights make a WMA track price more closely than an SMA of the same length, so it turns earlier at swings at the cost of reacting more to single loud bars. Against a same-length EMA the difference is in the tail rather than the front: a WMA's influence falls linearly and stops dead after N bars, while an EMA's decays exponentially and never fully reaches zero. The WMA also matters as a building block; the Hull Moving Average (HMA) is built entirely from WMAs to cut lag further.

The responsiveness difference is quantifiable: on a steadily trending series a moving average's lag equals the center of mass of its weights, (N-1)/2 bars for an SMA but (N-1)/3 for the linear WMA, roughly two-thirds of the SMA's delay at the same length. The linear form became a standard platform option, sometimes labeled LWMA for linearly weighted, as the simplest scheme that front-loads recency without a decay constant to choose.

Its relatives swap the question the weights answer: a [VWMA](https://www.luxalgo.com/library/concept/vwma/) weights bars by traded volume rather than recency, letting a heavy-volume bar drag the average toward its price regardless of age, while an [adaptive-lookback MA](https://www.luxalgo.com/library/concept/adaptive-lookback-ma/) changes the effective window with conditions instead of fixing the weights. The plain WMA remains the reference: transparent, cheap, and easy to reason about.

## How to calculate a WMA

The calculation is a rolling weighted sum. For a lookback of N bars:

1. Multiply each bar's price (close is the usual source) by its weight: N for the newest bar, N minus 1 for the one before, down to 1 for the oldest.
2. Sum the weighted prices, then divide by the sum of the weights, which equals N(N+1)/2.
3. Roll the window forward one bar and repeat, dropping the oldest price and reweighting the rest.
4. Plot the series. Overlaying an SMA of the same length shows the responsiveness gained, and the extra wiggle paid, for the linear weights.

## How it's calculated

A moving average whose weights decrease linearly with age, so the newest price counts most.

```
WMA_n(t) = ( Σ_(i=0..n-1) (n - i) × P_(t-i) ) / W
W = n × (n + 1) / 2
Expanded: WMA_n(t) = (n × P_t + (n - 1) × P_(t-1) + ... + 1 × P_(t-n+1)) / W

  P_t: price of bar t (default close); P_(t-i) is the price i bars back
  t: current bar index
  i: bar offset, 0 for the current bar
  n: lookback length (commonly 9)
  W: sum of the weights, n × (n + 1) / 2
  WMA_n(t): weighted moving average of length n at bar t
```

The newest bar carries weight n and the oldest weight 1, so a WMA tracks price more closely than an SMA of the same length.

Distinct from the EMA, whose weights decay exponentially and never reach zero.

The Hull MA is built entirely from WMAs of different lengths.

## How traders use it

- As a trend filter: price holding above a rising WMA keeps a long bias, and the line itself often serves as [dynamic support or resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/), though no moving average holds every retest.
- In [crossover systems](https://www.luxalgo.com/library/concept/moving-average-crossovers/), where WMA pairs signal earlier than SMA pairs of the same lengths, trading lag for a higher whipsaw rate.
- As a slope read: the direction and steepness of the WMA act as a simple [MA slope filter](https://www.luxalgo.com/library/concept/ma-slope-filter/), gating other signals on trend strength.
- As a smoothing component inside other tools, from oscillator smoothing to composite averages (the HMA being the best-known WMA construction).
- In [MA ribbon](https://www.luxalgo.com/library/concept/ma-ribbon/) stacks: WMAs of several lengths show trend maturity through the fan's spread and flag transitions when the ribbon compresses and twists.
- As the smoothing inside regime logic: a [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/) built on a WMA responds sooner than the SMA version, at the price of more flip-flops in chop.

## WMA vs other moving averages

- **SMA** (https://www.luxalgo.com/library/concept/sma/): The SMA weights every bar in the window equally, so it is smoother and slower. The WMA's linear weights shift emphasis to recent bars, turning earlier at swings but reacting more to one-off spikes.
- **EMA** (https://www.luxalgo.com/library/concept/ema/): For the same nominal length both put the same weight, 2/(N+1), on the newest bar. They differ in the tail: EMA weights decay exponentially and never fully vanish, while WMA weights fall linearly and cut off entirely after N bars.
- **VWMA** (https://www.luxalgo.com/library/concept/vwma/): Both are weighted averages with different questions behind the weights: the WMA privileges recency, the VWMA participation, heavily traded bars dominating the line.
- **Ehlers SuperSmoother** (https://www.luxalgo.com/library/concept/ehlers-supersmoother/): The SuperSmoother is a two-pole filter engineered to remove short-cycle noise more cleanly than simple weight shapes manage, typically with less lag for comparable smoothness, at the cost of opacity.

## FAQ

### Is a WMA faster than an SMA?

At the same length, yes in the sense of lag: the linear weights let it respond to recent price shifts sooner than the equal-weighted SMA, about one-third sooner on a steady trend. That responsiveness is not free: the WMA also reacts more to isolated spikes, so crossover and slope signals arrive earlier but fail more often in chop.

### What is the difference between a WMA and an EMA?

Both emphasize recent price, and at equal lengths they put the same weight on the newest bar. They differ in the tail: WMA weights decline linearly to zero at the end of the window, while EMA weights decay exponentially and never fully disappear. In practice the two track each other closely, and the length choice usually matters more than the weighting scheme.

### What length should a WMA be?

There is no universally best length. The conventions used for other moving averages apply: shorter lookbacks (roughly 9 to 21 bars) for timing, longer ones (50 and up) for trend and regime context. Because the WMA is front-loaded, a given length behaves like a shorter SMA in lag terms, and whatever you pick should be tested on the market and timeframe you actually trade.

### Is the Hull Moving Average better than a WMA?

The HMA uses WMAs internally, de-lagging one with another and smoothing the result over the square root of the length, so it hugs turns more tightly while staying smooth. The cost is overshoot around sharp reversals and one more layer between you and price. For crossover speed the HMA wins; for a transparent, predictable average the plain WMA is easier to trust.

### Why does my WMA look different on another platform?

Usually the inputs, not the math: a different source price (close versus hl2 or typical price), a different length, or a platform labeling the same linear formula LWMA. The linear WMA is a fixed formula, so identical inputs produce identical output; bigger discrepancies mean the settings differ.

### Can I use a WMA as support and resistance?

In trends price often pulls back to a rising WMA and resumes, the classic dynamic support read. Treat it as a zone of interest rather than a line that must hold: it tends to work in genuine trends and fail in ranges, so most practitioners require trend evidence first and a price trigger such as a [reversal](https://www.luxalgo.com/library/concept/reversal/) bar.

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/

---

Source: https://www.luxalgo.com/library/concept/wma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/