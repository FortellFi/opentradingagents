**Opening Range with Breakouts & Targets** maps the opening range of any session, then handles the follow-through: breakout signals when price escapes the range, and a ladder of targets projected from a percentage of the range's width. It is the house implementation of a playbook long valued by traders such as Toby Crabel and Mark Fisher: establish the early high and low, then trade the resolution.

## How to Trade the Opening Range with Breakouts & Targets?

- **Breakout arrows**: print once a bar closes beyond the OR high or low, with the up arrow under the range low and the down arrow over the range high; a volume uptick on the break helps validate it.
- **Directional bias**: today's range midpoint above the prior session's paints the zone green, below paints it red, and with **Signal Bias** set to Daily Bias, counter-bias signals wait until the first target in that direction is crossed.
- **Target ladder**: levels generate continuously as a percentage of range width; Extended mode projects every level touched in the session, Adaptive keeps extending only the next target beyond price and up to two targets already passed, leaving other levels where they stopped.
- **Risk placement**: the range mean or the opposite edge serve as natural stops, the session moving average works as a dynamic alternative, and the ladder doubles as staged profit targets.

On days that look rangebound, the same levels invert: fade moves back toward the opposite edge or the mean instead of chasing the break.

## Opening Range with Breakouts & Targets Settings

- **Time Period** (default 30 minutes): the window that defines the range.
- **Custom Range**: enable to define your own time span and timezone.
- **Show Historical Data** (default on): show the full history, or turn it off to show only the current session.
- **Signal Bias** (default No Bias): set to Daily Bias to apply the directional filter to signals.
- **Target % of Range** (default 50): each target's increment as a share of range width.
- **Target Cross Source**: whether Close or Highs/Lows crossings spawn the next target.
- **Session Moving Average**: an optional moving average that resets each session.

## Frequently Asked Questions

### Is it only for breakout trading?

No. The opening range reads both ways. On trending days the standard play is the breakout; on range-bound days the same boundaries suit reversal entries aimed at the opposite edge or the mean.

### How can I anticipate which sessions will expand?

Quiet, compressed sessions often set the stage for expansive ones. Many traders screen for that coil with [NR4 & NR7 with Breakouts](/library/indicator/nr4-nr7-with-breakouts/), a pattern set born of the same short-term research tradition.

### How do I access Opening Range with Breakouts & Targets?

The indicator is free in the LuxAlgo Library. It can be run or backtested in Quant, our coding agent, directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.