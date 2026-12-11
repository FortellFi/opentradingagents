**Protected Swings** labels the swing highs and lows a trend should defend, the chart expression of strong and weak swings. A level earns its tag only after two things happen: liquidity is taken (a sweep through a prior extreme, or a tap into a fair value gap on the chart's own timeframe) and a candle body closes beyond the open of the candle run that built the swing, confirming a CISD, the moment the state of delivery flips. Wick breaks alone never qualify.

## How to Trade the Protected Swings?

- **PSH (Protected Swing High)**: price sweeps a high, then closes below the open of the up-close candle series that created it, a confirmed bearish shift in delivery.
- **PSL (Protected Swing Low)**: the mirror, a swept low followed by a close above the open of the down-close series, confirming a bullish shift.
- **Confirmation Levels**: horizontal lines mark the exact price a body must close through, doubling as objective invalidation for stops.
- **Trend continuation**: once a trend is running, new protected swings form on retracements, stepping stones for trailing stops or scaling in.

With Include FVG Mitigations enabled, a move into a fair value gap can qualify a candidate even without a pivot sweep. For refined entries, confirm a protected swing on a higher timeframe, drop down, and wait for a lower-timeframe swing to confirm in the same direction.

## Protected Swings Settings

- **Sweep Sensitivity**: bars required on both sides to confirm a structural pivot. Higher values keep only the stronger levels.
- **Include FVG Mitigations**: lets interactions with imbalances trigger the protected-swing logic. Gaps are only detected while Show Fair Value Gaps is on, so keep that toggle enabled for this to work.
- **FVG Search Lookback**: how many of the most recent fair value gaps the script keeps on the chart and checks for swing interactions, mitigated or not.
- **Visualization**: toggles for labels, confirmation levels, fair value gaps, sweep highlights, and colors.

## Frequently Asked Questions

### What makes a swing "protected"?
It has swept liquidity and then been confirmed by a candle-body close beyond its confirmation level. That pairing marks a structural shift rather than a routine fluctuation, which is why the PSH or PSL label appears only after the close.

### Which timeframes suit this indicator?
All of them: the logic carries from scalping through intraday and swing trading up to higher-timeframe structure. Many traders anchor bias with a higher-timeframe protected swing, then time entries with a lower-timeframe one.

### How do I get access, and is there a related signal tool?
Protected Swings is free. Find it in the LuxAlgo Library, and hand it to Quant, our coding agent, right from this page. If you trade the same sweep-into-CISD sequence as discrete signals, look at [FVG Liquidity Sweep CISD](/library/indicator/fvg-liquidity-sweep-cisd/). You can also copy the source code from this page and run it anywhere Pine Script® runs.