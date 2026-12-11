# Donchian Width

A Volatility concept (Band & channel systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Donchian Width?

Donchian width is the vertical distance between the upper and lower lines of [Donchian channels](https://www.luxalgo.com/library/concept/donchian-channels/): the highest high of the last N bars minus the lowest low over the same window. Because it is built from range extremes rather than dispersion around a mean, it behaves differently from deviation-based measures: it can only expand when price prints a new extreme, and it only contracts when an old extreme ages out of the lookback. The result is a step-like series that summarizes how much ground price has actually covered.

The parent channels carry the lineage: Richard Donchian's mid-century trend-following rules made the N-bar high-low envelope famous, and the Turtle systems' 20- and 55-day breakouts cemented the lookbacks that still serve as defaults. The width is the channel's derived statistic, the same information the breakout rules use, repackaged as a volatility series instead of a trigger.

Raw width is in price units, so it is usually normalized, divided by the channel midline or the close, before readings are compared across instruments or across time. Narrow width reads as compression, widening as [range expansion](https://www.luxalgo.com/library/concept/range-expansion-contraction/); neither says anything about direction on its own.

The step-behavior is the personality to internalize. Width jumps the bar a new extreme prints, then plateaus; it decays only on the schedule of old extremes leaving the window, so a single climactic bar props the reading for exactly N bars. That makes Donchian width blunt but honest: it measures traveled span, not statistical dispersion, ignores everything inside the extremes, and pairs naturally with a [percentile view](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) so 'narrow' and 'wide' are judged against the instrument's own history.

## How to read Donchian width

The series is read against its own history, with its step mechanics kept in mind.

1. Plot the width (or its normalized form) for your channel lookback; 20 bars is the classic short window, 55 the classic long one.
2. Interpret the steps: jumps mark fresh extremes printing, plateaus mark containment, and declines mean old extremes aged out without replacement.
3. Judge compression by rank: width in the low percentiles of its own recent history is the screenable 'narrow' that precedes many expansions.
4. Confirm expansion with the channel event: width turning up as price clears a channel extreme distinguishes funded breaks from marginal pokes.
5. Cross-check a dispersion measure: [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) reacting while Donchian width sleeps means volatility inside unchanged extremes, and the reverse flags gap-driven span.
6. Take direction from structure: span says how far the market traveled, never which way it goes next.

## How it's calculated

Measures volatility as the vertical distance between the Donchian channel's highest high and lowest low bounds.

```
Upper_t = max(H_{t-n+1}, ..., H_t)
Lower_t = min(L_{t-n+1}, ..., L_t)
Middle_t = (Upper_t + Lower_t) / 2
Width_t = Upper_t - Lower_t
WidthPct_t = 100 × (Upper_t - Lower_t) / Middle_t

  H_t, L_t: high and low of bar t
  t: current bar index
  n: channel lookback in bars (commonly 20)
  Upper_t: highest high of the last n bars
  Lower_t: lowest low of the last n bars
  Middle_t: channel midline
  Width_t: absolute channel width in price units
  WidthPct_t: channel width as a percent of the midline
```

Some implementations compute the bounds over bars t-n through t-1, excluding the current bar, to match the original breakout rules.

The percent form makes widths comparable across symbols and price regimes.

Narrowing width marks range compression; expanding width accompanies breakouts.

## How traders use it

- As a compression screen: width that is narrow relative to its own recent history flags consolidations where a [breakout](https://www.luxalgo.com/library/concept/breakout/) attempt becomes more likely, though never scheduled.
- As expansion confirmation: width turning up as price clears a channel extreme distinguishes genuine range expansion from a marginal poke above old highs.
- As a volatility input: normalized width can drive adaptive lookbacks, stop distances, or position sizing much like ATR, with the caveat that it updates only when extremes change.
- As trend-maturity context: in Donchian-style systems, unusually wide width after a long run marks a late, stretched trend where fresh breakout entries carry worse initial risk, since the stop (the opposite channel line) sits a full span away.
- In squeeze stacks: Donchian compression alongside a [Bollinger squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/) or [TTM squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) state means extremes and dispersion agree the market is coiled, a stronger arming condition than either alone.

## Donchian width vs other volatility measures

- **BandWidth** (https://www.luxalgo.com/library/concept/bandwidth/): BandWidth tracks standard deviation around a mean, so it moves every bar and reacts quadratically to shocks. Donchian width moves only on new extremes or expiring ones, a pure span measure: steadier, blunter, and immune to everything that happens inside the range.
- **ATR** (https://www.luxalgo.com/library/concept/atr/): ATR averages per-bar travel including gaps, a flow measure of volatility; Donchian width is the stock, total span covered over the window. A market of violent bars inside fixed extremes prints high ATR and flat width, the disagreement that tells you which kind of volatility is present.
- **Donchian Channels** (https://www.luxalgo.com/library/concept/donchian-channels/): The channels are the level tool: breakout triggers at the extremes, midline for exits. The width is their derived statistic, converting the same two lines into a volatility series for screening, sizing, and regime work.

## FAQ

### Is Donchian width the same as Bollinger BandWidth?

No. BandWidth measures the spread of Bollinger Bands, which is driven by standard deviation around a moving average, so it moves a little every bar. Donchian width is the span between the highest high and lowest low of a lookback window, so it changes only when a new extreme prints or an old one drops out. Both quantify compression and expansion, from different raw material.

### What does narrow Donchian width mean?

It means price has covered little ground over the lookback: consolidation. Narrow readings often precede expansion, which is why they appear in breakout screens, but compression can persist far longer than expected and says nothing about exit direction. Treat narrow width as context that sharpens other setups, not as a standalone signal.

### Which lookback should Donchian width use?

The channel conventions carry over: 20 bars for the tactical read, 55 for the campaign view, with the two together giving a fast and slow span. Short windows register compression quickly and re-expand on any local extreme; long windows only move on structurally significant prints. As ever, the lookback defines the question, and consistency beats optimization.

### Why does the width series look like a staircase?

Because its inputs are extremes, not averages. A new N-bar high lifts the width instantly; nothing else can move it until either a new extreme prints or the current highest or lowest bar becomes N+1 bars old and drops out of the window. Between those events the value is constant by construction. The steps are the design, a span metric refusing to react to interior noise.

### How should Donchian width be normalized?

Divide by the channel midline or the close to get width as a fraction of price, which makes readings comparable across instruments and across years of drift. For regime work, a percentile rank of the normalized width against its own lookback history goes one step further, turning the series into a 0-100 compression dial with 'narrow' defined by the instrument's own record.

### When do Donchian width and ATR disagree?

Whenever volatility changes character inside stable extremes. Violent two-way bars within a fixed range lift ATR while width sleeps; a quiet drift to a marginal new high lifts width while ATR sags; and a gap beyond the old extreme moves both at once. The disagreements are the information: span versus travel is precisely the trend-versus-churn distinction most volatility questions are really asking.

## Implementations in the Library

- Donchian Width (LuxAlgo): https://www.luxalgo.com/library/indicator/donchian-width/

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

Source: https://www.luxalgo.com/library/concept/donchian-width/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/