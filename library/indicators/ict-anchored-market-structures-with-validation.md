**ICT Anchored Market Structures with Validation** maps market structure with zero detection inputs: swing highs and lows are anchored purely to price, tracked across short, intermediate, and long-term horizons, and every structural break is checked before you act on it. Validation asks whether price closed beyond a deviation zone built from a 17-period ATR: a close beyond it in the break's direction confirms the break of structure; a close back through the zone on the other side relabels the break a sweep.

## How to Trade the ICT Anchored Market Structures with Validation?

- **CHoCH label**: price breaks a swing against the prevailing trend, a potential change of character and early reversal cue.
- **BOS label**: a with-trend break, reading as continuation of the existing move.
- **Confirmed breakout**: the close clears the ATR deviation zone. Structure has genuinely shifted.
- **Sweep label and box**: the level was breached but price then closed back through the ATR zone on the other side, a liquidity grab, not a shift. The shaded box, drawn on every break, tracks price while it holds inside the zone.

The swing points themselves carry information: highs mark buyside liquidity, lows sellside, and both are natural references for stops, targets, and classical reversal patterns. Because detection is anchored to price rather than to a lookback input, two traders running the tool on the same chart see the same structure.

## ICT Anchored Market Structures with Validation Settings

Detection needs no configuration; the inputs manage presentation.

- **Swings & Size**: show or hide swing markers, choose icons, and set their size.
- **Market Structures** and **Market Structure Labels**: per horizon (short, intermediate, and long term), toggle the structure breaks and their CHoCH/BoS tags.
- **Market Structure Validation**: per horizon, enable or disable the ATR breakout validation and the sweep labels.
- Line style, width, and color inputs finish the presentation.

## Frequently Asked Questions

### Does the indicator repaint?

Short-term swing points are confirmed one bar after they form. Intermediate and long-term markers are confirmed later, so they appear on past swing points once the higher-order swing completes. Structure breaks print on the bar that closes through the level, and their lines stay fixed. A CHoCH or BoS tag can still be renamed SWEEP if price later closes back through the ATR zone on the other side; once validated, it no longer changes.

### How does it relate to Pure Price Action Structures?

It is a direct evolution of [Pure Price Action Structures](/library/indicator/pure-price-action-structures/). It keeps the same input-free detection philosophy, extended with multi-horizon anchoring and the ATR-based validation that separates real breaks from stop runs.

### How can I access it?

Free, via the LuxAlgo Library. This page can also load it into Quant, our coding agent, if you want to test the validation logic on a live chart first. You can also copy the source code from this page and run it anywhere Pine Script® runs.