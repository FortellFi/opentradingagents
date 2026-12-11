# Elder Ray

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Elder Ray?

Elder Ray is Alexander Elder's pair of gauges for separating buying and selling pressure around consensus value, introduced in Trading for a Living (1993). With a 13-period EMA standing in for the market's average value, Bull Power is the bar's high minus the EMA and Bear Power is the bar's low minus the EMA. Bull Power measures how far buyers could push price above value during the bar; Bear Power, normally negative, measures how far sellers could drag it below.

The name is Elder's X-ray metaphor: the histograms are meant to reveal the force structure beneath price bars the way a radiograph shows bone beneath tissue. Elder, a psychiatrist by training, framed markets behaviorally, and Elder Ray operationalizes one such claim: the EMA tracks the crowd's consensus of value, while each bar's high and low mark how far buyers and sellers could push away from it before the other side pushed back.

The tool is designed to be asymmetric and trend-gated: the EMA's slope defines the trend, and the two histograms time entries within it. In uptrends the focus is Bear Power, watching for pullbacks that lose their downward force; in downtrends it is Bull Power, watching for rallies that fail at value.

What distinguishes Elder Ray among momentum tools is that it refuses to net the two sides. An [RSI](https://www.luxalgo.com/library/concept/rsi/) or [ROC](https://www.luxalgo.com/library/concept/roc/) collapses buying and selling into one line; Bull and Bear Power keep them separate, so a single bar can show strong buyers and strong sellers at once (a wide bar spanning the EMA) or neither (a narrow bar hugging it). Divergences between the power series and price are the tool's highest-weight readings, and Elder's published entry rules lean on them explicitly.

## How to identify Elder Ray readings on a chart

Elder Ray plots Bull Power and Bear Power as histograms beneath price, typically in two panes, and its readings only make sense relative to the EMA's direction.

1. Add the Elder Ray indicator: a 13-period EMA on price, Bull Power (high minus EMA) in one pane, Bear Power (low minus EMA) in another.
2. Establish trend first from the EMA's slope: rising means only long setups are considered, falling means only shorts.
3. In an uptrend, watch Bear Power: it is normally negative, and the setup forms when it stops making deeper lows and ticks back toward zero during a pullback.
4. In a downtrend, watch Bull Power: positive spikes that shrink and roll over mark rallies failing at value.
5. Scan for divergences: price at a new extreme while the relevant power series prints a shallower extreme is the strongest configuration Elder describes.

## How it's calculated

Two histograms measuring how far buyers can push the high and sellers can push the low relative to an EMA of closes.

```
EMA_t = EMA_n(C)
BullPower_t = H_t - EMA_t
BearPower_t = L_t - EMA_t

  C: closing price series
  EMA_n(C): n-period exponential moving average of closing prices
  EMA_t: value of that EMA at bar t
  H_t: high of bar t
  L_t: low of bar t
  BullPower_t: Bull Power at bar t
  BearPower_t: Bear Power at bar t
  n: EMA length (default 13)
  t: bar index
```

Alexander Elder's default is a 13-period EMA, with the EMA's slope used as the trend filter.

Bull Power above zero means the bar's high sits above the EMA; Bear Power below zero means the low sits below it.

## How traders use it

- Buying pullbacks in uptrends: with the EMA rising, a negative Bear Power that stops deepening and ticks up flags sellers weakening; a bullish [divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) in Bear Power against a lower price low is the stronger version of the signal.
- Shorting rallies in downtrends: with the EMA falling, a positive Bull Power that rolls over marks buyers failing to sustain price above value, with bearish divergence again the higher-conviction variant.
- Strength checks at new extremes: fresh price highs on weaker Bull Power peaks, or fresh lows on shallower Bear Power troughs, warn the move is being made with less force than the prior push.
- Continuation checks in the spirit of [hidden divergence](https://www.luxalgo.com/library/concept/hidden-divergence/): price holding a higher low while Bear Power prints a deeper low shows sellers spending more force for less price damage, a configuration trend traders read as a buyable dip rather than a forming top.
- Cross-confirmation with a netted gauge: pairing the power histograms with [MACD](https://www.luxalgo.com/library/concept/macd/) or a [stochastic momentum index](https://www.luxalgo.com/library/concept/stochastic-momentum-index/) reading guards against acting on a marginal one-bar tick.

## Elder Ray vs other momentum gauges

- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD measures the spread between two EMAs of the close, a netted momentum-of-consensus reading. Elder Ray measures each bar's high and low against one EMA, preserving the buyer side and the seller side as separate series.
- **Disparity Index** (https://www.luxalgo.com/library/concept/disparity-index/): The disparity index is the close's percentage distance from a moving average, one number per bar. Elder Ray applies the same distance-from-average idea to the bar's extremes instead, splitting it into Bull and Bear components.
- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI normalizes average gains against average losses into a bounded 0-100 scale, so extremes are comparable across markets. Bull and Bear Power are unbounded price distances, judged against their own recent history rather than fixed thresholds.

## FAQ

### Why does Elder Ray use a 13-period EMA?

Elder's default is 13 periods, treated as a reasonable proxy for the market's consensus of value rather than a magic number. The construction works with other lengths: the EMA stands in for average value and the two power series measure how far each bar's extremes stretch beyond it. Longer EMAs track slower trends and produce smoother, less frequent power signals.

### Can Bull Power and Bear Power be traded without the trend filter?

They can be plotted alone, but Elder's method depends on the gate: long entries only while the EMA rises, shorts only while it falls. Without it, fading every Bear Power upturn or Bull Power rollover generates constant counter-trend entries in strong markets. The histograms describe pressure at the margins; the EMA slope decides which side of that pressure to trade.

### Who invented Elder Ray and where was it introduced?

Alexander Elder introduced it in Trading for a Living (1993), naming it after the X-ray for its aim of exposing the strength of bulls and bears beneath the surface of price. It remains widely bundled in charting packages, sometimes as separate Bull Power and Bear Power indicators rather than a single study.

### What is a Bull Power or Bear Power divergence?

A bearish divergence is price making a higher high while Bull Power makes a lower high, showing buyers reaching less far above value on the second push; the bullish mirror is a lower price low on a shallower Bear Power low. Taken in the direction of the EMA's slope, Elder treats these as the tool's strongest signals.

### Is Elder Ray a leading or lagging indicator?

Both components lag by construction, since the EMA smooths past prices, but the power series respond immediately to each bar's high and low, so extremes and divergences appear without extra delay. Like all momentum tools it describes force already expended; it does not forecast the next bar.

### Does Elder Ray work on intraday charts and crypto?

The formula is timeframe- and market-agnostic: anything with highs, lows, and enough liquidity for the EMA to represent consensus produces usable readings. Elder's own examples are mostly daily and weekly charts, and very fast charts or thin markets add noise that the trend gate only partly filters.

## Implementations in the Library

- Elder Ray (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/elder-ray/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/

---

Source: https://www.luxalgo.com/library/concept/elder-ray/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/