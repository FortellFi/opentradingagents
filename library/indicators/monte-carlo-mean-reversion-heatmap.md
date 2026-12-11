The **Monte Carlo Mean Reversion Heatmap** turns "price looks stretched" into a number. It projects a forward probability cloud from 100+ simulated price paths (Geometric Brownian Motion runs built from historical log-volatility, with optional drift taken from the EMA slope) and counts how many of those paths touch or cross the current EMA value inside the projection window, reported as a Mean Reversion % on its dashboard.

## How to Trade the Monte Carlo Mean Reversion Heatmap?

- **Mean Reversion % above 70**: statistical overextension, conditions that favor counter-trend setups targeting a return to the mean.
- **Below 30**: strong drift or elevated volatility; short-term reversion is unlikely, as in parabolic or breakout phases.
- **Beyond the 5% or 95% percentile line**: price sits in territory reached in roughly one of twenty modeled scenarios, a profit-taking and exhaustion watchlist, not an automatic fade.
- **The 50% median line**: drawn from the current close to the median simulated end price, a central trend reference and a benchmark for whether price is out- or under-running expectations.
- **Heatmap shading**: darker zones hold more simulated paths; narrow clouds signal controlled volatility, wide ones elevated dispersion.

## Monte Carlo Mean Reversion Heatmap Settings

- **Mean Length**: the EMA period used as the reversion target: shorter for fast strategies, longer for swing horizons.
- **Simulations**: number of random paths; more improves statistical smoothness at a performance cost.
- **Projection Length / Volatility Lookback**: the forward window and the history used to estimate volatility.
- **Include Drift**: folds the EMA slope into the simulation; disabled, the model runs as a pure volatility random walk.
- **Price Bins**, **Show Percentile Lines**, and dashboard controls handle resolution and display.

## Frequently Asked Questions

### Does the projection repaint?

The projection is a forecast, not a signal: it is drawn only from the latest bar, using the volatility and drift measured there, and the cloud represents the forward distribution implied by that data. It is rebuilt on every update with new random draws: the cloud and percentile lines can shift and the Mean Reversion % can move by a few points even when price has not moved, so treat readings near 70 or 30 as approximate. Past projections are not kept on the chart. The Mean target EMA is a regular plot and stays fixed once each bar closes.

### When should I prefer the Expected Move Distribution?

Reach for the [Monte Carlo Expected Move Distribution](/library/indicator/monte-carlo-expected-move-distribution/) when the question is how far price can travel rather than whether it will come back: it maps the full projected range, while this heatmap specializes in reversion odds. Both sit in the library's [statistics family](/library/family/statistics/).

### Where can I get the Monte Carlo Mean Reversion Heatmap?

Access is free on the LuxAlgo Library. You can also launch it inside Quant, our coding agent, directly from the page to see the reversion statistics on your own instruments. You can also copy the source code from this page and run it anywhere Pine Script® runs.