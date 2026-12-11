**Ease of Movement** measures how easily price travels relative to the volume the move consumes, plotting an oscillator around zero that reads high when price advances on light volume and low when movement demands heavy volume. Richard Arms' construction relates the bar-to-bar shift in the high-low midpoint to a box ratio of volume over range: a wide midpoint move on thin volume registers strongly; heavy turnover buying little progress barely moves the line.

This build is the indicator in its standard form: raw one-bar values smoothed with a 14-period simple moving average, scaled by the conventional divisor of 10,000, and drawn in its own pane against a dashed zero line. Zero-volume bars count as zero rather than undefined.

## How to Trade the Ease of Movement?

- **EOM holding above zero**: price is rising with little resistance, a trend-friendly backdrop.
- **EOM holding below zero**: price is falling easily. Sellers face no real bid.
- **Zero-line crosses**: the balance of effortless movement has flipped; bullish and bearish zero-cross alerts are included.
- **EOM fading while price advances**: progress is costing more volume: early deterioration.
- **Strong EOM behind a breakout**: the move travels unopposed; near-zero EOM on heavy turnover hints at absorption.

The scale is arbitrary, so read the line against its own recent swings and keep entries with separate price-based rules.

## Ease of Movement Settings

- **Length** (default 14): bars in the simple moving average applied to the raw one-bar values. Raising it steadies the line for regime reads; lowering it exposes the raw series' spikes.
- **Divisor** (default 10000): the volume scaling constant in the box ratio. It only rescales the plot to a readable magnitude (larger values scale it up) without changing shape or timing.

## Frequently Asked Questions

### How does Ease of Movement differ from On-Balance Volume?

On-Balance Volume adds each bar's volume by the close's direction into a running total. Ease of Movement is not cumulative: each bar scores its own efficiency, price traveled per unit of volume. OBV asks who has been committing volume; EOM asks how easily price is moving now.

### Does changing the Divisor change the signals?

No. The divisor is a cosmetic constant keeping numbers readable across instruments with wildly different volume. Zero crosses, turns, and divergences land on identical bars whatever its value, so the conventional 10,000 rarely needs touching.

### What are the indicator's limitations?

It is built on midpoints, so a bar that reverses hard intrabar can still read as easy movement. Thin bars can print outsized spikes, no preset extreme levels exist, and it needs real volume. Treat readings cautiously where volume is a proxy.