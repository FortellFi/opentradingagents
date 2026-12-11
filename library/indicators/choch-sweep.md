The **CHoCH Sweep** indicator identifies price action setups based on the interplay between market structure shifts and liquidity sweeps. By monitoring for a Change of Character (CHoCH) that serves as an initiator, the tool tracks subsequent liquidity runs to detect potential reversals. This approach helps traders filter for high-conviction signals where institutional liquidity is captured, providing a structured framework to capitalize on failed breakouts and structural market turning points.

## How to Trade the CHoCH Sweep?

The indicator functions through a multi-step process designed to catch reversals after structural failure. First, it identifies a CHoCH, which signals a potential change in the prevailing market trend. Once a CHoCH occurs, the indicator monitors for a sweep of the liquidity created by the swing point that initiated the shift. 

A valid entry signal is generated only when price sweeps that liquidity and subsequently closes back inside the CHoCH range, indicating a failure of the previous structure to hold. Traders look for these confirmation signals to enter the market in the direction of the new trend. You can choose between different exit methodologies, such as ATR based stops or stops placed beyond the sweep wick, which allows for dynamic risk management depending on your preferred trading style. When the signal occurs, the indicator automatically plots a potential stop loss and take profit zone to assist with trade execution.

## CHoCH Sweep Settings

### Market Structure
* **Swing Length**: Defines the number of bars on each side needed to confirm a swing high or low. Higher values prioritize larger market structures.
* **Show BOS**: Toggles the display of trend continuation breaks.
* **Show CHoCH**: Toggles the display of the structural shift labels that initiate a setup.

### Sweep Setup
* **Setup Expiry**: Determines the maximum number of bars allowed for the sweep and subsequent close back through the CHoCH level to occur.
* **Show Pending Levels**: Visualizes the liquidity levels waiting to be swept and the trigger levels requiring a close.

### Stop Loss / Take Profit
* **Exit Mode**: Selects between ATR based exits or stops placed beyond the sweep wick.
* **ATR Length**: Sets the lookback period for volatility calculations.
* **Stop ATR Multiplier**: Adjusts the distance of the stop loss in ATR units.
* **Target ATR Multiplier**: Adjusts the profit target distance in ATR units.
* **Sweep Stop Buffer**: Adds extra room beyond the sweep wick for stop placement when using the sweep based exit mode.

## Frequently Asked Questions

### What is the primary difference between a BOS and a CHoCH?
A BOS marks a continuation of the existing trend after breaking a previous swing point, while a CHoCH represents a potential reversal of the current market structure.

### How does the sweep validation improve trade quality?
The sweep requirement filters out fake breakouts by forcing price to test and reject a key liquidity level before an entry signal is triggered, confirming genuine interest at those price levels.

### Can this indicator be used in any time frame?
Yes, the settings allow for adjustments to swing detection and ATR sensitivity, making the indicator highly adaptable to any time frame or asset class.