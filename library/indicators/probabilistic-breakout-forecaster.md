**Probabilistic Breakout Forecaster** answers the breakout trader's real question: not "is price near the boundary?" but "how likely is it to break out before time runs out?" It models future movement as a log-normal random walk, measures the distance to the recent range high and low, and converts volatility and time into explicit probabilities through the normal cumulative distribution function. The output sits in a separate pane as two curves: bullish probability plotted above zero, bearish below.

## How to Trade the Probabilistic Breakout Forecaster?

- **Bullish line toward 50%**: statistically elevated odds of price sitting above the range high at the end of the forecast horizon; 50% is the ceiling, reached when price closes at the range high.
- **Bearish line toward -50%**: the downside mirror, growing probability of price sitting below the range low at the end of the horizon; -50% is the floor, reached when price closes at the range low.
- **Squeeze Intensity above 50%**: ATR running well below its 100-period average, compression that frequently resolves into directional expansion; probability building while the market is coiled is the setup the tool was built to catch.
- **Probability versus price action**: a boundary test with weak probability warns of a potential fakeout, while probability rising ahead of the move supports genuine expansion.

The model states odds within the chosen horizon, a filter for judgment, not a certainty of movement.

## Probabilistic Breakout Forecaster Settings

- **Range Length**: the lookback defining the range high and low that act as breakout boundaries.
- **Forecast Horizon (Bars)**: how far ahead the model projects. Longer horizons raise the odds of reaching a boundary but blur timing.
- **Volatility Lookback**: the window for the standard deviation of log returns, which sets how wide the projected distribution becomes.
- **Dashboard and visuals**: Enable Dashboard with Position and Size, plus plot colors and Fill Transparency.

## Frequently Asked Questions

### What exactly do the two lines measure?

Each shows the estimated probability that price sits beyond the current range boundary (the high for the bullish line, the low for the bearish) at the end of the forecast horizon, given present volatility. Both evolve as price, range, and volatility change.

### How does it complement the Predictive Monte Carlo Engine?

The [Predictive Monte Carlo Engine](/library/indicator/predictive-monte-carlo-engine/) draws the full distribution of simulated paths; this forecaster compresses similar statistical thinking into one number per side. Scanning with the curves and zooming in with the simulations is a natural workflow.

### Where can I get it?

The Probabilistic Breakout Forecaster is free on the LuxAlgo Library, and Quant, our coding agent, can backtest its probability thresholds directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.