# Harmonic Patterns

Also known as: XABCD patterns, harmonic trading.
A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are harmonic patterns?

Harmonic patterns are multi-leg chart formations, usually drawn across five swing points labeled X, A, B, C, and D, in which each leg must relate to the others through specific Fibonacci ratios. The measurement requirement is the defining feature: where classical chart patterns are judged largely by eye, a structure only qualifies as a harmonic pattern if its retracements and extensions land inside defined ratio windows. Because the final leg is projected from the earlier ones, traders know in advance where the pattern should complete, and they treat that completion at point D as a candidate reversal. The approach is also known as XABCD patterns or, collectively, harmonic trading.

The lineage starts with H.M. Gartley, whose 1935 book Profits in the Stock Market described the retracement structure now known as the [Gartley](https://www.luxalgo.com/library/concept/gartley/) pattern. Gartley's original text specified no precise Fibonacci ratios; those were attached decades later by traders including Larry Pesavento and Bryce Gilmore, who tied each leg to Fibonacci retracements and extensions. Beginning in 1999, the approach was brought together as a full methodology: the modern Gartley gained precise ratios, new patterns such as the [Bat®](https://www.luxalgo.com/library/concept/bat/) and [Crab®](https://www.luxalgo.com/library/concept/crab/) were added, each with a strict ratio recipe, and the method was built around the area where several measurements converge, the potential reversal zone.

Every named pattern is a distinct ratio recipe built on the same premise, that market swings unfold in measurable proportion to prior swings. The four-point [ABCD](https://www.luxalgo.com/library/concept/abcd/) is the basic building block, with two price legs of similar length separated by a retracement. Retracement patterns such as the Gartley and Bat complete inside the span of the initial XA leg, while extension patterns such as the [Butterfly](https://www.luxalgo.com/library/concept/butterfly/) and Crab complete beyond the starting point X. [Three Drives](https://www.luxalgo.com/library/concept/three-drives/) builds from three successive measured pushes, and later additions like the Shark® and 5-0®, often grouped as [exotic harmonics](https://www.luxalgo.com/library/concept/exotic-harmonics/), apply the same logic to new ratio combinations. In most XABCD structures, the depth of the B point is what decides which pattern you are looking at.

Harmonic patterns are best understood as a rules-based framework rather than a proven edge. There is little independent, peer-reviewed evidence that ratio-defined completions reverse price more often than chance, and any success rate you see quoted depends heavily on how the swings were detected and how much ratio tolerance was allowed. What the framework verifiably provides is structure: comparatively objective pattern criteria, a pre-defined entry zone, a clear invalidation point, and measured targets. Experienced practitioners treat a completed pattern as a location to seek confirmation and control risk, not as a promise that price will turn.

## How to identify harmonic patterns on a chart

Harmonic identification is measurement first, aesthetics second. You need a consistent method for marking swing points, a Fibonacci tool, and the ratio table for the pattern you are testing. The same process covers bullish structures (an M-like shape completing at a low) and bearish ones (a W-like shape completing at a high).

1. Fix your swing definition. Decide how a swing high or low is confirmed (zigzag depth, pivot lookback) and label X, A, B, and C. Different settings surface different patterns, so consistency matters more than any particular setting.
2. Measure B against XA. Run a Fibonacci retracement from X to A and read where B landed within the [harmonic ratio set](https://www.luxalgo.com/library/concept/harmonic-and-fib-ratio-set/). This single ratio does most of the sorting between a Gartley, Bat, or Butterfly candidate.
3. Validate BC, then project D. Confirm the BC retracement sits inside its allowed window, then project the completion using the BC extension together with the pattern's required XA retracement or extension.
4. Locate the cluster. The area where the XA-derived level, the BC projection, and any AB=CD® measurement overlap forms the pattern's [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/). Tighter clusters are generally treated as higher-quality setups.
5. Wait for price to arrive and react. No pattern exists until the market actually trades into the zone. Look for rejection candles, momentum divergence, or a lower-timeframe shift before acting, and know in advance which level, if closed through, kills the setup.

## How traders use it

- Reversal entries at pattern completion: the standard play is to fade the final CD leg as price enters the projected zone, with a stop placed beyond the zone and profit targets staged at Fibonacci retracements of the AD swing.
- Defined-risk trade construction: because every leg is measured, the pattern hands you the invalidation level and the targets before entry, which makes position sizing and reward-to-risk calculations straightforward.
- Confluence filtering: completions that coincide with horizontal support or resistance, momentum divergence, or broader [Fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) get priority over patterns that appear in isolation.
- Automated scanning: the numeric rules translate naturally into code, so detection indicators can build XABCD structures from zigzag pivots and flag completions in real time, though their output shifts with the pivot settings chosen.
- Multi-timeframe execution: a common workflow finds a completion on a higher timeframe, then drops to a lower timeframe to time the entry, keeping the pattern's invalidation level as the master stop.

## Harmonic patterns vs related frameworks

- **Elliott Wave Theory** (https://www.luxalgo.com/library/concept/elliott-wave-theory/): Both lean on Fibonacci relationships between swings, but Elliott Wave Theory counts waves inside a flexible fractal cycle that allows several valid interpretations, while harmonics test fixed, mostly five-point templates against strict ratio windows. Harmonics are more mechanical to verify; Elliott is more interpretive, and some traders use harmonic completions to time wave endings.
- **ABCD** (https://www.luxalgo.com/library/concept/abcd/): The ABCD is the four-point unit embedded in most harmonics: two similar price legs separated by a retracement. Full XABCD patterns add the X anchor and stricter ratio requirements, so a standalone ABCD is simpler to spot but carries less measurement confluence at its completion point.
- **Gartley** (https://www.luxalgo.com/library/concept/gartley/): The Gartley is one pattern; harmonic patterns are the family that grew out of it. The 1935 original supplied the structural template; the later patterns, from the Gilmore and Pesavento Butterfly to the Bat and Crab and the exotics, vary the required B retracement and D completion ratios.

## FAQ

### Where do harmonic patterns come from?

The patterns grew over decades. H.M. Gartley described the founding structure in his 1935 book Profits in the Stock Market, without assigning precise Fibonacci ratios, and Larry Pesavento and Bryce Gilmore later attached specific ratios to it. From 1999 on, a dedicated harmonic-trading literature fixed the precise ratios of today's Gartley, added the Bat, Crab, Shark, 5-0 and others, and coined much of the vocabulary in use today.

### Are harmonic patterns reliable?

Reliability is contested. There is no strong independent evidence that harmonic completions reverse price more often than chance, and quoted win rates vary widely depending on how swings are detected and how much ratio tolerance is allowed. The framework's clearest value is risk definition: a valid pattern specifies in advance where it fails. Backtest on your own market and timeframe before trusting any pattern.

### What is the difference between bullish and bearish harmonic patterns?

They are mirror images with identical ratio requirements. A bullish pattern traces an M-like path and completes at a swing low, where traders look for long entries; a bearish pattern traces a W-like path and completes at a swing high, where they look for shorts.

### Which harmonic pattern is the most accurate?

None is demonstrably superior. The Gartley and Bat are the most commonly cited retracement patterns, and the Crab is often noted for completing at the most extended level, but claims that a specific pattern wins a specific percentage of the time have not been shown to replicate across markets, timeframes, and detection settings.

### Do harmonic patterns work on all markets and timeframes?

Traders apply them to forex, crypto, indices, stocks, and futures alike, since the measuring logic is market-agnostic. Liquid markets produce cleaner swings than thin ones, and higher timeframes carry less noise, but no market or timeframe has been shown to be consistently better for harmonic trading.

## Implementations in the Library

- Harmonic Pattern Detection (LuxAlgo): https://www.luxalgo.com/library/indicator/harmonic-pattern-detection/

## Related concepts

- ABCD: https://www.luxalgo.com/library/concept/abcd/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Shark: https://www.luxalgo.com/library/concept/shark/
- Cypher: https://www.luxalgo.com/library/concept/cypher/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/
- Exotic Harmonics: https://www.luxalgo.com/library/concept/exotic-harmonics/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/harmonic-patterns/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/