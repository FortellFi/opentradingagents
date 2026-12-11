# ATR

Also known as: NATR / ATR %.
A Volatility concept (ATR family) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is ATR?

ATR (Average True Range) is J. Welles Wilder's volatility measure, introduced in his 1978 book New Concepts in Technical Trading Systems. It begins with each bar's true range: the largest of high minus low, the absolute distance from the high to the prior close, and the absolute distance from the low to the prior close. Anchoring to the previous close counts gaps that a plain high-minus-low range would miss. ATR is true range averaged over a lookback, 14 periods in Wilder's original, using his own RMA smoothing.

Two properties govern the read. ATR is direction-blind: it measures how much price moves, not which way, so it rises in panicked selloffs as readily as in strong rallies. And it is denominated in price units, so a reading only means something relative to the instrument itself; dividing by price gives NATR (ATR percent), which makes volatility comparable across markets and across an instrument's own history.

ATR matters because it is the working unit of volatility in trading system design. Stops set in ATR multiples breathe with conditions instead of using fixed ticks, position sizes scaled to ATR keep risk broadly comparable across instruments, and a large family of tools builds on it, including [Keltner Channels](https://www.luxalgo.com/library/concept/keltner-channels/), [Supertrend](https://www.luxalgo.com/library/concept/supertrend/), and the [Chandelier Stop](https://www.luxalgo.com/library/concept/chandelier-stop/). None of that makes it predictive on its own: ATR describes recent movement, and volatility regimes can shift abruptly.

## How to calculate ATR

Everything flows from the true range of a single bar; ATR is its smoothed average.

1. For each bar, compute true range: the greatest of high minus low, the absolute value of high minus the previous close, and the absolute value of low minus the previous close.
2. Average true range over the lookback. Wilder used 14 periods with his RMA smoothing: current ATR equals the prior ATR times 13, plus the newest true range, divided by 14.
3. Read the result in price units: an ATR of 2.50 on a 100-dollar stock means a typical bar's effective travel is about 2.5 percent of price.
4. Check the smoothing before comparing across platforms: an SMA or EMA of true range at the same length responds faster than Wilder's RMA and prints different values.

## How it's calculated

A smoothed average of the bar-by-bar true range, measuring volatility in price units with gaps included.

```
TR_t = max(H_t - L_t, abs(H_t - C_(t-1)), abs(L_t - C_(t-1)))
ATR_t = (ATR_(t-1) × (n - 1) + TR_t) / n
Seed value: ATR_n = (1/n) × Σ TR_i, summed over i = 1 to n
NATR_t = 100 × ATR_t / C_t

  t: bar index
  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t (C_(t-1) is the prior close)
  TR_t: true range of bar t
  n: smoothing length (commonly 14)
  ATR_t: Average True Range at bar t
  NATR_t: normalized ATR at bar t, in percent of price
  i: summation index over the first n bars
```

Line 2 is Wilder's smoothing (RMA), equal to an EMA with alpha = 1/n; platforms offering SMA or EMA smoothing instead print different values.

On the first bar of history there is no prior close, so TR_1 = H_1 - L_1.

ATR is in price units and not comparable across symbols; NATR (ATR percent) rescales it for comparison.

## How traders use it

- For stop placement: setting initial and trailing stops a multiple of ATR beyond entry or structure scales the buffer to current conditions; the conventions live under [ATR-based Stop Distance](https://www.luxalgo.com/library/concept/atr-based-stop-distance/) and the [ATR Trailing Regime](https://www.luxalgo.com/library/concept/atr-trailing-regime/).
- For position sizing: fixing the cash risk per trade while the stop distance floats with ATR, the core of [Volatility-targeted Sizing](https://www.luxalgo.com/library/concept/atr-based-stop-distance/), makes a position in a quiet instrument and one in a wild instrument carry comparable practical risk.
- As a breakout filter: requiring a close beyond a level by a fraction of ATR, or a bar whose range exceeds an ATR multiple, screens out [breakouts](https://www.luxalgo.com/library/concept/breakout/) too small to distinguish from noise.
- As a regime gauge: rising versus falling ATR separates expansion from contraction phases ([ATR Expansion/contraction](https://www.luxalgo.com/library/concept/atr-expansion-contraction/)), which adaptive systems use to switch parameters, widen targets, or stand aside.

## ATR vs other volatility measures

- **ATR Bands** (https://www.luxalgo.com/library/concept/atr-bands/): ATR is a scalar volatility reading; ATR Bands project that scalar around price or a moving average to make a tradable envelope. The bands inherit ATR's smooth, gap-aware character.
- **Close-to-close Historical Volatility** (https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/): Historical volatility is the standard deviation of close-to-close returns, usually annualized. It sees only closing prices, ignoring the highs and lows inside each bar that true range includes, and it is expressed in percent terms where ATR is in price units.
- **BandWidth** (https://www.luxalgo.com/library/concept/bandwidth/): BandWidth measures the spread of Bollinger Bands relative to their middle band, a normalized, standard-deviation-based gauge. ATR answers the same how-volatile question from bar ranges rather than the dispersion of closes.
- **ADX / DMI System** (https://www.luxalgo.com/library/concept/adx-dmi-system/): ADX, also Wilder's and also non-directional as a line, measures trend strength from directional movement. ATR measures raw movement regardless of whether it trends; a choppy market can have high ATR and low ADX at once.

## FAQ

### What is a good ATR period setting?

Wilder's default is 14, and most platforms ship with it. Shorter lookbacks (5 to 10) react faster to volatility shocks; longer ones (20 and up) give a steadier baseline. No setting is best everywhere: what matters is applying the same length consistently so today's reading is comparable with past readings.

### Is a high ATR bullish or bearish?

Neither. ATR carries no directional information; it rises whenever bars get bigger, whichever way price is moving. In equities, ATR spikes are more common during selloffs because volatility tends to rise faster when prices fall, but that is a property of markets, not of the indicator. Direction has to come from other tools.

### How do you use ATR for a stop loss?

Place the stop a multiple of ATR beyond your entry or beyond the structure you are trading against; multiples between about 1.5 and 3 are common conventions. The point is proportionality: the stop widens when ranges widen. It does not guarantee you avoid being stopped out, it only calibrates the distance to current conditions.

### What is the difference between ATR and NATR?

NATR divides ATR by the closing price and multiplies by 100, turning a price-unit reading into a percentage. That makes instruments comparable, since a 5-point ATR means very different things at a price of 50 versus 5,000, and it keeps long histories consistent as an instrument's price level changes.

### Why is ATR different on different platforms?

Usually the smoothing. Wilder's RMA is the classic choice, but some platforms average true range with an SMA or EMA of the same length, which produces visibly different values, especially right after volatility shocks. Session definitions, and whether the data includes overnight or extended-hours bars, also change true range itself.

## Implementations in the Library

- ATR Exceedance Probability Model (LuxAlgo): https://www.luxalgo.com/library/indicator/atr-exceedance-probability-model/
- Chandelier Exit Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/chandelier-exit-oscillator/
- Average True Range (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/average-true-range/

## Related concepts

- ATR Bands: https://www.luxalgo.com/library/concept/atr-bands/
- ATR Expansion/contraction: https://www.luxalgo.com/library/concept/atr-expansion-contraction/
- ATR-based Stop Distance: https://www.luxalgo.com/library/concept/atr-based-stop-distance/
- Average Daily Range: https://www.luxalgo.com/library/concept/average-daily-range/

---

Source: https://www.luxalgo.com/library/concept/atr/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/