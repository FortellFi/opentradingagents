**ACD Method** is a systematic framework that implements the classic opening range breakout methodology to help traders identify directional trends and potential reversal points. By establishing an opening range and calculating dynamic A and C levels based on the Average Daily Range, the indicator provides objective entry and exit criteria. It serves as a tool to measure market conviction during the opening phase and track momentum as price interacts with these statistically derived levels, allowing for more disciplined execution within the session context.

## How to Trade the ACD Method?

The indicator begins by defining an opening range for your chosen market session. Once this time window expires, the indicator establishes A-levels, which serve as the initial breakout points. A signal occurs when price closes beyond these levels and maintains that position according to your configured time rule. 

If an A-level is breached but price subsequently fails and returns inside the opening range, this indicates a potential trap. A failed A-level sets the stage for a C-level trade, which acts as a reversal signal. By waiting for the C-level, traders aim to capture the movement against those who were trapped by the initial breakout. The pivot range offers additional context, helping you judge whether a signal is supported by the broader session structure or is running into potential resistance. The number line provides a cumulative score for recent sessions, giving you a quick view of the developing daily trend.

## ACD Method Settings

### Session & Opening Range
* **Regular Session:** Defines the time window for the opening range calculation.
* **Timezone:** Ensures the session timing aligns with the exchange where your instrument is listed.
* **Opening Range (minutes):** Sets the duration for the opening period to build the initial base.
* **Time Rule:** Specifies how long the price must stay beyond a level for a signal to be confirmed.

### A & C Levels
* **A Value:** The distance from the opening range used to establish A-levels, scaled by the average daily range.
* **C Value:** The multiplier for determining C-levels, typically wider than A-levels to account for reversal volatility.
* **ADR Length:** Defines the number of completed sessions used to calculate the average daily range for level scaling.

### Pivot Range
* **Pivot Range Sessions:** The lookback period for calculating the pivot levels.
* **Show Pivot Range:** Toggles the visualization of the pivot and midpoint bands for contextual analysis.

### Display & Dashboard
* **Number Line Sessions:** The number of past sessions to include in the rolling trend score calculation.
* **Sessions Kept:** Limits how many recent sessions keep their levels and signals on your chart; the number line and dashboard still count every session.
* **Show Dashboard:** Enables the summary table that displays today's ACD state with its developing score, price against the pivot range, the number line sum, and the count of held up and down days.

## Frequently Asked Questions

### What is the purpose of the Time Rule?
The Time Rule prevents entry on false breakouts by requiring price to hold beyond a specific level for a duration proportional to the opening range. This filter ensures that momentum is sustainable before signaling a valid A or C trade.

### How do A-levels differ from C-levels?
A-levels represent the initial breakout attempt during the early session, whereas C-levels act as secondary, reversal-focused triggers. C-levels are only considered active after an A-level has failed, allowing you to trade against trapped participants.

### What does the Number Line indicate?
The Number Line is a quantitative tool that assigns scores to completed sessions based on the performance of the A and C signals. A positive cumulative score indicates a series of sessions with sustained bullish pressure, while a negative score highlights consistent bearish bias.