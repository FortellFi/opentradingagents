# Projection Bands

Also known as: projection oscillator, Mel Widner.
A Volatility concept (Band & channel systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are projection bands?

Projection bands are a channel introduced by Mel Widner in the mid-1990s that projects recent highs and lows forward along their own regression slopes. For each bar, the upper band is the highest value obtained by sliding every high of the lookback window forward along the slope of the highs, and the lower band is the lowest value obtained by sliding every low forward along the slope of the lows. The result is a channel that tilts with the trend and, by construction, always contains the price bars of the window.

Widner's motivation was a channel that adapts direction as well as width. Fixed envelopes and standard-deviation bands center on a lagging average, so in a strong trend price crowds one side. Because projection bands extrapolate the highs and lows along their fitted slopes, the channel leans into the move, and touches of either band remain meaningful in trends where a symmetric band would be pinned.

Two companions travel with the bands. The projection oscillator, the better known of the two, expresses the close's position inside the bands on a 0 to 100 scale, behaving like a slope-corrected [stochastic oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/). Projection bandwidth measures the spread between the bands as a volatility gauge. Traders care about the trio because they translate trend-adjusted extremes into bounded, comparable readings.

## How it's calculated

Standard form over a lookback of n bars:

```
m_high = slope of the linear regression of highs over the last n bars
m_low = slope of the linear regression of lows over the last n bars
Upper_t = max over i in 0..n-1 of (high_(t-i) + i * m_high)
Lower_t = min over i in 0..n-1 of (low_(t-i) + i * m_low)
ProjectionOscillator = 100 * (close - Lower_t) / (Upper_t - Lower_t)

  n: lookback period (14 and 20 are common defaults)
  i: bar offset, 0 for the current bar
  m_high, m_low: regression slopes per bar for highs and lows respectively
```

Because every high and low of the window is projected to the current bar, price within the window cannot lie outside the bands; the close can only reach a band, not exceed it on that bar.

The projection oscillator is often smoothed with a short moving average used as a signal line.

## How traders use it

- Trend-following pullbacks: in an up-sloping channel, approaches to the lower band are treated as pullback entries in the trend's direction, with the band's slope doing the trend filtering.
- Bounded overbought/oversold: projection oscillator readings above roughly 80 or below 20 flag extremes relative to the tilted channel, which stays usable in trends where a raw stochastic sits pegged.
- Divergence reads: a new price high with a lower projection oscillator high suggests the advance is losing position within its own channel.
- Volatility context: narrowing projection bandwidth marks compression phases that often precede directional expansion, similar in spirit to a [Bollinger squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/).
- With honest limits: regression slopes over short windows are noisy, so the bands can swing their tilt abruptly after sharp bars, and the always-containing construction means band touches are frequent and need context.

## Projection bands vs neighboring channels

- **Donchian Channels** (https://www.luxalgo.com/library/concept/donchian-channels/): Donchian Channels use the raw n-bar extremes with no slope adjustment, so they are flat between new extremes. Projection bands tilt the same extremes along their regression slopes.
- **Linear Regression Channel** (https://www.luxalgo.com/library/concept/linear-regression-channel/): A regression channel offsets one fitted line by a fixed or standard-deviation distance. Projection bands fit separate slopes to highs and lows and take projected extremes, so the two sides can diverge.
- **Bollinger Bands** (https://www.luxalgo.com/library/concept/bollinger-bands/): Bollinger Bands center on a moving average with standard-deviation width, and price can close well outside them. Projection bands are extreme-based and contain the window's price action by construction.

## FAQ

### Who created projection bands?

Mel Widner, who presented the bands, the projection oscillator, and projection bandwidth in the mid-1990s in the technical analysis literature.

### How is the projection oscillator different from a stochastic?

Both locate the close within a recent range on a 0 to 100 scale, but the projection oscillator's range is slope-corrected, which reduces the pegged readings a stochastic gives in trends.

### Can price break out of projection bands?

Not within the lookback window; the construction keeps those bars inside by definition. Signals therefore come from touches, oscillator extremes, and bandwidth changes rather than band breaks.

### What settings are typical?

Lookbacks of 14 to 20 bars are common, with a 3 to 5 period smoothing on the oscillator. Shorter windows tilt faster but whip more.

## Implementations in the Library

- Projection Bands (LuxAlgo): https://www.luxalgo.com/library/indicator/projection-bands/

## Related concepts

- Donchian Channels: https://www.luxalgo.com/library/concept/donchian-channels/
- Envelope: https://www.luxalgo.com/library/concept/envelope/
- Bollinger Bands: https://www.luxalgo.com/library/concept/bollinger-bands/
- %B: https://www.luxalgo.com/library/concept/percent-b/
- BandWidth: https://www.luxalgo.com/library/concept/bandwidth/
- Bollinger Squeeze: https://www.luxalgo.com/library/concept/bollinger-squeeze/
- Band Walk: https://www.luxalgo.com/library/concept/band-walk/
- Bollinger Band Tag Reversion: https://www.luxalgo.com/library/concept/bollinger-band-tag-reversion/
- Double Bollinger Zones: https://www.luxalgo.com/library/concept/double-bollinger-zones/
- Fibonacci Bollinger Bands: https://www.luxalgo.com/library/concept/fibonacci-bollinger-bands/

---

Source: https://www.luxalgo.com/library/concept/projection-bands/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/