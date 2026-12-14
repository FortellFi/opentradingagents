# Results — example-momentum-scan

**Example on synthetic fixture data, not a track record.** A pipeline's results summarise its
strategies' costed backtests. Since no runner exists yet, this reports the underlying
strategy (`example-sma-cross`) on the bundled synthetic fixture, with costs.

| Field | Value |
|---|---|
| Strategy | example-sma-cross |
| Data source | `csv:tests/fixtures/community/fixtures/sample-1h.csv` (synthetic, bundled) |
| Markets | BTCUSDT, ETHUSDT (labels — fixture is synthetic) |
| Timeframe | 1h |
| Costs | 10 bps fee + 5 bps slippage per side |
| Full-period return | +46.62% |
| Out-of-sample (last 30%) return | +18.06% |
| Engine verdict | fail (only 4 trades; synthetic data) |

The verdict is a fail and the data is synthetic: these numbers show the shape a pipeline
`RESULTS.md` takes, not an edge. A real pipeline reports each strategy on a real market over
an out-of-sample window, with costs, and says plainly what it does and does not show.
