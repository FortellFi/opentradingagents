#!/usr/bin/env python3
"""Make ``library/facts.json``: what Auto ideas needs to know about every indicator and concept of the Library.

    python3 tools/library_facts.py            write library/facts.json and say what changed
    python3 tools/library_facts.py --check    write nothing; an error when the file is not what this gives
    python3 tools/library_facts.py --new      the entries no table knows yet, after a refresh of the Library

Run it again after ``tools/import_library.py``. One line per slug: {slug: {
  "name", "kind": "indicator" | "concept" | "both" (the same slug is in both lists),
  "buildable": a strategy can really be written with it: with the functions of ``dashboard/indicators.py`` and plain Python, inside
      what ``dashboard/auto_gate.py`` allows, on the candles (4h or 1d, at most 300 of them) and inputs the app has. False when unsure.
  "missing": why it is not (only when buildable is false),
  "helpers": functions of indicators.py that do most of the work, "needs": "candles" and names of inputs,
  "speed": how soon it answers: "fast" within a few candles, "medium" some tens, "slow" a hundred or more,
  "families": the kinds of idea it suits, the first one best (``ideas.FAMILIES``),
  "timeframes": only when it does not work on every candle size,
  "line": one short sentence of our own }}

How it decides. **Concepts** are in the tables below, written by hand after reading the name, family and definition of each. A concept
that is in no table (new after a refresh) is not buildable until somebody adds it: ``--new`` lists them. **Indicators** follow from the
concepts the Library itself links them to: buildable when all of these are and nothing in its name or description asks for something
the app does not have (``WORDS``). ``NO`` and ``YES`` hold what a person corrected after reading. Only the fields name, family, concepts,
definition and description are read, as data. The articles and the Pine code are never opened, and no sentence of theirs is copied.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dashboard import auto_gate, ideas, spec  # noqa: E402

LIBRARY = ROOT / "library"
OUT = LIBRARY / "facts.json"
LETTER = {"T": "trend", "M": "momentum", "B": "breakout", "P": "pullback", "R": "mean_reversion", "V": "volume", "O": "volatility",
          "S": "seasonality", "F": "funding_positioning", "X": "other"}
MISSING = {
    "book": "needs every trade or the waiting orders, not only candles", "breadth": "needs the prices of a whole list of stocks",
    "chart": "is a way to draw, not a signal", "dates": "needs a list of dates that candles do not hold",
    "hindsight": "draws finished moves again afterwards: nobody saw it that way at the time",
    "history": "needs more than 300 candles of history", "maths": "needs heavier or less certain maths than a strategy may hold",
    "model": "needs a trained model", "new": "nobody has looked at it yet", "options": "needs option prices",
    "other": "needs the prices of another market", "outside": "needs data the app does not read",
    "rare": "hardly occurs in markets that never close", "rule": "has no single agreed rule: people read it by eye",
    "small": "needs candles smaller than 4 hours", "unclear": "its description does not say how it is worked out",
    "use": "is about testing or display, not a signal",
}

#: slugs | helpers | families | speed | our line | candle sizes, when not all | inputs, when it needs any
BUILDABLE = """
# trend: averages
sma | sma | T | medium | The plain average price of the last candles; price above it means the average buyer is in profit.
ema | ema | T | medium | An average that gives new prices more weight, so it turns sooner than a plain one.
wma | wma | T | medium | An average whose weights fall in a straight line from the newest candle to the oldest.
rma | smooth | T | slow | Wilder's slow average, the one inside RSI and ATR.
dema | dema | T | fast | Takes an average of the average away again to lose most of its lag.
tema | tema | T | fast | Three stacked averages combined so that hardly any lag is left, at the price of more false turns.
hma | hma,wma | T | fast | A smooth average that turns within a few candles of price.
kama | kama,efficiency_ratio | T | medium | An average that hurries in a straight move and nearly stops in a sideways one.
vwma | vwma | T,V | medium | An average that leans to the prices where most was traded.
volume-adjusted-ma elastic-volume-weighted-ma | vwma,volumes | T,V | medium | An average whose pace follows how much is traded.
lsma | linreg | T | fast | The end of a straight line fitted to the last candles, used as an average.
zlema | ema,closes | T | fast | An EMA fed with a price that is pushed ahead by its own lag.
t3 coral-trend | smooth,dema | T | medium | Six smoothings in a row with a correction for lag: very calm, still fairly quick.
alma gaussian-filter sine-weighted-ma triangular-ma swma windowed-fir-smoothing | wma,closes | T | medium | An average with bell-like weights, so that no single candle at either end makes it jump.
trama | highest,lowest,ema | T | medium | An average that only moves on when price makes new highs or lows.
vidya | ema,stdev | T | medium | An EMA whose pace follows how strongly price is moving.
frama | ema,highest,lowest | T | medium | An EMA that is quick when the price path is smooth and slow when it is ragged.
mcginley-dynamic | closes,ema | T | medium | An average that adjusts its own pace to how far price has run from it.
geometric-ma harmonic-ma | closes,sma | T | medium | An average made with products or reciprocals; close to a plain one, a little lower.
adaptive-lookback-ma adaptive-parameter-technique adaptive-parameterization | efficiency_ratio,ema,realised_vol | T | medium | A setting that follows the market: short in a clear move, long in a noisy one.
ma-envelope envelope | sma,ema | R,T | medium | An average with lines a fixed percent away on both sides; the outside is where price is stretched.
ma-of-ma | smooth | T | medium | An average of an average, to calm it once more.
displaced-ma | sma,ema | T | medium | An average read some candles late on purpose, so that small dips do not touch it.
golden-cross death-cross | sma,crossed_above,crossed_below | T | slow | The 50-candle average crossing the 200-candle one: a slow switch between up and down markets.
moving-average-crossovers | ema,sma,crossed_above,crossed_below | T | medium | A quick average crossing a slow one marks a change of direction.
ma-ribbon rainbow-ma-stack guppy-gmma | ema | T,P | medium | Several averages at once: fanned out in order means a healthy trend, tangled means none.
ma-slope-filter | ema,slope | T | medium | Trade only in the direction in which the average itself is sloping.
dynamic-s-r-via-ma | ema,atr_active | P,T | medium | In a trend price often turns near a much-watched average; a touch is a place to join.
# trend: filters, events, lines
butterworth-filter ehlers-supersmoother ultimate-smoother | super_smoother | T | medium | A filter from sound engineering that removes short wiggles with little lag.
decycler roofing-filter ehlers-bandpass-filter | super_smoother | T,R | medium | Two filters in a row keep only swings of a chosen length and drop the rest.
laguerre-filter | closes | T | medium | A smoothing chain of four steps that needs very few candles.
ehlers-instantaneous-trendline | super_smoother,ema | T | medium | A trend line with the short cycle taken out of it.
order-statistic-filters | closes,sma | T | medium | The middle value of the last candles instead of their average, so one spike does not move it.
breakout | donchian,highest,lowest,volume_zscore | B | medium | A close beyond the range of the last candles: the crowd that sold there is now wrong.
continuation | ema,atr_active | T,P | medium | After a pause a trend goes on more often than it turns; the entry is the end of the pause.
pullback | ema,rsi,atr_active | P,T | medium | A dip against a clear trend gives a better price and a nearer stop.
retest | swings,donchian,atr_active | B,P | medium | After a break price comes back to the broken level; holding there confirms the break.
reversal | swings,rsi,structure | R | medium | Signs that a move is ending: a failed new extreme followed by a break the other way.
climactic-moves | volume_zscore,true_range,atr_active | R,V | fast | A very large candle on very large volume, often the last rush of late buyers or sellers.
trend-acceleration-inflection | roc,slope | M,T | medium | Watches whether the slope itself gets steeper or flatter.
trend-exhaustion | streak,rsi,atr_active | R | medium | Counts how long and how far a move has gone without a rest.
trendline | swings | T,B | medium | A straight line through confirmed lows or highs; a close beyond it says the pace has changed.
parallel-channel | swings,linreg | T,R | medium | Two parallel lines around a trend: near one side it is stretched, beyond it it is breaking.
linear-regression-channel standard-error-channel polynomial-regression-band | linreg,slope,stdev | T,R | medium | A fitted line with bands around it by how far price usually strays from it.
linear-regression | linreg,slope,r_squared | T | medium | The straight line that fits the last candles best: its slope is the trend, its fit is the quality.
andrews-pitchfork speed-resistance-lines fan-principle | swings,zigzag | T,P | medium | Lines drawn from three confirmed turning points that show where a trend should slow down.
# trend: strength and systems
adx-dmi-system | adx | T | medium | Measures how strong a trend is and which side drives it, whatever its direction.
aroon | aroon | T,B | medium | How recently the last high and the last low were made: fresh highs and old lows are an uptrend.
correlation-trend-indicator | correlation,closes | T | medium | How closely price follows a rising straight line, from -1 to 1.
higher-timeframe-trend-filter | higher_candles,ema | T,P | slow | Take trades only in the direction of the larger candles.
kaufman-efficiency-ratio | efficiency_ratio | T | medium | Net distance over distance walked: near 1 the market trends, near 0 it wanders.
r-squared-trend-fit | r_squared,slope | T | medium | How well a straight line describes price: a high value means an orderly trend.
random-walk-index | highs,lows,atr_active | T | medium | Asks whether price has gone further than chance would take it.
trend-intensity-index vertical-horizontal-filter trend-quality-composites | sma,efficiency_ratio,adx | T | medium | Scores how one-sided the last candles were, to tell a trend from a range.
trend-regime-label trend-range-classifiers market-efficiency-and-regime-persistence-measures | adx,choppiness,efficiency_ratio,ema | T,R | medium | Names the market up, down or sideways first, so that each rule is used only where it fits.
vortex | true_range,highs,lows | T | medium | Compares upward and downward swings from candle to candle; the larger one names the trend.
weinstein-stage-analysis | sma,slope,donchian | T,B | slow | Four stages around a 30-week average: base, rise, top, fall. Buy only the start of the rise.
alligator bill-williams-profitunity gator-oscillator | smooth,typical | T,B | medium | Three slowed averages: twisted together the market sleeps, spread apart it trends.
atr-trailing-regime range-filter halftrend nrtr | atr_active,closes | T | medium | A line that follows price at a distance of some ATRs and flips when price crosses it.
trend-magic | cci,atr_active | T,M | medium | The sign of CCI picks the side; a line one ATR from price then only moves with the trend.
supertrend | supertrend | T | medium | A stop line a few ATRs from price that also names the trend; it flips when a close goes through it.
chandelier-stop chande-kroll-stop | atr_active,highest,lowest | T,B | medium | A stop hung some ATRs under the highest high since entry.
donchian-trend-rules donchian-channels | donchian,atr_active | B,T | slow | Buy a new high of many candles, leave at a new low of fewer: the classic breakout rule.
donchian-width | donchian,percentile_rank | O,B | medium | How wide the range of the last candles is; very narrow ones come before large moves.
gann-hilo-activator | sma,highs,lows | T | medium | Averages of highs and of lows that swap places when price closes through them.
parabolic-sar | parabolic_sar | T | medium | A stop that closes in faster the longer a trend lasts.
ichimoku-system ichimoku-signals | ichimoku | T,P | medium | Five lines from the middles of ranges: a cloud for the trend, two lines for the timing.
# momentum
rsi | rsi | R,M | medium | Compares average gains with average losses, 0 to 100: extremes show a stretched market.
rsi-2 | rsi,sma | R | fast | A two-candle RSI that finds sharp dips inside a longer uptrend.
connors-rsi | rsi,streak,percentile_rank | R | fast | Joins a short RSI, the length of the run and the rank of the last move into one score.
stochastic-rsi | rsi,highest,lowest | R,M | fast | Where RSI stands in its own recent range: quicker and noisier than RSI.
rsi-bands rsi-range-rules cardwell-positive-negative-reversals | rsi | T,P | medium | In an uptrend RSI lives higher, in a downtrend lower; the shifted range names the trend.
rsi-failure-swing oscillator-swing-failure | rsi,swings | R | medium | The oscillator fails to pass its last extreme and then breaks its own dip.
adaptive-dynamic-rsi dynamic-momentum-index | rsi,realised_vol | R,M | medium | An RSI whose length or limits follow how wild the market is.
laguerre-rsi | closes | R,M | fast | An RSI made on a short smoothing chain, so it reacts within a few candles.
rsi-of-other-sources | rsi,obv,typical | M,V | medium | An RSI of volume or another line instead of price.
stochastic-oscillator | stochastic | R,M | fast | Where the close sits in the recent range: near the top buyers rule, near the bottom sellers.
double-stochastic dss-bressert premier-stochastic adaptive-stochastic | stochastic,smooth,highest,lowest | R,M | fast | A stochastic smoothed or taken twice to make its turns cleaner.
stochastic-momentum-index | highest,lowest,smooth | R,M | medium | How far the close is from the middle of the range, smoothed twice.
stochastic-pop | stochastic,donchian | B,M | fast | Buys strength when the stochastic goes above 80 instead of selling it.
williams-percent-r | williams_r | R,M | fast | How far the close is below the high of the range, -100 to 0.
cci woodies-cci-conventions | cci | M,R | medium | How far price is from its average, measured in its usual distance.
macd | macd,crossed_above,crossed_below | M,T | medium | The gap between a quick and a slow average, with a signal line for the timing.
apo ppo osma impulse-macd macd-v zero-lag-macd | macd,ema,atr_active | M,T | medium | A MACD in another unit or with less lag: percent of price, ATRs or only the histogram.
volume-weighted-macd | vwma,smooth | M,V | medium | A MACD of averages weighted by volume, so busy candles count more.
schaff-trend-cycle | macd,highest,lowest | T,M | fast | A stochastic of the MACD, to see a new trend some candles sooner.
awesome-oscillator accelerator-oscillator | sma,highs,lows | M | medium | The gap between a 5 and a 34-candle average of the middle price.
5-35-oscillator | sma,closes | M | medium | A short average minus a long one: how far the recent push goes beyond the longer one.
momentum roc | roc | M,T | medium | Price now against price some candles ago: what has gone up tends to go on for a while.
roc-of-roc | roc | M | fast | The change of the change: shows a push getting stronger or weaker before price turns.
know-sure-thing coppock-curve special-k | roc,smooth | M,T | slow | Several rates of change added together, so that short and long pushes must agree.
trix | smooth,roc | M,T | medium | The rate of change of an average smoothed three times.
true-strength-index ergodic-oscillator | smooth,closes | M | medium | Price changes smoothed twice and divided by their size: a calm measure of push.
chande-momentum-oscillator | closes | M,R | medium | Gains minus losses over their sum, -100 to 100, without smoothing.
detrended-price-oscillator disparity-index pretty-good-oscillator | sma,atr_active | R | medium | How far price has run from its average, in percent or in ATRs.
psychological-line | closes | R,M | medium | The share of the last candles that closed higher.
chande-forecast-oscillator | linreg,closes | R,M | medium | How far the close is from where the fitted line expected it.
fisher-transform inverse-fisher-transform | highest,lowest,closes | R | fast | Reshapes the place in the range so that turning points become sharp peaks.
cyber-cycle even-better-sinewave center-of-gravity reflex-trendflex | super_smoother,closes | R,T | fast | Filters price down to its short cycle and trades the turns of that cycle.
ultimate-oscillator | true_range,lows,closes | R,M | medium | Buying pressure over three lengths at once, so that one short burst does not decide.
relative-vigor-index balance-of-power qstick intraday-momentum-index | closes,sma,smooth | M | medium | How far candles close from where they opened: strong closes show who is in charge.
relative-momentum-index | closes,smooth | M,R | medium | An RSI of the change over several candles instead of one.
elder-ray | ema,highs,lows | T,P | medium | How far buyers push above the average and sellers below it.
elder-impulse-system | ema,macd | M,T | medium | Trades only while the slope of the average and the MACD histogram point the same way.
qqe | rsi,smooth | M,T | medium | A smoothed RSI with a trailing line of its own.
traders-dynamic-index | rsi,smooth,stdev | M,T | medium | An RSI with bands and two averages of itself, to read trend, push and calm in one place.
wave-trend-oscillator | typical,ema,smooth | R,M | medium | A smoothed distance of price from its average, read like an RSI.
polarized-fractal-efficiency | closes,smooth,efficiency_ratio | T | medium | How straight the path of price was, with the sign of its direction.
rainbow-oscillator | sma,smooth,highest,lowest | T,R | medium | Where price stands against a stack of averages of averages.
swing-index accumulative-swing-index | true_range,closes | T,B | medium | Scores each candle by its close, open and range, and adds the scores up.
divergence-variants-and-confirmation regular-bullish-bearish-divergence | divergences,rsi,macd | R | medium | Price makes a new extreme and momentum does not: the push behind it is getting weaker.
hidden-divergence | divergences,rsi | P,T | medium | Price holds a higher low while momentum dips lower: a rest inside the trend.
overbought-oversold | rsi,stochastic,percentile_rank | R | medium | A move that went too far too fast often gives a part back.
centerline-regime | rsi,macd | T,M | medium | Which side of its middle line an oscillator is on names the trend.
embedded-readings | rsi,stochastic | T,M | medium | An oscillator that stays at its extreme shows strength, not a turn.
momentum-expansion-vs-contraction momentum-thrust | roc,percentile_rank,volume_zscore | M,B | fast | A sudden jump in the speed of price that starts a move rather than ends one.
oscillator-of-oscillator | rsi,smooth,highest,lowest | R,M | fast | One oscillator worked out on another, for earlier and noisier turns.
composite-oscillators confluence-and-scoring-systems | rsi,macd,adx,percentile_rank | M,T | medium | Several measures turned into one score; it helps only when they measure different things.
# volatility
atr atr-bands atr-based-stop-distance starc-bands | atr_active,sma | O,T | medium | The usual size of a candle: the measure for a stop, a target or a band that fits the market.
atr-expansion-contraction range-expansion-contraction volatility-ratio average-daily-range | atr_active,true_range,percentile_rank | O,B | medium | Compares today's range with the usual one: quiet times and loud times follow each other.
bollinger-bands percent-b | bollinger | R,O | medium | Bands two standard deviations from an average: outside them price is unusual for now.
bollinger-band-tag-reversion | bollinger,adx,rsi | R | medium | Fades a touch of the outer band back to the middle, only while the market has no trend.
band-walk double-bollinger-zones | bollinger | T,M | medium | Price that keeps closing near the outer band is strong; stay with it while it does.
bandwidth | bollinger,percentile_rank | O,B | medium | How wide the bands are against their own past: very narrow means a move is being stored up.
bollinger-squeeze ttm-squeeze squeeze-release-direction | bollinger,keltner,linreg | O,B | medium | The bands shrink inside a calmer channel and then open: enter on the side it opens to.
keltner-channels | keltner | T,B | medium | An average with bands made of ATRs: closes outside it show real strength.
acceleration-bands fibonacci-bollinger-bands sve-bands projection-bands | bollinger,highs,lows,linreg | R,B | medium | Another way to set bands around an average, by candle range, fixed ratios or slope.
choppiness-index | choppiness | T,R | medium | Tells a market that goes somewhere from one that goes back and forth.
damiani-volatmeter waddah-attar-explosion | atr_active,stdev,macd,bollinger | O,B | medium | Says whether there is enough movement now to be worth a trend trade.
nr4-nr7-narrow-range-bars | highs,lows,true_range | O,B | fast | The narrowest candle of the last four or seven: the next larger move often starts there.
volatility-breakout | atr_active,true_range | B,O | fast | Enters when price goes a set share of the last range away from the open or the close.
volatility-contraction-pattern compression-into-level | swings,atr_active,volume_zscore,donchian | B,O | slow | Each dip is smaller than the last while volume dries up under a level.
volatility-regime-classification volatility-regime-switches volatility-switch volatility-percentile-rank | realised_vol,percentile_rank | O | medium | Ranks today's movement against its own past, to choose calm or wild rules and sizes.
weekend-overnight-volatility-profile | calendar,true_range | O,S | medium | Movement differs by day and hour; weekends are thinner for most markets.
close-to-close-historical-volatility realized-volatility standard-deviation | realised_vol,stdev | O | medium | How much closes usually move, the base of every size and band.
ewma-volatility | smooth,closes | O | medium | Volatility that gives the newest moves more weight.
parkinson-estimator garman-klass-estimator rogers-satchell-estimator yang-zhang-estimator garman-klass-yang-zhang-hybrid volatility-estimators | realised_vol | O | medium | Volatility from the whole candle, not only its close, so fewer candles are enough.
chaikin-volatility mass-index | highs,lows,ema | O,R | medium | Watches the high to low range swell and shrink, for a turn after a bulge.
standard-deviation-channel-width volatility-of-volatility | stdev,realised_vol | O | medium | How restless the volatility itself is.
relative-volatility-index | stdev,smooth,closes | O,M | medium | An RSI of volatility: whether the movement comes with rising or falling closes.
the-range-indicator | true_range,closes,highest,lowest | O,T | medium | Compares the range inside candles with the move from close to close.
ulcer-index | highest,closes | O | medium | How deep and how long price has been under its last high.
williams-vix-fix | highest,lows,bollinger | R,O | medium | A fear gauge from price alone: how far the low is under the recent highest close.
expected-move | realised_vol,atr_active | O,R | medium | How far price usually goes in a given time, from its own past moves (the version from option prices is not available).
jump-detection outlier-detection | realised_vol,zscore | O,R | fast | Marks a single move far larger than its neighbours, and treats it apart.
# volume
obv | obv | V | medium | Adds volume on up closes and takes it off on down closes, to show whether money comes or goes.
obv-divergence volume-divergence | obv,divergences,volumes | V,R | medium | Price makes a new extreme and volume does not follow.
accumulation-distribution-line chaikin-oscillator williams-a-d intraday-intensity | volumes,highs,lows,closes,smooth | V | medium | Volume counted by where each candle closed in its own range.
chaikin-money-flow twiggs-money-flow | cmf | V,T | medium | Whether closes near the high or near the low came with more volume.
money-flow-index | mfi | V,R | medium | An RSI that also counts how much was traded.
ease-of-movement bill-williams-market-facilitation-index | volumes,highs,lows,smooth | V | medium | How far price moves for the volume it takes: easy moves meet little resistance.
force-index | volumes,closes,smooth | V,M | fast | The price change times the volume: how much weight is behind a move.
klinger-volume-oscillator volume-flow-indicator demand-index | volumes,typical,ema,smooth | V,M | medium | Long and short money flow compared, to see it turn before price does.
negative-volume-index positive-volume-index | volumes,closes,ema | V,T | slow | Follows price only on quiet days, or only on busy ones, to separate two kinds of trader.
price-volume-trend volume-price-trend | volumes,closes | V | medium | Like OBV, but a large price change counts for more than a small one.
price-zone-oscillator volume-zone-oscillator | volumes,closes,ema | V,R | medium | The share of volume or price that went up, smoothed to a -100 to 100 scale.
weis-wave-volume | zigzag,volumes | V | medium | Adds volume up per price wave, to compare effort with result.
relative-volume volume-spike volume-dry-up | volume_zscore,volumes | V,B | fast | Today's volume against the usual: a real move has more, a tired one less.
volume-oscillator pvo | volumes,ema | V | medium | A quick average of volume against a slow one: interest is rising or falling.
volume-at-breakout volume-signature-per-pattern breakout-confirmation | volume_zscore,donchian | B,V | medium | A break with much volume holds more often than one without.
up-down-volume-ratio | volumes,closes | V | medium | Volume of rising candles over volume of falling ones.
pocket-pivot | volumes,closes,sma | V,B | medium | An up day with more volume than any down day of the last ten.
churn better-volume-classifications | volumes,true_range,volume_zscore | V,R | fast | Much volume and little progress: someone large is taking the other side.
vpci | vwma,sma,volumes | V,T | medium | The gap between volume-weighted and plain averages shows whether volume agrees with price.
volume-profile point-of-control value-area high-low-volume-nodes | volume_profile | V,R | slow | How much was traded at each price: busy prices attract, empty ones are crossed quickly. An estimate from candles.
profile-shape-taxonomy value-migration | volume_profile,higher_candles | V,T | slow | Whether the busiest price moves up, down or stays from one stretch to the next.
rolling-vwap | vwma | V,R | medium | The average price paid over the last candles, by volume.
anchored-vwap anchored-vwap-as-level anchored-ma | vwap,swings,period_levels | V,P | slow | The average price paid since a chosen start, such as a swing or a new month.
periodic-vwaps | calendar,typical,volumes | V,P | slow | The average price paid since the start of the week or month.
vwap-bands | vwma,stdev,adx | V,R | medium | Distance from the average price paid: fade it in a range, follow it in a trend.
midpoint-half-back-of-session | period_levels | P,R | medium | The middle of yesterday's range splits the buyers' half from the sellers' half.
volume-spread-analysis no-demand-no-supply-bars stopping-volume climactic-action vsa-test-bar strength-weakness-background effort-vs-result | volume_zscore,true_range,closes | V,R | fast | Reads range, close and volume of a candle together: large effort with a small result is a warning.
# levels
support-level resistance-level s-r-zone | swings,liquidity_levels,atr_active | R,B | medium | A price where the market turned before, wide enough to be a zone and not a line.
role-reversal | swings,donchian | B,P | medium | A broken ceiling becomes a floor when those who sold there buy back.
round-numbers | closes,atr_active | R,B | medium | Orders gather at prices like 100 or 50,000, so price often stalls or jumps there.
level-freshness-and-decay level-interaction-rules zone-scoring-and-refinement | swings,liquidity_levels,volume_zscore | R,B | medium | A level is worth less each time it is touched; counts the touches and how price left it.
supply-and-demand-zones | true_range,atr_active,swings | R,P | medium | The small base before a strong move; the first return to it is the trade.
prior-period-levels | period_levels | B,R | medium | Yesterday's, last week's or last month's extremes and close: many traders place orders there.
period-opens | period_levels | T,B | medium | Above the open of the week or month buyers are ahead in it, below it sellers.
monday-range | period_levels,calendar | B,R | medium | What Monday covers often frames the days after it: fade its edges or trade the break.
pivot-points floor-pivots fibonacci-pivots camarilla woodie-pivots | pivot_levels | R,B | medium | Levels worked out from yesterday's high, low and close, known before the day begins.
5-0 abcd bat butterfly crab cypher gartley harmonic-patterns shark three-drives harmonic-and-fib-ratio-set | zigzag | R | slow | Four or five turning points whose lengths fit published ratios; rare, and the exact limits matter.
central-pivot-range | period_levels | T,B | medium | A narrow band around yesterday's average price: narrow days often lead to a trend day.
fib-retracement golden-pocket | zigzag,swings | P | medium | After a move price often gives back a third to two thirds before it goes on.
fib-extension fib-projection | zigzag | B,T | medium | Targets at set multiples of the last swing.
fib-clusters | zigzag,swings | P,R | slow | Prices where ratios of several swings meet.
wickless-candle-levels | highs,lows,closes | R,P | medium | A candle without a wick on one side leaves a price that is often visited again.
murrey-math-levels | highest,lowest | R | slow | The recent range cut into eighths, with the outer ones as turning zones.
tirone-levels | highest,lowest,closes | R | slow | Thirds of the recent range as support and resistance.
# market structure
swing-high-low williams-fractal pivot-strength | swings | B,R | medium | A high with lower highs on both sides, known only some candles later. The base of all structure.
swing-structure-grammar dow-theory swing-magnitude-filters zigzag-structure strong-vs-weak-swings | swings,zigzag,structure | T | medium | Higher highs and higher lows are an uptrend; the first broken low ends it.
break-of-structure | structure | T,B | medium | A close beyond the last confirmed swing in the direction of the trend: it goes on.
change-of-character | structure | R | medium | The first close beyond a swing against the trend: it may be turning.
structure-invalidation | structure,swings | X | medium | The price at which the idea is wrong, taken from the last swing.
internal-vs-external-structure multi-timeframe-structure-alignment fractal-nesting | swings,structure,higher_candles | T,P | medium | Small swings inside large ones: trade the small turn only with the large trend.
impulse-leg corrective-leg expansion-retracement-consolidation-cycle | zigzag,atr_active,efficiency_ratio | T,P | medium | Strong legs one way, weak ones the other: join at the end of a weak one.
measured-move measured-move-up-down measure-rule | zigzag | T,B | medium | The second leg is often about as long as the first; used for a target.
1-2-3-reversal | swings | R,B | medium | A new extreme, a bounce and a weaker second try; enter when the bounce level breaks.
livermore-pivotal-point swing-breakout-sequence | swings,donchian,volume_zscore | B | medium | Waits for price to pass a known turning point and hold beyond it.
swing-failure-pattern turtle-soup false-breakout deviation-above-below-range | donchian,swings,liquidity_levels | R | fast | Price passes an old high or low and closes back inside: those who bought the break are trapped.
bar-counting-h1-h2 | ema,highs,lows | P,T | fast | In a trend, buys the second attempt to leave a pullback.
breakout-pullback-continuation | donchian,ema,atr_active | B,P | medium | Break, first dip, then on: enters at the dip instead of the break.
trading-range trading-range-position | donchian,choppiness,adx | R,B | medium | A sideways market between two prices: buy low in it, or wait for the end of it.
parabolic-phase | roc,slope,atr_active | R,M | medium | A rise that gets steeper and steeper, which ends suddenly.
# smart money words for the same things
fair-value-gap fvg-behavior-rules consequent-encroachment | fair_value_gaps | P,R | fast | A gap left by a fast three-candle move, which price often trades back into.
inversion-fvg | fair_value_gaps | R | medium | A gap that price closed right through and that now holds from the other side.
implied-fvg balanced-price-range immediate-rebalance volume-imbalance | highs,lows,closes,fair_value_gaps | P,R | fast | A close relative of the three-candle gap, measured on bodies, overlaps or the first touch.
bullish-bearish-order-block order-block-anatomy-and-refinement reclaimed-order-block | order_blocks | P | medium | The last opposite candle before a move that broke structure; price often returns to it once.
breaker-block mitigation-block propulsion-block | order_blocks,structure | P,R | medium | An order block that failed or was used, read as a level from the other side.
rejection-block | swings,highs,lows,closes | R | fast | A long wick at a swing: the price range that was refused.
unicorn | order_blocks,fair_value_gaps,structure | P | medium | A failed order block and a gap at the same price.
buy-side-liquidity sell-side-liquidity liquidity-pool equal-highs-lows-as-liquidity | liquidity_levels,swings | R,B | medium | Stops gather above old highs and under old lows, most of all where several are level.
liquidity-sweep inducement | liquidity_levels,swings | R | fast | Price runs through a line of stops and comes back at once.
draw-on-liquidity internal-vs-external-range-liquidity low-resistance-vs-high-resistance-liquidity-runs | liquidity_levels,swings,fair_value_gaps | T,B | medium | The next untouched high or low as the likely target.
displacement | true_range,atr_active,fair_value_gaps | M,B | fast | A burst of large candles one way that leaves gaps behind.
change-in-state-of-delivery smart-money-reversal | closes,liquidity_levels,structure | R | fast | After a sweep, a close beyond the open of the run that made it.
candle-range-theory | highs,lows,closes,higher_candles | R | fast | A candle takes out one end of the one before and closes back in: the other end is the target.
model-2022 smart-money-concepts | liquidity_levels,structure,fair_value_gaps,order_blocks | R,P | medium | Sweep, break of structure, then entry at the gap or block left behind.
premium-and-discount | swings,highest,lowest | P,R | medium | Buy only in the lower half of the current range, sell only in the upper half.
optimal-trade-entry | zigzag,structure | P | medium | Enters after about two thirds of the last leg was given back.
standard-deviation-projections | swings,zigzag | X | medium | Targets at whole multiples of the first leg of a turn.
new-day-opening-gap new-week-opening-gap opening-gap weekend-gap | calendar,period_levels | R,S | medium | The jump between one close and the next open; for stocks that trade day and night it forms while the real market is shut. | | market_open
# patterns
candlestick-patterns doji hammer shooting-star bullish-bearish-engulfing engulfing-bar harami dark-cloud-cover piercing-line marubozu morning-star evening-star three-white-soldiers three-black-crows tweezer-top-bottom | candle_patterns,atr_active | R | fast | One to three candles whose shape shows a sudden change of mind; worth something only at a level.
inverted-hammer hanging-man dragonfly-doji gravestone-doji spinning-top high-wave-candle belt-hold matching-low-high | candle_patterns,highs,lows,closes | R | fast | A single candle told by its body and wicks, read by what came before it.
rising-falling-three-methods | highs,lows,closes,sma | T,P | fast | A long candle, a few small ones that stay inside it, then a new close beyond it: the rest is over.
three-inside-up-down three-outside-up-down | candle_patterns,closes | R | fast | A two-candle shape that the next candle must confirm.
inside-bar | candle_patterns,highs,lows | B,O | fast | A candle inside the one before: a short rest, traded on the side it breaks.
outside-bar key-reversal pin-bar wide-range-bar exhaustion-bar | candle_patterns,true_range,atr_active | R,M | fast | One candle that takes both sides or refuses a price; its close names the winner.
two-bar-reversal three-bar-reversal hikkake classic-bar-setups the-strat | candle_patterns,highs,lows,closes | R,B | fast | Two or three candles that trap one side and then go the other way.
double-top-bottom triple-top-bottom double-bottom-base | swings,liquidity_levels | R | slow | The same price refuses the market twice or more; enter when the level between them breaks.
head-and-shoulders inverse-head-and-shoulders three-rising-valleys-falling-peaks | swings | R | slow | Three turning points in a row that show a trend losing its strength.
bull-bear-flag pennant high-tight-flag channel-continuation | roc,donchian,atr_active,volume_zscore | B,T | medium | A steep move, a short quiet drift, then the same way on.
rectangle flat-base | donchian,choppiness,volume_zscore | B | slow | A long level range; the trade is the close outside it.
ascending-descending-symmetrical-triangle rising-falling-wedge broadening-formation | swings,slope | B | slow | Highs and lows that run towards or away from each other until one side gives in.
v-top-v-bottom spike-and-channel | roc,atr_active,rsi | R,M | medium | A very fast move and its equally fast answer.
dead-cat-bounce | roc,rsi,sma | T,R | medium | A weak rise after a hard fall, sold when it stalls.
gap-and-go gap-fill common-gap breakaway-gap runaway-gap exhaustion-gap | calendar,period_levels,volume_zscore | R,B | fast | A jump from one session to the next: small ones usually close, large ones on volume often run. Rare where trading never stops. | | market_open
# wyckoff
spring upthrust upthrust-after-distribution | donchian,volume_zscore,swings | R | medium | A short break under a range that fails on little volume, or the same above it.
shortening-of-the-thrust | zigzag,volumes | R,V | medium | Each push goes less far than the last one.
markup-and-markdown | structure,ema | T | slow | The trending part between two ranges: hold it, do not fade it.
# statistics
z-score | zscore | R | medium | How unusual a value is in its own recent past, in standard deviations.
percentile-rank min-max-scaling sigmoid-softmax-transforms | percentile_rank,highest,lowest | X | medium | Puts any measure on one scale from low to high, so that markets can be compared.
streak-analysis | streak | R,M | fast | After several closes the same way the next one is slightly less or more likely to follow; test which.
autocorrelation | correlation,roc | M,R | medium | Whether moves tend to be followed by the same or the opposite move, which picks between trend and fade.
polynomial-regression | linreg,slope,closes | T,R | medium | A fitted curve through the last candles, always refitted: only its newest point was known.
kalman-filter exponential-smoothing-forecasts | smooth,ema,slope | T | medium | Splits price into a slow line and the noise around it, using past candles only.
kernel-regression | closes,wma,stdev | R,T | medium | An average with bell-shaped weights; the well-known drawing looks ahead, so only past candles may be used.
distribution-moments distribution-of-returns-profiling | roc,stdev,percentile_rank | R,O | slow | Whether large moves come more often on one side than on the other.
hurst-exponent fractal-dimension | closes,highs,lows | T,R | slow | Tells whether price tends to go on or to turn back at a given length.
change-point-detection | zscore,closes | B,O | medium | Adds up small deviations until they say that the average itself has moved.
probability-cones volatility-cones | realised_vol,percentile_rank | O,R | medium | The range in which price should be after some candles, from its own volatility.
# time
day-of-week-effects | calendar | S | fast | Some weekdays are better than others for some markets; needs a reason and many weeks.
tax-loss-selling-season | calendar,roc,highest | S,R | slow | Losers of the year are sold in December for tax reasons and often bought back in January.
turn-of-month-effects | calendar | S | medium | Money that arrives around the first of the month buys in the same few days.
month-of-year-seasonality sell-in-may january-effect santa-claus-rally | calendar | S | slow | A time of year with its own habit. One case a year, so there are few to test on.
seasonality-tooling | calendar,roc | S | medium | Average result by hour, weekday or month, as far back as the candles go.
session-liquidity session-high-low-statistics trading-sessions | session_range | S,R | fast | The high and low of Asia, London or New York, and what the next session does with them. | 4h
intraday-time-of-day-effects | calendar | S | fast | The same hours of the day are often busy, quiet or one-sided. | 4h
rth-vs-eth overnight-vs-intraday-returns overnight-and-eth-levels | calendar | S,R | fast | What a stock does while its real market is shut, against what it does while it is open. | 4h | market_open
# transforms and combinations
heikin-ashi | heikin_ashi | T | medium | Averaged candles that keep one colour while a trend lasts. Never use their prices for orders.
htf-candle-overlay htf-level-proximity-filters mtf-alignment-and-confluence-scoring top-down-analysis | higher_candles,ema,period_levels | T,P | slow | The larger candles decide the direction, the smaller ones the moment.
# exits
volatility-stop fixed-stops elder-safezone-stop | atr_active | X | medium | A stop at a distance that the normal noise does not reach.
structure-stop pattern-invalidation-stop stop-placement-vs-liquidity-pools | swings,atr_active | X | medium | A stop beyond the last swing, a little further than where all others put theirs.
trailing-method-taxonomy breakeven-move-rules | atr_active,swings,supertrend | T,B | medium | A stop that follows price: gives up the last part of a move to keep most of it.
profit-target-taxonomy r-multiple-framework | atr_active,swings | X | medium | A target as a multiple of what the trade risks.
stop-and-reverse | supertrend,parabolic_sar | T | medium | Leaving one side is entering the other: always in the market, so it needs trends.
# other data the app can read
funding-rate | zscore,percentile_rank | F,R | medium | What longs pay shorts on perpetuals: an extreme shows a crowded side that must pay to stay. | | funding
open-interest | roc,zscore | F | medium | How many contracts are open: a rise with price is new money, a fall is people leaving. | | open_interest
herrick-payoff-index | typical,volumes,smooth | F,V | medium | Whether money comes in or leaves, read from price moves, trading and open contracts at once. | | open_interest
"""

#: slugs | what is missing | families | speed | our line
NOT_BUILDABLE = """
gann-box gann-fan-and-angles gann-method gann-square-of-9 gann-square-of-9-levels gann-time-cycles-anniversaries delta-phenomenon astro-cycles | rule | X | slow | A drawing or calendar method with many free choices and no agreed rule.
bessel-filter chebyshev-filters elliptic-filter savitzky-golay-filter swiss-army-knife-filter whittaker-henderson-smoother | maths | T | medium | A filter from engineering, close in effect to simpler averages.
jma mama-fama mlma uhl-adaptive-ma | maths | T | medium | An adaptive average whose exact recipe is long or not public.
ichimoku-theories | rule | T | slow | Counting candles and waves around the Ichimoku lines, read by eye.
session-vwap vwap-pinch vwap-mean-reversion-vs-trend-regimes | small | V,R | fast | The average price paid since the start of the day, for trades within the day.
constance-brown-studies elegant-oscillator firefly-oscillator rahul-mohindar-oscillator | maths | M | medium | A named oscillator whose recipe is not simple enough to rebuild with certainty.
dominant-cycle-measurement dominant-cycle-detection autocorrelation-periodogram sinewave-indicator hilbert-transform fft-spectral-analysis maximum-entropy-spectrum hurst-cycle-analysis fixed-time-cycles fib-time-tools long-horizon-calendar-cycles | maths | R | medium | Looks for a steady rhythm in price; markets rarely keep one long enough to trade it.
kernel-density-estimation quantile-regression hodrick-prescott-filter arima-forecasts loess-smoothing signal-decomposition wavelet-decomposition garch-family-clustering entropy-measures stationarity-and-efficiency-tests | maths | X | slow | A statistical model that has to be fitted anew on every candle.
monte-carlo-price-paths resampling-tests | maths | X | slow | Thousands of drawn price paths, for judging risk rather than for a signal.
in-sample-out-of-sample-split parameter-stability | use | X | slow | A way to check a strategy, which the app already does; it gives no signal.
beta correlation cointegration lead-lag-detection pairs-trading-stack | other | R | medium | Compares one market with another one.
volatility-signature-plot kase-studies volatility-term-structure | maths | O | slow | A study of volatility over many lengths, not a simple signal.
event-driven-volatility macro-event-days expiration-effects futures-roll-dates buyback-blackout-windows pre-holiday-drift | dates | S | medium | Depends on a list of dates that candles do not hold.
crypto-halving-cycle crypto-cycle-models asset-class-seasonality | history | S | slow | A rhythm of years, with too few cases to test.
all-time-and-52-week-extremes | history | B | slow | A new high of a whole year has no trapped sellers above it.
opening-range-and-orb acd-method defining-range gap-rules-interaction session-open-close-behaviors | small | B,S | fast | Trades the break of the first minutes or the first hour of a session.
killzones ict-macros ict-time-anchors ict-session-ranges quarterly-theory silver-bullet judas-swing session-and-weekly-profiles seek-and-destroy-profile one-shot-one-kill | small | S,R | fast | Setups tied to set minutes or hours of the trading day.
accumulation-manipulation-distribution market-maker-models institutional-order-flow ipda-and-price-delivery-theory pd-arrays | rule | R | medium | A story about how a day or a trend unfolds, without one agreed rule.
smart-money-technique-divergence | other | R | fast | Two related markets, of which only one makes a new extreme.
trendline-liquidity | rule | R | medium | Stops along a drawn trend line, which each person draws in another way.
initial-balance day-type-taxonomy open-types one-timeframing rotation-factor spike-rules 80-percent-rule single-prints tpo-profile poor-high-poor-low excess unfinished-auction | small | V,B | fast | Reads how one trading day builds up, half hour by half hour.
auction-market-theory auction-failure balance-vs-imbalance responsive-vs-initiative-activity | rule | V,R | medium | A way to think about price looking for agreement; it gives no fixed rule.
naked-poc naked-poc-as-level | small | V | medium | The busiest price of an old day that was never visited again.
absorption-and-exhaustion absorption bid-ask-imbalance block-trades cumulative-volume-delta delta-divergence volume-delta delta-profile dom execution-algo-footprints footprint-concepts iceberg-detection manipulation-footprints order-book-imbalance resting-liquidity-liquidity-heatmap sweep-detection tape-reading unfinished-business trade-volume-index | book | V | fast | Reads who was buying and who was selling, trade by trade or in the waiting orders.
smart-money-index | small | V | medium | Compares the first half hour of the day with the last hour.
advance-decline-internals breadth-omens breadth-thrusts bullish-percent-index distribution-days equal-weight-vs-cap-weight-ratio follow-through-day mcclellan-oscillator new-highs-new-lows participation-divergence-at-index-highs percent-stocks-above-20-50-200-day-ma sector-breadth tick-index trin up-down-volume | breadth | T | slow | How many stocks take part in a move of the whole market.
cross-exchange-price-spread futures-basis es-fair-value-basis | other | F | fast | The gap between two prices of the same thing.
crypto-dominance exchange-and-stablecoin-flows long-short-account-ratio liquidation-clusters mvrv nvt-ratio on-chain-valuation-suite sopr whale-wallet-tracking power-law-growth-curves | outside | F | slow | Crypto data from chains or exchanges that the app does not read.
credit-spreads dxy-correlation-regimes intermarket-analysis real-yields yield-curve | other | T | slow | What bonds, the dollar or other markets say about this one.
0dte-flow-effects gamma-exposure implied-volatility max-pain max-pain-level option-strike-walls put-call-ratio risk-reversals skew-index strike-walls vanna-charm-flows vix vix-term-structure vvix gap-volatility-relation | options | O | medium | What option prices and option positions say about fear and about likely stops.
cot-analysis | outside | F | slow | What large speculators hold in futures, once a week: extremes leave few buyers or sellers.
fear-and-greed-index | outside | F,R | slow | One number for the mood of the whole crypto market: buy fear, distrust greed.
dark-pool-prints | outside | V | fast | Large stock trades made away from the exchange.
currency-strength-meter ratio-charts relative-rotation-graphs relative-strength-comparative sector-rotation-model ratio-spread-charts custom-indices-baskets currency-adjusted-charting cross-instrument-composition lead-lag-instrument-triggers | other | M | medium | How this market does against others; needs their prices as well.
bagging ensemble-voting-of-signals model-stacking logistic-signal-calibration online-incremental-learning pca bayesian-classifiers decision-trees gaussian-process-regression gradient-boosting lstm-recurrent-networks neural-networks random-forest reinforcement-learning-policies self-organizing-maps support-vector-machines gaussian-mixture-models hidden-markov-markov-switching-regimes k-means-regime-clustering spectral-clustering dynamic-time-warping-similarity knn-analog-forecasting matrix-profile | model | X | medium | Learns a rule from past data; on a few hundred candles it mostly learns noise.
alternative-bar-types equivolume kagi line-break point-and-figure renko volume-adjusted-time chart-scales | chart | T | medium | Another way to draw price, without a fixed time per candle.
point-and-figure-cause-counting | chart | T | slow | Counts columns of a chart without time to guess how far a move will go.
combination-corrections corrective-wave diagonals elliott-guidelines elliott-hard-rules fib-wave-relationships flat impulse motive-wave neowave-logic triangle truncation wave-degree-hierarchy wave-extension zigzag elliott-wave-theory | rule | T,P | slow | Counts waves in a trend; two people count the same chart in two ways.
anti-patterns bamm exotic-harmonics potential-reversal-zone prz-execution rsi-bamm wolfe-waves | rule | R | slow | Patterns of several turning points with extra steps or limits that differ by author.
dinapoli-levels fib-geometry-tools | rule | P | slow | Ratio levels chosen by eye from a chart.
curve-position level-clustering-algorithms malaysian-snr | rule | R | slow | A way to rank levels that leaves much to the reader.
abandoned-baby kicking mat-hold on-neck-in-neck-thrusting rare-candlestick-formations tri-star upside-downside-tasuki-gap island-reversal | rare | R | fast | A shape that needs price gaps, which hardly occur in markets that never close.
cup-and-handle cup-with-handle-base ascending-base ipo-base oneil-base-analysis scallop rounding-top-bottom bump-and-run-reversal complex-h-and-s diamond-top-bottom final-flag rare-reversal-patterns bart-pattern | rule | B,R | slow | A long chart shape that people see more easily than a rule does.
wyckoff-method wyckoff-accumulation-schematic wyckoff-distribution-schematic composite-man nine-buying-selling-tests re-accumulation-vs-re-distribution-diagnosis wyckoff-wave-and-volume-studies cause-and-effect supply-and-demand re-accumulation re-distribution accumulation-vs-distribution-ranges | rule | V,B | slow | The story of large traders filling their orders inside a range, read step by step by eye.
"""

#: Words in the name or description of an indicator that ask for something the app does not have. The first that fits counts.
WORDS = (
    ("model", r"machine[- ]learning|k-means|\bclusters?\b|clustering|neural|\bknn\b|nearest[- ]neighbou?r|gaussian process|\bsvm\b|\bai\b"),
    ("small", r"intrabar|lower[- ]time ?frame|\bltf\b|\b\d+[- ]?min(?:ute)?s?\b|\b\d{1,2}:\d\d\b|opening range|power hour|kill ?zones?|intraday"),
    ("book", r"(?<!institutional )order[- ]flow|footprint|bid[ /-]ask|\bdelta\b|buy(?:ing)? (?:and|vs\.?|versus) sell(?:ing)? (?:volume|pressure)|liquidations?"),
    ("other", r"(?:multiple|several|two|different|user-selected|selected) (?:symbols|tickers|assets|instruments|markets)|second (?:symbol|asset)|sector"),
    ("maths", r"monte[- ]carlo|fourier|spectral|forecast|extrapolat|entropy|bootstrap"),
    ("chart", r"\b3d\b|heat ?map|widget|polar|scatter"),
    ("history", r"all[- ]time (?:high|low)|52[- ]week|seasonal"),
)

#: What a person corrected after reading the entries. Not buildable after all, by what is missing:
NO = {
    "use": "christmas-toolkit mcdonalds-pattern luxalgo-backtester-osc luxalgo-backtester-pac luxalgo-backtester-s-o "
           "universal-signal-backtester risk-management-tool",
    "unclear": "birdies fibonacci-grid hypertrend signal-forge omni-flow-consensus predictive-channels luxalgo-oscillator-matrix "
               "luxalgo-signals-overlays luxalgo-price-action-concepts",
    "hindsight": "auto-trend-drawing price-simplification",
    "chart": "buy-sell-calendar visible-range-mean-deviation-histogram volume-grid-heatmap",
}
#: Buildable although a rule said no, or with other helpers than the rule gave: slug -> helpers, and the candle sizes when not all.
YES = {
    "fvg-sessions": ("fair_value_gaps,session_range", "4h"),
    "expanded-cloud": ("donchian,ema,atr_active", ""),
    "historical-liquidity-proximity-heatmap": ("swings,liquidity_levels,volume_zscore", ""),
    "htf-reversal-divergences": ("higher_candles,candle_patterns,divergences,rsi", ""),
    "rolling-liquidity-clusters-channel": ("highs,lows,closes,highest,lowest", ""),
    "volume-surprise": ("calendar,volumes,volume_zscore", "4h"),
}


def _table(text: str, buildable: bool) -> Dict[str, Dict]:
    out: Dict[str, Dict] = {}
    for row in text.splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        parts = [p.strip() for p in row.split("|")]
        slugs, first, families, speed, line = parts[:5]
        fact = {"buildable": buildable, "helpers": first.split(",") if buildable else [], "speed": speed, "line": line,
                "families": [LETTER[f] for f in families.split(",")], "needs": ["candles"]}
        if not buildable:
            fact["missing"] = MISSING[first]
        if len(parts) > 5 and parts[5]:
            fact["timeframes"] = parts[5].split(",")
        if len(parts) > 6:
            fact["needs"] += parts[6].split(",")
        for slug in slugs.split():
            if slug in out:
                raise ValueError(f"{slug} is in the table twice")
            out[slug] = fact
    return out


def concepts() -> Dict[str, Dict]:
    good, bad = _table(BUILDABLE, True), _table(NOT_BUILDABLE, False)
    if set(good) & set(bad):
        raise ValueError(f"in both tables: {sorted(set(good) & set(bad))}")
    return {**good, **bad}


def _unknown(row: Dict) -> Dict:
    """An entry nobody has looked at: never buildable, with a line that says only what its place in the Library says."""
    return {"buildable": False, "missing": MISSING["new"], "helpers": [], "needs": ["candles"], "speed": "medium", "families": ["other"],
            "line": f"A new entry under {str(row.get('family') or 'other').replace('-', ' ')}."}


def _asks_for(row: Dict) -> Optional[str]:
    text = f"{row.get('name') or ''}. {row.get('description') or ''}"
    return next((MISSING[why] for why, words in WORDS if re.search(words, text, re.I)), None)


def indicator(row: Dict, known: Dict[str, Dict], names: Dict[str, str]) -> Dict:
    """The facts of an indicator from the concepts it is built on. The first one gives the line, the speed and the best family."""
    links = sorted(row.get("concepts") or [], key=lambda c: not c.get("primary"))
    parts = [(c["slug"], known[c["slug"]]) for c in links if c.get("slug") in known]
    if not parts:
        return _unknown(row)
    first = parts[0][1]
    out = {"speed": first["speed"], "needs": list(dict.fromkeys(n for _, f in parts for n in f["needs"])),
           "families": list(dict.fromkeys(f for _, p in parts for f in p["families"]))[:3]}
    also = [names.get(s, s) for s, _ in parts[1:3]]
    out["line"] = first["line"] + (f" Together with {' and '.join(also)}." if also else "")
    why = next((f["missing"] for _, f in parts if not f["buildable"]), None) or _asks_for(row) \
        or (MISSING["new"] if len(parts) < len(links) else None)
    if any("timeframes" in f for _, f in parts):
        out["timeframes"] = ["4h"]
    if why:
        return {**out, "buildable": False, "missing": why, "helpers": []}
    return {**out, "buildable": True, "helpers": list(dict.fromkeys(h for _, f in parts for h in f["helpers"]))[:6]}


def make() -> Dict[str, Dict]:
    rows = {k: json.loads((LIBRARY / f"{k}s.json").read_text(encoding="utf-8")) for k in ("indicator", "concept")}
    known, names = concepts(), {c["slug"]: c["name"] for c in rows["concept"]}
    out: Dict[str, Dict] = {}
    for row in rows["concept"]:
        out[row["slug"]] = {"name": row["name"], "kind": "concept", **(known.get(row["slug"]) or _unknown(row))}
    for row in rows["indicator"]:
        slug = row["slug"]
        if slug in out:                              # the same thing twice: what the concept says counts
            out[slug] = {**out[slug], "kind": "both"}
        else:
            out[slug] = {"name": row["name"], "kind": "indicator", **indicator(row, known, names)}
    for why, slugs in NO.items():
        for slug in slugs.split():
            if slug in out:
                out[slug] = {**out[slug], "buildable": False, "missing": MISSING[why], "helpers": []}
    for slug, (helpers, sizes) in YES.items():
        if slug in out:
            out[slug] = {k: v for k, v in out[slug].items() if k not in ("missing", "timeframes")}
            out[slug].update({"buildable": True, "helpers": helpers.split(",")}, **({"timeframes": sizes.split(",")} if sizes else {}))
    return dict(sorted(out.items()))


def problems(facts: Dict[str, Dict]) -> List[str]:
    out = []
    for slug, f in facts.items():
        bad = [h for h in f["helpers"] if h not in auto_gate.INDICATORS] + [n for n in f["needs"] if n != "candles" and n not in spec.INPUT_NAMES] \
            + [x for x in f["families"] if x not in ideas.FAMILIES]
        if bad:
            out.append(f"{slug}: unknown {', '.join(bad)}")
        if f["buildable"] != bool(f["helpers"]) or f["buildable"] == ("missing" in f):
            out.append(f"{slug}: a buildable entry has helpers, any other says what is missing")
        if f["speed"] not in ("fast", "medium", "slow") or not f["families"] or not f["line"]:
            out.append(f"{slug}: speed, families or line is missing")
    return out


def text(facts: Dict[str, Dict]) -> str:
    """One entry on each line, so that a change shows as one line."""
    return "{\n" + ",\n".join(f"{json.dumps(s)}: {json.dumps(f, sort_keys=True, ensure_ascii=False)}" for s, f in facts.items()) + "\n}\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Make library/facts.json")
    ap.add_argument("--check", action="store_true", help="write nothing, fail when the file is out of date")
    ap.add_argument("--new", action="store_true", help="list the entries that are in no table")
    args = ap.parse_args(argv)
    facts = make()
    wrong = problems(facts)
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 1
    fresh = [s for s, f in facts.items() if f.get("missing") == MISSING["new"]]
    if args.new:
        print("\n".join(fresh) or "Every entry has been looked at.")
        return 0
    before = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text(facts)
        print("library/facts.json is up to date." if same else "library/facts.json is out of date: run python3 tools/library_facts.py")
        return 0 if same else 1
    OUT.write_text(text(facts), encoding="utf-8")
    build = [f for f in facts.values() if f["buildable"]]
    print(json.dumps({"entries": len(facts), "buildable": len(build), "not_looked_at": len(fresh),
                      "added": len(set(facts) - set(before)), "removed": len(set(before) - set(facts)),
                      "changed": sum(1 for s in facts if s in before and facts[s] != before[s])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
