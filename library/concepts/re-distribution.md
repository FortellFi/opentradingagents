# Re-distribution

A Market Structure concept (Range anatomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is re-distribution?

Re-distribution is a pause in an established downtrend during which larger sellers rebuild short positions or unload remaining inventory before the decline resumes. It is the bearish counterpart of [re-accumulation](https://www.luxalgo.com/library/concept/re-accumulation/): where distribution proper forms after an uptrend and ends it, re-distribution forms mid-downtrend, inside a [trading range](https://www.luxalgo.com/library/concept/trading-range/) that interrupts an ongoing [markdown](https://www.luxalgo.com/library/concept/markup-and-markdown/). The term comes from the Wyckoff tradition and asserts that the rally or sideways pause is supply being reoffered at better prices, not genuine demand returning.

The concept exists because downtrends, like uptrends, move in legs. Short covering, bargain hunting, and oversold bounces create rallies that look hopeful, and the [Wyckoff Method](https://www.luxalgo.com/library/concept/wyckoff-method/) frames the question honestly: is this pause a base forming, or a staging area for the next leg down? Re-distribution is the second answer. Behaviorally, rallies inside such ranges tend to stall at or below prior supply, volume often expands on declines and contracts on rallies, and lower highs form within the range.

Traders care because the cost of misreading the pause is asymmetric in both directions. Buying a supposed bottom that is actually re-distribution means catching a falling market; shorting a supposed re-distribution range that is actually accumulation means fighting the new trend from its worst location. The label is a working hypothesis about who is in control inside the range, and it stays provisional until the range resolves with a decisive break.

## How to identify re-distribution on a chart

Context first: the range must sit inside a downtrend that is already underway.

1. Confirm a prior markdown leg into the range; a range forming after a long advance is candidate distribution, not re-distribution.
2. Mark the boundaries from the first bounce high and reaction low, then judge behavior at the edges of the range.
3. Look for weak rallies: advances on contracting volume that stall at lower highs, with closes concentrating in the lower half of the range.
4. Watch for an [upthrust](https://www.luxalgo.com/library/concept/upthrust/), a brief poke above range resistance that fails quickly, often the bearish mirror of a spring.
5. Treat the diagnosis as confirmed when price breaks and holds below range support; until then, the bullish alternative of a developing base remains possible.

## How traders use it

- As a trend-continuation framework: traders shorting a probable re-distribution range sell strength near range resistance or the breakdown of support, with invalidation above the range high.
- As protection against premature bottom-fishing: recognizing that mid-downtrend ranges frequently resolve lower discourages buying every pause simply because the market has stopped falling.
- As a diagnostic comparison: weighing volume on rallies against declines, and tracking whether swing highs inside the range step down, builds the evidence file before committing capital.
- As a risk anchor: the range high defines where the re-distribution thesis dies, since sustained acceptance above it argues accumulation instead. Misdiagnosis is common, so position size should reflect that the label is a probability, not a fact.

## Re-distribution vs adjacent range concepts

- **Re-accumulation** (https://www.luxalgo.com/library/concept/re-accumulation/): Re-accumulation is the bullish mirror: a mid-uptrend pause before continuation higher. The two ranges can look nearly identical in price alone, which is why the [comparative diagnosis](https://www.luxalgo.com/library/concept/re-accumulation-vs-re-distribution-diagnosis/) leans on volume and behavior at the edges.
- **Wyckoff distribution schematic** (https://www.luxalgo.com/library/concept/wyckoff-distribution-schematic/): The distribution schematic describes a top after a full uptrend. Re-distribution reuses the same internal vocabulary but occurs mid-downtrend and often resolves faster, with shallower rallies.
- **Bear flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): A bear flag is the classical-charting name for a brief upward-drifting pause in a downtrend. A short, tight re-distribution range and a bear flag frequently describe the same price action in different vocabularies.

## FAQ

### How is re-distribution different from distribution?

Position in the trend. Distribution forms after an advance and ends the uptrend; re-distribution forms inside a downtrend already in progress and precedes its continuation.

### Do re-distribution ranges always break down?

No. Some ranges that look like re-distribution turn out to be accumulation, especially late in a decline. The label is probabilistic and only the resolution settles it.

### What is the strongest single clue of re-distribution?

Many practitioners weight a failed upthrust through range resistance heavily, particularly when the failure is fast and the subsequent decline expands in range and volume. Even that clue fails sometimes.

### Can a downtrend contain several re-distribution ranges?

Yes. Extended markdowns often pause repeatedly, and each pause restarts the same diagnostic question. Later ranges deserve more skepticism, because the further a decline runs, the closer it is to genuine accumulation.

## Implementations in the Library

- Re-distribution (LuxAlgo): https://www.luxalgo.com/library/indicator/re-distribution/

## Related concepts

- Trading Range: https://www.luxalgo.com/library/concept/trading-range/
- False Breakout: https://www.luxalgo.com/library/concept/false-breakout/
- Breakout-pullback-continuation: https://www.luxalgo.com/library/concept/breakout-pullback-continuation/
- Accumulation vs Distribution Ranges: https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/
- Re-accumulation: https://www.luxalgo.com/library/concept/re-accumulation/
- Parabolic Phase: https://www.luxalgo.com/library/concept/parabolic-phase/
- Deviation Above/below Range: https://www.luxalgo.com/library/concept/deviation-above-below-range/

---

Source: https://www.luxalgo.com/library/concept/re-distribution/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/