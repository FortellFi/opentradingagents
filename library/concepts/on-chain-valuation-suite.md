# On-chain Valuation Suite

Also known as: realized cap, HODL waves, dormancy, Puell Multiple, hash ribbons, miner capitulation.
A Breadth, Sentiment & External Data concept (Crypto-native) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the On-chain Valuation Suite?

The on-chain valuation suite is the family of metrics that values a crypto asset from its own blockchain data rather than from price action alone. Because every on-chain transaction is public, analysts can reconstruct an aggregate cost basis and watch how supply behaves. Realized cap values each coin at the price when it last moved on-chain, producing the cost-basis denominator behind ratios such as MVRV (market value to realized value); the same last-moved pricing supplies the cost basis in spent-output measures such as SOPR, the spent output profit ratio. HODL waves bucket circulating supply by how long each coin has sat unmoved. Dormancy divides coin days destroyed by transfer volume, showing the average age of the coins being spent.

The suite grew out of more than a decade of open research on Bitcoin's public ledger. Coin days destroyed, the raw ingredient behind dormancy, was proposed on the Bitcointalk forum in 2011. Realized cap was formalized in 2018 by Nic Carter and Antoine Le Calvez of Coin Metrics, and HODL waves were introduced the same year by Dhruv Bansal of Unchained Capital. On the miner side, the Puell Multiple is named for analyst David Puell, and hash ribbons were published by Charles Edwards in 2019. The shared premise is that a transparent ledger lets anyone audit holder cost basis and miner economics directly.

A second branch tracks miners, the network's structural sellers. The Puell Multiple divides the daily dollar value of newly issued coins by its one-year moving average to flag revenue extremes, and hash ribbons compare short and long moving averages of network hash rate (commonly 30- and 60-day) to date miner capitulation and recovery. These are slow, cycle-scale tools: they describe where supply and its holders sit, and they say little about the next week.

Within a sentiment toolkit the suite plays the role that [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) play in equities: a read on participation and positioning beneath the price. Where [open interest](https://www.luxalgo.com/library/concept/open-interest/) and funding describe leveraged derivatives traders, on-chain metrics describe spot holders, and the two regularly disagree in informative ways.

## How to read on-chain valuation metrics on a chart

These series load from blockchain data providers as separate panels or overlays, usually on daily and weekly charts.

1. Plot market cap against realized cap, or their ratio: stretches far above the realized-price baseline accompanied past cycle peaks, while past bear-market lows formed below it.
2. Add HODL waves and watch the oldest bands: swelling one-year-plus bands mean supply is aging in wallets, while old bands shrinking into a rally mean long-term holders are distributing.
3. Check dormancy or coin days destroyed for spikes: a burst of very old coins moving into strength is often early-holder selling rather than new demand, though custody reshuffles can fire the same signal.
4. Overlay the Puell Multiple and mark its historical extremes: readings far above the baseline flag windfall miner revenue, far below it flag revenue stress.
5. Track the hash-ribbon averages: the 30-day crossing under the 60-day dates miner capitulation, and the cross back above it dates recovery.

## How it's calculated

A family of Bitcoin valuation metrics built from what coins were worth when they last moved, how long they stay dormant, and what miners earn.

```
RC = Σ over all unspent outputs of (coin amount × price when those coins last moved)
MVRV = (S × P) / RC
HODL wave of an age band = (BTC whose last move falls within the band's age range) / S
CDD_t = Σ over coins spent on day t of (coin amount × days held since their last move)
Dormancy_t = CDD_t / TV_t
Puell_t = IV_t / SMA_365(IV)
Miner capitulation while SMA_30(HR) < SMA_60(HR); recovery when SMA_30(HR) crosses back above SMA_60(HR) (Hash Ribbons)

  RC: realized capitalization, every coin valued at the price of its last on-chain move
  MVRV: market value to realized value ratio
  S: circulating supply, in BTC
  P: current spot price, in USD
  HODL wave: share of supply whose coins last moved within one age band
  t: day index (all metrics are computed daily)
  CDD_t: coin days destroyed on day t
  Dormancy_t: average dormancy on day t, days destroyed per coin moved
  TV_t: total on-chain transfer volume on day t, in BTC
  Puell_t: Puell Multiple on day t
  IV_t: USD value of coins issued to miners on day t (new coins × that day's price)
  SMA_n: simple moving average over the last n days (365, 30 and 60 above)
  HR: network hash rate
  Hash Ribbons: the SMA_30/SMA_60 hash-rate regime marking miner capitulation and recovery
```

Realized Cap prices each coin at its last move, so MVRV above 1 means the average coin is held in profit.

Provider conventions differ (filtering self-transfers, exchange internals), so values vary between Glassnode, Coin Metrics and others.

Hash Ribbons is Charles Edwards' construction; the full strategy adds price-recovery filters before signaling.

## How traders use it

- As cycle context: realized-cap ratios and long-term holder behavior are read alongside [crypto cycle models](https://www.luxalgo.com/library/concept/crypto-cycle-models/) to judge whether a market sits closer to accumulation or euphoria, with the caveat that only a handful of past cycles exist to calibrate against.
- As a supply-behavior read: expanding old-coin HODL bands with low dormancy suggest holders are sitting tight, while rising dormancy into a rally shows aged coins being spent into strength.
- As a miner-stress signal: a Puell Multiple collapse or a hash-ribbon capitulation cross flags miner stress and potential forced selling, and the later recovery cross is the event many frameworks actually wait for.
- As confluence with flow data: falling exchange balances alongside expanding old-coin bands strengthen an accumulation read, so the suite is read next to [exchange and stablecoin flows](https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/).
- As allocation context: cycle reads from the suite are set beside [ratio charts](https://www.luxalgo.com/library/concept/ratio-charts/) such as Bitcoin dominance to judge where in the crypto stack risk belongs at that point in the cycle.

## On-chain valuation vs related concepts

- **Exchange & Stablecoin Flows** (https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/): Flows capture coins moving toward or away from venues where they can be sold, a here-and-now signal; the suite captures the standing state of supply: cost basis, age, miner economics. Flows ask whether sell-side fuel is arriving; the suite asks who owns the coins and at what price.
- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest measures outstanding derivatives exposure that a margin engine can force to close; on-chain metrics measure spot holdings that cannot be liquidated out from under their owners. A move on surging open interest while dormant supply stays put is leverage-led, which shapes how it unwinds.
- **Crypto Cycle Models** (https://www.luxalgo.com/library/concept/crypto-cycle-models/): Cycle models are forecasting frameworks, halving clocks and regression bands among them, that often take realized cap or holder-age data as inputs. The valuation suite is the measurement layer underneath: descriptive rather than predictive.

## FAQ

### Do on-chain valuation metrics work for coins other than Bitcoin?

They translate imperfectly. Realized cap, dormancy, and HODL waves are cleanest on Bitcoin's UTXO ledger, where each coin carries a last-moved price. Account-based chains like Ethereum need adapted definitions, and assets dominated by exchange custody or staking contracts blur what a holder even is. Check how a metric is defined per chain before comparing readings across assets.

### Are on-chain metrics leading indicators?

Not in a timing sense. They describe the position of supply, cost basis, and miner economics, conditions that historically evolved over months, and extremes can persist or repeat. Most practitioners use them as cycle context and let price-based tools handle entries. Nothing about an on-chain extreme forces a reversal.

### What is the difference between market cap and realized cap?

Market cap prices every coin at the current price. Realized cap prices each coin at the price when it last moved on-chain, approximating holders' aggregate cost basis. Market cap far above realized cap means the average holder sits on large unrealized gains, a late-cycle condition; below it, the average holder is underwater, historically a bear-market trait.

### What do HODL waves actually show?

They slice circulating supply into age bands, such as coins unmoved for one to two years, and chart each band's share over time. Widening old bands show coins settling into dormancy, an accumulation read; widening young bands show old coins changing hands, typical of cycle peaks when long-term holders distribute to newer buyers.

### What is miner capitulation in the hash ribbons model?

A stretch where the 30-day average of hash rate falls below the 60-day, implying miners are switching machines off, usually under revenue stress. The framework treats the later recovery cross as the actionable event, since capitulation can run for weeks; it has coincided with notable lows, but the sample of past episodes is small.

## Implementations in the Library

- On-Chain Analysis (LuxAlgo): https://www.luxalgo.com/library/indicator/on-chain-analysis/
- On-Chain Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/on-chain-signals/
- Crypto Wallets Profitability & Performance (LuxAlgo): https://www.luxalgo.com/library/indicator/crypto-wallets-profitability-performance/

## Related concepts

- Liquidation Clusters: https://www.luxalgo.com/library/concept/liquidation-clusters/
- Open Interest: https://www.luxalgo.com/library/concept/open-interest/
- Crypto Cycle Models: https://www.luxalgo.com/library/concept/crypto-cycle-models/
- Exchange & Stablecoin Flows: https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/
- Power-law Growth Curves: https://www.luxalgo.com/library/concept/power-law-growth-curves/
- Whale-wallet Tracking: https://www.luxalgo.com/library/concept/whale-wallet-tracking/
- Funding Rate: https://www.luxalgo.com/library/concept/funding-rate/
- Futures Basis: https://www.luxalgo.com/library/concept/futures-basis/
- Long/short Account Ratio: https://www.luxalgo.com/library/concept/long-short-account-ratio/
- NVT Ratio: https://www.luxalgo.com/library/concept/nvt-ratio/

---

Source: https://www.luxalgo.com/library/concept/on-chain-valuation-suite/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/