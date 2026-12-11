**Evasive SuperTrend** rebuilds the classic Supertrend band for markets that refuse to move cleanly. A conventional band trails price one way only, so a minor volatility spike can tag it and force a flip nobody wanted. This build adds Noise Avoidance Logic: when price drifts into an ATR-measured Noise Zone, the band expands away from price instead of waiting to be hit, giving the trend room to breathe through consolidation.

## How to Trade the Evasive SuperTrend?

- **Solid line**: standard trend phase: price keeps a healthy distance from the band and momentum is stable.
- **Dotted line**: evasive mode: price has entered the Noise Zone and the band is backing away to dodge a false reversal.
- **Gradient fill**: shades the gap between price and the band, strongest near price and fading toward the band; a narrowing fill shows price pressing toward the band, warning that a flip is nearer.
- **BULL and BEAR labels**: print on confirmed flips only. Price had to clear an adaptive threshold, so flips tend to carry more weight.

The band doubles as an adaptive trailing stop, and the behavior suits several styles across the [trend-following lineup](/library/family/trend/): higher-confidence entries for trend traders, cleaner structural shifts for swing traders, fewer overtrades for scalpers.

## Evasive SuperTrend Settings

- **ATR Length**: lookback for the Average True Range. Higher values smooth the volatility read, lower values react faster.
- **Base Multiplier**: initial distance between price and the band; larger values give fewer, longer-lasting signals.
- **Noise Threshold (xATR)**: the ATR-sized danger zone around the band. Raise it and evasive mode reacts to price from farther away.
- **Expansion Alpha (xATR)**: how far the band pushes away once noise is detected; higher values resist premature flips more stubbornly.
- **Show Signal Labels / Show Gradient Fills**: toggle the flip markers and the strength fill.

## Frequently Asked Questions

### What can the Evasive SuperTrend do that a regular version cannot?

A regular band has no answer to congestion except getting hit. This one detects when price crowds it and retreats first, which cuts whipsaw flips in ranging conditions. Compare it with the standard [SuperTrend build](/library/indicator/supertrend/) on a choppy chart and the difference shows quickly.

### When does evasive mode matter most?

Ranging markets, lower timeframes with frequent micro pullbacks, and volatile sessions are where the Noise Zone earns its keep. In smooth, sustained trends the tool behaves much like the classic version, since price rarely enters the zone.

### Is the Evasive SuperTrend free to use?

Yes. It is part of the free LuxAlgo Library, and from this page you can load it into Quant, our coding agent, to run or backtest it on your markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.