# Expiration Effects

Also known as: OpEx week, triple/quad witching, VIX expiry.
A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Expiration Effects?

Expiration effects are the recurring price and volume behaviors that surround the scheduled expiration of derivatives. The main dates traders track are monthly equity option expiration (OpEx, the third Friday in US markets), the quarterly dates when index futures, index options, and stock options expire together (called triple or quadruple witching), and VIX expiry, which settles on a Wednesday tied to the following month's option cycle. The week containing these dates, often just called OpEx week, has its own folklore and its own measurable flow mechanics.

The mechanics come from hedging. Dealers who are short or long options hedge with the underlying, and as expiration approaches those hedges concentrate around strikes with large open interest. This can produce pinning, the tendency for a stock or index to gravitate toward a heavily traded strike into the close of expiration day, and it links expiration behavior directly to [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) and to strike-level analysis such as [max pain](https://www.luxalgo.com/library/concept/max-pain/). After expiry, hedges tied to the expiring contracts are unwound or rolled, which is why the days following large expirations sometimes see freer, more directional movement.

The honest caveats: expiration effects are tendencies, not schedules for direction. Pinning is real but modest in academic studies, post-OpEx drift patterns vary by regime, and the rise of weekly and same-day options has spread expiration flow across the calendar, diluting the significance of the monthly date. The quarterly witching days remain distinctive mainly for their enormous volume, particularly in the expiration-morning and closing auctions.

## How traders use it

- Index and stock traders note OpEx dates in advance and expect elevated volume, strike-level magnetism, and occasionally muted trends into the date, adjusting expectations for breakout trades accordingly.
- Options-aware traders map large open-interest strikes near price, using [option strike walls](https://www.luxalgo.com/library/concept/option-strike-walls/) as candidate pinning zones on expiration day and as levels where hedging flow may dampen movement.
- Some frameworks distinguish the window before expiration, where dealer hedging often suppresses range, from the window after it, where the roll-off of expiring positions can release movement; both tendencies deserve verification on current data given how much 0DTE flow has changed the landscape.
- VIX expiry is tracked separately because VIX derivatives settle on a morning print, and positioning into that settlement can affect volatility products and, indirectly, index behavior around the [VIX term structure](https://www.luxalgo.com/library/concept/vix-term-structure/).
- Volume-based signals need context in witching weeks: quarterly expirations produce some of the year's largest prints for mechanical reasons, so volume spikes on those dates should not be read as ordinary conviction.

## Expiration Effects vs Related Concepts

- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): Gamma exposure is the continuous measure of dealer hedging pressure at any time. Expiration effects are the calendar events where that positioning concentrates, resolves, and resets.
- **Max Pain** (https://www.luxalgo.com/library/concept/max-pain/): Max pain names the specific strike where expiring option holders lose the most, one popular way to guess a pinning target. Expiration effects cover the broader set of behaviors around the date, of which pinning is only one.
- **Futures Roll Dates** (https://www.luxalgo.com/library/concept/futures-roll-dates/): Rolls migrate futures positions to the next contract in the days before expiration; expiration itself settles what remains. Both happen in the same weeks but generate different flows, roll spreads versus hedge unwinds.
- **0DTE Flow Effects** (https://www.luxalgo.com/library/concept/0dte-flow-effects/): Same-day options create expiration mechanics every session in major indices. Their growth is the main reason classic monthly OpEx statistics from earlier decades need re-verification.

## FAQ

### What is triple or quadruple witching?

The quarterly dates (third Friday of March, June, September, and December in the US) when index futures, index options, and stock options expire together. The 'quadruple' name dates from when single-stock futures also traded in the US; since they ceased trading in 2020, the two terms describe the same event, and the practical signature is very heavy volume, especially in the auctions.

### Is pinning to a strike a reliable trade?

Pinning is documented but modest: prices show a tendency to close near high open-interest strikes on expiration more often than chance, yet the effect is small, competitive, and easily swamped by news. It is context, not a standalone edge.

### When does VIX expiration happen?

Standard VIX derivatives settle on a Wednesday morning, timed 30 days before the following month's standard S&P 500 option expiration, via a special opening settlement print. Positioning into that print can affect volatility markets around the date.

### Has 0DTE trading made monthly OpEx irrelevant?

Not irrelevant, but diluted. With daily expirations available on major indices, hedging flow that once concentrated on the third Friday is spread across the calendar, so older OpEx-week statistics should be re-tested on recent data before use.

## Implementations in the Library

- Expiration Effects (LuxAlgo): https://www.luxalgo.com/library/indicator/expiration-effects/

## Related concepts

- Trading Sessions: https://www.luxalgo.com/library/concept/trading-sessions/
- Intraday Time-of-day Effects: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/
- Session High/low Statistics: https://www.luxalgo.com/library/concept/session-high-low-statistics/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- RTH vs ETH: https://www.luxalgo.com/library/concept/rth-vs-eth/
- Futures Roll Dates: https://www.luxalgo.com/library/concept/futures-roll-dates/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/expiration-effects/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/