**Moving Average Converging** is a self-adjusting moving average that accelerates with trend persistence: each new higher high or lower low increments its smoothing factor, pulling the line toward price the longer the move endures. The starting factor follows the familiar exponential moving average form 2 / (Length + 1), and every fresh extreme steps it up by 1 / Increment, so conviction in the trend is literally built into the curve. A separate fast moving average is included for crossover work.

## How to Trade the Moving Average Converging?

- **As the slow leg**: deploy it wherever a traditional slow moving average would go; its convergence keeps it relevant late in a trend, when fixed lengths lag furthest behind.
- **Crossovers with the fast MA**: because the converging line closes in on price as a trend matures, crosses fire earlier than they would against a fixed slow average, the tool's core advantage for timely signals.
- **Trailing behavior**: as extremes stack up, the line hugs price much like a parabolic trailing system, which makes its distance from price a rough gauge of how established the trend is.

## Moving Average Converging Settings

- **Length**: sets the initial smoothing factor via 2 / (Length + 1) and the rolling period used to detect new maximums or minimums.
- **Increment**: controls the smoothing-factor step 1 / Increment applied on each new higher high or lower low; lower values make the average converge faster.
- **Fast**: the smoothing factor of the fast moving average used for crossovers.

## Frequently Asked Questions

### How does it compare to TRAMA?
The behavior is deliberately reminiscent of [TRAMA](/library/indicator/trend-regularity-adaptive-moving-average/): both tighten toward price as structure confirms a trend. The difference is the mechanism: TRAMA adapts through trend regularity, while this average steps its smoothing constant directly on each new higher high or lower low.

### Can it replace the Parabolic SAR?
It shares the converging character but remains a moving average, so it is best used as part of a broader plan rather than as a drop-in replacement. The two complement each other more than they compete.

### How do I get the Moving Average Converging?
The indicator is free on the LuxAlgo Library, and Quant, our coding agent, can run it for you from this page if you want to try crossover rules without any setup. You can also copy the source code from this page and run it anywhere Pine Script® runs.