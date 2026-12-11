**Impulse MACD** is a momentum oscillator with the range filter built in: it flatlines at exactly zero while a zero-lag average of price holds within its smoothed high/low band, registering only once price escapes that range. The build keeps the published Impulse MACD construction intact: smoothed averages of the highs and lows form the band, a zero-lag EMA of typical price tracks against it, and the displacement beyond the band becomes the impulse line, topped by a signal line and histogram.

## How to Trade the Impulse MACD?

- **Ignition**: the first print off zero marks price escaping its smoothed range, the event this tool isolates, with alerts both ways.
- **Signal cross outside the dead zone**: the impulse line crossing its signal line reads as momentum turning, but only while the line is active.
- **Histogram shading**: bright columns mark expanding momentum, faded columns a histogram already contracting toward its signal line.
- **Return to zero**: the escape is over and price is back inside its smoothed range. The tool's advice is to stand aside.

Within the [momentum family](/library/family/momentum/) this is the selective member: it gives up continuous readings in exchange for silence while the market ranges.

## Impulse MACD Settings

- **Source** (default hlc3): the series tracked against the band; the published construction uses typical price.
- **Length** (default 34): bars for the smoothed high/low band and the zero-lag average. Lengthening widens the dead zone.
- **Signal Length** (default 9): the simple moving average of the impulse line; the histogram measures the gap between the two.
- Style toggles: **Show Histogram** (default enabled), **Gradient Fill** (default enabled), **Highlight Dead Zone** (default disabled), **Ignition Markers** (default disabled), and **Show Band on Chart** (default disabled).

## Frequently Asked Questions

### How is this different from the standard MACD?

A classic [MACD](/library/indicator/macd/) subtracts two EMAs of the close and keeps firing signal-line crosses in flat markets. This variant stays at zero until price leaves its smoothed high/low range. The range gate comes built in.

### Why is the line flat at zero so often?

The dead zone is the design: while the zero-lag average sits inside the smoothed band, the market is treated as ranging and the oscillator says nothing. Enable Highlight Dead Zone or Show Band on Chart to see which stretches are muted.

### What is the trade-off?

Selectivity costs information: the tool is silent about pressure building inside the range, and since each stage smooths past prices, the first print off zero lands after the move is underway. It reads best as breakout confirmation beside a level-based entry.