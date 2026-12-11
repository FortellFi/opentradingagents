# Currency-adjusted Charting

A Meta & Composition reference entry (Cross-instrument composition) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is Currency-Adjusted Charting?

Currency-adjusted charting re-denominates an instrument's price series into a different currency, so the chart shows what a holder of that currency actually experienced. Gold quoted in dollars can be replotted in euros or yen, the Nikkei can be viewed in dollar terms, and a European investor can chart the S&P 500 in euros. The mechanics are simple, each price is multiplied or divided by the relevant exchange rate bar by bar, but the analytical consequences are large: an instrument can be in a strong uptrend in one denomination and flat or falling in another over the same period.

The transform exists because every standard chart silently embeds a currency assumption. A dollar-quoted asset's chart mixes two things: the asset's own supply and demand, and the dollar's. When the quote currency moves sharply, trends and breakouts on the standard chart may be denominator artifacts rather than statements about the asset, a problem familiar from [dollar-correlation regimes](https://www.luxalgo.com/library/concept/dxy-correlation-regimes/). Re-denominating splits the question apart: a breakout that appears in several major currencies at once reflects broad demand for the asset itself, while one visible only in dollar terms is substantially a dollar event.

For internationally allocated portfolios the adjusted chart is not merely diagnostic, it is the truth of the position: an unhedged foreign holding's return in the investor's home currency is exactly the currency-adjusted series, and levels or drawdowns on the local-currency chart can be irrelevant to the actual account.

## How it's calculated

Each bar of the price series is converted using the exchange rate for the same period.

```
P_adjusted = P_local * FX
P_adjusted = P_local / FX_inverse

  P_local: the instrument's price in its quoted currency
  FX: exchange rate expressed as target currency per unit of the quote currency
  FX_inverse: exchange rate expressed as quote currency per unit of the target currency
  P_adjusted: the price re-denominated into the target currency
```

Whether to multiply or divide depends purely on the quoting convention of the FX pair used; the two lines are the same operation.

On most platforms this is implemented as a symbol ratio or product, for example a gold-in-euros chart built from the dollar gold price and EURUSD.

OHLC fields conflate slightly under conversion, since the asset's intrabar high and the FX rate's intrabar values do not align; close-based series are the cleanest.

## How traders use it

- Confirming breakouts across denominations: a move to new highs checked in several major currencies distinguishes genuine asset demand from a weak quote currency, a standard cross-check for gold and bitcoin analysts.
- Seeing foreign positions honestly: charting an unhedged foreign index or stock in the home currency shows the return the account actually earns, which can differ from the local chart by the full size of the FX move.
- Separating asset trends from currency trends: comparing the local and adjusted charts of the same instrument isolates how much of a move the exchange rate contributed, a building block of broader [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/).
- Comparing international markets fairly: putting several country indices into one common currency makes their relative performance comparable, after which [relative strength](https://www.luxalgo.com/library/concept/relative-strength-comparative/) work proceeds on an even footing.
- Honest limitation: technical levels drawn by other participants live on the commonly watched denomination, so support and resistance on an adjusted chart may have no crowd behind them; the adjusted view is best for return measurement and confirmation, not for level trading.

## Currency-Adjusted Charting vs related concepts

- **Ratio Charts** (https://www.luxalgo.com/library/concept/ratio-charts/): A ratio chart divides any two instruments to show relative performance in abstract units. Currency-adjusted charting is the special case where the divisor or multiplier is an exchange rate, and the output remains a price in a real currency.
- **Relative Strength (Comparative)** (https://www.luxalgo.com/library/concept/relative-strength-comparative/): Comparative relative strength ranks instruments against a benchmark. Currency adjustment is often the prerequisite step: cross-border comparisons are only meaningful once all series are expressed in one currency.
- **Currency Strength Meter** (https://www.luxalgo.com/library/concept/currency-strength-meter/): A strength meter aggregates FX pairs to score each currency in isolation. Currency-adjusted charting applies one specific exchange rate to a non-FX asset to change its denomination; the meter can suggest which denominations are worth checking.

## FAQ

### Why does gold look different in euros than in dollars?

Because the dollar chart contains both gold's demand and the dollar's value. When EURUSD moves substantially, part of the dollar-gold trend is the currency, and the euro chart removes that component while embedding the euro's own.

### How do I build a currency-adjusted chart on a typical platform?

Most platforms accept symbol arithmetic, so gold in euros is the dollar gold symbol divided by EURUSD (or multiplied by USDEUR, depending on convention). Check the FX pair's quoting direction before choosing multiply or divide.

### Should I draw support and resistance on the adjusted chart?

Cautiously. Most participants watch the standard denomination, so widely defended levels live there. Adjusted charts are most reliable for measuring real returns and confirming trends, not for locating crowd-watched levels.

### Does currency adjustment matter for hedged positions?

Much less. A fully currency-hedged position approximately earns the local-currency return minus hedging costs, so the local chart is the closer description. Adjustment matters most for unhedged cross-border exposure.

## Related concepts

- Cross-instrument Composition: https://www.luxalgo.com/library/concept/cross-instrument-composition/
- Lead-lag Instrument Triggers: https://www.luxalgo.com/library/concept/lead-lag-instrument-triggers/

---

Source: https://www.luxalgo.com/library/concept/currency-adjusted-charting/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/