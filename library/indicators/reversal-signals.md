**Reversal Signals** is the LuxAlgo counter-trend engine: it counts candle closes against fixed reference bars to flag where a directional push may be exhausting. Two phases structure every signal: a Momentum Phase seeking a completed 9-count (occasionally validated on the 8th candle), where each close must beat the close from four bars before, and a Trend Exhaustion Phase that follows with a 13-count, where each qualifying close must be at or below the low from two bars back (bullish count) or at or above the high from two bars back (bearish count).

The phases behave differently by design. Momentum aborts the moment its four-bar condition fails, while the exhaustion count pauses on non-qualifying candles, restarts if a fresh momentum phase in the same direction completes mid-count, is cancelled by an opposite momentum completion or by a close beyond the momentum resistance level (bullish count) or support level (bearish count), and otherwise extends until the 13th qualifying candle prints: the slower, higher-conviction read on trend exhaustion.

## How to Trade the Reversal Signals?

- **Momentum trades**: act after a completed momentum phase, ideally where the count finishes into support or resistance.
- **Exhaustion trades**: completed 13-counts target deeper trend fatigue and more durable turns.
- **Qualified trades**: a completed exhaustion phase followed by a fresh momentum phase in the same direction forms the qualified setup class.
- **L / S labels**: long and short suggestions print on the chart, with cautionary markers when price action argues for continuation instead.

Alerts are available for phase completions, level crossovers, and activated setups. Counter-trend entries fail fast when a trend refuses to die, so confirm signals with independent analysis.

## What the Reversal Signals Shows

Numbered counts print above or below candles as each phase progresses, letting a setup mature in plain sight. Completed phases leave levels to trade against: support and resistance lines plus stop/risk thresholds for trade management. Display options cover full phases or completions only.

## Frequently Asked Questions

### Does an interrupted count start over?

A momentum count does: one failed four-bar comparison cancels it. The exhaustion count is deliberately more forgiving: interruptions pause progress rather than erase it, and counting resumes until candle 13 confirms.

### Should I pair the counts with other confirmation?

Yes. Counts locate candidates, not certainties, so most traders demand agreement from structure or candles. A tool like [Reversal Candlestick Structure](/library/indicator/reversal-candlestick-structure/) covers the candlestick side of that checklist.

### What does access to Reversal Signals cost?

Nothing. It sits in the free LuxAlgo Library collection, and from this page you can also load it into Quant, our coding agent, to experiment with the counts. You can also copy the source code from this page and run it anywhere Pine Script® runs.