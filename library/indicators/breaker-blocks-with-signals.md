**Breaker Blocks with Signals** automates a complete breaker block workflow: it highlights Market Structure Shifts (MSS), confirms the bullish (+BB) and bearish (-BB) breakers they produce, and prints entry signals when price returns to retest them. Because a breaker forms where a mitigated order block flipped polarity, each zone marks ground the market has already fought over once. Premium and discount swing levels frame targets and stops for every setup, and built-in alerts cover each signal the tool highlights.

## How to Trade the Breaker Blocks with Signals?

- **+BB / -BB labels**: a confirmed breaker following a market structure shift, the zone to stalk for retests.
- **Retest entries**: signals print when price retests a confirmed breaker; longs aim at the premium arrays above, shorts at the discount arrays below.
- **Invalidation**: a close beyond the block's 50% level voids the signal; disable "Stop at first break of center line" to keep hunting setups within the same breaker.
- **Freshness**: retests within roughly 5-10 bars of confirmation are favored over entries arriving after 20 or more.

## What the Breaker Blocks with Signals Shows

Signal generation follows precise rules. A bullish signal requires a bar opening in the upper half of the breaker (between its 50% line and its top) and closing above its upper extremity, without price having crossed the block's average since the prior breakout; bearish signals mirror those conditions. Each new pattern formation clears earlier drawings so the chart always reads the current structure, and, with Enable TP switched on (off by default), three take-profit lines are drawn when a breaker forms, set 2, 3 and 4 breaker heights beyond it by default (R:R 1:2, 1:3 and 1:4), giving logical exits for the move that follows.

## Frequently Asked Questions

### How does it differ from Order Blocks & Breaker Blocks?

[Order Blocks & Breaker Blocks](/library/indicator/order-blocks-breaker-blocks/) maps both zone families for discretionary reading; this build concentrates on breakers and adds the execution layer: retest signals, the 50% invalidation rule, premium and discount targets, and alerts.

### When should I skip a signal?

Once price has closed past the 50% center line the setup is void by definition. Entries appearing long after confirmation (beyond roughly 20 bars) also carry less weight than fresh retests, per the tool's own guidance.

### How do I start using Breaker Blocks with Signals?

Add it free from this LuxAlgo Library page; every feature, including the alerts, works without a subscription. You can also explore it in Quant, our coding agent, from the same page. You can also copy the source code from this page and run it anywhere Pine Script® runs.