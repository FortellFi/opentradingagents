# Silver Bullet

A Smart Money Concepts / ICT concept (Named ICT models) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Silver Bullet?

The Silver Bullet is an ICT setup defined by the clock: a specific one-hour window in which the trader looks for a single trade. There are three windows, all anchored to New York time: 3–4 am during London, 10–11 am in the New York morning, and 2–3 pm in the afternoon. Inside the window, the model waits for a run on liquidity or a shift in structure, then enters on a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) that forms within the hour, targeting an opposing pool of resting orders.

It is among the most rigid of the time-based ICT models: the entry pattern must form inside the window, which makes the setup easy to audit and easy to skip when nothing valid appears. The windows sit inside the broader [killzones](https://www.luxalgo.com/library/concept/killzones/), and the premise is the same (ICT theory holds that price is delivered toward liquidity at predictable times of day), applied at one-hour precision.

The full sequence has a fixed anatomy. Before the window opens, the trader maps the draw: untapped highs or lows, [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) resting beyond recent extremes, or an unfilled imbalance. The window then ideally delivers the manipulation, a sweep through one of those pools, followed by displacement the other way that leaves a fresh fair value gap; the entry is placed in the gap, the stop beyond the manipulation swing, the target at the opposing pool. It is the [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) template compressed into sixty minutes, with the gap's quality judged by the usual [FVG behavior rules](https://www.luxalgo.com/library/concept/fvg-behavior-rules/).

The model was popularized through Michael J. Huddleston's ICT content in the early 2020s, framed as a deliberately teachable, rule-bounded pattern: one window, one setup shape, one attempt. Tooling followed, with LuxAlgo's ICT Silver Bullet automating the window marking, gap detection and target framing, and session markers like DBX_Trades' study handling the clock. The honest assessment is that no audited statistics exist for the model; its defensible value is structural, since a time-boxed, one-shot rule set caps overtrading and produces a clean, reviewable sample of decisions.

## How to identify a Silver Bullet setup

The clock does half the identification; the other half is a fixed checklist inside the hour.

1. Mark the three windows in New York time, 3–4 am, 10–11 am, and 2–3 pm, remembering that daylight-saving shifts move them relative to other zones twice a year.
2. Before the window, map the draw on both sides: untapped session highs and lows, resting liquidity beyond equal extremes, and any unfilled imbalances that could attract price.
3. Inside the window, wait for the manipulation: a sweep through one mapped pool, or a clear structure shift, that establishes the direction of the intended move.
4. Take the entry only on a fair value gap created inside the window by displacement, positioning within the gap rather than chasing the move that made it.
5. Place the stop beyond the manipulation swing and target the opposing pool; if no valid gap forms before the window closes, the session's answer is no trade.

## How traders use it

- As a session routine: mark the [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/) (the pool price is most likely to reach for), wait for the window to open, and take only a fair value gap entry that forms inside the hour. No valid gap inside the window means no trade that session.
- As a grading filter on other ICT concepts: a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) or structure shift that occurs inside a Silver Bullet window is, in this framework, higher-quality context than the same event at a random time of day.
- For journaling and review. Because the windows are fixed, the setup produces a clean sample: every window either offered a valid entry or it didn't, which makes honest review easier than with discretionary all-day models.
- As one act in the daily play: the 10–11 am window often resolves the morning's manipulation into its distribution leg, so traders read it against the wider [time-anchor](https://www.luxalgo.com/library/concept/ict-time-anchors/) framework rather than in isolation.
- With automated annotation: window shading, gap detection and target projection handled by an indicator keep the review sample consistent, so the trader's discretion is spent on the draw and the context rather than on redrawing the same boxes daily.

## Silver Bullet vs related time-based concepts

- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones are the broad session windows where ICT models hunt in general; the Silver Bullet is a one-hour slice inside them with a mandatory entry pattern. Killzones say when to pay attention, the Silver Bullet says exactly what must happen, and by when, for a trade to exist.
- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): OTE enters on a retracement into a fib-defined zone of the displacement leg; the Silver Bullet enters in the fair value gap the displacement created, inside a fixed hour. Same manipulation-then-displacement grammar, different entry mechanics and a much stricter clock.
- **ICT Session Ranges** (https://www.luxalgo.com/library/concept/ict-session-ranges/): Session-range models frame the day through accumulation, manipulation and expansion across whole sessions. The Silver Bullet compresses that arc into sixty minutes and refuses trades outside it, trading breadth of opportunity for auditability and restraint.

## FAQ

### What are the ICT Silver Bullet times?

Three one-hour windows, anchored to New York time: 3–4 am during the London session, 10–11 am in the New York morning, and 2–3 pm in the New York afternoon. Because they are New York–anchored, traders in other regions need to convert carefully around daylight-saving changes; the windows shift relative to other time zones twice a year.

### Does the Silver Bullet setup appear every day?

No. The window is fixed but the setup is not guaranteed: some sessions produce no fair value gap inside the hour, no clear draw to target, or a gap that forms against the higher-timeframe context. Treating a missing setup as a signal to stand aside is part of the model, not a failure of it.

### Which markets does the Silver Bullet work best in?

The teaching centers on liquid index futures, ES and NQ especially, and major FX pairs, markets whose day is genuinely organized around the London and New York sessions. The model leans on that session rhythm, so instruments without a meaningful New York cadence, most crypto included, fit it poorly. Liquidity matters too: the entry depends on clean displacement, which thin markets fake regularly.

### What are the stop and target conventions?

The stop goes beyond the swing that formed the manipulation, or beyond the far edge of the entry gap in tighter variants; the target is the opposing liquidity pool identified before the window, with partials at intermediate structure common. Because the windows are fixed, many practitioners also cap the trade in time, closing what has not resolved by session landmarks rather than carrying the idea all day.

### Is there evidence the Silver Bullet has an edge?

No audited public statistics exist, and claimed win rates circulating online should be treated as marketing until shown otherwise. What can be said honestly: the windows coincide with genuinely busy times of day, and the model's one-window, one-setup structure makes personal record-keeping unusually clean. The edge question is answerable from your own journal faster here than with most discretionary models, which is itself a point in its favor.

### Why exactly one hour?

ICT's framing is that price delivery is algorithmically organized around specific times, and the hour is where the model expects the manipulation-displacement sequence to complete. A more skeptical reading gets to a similar place: each window sits on a known liquidity event, the London ramp, the post-open New York auction, the afternoon repositioning, so structured moves are plausible there. Either way, the boundary's practical function is discipline: it forces a decision, then forces patience.

## Implementations in the Library

- ICT Silver Bullet (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-silver-bullet/

## Related concepts

- Candle Range Theory: https://www.luxalgo.com/library/concept/candle-range-theory/
- Unicorn: https://www.luxalgo.com/library/concept/unicorn/
- One-shot-one-kill: https://www.luxalgo.com/library/concept/one-shot-one-kill/
- Seek & Destroy Profile: https://www.luxalgo.com/library/concept/seek-and-destroy-profile/
- Session & Weekly Profiles: https://www.luxalgo.com/library/concept/session-and-weekly-profiles/
- Model 2022: https://www.luxalgo.com/library/concept/model-2022/

---

Source: https://www.luxalgo.com/library/concept/silver-bullet/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/