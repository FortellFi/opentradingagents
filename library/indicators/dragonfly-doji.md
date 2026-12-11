**Dragonfly Doji** turns the T-shaped candle into a testable rule set. A bar qualifies as a dragonfly doji when its body is a small fraction of the range, its upper shadow negligible and its lower shadow long against both the body and recent ATR. By default only dragonflies below the trend average are flagged, and this first Library implementation tracks each one through an explicit confirmation window.

## How to Trade the Dragonfly Doji?

- **Dragonfly label**: the pattern printed after a decline. Wait for the confirming close rather than act.
- **Confirmation triangle**: a close above the body within the window confirms the bullish reading, with an alert.
- **Invalidation cross**: a close back below the shadow low voids the pattern. The rejected prices were accepted after all.
- **Trigger and stop levels**: dashed lines mark the trigger at the body top and the stop at the shadow low while a signal pends.
- **Advance warning** (optional): dragonflies above the trend average mark probing trade near a possible top.

## Dragonfly Doji Settings

- **Maximum Body Size %** (default 5) and **Maximum Upper Shadow %** (default 10): body and upper-shadow caps as percentages of the bar range.
- **Minimum Shadow / Body Ratio** (default 2) and **Minimum Shadow Length** (default 1) **x ATR** (default 14): the lower shadow must dwarf the body and stand out against recent bars.
- **Require Prior Decline** (default enabled) with **Trend SMA Length** (default 50): flag only dragonflies closing below the trend average.
- **Flag Dragonflies After An Advance** (default disabled): adds the top-warning variant.
- **Require Elevated Volume** (default disabled) with **Minimum Volume** (default 1.5) **x SMA** (default 20): optional activity filter.
- **Confirmation Window (Bars)** (default 3): bars allowed for the confirming close.
- **Trigger & Stop Levels** (default enabled): draws the pending levels.

## Frequently Asked Questions

### How does a dragonfly differ from a gravestone doji?
They are mirror images. The [gravestone doji](/library/indicator/gravestone-doji/) puts open, close and low at the bottom, leaving a long upper shadow (a failed push higher), so gravestones are watched after advances, dragonflies after declines.

### Why does the indicator wait for confirmation?
A long lower shadow proves sellers failed for one session; it says nothing about who wins the next. Requiring a close above the body filters dragonflies that print mid-collapse; the invalidation rule closes the loop when lower prices get accepted.

### Can I use it without volume data?
Yes. The volume filter is disabled by default so the logic runs on any symbol. Enable it only where reliable volume exists; an active session supports the demand reading.