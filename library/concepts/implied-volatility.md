# Implied Volatility

Also known as: IV rank/percentile.
A Breadth, Sentiment & External Data concept (Options-derived) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Implied Volatility?

Implied volatility (IV) is the volatility number that makes an option-pricing model's theoretical price match the option's actual market price. Where historical volatility measures how much price moved, IV is forward looking: it is the movement the options market is currently paying for, expressed as an annualized standard deviation (an IV of 25 prices roughly a 25% one-standard-deviation range over a year). IV is not one number per market: it varies by strike (the skew or smile) and by expiry (the volatility [term structure](https://www.luxalgo.com/library/concept/volatility-term-structure/)), so a quoted figure is usually a summary such as 30-day at-the-money IV, or an index like the [VIX](https://www.luxalgo.com/library/concept/vix/).

Because raw IV levels differ wildly across instruments, traders normalize with IV rank and IV percentile. IV rank places today's IV inside its 52-week range: current minus the low, divided by the high minus the low. IV percentile is the share of lookback days on which IV was below today's value. Both answer the same question, whether volatility is rich or cheap relative to this market's own history. The context matters beyond options: the move the market is pricing scales directly with IV, so it informs stop distance, position size, and how much room a trade needs, even for traders who never touch an option.

## How to calculate IV rank and IV percentile

Both start from a daily IV series for the underlying, typically 30-day at-the-money implied volatility.

1. IV rank: subtract the 52-week IV low from the current IV, divide by the 52-week high minus the 52-week low, and multiply by 100. A rank of 80 means IV sits 80% of the way up its one-year range.
2. IV percentile: count the lookback days with IV below today's value, divide by total days, and multiply by 100. A percentile of 80 means IV was lower on 80% of days.
3. Read them differently: a single extreme spike inflates the range and compresses every later rank reading, while percentile is more robust to outliers. Quoting both avoids being fooled by either.
4. Convert to an expected move when sizing: price times IV times the square root of days-to-horizon over 365 is a common approximation of the one-standard-deviation range being priced.

## How it's calculated

Implied volatility is the annualized return volatility that makes an option pricing model reproduce the option's current market price.

```
MarketPrice = ModelPrice(S, K, T, r, IV), solved numerically for IV
Black-Scholes call: ModelPrice = S × N(d1) - K × exp(-r × T) × N(d2)
d1 = (ln(S / K) + (r + IV^2 / 2) × T) / (IV × sqrt(T))
d2 = d1 - IV × sqrt(T)
IV Rank = 100 × (IV - IV_low) / (IV_high - IV_low)
IV Percentile = 100 × n_below / n_total

  IV: implied volatility, annualized standard deviation of returns, quoted as a percent
  MarketPrice: the option's current traded price
  ModelPrice: theoretical option price from the chosen model
  S: current price of the underlying
  K: strike price of the option
  T: time to expiration in years
  r: annualized risk-free rate, continuously compounded
  N(): standard normal cumulative distribution function
  ln(): natural logarithm
  exp(): exponential function
  d1, d2: intermediate Black-Scholes terms
  IV_high, IV_low: highest and lowest IV over the lookback, commonly the past 52 weeks
  n_below: number of sessions in the lookback with IV below the current IV
  n_total: number of sessions in the lookback, commonly 252
```

No closed form exists, so solvers iterate with Newton-Raphson (stepping by vega) or bisection until the model price matches the market price.

Puts use the corresponding put formula; dividends, futures, and American exercise swap in Black-Scholes-Merton, Black-76, or binomial models.

IV Rank and IV Percentile normalize the current IV against its own one-year history so readings are comparable across symbols.

## How traders use it

- As a volatility regime gauge for any strategy: high IV means the market is pricing wide ranges, arguing for wider stops, smaller size, and more patient targets; [volatility-targeted sizing](https://www.luxalgo.com/library/concept/atr-based-stop-distance/) formalizes the adjustment.
- As a rich/cheap filter for option premium: sellers favor elevated rank or percentile and buyers favor depressed readings, with the standing caveat that expensive volatility can keep getting more expensive.
- As event context: IV ramps into earnings and scheduled [macro event days](https://www.luxalgo.com/library/concept/macro-event-days/), then collapses after the release (the volatility crush), so knowing where the ramp sits prevents mistaking pre-event premium for a durable regime change.
- As a spread against delivered movement: comparing IV with [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/) shows the premium the market charges over what has actually occurred; a wide gap in either direction is information about hedging demand or complacency.

## Implied Volatility vs related concepts

- **Realized Volatility** (https://www.luxalgo.com/library/concept/realized-volatility/): Realized volatility is measured from actual past returns; implied volatility is extracted from option prices and looks forward. The two co-move but routinely disagree, and the gap between them is itself a studied quantity.
- **VIX** (https://www.luxalgo.com/library/concept/vix/): The VIX is one standardized, published index of implied volatility: roughly 30-day IV for the S&P 500 computed from a strip of SPX options. Implied volatility is the general quantity that exists per option, strike, and expiry on any optionable market.
- **Volatility Percentile/rank** (https://www.luxalgo.com/library/concept/volatility-percentile-rank/): The percentile and rank technique applies to any volatility series, including ATR or realized volatility on markets without options. IV rank and IV percentile are the same normalization applied specifically to implied volatility.

## FAQ

### Is high implied volatility bullish or bearish?

Neither. IV prices the expected size of movement, not its direction. In equity indices high IV usually accompanies falling prices because put demand rises in selloffs, but that is a tendency of those markets, not a law. Elevated IV mostly says the market expects large moves and options are expensive relative to calm periods.

### What is a good IV rank for selling options?

There is no threshold with a guarantee behind it. A common heuristic treats rank above 50 as elevated, but rank depends entirely on the past year's range: after a huge spike, ordinary readings look artificially low. Cross-check the percentile, the event calendar, and realized volatility before concluding that premium is genuinely rich.

### Can I use implied volatility on markets without options?

Not directly, since IV is extracted from option prices. Traders substitute realized measures such as ATR or close-to-close volatility run through the same rank or percentile normalization, or watch a related market's IV, such as an equity index's, as a proxy for the broader risk regime. Price-based synthetic estimates fill the same role.

## Implementations in the Library

- Implied Volatility (LuxAlgo): https://www.luxalgo.com/library/indicator/implied-volatility/

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/implied-volatility/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/