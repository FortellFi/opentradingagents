# Sector Rotation Model

Also known as: risk-on/risk-off pairs: HYG/TLT, XLY/XLP, copper/gold.
A Breadth, Sentiment & External Data reference entry (Relative strength & rotation) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is a Sector Rotation Model?

A sector rotation model is a framework that reads market regime through which sectors are leading. The classic business-cycle version holds that leadership rotates in a rough sequence: cyclicals such as consumer discretionary and financials tend to lead early in an expansion, energy and materials later in it, and defensives such as staples, utilities, and healthcare as growth rolls over. Rather than forecasting the economy directly, the model infers the phase from relative performance, usually measured with [ratio charts](https://www.luxalgo.com/library/concept/ratio-charts/) of each sector against the broad index.

A related, faster reading uses risk-on/risk-off pairs: consumer discretionary versus staples, high-yield bonds versus Treasuries, or copper versus gold. When the risk-seeking side of these ratios is rising, participants are rewarding risk; when the defensive side leads, they are paying up for safety. Both versions are tendencies drawn from past cycles, not fixed laws, and leadership can be distorted by index concentration and secular themes.

The framework's modern form owes much to Sam Stovall, whose 1995 Standard & Poor's Guide to Sector Investing laid out the sector-by-phase template, and to John Murphy, whose intermarket work tied equity leadership to bonds, commodities, and the dollar. Julius de Kempenaer's relative rotation graphs later gave the idea a widely used visualization, plotting each sector's relative strength and momentum as a trail rotating around a benchmark. The vocabulary differs across these lineages; the shared premise is that leadership reveals where the cycle stands.

Implementation is mostly measurement. Each sector index is divided by the benchmark to expose relative trend, momentum is ranked across those ratios, and dashboards tally which groups are gaining or losing [relative strength](https://www.luxalgo.com/library/concept/relative-strength-comparative/). The pairs version condenses the same idea into single ratios such as XLY/XLP, HYG/TLT, and copper/gold; because each pair is one ratio, it updates as fast as price and can flag regime shifts without waiting on economic data.

The known failure modes are worth naming. Cap-weighted sector indices inherit concentration, so a single giant constituent can masquerade as a sector-wide signal, which is why practitioners cross-check with participation measures such as the share of members above their own [moving averages](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/). Secular themes can pin one sector in leadership across an entire cycle, and the textbook sequence is a composite of past cycles rather than a timetable. The honest use is reading the current leadership map, not forecasting next quarter from a diagram.

## How to identify sector rotation on a chart

Rotation shows up in relative charts before it dominates headlines, and a basic read takes only a few steps.

1. Build ratio charts of each sector against the broad benchmark (XLK/SPY, XLE/SPY, and so on) on a daily or weekly timeframe.
2. Mark which ratios are in uptrends and which are rolling over; the leaders and improvers define the regime more reliably than any single session's move.
3. Add the risk pairs (XLY/XLP, HYG/TLT, copper/gold) and check whether they agree with the sector map; disagreement demands caution.
4. Compare the implied phase against the template: cyclical leadership suggests early-cycle conditions, energy and materials leadership later-cycle, defensive leadership caution.
5. Cross-check with [VIX](https://www.luxalgo.com/library/concept/vix/) behavior and with bond, commodity, and dollar trends, since an equity rotation story that other asset classes contradict deserves less weight.

## How traders use it

- As a regime filter: risk-on pairs trending higher support treating index rallies as having genuine risk appetite behind them, while defensive leadership during a rally is a caution flag that money is rotating toward safety beneath the surface.
- To choose where to hunt for setups: rotation models favor sectors gaining relative strength against the benchmark, often visualized on relative rotation graphs, on the premise that leadership tends to persist through a cycle phase. Persistence is a tendency, not a rule.
- As a macro cross-check: sector leadership is paired with [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/) (bonds, commodities, the dollar) to judge whether the equity rotation agrees with what other asset classes are pricing.
- As a risk dial for sizing: when several risk pairs roll over together, exposure is trimmed or hedged even while the index trend is intact, treating the pairs as an early-warning layer rather than a trade trigger.
- In crypto, the same logic maps to rotation between bitcoin, majors, and smaller coins, with dominance ratios read as the risk pair and [crypto cycle models](https://www.luxalgo.com/library/concept/crypto-cycle-models/) playing the business-cycle role.

## Sector rotation models vs related concepts

- **Relative Strength Comparative** (https://www.luxalgo.com/library/concept/relative-strength-comparative/): Comparative RS measures one instrument's leadership against a benchmark; a rotation model organizes many such readings into a cycle narrative and an allocation view.
- **Ratio Charts** (https://www.luxalgo.com/library/concept/ratio-charts/): Ratio charts are the raw instrument the model is built from. A ratio is agnostic; the rotation model supplies the interpretive template that says what leadership means.
- **Intermarket Analysis** (https://www.luxalgo.com/library/concept/intermarket-analysis/): Rotation models read leadership within equities; intermarket analysis reads relationships across asset classes. They are complementary, and practitioners usually want them to agree before acting.

## FAQ

### What does defensive sector leadership mean for the market?

When staples, utilities, and healthcare outperform while the index rises, the common reading is late-cycle caution: money is staying invested but hiding in stable cash flows. That pattern has preceded some tops and merely accompanied consolidations in other cases, so most practitioners treat it as a reason to tighten risk rather than a standalone sell signal.

### Which sectors lead in each phase of the business cycle?

The textbook sequence runs consumer discretionary and financials early in a recovery, industrials and technology through the middle, energy and materials late in the expansion, then staples, utilities, and healthcare through the contraction. Real cycles deviate from the template and sector composition shifts over time, so most users confirm with measured relative strength instead of assuming the calendar.

### What are risk-on/risk-off pairs?

They are single ratios built to summarize risk appetite: consumer discretionary over staples (XLY/XLP), high-yield bonds over Treasuries (HYG/TLT), copper over gold. A rising ratio means the risk-seeking side is being rewarded; a falling one means safety is bid. Because each pair is two liquid instruments, it updates continuously and needs no economic data.

### How long does each rotation phase last?

There is no fixed duration. Business-cycle expansions and contractions have ranged from a few months to over a decade, and sector leadership within them shifts irregularly. That variability is why rotation models built on measured relative strength are generally preferred to calendar-based assumptions about when the next phase is due.

### Do sector rotation strategies beat buy-and-hold?

The evidence is mixed and depends on the rules, costs, and period tested. Some published backtests show improvement in risk-adjusted terms; others show the edge disappearing after transaction costs and taxes. Treat any specific performance claim cautiously and test the rules on data the claim's author did not choose.

## Related concepts

- Relative Strength Comparative: https://www.luxalgo.com/library/concept/relative-strength-comparative/
- Ratio Charts: https://www.luxalgo.com/library/concept/ratio-charts/
- Relative Rotation Graphs: https://www.luxalgo.com/library/concept/relative-rotation-graphs/
- Currency Strength Meter: https://www.luxalgo.com/library/concept/currency-strength-meter/

---

Source: https://www.luxalgo.com/library/concept/sector-rotation-model/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/