# example-momentum-scan (pipeline)

**Example pipeline — `author: example`.** A pipeline bundles one or more strategies across a
set of markets on a timeframe, with the engine options it needs, as a single declarative
`pipeline.yaml`.

This one runs the example SMA crossover over BTCUSDT and ETHUSDT on 1h in paper mode, with
realistic costs declared (10 bps fee + 5 bps slippage per side).

## Status: proposed

There is **no pipeline runner in this repository yet**. The schema in `pipeline.yaml` is
documented so pipelines can be submitted, reviewed and discussed before any import/export or
execution tooling is built. The `requires:` list links the issue/PR that would add what a
pipeline needs — here, the runner itself. Validation checks the schema shape; it does not
execute the pipeline.

See `RESULTS.md` for the costed backtest of the underlying strategy on bundled sample data.
A venue-specific pipeline (for example a particular prop-firm evaluation flow) belongs here
as a community pipeline contributed by its author — never in the core.
