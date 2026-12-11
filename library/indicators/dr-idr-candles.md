**DR/IDR Candles** turns the defining range (DR) and implied defining range (IDR) of two user-set sessions into clean range candles, a structured cousin of opening range trading built around the specific windows the method prescribes. Solid lines mark the DR, dashed lines the IDR, and solid wicks extend from the DR to the furthest price reached beyond it after the session. Color does the talking: blue when price closes above the DR maximum, orange when it closes below the DR minimum, gray while price sits inside. Optional Fibonacci retracements project pullback levels from either range, with the 0.5 average line shown by default.

## How to Trade the DR/IDR Candles?

- **5-minute close above the DR high after the session**: the rule set expects the DR low to hold as the session's low.
- **5-minute close below the DR low**: the mirror case: the DR high is expected to cap the session.
- **Close beyond the IDR**: an earlier read of the same bias, suggesting the opposite DR extreme may mark the day's boundary.
- **Background persistence**: extended range-fill shading shows how often price kept trading back into the IDR, a gauge of the range's weight as support or resistance.

The rules come from trader TheMas7er, who defined the concept in November 2022; they are conditional tendencies, not certainties. Both trading sessions are fully configurable, so the tool depends on correct time-zone alignment.

## DR/IDR Candles Settings

- **Regular Session** (default 09:30 – 10:30): toggles and times the regular DR/IDR.
- **Overnight Session** (default 03:00 – 04:00): the overnight counterpart.
- **UTC Offset** (default -5): aligns both windows with the intended market time.
- **Reverse**: inverts the source range's upper/lower values when building retracements.
- **From** (default IDR): selects which range anchors the retracements.

## Frequently Asked Questions

### Do the DR/IDR rules always hold?

No. They describe conditional probabilities observed around these ranges, and there is limited statistical backing. Markets remain highly stochastic. Treat the colors and rules as a bias framework to combine with your own risk management.

### What separates this from a classic opening range tool?

A build like [Opening Range with Breakouts & Targets](/library/indicator/opening-range-with-breakouts-targets/) brackets one opening window and trades its breakouts. DR/IDR Candles implements a specific two-session methodology with its own confirmation rules and the extra IDR layer.

### How can I access DR/IDR Candles?

The tool is free. Add it to your chart from this page on the LuxAlgo Library and set the sessions to your market. You can also copy the source code from this page and run it anywhere Pine Script® runs.