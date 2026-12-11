# Curve Position

A Support/Resistance & Levels concept (Supply & demand methodology) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Curve Position?

Curve position is how supply-and-demand traders answer the question of where price sits in the bigger picture. The curve is the corridor between the freshest higher-timeframe [supply and demand zones](https://www.luxalgo.com/library/concept/supply-and-demand-zones/): price near the higher-timeframe demand floor is low on the curve (cheap, longs have location), price near higher-timeframe supply is high on the curve (expensive, shorts have location), and the middle of the corridor is equilibrium, where neither side has a location edge. Distance from equilibrium, not the lower-timeframe signal, decides which direction is even allowed.

The vocabulary borrows from economics, and the trading usage spread through zone-based methods popularized from the mid-2000s onward by educators such as Sam Seiden. The premise is that unfilled institutional orders rest where strong moves originated, so the freshest untouched zones above and below mark where real supply and demand wait. 'Where are we on the curve?' became the standard pre-trade question: buy near wholesale, sell near retail, and do nothing in between.

The same idea appears in other dialects. Smart Money Concepts expresses it as premium and discount around a range midpoint, and long-horizon models measure how stretched price is from a fitted growth curve. The common thread is that an entry inherits the quality of its location: identical zone-level signals mean different things high on the curve, low on it, or in the middle.

The reason location outranks the trigger is arithmetic. A long taken just above the higher-timeframe demand floor risks a small stop below the zone against target space spanning most of the corridor; the same trigger at equilibrium risks the same stop for half the room, and high on the curve it buys directly into the sellers it should be fading. Curve position turns that geometry into a rule applied before any [support level](https://www.luxalgo.com/library/concept/support-level/) or [resistance level](https://www.luxalgo.com/library/concept/resistance-level/) on the trading timeframe gets a vote, a filter that vetoes trades rather than generates them.

## How to determine curve position on a chart

The curve is drawn once on a higher timeframe and then consulted from the execution chart, so most of the work is preparation.

1. Pick the curve timeframe at least one step above the execution chart: weekly zones for daily entries, daily or four-hour zones for intraday trading.
2. Mark the nearest fresh higher-timeframe supply zone above price and demand zone below, preferring zones that have not been revisited since they formed.
3. Treat the corridor between them as the curve; a common convention splits it into thirds, with the lower third low on the curve, the upper third high, and the middle third equilibrium.
4. Locate current price within the corridor and set the directional rule: longs allowed in the lower third, shorts in the upper third, patience in the middle.
5. Redraw when the map changes: once a boundary zone is broken or consumed, anchor the corridor to the next fresh zones and reassess bias.

## How traders use it

- As a direction gate: take longs only in the lower portion of the higher-timeframe curve and shorts only in the upper portion, and skip fresh signals that fire in the equilibrium middle where reward-to-risk is structurally poor.
- To set expectations and targets: a long taken low on the curve can reasonably aim across the corridor toward higher-timeframe supply, while the same setup near equilibrium gets a reduced target or a pass.
- To enforce timeframe discipline: define the curve at least one timeframe above the execution chart, weekly zones for daily entries or daily zones for intraday, so lower-timeframe trades inherit higher-timeframe location.
- As a filter over other level work: signals at [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/), [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/), or a mapped [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/) are taken only when they agree with curve position, so the trading-timeframe map works inside the higher-timeframe one.
- As a management guide: a position taken low on the curve is held through equilibrium and scaled out into the far boundary, rather than exited at the first trading-timeframe reaction against it.

## Curve Position vs. related frameworks

- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): Zones are the objects and curve position is the context built from them: a zone proposes where to enter, while the curve decides whether entries in that direction are worth taking at all.
- **Fib Retracement** (https://www.luxalgo.com/library/concept/fib-retracement/): A Fib retracement locates price within one measured swing, with 50% as its midpoint; curve position does the same job anchored to fresh zones instead of swing extremes, so the corridor updates when zones break rather than when a new swing prints.
- **S/R Zone** (https://www.luxalgo.com/library/concept/s-r-zone/): A generic S/R zone is a level where price has reacted before; curve position is not a level but the region between two zones, a bias framework rather than a trade location.

## FAQ

### What does low on the curve mean in supply and demand trading?

It means current price sits close to the freshest higher-timeframe demand zone relative to the distance up to higher-timeframe supply. In that position longs are buying near wholesale: the protective stop lives just beneath a major zone and the target space above is wide. High on the curve mirrors this for shorts. The phrase describes location only; timing still comes from the entry timeframe.

### How do you find equilibrium on the curve?

The common method is to take the nearest fresh higher-timeframe supply zone above and demand zone below, and treat the midpoint of that corridor as equilibrium. Above it price is increasingly expensive, below it increasingly cheap. Practitioners differ on which zones anchor the corridor and whether to measure from zone edges or midpoints, so document one convention and apply it consistently.

### Is curve position the same as premium and discount?

They share a skeleton: split a range around its midpoint and only buy low or sell high within it. Premium and discount in Smart Money Concepts anchors to a dealing range's swing high and low, often measured with a [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/), while curve position anchors to fresh higher-timeframe zones. The gating logic is the same; the anchors differ.

### What timeframe should the curve be drawn on?

At least one step above the execution chart, and commonly two: weekly or daily zones for swing trading, daily or four-hour zones for intraday work. Go too high and the corridor becomes so wide it never changes your bias; go too low and the curve collapses into the very noise it was meant to filter.

### Can you trade at equilibrium?

The strict answer in the methodology is no: the middle of the corridor offers structurally mediocre reward-to-risk in either direction, so fresh signals there are skipped. Some traders take continuation trades through equilibrium with reduced size and nearer targets. Much of the framework's value is precisely the trades it tells you not to take.

### Does curve position work in strong trends?

Trends keep breaking the corridor's boundary, so the curve re-anchors repeatedly in the trend's direction, and with-trend entries low on the redrawn curve remain the aligned play. The risk is counter-trend: shorting merely because price is high on the curve fails routinely in strong uptrends, which is why many practitioners pair the curve with a trend filter.

## Implementations in the Library

- Curve Position (LuxAlgo): https://www.luxalgo.com/library/indicator/curve-position/

## Related concepts

- Supply & Demand Zones: https://www.luxalgo.com/library/concept/supply-and-demand-zones/
- Zone Scoring & Refinement: https://www.luxalgo.com/library/concept/zone-scoring-and-refinement/

---

Source: https://www.luxalgo.com/library/concept/curve-position/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/