# Effort vs Result

A Wyckoff concept (Laws) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Effort vs Result?

Effort vs result is the third of Wyckoff's three laws. Volume is the effort; the price movement it produces is the result. When the two agree, a move is considered sound: expanding volume drives wide-range bars that make real progress. When they diverge, something is opposing the move: heavy volume that yields only a narrow spread or little net progress means the effort is being met by orders of similar size, often through [absorption](https://www.luxalgo.com/library/concept/absorption/).

The law applies at any scale, from a single bar to a full swing or campaign. Rising volume with shrinking upward progress into resistance reads very differently from an easy, low-effort drift higher. Wyckoff traders treat effort/result divergence as an early warning that a trend is meeting opposition, not as a standalone signal: divergences can persist, and a move can pause and then continue once the opposing orders are consumed.

Within the [Wyckoff method](https://www.luxalgo.com/library/concept/wyckoff-method/) the law works alongside supply-and-demand and cause-and-effect, and it is the one that powers the schematics' key tests. A [spring](https://www.luxalgo.com/library/concept/spring/) is an effort-result reading at a range low: the break below support on light volume with a quick recovery says the effort to sell found no supply, the bullish verdict. An [upthrust](https://www.luxalgo.com/library/concept/upthrust/) is the mirror at range highs, effort above resistance producing no upside result. Reading each schematic event as an effort-result experiment, rather than a shape, is what separates Wyckoff analysis from pattern matching.

The law's descendants and instruments are everywhere. Volume spread analysis, the bar-level taxonomy in the Tom Williams tradition, systematizes effort-result verdicts per candle; wave-level instrumentation in the [Wyckoff wave and volume studies](https://www.luxalgo.com/library/concept/wyckoff-wave-and-volume-studies/) tradition compares the volume behind each swing with the ground covered; and Library tools operationalize the read, absorption-bubble visualizations flagging heavy volume with no travel at levels, and volatility-impact studies quantifying how much result each unit of effort has been buying. The standing caveats: the law needs trustworthy volume data, and its verdicts always need location, since effort without result matters at a level and means little in the middle of nowhere.

## How to identify effort vs result divergence

The comparison is always the same pair: what was spent, what was bought.

1. Measure the effort: the bar's or swing's volume, judged against its own recent baseline rather than in absolute terms.
2. Measure the result: the spread of the bar and its net progress, or the ground a whole leg covered.
3. Compare at bar level: heavy volume with a narrow spread and little net movement is effort without result, the absorption signature.
4. Aggregate to swing level: legs needing ever more volume to cover ever less ground mark a trend meeting opposition; easy travel on modest volume marks an unopposed one.
5. Demand location before acting: the divergence means most at support, resistance, or a schematic test point, and needs confirming behavior, a failed test or structure break, to become a trade.

## How traders use it

- As a bar-level read: a high-volume bar with a narrow spread and little net progress shows effort without result, a classic sign that aggressive orders were being absorbed at that level.
- As a swing-level trend check: comparing the volume behind each leg with the ground it covers. Legs that need ever more volume to cover ever less ground warn of [trend exhaustion](https://www.luxalgo.com/library/concept/trend-exhaustion/), while low-volume pullbacks that give back little are consistent with continuation.
- Around key levels: [climactic action](https://www.luxalgo.com/library/concept/climactic-action/), a surge of effort that produces no further progress at support or resistance, is often the first event Wyckoff analysis looks for when judging whether a trend is ending.
- As the engine of schematic tests: springs, upthrusts and secondary tests are read as effort-result experiments at the range's edges, with the [accumulation schematic](https://www.luxalgo.com/library/concept/wyckoff-accumulation-schematic/) essentially a sequence of such experiments resolving one way.
- Instrumented: absorption visualizations, volatility-per-volume studies and volume-graded price action tools convert the law into per-bar and per-wave measurements, so the divergence is detected mechanically and the trader's judgment is spent on location and response.

## Effort vs result vs related Wyckoff reads

- **Absorption** (https://www.luxalgo.com/library/concept/absorption/): Absorption is the mechanism behind the divergence: passive orders consuming aggressive flow, effort disappearing into a wall. Effort-vs-result is the observable evidence of it on bars and swings; when the law flags effort without result, absorption is usually the explanation on offer.
- **Wyckoff Wave & Volume Studies** (https://www.luxalgo.com/library/concept/wyckoff-wave-and-volume-studies/): The wave studies are the law instrumented: cumulative volume per swing, compared against the distance each swing traveled. Where the bar-level read is a snapshot, the wave version audits entire legs, which is the scale campaign analysis actually cares about.
- **Spring** (https://www.luxalgo.com/library/concept/spring/): The spring is the law applied at one specific location: a probe below range support whose light volume and quick recovery certify that selling effort found no supply. It is effort-vs-result packaged as a single, tradeable event with defined invalidation.

## FAQ

### What is the law of effort vs result in Wyckoff analysis?

It is one of Wyckoff's three laws, alongside supply and demand and cause and effect. Volume is the effort, price movement is the result, and the two should agree for a move to be trusted. When heavy volume produces little price progress, or price travels far on very thin volume, the disagreement warns that the move is being opposed or is fragile, and a pause or reversal becomes more likely.

### Is an effort vs result divergence a reversal signal?

Not by itself. Divergence warns that opposition exists, and it can resolve either way: a market that absorbs heavy supply may continue higher once that supply is consumed. Wyckoff practice treats the divergence as context and waits for confirming behavior, such as a failed test of the level where the effort appeared, a change of character in the next swing, or a structural break.

### How does effort vs result relate to volume spread analysis?

VSA is the law systematized at bar level. The tradition descending from Tom Williams' work classifies individual bars by the relationship between volume, spread and close position, no-demand bars, stopping volume, tests, each a packaged effort-result verdict. Wyckoff's law is the principle; VSA is one taxonomy built on it, useful as vocabulary even for traders who do not adopt the full system.

### What are Wyckoff's other two laws?

Supply and demand, the first law: price moves when one overwhelms the other, the foundational mechanism. Cause and effect, the second: the extent of a move (effect) is proportional to the preparation behind it (cause), classically measured from the size of the range that preceded it. Effort vs result is the third, the audit layer: it checks whether the volume being spent is actually producing the movement it should.

### Does the law work without reliable volume data?

Partially. Bar range and progress can stand in as a crude effort proxy where volume is missing or untrustworthy, spot FX being the standard case, but the law's sharpest reads, absorption and climax, specifically need the volume leg of the comparison. On fragmented or wash-prone venues the practical fix is a single consistent feed and relative baselines; where even that fails, the law degrades gracefully into ordinary price-action reading.

### Is a low-volume rally always weak?

No, and the nuance is classic Wyckoff: result without effort can be bullish when it means the path is empty. A market drifting higher on light volume after supply has been absorbed is meeting no opposition, ease of movement rather than fragility. The bearish version of low-volume strength is the no-demand rally into resistance, where the lack of effort marks lack of interest at exactly the location that needed sponsorship. Location and context decide which story applies.

## Implementations in the Library

- Effort vs Result (LuxAlgo): https://www.luxalgo.com/library/indicator/effort-vs-result/
- Churn (LuxAlgo): https://www.luxalgo.com/library/indicator/churn/

## Related concepts

- Cause & Effect: https://www.luxalgo.com/library/concept/cause-and-effect/
- Supply & Demand: https://www.luxalgo.com/library/concept/supply-and-demand/

---

Source: https://www.luxalgo.com/library/concept/effort-vs-result/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/