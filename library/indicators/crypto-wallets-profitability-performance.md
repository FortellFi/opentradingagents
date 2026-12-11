**Crypto Wallets Profitability & Performance** reads the market from the ledger itself. Built on IntoTheBlock on-chain data, it plots the percentage of a coin's wallets sitting in profit, at a loss, or breaking even against the current price, the aggregate cost-basis lens at the heart of on-chain valuation. A market where most wallets are underwater trades very differently from one where nearly everyone holds gains, and this tool makes that split visible bar by bar.

## How to Trade the Crypto Wallets Profitability & Performance?

- **Profit and loss percentages**: the plotted series monitor unrealized gains and losses across wallets as price moves.
- **Breaking-even line**: the share of wallets whose positions sit near break-even at the current price.
- **Signal line**: a smoothed average over the profit and loss series highlights momentum and filters noise around profiting and losing levels.
- **Profitability Meter**: an alternative gauge showing the profiting, losing, and breaking-even split for a one-glance health check.
- **Performance metrics and dashboard**: returns across windows such as Day to Date and Week to Date, consolidated with the wallet stats for quick assessment.

As a direct read on crowd positioning, it complements the price-derived gauges in the [sentiment and breadth family](/library/family/sentiment-breadth/).

## Crypto Wallets Profitability & Performance Settings

- **Chart Occupation %**: how much of the pane the display occupies.
- **Profiting / Losing / Breaking-Even Percentage**: toggle each series, each with its own Smoothing period.
- **Signal Line**: SMA, EMA, RMA, or None for the profiting and losing series.
- **Profitability Meter**: enable the meter and set its width and offset.
- **Performance / Height**: the period-to-date return window plotted (Day, Week, Month, Quarter or Year to Date, or None, the default) and the vertical footprint of its columns.
- **Dashboard**: toggle profitability and performance stats, size, and position.

## Frequently Asked Questions

### Where does the wallet data come from?

From IntoTheBlock's on-chain analytics. Wallet cost bases are measured against the current market price, classifying each wallet as profiting, losing, or breaking even, then aggregated into the percentages plotted on the chart.

### How do I use it alongside chart-based tools?

Treat it as an on-chain sentiment backdrop for your price analysis: extremes in either direction are worth cross-checking. For a broader blockchain-data workflow, [On-Chain Analysis](/library/indicator/on-chain-analysis/) extends the same data-driven angle. You can also copy the source code from this page and run it anywhere Pine Script® runs.

### How do I access Crypto Wallets Profitability & Performance?

It's a free indicator in the LuxAlgo Library. Quant, our coding agent, can also load it for you directly from this page for a closer look.