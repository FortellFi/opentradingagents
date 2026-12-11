**Excess** extracts the rejected auction extremes that Market Profile treats as its most dependable references, straight from a TPO count. Each completed profile session is split into rows, TPOs are counted per row, and a run of consecutive single-print rows at the session high or low that meets the minimum qualifies as excess, drawn as a shaded tail zone with a label at the extreme. With extension on, every confirmed tail projects right as a working reference until initiative activity trades through it.

## How to Trade the Excess?

- **Excess high / excess low**: a qualifying tail records decisive rejection, and the extreme carrying it is expected to hold on retest: resistance above, support below.
- **Reference break**: price trading through a stored extreme, by close or wick per the break basis, retires the reference and fires the matching alert.
- **Developing excess**: the dashed forming tail on the live session is provisional; prices revisited before the session completes stop being single prints.

Excess reads naturally alongside the library's other [auction and profile tools](/library/family/volume-orderflow/).

## Excess Settings

- **Profile Session** (default D): timeframe of the distribution inspected; the chart timeframe must be lower.
- **TPO Period** (default 30): duration of one TPO, the classic Market Profile convention.
- **Profile Rows** (default 25): rows the session range is divided into when counting TPOs.
- **Minimum Tail Rows** (default 2): consecutive single-print rows required at an extreme, the classic teaching threshold, since a one-period extreme may simply be the session's last print.
- **Reference Break Basis** (default Close): require a settle beyond the extreme, or any excursion with Wick.
- **Extend References Until Broken**, **Show Developing Excess** and **Show Labels** (all on).

## Frequently Asked Questions

### How does Excess relate to a Poor High/Poor Low?

They are opposites. A [Poor High/Poor Low](/library/indicator/poor-high-poor-low/) is an extreme without a tail (an unfinished auction that tends to be revisited), while excess is the finished one, rejected decisively and expected to hold.

### Why must the chart timeframe be lower than the session?

The TPO map is assembled from chart bars grouped into TPO periods, so the chart has to resolve finer than the session it profiles. When it does not, a warning replaces the zones.

### Does the forming tail repaint?

Deliberately, yes. It is provisional until the session completes. Confirmed tails drawn at session close never change shape; only their right edge extends and their break state updates.