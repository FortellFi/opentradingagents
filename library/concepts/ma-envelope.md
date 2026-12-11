# MA Envelope

Also known as: percent bands.
A Trend concept (Moving-average lineage) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an MA Envelope?

An MA Envelope is a moving average with two bands offset above and below it by a fixed amount, most often a set percentage of the average's value (hence the alias "percent bands"). The center line can be any average, with the [SMA](https://www.luxalgo.com/library/concept/sma/) and [EMA](https://www.luxalgo.com/library/concept/ema/) the usual choices; the upper and lower bands are simply that line shifted up and down by the chosen percent. The result frames how far price has strayed from its own mean.

The defining trait is that the width is constant in percentage terms. Unlike Bollinger Bands, which breathe with measured volatility, an envelope stays the same relative distance from its center in all conditions, so the "right" percent is instrument- and timeframe-specific and has to be tuned by hand. The bands are read as a stretch gauge: a tag of the outer band marks price extended from its mean, which resolves either by rotating back to the center line or by trending along the band. Neither outcome is certain, which is why envelope signals are usually paired with a regime read.

Envelopes are among the older band tools in charting. Constant-width channels around a smoothed centerline were central to J.M. Hurst's cycle work in his 1970 book The Profit Magic of Stock Transaction Timing, and percent envelopes have shipped as a standard study on charting platforms for decades. Their fixed width is also the gap later tools were built to fill: John Bollinger has described his standard-deviation bands as an evolution of the percentage bands he had been trading, replacing the hand-tuned offset with a self-adjusting one, which leaves envelopes as the simple, transparent baseline of the band family.

Using one well means matching the offset to the instrument's normal excursion and keeping the regime question in view. The center line's slope carries the trend information, the read formalized by an [MA slope filter](https://www.luxalgo.com/library/concept/ma-slope-filter/), while the bands convert distance-from-mean into a visible boundary. Because nothing in the construction adapts, the trader is the adaptation: a percent tuned in calm tape gets tagged constantly in a volatile stretch. Some practitioners prefer exactly that stability, arguing that a reference which never changes shape is easier to build consistent rules and [trend regime labels](https://www.luxalgo.com/library/concept/trend-regime-label/) around than bands that breathe.

## How to set up an MA envelope

The construction takes three decisions: the average, the length, and the offset.

1. Choose the center line; 20-period simple or exponential averages are common defaults, and any average type works.
2. Pick a percent offset p and plot the bands at MA × (1 + p) and MA × (1 − p).
3. Size p to the instrument: the bands should contain the large majority of recent bars, so a tag is an event rather than routine noise.
4. Classify what you see: a flat center line with price rotating band to band reads as range; a sloped center line with closes pressing one band reads as trend.
5. Re-tune deliberately when the volatility regime changes; the envelope will not adapt on its own.

## How it's calculated

A moving average centerline with upper and lower bands offset by a fixed percentage of the centerline.

```
Basis_t = Σ_(i=0..n-1) C_(t-i) / n
Upper_t = Basis_t × (1 + p / 100)
Lower_t = Basis_t × (1 - p / 100)

  t: current bar index
  i: bar offset within the average, 0..n-1
  C_(t-i): close i bars before the current bar
  n: moving average length in bars (commonly 20)
  Basis_t: the centerline moving average at bar t
  p: envelope offset in percent (varies by platform and market, often 1 to 10)
  Upper_t: upper envelope band at bar t
  Lower_t: lower envelope band at bar t
```

Line 1 shows an SMA basis; EMA or other moving average types are common substitutes.

Band width is a constant percent of the basis, so it does not expand with volatility the way Bollinger Bands do.

Some platforms offer an absolute point offset instead of a percentage.

## How traders use it

- For mean reversion in ranges: fading outer-band tags back toward the center line, treating the tag as an overbought or oversold stretch rather than an automatic reversal.
- As a trend qualifier: repeated closes riding one band signal persistent one-way pressure, the same walking-the-band behavior seen in volatility bands.
- As a breakout filter: requiring price to close beyond the band, a full percent offset from the average, before accepting a [breakout](https://www.luxalgo.com/library/concept/breakout/) as more than noise, the same logic as classic percentage filters.
- As dynamic S/R: the center line doubles as a [moving-average support/resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) reference while the bands frame the expected excursion around it.
- As a directional gate: taking longs only while price holds above the center line, or the lower band for a looser filter, the way a [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) gates entries.
- As a scaffold for grid tactics: spacing scale-ins and take-profits between the center line and the bands, the pattern several envelope-based library scripts automate.

## MA Envelope vs other band tools

- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Both wrap price in offset bands, but Supertrend scales its offset by ATR and turns the band into a one-sided trailing stop that flips with trend. The envelope keeps both bands at fixed relative width and leaves interpretation to the trader.
- **Dynamic S/R Via MA** (https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/): Uses the bare moving average as the rail pullbacks are expected to respect. The envelope adds tolerance around that rail, acknowledging that tests overshoot and undershoot rather than touch the line exactly.
- **MA Ribbon** (https://www.luxalgo.com/library/concept/ma-ribbon/): Many averages of different lengths fanned in parallel rather than one average offset by percent. The ribbon reads trend maturity from its ordering and spread; the envelope reads stretch from tags of a fixed boundary.

## FAQ

### What percentage should I use for a moving average envelope?

There is no standard number. An offset that contains ordinary swings on a quiet large-cap daily chart will be far too tight for crypto or fast intraday markets. A common approach is to size the percent so the bands contain the large majority of recent bars, then refine and test; treat any published default as a starting point only.

### Are moving average envelopes the same as Bollinger Bands?

No. Both draw bands around a moving average, but Bollinger Bands scale their width by standard deviation, expanding and contracting with volatility. Envelope bands are a fixed percent offset that only changes when the trader changes it. Bollinger Bands ask how stretched price is relative to recent volatility; envelopes ask how far price sits from its mean in plain percent terms.

### Does a tag of the envelope band mean price will reverse?

No. In a range, outer-band tags often precede rotation back toward the center line, but in a trend price can ride the band for extended stretches while the envelope simply follows. Most envelope users classify the regime first, fade tags only in range conditions, and treat persistent band-riding as trend confirmation instead of a fade setup.

### What is the difference between moving average envelopes and Keltner Channels?

Keltner Channels offset an exponential average by a multiple of average true range, so their width expands and contracts with measured volatility; envelope width is a fixed percent that changes only by hand. The trade-off is adaptiveness versus stability: one self-adjusts across regimes, the other never changes shape underneath you.

### What moving average length works best in an envelope?

Length and offset interact: price strays farther from a slower line, so longer averages generally need wider offsets. A 20-period average is a common starting point, but matching the length to the swing horizon you trade matters more than the exact number.

## Implementations in the Library

- Adjustable MA & Alternating Extremities (LuxAlgo): https://www.luxalgo.com/library/indicator/adjustable-ma-alternating-extremities/
- MA Envelope (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/ma-envelope/

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/
- T3: https://www.luxalgo.com/library/concept/t3/

---

Source: https://www.luxalgo.com/library/concept/ma-envelope/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/