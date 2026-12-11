# Liquidity Sweep

Also known as: grab, purge, stop hunt, stop run, raid → reversal sequence.
A Smart Money Concepts / ICT concept (Liquidity concepts) in the LuxAlgo Library, with 27 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Liquidity Sweep?

A liquidity sweep is a run through a level where resting orders cluster: the stop-losses and breakout entries sitting just beyond an obvious high or low. When price trades through the level, fills those orders, and then fails to hold beyond it, Smart Money Concepts / ICT traders say the level was swept: the move is read as a collection of [buy-side liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/) or [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/) rather than the start of a trend.

The classic anatomy is a wick through a prior swing high or low (or through [equal highs or lows](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/), the most visible [liquidity pools](https://www.luxalgo.com/library/concept/liquidity-pool/)), followed by a close back inside the old range. The vocabulary varies more than the event: grab, purge, raid, stop run, and stop hunt all describe the same footprint. Definitions are contested at the edges. Some traders require the close back inside on the sweeping candle itself, while others accept any tag-and-reject that resolves within a few bars.

The concept matters because it inverts the breakout playbook. Where classical technical analysis reads a push through resistance as strength, the sweep reading asks whether the push was accepted or rejected, and treats a swift rejection as evidence the other side has taken control. Many SMC reversal models begin with a sweep of a significant level, and the presence or absence of follow-through after the break is the tell traders use to judge which side is trapped.

## How to identify a liquidity sweep

A sweep is defined by what happens after the level breaks, so identification is a two-part check: the run, then the failure.

1. Mark where liquidity rests: prior swing highs and lows, equal highs/lows, and session or prior-day extremes. These are the levels stop orders accumulate behind.
2. Watch for price to trade through one of those levels, often quickly, and often on a wick rather than a sustained advance.
3. Require the failure: price closes back inside the prior range instead of holding beyond the level. A close that holds beyond it, with continuation, is a breakout, not a sweep.
4. Look for confirmation on the reversal side ([displacement](https://www.luxalgo.com/library/concept/displacement/) away from the swept level or a [change of character](https://www.luxalgo.com/library/concept/change-of-character/) on a lower timeframe) before treating the sweep as tradable evidence.

## How traders use it

- As reversal context: many SMC reversal models begin with a sweep of a meaningful pool followed by a structure shift, with entries taken on the retrace into a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) or [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) left behind by the reversal leg.
- As a breakout filter: before chasing a break of a watched level, waiting for a close beyond it (or a retest that holds) screens out many sweeps. The trade-off is real: the filter costs entry price on genuine breakouts in exchange for skipping the traps.
- For stop placement: the reversal thesis is invalidated if price trades back through the swept extreme, so stops go beyond the sweep's wick, where the exit line is unambiguous, rather than inside the range where ordinary rotation reaches.
- As a session-timing anchor: sweeps of [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) (the Asian range, London or New York session highs and lows) are the opening move of several time-based models, which look for the sweep in one window and the true move in the next.

## Liquidity sweep vs similar concepts

- **Swing Failure Pattern** (https://www.luxalgo.com/library/concept/swing-failure-pattern/): An SFP is the same event codified as a candle pattern: wick beyond a prior swing, close back inside. "Liquidity sweep" names the mechanism (stops were collected), while "SFP" names the printed evidence. Most SFPs qualify as sweeps, but sweep is the broader term: it doesn't require the failure to complete within one or two candles.
- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): The classical-TA name for the same disappointment. "False breakout" describes the outcome (the break didn't hold), while "sweep" asserts a reading of intent: the level was the target of the move, not an obstacle in its way. Same chart event, different explanatory frame.
- **Inducement** (https://www.luxalgo.com/library/concept/inducement/): Inducement is the bait (a minor, engineered-looking pocket of liquidity left inside a price leg), while the sweep is the act of running a pool. In common usage, inducement is what gets swept before price reaches the level the trader actually cares about.
- **Break of Structure** (https://www.luxalgo.com/library/concept/break-of-structure/): Opposite conclusions from the same level. A break of structure is acceptance: price closes through a swing and follows through, confirming the trend. A sweep is rejection: price trades through and fails. Until the close and the follow-through print, the two are indistinguishable, which is why sweep traders wait.

## FAQ

### Is a liquidity sweep the same as a stop hunt?

Mechanically, yes: both describe price running a level where stop orders cluster and then reversing. "Stop hunt" implies someone deliberately targeted those orders, an intent no chart can prove. "Liquidity sweep" is the more neutral Smart Money Concepts term for the same footprint, and the trade logic is identical either way: the level broke, the break failed, one side is trapped.

### Do liquidity sweeps always lead to reversals?

No. Plenty of runs through a high or low keep going; that is simply a breakout, and you only know which one printed after the close and the follow-through. This is why most SMC models treat the sweep as context rather than a trigger, and require a structure shift or displacement before entering against the swept side.

### What confirms a liquidity sweep?

The common standard is a trade through the level followed by a close back inside the prior range. Stricter readings also want displacement away from the swept level or a shift in lower-timeframe structure. Definitions genuinely vary (some traders count any wick-through), so it is worth knowing which version a given model or tool uses before comparing signals.

### What is the difference between a buy-side and a sell-side sweep?

Buy-side liquidity sits above highs (buy stops and breakout orders), so a buy-side sweep is a run above a high, often read as context for shorts. Sell-side liquidity sits below lows, so a sell-side sweep runs a low and frames longs. The naming follows the orders being filled, not the direction traders then trade.

### What timeframes do liquidity sweeps work on?

The mechanic is fractal, appearing from one-minute charts to weeklies, but sweeps of levels many participants can see, like prior-day extremes or session and weekly highs and lows, are typically given more weight than sweeps of minor intraday swings. Many intraday models pair a lower-timeframe entry with a higher-timeframe swept level for exactly that reason.

## Implementations in the Library

- Liquidity Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-sweeps/
- FVG + Liquidity Sweep + CISD (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-liquidity-sweep-cisd/
- Pure Price Action Liquidity Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-liquidity-sweeps/
- Session Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweeps/
- Sweeps & IFVGs (LuxAlgo): https://www.luxalgo.com/library/indicator/sweeps-ifvgs/
- ICT Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-concepts/
- HTF Sweep Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-sweep-signals/
- Sweep Volume Index (LuxAlgo): https://www.luxalgo.com/library/indicator/sweep-volume-index/
- Price Action Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-price-action-concepts/
- LuxAlgo - Screener (PAC) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-screener-pac/
- POC Sweep Reclaim (LuxAlgo): https://www.luxalgo.com/library/indicator/poc-sweep-reclaim/
- 3-Step Institutional Trap (LuxAlgo): https://www.luxalgo.com/library/indicator/3-step-institutional-trap/
- CRT Sweep & Setup Highlighter (LuxAlgo): https://www.luxalgo.com/library/indicator/crt-sweep-setup-highlighter/
- Rubber Band Liquidity Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/rubber-band-liquidity-signals/
- Session Sweep & iFVG RR (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweep-ifvg-rr/
- MSS Sweep Fib Retrace (LuxAlgo): https://www.luxalgo.com/library/indicator/mss-sweep-fib-retrace/
- Swing Failure Pattern (SFP) (LuxAlgo): https://www.luxalgo.com/library/indicator/swing-failure-pattern-sfp/
- Market Structure with Inducements & Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-with-inducements-sweeps/
- Pure Price Action ICT Tools (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-ict-tools/
- CHoCH Sweep (LuxAlgo): https://www.luxalgo.com/library/indicator/choch-sweep/
- Displacement Sweep Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/displacement-sweep-reversal/
- EQH/EQL FVG Breakouts (LuxAlgo): https://www.luxalgo.com/library/indicator/eqh-eql-fvg-breakouts/

## Related concepts

- Liquidity Pool: https://www.luxalgo.com/library/concept/liquidity-pool/
- Session Liquidity: https://www.luxalgo.com/library/concept/session-liquidity/
- Buy-side Liquidity: https://www.luxalgo.com/library/concept/buy-side-liquidity/
- Sell-side Liquidity: https://www.luxalgo.com/library/concept/sell-side-liquidity/
- Inducement: https://www.luxalgo.com/library/concept/inducement/
- Equal Highs/lows As Liquidity: https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/
- Trendline Liquidity: https://www.luxalgo.com/library/concept/trendline-liquidity/
- Judas Swing: https://www.luxalgo.com/library/concept/judas-swing/
- Low-resistance vs High-resistance Liquidity Runs: https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/
- Draw on Liquidity: https://www.luxalgo.com/library/concept/draw-on-liquidity/

---

Source: https://www.luxalgo.com/library/concept/liquidity-sweep/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/