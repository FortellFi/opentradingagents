**Rolling Liquidity Clusters Channel** maps dynamic support and resistance by hunting for the prices a market has rejected: within a rolling window, it finds the nearest wick extremes that sit beyond every candle body. Three lines result: red resistance, green support, and an orange mid-line marking the equilibrium between them.

A strict constraint keeps the levels honest: the Upper Level is the lowest high still above every candle body in the window, the Lower Level the highest low still below every body. Each level is set by a wick, and no candle body in the window has closed beyond it, the footprint of resting liquidity pools rather than already-broken lines.

## How to Trade the Rolling Liquidity Clusters Channel?

- **Rejection at the Upper Level**: a long upper wick and weak close into the red line frames a fade back toward the Mid Level.
- **Rejection at the Lower Level**: the mirror setup: lower-wick rejection at the green line targets a rotation to equilibrium.
- **Mid Level as fair price**: in stable channels the orange line is the rotation target and a useful filter against overtrading chop.
- **Decisive close outside**: a close beyond the previous bar's channel line breaks a level no body in the window had closed through, and on that bar the line jumps outward to enclose the new candle's body: treat that jump as a regime cue to stop fading and hunt continuation or retest entries.

Vertical gradient fills fade from the outer lines toward the center, so the glow is strongest along the outer lines.

## Rolling Liquidity Clusters Channel Settings

- **Window Size**: bars in the rolling calculation. Larger values build smoother, swing-friendly zones, while smaller values snap to recent action for intraday work.
- **Upper Level / Lower Level / Mid Level**: color and gradient styling for each channel line.

## Frequently Asked Questions

### What makes a price qualify as a channel level?

It must be the nearest wick extreme that still sits beyond every candle body in the window: the lowest such high for the Upper Level, the highest such low for the Lower Level. That no-body-cross rule separates these levels from ordinary pivot lines.

### How does it differ from Buyside & Sellside Liquidity?

[Buyside & Sellside Liquidity](/library/indicator/buyside-sellside-liquidity/) marks discrete liquidity levels resting beyond swing points, while this channel continuously re-solves for the strongest unbroken prices inside a rolling window. Use the channel for rotation context and the discrete levels for sweep targets.

### How do I access the Rolling Liquidity Clusters Channel?

It is free for everyone in the LuxAlgo Library, and because it is free you can also run it in Quant, our coding agent, directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.