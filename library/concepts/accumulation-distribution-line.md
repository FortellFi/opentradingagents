# Accumulation/Distribution Line

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Accumulation/Distribution Line?

The Accumulation/Distribution Line is a cumulative volume-flow indicator created by Marc Chaikin, the Wall Street analyst whose name also attaches to the Chaikin Oscillator and Chaikin Money Flow, both extensions of the same calculation. Developed during his volume work of the 1970s and 1980s, it grades each bar by how it closed rather than treating every bar as entirely bought or entirely sold, the simplification behind earlier cumulative volume tools.

Each bar it computes a money flow multiplier from the close's position within the bar's range: (close minus low) minus (high minus close), divided by (high minus low). The multiplier is +1 when the bar closes at its high, -1 at its low, and 0 at midrange. It scales the bar's volume, and the scaled values accumulate into a running line: closes near the highs on strong volume push it up (accumulation), closes near the lows push it down (distribution).

The line's slope is compared against price. Agreement confirms the trend; disagreement, where price makes an extreme the line refuses to confirm, is the classic [volume divergence](https://www.luxalgo.com/library/concept/volume-divergence/) warning. One known blind spot: the multiplier uses only the bar's own range and never looks at the prior close, so gaps are invisible to it. A stock can gap down hard, close near that day's high, and print positive money flow on a losing day.

Because the line is cumulative, its absolute level means nothing: it depends on where the loaded price history begins, so two platforms can show different values for the same stock and both be right. Only the line's direction, changes in its slope, and the position of its swings relative to price swings carry information, which makes it a confirmation and warning tool rather than a level-based one. It is most trustworthy on liquid instruments whose volume prints are meaningful bar after bar.

## How to read the Accumulation/Distribution Line on a chart

The line plots in its own pane, and every reading is a comparison against the price action above it.

1. Add the indicator below price, ignore its absolute value, and mark its recent direction along with its latest swing highs and lows.
2. Compare those swings with the corresponding price swings: both rising together confirms demand, both falling together confirms supply.
3. Flag disagreements, such as a fresh price extreme the line fails to match; that mismatch is the divergence setup to monitor over the following bars.
4. Scan for gap-heavy sessions before trusting a reading, because the multiplier never sees the jump from the prior close; [OBV](https://www.luxalgo.com/library/concept/obv/) reacts fully to gaps and makes a natural cross-check.
5. On intraday charts, compare the line against [volume delta](https://www.luxalgo.com/library/concept/volume-delta/), which measures aggressive buying and selling directly instead of inferring it from close location.

## How it's calculated

The A/D Line keeps a running total of each bar's volume weighted by where the close finishes inside the bar's high-low range.

```
MFM_t = ((C_t - L_t) - (H_t - C_t)) / (H_t - L_t)
MFV_t = MFM_t × V_t
ADL_t = ADL_{t-1} + MFV_t

  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t
  V_t: volume of bar t
  t: bar index
  MFM_t: money flow multiplier, between -1 and +1 (also called the close location value)
  MFV_t: money flow volume of bar t
  ADL_t: Accumulation/Distribution Line at bar t (ADL_{t-1} is the prior value)
```

When H_t = L_t the multiplier is undefined; implementations typically set that bar's MFV_t to 0 and carry the line forward.

The absolute level depends on where the running total starts, so only the slope and divergences against price are meaningful.

This is Marc Chaikin's definition; Williams' Accumulation/Distribution is a different formula based on the prior close.

## How traders use it

- For trend confirmation: a rising line alongside rising price says volume is concentrated near the highs of each bar, while a flattening line under a rising price warns that participation is thinning.
- For divergences: price setting a new low while the line holds a higher low is read as selling pressure drying up, with the mirror image at highs; these are warnings to investigate, not standalone signals.
- For vetting breakouts: a line already rising while price presses a resistance level suggests absorption preceded the attempt; pairing that read with [volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) and [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) helps separate funded moves from empty ones.
- As a base for derived studies: smoothed differences of the line turn it into an oscillator form (the Chaikin Oscillator is the gap between its 3- and 10-period EMAs), and the same close-location weighting appears inside several other volume tools.
- For pairing pressure with location: the line says whether pressure is building or fading, while [volume profile](https://www.luxalgo.com/library/concept/volume-profile/) and its [point of control](https://www.luxalgo.com/library/concept/point-of-control/) show which prices hosted the business.

## Accumulation/Distribution Line vs related volume tools

- **OBV** (https://www.luxalgo.com/library/concept/obv/): Adds or subtracts each bar's entire volume based on the close-to-close direction. It reacts fully to the gaps the A/D line cannot see, but treats a marginal up-close exactly like a powerful one, which the A/D line grades.
- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): A bounded 0-100 oscillator built from typical price and volume, read for overbought and oversold extremes. The A/D line is unbounded and cumulative, read for slope and divergence rather than levels.
- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Splits executed volume into buy-side and sell-side aggression using intrabar data. The A/D line approximates the same intent from a single close-location calculation per bar, cheaper to compute but much blunter.

## FAQ

### What is the difference between the Accumulation/Distribution Line and OBV?

[OBV](https://www.luxalgo.com/library/concept/obv/) adds or subtracts each bar's entire volume based on whether the close rose or fell versus the prior close. The A/D line instead weights volume by where the close sits inside the bar's own range. The consequences: OBV reacts fully to gaps while the A/D line ignores them, and OBV treats a marginal up-close like a strong one while the A/D line grades it.

### Can the Accumulation/Distribution Line rise on a down day?

Yes. The multiplier only asks where the close finished within the day's high-low range. A stock that gaps down but claws back to close near its session high gets a positive multiplier and adds money flow even though the close is below yesterday's. This gap blindness is the line's best-known weakness, which is why many analysts cross-check it against OBV.

### Who invented the Accumulation/Distribution Line?

Marc Chaikin, an American analyst who built a series of volume studies from the 1970s onward. The line is the cumulative foundation; the Chaikin Oscillator and Chaikin Money Flow are later tools built from the same arithmetic.

### What does the actual value of the A/D line mean?

Nothing by itself. The line accumulates from the first bar of loaded history, so its level is an artifact of the chart. Slope, changes of slope, and swing comparisons against price carry the usable information, and level-based rules do not apply.

### How is the A/D line different from Chaikin Money Flow?

They share the same multiplier but package it differently. Chaikin Money Flow sums money flow volume over a fixed window, commonly 20 or 21 bars, and divides by that window's total volume, producing a bounded oscillator around zero. The A/D line never normalizes and never resets, which suits it to trend and divergence work.

### Does the A/D line work on intraday and crypto charts?

Mechanically yes, since it needs only range, close, and volume. Reliability tracks volume quality: it behaves best in liquid sessions, while thin markets, distorted prints, and bars whose high equals their low (which platforms typically skip or zero out) all weaken the reading.

## Implementations in the Library

- Accumulation/Distribution (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/accumulation-distribution/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/
- Price Volume Trend: https://www.luxalgo.com/library/concept/price-volume-trend/

---

Source: https://www.luxalgo.com/library/concept/accumulation-distribution-line/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/