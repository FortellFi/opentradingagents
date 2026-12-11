# Bollinger Bands

A Volatility concept (Band & channel systems) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Bollinger Bands?

Bollinger Bands are a three-line volatility envelope developed by John Bollinger in the early 1980s. The middle band is a moving average, by default a 20-period [SMA](https://www.luxalgo.com/library/concept/sma/) of closes. The upper and lower bands sit two standard deviations above and below it, with the deviation measured over the same 20-bar window. Standard deviation gauges how widely prices are scattering, so the bands widen in volatile markets and tighten in quiet ones without any manual adjustment.

That adaptive width makes the bands a relative definition of high and low. A tag of the upper band says price is stretched against its recent average, not that it must reverse; in strong trends price can close along a band for many bars. Two companion measures sharpen the read: [%B](https://www.luxalgo.com/library/concept/percent-b/) locates price within the bands on a 0-to-1 scale, and [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) expresses band spread as a fraction of the middle band, the standard way to quantify compression.

The bands matter because one overlay frames both regimes: narrow bands flag coiling that often precedes expansion (the [Bollinger Squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/)), wide bands warn that a move is already extended, and the middle band doubles as a drifting mean for reversion targets. The hedge is built in. Band tags are information, not signals, and by Bollinger's own account default settings contain roughly 88 to 89 percent of price action, not the textbook 95, so closes beyond the bands are expected events.

## How to calculate Bollinger Bands

The construction takes one average and one dispersion measure over the same window.

1. Compute the middle band: a 20-period simple moving average of closing prices is the standard default.
2. Compute the standard deviation of the same closes over the same 20 bars (most charting platforms use the population form).
3. Plot the upper band at the middle plus two standard deviations and the lower band at the middle minus two.
4. If you change the lookback, scale the multiplier with it: Bollinger suggested roughly 1.9 standard deviations at 10 periods and 2.1 at 50 to keep containment comparable.

## How it's calculated

Bollinger Bands frame price with an upper and lower band set k standard deviations around an n-bar simple moving average.

```
Basis_t = (Σ C_i over i = t-n+1 .. t) / n
SD_t = sqrt( (Σ (C_i - Basis_t)^2 over i = t-n+1 .. t) / n )
Upper_t = Basis_t + k × SD_t
Lower_t = Basis_t - k × SD_t

  C_i: source price of bar i (close by default)
  i: bar index inside the lookback window
  t: current bar index
  n: moving average length (default 20)
  Basis_t: middle band, the n-bar SMA
  SD_t: standard deviation of the source over the last n bars
  k: standard deviation multiplier (default 2)
  Upper_t: upper band
  Lower_t: lower band
```

Most platforms use the population standard deviation (divide by n, as above); dividing by n - 1 widens the bands slightly.

Derived readings: %B = (C_t - Lower_t) / (Upper_t - Lower_t) and BandWidth = (Upper_t - Lower_t) / Basis_t.

## How traders use it

- As a compression screen: extreme low BandWidth marks a coiling market, and traders prepare for expansion while taking direction from the eventual break, structure, or volume, since the squeeze itself is direction-neutral; the [TTM Squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) formalizes this by checking when the bands fit inside an ATR-based channel.
- For range mean reversion: inside a [trading range](https://www.luxalgo.com/library/concept/trading-range/), an outer-band tag followed by a close back inside sets up rotation toward the middle band, the template behind [Bollinger Band Tag Reversion](https://www.luxalgo.com/library/concept/bollinger-band-tag-reversion/).
- For trend riding: strong trends walk the outer band while the middle band catches [pullbacks](https://www.luxalgo.com/library/concept/pullback/), so repeated closes on the band read as strength to hold, not overextension to fade.
- As a normalization layer: %B maps any instrument onto the same 0-to-1 scale, feeding screeners, divergence checks, and systematic rules that need volatility-adjusted inputs rather than raw price.

## Bollinger Bands vs other bands and channels

- **Keltner Channels** (https://www.luxalgo.com/library/concept/keltner-channels/): Keltner Channels center on an EMA and set width with ATR rather than standard deviation. ATR is smoother, so Keltners contract less violently; the Bollinger-inside-Keltner condition is the basis of the TTM Squeeze.
- **Donchian Channels** (https://www.luxalgo.com/library/concept/donchian-channels/): Donchian Channels plot the highest high and lowest low of the lookback, with no average and no deviation term. They mark range extremes for breakout logic, while Bollinger Bands mark statistical distance from a mean.
- **Envelope** (https://www.luxalgo.com/library/concept/envelope/): A moving average envelope offsets the MA by a fixed percentage, so its width never adapts. Bollinger Bands replace the fixed offset with a standard-deviation term that expands and contracts with volatility.
- **STARC Bands** (https://www.luxalgo.com/library/concept/starc-bands/): STARC Bands shift a simple moving average by a multiple of ATR, closer in spirit to Keltner Channels. ATR-based bands respond to true range, including gaps, rather than to the dispersion of closes.

## FAQ

### What are the standard Bollinger Band settings?

A 20-period simple moving average with bands two standard deviations above and below it. Bollinger recommended scaling the multiplier with the lookback, roughly 1.9 standard deviations at 10 periods and 2.1 at 50, and cautioned against treating any single setting as optimal for every market. Consistency matters more than the exact numbers.

### Is touching the upper Bollinger Band a sell signal?

No. A band tag only says price is stretched relative to its 20-bar average. In strong uptrends price can close along the upper band for extended stretches, which is a sign of strength. Most methods require a confirming close back inside the bands, a momentum divergence, or clear range context before fading a tag.

### What is a Bollinger Band squeeze?

A squeeze is when BandWidth contracts to an extreme low for that instrument, showing volatility compression. Squeezes often precede expansions, but they say nothing about direction, and the first break out of a squeeze can be a head fake, a possibility Bollinger himself documented. Direction comes from the subsequent close, structure, or volume.

### Do Bollinger Bands contain 95% of price action?

No. The 95 percent figure assumes normally distributed, independent returns, and price series are neither. Bollinger's own work found containment closer to 88 or 89 percent at default settings. Treat moves beyond the bands as uncommon but expected events rather than statistical anomalies, and expect containment to vary by instrument and period.

### What is %B and how is it read?

%B measures where price sits within the bands: price minus the lower band, divided by the upper band minus the lower band. A value of 1 means price is at the upper band, 0 at the lower band, and 0.5 at the middle. Readings above 1 or below 0 mean price has closed outside the bands entirely.

## Implementations in the Library

- Bollinger Bands Breakout Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/bollinger-bands-breakout-oscillator/
- Bollinger Bands (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/bollinger-bands/

## Related concepts

- Donchian Channels: https://www.luxalgo.com/library/concept/donchian-channels/
- Envelope: https://www.luxalgo.com/library/concept/envelope/
- %B: https://www.luxalgo.com/library/concept/percent-b/
- BandWidth: https://www.luxalgo.com/library/concept/bandwidth/
- Bollinger Squeeze: https://www.luxalgo.com/library/concept/bollinger-squeeze/
- Band Walk: https://www.luxalgo.com/library/concept/band-walk/
- Bollinger Band Tag Reversion: https://www.luxalgo.com/library/concept/bollinger-band-tag-reversion/
- Double Bollinger Zones: https://www.luxalgo.com/library/concept/double-bollinger-zones/
- Fibonacci Bollinger Bands: https://www.luxalgo.com/library/concept/fibonacci-bollinger-bands/
- Keltner Channels: https://www.luxalgo.com/library/concept/keltner-channels/

---

Source: https://www.luxalgo.com/library/concept/bollinger-bands/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/