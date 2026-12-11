# Prior Period Levels

Also known as: PDH/PDL, prior week/month H/L, prior close, settlement.
A Support/Resistance & Levels concept (Anchored/reference levels) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Prior Period Levels?

Prior period levels are the high, low, and close of a completed period, the previous day, week, month, quarter, or year, projected forward onto the current chart as horizontal references. The best known are the prior day high and low (PDH and PDL), with PWH/PWL for the prior week and equivalents up the calendar; on futures, the prior settlement joins the set as the official mark. Because the inputs are fixed facts of a finished period, the levels are objective: any two traders using the same session convention plot identical lines.

Two schools lean on them for different reasons. Classical technicians treat them as natural [support](https://www.luxalgo.com/library/concept/support-level/) and [resistance](https://www.luxalgo.com/library/concept/resistance-level/): yesterday's high is where sellers last won, so it is the first place today's strength gets audited. Liquidity-based frameworks, including smart money approaches, read the same prices as order magnets: stops from shorts stack above the prior high as [buy-side liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/), stops from longs rest below the prior low as [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/), and in that reading price seeks those pools before revealing its real direction.

They matter because they are watched at scale. A discretionary scalper, a systematic desk, and the journalist recapping the session all reference the same prior day high, and that shared attention concentrates orders around the level, making it a focal point where reactions are often visible. None of this guarantees a bounce or a break on the touch: prior levels are best read as decision points that force the market to show its hand.

## How to read prior period levels

Plotting is mechanical; the judgment lies in the session convention you choose and in how price behaves on arrival.

1. Fix the data convention first. On futures and equities, [RTH versus ETH](https://www.luxalgo.com/library/concept/rth-vs-eth/) changes where the prior high and low sit; on 24-hour markets the daily close depends on the platform's day boundary (midnight UTC, New York 5 pm, or exchange-specific).
2. Use completed periods only: yesterday's finished candle, last week's finished bar. Today's developing high and low become prior levels only once the period closes.
3. Project the high, low, and close (plus settlement on futures) forward as horizontal rays, keeping daily, weekly, and monthly sets visually distinct so higher-timeframe levels stand out.
4. Read the first interaction: sharp rejection keeps the level acting as S/R, a probe through it that closes back inside marks a sweep, and a firm close beyond it with follow-through reads as acceptance into new territory.

## How traders use it

- As a daily bias frame: opening inside yesterday's range suggests two-way rotation between PDH and PDL, while opening or accepting outside it puts the session in breakout territory and shifts attention to continuation versus a failed-break snap-back.
- As sweep-and-reversal setups: a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of the prior day low that quickly reclaims the level is a classic long trigger, the same structure traded as [Turtle Soup](https://www.luxalgo.com/library/concept/turtle-soup/) or a swing failure, on the logic that the push below collected sell stops without finding real supply.
- As targets: traders positioned from lower levels commonly project the prior day or prior week high as the draw, taking profit into the expected pool of orders rather than hoping price passes through it.
- As gap context: the prior close anchors the day's opening gap, and [gap-fill](https://www.luxalgo.com/library/concept/gap-fill/) behavior, whether price returns to the prior close or runs away from it, is itself a tell about the session type.

## Prior Period Levels vs related references

- **Period Opens** (https://www.luxalgo.com/library/concept/period-opens/): Period opens mark where the day, week, or month began rather than the extremes of the finished one. Open-anchored frameworks judge premium versus discount around that price; prior highs and lows mark the liquidity at the range edges.
- **Overnight & ETH Levels** (https://www.luxalgo.com/library/concept/overnight-and-eth-levels/): Overnight and ETH levels are carved out of the extended-hours slice of trading, so they depend on splitting the day into sessions; prior period levels summarize the whole completed period under whichever session convention the chart uses.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): The opening range forms during the first minutes of today's session, so it is current-period information; prior period levels are inherited from finished periods and sit on the chart before the open.
- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Floor pivots are computed from the prior period's high, low, and close rather than being those prices themselves: a derived ladder of P, R1-R3, and S1-S3 versus the raw untouched levels.

## FAQ

### What do PDH and PDL mean in trading?

PDH and PDL stand for prior day high and prior day low, the extreme prices printed during the previous completed trading day. Projected onto today's chart as horizontal levels, they serve as support and resistance references, as breakout triggers, and, in liquidity-based frameworks, as the places where the largest clusters of resting stop orders are assumed to sit.

### Why does price often react at the prior day's high or low?

Because attention and orders concentrate there. The levels are objective, published everywhere, and identical on every platform, so limit orders, stops, and alerts stack around them. A reaction is common but never guaranteed: strong trend days run straight through prior extremes, which is why experienced traders read the behavior at the level rather than assume an outcome.

### Do prior day levels work on crypto and other 24-hour markets?

They are used heavily, but the day boundary becomes a convention rather than an exchange bell. Midnight UTC is the most common daily close for crypto, while some traders align to the New York close to match legacy markets. Whichever boundary you pick, keep it consistent: PDH and PDL move when the boundary moves.

### What is the difference between the prior close and the settlement price?

On stocks, the prior close is simply the last auction print of the day. On futures, settlement is an official price the exchange calculates, often from a closing-window average, and uses to mark positions. Settlement can differ from the last trade, and many futures traders treat it, not the final tick, as the reference for gaps and daily bias.

### Which prior period levels matter most?

There is no fixed ranking, but the common heuristic is that longer periods carry more weight: a prior month extreme is anchored to by more participants than a prior day high, so it is treated as the more significant reference. Intraday traders typically work daily and weekly sets continuously and consult monthly or yearly levels when price approaches them.

## Implementations in the Library

- Previous Highs & Lows (LuxAlgo): https://www.luxalgo.com/library/indicator/previous-highs-lows/
- HTF Candle Projections (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-candle-projections/
- Breakout Detector (Previous MTF High Low Levels) (LuxAlgo): https://www.luxalgo.com/library/indicator/breakout-detector-previous-mtf-high-low-levels/

## Related concepts

- All-time & 52-week Extremes: https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/
- Period Opens: https://www.luxalgo.com/library/concept/period-opens/
- Monday Range: https://www.luxalgo.com/library/concept/monday-range/
- Overnight & ETH Levels: https://www.luxalgo.com/library/concept/overnight-and-eth-levels/
- Anchored VWAP As Level: https://www.luxalgo.com/library/concept/anchored-vwap-as-level/
- Naked POC As Level: https://www.luxalgo.com/library/concept/naked-poc-as-level/
- Max Pain Level: https://www.luxalgo.com/library/concept/max-pain-level/
- Option Strike Walls: https://www.luxalgo.com/library/concept/option-strike-walls/
- Wickless Candle Levels: https://www.luxalgo.com/library/concept/wickless-candle-levels/

---

Source: https://www.luxalgo.com/library/concept/prior-period-levels/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/