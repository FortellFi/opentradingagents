# Vertical Horizontal Filter

A Trend concept (Trend strength & direction) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Vertical Horizontal Filter?

The Vertical Horizontal Filter (VHF) is a trend-versus-range gauge built on a simple geometric idea: in a trend, price movement is mostly vertical (net progress), while in a range it is mostly horizontal (back-and-forth travel with little progress). The VHF captures this as a ratio, dividing the distance between the highest and lowest close over a window by the total distance price actually traveled bar to bar. A market that walks in a straight line scores near 1; a market that churns scores near 0.

The indicator is attributed to Adam White, who presented it in the early 1990s as a way to decide which category of tool to trust: trend-following indicators when the VHF is high and rising, and oscillators when it is low or falling. That routing role, rather than signal generation, remains its main job.

The same efficiency intuition appears elsewhere in technical analysis, most directly in the [Kaufman efficiency ratio](https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/), which uses net close-to-close change instead of the extreme-to-extreme range. Traders keep the VHF around because it is transparent, cheap to compute, and answers the single most consequential question in system design: is this market currently trending at all?

## How it's calculated

Net range over the window is divided by the summed absolute bar-to-bar changes over the same window.

```
HCP = highest close over the last n bars
LCP = lowest close over the last n bars
VHF = abs(HCP - LCP) / sum_(i=0..n-1) abs(C_(t-i) - C_(t-i-1))

  n: lookback period (default 28)
  t: current bar index
  C_(t-i): close i bars before the current bar
  HCP: highest close in the window
  LCP: lowest close in the window
  VHF: ratio between 0 and 1, higher meaning more directional movement
```

Some implementations use highest high and lowest low instead of closes in the numerator; the reading is slightly noisier but the interpretation is unchanged.

The VHF has no fixed trend threshold; it is usually read relative to its own recent history.

## How traders use it

- As an indicator selector: a high or rising VHF argues for acting on moving average and breakout signals, while a low or falling VHF argues for fading extremes with oscillators. This routing decision is its designed purpose.
- As a filter inside a single system: trend entries are only taken when the VHF exceeds a level such as its own moving average or a percentile of recent readings, which tends to cut whipsaw trades at the cost of later entries.
- As a slope signal: because absolute levels vary by market, many practitioners watch the direction of the VHF rather than its value, treating a rising line as trend development regardless of where it starts.
- Its limitations are direction-blindness and lag: the VHF cannot distinguish an uptrend from a downtrend, and by the time a 28-bar ratio confirms trending conditions, a meaningful part of the move has often passed. Pairing it with a directional tool such as the [ADX/DMI system](https://www.luxalgo.com/library/concept/adx-dmi-system/) or a moving average is standard practice.

## VHF vs neighboring efficiency and strength measures

- **Kaufman efficiency ratio** (https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/): The efficiency ratio uses the absolute net close-to-close change in its numerator, so a round trip that ends where it started scores near zero. The VHF uses the highest-minus-lowest close, so the same round trip can still score moderately high because the range was wide.
- **Choppiness Index** (https://www.luxalgo.com/library/concept/choppiness-index/): The Choppiness Index measures the same congestion idea but inverts and log-scales it, so high readings mean chop rather than trend. The VHF is the plain ratio: high means directional.
- **Random Walk Index** (https://www.luxalgo.com/library/concept/random-walk-index/): The RWI benchmarks displacement against a volatility-scaled random walk and produces separate up and down readings. The VHF makes no statistical claim and no directional distinction; it is the simpler, faster-to-read gauge.

## FAQ

### What is a good VHF setting?

The common default is 28 bars. Shorter windows flip regimes faster but generate more false transitions; longer windows are steadier but slower to admit a new trend.

### What VHF value counts as trending?

There is no universal threshold because typical readings differ across markets and timeframes. Most users compare the current VHF with its own recent range or watch whether it is rising or falling.

### Does the VHF tell me trend direction?

No. It only scores how directional movement has been. Direction has to come from another tool, such as price versus a moving average.

### Is the VHF the same as the Kaufman efficiency ratio?

They are close relatives but not identical: the efficiency ratio's numerator is net change from the start to the end of the window, while the VHF's is the spread between the highest and lowest close within it. The VHF therefore reads higher in wide swinging ranges.

## Implementations in the Library

- Vertical Horizontal Filter (LuxAlgo): https://www.luxalgo.com/library/indicator/vertical-horizontal-filter/

## Related concepts

- Trend Regime Label: https://www.luxalgo.com/library/concept/trend-regime-label/
- ADX / DMI System: https://www.luxalgo.com/library/concept/adx-dmi-system/
- Aroon: https://www.luxalgo.com/library/concept/aroon/
- Vortex: https://www.luxalgo.com/library/concept/vortex/
- Trend Intensity Index: https://www.luxalgo.com/library/concept/trend-intensity-index/
- R-squared Trend Fit: https://www.luxalgo.com/library/concept/r-squared-trend-fit/
- Kaufman Efficiency Ratio: https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/
- Correlation Trend Indicator: https://www.luxalgo.com/library/concept/correlation-trend-indicator/
- Random Walk Index: https://www.luxalgo.com/library/concept/random-walk-index/
- Trend-quality Composites: https://www.luxalgo.com/library/concept/trend-quality-composites/

---

Source: https://www.luxalgo.com/library/concept/vertical-horizontal-filter/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/