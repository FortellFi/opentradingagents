# R-multiple Framework

A Risk & Exits concept (Risk units) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the R-multiple Framework?

The R-multiple framework expresses every trade outcome as a multiple of its initial risk. R is the amount put at risk at entry: the distance from entry to stop, times position size. A trade stopped for its full risk is -1R; a trade that returns twice what it risked is +2R. Popularized by Van Tharp, the convention turns a ledger of dollar results across different instruments, sizes, and account balances into a single comparable distribution of R-multiples.

Tharp spread the vocabulary through Trade Your Way to Financial Freedom (1998) and later work, crediting the underlying idea to traders he studied, and judged system quality by the distribution of R-multiples a method produces rather than its win percentage. The convention became common in trading journals because it separates two things raw P&L mixes together: how good the entries and exits were, and how big the bets happened to be.

That normalization is the point. Expectancy becomes the average R per trade, a function of win rate and the relative size of winners and losers in R terms. Paired with fixed fractional sizing, where every trade risks the same fraction of equity, 1R maps to a known slice of the account, so losing streaks can be reasoned about in trade counts instead of dollars. The framework stays honest only if R is recorded from the original stop: widening a stop mid-trade quietly redefines what -1R was supposed to mean.

The accounting has practical edges. [Scaling out](https://www.luxalgo.com/library/concept/profit-target-taxonomy/) turns one trade into several partial outcomes to blend into one R figure; trailed exits from the [trailing method taxonomy](https://www.luxalgo.com/library/concept/trailing-method-taxonomy/) make realized R depend on exit management, not just target choice; and the stop that defines 1R can come from different logic, a [structure stop](https://www.luxalgo.com/library/concept/structure-stop/) behind a swing point or a [volatility stop](https://www.luxalgo.com/library/concept/volatility-stop/) at a multiple of average range. None of that breaks the framework; it only requires that initial risk be written down at entry and every outcome measured against it.

## How to work in R on a chart

R-multiples are bookkeeping more than a plotted study, but position tools and risk overlays draw them directly on the chart.

1. Define the entry and the initial stop; their distance times position size is 1R, and nothing else on the trade is defined until it is.
2. Project multiples of that distance in the trade's direction to mark +1R, +2R and +3R; position tools render these as shaded reward boxes.
3. Read prospective targets in R: one at a prior high sitting 1.4R away is a 1.4R trade regardless of the dollars involved.
4. After the exit, record exit-minus-entry divided by entry-minus-stop for longs, signed the other way for shorts; that number is the trade's R-multiple.

## How it's calculated

Expresses every trade's outcome as a multiple of R, the risk between entry and the initial stop, so results and expectancy are comparable across trades.

```
R = abs(E - S_0)
Long trade: Rm = (X - E) / R
Short trade: Rm = (E - X) / R
Position size: Q = (A × f) / R
PnL = Rm × R × Q = Rm × A × f
Expectancy = (Σ over i = 1..N of Rm_i) / N

  E: entry price
  S_0: initial stop-loss price set at entry
  R: initial risk per unit, the entry-to-stop distance
  X: exit price actually realized
  Rm: the trade's R-multiple
  Q: position size in units (shares, contracts, coins)
  A: account equity at entry
  f: fraction of equity risked per trade (commonly 0.01 for 1%)
  PnL: profit or loss of the trade in account currency
  i: trade index
  N: number of trades in the sample
  Rm_i: R-multiple of trade i
```

R is fixed by the initial stop and is not restated when the stop later trails; a +2R result means the trade earned twice its initial risk.

Expectancy is the mean R earned per trade and can equivalently be written as win rate × average win in R minus loss rate × average loss in R (framework popularized by Van Tharp).

Include fees and slippage in the exit price so reported multiples stay honest.

## How traders use it

- For journaling: every closed trade is logged as an R-multiple, so expectancy and the shape of the outcome distribution can be tracked without the noise of varying position sizes and instruments.
- For pre-trade geometry: targets are quoted in R against a 1R stop, making reward-to-risk explicit before entry; see the [profit target taxonomy](https://www.luxalgo.com/library/concept/profit-target-taxonomy/) for how those objectives get placed.
- For comparing systems: strategies on different markets or account sizes can be ranked on average R, R distribution, and worst R streaks, because the unit already accounts for what was risked.
- For sizing: given a risk fraction and a defined 1R in price, position size falls out arithmetically; the choice of denominator is its own decision, covered under sizing bases.
- For circuit breakers: daily loss-control rules read cleaner in R than in currency, halting after -3R on the day for example, since the rule scales with the account.

## R-multiples vs adjacent risk concepts

- **Profit Target Taxonomy** (https://www.luxalgo.com/library/concept/profit-target-taxonomy/): Target taxonomies describe where objectives can be placed: at structure, measured moves, or fixed multiples. The R framework is the measuring stick those targets are quoted in; a structural target only becomes a 2.3R trade once the stop defining R is fixed.

## FAQ

### What does 2R mean in trading?

A 2R result means the trade made twice its initial risk. If entry-to-stop distance times size put $100 on the line, a 2R win returned $200. R is fixed by the original stop at entry, so every outcome, +2R, -1R, -0.4R, describes the result relative to what the trade was designed to lose at most.

### Is a higher R-multiple target always better?

No. More distant targets raise the average winner in R but usually fill less often, and expectancy depends on both. A 3R target that rarely completes can underperform a 1.5R target that completes regularly. The framework does not pick the right mix; it makes the trade-off measurable in your own records so the choice stops being a guess.

### How do I calculate an R-multiple?

Divide the trade's profit or loss by the initial risk: entry-to-stop distance times size, plus commissions and expected slippage in stricter journals. A long entered at 100 with a stop at 95 that exits at 108 is +8 over 5, or +1.6R; an exit at 96 is -0.8R.

### What is expectancy in R terms?

The mean of your R-multiples: sum every trade's R and divide by the trade count. An expectancy of +0.3R means the method has averaged 0.3 times initial risk per trade over that sample. It is a historical description, not a promise, only as stable as the sample and regime behind it.

### What happens to my R if I move the stop?

Nothing, by convention. R is frozen at entry so outcomes stay comparable; widen the stop and get stopped, and the loss books as worse than -1R (say -1.6R), showing the intervention honestly. Tightening a stop, including to breakeven, truncates possible outcomes; only rewriting the original R after the fact corrupts the record.

### Is reward-to-risk ratio the same thing as an R-multiple?

They are the same unit at different times. Reward-to-risk is prospective, the planned target distance over the planned stop distance; the R-multiple is retrospective, what the trade actually returned over what it risked. A 3:1 plan can book as +0.7R after a partial exit and a trailed stop, and comparing planned with realized R is informative.

## Implementations in the Library

- Risk Management Tool (LuxAlgo): https://www.luxalgo.com/library/indicator/risk-management-tool/
- Session Sweep & iFVG RR (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweep-ifvg-rr/
- Market Structure & Fibonacci Zones + RR (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-fibonacci-zones-rr/

---

Source: https://www.luxalgo.com/library/concept/r-multiple-framework/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/