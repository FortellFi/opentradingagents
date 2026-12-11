**Trendlines with Breaks Oscillator** converts trendline breakouts into a measurable momentum stream. It measures how far the close travels beyond bullish and bearish breaks, smooths each side with its own synthetic EMA, and plots the delta around zero: positive when bullish breaks carry more force, negative when bearish ones do. A signal line, breakout dots, and a divergence detector complete the read.

## How to Trade the Trendlines with Breaks Oscillator?

- **Above or below zero**: the momentum regime, bullish break pressure versus bearish.
- **Slope of the oscillator**: an ascending slope signals strengthening momentum; a descending one shows it draining away.
- **Green and red dots**: bullish breakouts from descending trendlines and bearish breakouts from ascending ones, stamped onto the oscillator.
- **Signal-line crossings**: crosses above the signal line often precede upward corrections or rallies; crosses below often precede downward legs.
- **[Divergences](/library/concept/regular-bullish-bearish-divergence/)**: price making higher highs against lower oscillator highs warns of a bearish turn; lower lows against higher oscillator lows argue a bullish one.

Longer alpha lengths smooth the oscillator for major-trend work; shorter ones make it snap to short-term movement.

## Trendlines with Breaks Oscillator Settings

- **Swing Detection Lookback**: how far back swing highs and lows are read when building trendlines.
- **Slope** and **Slope Calculation Method**: steepness (0 for flat levels, above 1 for steeper lines) and the math that sets it.
- **Short Alpha Length / Long Alpha Length**: the periods of each side's synthetic EMA. The short alpha takes in the distance on the breakout bar; the long alpha smooths it while the break holds and decays it afterward. The oscillator is the bullish side minus the bearish side.
- **Smoothing Signal**: smoothing method and period for the signal line, chosen from 10 methods.
- **Divergences**: toggle detection and set its length. Shorter catches minor divergences, longer isolates major turning points.

## Frequently Asked Questions

### Does the Trendlines with Breaks Oscillator repaint?

No. It updates in real time using confirmed breakouts and historical price data, so a printed reading is final and dependable for rule-based confirmation.

### Do I need the base indicator alongside it?

They pair naturally. The base [Trendlines with Breaks indicator](/library/indicator/trendlines-with-breaks/) shows the lines and break locations on price, while the oscillator condenses those same events into momentum: location from one, pressure from the other.

### How can I access the Trendlines with Breaks Oscillator?

Access is free through the LuxAlgo Library. And if you want to see how its crossovers and divergences would have behaved, Quant, our coding agent, can run it from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.