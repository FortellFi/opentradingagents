# RSI BAMM

A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is RSI BAMM?

RSI BAMM is a harmonic-trading methodology for pairing a structural reading of the [RSI](https://www.luxalgo.com/library/concept/rsi/) with a harmonic price completion, extending the earlier [BAMM](https://www.luxalgo.com/library/concept/bamm/) concept from pure price geometry into momentum. The core idea: when RSI reaches an extreme and then builds a specific two-test structure, an M shape at highs or a W shape at lows, the second, weaker test of the extreme implies that price is making its final push. That implied final leg becomes the magnet move, and the method projects its terminus with a harmonic measurement, typically a 0.886 retracement or 1.13 extension in the spirit of the [Bat®](https://www.luxalgo.com/library/concept/bat/) family.

The sequence runs in stages. First, RSI registers an initial extreme, commonly beyond 70 or under 30, establishing that momentum is stretched. Price and RSI then pull back without resolving the trend. The market makes a second push to new price extremes while RSI fails to exceed its first reading, printing the divergent second shoulder of the M or W. In this framing, that RSI failure is the trigger: it marks the start of the final price leg, and the harmonic completion projected from the price structure tells you where that leg is likely to end.

The appeal is that the two inputs answer different questions. Momentum [divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) alone says a move is tiring but not where it stops; a harmonic zone alone says where to look but not whether the arrival is exhausted. RSI BAMM requires both to line up, which reduces signal frequency in exchange for a more complete picture. It remains a discretionary framework: the RSI structure takes judgment to grade, and no alignment of the two removes the need for stops.

## How traders use it

- As a confluence requirement: practitioners take completion-zone trades only when the RSI structure has printed its divergent second test, passing on zones that price reaches while momentum is still confirming new extremes.
- As an early-warning sequence: the first RSI extreme starts the clock, letting the trader project the likely completion area well before price arrives and prepare orders, stops, and size in advance.
- For entry timing at the zone: the trigger most users wait for is the combination of price in the harmonic area and RSI rolling over from its failed second test, rather than either condition alone.
- For exit management: the method ties trade progress to RSI recrossing intermediate thresholds after entry, giving a momentum-based reason to tighten or exit that is independent of price targets.
- With honest limits: RSI can stay pinned at extremes in strong trends, printing multiple failed second tests before any reversal; the method identifies candidates for exhaustion, and position sizing has to assume some candidates fail.

## RSI BAMM vs related tools

- **BAMM** (https://www.luxalgo.com/library/concept/bamm/): Plain BAMM is defined on price alone: the break of a Bat's B point implies travel to the 0.886 completion. RSI BAMM substitutes an RSI structure for part of the price evidence, using the indicator's failed second test as the trigger for the final leg.
- **Regular divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): Ordinary divergence compares price and indicator extremes and stops there. RSI BAMM demands a particular staged RSI shape and then adds a measured price completion, so it is a full setup sequence rather than a single observation.
- **RSI failure swing** (https://www.luxalgo.com/library/concept/rsi-failure-swing/): Wilder's failure swing is defined entirely on the RSI line, with no reference to price levels. RSI BAMM's whole point is the marriage of the RSI structure to a harmonic price zone that locates the expected terminus.

## FAQ

### What does RSI BAMM stand for?

BAMM is Bat Action Magnet Move, a harmonic-trading term for an implied final leg toward a harmonic completion. RSI BAMM is the version where a structural pattern in the RSI, rather than a price-level break, signals that the magnet move is underway.

### What RSI settings does the method use?

The usual presentation uses the standard 14-period RSI with the familiar 70 and 30 extremes as the reference thresholds. The structure matters more than the exact settings, and practitioners using other parameters apply the same staged logic.

### Is RSI BAMM just divergence with extra steps?

The divergent second test is central, but the method adds sequencing (an initial extreme, a defined pullback, then the failed retest) and a projected price completion for the final leg. Those additions aim to fix the classic weakness of divergence, which is that it says tired without saying where.

### Does RSI BAMM work in strong trends?

This is its weakest environment. Persistent trends can hold RSI at extremes and generate repeated divergent tests that resolve as continuation, not reversal. The framework supplies location and a trigger, and the trade still requires invalidation beyond the completion zone.

## Implementations in the Library

- RSI BAMM (LuxAlgo): https://www.luxalgo.com/library/indicator/rsi-bamm/

## Related concepts

- Harmonic Patterns: https://www.luxalgo.com/library/concept/harmonic-patterns/
- ABCD: https://www.luxalgo.com/library/concept/abcd/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Shark: https://www.luxalgo.com/library/concept/shark/
- Cypher: https://www.luxalgo.com/library/concept/cypher/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/rsi-bamm/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/