# Trading Sessions

Also known as: Sydney/Tokyo/London/New York, overlaps.
A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 10 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Trading Sessions?

Trading sessions are the recurring daily windows when each major financial center is active: Sydney and Tokyo through the Asian hours, London through the European morning and afternoon, New York through the US day. In 24-hour markets like forex and futures, the calendar day is really a relay of these regional sessions, and charts commonly shade them as boxes so the trader can see at a glance which regional desks are active.

Sessions matter because liquidity and volatility are not distributed evenly around the clock. The Asian hours tend to be quieter and rangebound for most non-yen pairs, London frequently sets one extreme of the day's range, and the London-New York overlap is typically the most liquid stretch of the day. Equities and index futures add their own split between the cash session and overnight trade ([RTH vs ETH](https://www.luxalgo.com/library/concept/rth-vs-eth/)). Boundaries are conventions, not rules: exact times vary by source and shift with daylight saving.

For a trader the session map is baseline context: the same breakout signal means something different in a thin Asian lunch hour than five minutes after the New York open. Session opens concentrate order flow, session extremes become reference levels, and time-based frameworks such as ICT [killzones](https://www.luxalgo.com/library/concept/killzones/) are refinements of this one idea. All of it describes statistical tendencies with plenty of exceptions, not a schedule the market must obey.

## How to read Trading Sessions on a chart

Most platforms offer session shading; the real work is choosing sensible boundaries and tracking what each window leaves behind.

1. Fix your conventions. A common FX reading runs Tokyo through the Asian morning, London from around 08:00 UK time, and New York from around 08:00 ET, with the US equity cash session at 09:30 to 16:00 ET. Sources differ, so pick one definition and keep it consistent.
2. Shade each session and note the overlaps. The London-New York overlap is the one most traders isolate, since both centers are trading at once.
3. Track each session's open, high, and low as it completes. The Asian range, the London extreme, and the New York open all become reference levels for later windows; how often those extremes get revisited is its own field of study ([session high/low statistics](https://www.luxalgo.com/library/concept/session-high-low-statistics/)).
4. Watch the handoffs. Volume and range typically expand into the London and New York opens and fade through the New York afternoon into the Sydney open, and daylight saving moves the overlaps twice a year.

## How traders use it

- As a time filter: many intraday strategies only take signals inside chosen windows, for example the London-New York overlap, on the logic that liquidity is deepest and moves carry follow-through there; ICT killzones are a formalized version of this filter.
- As a source of levels: the Asian session range is a classic reference for London traders, who look for either a clean breakout or a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of its extremes that reverses, and prior session highs and lows are watched as [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) that later windows often gravitate toward.
- As a volatility model: stops, targets, and position sizes tuned to session-specific volatility rather than a single daily average, since a range measure taken across all hours blends quiet Asian trade with the New York open. [Intraday time-of-day effects](https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/) quantify these patterns.
- As anchors for indicators: [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/) resets at each session open, and session-anchored opens, midpoints, and volume profiles frame where value is being built within the current window.

## Trading Sessions vs related concepts

- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones are ICT's narrower sub-windows inside the sessions, such as the first hours of London and New York, chosen for setup frequency. Session boxes describe the whole regional day; killzones deliberately exclude most of it.
- **RTH vs ETH** (https://www.luxalgo.com/library/concept/rth-vs-eth/): RTH vs ETH is the exchange-market version of the same idea: one venue's official cash hours against everything traded around them. Trading sessions describe the global relay of financial centers across a 24-hour day.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): The opening range is a level structure built in the first minutes after one specific open. Sessions are the schedule itself, and each session open can host its own opening range.
- **Session Open/close Behaviors** (https://www.luxalgo.com/library/concept/session-open-close-behaviors/): That concept covers recurring patterns at the boundaries themselves: gaps, opening drives, and closing rotations. This page covers the windows: when sessions run, how they overlap, and what that implies for liquidity.

## FAQ

### What are the four main forex trading sessions?

Sydney, Tokyo, London, and New York, usually grouped into three blocks: Asian, European, and North American. Sydney opens the trading week, Tokyo anchors the Asian hours, London is the largest FX center, and New York closes the day. Exact start and end times differ by source and move with daylight saving, so treat published tables as conventions rather than official facts.

### Which trading session is the most volatile?

For most major pairs, activity peaks during London hours and especially the London-New York overlap, when both centers trade at once. But it depends on the instrument: yen pairs are livelier in Tokyo, and single stocks concentrate volatility around their home exchange's open and close. On any given day, news can make a normally quiet session the most volatile one.

### Do trading sessions matter in crypto?

Crypto trades around the clock, but participation still clusters: activity and volatility tend to rise during US and European hours and thin out over weekends and the late Asian night. Many crypto traders keep the traditional session map, anchor a daily open at 00:00 UTC, and treat weekend moves with extra caution because thinner order books can exaggerate them.

### Why do session overlap times change during the year?

Daylight saving. The US and UK shift clocks on different dates in spring and autumn, and Japan does not observe DST at all, so the relative alignment of Tokyo, London, and New York changes twice a year, with a few misaligned transition weeks. Sessions drawn at fixed UTC times will drift against the actual financial-center hours.

### What is the Asian range strategy?

It marks the high and low of the Asian session and trades the London reaction to them, in two flavors: a breakout in the direction of the London move, or a fade after London sweeps one extreme and reverses. Both lean on the tendency of the London open to set direction, and that tendency fails often enough that risk must be defined in advance.

## Implementations in the Library

- Sessions (LuxAlgo): https://www.luxalgo.com/library/indicator/sessions/
- Session Streaks (LuxAlgo): https://www.luxalgo.com/library/indicator/session-streaks/
- ICT Killzones (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-killzones/
- FVG Sessions (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-sessions/
- Session Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweeps/
- DR/IDR Candles (LuxAlgo): https://www.luxalgo.com/library/indicator/dr-idr-candles/
- Session Gap Fill (LuxAlgo): https://www.luxalgo.com/library/indicator/session-gap-fill/
- Session Levels Predictor (LuxAlgo): https://www.luxalgo.com/library/indicator/session-levels-predictor/
- Session Volume Moving Average (LuxAlgo): https://www.luxalgo.com/library/indicator/session-volume-moving-average/
- Asia Sweep Reversals (LuxAlgo): https://www.luxalgo.com/library/indicator/asia-sweep-reversals/

## Related concepts

- Intraday Time-of-day Effects: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/
- Session High/low Statistics: https://www.luxalgo.com/library/concept/session-high-low-statistics/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- RTH vs ETH: https://www.luxalgo.com/library/concept/rth-vs-eth/
- Futures Roll Dates: https://www.luxalgo.com/library/concept/futures-roll-dates/
- Expiration Effects: https://www.luxalgo.com/library/concept/expiration-effects/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/trading-sessions/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/