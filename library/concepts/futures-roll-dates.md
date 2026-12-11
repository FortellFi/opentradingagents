# Futures Roll Dates

A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Futures Roll Dates?

Futures roll dates are the periods when trading activity migrates from an expiring futures contract to the next one out on the curve. Holders who want continuous exposure close the front contract and open the next, so volume and [open interest](https://www.luxalgo.com/library/concept/open-interest/) cross over from old to new in a recognizable window. Equity index futures roll quarterly, with the bulk of activity in the week or so before the third-Friday expiration; most physical commodity and energy contracts roll monthly, with timing shaped by first-notice and last-trading days that position holders must respect.

Rolls matter for three distinct reasons. First, liquidity: during the roll window two contracts share the flow, and after it the old front month thins quickly, so anyone trading the wrong contract faces wider spreads. Second, data: continuous chart series must splice contracts together, and because consecutive contracts trade at different prices, unadjusted splices create artificial gaps while back-adjusted series shift historical price levels. Third, economics: the price difference paid or received when rolling reflects the curve, so persistent contango or backwardation turns rolling into a recurring cost or yield that separates a futures holder's return from the spot price path.

The roll is also an information event. Roll-period spread pricing in index futures reflects funding and dividend expectations, related to the [fair value basis](https://www.luxalgo.com/library/concept/es-fair-value-basis/), and unusual roll behavior in commodities can signal storage stress or delivery-market tightness. Position data such as [COT reports](https://www.luxalgo.com/library/concept/cot-analysis/) also gets noisier around rolls as positions are rewritten into the new month.

## How to Spot the Roll on Your Charts

The migration is visible in volume and open interest if you plot both contracts:

1. Pull up the front contract and the next contract side by side in the roll window (for US equity index futures, roughly the week before the third Friday of March, June, September, and December).
2. Watch daily volume: the day the next contract out-trades the expiring one is the conventional marker that the roll has effectively happened.
3. Confirm with open interest, which falls in the expiring contract and builds in the new one as positions migrate rather than merely day-trade.
4. For physical commodities, check first-notice and last-trading dates; open interest in the front month typically collapses ahead of first notice as non-delivering holders exit.
5. On continuous charts, verify how your data vendor rolls and adjusts; a 'gap' printed on a roll date may be a splice artifact rather than a market move.

## How traders use it

- Active traders switch their working contract as soon as volume leadership passes to the new month, because execution quality in the abandoned front month deteriorates within days.
- Backtesters treat roll handling as a first-order decision: unadjusted continuous series inject phantom gaps into signals, while back-adjusted series distort long-history percentage returns, so the adjustment method must match the strategy's logic.
- Position traders in commodities budget for roll cost explicitly, since rolling long positions in a contango market bleeds return month after month regardless of the spot trend, a central input to [curve position](https://www.luxalgo.com/library/concept/curve-position/) analysis.
- Spread traders trade the roll itself, taking calendar-spread positions in the roll window when index roll pricing or commodity storage economics look mispriced.
- Chart readers annotate roll dates so that gaps, volume surges, and open-interest swings in the roll window are not misread as breakout conviction or capitulation.

## Futures Roll Dates vs Related Concepts

- **Expiration Effects** (https://www.luxalgo.com/library/concept/expiration-effects/): Expiration is the terminal event; the roll is the migration beforehand. Roll flow is about maintaining exposure via calendar spreads, while expiration effects concern hedge unwinds and settlement mechanics on the date itself.
- **Futures Basis** (https://www.luxalgo.com/library/concept/futures-basis/): Basis is the futures-minus-spot price gap at any moment. Roll dates are when holders actually pay or receive the spread between contracts, converting the curve's shape into realized cost or yield.
- **Curve Position** (https://www.luxalgo.com/library/concept/curve-position/): Curve analysis studies the whole term structure of contract prices. Roll dates are the recurring calendar events where positions step along that curve, and where its slope becomes a cash flow.

## FAQ

### When exactly do equity index futures roll?

US equity index futures expire on the third Friday of March, June, September, and December, and most volume migrates to the next contract during the preceding week or so. The commonly watched marker is the day the new contract's volume overtakes the old one's.

### Why does my continuous futures chart show a gap on the roll date?

Consecutive contracts trade at different prices, so splicing them without adjustment prints an artificial gap. Back-adjusted series remove the gap but shift historical price levels, which is why old price levels on adjusted charts may not match what actually traded.

### What is roll yield?

It is the return component that comes from rolling positions along a sloped curve: rolling longs in backwardation tends to add return, while rolling longs in contango tends to cost. Over long horizons it can matter as much as the spot price trend.

### Do roll dates affect price direction?

Mostly they affect liquidity, spreads, and data rather than direction. The heavy flow is largely two-sided calendar-spread trading, so directional signals generated purely from roll-window volume or open-interest swings tend to be unreliable.

## Implementations in the Library

- Futures Roll Dates (LuxAlgo): https://www.luxalgo.com/library/indicator/futures-roll-dates/

## Related concepts

- Trading Sessions: https://www.luxalgo.com/library/concept/trading-sessions/
- Intraday Time-of-day Effects: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/
- Session High/low Statistics: https://www.luxalgo.com/library/concept/session-high-low-statistics/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- RTH vs ETH: https://www.luxalgo.com/library/concept/rth-vs-eth/
- Expiration Effects: https://www.luxalgo.com/library/concept/expiration-effects/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/futures-roll-dates/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/