# NRTR

Also known as: Nick Rypock trailing reverse.
A Trend concept (Trend-following systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is NRTR?

NRTR (Nick Rypock Trailing Reverse) is a trailing stop-and-reverse line developed by Konstantin Kopyrkin and published in 2001. In an up state the line sits a fixed deviation below the highest price reached since the trend began, expressed as a percentage in the original version or an [ATR](https://www.luxalgo.com/library/concept/atr/) multiple in later variants, and it only ratchets upward. In a down state it sits the same deviation above the lowest price and only ratchets down. When price crosses the line, the state reverses and the line flips to the other side of the market.

The defining trait is the constant offset. Unlike [Parabolic SAR](https://www.luxalgo.com/library/concept/parabolic-sar/), which tightens as its acceleration factor grows, NRTR keeps the same distance from the trend extreme throughout, so it tolerates pullbacks of the same size at any stage of a trend and sits flat while price chops sideways inside the band rather than creeping toward it.

The flat-in-chop property deserves its own sentence, because it is the design's quiet advantage: the line is anchored to the trend's extreme, not to current price, so when no new extreme prints the line simply does not move. A sideways market therefore drifts inside a stationary band instead of being stalked by a tightening stop, and the only way out is a genuine crossing of the fixed deviation. The offset is the entire personality: percentage versions keep a constant proportional tolerance, ATR versions retune that tolerance as volatility regimes shift, and both express one decision, how much adverse movement disqualifies the trend.

The design's descendants dominate its modern usage. KivancOzbilgic's Optimized Trend Tracker wraps NRTR-style trailing logic around a smoothed baseline with a tuned offset, plus a band variant, and range-filter constructions apply kindred fixed-tolerance state logic to smoothed price. Deployment follows the family pattern: the line's side is a regime call, the line itself is a trailing exit, and the calibration trade-off is eternal, offsets too tight whipsaw in normal noise while offsets too wide donate large fractions of every trend back. A [regime filter](https://www.luxalgo.com/library/concept/trend-regime-label/) in front of the flips remains the standard chop defense.

## How to identify NRTR

One offset, one ratchet, one flip rule: the whole indicator is three sentences of logic.

1. Choose the deviation: a percentage of price in the original form, or an ATR multiple in volatility-adaptive variants.
2. In the up state, plot the line at the highest price since the trend began minus the deviation, never letting it fall.
3. In the down state, plot it at the lowest price plus the deviation, never letting it rise.
4. Flip states when price crosses the line, the crossing being simultaneously the old trend's exit and the new one's entry in stop-and-reverse use.
5. Read the two outputs separately: the line's side is the regime, the line's level is the trailing risk point.

## How traders use it

- As an always-in [stop-and-reverse](https://www.luxalgo.com/library/concept/stop-and-reverse/) system: long above the line, short below it, with every cross both closing the old position and opening the new one.
- As a plain trailing stop for discretionary positions, sized by the percentage or ATR offset rather than by chart structure.
- As a trend filter: the line's side, not its crosses, gates which direction faster entry signals may be taken.
- In descendant form: optimized-tracker variants trail the offset around a smoothed baseline instead of raw extremes, trading some of the ratchet's purity for steadier behavior in noise.
- Stacked by timeframe: a higher-timeframe NRTR supplies the permitted direction while a faster one, or another entry tool, times execution inside that permission.

## NRTR vs related trailing regimes

- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Supertrend recomputes its band from each bar's median price and ATR, so the line tracks price continuously; NRTR anchors to the trend's extreme and moves only on new extremes. Supertrend follows the market around the room, NRTR stands still until progress or failure actually happens.
- **Parabolic SAR** (https://www.luxalgo.com/library/concept/parabolic-sar/): SAR's acceleration factor tightens the stop as the trend ages, guaranteeing an eventual exit and punishing long consolidations; NRTR's constant offset grants the same tolerance forever. SAR encodes impatience by design, NRTR encodes patience, and which wins depends on how trends end in your market.
- **EMA** (https://www.luxalgo.com/library/concept/ema/): An EMA is a continuous baseline that bends through every fluctuation and never holds a state; NRTR is a stateful ratchet that ignores everything except new extremes and crossings. The average grades the trend continuously, the trail adjudicates it binarily, and the two roles pair rather than compete.

## FAQ

### What does NRTR stand for?

Nick Rypock Trailing Reverse. Konstantin Kopyrkin published the indicator in 2001, and the pseudonym 'Nick Rypock' is a play on his own surname. The 'trailing reverse' part is literal: the line trails the trend's extreme price at a fixed deviation and reverses to the opposite side of price when crossed.

### How is NRTR different from Parabolic SAR?

Both are stop-and-reverse trailers, but Parabolic SAR accelerates toward price the longer a trend runs, forcing an eventual exit, while NRTR holds a constant percentage or ATR offset from the trend's extreme. NRTR therefore gives a trend the same room throughout its life and tends to stay still during sideways stretches instead of tightening into them.

### Should the offset be a percentage or an ATR multiple?

The percentage version is the original and keeps a constant proportional tolerance, simple and stable on one instrument; the ATR version retunes the tolerance as volatility shifts, so the same setting survives regime changes and travels across symbols. The trade is predictability against adaptivity. Whichever unit you pick, the offset is the system's only real parameter, and it deserves the calibration attention that implies.

### What is the Optimized Trend Tracker?

KivancOzbilgic's widely used descendant: NRTR-style trailing logic applied around a smoothed moving-average baseline rather than raw price extremes, with the offset tuned for the instrument, plus a band variant that frames the trail as a zone. Smoothing the anchor steadies the state in noise at the cost of a little lag, which is the direction most modern refinements of the ratchet idea have taken.

### Why does NRTR stay flat during ranges?

Because its anchor is the trend's extreme, not the current bar. The line only moves when a new extreme prints; a range by definition prints none, so the line waits motionless at its last level while price rotates inside the band. That stillness is the design's advantage over price-following trails, and its residual weakness is the range wide enough to cross the band itself, which flips the state on rotation rather than trend.

### Does NRTR repaint?

No. The line is a causal ratchet over confirmed prices: each value derives from the running extreme and the fixed offset, history never redraws, and the current bar's value settles at its close like any live indicator. Its honest costs are the family's usual ones, whipsaw when the offset is tight for the regime, giveback when it is wide, and flip clusters when a range's width happens to match the band.

## Implementations in the Library

- NRTR (LuxAlgo): https://www.luxalgo.com/library/indicator/nrtr/

## Related concepts

- Supertrend: https://www.luxalgo.com/library/concept/supertrend/
- Parabolic SAR: https://www.luxalgo.com/library/concept/parabolic-sar/
- Chandelier Stop: https://www.luxalgo.com/library/concept/chandelier-stop/
- Donchian Trend Rules: https://www.luxalgo.com/library/concept/donchian-trend-rules/
- ATR Trailing Regime: https://www.luxalgo.com/library/concept/atr-trailing-regime/
- Gann HiLo Activator: https://www.luxalgo.com/library/concept/gann-hilo-activator/
- Alligator: https://www.luxalgo.com/library/concept/alligator/
- Chande Kroll Stop: https://www.luxalgo.com/library/concept/chande-kroll-stop/
- Halftrend: https://www.luxalgo.com/library/concept/halftrend/
- Trend Magic: https://www.luxalgo.com/library/concept/trend-magic/

---

Source: https://www.luxalgo.com/library/concept/nrtr/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/