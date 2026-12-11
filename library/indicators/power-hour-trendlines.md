**Power Hour Trendlines** applies trendline analysis to a deliberately filtered dataset: only the closes printed during the final hour of the regular session, 3:00–4:00 p.m. New York time by default. The premise is a classic time-of-day tendency: prices formed while institutions rebalance into the close carry more informational value than quiet-hours noise. A middle line regresses every Power Hour close in memory; the upper line is fitted to the closes sitting above that regression, the lower line to those below.

## How to Trade the Power Hour Trendlines?

- **Slope**: rising lines say uptrend, falling lines say downtrend, flat says the market is ranging, a clean directional filter for intraday work.
- **Channel width**: a wide gap between upper and lower lines signals aggressive swings; a narrow gap signals controlled price behavior, context for risk management and sizing.
- **Dynamic support and resistance**: the lines mark where late-session participants accepted or rejected price; watch behavior on each retest for reactions, breakouts, or reversals.
- **Sessions Memory as horizon**: the same market can trend over 10–40 sessions yet look range-bound over 70. Vary the lookback to match the horizon your trade lives on.

Because the Power Hour is the session's final hour, intraday data is required: timeframes above 1 hour aren't supported and trigger a warning. Stocks, indices, forex, crypto, and futures all work as long as the instrument has a defined session.

## Power Hour Trendlines Settings

- **Power Hour (NY Time)**: define a custom Power Hour window.
- **Sessions Memory**: how many Power Hour sessions feed the trendline calculations.
- **Style — Top / Middle / Bottom / Background**: enable each line individually and control line colors and zone shading.

## Frequently Asked Questions

### Why build trendlines only from the last hour?

The closing hour concentrates portfolio rebalancing and Market-on-Close order flow, so its prices reflect heightened institutional participation. Regressing only those closes is what separates this tool from trendlines drawn across every bar of the day.

### How does it pair with Power Hour Breakout Signals?

[Power Hour Breakout Signals](/library/indicator/power-hour-breakout-signals/) trades each session's range as it breaks; the trendlines condense many sessions into direction and volatility. Using the lines for bias and the range tool for entries is a natural division of labor.

### How do I get the Power Hour Trendlines?

It's included free in the LuxAlgo Library. From this page you can also open it in Quant, our coding agent, and test how its slope reads your market. You can also copy the source code from this page and run it anywhere Pine Script® runs.