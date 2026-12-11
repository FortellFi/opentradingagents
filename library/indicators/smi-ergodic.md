The **SMI Ergodic** is the ergodic form of the True Strength Index (double EMA-smoothed price change divided by double EMA-smoothed absolute price change), giving traders a heavily filtered momentum line paired with a signal line for timing. It follows the naming convention that became standard in charting practice: momentum-based rather than the range-anchored formula sharing its initials. Defaults are TSI lengths 5 and 20 with an EMA-5 signal line, plus a display option to show the SMI with its signal line or as an oscillator of their difference. This is the plain standard implementation of that form.

## How to Trade the SMI Ergodic?

- **Zero-line position**: above zero, double-smoothed price change is net positive and up moves dominate the window; below zero the balance is downward.
- **Signal-line crosses**: a cross above marks momentum turning up, a cross below momentum rolling over, strongest when they agree with the larger trend.
- **Zero-line crosses**: slower, regime-level shifts that recolor every subsequent signal cross.
- **Shrinking oscillator columns**: in Oscillator display, the narrowing histogram warns the lines are converging before a cross prints.

Alerts cover all four events: bullish and bearish signal-line crosses and zero crosses.

## SMI Ergodic Settings

- **Long Length** (default 20): the length of the first EMA smoothing applied to the momentum of the closing price, the indicator's overall horizon.
- **Short Length** (default 5): the length of the second EMA smoothing; raising it slows the line further.
- **Signal Length** (default 5): the length of the EMA of the SMI that forms the signal line. Longer signals produce fewer, later crosses.
- **Display** (default Indicator): Indicator plots the SMI and its signal line; Oscillator replaces them with a histogram of the difference, colored by rise or fall.

## Frequently Asked Questions

### Is the SMI Ergodic the same as the Stochastic Momentum Index?
No. Blau's Stochastic Momentum Index anchors on the middle of the recent high-low span, while the SMI Ergodic applies the same double-smoothing to plain price change, the True Strength Index construction.

### How does the SMI Ergodic differ from the True Strength Index?
The core formula is identical; "ergodic" refers to pairing the double-smoothed ratio with a signal line. This build runs 5 and 20 where the classic TSI uses 13 and 25, so it turns faster, and adds the oscillator histogram display for reading the spread directly.

### What is the main limitation of the SMI Ergodic?
Lag: turns register later than on raw momentum, and in tight ranges the line hovers near zero, where signal crosses cluster and contradict one another. Filter its crosses by trend context rather than trading them mechanically in every regime.