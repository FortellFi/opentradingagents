**Cubic Bézier Curve Extrapolation** fits a smooth Bézier curve through four control points placed on the chart, then extends it forward to sketch where the current dynamic could lead. Where polynomial curve fitting solves for a shape from price data alone, a Bézier construction hands the shape to the trader: the curve always begins at the first control point and ends at the last, while the middle points bend its path. This build evaluates the curve polynomially: the degree is one less than the number of control points, hence cubic from four.

## How to Trade the Cubic Bézier Curve Extrapolation?

- **Place the control points**: drag the four points like a standard drawing object: onto swing highs and lows, or positioned to capture the nuance of the recent trend.
- **Read the projection**: the extrapolated segment estimates how the fitted dynamic extends forward, a visual hypothesis for continuation or a rounding turn.
- **Watch the color**: the curve shifts hue with direction (one shade for the rising phase, a second once it rolls lower), separating phases at a glance.

Bézier fitting favors smoothness over exact data fit, so treat projections as scenario guides rather than forecasts. Traders who need the curve to hug the data more tightly may find rational Bézier curves a better match.

## Cubic Bézier Curve Extrapolation Settings

- **Extrapolation Length**: how many observations the curve is projected forward.
- **Source**: listed in the settings but not used; the curve is built only from the four control points' prices.
- **Width**: line thickness, alongside the two direction-based colors.

## Frequently Asked Questions

### How is this different from regression-based extrapolation?

[Polynomial Regression Extrapolation](/library/indicator/polynomial-regression-extrapolation/) derives its curve from price by least squares with no manual input, while the Bézier version gives you four control points to shape the fit yourself. Regression for objectivity, Bézier for control.

### Is there much to configure?

Very little. Beyond the extrapolation length, usage amounts to positioning the control points. Repositioning them as structure evolves is the intended workflow, exactly like managing any drawing on the chart.

### How can I start using the Cubic Bézier Curve Extrapolation?

Free on the LuxAlgo Library. Quant, our coding agent, will load it straight from this page whenever you want to experiment with control-point placement. You can also copy the source code from this page and run it anywhere Pine Script® runs.