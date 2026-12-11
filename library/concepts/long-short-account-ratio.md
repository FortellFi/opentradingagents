# Long/short Account Ratio

A Breadth, Sentiment & External Data reference entry (Crypto-native) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the Long/short Account Ratio?

The long/short account ratio is an exchange-published positioning metric: among accounts holding an open position in a given perpetual or futures contract, the number net long divided by the number net short. Some venues publish companion versions weighted by position size or restricted to their largest traders, and some margin venues publish outstanding long and short position totals that traders read the same way. Crucially, total long and short notional in a derivatives market always match one-to-one, so the ratio does not measure net market exposure; it measures how positioning is distributed across accounts, which makes it mostly a retail-crowding gauge.

The common reading is contrarian at extremes: a heavily long-skewed account base is fuel for long squeezes, and vice versa. Two caveats keep it honest. The baseline is usually long-skewed to begin with, so deviations from the metric's own typical range matter more than the raw number, and each exchange computes it differently, so cross-venue comparisons are unreliable.

The published family typically has four members, and the differences carry the information. The all-account ratio counts heads, dominated by small traders; the position-weighted version counts dollars, dominated by size; and the top-trader variants restrict both calculations to the venue's largest accounts. When the head-count ratio leans hard one way while the size-weighted and top-trader versions lean the other, the market has split into a crowded retail side and an opposed professional side, which is precisely the configuration squeeze hunters look for. Margin-venue long and short totals, the data behind the classic Bitfinex longs-and-shorts series, extend the same reading to platforms that publish outstanding borrowed positions.

Reading discipline does the rest. Extremes are defined against the metric's own trailing range, not absolute numbers, because each venue's baseline skew differs; confirmation comes from the funding and open-interest context, a crowded long reading mattering most when [funding](https://www.luxalgo.com/library/concept/funding-rate/) is simultaneously stretched and [open interest](https://www.luxalgo.com/library/concept/open-interest/) has been building; and the known failure modes stay posted: extremes persist through entire trends, hedged and market-making accounts blur the categories, and venues revise methodologies without fanfare. The ratio is one gauge of who is leaning, consulted beside the gauges of how hard and where the lean breaks.

## How to identify long/short ratio extremes

Baseline first, extremes second, confirmation always.

1. Pick the venue and the variant deliberately: all-account, size-weighted, or top-trader, since they answer different questions.
2. Baseline the metric's typical range on that venue; most run long-skewed at rest, so raw numbers mislead.
3. Flag deviations from the metric's own history rather than fixed thresholds, extremes being relative objects here.
4. Cross-check the squeeze ingredients: stretched funding and building open interest turn a crowded reading into a loaded one.
5. Compare variants: retail head-count leaning against top-trader positioning is the classic split worth acting on, in the bigger book's direction.

## How it's calculated

The number of accounts holding net long positions divided by the number holding net short positions in a derivatives instrument.

```
P_long = N_long / (N_long + N_short)
P_short = N_short / (N_long + N_short)
LSR = N_long / N_short = P_long / P_short
LSR > 1 means net-long accounts outnumber net-short accounts; LSR < 1 means the reverse

  N_long: number of accounts whose net position in the instrument is long at the snapshot
  N_short: number of accounts whose net position is short at the snapshot
  P_long: share of position-holding accounts that are net long
  P_short: share of position-holding accounts that are net short
  LSR: long/short account ratio
```

Each account counts once by the sign of its net exposure, so position size is ignored.

Exchanges also publish position-weighted and top-trader variants that weight by notional or restrict to the largest accounts; these can disagree with the account ratio.

Snapshots are published per instrument at fixed intervals (5 minutes to 1 day on major crypto derivatives exchanges), and exact definitions vary by venue.

## How traders use it

- As a crowding flag: readings at the extreme of the metric's own history, especially when [funding rate](https://www.luxalgo.com/library/concept/funding-rate/) extremes agree, mark trades vulnerable to squeezes.
- As squeeze-setup confirmation: a heavily short-skewed ratio while price compresses above support suggests forced covering could power a breakout, with [liquidation clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/) showing where that fuel sits.
- As a divergence read against larger books: when small-account skew leans one way while top-trader position ratios and [open interest](https://www.luxalgo.com/library/concept/open-interest/) build the other way, many traders side with the bigger positioning.
- For event-risk framing: into scheduled catalysts, a crowded ratio identifies which side's stops and liquidations supply the fuel if the event breaks against them, informing both direction and the decision to stand aside.
- As trend-health context: a rally that persists while the account base leans progressively shorter is climbing a wall of disbelief, and the ratio's refusal to capitulate is itself information about how much forced fuel remains above.

## Long/short ratio vs related positioning gauges

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest counts contracts outstanding, saying how much positioning exists; the account ratio says how it is distributed across heads. Rising OI with a skewing ratio is conviction concentrating; the two together tell a story neither tells alone.
- **Funding Rate** (https://www.luxalgo.com/library/concept/funding-rate/): Funding prices the imbalance, longs paying shorts or the reverse, in basis points every interval; the ratio counts it in accounts. Funding is the harder signal because money moves with it, which is why ratio extremes earn most trust when funding stretches the same way.
- **Liquidation Clusters** (https://www.luxalgo.com/library/concept/liquidation-clusters/): The ratio says which crowd is leaning; liquidation maps estimate where their forced exits sit. Crowding plus mapped fuel is the full squeeze anatomy: the first gauge nominates the victim, the second nominates the price path.

## FAQ

### Why doesn't a 2:1 long/short ratio mean twice as much money is long?

Account-based ratios count heads, not dollars. Every contract has exactly matched long and short notional, so if twice as many accounts are long, the average short account simply holds a larger position. That is why exchanges also publish size-weighted and top-trader variants, and why the account version is best read as a retail-positioning gauge.

### Is a high long/short account ratio bullish or bearish?

Most practitioners read extremes contrarian: an unusually long-skewed crowd is vulnerable to a flush, an unusually short-skewed one to a squeeze. But the metric's baseline is typically long-biased, extremes can persist, and methodology differs by venue. Compare the reading to its own history and pair it with funding and open interest before drawing conclusions.

### What is the difference between the account ratio and the position-weighted ratio?

Heads versus dollars. The account ratio gives every account one vote, so it reflects the numerous small traders; the position-weighted version sums notional per side, so it reflects size. Their divergence is the useful reading: many small accounts long while the dollar-weighted book leans short describes retail crowding into professional distribution, the configuration contrarian reads were made for.

### Why is the baseline usually long-skewed?

Retail participation carries a structural long bias: spot-market habits imported into derivatives, optimism as the default retail thesis, and shorting remaining the less intuitive operation. Consequently most venues' account ratios rest well above 1 in neutral conditions, and the actionable object is the deviation from that resting skew, not the raw level. A ratio of 2 can be calm on one venue and an extreme on another.

### Can the ratio be distorted?

Routinely. Hedged accounts count on one side while carrying offsetting exposure elsewhere; market-maker treatment differs by venue and is rarely documented; methodology changes arrive unannounced; and the metric covers one venue's accounts, not the market. None of this kills the gauge, it demotes it: a noisy census of one exchange's crowd, read against its own history and corroborated before it is trusted.

### Does an equivalent exist outside crypto?

The conceptual cousin is the futures Commitments of Traders report: positioning split by trader category, read for crowding and extremes the same contrarian way. The differences are cadence and construction, weekly regulatory reporting versus real-time exchange feeds, category definitions versus account counts. The reading discipline transfers intact: baseline the metric, flag relative extremes, corroborate with price and flow before acting.

## Related concepts

- Liquidation Clusters: https://www.luxalgo.com/library/concept/liquidation-clusters/
- Open Interest: https://www.luxalgo.com/library/concept/open-interest/
- On-chain Valuation Suite: https://www.luxalgo.com/library/concept/on-chain-valuation-suite/
- Crypto Cycle Models: https://www.luxalgo.com/library/concept/crypto-cycle-models/
- Exchange & Stablecoin Flows: https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/
- Power-law Growth Curves: https://www.luxalgo.com/library/concept/power-law-growth-curves/
- Whale-wallet Tracking: https://www.luxalgo.com/library/concept/whale-wallet-tracking/
- Funding Rate: https://www.luxalgo.com/library/concept/funding-rate/
- Futures Basis: https://www.luxalgo.com/library/concept/futures-basis/
- NVT Ratio: https://www.luxalgo.com/library/concept/nvt-ratio/

---

Source: https://www.luxalgo.com/library/concept/long-short-account-ratio/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/