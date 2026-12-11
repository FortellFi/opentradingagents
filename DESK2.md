# Desk 2 — implementation plan

Supersedes the original Desk 2 handoff brief. Written 2026-12-10 after reading the repo at
`bcdcd4b` and the published mock, and after settling the open questions with the owner.
Where this document and the earlier brief disagree, **this one is correct** — the brief
described safety machinery that does not exist in the code (see "Corrections" below).

Reference mock: https://claude.ai/artifact/HTy6838X1q7uVpiKGk2dJJ — treat it as Figma, not
as a file to port. The design should come out close to it; the mock's data is fake and its
`localStorage`/in-memory arrays are not a spec. It is **not** committed to this repo.

## The product model

A strategy is in exactly one stage: **describe → backtest → paper → live**, plus
`discarded`. Two kinds of user arrive:

- **With an idea.** They describe it in chat; Claude writes it; it lands in `backtest`.
- **With nothing.** "Find me a profitable strategy." Claude reads the Library's concepts,
  composes a strategy against what onboarding recorded, and it lands in `backtest`.

From `backtest`, the user promotes to `paper` (forward test on live prices, pretend money),
and from `paper` to `live`. **Both promotions are human decisions.**

**Paper never stops.** Going live adds a live deployment; the paper one keeps running
forever as a control group. That gives three comparable tracks per strategy and the
diagnostic that nothing else offers:

- live behind paper → execution cost on that venue (fees, slippage, latency, partials)
- paper and live both behind the backtest → the edge itself is decaying

## Audience constraint

Users cannot code and do not know algo-trading vocabulary.

- Plain words lead; the technical term is a quiet sub-label with a hover.
  "Steadiness" (*Sharpe ratio*), "Worst drop" (*max drawdown*).
- At most four pieces of information per row. A fifth goes behind an expand.
- One primary action per step, the same button on every row.
- Every step opens with one sentence saying what it is and whether money is involved.
- Empty states teach: say what has to happen first and point back a step.
- **Never name a file.** Not `signal.py`, not `runs.jsonl`.

## Corrections to the earlier brief

Verified against the code; the brief is wrong on these and a plan built on it would
mis-scope the work.

| Brief says | Reality |
|---|---|
| Arming (confirm → type `LIVE` → hold 2s) must not regress | **It does not exist.** `grep -rn "armed\|arming"` returns one hit: the word "warming" in a skill doc. |
| Claude can never arm | Claude **can** today: `opentradingagents trade <s> --symbol X --mode auto` calls the same function the browser does. The only thing stopping it is prose in `AGENTS.md`. |
| `limits_are_default()` gates trading | It is only *reported*, never checked. The real gate is `limits.max_total_loss_usd is None`. |
| `adapters/fake.py` already gives simulated fills (so paper is cheap) | True, but its book is a **module-level dict** that resets on restart. Paper-forever needs durable state. |
| Run history is a `runs.jsonl` addition | Correct, and it is the single biggest prerequisite. `backtest.json` is one overwritten file per strategy folder and is gitignored. |

**Decision: the arming ceremony is not being built.** The owner judged that level of
ceremony unnecessary for now. Desk 2 keeps today's `off | ask | auto` plus the floor gate.
Consequence to accept knowingly: nothing in code prevents an agent from switching a
strategy to auto.

## What stays untouched

`markets`, `wsclient`, `providers`, `adapters`, `backtest`, `indicators` (grows, see
Phase 3), `risk`, `signals`, `trader`, `secrets`. Do not re-derive the safety machinery —
it is the expensive part and the part where mistakes cost real money.

---

# Phase 0 — the strategy contract (do this first, alone)

The mock's Momentum Rotation ranks the whole S&P 500 weekly. That cannot be expressed
today: `signal.py` is `generate(candles, params, position)` for **one** symbol, each
activation is one strategy × one market, and the watcher streams Binance spot pairs.
Multi-symbol is in scope for this phase, and it changes the contract that everything else
depends on — so it ships before any state or UI work, with tests, and nothing else in it.

**Keep the existing single-symbol contract exactly as it is.** 62 ideas, three skill docs
and the whole test suite rely on it. Add an opt-in second entry point rather than
migrating:

```python
# unchanged — what every current strategy implements
def generate(candles, params, position) -> dict

# new, opt-in — a strategy implements this INSTEAD, never both
def generate_universe(candles_by_symbol, params, positions) -> dict[str, dict]
```

`spec.Strategy` gains a `universe` block in `strategy.md` frontmatter:

```yaml
universe:
  kind: single            # single | basket | dynamic
  symbols: [SPY, QQQ, IWM]        # basket only
  source: sp500                   # dynamic only
  rebalance: "weekly mon 09:35"   # dynamic only
```

- `single` — today's behaviour. Default when `universe` is absent, so all 62 ideas keep working.
- `basket` — fixed symbol list. One deployment per symbol; the current model nearly does
  this already via `markets:`.
- `dynamic` — cross-sectional. `generate_universe` receives every symbol's bars and returns
  intents per symbol.

Things that genuinely change and need deciding in code, not guessed at:

1. **Data.** The watcher holds one Binance WebSocket. A 500-symbol US-equity universe has
   no stream — Fortell polls. So `dynamic` universes are **polled on a schedule**, not
   evaluated on candle close, and `rebalance` is the trigger. Do not try to make 500
   symbols fit the WS path.
2. **Risk sizing.** `risk.py` sizes one position against the floor. A rotation opening ten
   legs must split the per-trade risk across them, and `max_open_positions` (default 3)
   will block a 10-leg rotation outright. Both need an answer before the first rotation
   strategy runs.
3. **Backtest.** `backtest.run(s, candles, ...)` takes one series. Cross-sectional needs
   time-aligned bars across the universe, with a defined answer for symbols that have no
   bar at a timestamp (listing/delisting, halts).
4. **Universe membership drifts.** "Current S&P 500 members" in a backtest over 2023–2026
   is survivorship bias unless membership is point-in-time. Say so in the backtest output
   rather than silently producing a flattering number.

**Checkpoint:** a rotation strategy backtests and a single-symbol strategy still backtests
identically to before, both covered by tests, before Phase 1 starts.

# Phase 1 — state model

Testable from the CLI, no pixels.

### 1. `stage` per strategy

`describe | backtest | paper | live | discarded`. Derive where possible (has code? has a
passing run? has a paper deployment? a live one?), store only what cannot be derived
(`discarded`, and the reason it was discarded).

### 2. Run history — `runs.jsonl`

Append-only, in `$OPENTRADINGAGENTS_HOME`, same shape as the existing journal:

```json
{"n": 3, "started_at": 0, "params": {}, "symbol": "BTCUSDT",
 "metrics": {"return_pct": 0, "sharpe": 0, "max_drawdown_pct": 0, "trades": 0, "profit_factor": 0},
 "out_of_sample": {},
 "verdict": "pass", "missed": ["sharpe_min"],
 "changed_from_previous": ["Volume filter added: breakout needs 1.5x average volume"]}
```

`backtest.run()` already returns every metric needed, plus an `out_of_sample` block — no
new maths. **Compare-two-tries cannot exist without this file**, and it is what makes the
diff ("what Claude changed") available, which for this audience *is* the product.

`changed_from_previous` is written by Claude in plain English when it re-runs a strategy.
It is not derivable from the code diff and must not be faked from one.

### 3. `rules` in config

Alongside the existing `limits`:

```yaml
rules:
  sharpe_min: 1.0
  max_drawdown_pct: 15
  trades_min: 80
  profit_factor_min: 1.2
```

A run's verdict is: does it clear all four. Two things the defaults get wrong and that must
be handled explicitly:

- **`sharpe` and `profit_factor` can be `None`** (no trades; no losing trades). Define the
  verdict for `None` — `fail`, with the missed rule named — or a strategy with three
  perfect trades passes `profit_factor_min`.
- **`trades_min: 80` may be unreachable by construction.** The dashboard backtests
  `BARS = 1500` candles; on 4h that is ~250 days. A good slow strategy may never reach 80
  trades. Either scale the window to the timeframe or scale the minimum — do not ship a
  rule that fails every daily strategy and calls it a verdict.

Copy the `limits_are_default()` pattern so the user has actively chosen these. Note that
pattern is currently only *reported*, not enforced — if `rules` should actually gate
promotion, wire the check.

### 4. Deployments, first-class

```json
{"strategy": "donchian-breakout", "symbol": "BTCUSDT", "venue": "fortell",
 "account": "Eval-01", "mode": "paper", "since": 0}
```

A strategy that goes live **keeps its paper deployment**. Step 3 therefore lists live
strategies too, tagged "also live on X · paper continues as the control" — the mock
excludes them, which contradicts the model. Fix it.

### 5. Durable paper

`adapters/fake.py` resets on restart, so paper equity must persist outside it: positions,
fills and the equity curve per paper deployment, written like the journal. Without this,
"paper runs forever as the control group" is a claim the software cannot keep — and the
whole live-vs-paper diagnostic reads from it.

### 6. `activate` collapses into paper — DONE

Watching **is** paper. `watched()` projects the deployments into the shape the live loop
already read, so nothing downstream changed. `active.json` is gone entirely — no reader, no
writer, no migration. Nothing was running that was worth carrying over, so the old state is
simply dropped.

What this turned up, against the predictions above:

- **Only two skill docs needed changing**, not four. `-new-strategy` and `-port-strategy`
  never mention the verbs.
- **`stop_live` must keep the deployment, not delete it.** `handle_signal` requires
  `settings["connection"]` even when mode is off — that is what makes `7b9e79b` work. So
  off is a *state* of the live deployment (`approval: off`), not its absence, and the venue
  stays on record so a held position's exit can still reach the exchange. Deleting the row
  would have silently regressed that, and no test would have caught it.
- `activate`/`deactivate` are kept as aliases for `promote --to paper` / `discard`, so an
  agent on older instructions still does the right thing.
- `stages()` had its own copy of the stage rule and read a switched-off strategy as live.
  One definition now, taken from `summary()`.

# Phase 2 — API

Keep `/api/state` and the `/api/events` SSE stream. Claude → dashboard realtime already
works and needs no change. Keep `/api/ideas` (the Ideas tab reads it; Step 1 needs it).

Add:

- `GET  /api/runs?strategy=…` — run history for Compare — DONE
- `POST /api/rules` — set pass rules; re-evaluates listed strategies — DONE
- `POST /api/promote` — backtest → paper, or paper → live, for a deployment — DONE
- also built, alongside the state they serve: `GET /api/stages`, `GET /api/deployments`,
  `GET /api/paper`, `POST /api/stop`, `POST /api/discard`
- `GET  /api/library?kind=…&q=…&family=…` — the Library listing (Phase 3)
- `GET|POST /api/profile` — onboarding, read and write (see Onboarding sync) — DONE

# Phase 3 — the Library — DONE

Source snapshot: `/Users/puneeth/workplace/fortel/vella/luxalgo-library` — 856 indicators,
801 concepts, 850 Pine files, 856 images, 80MB.

### Licensing — read before importing anything

- **734 of 850 Pine files are CC BY-NC-SA 4.0** (Attribution, NonCommercial, ShareAlike).
  54 are MPL-2.0. The remainder have no header matched.
- The indicator descriptions, the 801 concept articles and the 856 card images were taken
  from luxalgo.com and carry **no license statement** in the snapshot.

The project is free and open source with no paid tier, so NonCommercial is a reasonable
fit. ShareAlike is independent of that and requires the redistributed copy to stay under
CC BY-NC-SA. Therefore:

- `library/` ships with **its own `LICENSE`** (CC BY-NC-SA 4.0, © LuxAlgo) and a `NOTICE`
  naming the source URLs and the snapshot date. The repo root stays Apache 2.0 for code.
- The 54 MPL-2.0 files are listed separately in the `NOTICE`, being more permissive.
- Every card links back to its page on luxalgo.com, credited "by LuxAlgo".
- Anything is removed on request.

Compilation rights cover this repo's selection and arrangement, not the underlying works —
the license + attribution above is what permits hosting them, not the aggregation.

### What got committed — 20MB, not 26

`tools/import_library.py` writes `library/` from a snapshot, committed so the import is
reproducible rather than a folder someone once copied in.

- `indicators.json` (852K) and `concepts.json` (484K) — a lean index, no article text. The
  snapshot's own JSON is 15MB because it carries every article inline, and the concepts
  carry a further 5MB of LaTeX already present in those articles.
- `indicators/<slug>.md` and `concepts/<slug>.md` — the articles, one file each, read when
  an item is opened. Nothing is lost; it is the same words in a servable shape.
- `code/<slug>.pine` — 850 files, copied with their licence headers intact.
- **No images.** 50MB of screenshots that no strategy is written from. The index keeps the
  remote URL and `/api/library/image` caches one on first view, outside the repo.

The licence count is in `library/LICENSE`, and it found a third category the earlier note
missed: **734 CC BY-NC-SA, 34 MPL-2.0, and 82 with no recognisable licence header at all.**
Those 82 are declared as all-rights-reserved rather than rounded into the others.

### Presentation

Ship all 1,657 items; present roughly 50. From the snapshot: the top 20 indicators hold
36% of all chart-adds, the top 50 hold 54%, the top 200 hold 82%, and **106 have zero**.
So sort by `chartAdds` by default across the 16 families and let search reach the tail. The
mock's search box, family chips and sort *are* the curation mechanism — no hand-picked list
to maintain and go stale.

All three concept tiers (`null`, `planned`, `reference`) have real 7–9KB articles; all 801
are usable. `planned` is LuxAlgo's roadmap label, not a stub.

### Indicators and strategies are different things

Nothing in the 856 is tradeable — you cannot trade "VWAP", you trade rules built on it.
`strategies/` holds the 62 tradeable ideas; the Library holds ingredients Claude composes
from. **Never label the Library "strategies" in the UI**, or Step 2 fills with rows that
cannot be backtested.

### `indicators.py` grew — to primitives, and not the ones guessed above

The guess in the paragraph this replaces was wrong, which is why it said to verify. Across
the 100 indicators with the most chart-adds, the concepts that recur are **price structure**,
not moving-average maths:

```
13x Fair Value Gap      9x Change of Character    6x Order Block        5x Volume Profile
12x Liquidity Sweep     7x Break of Structure     6x Swing High/Low     3x RSI
```

Bollinger, Keltner, Supertrend and linear regression barely feature. So what was added is
`swings`, `fair_value_gaps`, `structure` (break of structure vs change of character),
`order_blocks`, `liquidity_levels`, `volume_profile` and `vwap` — seven functions rather
than 25–40, because the structural set is smaller and more load-bearing than the classical
one.

Two things they all get right, and must keep getting right:

- **Confirmed-only.** A pivot does not exist until the bars after it do. A strategy reading
  the newest bar as a swing high is reading a lookahead that backtests beautifully and loses
  money. `swings` is the single place that rule lives, and everything else builds on it.
- **Events, not series.** A gap happens at a bar; it does not have a value at every bar. So
  these return lists carrying the index they occurred at, unlike `sma` and friends.

`volume_profile` spreads each candle's volume evenly across the rows its range covers,
because an OHLCV bar does not say where inside itself the volume happened. It is an
approximation and the docstring says so.

# Phase 4 — UI — DONE

Navigation is **Desk · Signals · Library · Connections · Your profile**. Inside the Desk the
four-step strip is the only navigation; clicking a step swaps the content below it.

**Two deviations from this plan, both deliberate:**

1. **Grafted onto `dashboard.html` rather than replacing it.** That file also holds the API
   key handling, the SSE stream, approvals and desktop alerts, and none of it needed
   changing to put the Desk on screen. The Desk, Library and Profile use the page's own
   design tokens, so they theme light and dark with everything else, and reuse its percent
   formatting and fetch rather than shadowing them.
2. **The old Active view stayed, renamed "Signals".** The plan said the strategy-detail
   screen goes. But it is the only place showing an open trade with its unrealised figure,
   the stop and target, the AI filter's record and the journal — and a Desk row is capped at
   four pieces of information, so none of that has anywhere to go. Deleting it would have
   lost information rather than moved it. The signal feed *is* folded into the Desk, as one
   shared `feedHTML` rather than a second copy, and the Desk links into Signals for the rest.

Everything the plan said to carry forward is carried: the accordion feed one line per signal
(now on the Desk and in the rail from the same function), `/api/ideas` (step 1 reads it), the
sidebar grouped by strategy (in Signals), and the manifest.

### What the page cannot test, and what replaced it

`node --check` proves the script parses. It cannot see a renamed backend field: the script
still parses and the step throws while rendering, so the user gets a blank panel and nothing
reaches the server log. `tests/test_desk_render.py` runs the Desk, Library and Profile
renderers **in node against the payloads the endpoints really serve**, computed by calling
the same functions the endpoints call. 32 tests. It has already caught a call to a helper
this page never had, a markdown renderer that tore every fenced block apart, and a panel
reading its kind from global state instead of its argument.

A browser check was attempted and abandoned: the headless Chromium daemon was SIGKILLed
three times under memory pressure. **Nobody has looked at these screens in a browser yet.**

### Step 1 · Describe

"Tell Claude your idea, in your own words — in the Claude chat, not here. No money is
involved." Three cards: you say it → Claude writes and tests it → it runs on pretend money.

Starter prompts come from `strategies/` (62 ideas that already document *when each one
fails*) and from the Library's concepts — not from the invented list in the mock.

### Step 2 · Backtest

"Claude tested your idea against years of past data… nothing is bought or sold."

One row per strategy: name, what it trades, passed/failed/testing, one plain sentence of
result, one button **Try it on paper**. Failures name the **first missed rule in the user's
own numbers**. Passed strategies keep their row with a dashed "On paper · step 3" marker,
so ideas do not vanish the moment they succeed.

Two modules:

- **Your pass rules** — the four rules as *editable settings*, not a readout. Editing one
  re-evaluates every strategy live, rows flip between passed and failed, and an inline note
  says what changed. This is how a non-coder learns what Sharpe means: they move it and
  watch a strategy stop qualifying.
- **Compare two tries** — strategy picker, two run pickers, equity curves overlaid on the
  same window and the same start, and **"What Claude changed" beside the chart at equal
  weight**. For this audience the diff is the product; the curves are decoration without it.

### Step 3 · Paper

"Running on today's real prices with pretend money… you don't need an exchange account."

Days running, how it is doing, and a single readiness line — "Ready for real money" /
"Not yet — needs 28 more days and 2 more trades". One button **Go live**, enabled only when
ready. Live strategies **stay listed** with "also live on X · paper continues as the
control".

### Step 4 · Live

"Trading real money on the exchanges you choose. Only you can switch these on — Claude can
watch and can stop everything."

Per strategy, one toggle per exchange plus a one-line real-money result per exchange.
**Stop everything** in the header. An exchange that is not connected cannot be switched on;
Step 4 and Connections read the same flags so they cannot disagree.

Alongside each live row, show the paper track as the control — that is where the
live-behind-paper vs both-behind-backtest diagnostic becomes readable. Paper return
appearing on both step 3 and step 4 is deliberate.

# Onboarding sync (cuts across phases)

Onboarding happens in the Claude chat **and** in the dashboard, and they stay in step. One
definition in the backend that both read, so neither can drift.

**The mock's six questions are canonical** and the skill interview changes to match:

| key | question | writes to |
|---|---|---|
| `exp` | How much trading have you done? | profile |
| `type` | What kind of trader are you, or want to be? | profile |
| `brokers` | Where would you like to trade? | profile |
| `rules` | How strict before an idea moves to pretend money? | `config.rules` |
| `risk` | How much are you willing to lose on a single trade? | `limits.max_risk_per_trade_usd` |
| `capital` | How much capital are you starting with? | `account.starting_equity_usd` |

**DONE.** `state.ONBOARDING` is the single definition — the questions, their options, and
where each answer lands (`profile:experience`, `config:limits.max_total_loss_usd`, …).
`state.answer(key, value)` validates and routes, so neither the chat nor the page needs to
know the layout of the other's store. `GET|POST /api/profile` and `profile --questions` are
the two doors; `missing` is what either should ask about.

What this turned up:

- **Whether a question is answered has to be recorded, not inferred.** The first cut read
  "differs from the shipped default" as answered, which is tidy and wrong: somebody who
  wants exactly the default number would be asked again every session and told their
  decision was never made. `profile.json` now carries an `answered` list.
- `PROFILE_FIELDS` is derived from `ONBOARDING` rather than written twice, so it cannot
  fall out of step. It is now `(experience, trader_type, venues, notes)`: `frequency` and
  `goal` are gone, and `venues` is a list because the mock's question is multi-select.
- The floor is its own question sharing step 6 with capital — seven answers over six steps.
  Onboarding now ends with the user able to actually trade.

# Safety — must not regress

Everything here exists today and is stronger than the mock shows. Surface the first two in
the UI; they are more reassuring than anything currently on screen.

- **Stops are placed at the exchange** (reduce-only `stopLossPrice` on CCXT, attached stop
  on Fortell), so a position stays protected if this software dies.
- **Trading cannot be switched on until the user has set the floor**
  (`limits.max_total_loss_usd`).
- Keys live in the OS keychain, entered in the dashboard, never in chat, never visible to
  Claude.
- **Stop everything closes positions**, not just disarms.
- An exchange that is not connected cannot be switched on.
- Pass rules on Step 2 and the profile screen read and write the same config values.

Not being built, knowingly: the arming ceremony, and any mechanism that stops an agent from
setting `mode: auto`.

# Open items

1. **`rules` as a gate, or a readout?** `limits_are_default()` is only reported today. If a
   failing run must actually block promotion to paper, say so and wire it.
2. **Risk split across a rotation's legs**, and whether `max_open_positions: 3` is raised
   or bypassed for a universe strategy. Blocks the first `dynamic` strategy going live.
3. **Point-in-time universe membership** for `dynamic` backtests, or an explicit
   survivorship-bias warning in the output.
4. **Which primitives `indicators.py` actually needs** — verify against the top 100 by
   chart-adds rather than the guess in Phase 3.
