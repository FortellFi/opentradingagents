**Session Sweep & iFVG RR** packages an entire setup workflow into one indicator. It marks the high and low of your selected session - London, New York, Tokyo, or Sydney - and waits for price to sweep liquidity beyond one of those extremes before slipping back inside within your allowed number of bars. A trendline drawn from the relevant pivots then becomes the trigger: break it while price remains inside the session range, and the tool prints the setup and builds the trade geometry for you.

## How to Trade the Session Sweep & iFVG RR?

- **Valid sweep first**: a push beyond the session high or low only counts if price returns to the range within Max Bars to Return to Range - failed breakouts are the raw material of the setup.
- **Trendline break entry**: after a valid sweep, the indicator connects the relevant pivots; a break of that line inside the range confirms the setup.
- **Automatic trade box**: each confirmed setup draws a risk-management box - target distance set by RR Target ATR Multiple, stop taken from an inverted fair value gap or an ATR distance, per your Stop Loss Type.

## Session Sweep & iFVG RR Settings

- **Session to Monitor**: Sydney, Tokyo, London, or New York.
- **Max Bars to Return to Range**: how quickly price must re-enter the range for a sweep to stay valid.
- **Max Sweep ATR Multiple**: caps how far beyond the range a sweep may stretch and still qualify.
- **Stop Loss Type**: iFVG uses the inverted gap as the stop zone; ATR uses a volatility distance built on ATR Length.
- **RR Target ATR Multiple**: the profit-target distance as a multiple of current ATR.
- **Strict Mode**: hides setups that miss any criterion, trading quantity for cleanliness.

## Frequently Asked Questions

### Why does the setup require the breakout to fail?
Because the model reads runs beyond session extremes as liquidity collection rather than initiative buying or selling. When the push cannot hold and price re-enters the range, the tool treats the move as a sweep and looks for the reversal-side entry instead.

### How is this different from Session Sweeps?
[Session Sweeps](/library/indicator/session-sweeps/) concentrates on detecting the sweep events themselves, alongside structure shifts and gaps. This build carries the idea further down the execution path, adding trendline-break confirmation and an explicit risk-reward box for every setup.

### How do I get Session Sweep & iFVG RR?
The indicator is available free from its LuxAlgo Library page, where Quant, our coding agent, can also run it for hands-on testing. You can also copy the source code from this page and run it anywhere Pine Script® runs.