# Momentum

A Momentum & Oscillators concept (Rate-of-change cluster) in the LuxAlgo Library, with 6 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Momentum?

Momentum in technical analysis names two closely related things. As a property, it is the speed at which price is changing: how far the market travels per unit of time. As an indicator, it is one of the oldest and simplest oscillators: momentum equals the current close minus the close n bars ago, with 10 as the textbook lookback. The line oscillates around zero, positive whenever price is above where it stood n bars back, and it is unbounded and quoted in price units.

The physics analogy is standard: if price is position, momentum is velocity. That framing carries the classic argument for watching it: velocity often peaks before position does, so momentum frequently rolls over while price is still grinding toward its final extreme. This is an observed tendency and the basis of [divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) analysis, not a law. The percentage version of the same measurement is [ROC](https://www.luxalgo.com/library/concept/roc/), which divides the change by the old price and so compares cleanly across instruments.

Momentum matters because it is the root of the oscillator family: [RSI](https://www.luxalgo.com/library/concept/rsi/) is built from smoothed one-bar price changes, [MACD](https://www.luxalgo.com/library/concept/macd/) from the spread of two smoothed price averages, and stochastics restate the same underlying motion as position within the recent range. The word also names a broader research finding, the tendency of recent relative winners to keep outperforming over medium horizons, documented in academic finance as a historical regularity rather than a guarantee. Chart momentum and factor momentum share a premise but are measured very differently.

## How to calculate Momentum

One subtraction defines the indicator; the only choices are the lookback and how the result is scaled.

1. Choose the lookback n. Ten periods is the traditional default; shorter windows read faster and noisier, longer windows slower and smoother.
2. Subtract: momentum equals the close minus the close n bars ago, a raw difference in price units. Some platforms instead plot the ratio of close to old close times 100, which centers at 100 rather than 0, so check which definition yours uses.
3. Read sign and slope. Above zero means price is higher than n bars ago; a rising line means the advance is accelerating, while a falling line under a still-rising price means it is decelerating.
4. Watch turns at extremes: momentum peaking and rolling over ahead of price is the raw form of divergence, and zero crosses mark where the n-bar change flips sign.

## How it's calculated

Momentum is the raw change in price over the last n bars, in price units.

```
Momentum_t = C_t - C_{t-n}

  C_t: close of bar t (or another chosen source)
  t: bar index
  n: lookback length (commonly 10)
  Momentum_t: momentum value of bar t
```

Rate of Change is the percentage form: ROC_t = 100 × (C_t - C_{t-n}) / C_{t-n}.

Some platforms plot the ratio form 100 × C_t / C_{t-n}, which oscillates around 100 instead of 0.

## How traders use it

- As a minimal trend filter: above zero permits longs, below zero permits shorts. Crude but transparent, and it makes explicit what many trend rules reduce to, namely whether price is higher than it was n bars ago.
- As an acceleration gauge: slope changes flag thrust building or fading before price confirms, and taking the change of the change ([ROC-of-ROC](https://www.luxalgo.com/library/concept/roc-of-roc/)) reads that curvature directly.
- For divergence at extremes: a new price high against a lower momentum peak is the original failing-thrust read, generally traded only with confirmation from price structure.
- As breakout confirmation: a [breakout](https://www.luxalgo.com/library/concept/breakout/) accompanied by expanding momentum is more convincing than one where the reading barely moves, the logic formalized in [momentum thrust](https://www.luxalgo.com/library/concept/momentum-thrust/) rules.

## Momentum vs related measures

- **ROC** (https://www.luxalgo.com/library/concept/roc/): The same measurement expressed as a percentage of the old price. Zero crosses occur on the same bars and the two lines trace nearly identical shapes; only the scale differs. ROC is the version to use for cross-instrument comparison or across long histories at different price levels.
- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI transforms average gains and losses into a bounded 0-100 scale, so it reads stretch and supports fixed overbought/oversold lines. Raw momentum is unbounded: no level means the same thing across instruments or eras, so its extremes can only be judged relative to their own recent history.
- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD measures the spread between two EMAs, making it a smoothed, trend-referenced momentum with built-in signal logic. Raw momentum is a two-point difference: more immediate, much noisier, and with no smoothing baked in.
- **Chande Momentum Oscillator** (https://www.luxalgo.com/library/concept/chande-momentum-oscillator/): CMO nets the sum of up-moves against the sum of down-moves over the window and scales the result to a fixed range from -100 to +100. It is momentum's bounded cousin, asking the same question in normalized units.

## FAQ

### What is the difference between the momentum indicator and the momentum factor?

The indicator is a single-chart calculation: today's close minus the close n bars ago. The factor is a cross-sectional finding from academic finance: portfolios of recent relative winners have historically tended to outperform recent losers over medium horizons. One measures a chart's velocity; the other ranks many assets against each other, closer in spirit to [comparative relative strength](https://www.luxalgo.com/library/concept/relative-strength-comparative/) analysis.

### Momentum or ROC: which should I use?

On a single chart they carry essentially the same information, since ROC is momentum divided by the old close, times 100. Prefer ROC when comparing across instruments or across history at different price levels: a 5-point change means very different things at 50 and at 5,000. Raw momentum only adds value when you specifically want the answer in points.

### Does momentum really lead price?

Sometimes, and that is the honest answer. Velocity peaking before position is common at rounded tops and bottoms, which is why divergence analysis exists at all. But momentum also whipsaws through zero in ranges and re-accelerates after every pullback in a strong trend. It leads often enough to be worth watching, not reliably enough to trade unconfirmed.

### What lookback should I use for the momentum indicator?

Ten is the textbook default, but the choice simply sets the question being asked: 10-period momentum on a daily chart asks whether price is higher than two trading weeks ago. Match the window to your holding period, expect shorter settings to cross zero far more often, and treat any claim of an optimal lookback across markets and regimes with suspicion.

## Implementations in the Library

- Momentum Cycle Sentry (LuxAlgo): https://www.luxalgo.com/library/indicator/momentum-cycle-sentry/
- Momentum Terrain 3D (LuxAlgo): https://www.luxalgo.com/library/indicator/momentum-terrain-3d/
- Adaptive Momentum Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/adaptive-momentum-oscillator/
- LTF Momentum Projection (LuxAlgo): https://www.luxalgo.com/library/indicator/ltf-momentum-projection/
- Triangular Momentum Oscillator & Real Time Divergences (LuxAlgo): https://www.luxalgo.com/library/indicator/triangular-momentum-oscillator-real-time-divergences/
- Candle Breakout Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/candle-breakout-oscillator/

## Related concepts

- Disparity Index: https://www.luxalgo.com/library/concept/disparity-index/
- ROC: https://www.luxalgo.com/library/concept/roc/
- ROC-of-ROC: https://www.luxalgo.com/library/concept/roc-of-roc/
- Chande Momentum Oscillator: https://www.luxalgo.com/library/concept/chande-momentum-oscillator/
- Know Sure Thing: https://www.luxalgo.com/library/concept/know-sure-thing/
- Coppock Curve: https://www.luxalgo.com/library/concept/coppock-curve/
- Detrended Price Oscillator: https://www.luxalgo.com/library/concept/detrended-price-oscillator/
- TRIX: https://www.luxalgo.com/library/concept/trix/
- Psychological Line: https://www.luxalgo.com/library/concept/psychological-line/
- Special K: https://www.luxalgo.com/library/concept/special-k/

---

Source: https://www.luxalgo.com/library/concept/momentum/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/