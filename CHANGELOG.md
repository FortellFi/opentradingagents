# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The version in `.claude-plugin/plugin.json` must be bumped for an update to reach users who
installed the plugin, so every release bumps it together with `dashboard/__init__.py`.

## [Unreleased]

### Added
- **Paper accounts under a rule set**: several strategies on one paper account with a profit target, total
  and daily loss limits, leverage caps and fees. `opentradingagents paper-account replay` starts it on many
  past dates and says how often it passes, beside the same trades with no edge; `paper-account start` runs
  it forward. A rule set is a YAML file: one made-up example ships, your own go in your data folder.
  `opentradingagents paper-group` runs a large forward test of solo accounts, with a promotion rule fixed at
  the start and a count of how many would pass by luck. The What if page and the Desk's Paper step show
  them. None of it can send an order. See `docs/paper-accounts.md`. For its rule files, a quoted key that
  holds a colon (`"xyz:GOLD": 2`) now also reads without PyYAML.
- **Pages for the long lists.** Past positions, Order history, the Activity page and the Agents
  page's actions now page the whole record, newest first, rather than a cramped recent window. A
  page bar sits under each list (Previous, numbered pages, Next, and a per-page size of 25, 50 or
  100); it only appears when a list runs longer than one page, so a short list looks exactly as
  before. The page number is in the address (`#activity/2`, `#positions/past/3`), so Back and a
  reload land on it. Filters and search still work over the whole list, and a later page holds its
  rows still while new events arrive (counted as "3 new"). The whole record is read once from
  `GET /api/activity` while one of these pages is open; if that read fails, the newest rows still
  page and a note says the older ones could not be loaded. Works down to 390px.
- **Market alerts ("tell me when")**: plain-word price watches that never trade. The user tells
  their agent "tell me when SPY hits $800" or "tell me if BTC drops 5% in a day" and
  `opentradingagents market-alert add` turns it into one watch for a level (`--above`/`--below`) or a
  move over a window (`--up`/`--down --window`). The dashboard watches public candles (never the
  user's exchange key, never the Fortell source) in one light background thread, shows a notice when
  a watch is reached and, if the user turned a channel's switch on, sends the same away message.
  A watch tells once by default, can repeat with a quiet gap or carry an end date, and never carries
  an order button. Over a remote link the list is read only and the live price preview is off. The
  card is on Settings, Alerts. Symbols are also cleaned before they reach a cache file name
  (`state.safe_name`), so a watch cannot shape a cache path.
- **After the entry** (`after-entry [strategy] [--symbol X] [--live|--paper]`, `GET /api/after-entry`): where was the price one
  candle and one day after each entry, in dollars for each $1 risked? Compared with entering at any moment of the same market,
  side and period, it tells a weak entry from a bad exit, or says that it cannot tell yet. Live and paper trades apart. Read in
  the background, never by a trading loop.
- **If you enter late** (`late-entry <strategy> --symbol X`, `GET` and `POST /api/late-entry`): the strategy's own test again with
  the entry 5 and 15 minutes and one full candle late, over the very same trades and with the price limits a live entry has. It
  says how much of the result is left. Also a fact in the sceptic check. Never recorded, never counted as a try. Both only
  measure: no verdict, trade, size or setting changes. How often each answer is right on made-up markets is in
  `tools/entry_check.json` (`tools/entry_check.py` makes it again).
- **Asset logos beside tickers.** A small round brand logo now sits beside a market's ticker wherever
  the dashboard names an asset: the positions table and its phone cards, past positions, open orders
  and order history, the top strip, the bell and alerts, the Desk and strategy pages, the screener, and
  the activity timeline and Overview rows. The logo is aria-hidden decoration over a letter fallback, so
  a reader still hears the ticker and a missing file just shows the letter. Logos are served from
  `dashboard/static/assets/<class>/` and listed in `assets/manifest.js`; `assets/SOURCES.md` records
  where each came from and that one manifest line removes any of them. The files are cached; the page's
  code is not.
- **An agent's own logo wherever an agent is shown.** The agent badge on the Agents page, the small
  agent icon, and the agent rows in the activity timeline now show each agent's own brand logo, from one
  shared module (`dashboard/static/agentmarks.js`), so an agent is recognised at a glance and an
  unrecorded actor keeps a neutral mark.
- **A details page for every activity row (item 4).** Each row on the Activity timeline and in the
  Overview feed is now a button that opens its own details page: the full sentence, the figures it
  recorded (result, return, why a trade closed, how long it was held, a fill's size, price, stop, target
  and slippage, a signal's levels, a refusal's full reason), its strategy, market, venue, who ran it
  where recorded, and the time in local and UTC. The timeline line is kept short and whole; the figures
  that used to crowd it inline now live on the page. An agent action opens the agent action page with
  its real title and a Back to Activity crumb. The page survives reload and the Back button
  (`#activity/row/<key>`).
- The **What if page** now asks one plain question at a time (a different trade size, fewer or other
  strategies, the trades you did not take, a different limit, if everything went wrong now) and answers
  in one sentence with dollars, a few figures and a chart, with the full working behind Details. The
  size question bases its estimate on a pool you choose (your real trades, paper trades or past tests)
  and reads the chance of reaching the loss limit from the loss-floor simulation, never a new formula;
  a smaller size can never raise that chance. Every answer is an estimate from past trades, not advice,
  and under 20 trades it shows the count and says so instead of a number. Read-only and off the trading
  loop: it reads the journal, signals and the background price cache and never calls a venue or changes
  a setting. Each account is sized by its own real trades and judged against its own loss floor, and a gain
  is never shown as used from it.
- **The second build** (`second_build.py`, `build_compare.py`): does the code do what its words say? An idea of Auto ideas that
  passed is built once more by your agent, from its words, settings and exits only. It is not told that there is code, nor how
  it did. The app runs both on the same candles and compares entries, exits and the time in the same position, beside what
  chance alone would give: the same, mostly the same, different, or not possible from the words, with the first few
  differences by date and market. The second code passes the same gate as an idea, runs in the locked process only, and is
  never a strategy, on paper or live. It only informs: no verdict, count, trial or trade changes, and a difference does not say
  which build is wrong. It uses one more question of your AI plan for each pass, two with a repair (Auto ideas setting
  `second_build`, on by default). For any other strategy: `opentradingagents second-build <strategy>`, which asks for a yes
  first, `GET` and `POST /api/auto-ideas/second-build` (over the remote link it is only read). The limits come from
  `tools/second_build_check.py`.
- **Which ideas pay off**: which kinds of ideas passed your tests, by kind, asset class and timeframe, and a suggestion
  of what kind to test next. It is a page of its own (`#ideaspay`), opened beside "How it works" of Auto ideas, on or off.
  Also `opentradingagents ideas` and `ideas next`, `GET /api/ideas` and `/api/ideas/next`. Each strategy counts once, by
  the main run of each market (`mainrun.py`), judged by today's pass rules. Below 10 passes no kind is named as better.
  Report only: it starts nothing and changes no setting.
- **A shorter start: three screens, then your agent finds ideas for you.** The first screens ask what you want to do (with
  "Make" and "Stop if I lose" when you want to trade an account), where you will trade, and "Find ideas for you?". Only the
  goal is needed. Experience, trader type and the pass rules are answered under Your profile, and the loss per trade before
  going live. After a yes, Auto ideas switches on and your agent tries 5 ideas one after the other
  (`first_run.py`, `POST /api/auto-ideas/first-run`, `opentradingagents auto-ideas first-run`; `next` names it after the
  goal). It says first what it uses of your AI plan, keeps to the same pass bar and the daily limit, can be stopped at any
  moment, goes on after a restart, and does not burn through the 5 when your plan, your agent or the price source has a
  problem. "5 more" asks before it goes over the limit, for that run only. A pass starts on paper, never with real money.
- One example strategy comes with the app (`example-ma-cross`, a moving average cross on BTCUSDT). The first run puts it on
  paper once, for somebody without a strategy, so the Desk shows what paper looks like. It is marked as an example: no idea,
  in no tally, not known to new ideas, nothing is learned from it, and nothing says it is ready for real money. Remove it
  like any other strategy; it does not come back.
- How much to make can be said before an account is connected (the first screen, Your profile, `profile --set
  goal_make_usd=500` or `goal --make 500`; not over the remote link). Auto ideas uses it with your total loss limit as the
  room, and the Desk's goal line shows both. The first account you connect takes it over, unless it has a target of its own.
- **Auto ideas starts from your goal, picks from the library and learns** (`idea_brief.py`, `idea_pick.py`, `blocks.py`,
  `idea_judge.py`, `idea_trial.py`, `idea_memory.py`, `idea_park.py`, `goals.py`, `ideas.py`). Before a question it reads your
  goal, the room you can lose and what your venue offers, and picks a kind of idea that fits: by the agent's odds (the
  default), at random, or within what you choose. The question holds about a dozen building blocks, the lessons that
  apply, and your account only as a number of trades. Each idea is tested on 4, 6 or 8 markets of one kind together
  with the same numbers. It passes only when your pass rules and a judge, who asks whether it brings the goal closer,
  both say yes. The newest six months stay out of every first test (`backtest --until`, `test-plan lock --until`) and are
  opened once, by what passed. Each idea ends with one state, one main cause and what it taught; a good one that does
  not fit your account is parked with what would change it, and "nothing fits" names the cheapest change. At most three
  are on a paper trial at once, each with a fixed end, and the others wait in line. New: `opentradingagents goal`,
  `idea-test`, `auto-ideas show`, `how`, `lesson`, `--learned` and `--blocks`; `GET /api/auto-ideas/learned` and
  `/blocks`, `GET` and `POST /api/goal`, `POST /api/auto-ideas/lesson` (the last two never over the remote link); 48
  more indicator functions; `library/blocks/` and `library/facts.json`, this project's own words. It is still off until
  you turn it on, settings from before keep working, and nothing here switches trading on.
- Auto ideas judges a new idea on the whole account (`goals.from_the_start`): all of its loss limit and all of its goal,
  as on the first day, not what is left today. Near the limit every idea used to be turned away for that reason alone,
  though it needs weeks on paper first. The pages still show what is left, and a real order is still held to it.
- **Auto ideas**, off by default (`auto_ideas.py`, `opentradingagents auto-ideas`, `GET /api/auto-ideas`, `/list`
  and `/how`, `POST /api/auto-ideas/on`, `/pause`, `/run` and `/settings`, the `auto_ideas` event). While the
  dashboard is open, every 2, 4, 8 or 24 hours, your own agent program writes one new idea, the app locks the
  test plan, backtests it with your costs and judges it by your pass rules and a bar that can only be stricter. A
  pass starts on paper only if you switch that on. It never goes live and has no way to an order. The agent program (`agent_program.py`, Claude Code) is started
  with no tools, no files, no network tools, no project instructions and no keys, and is ended if it says it has
  any; it only writes text. Its answer is untrusted (`auto_draft.py`): the app writes the top of strategy.md
  itself, and the code runs only as code that nobody has read. The work is done in processes of its own at low
  priority, never in the 10 minutes before a live strategy's candle closes, and ends with the dashboard. A run
  that is cut off ends as unfinished and is never repeated; three in a row that do not finish pause it. Every idea
  counts as a try. It uses the preferred model of "building and testing" when no other is set.
- Code that nobody has read never runs in the app (`locked_code.py`, `locked_runner.py`). A strategy on the app's
  record of such code runs in a process of its own inside the system's sandbox (macOS `sandbox-exec`, Linux
  `bwrap`): no files of yours, no keys, no network, no other programs. It gets candles and hands back a signal.
  That holds in backtests, the code check, paper and live, for an edited or renamed copy and for the saved copy a
  running row uses too, and there is no setting for it. It is one code file: with a second one nothing runs, so what
  you read is all that runs. Without a sandbox that works, which includes Windows, such code does not run at all. No answer is
  never a signal, and a strategy that hangs holds up no other one. `auto_gate.py` reads such code first, without
  running it, and refuses all that is not on its short lists. `show`, `list` and `promote` say "Nobody has read its
  code" until you say on the page that you did. Every strategy you or your agent wrote runs exactly as before.
- **Preferred models**: note which model you would like your agent to use for each kind of work
  (designing and judging, building and testing, news and research, quick lookups), on the Your profile
  page or with `opentradingagents agent models`. The picker's list is not hardcoded: it is read from a
  public model directory (no key, nothing about you sent) at most once a day, cached on disk, so a new
  model or a new company appears by itself; offline you can still type a name and the page says the list
  could not be loaded. A preference is only a preference, read as data and length- and character-checked,
  with anything key-like refused. It switches nothing on and grants no permission: the app runs no model
  itself, your agent does, and the app only records the model your agent reports it used and shows a
  gentle note when the last used differs from the one you asked for. Set per kind with
  `agent models --set design=<model>`, reset with an empty value or `--clear`, and list the models with
  `agent models --list`. Only Auto ideas
  passes one on itself ("building and testing"); the others are a note your agent reads.
  The picker shows each maker's logo beside its name (`dashboard/static/agentmarks.js`).
- **Going live needs the per-trade loss chosen, not just the total loss.** Until now only the
  total-loss floor had to be chosen before a strategy could trade real money; the per-trade loss
  (`max_risk_per_trade_usd`) could still be the shipped default nobody picked. Now `deployments.go_live`,
  the one door every switch-on shares (CLI, HTTP, the connect flow), also refuses to start live
  until the user has chosen their per-trade loss on the dashboard (Settings, or the connect window). A
  tighter number from the command line still works but does not count as the choice; an already-live
  strategy goes on, closes and restarts without being re-asked; and a per-trade answer recorded before
  this gate existed keeps counting. The answer and its live-gate flag are written to `profile.json`
  together under one lock, so a stop between two writes can never leave it looking chosen when it was not.
- **Recent form: the last 7 and 30 days beside the long tested result.** A backtest or forward test
  tells you a strategy worked over its whole history, not whether it is still working now. Every paper
  card, the paper detail page, the strategy page and `opentradingagents paper <strategy> --symbol X`
  now carry a `last_days` block: the last 7 and 30 days, each window naming its kind (real live trades
  when the strategy trades live on the account trading now, else paper) with the trade count beside it,
  and a quiet reference row of the tested result so the two are compared per trade, not a years percent
  against a 7 day one. A window is marked `worse` only when its average result per trade is below what
  the test's own trades would give by bad luck in all but 1 in 100 draws (it takes at least 8 recent and
  30 tested trades; with fewer it says it cannot tell). The mark is information only and switches nothing
  off. The paper card also now shows its newest closed trades as win/loss marks. No new backtest is run:
  the windows reuse the trades each track already computed and one scoped read of the trade journal.
- The **sceptic check**, off by default: after a backtest passes, a reviewer who did not build the
  strategy tries to prove it wrong. `opentradingagents sceptic brief <strategy> --symbol X` gives another
  agent, or you, the facts (the result without its best 5 trades and its best quarter, costs doubled,
  each setting moved 20%, long and short apart, the tries, the overlap with what already runs) and seven
  fixed questions, and `sceptic record` keeps the verdict, the reasons and the next test. The strategy page
  shows it. Set to Advice it stops nothing; set to Required, a strategy without a pass for its exact version
  and market is held before live, or before paper and live. Loosening it and overruling a verdict are your
  own steps on the dashboard. The app itself asks no AI, and a pass starts nothing. Agent names are labels an
  agent sets itself, so this helps an honest agent catch its own mistakes and is not a lock against a hostile
  one: any pass not recorded by another named agent, on all of the code, waits for your own yes.
- A run made with `--random-entry` keeps that result in the history.
- **Screener**: which markets are worth testing a strategy on, and why each one is in or out. It is a
  list to test, not a list of what to buy. `opentradingagents screen` and the new Screener page filter a
  source's own market list, a named list or your symbols by daily volume against your own order size,
  round-trip cost against the usual daily move, trend, distance from the one-year high, days of history
  and likeness to what already runs. Presets and every rule are visible and can be changed. Markets are
  read one at a time, behind the live dashboard's own price reads, with a count, the time left and a
  Stop button; what a stopped run found is kept and never replaces the last full result. When few pass,
  the answer names the rule that removed the most and the closest misses. `--save-universe` keeps the
  result as a list for `backtest --universe`.
- The news check can ask for **two sources**, off by default: `opentradingagents news-sources --two`, or Your
  profile on the dashboard. A concern then needs two independent sites or one official one (an SEC filing, a
  government site, a site you add such as your exchange's notices). With less, it is shown as not confirmed, and
  before paper your agent may go on or wait a day but not reject. Link shorteners, reposts and look-alike
  addresses do not count; that list can never be complete, so this is a help and not proof. Before live a concern waits for you, as before. The app looks only at where a source
  is, never at what it says.
- An **event calendar** (Data page; `opentradingagents events`): when US consumer prices, the jobs
  report and the Fed's rate decision came out and will come out, in your own time, read from the
  official pages (BLS from 2020 to December 2027, the Fed from 2021 to January 2028). It works offline.
  `events --refresh` checks for changed dates, only of a source you switched on (`us-events-fed`,
  `us-events-bls`), and changes only dates to come.
- **No new trades around big news** (the event pause), off by default (Your profile;
  `opentradingagents event-pause`; `GET` and `POST /api/event-pause`): no new trade from some hours
  before to some hours after the releases you choose, on every market or some. A strategy can ask for
  it itself with `event_pause:`. It counts at the close of the signal's candle, the same in a backtest,
  on paper, in a practice run and live. Open trades, stops, targets and exits are never touched. Where
  the calendar has no dates, or cannot be read, new trades are held and the reason says so. Your agent
  may make it stricter; looser is your step on the page. `backtest --event-compare` runs the same data
  with and without it.
- An **order book check** before a new entry, off by default. It reads the order book the order fills
  against, once, just before the order goes out, and works out what filling it would really cost.
  `watch` never holds an entry back and keeps the expected cost beside the real one; `block` refuses
  with one sentence in dollars when the fill costs over the smaller of 20 bps of the order and 10% of
  the trade's risk, the spread is over 50 bps or over 3 times its usual width, or the book is too thin. A book that
  cannot be read refuses in `block`, unless the user chose to let it through. Exits, stops, closes and
  the kill switch never read it and never wait for it. An agent may make it stricter; looser is the
  user's step on Your profile. An adapter names the book its orders fill against (`BOOK_SOURCE`);
  the Phoenix and Fortell adapters do, and on any other venue nothing changes. With it, an optional
  **book recorder** saves an hourly snapshot of spread and depth (about 0.75 MB a market a year, 200 MB
  at most), which gives the check each market's usual spread. Commands: `book`, `book-check`,
  `book-record`. See `docs/order-book.md`.
- A choice for **late signals**: an entry signal whose candle closed while the app was off or the computer
  asleep, found still valid but older than the first 10% of the next candle (`execution.entry_retry_cutoff`).
  Enter it (the default, as before), ask (it waits in the approvals with its age and the price then and now)
  or skip it (nothing sent, and noted). Only new entries on Auto; exits and stops are never held back, and
  every limit still applies. In Your profile, or `opentradingagents late-signals [--set ask]`; your agent
  can only make it stricter. A signal that a slow price source brings late while the app is awake is not one.
- **Ask your agent**: write to your own agent from the dashboard. The message is saved on your
  computer with the page it was about, your open agent session picks it up with
  `opentradingagents chat wait`, and the answer shows in the panel. No AI runs in the dashboard and
  no key is needed. With no session listening the message waits, and the panel says how to get the
  agent back. An action the agent proposes (`chat do`: start or stop a paper run, switch trading off,
  tighten or raise a limit, turn on Ask first or Auto, take a strategy live) follows your own setting
  for that kind of action: Always allow, Ask each time or Never. An action that can use money has no
  Always allow for all accounts: it asks, or you allow it on one account by name. What runs is what
  the box showed; a changed account, strategy version or limit cancels it. Only your page on this
  computer can write as you, change a setting or answer a box. Over the remote link the chat is not
  there at any level: it cannot be read, written in or answered.
  The panel shows the logo and the name of the agent that listens (`dashboard/static/agentmarks.js`).
- **Trade size while losing**, off by default (Connections, Your limits; `opentradingagents size-rule`;
  `GET` and `POST /api/size-rule`). `smaller` risks less per trade once part of the total loss limit is
  used: from 50% of it, half the usual risk, or up to 3 steps of your own, and the usual size again
  when the loss is under the first mark. `bigger` does the opposite, warns, needs a confirm and stops
  at every hard limit. It counts for new entries only, in auto, ask and the practice run, and the
  approval card, the position and the journal say why a size changed. The account is read at each
  entry; a loss that cannot be read means the smallest size, never the bigger one. A size under the
  venue's minimum is refused, never rounded up. With strategy weights on, the weight applies first and
  this on what it left; `bigger` never lifts a trade over its weight. Your agent may make it stricter;
  anything that risks more is your step on the page. Off adds nothing to an order and reads nothing.
- **More data a strategy can read beside price**, from five outside sources, each with its own switch
  under Data and off by default. `inputs:` in strategy.md takes `insider_buy_usd` and `insider_buyers`
  (SEC Form 4), `fund_holders`, `fund_holders_chg` and `fund_shares_chg_pct` (SEC Form 13F),
  `spec_net_pct` and `spec_net_pct_rank` (CFTC Commitments of Traders), `news_tone` and `news_tone_z`
  (GDELT, with `news_phrase:`) and `crypto_mood` (the Fear and Greed Index by alternative.me). Every
  value carries the moment it was published, not the date it is about, so a backtest never sees it
  early; an unknown value opens no new position, while exits and stops still work. A CFTC report waits
  for the day it was really released: a federal holiday between its date and the usual release day delays
  it (after Thanksgiving it is the Monday). Commands:
  `insiders`, `positioning`, `funds` (`--build` downloads the SEC's quarterly data sets after stating
  the size) and `mood`. The Data page gets the five cards and three tools under them. The SEC sources
  share the one contact given for SEC EDGAR. Strategies without these inputs run as before.
- Stocks that trade around the clock (`sessions.py`, `docs/stock-hours.md`). A price source may state
  the hours of the real market behind a symbol (`calendar(symbol)`: Phoenix, Fortell and trade.xyz do;
  US holidays and early closes from 2025 to 2029). (1) The optional input `market_open` and
  `indicators.atr_active`, an ATR without the closed candles; a market with no hours gets exactly
  `atr`, and no existing strategy changes by itself. (2) A stop hit inside the candle that holds the
  US open costs up to 0.25 R more in backtests, new paper runs, the strategy card, live vs backtest and
  What if, as its own line (`costs.open_stop`), never past the candle's worst price;
  `execution.open_stop_extra_r` or `--open-stop-cost`, 0 or off for none. Runs made before it are
  marked, running paper keeps its old costs, and no live order is touched. (3) When the US market next
  opens or closes, beside each open stock trade and in `opentradingagents trading` and `paper`
  (`market_hours`).
- A **test plan**: write down the idea, why it should make money, what would prove it wrong, the
  markets, history, costs, exits, pass rules and every setting that will be tried, and lock it before the
  first result. `opentradingagents test-plan lock <strategy> --why "..." --try fast=10,12,14` locks one,
  `backtest <strategy> --plan` runs it and refuses a typed setting that differs, and `test-plan show`
  says where the strategy stands. A run that differs says what differed, and reads "changed after
  seeing results" once a result was on record. A plan is never edited: a change is a new, linked plan
  and both count. Optional by default; `test-plan setting --mode required` lets a run pass only as
  planned. Making that looser, and a yes to a test added after a result, are the user's steps on the
  dashboard. The strategy page shows the plan and the count.
- **Strategy weights**, off by default (Connections, Your limits; `opentradingagents weights`; `GET` and
  `POST /api/weights`). When on, a live strategy's risk per trade follows its own closed live trades,
  counted in R for the version, account and connection it runs now. Everyone starts at 100%; nothing
  moves before 20 trades; the average is pulled toward the group's; the weight stays between 50% and
  100% and moves at most 10 points a day. You can also cap one strategy yourself. Above 100% (to 150%)
  only on the page with a confirm, and never past a hard limit. New entries only, in auto, ask and the
  practice run, and the approval card, the position and the journal say why a size changed. A record
  that cannot be read never raises a size. Your agent may switch it on, lower a number or set a cap;
  anything that raises risk is your step on the page. Off adds nothing to an order. The rule and a test
  of whether it helps are in `docs/strategy-weights.md` (`tools/weights_sim.py`).
- The count of tries for the deflated Sharpe now also counts a run made with `--no-record`, a saved run
  that was removed from the history, and every try a plan registered.
- The activity log shows when it was changed (`logchain.py`, `opentradingagents log-check`,
  `GET /api/log-check`, one line on the Activity page). Each new line of `trades.jsonl`,
  `journal.jsonl` and `runs.jsonl` carries the hash of what is before it; old lines are never
  rewritten and are held by the first new one. The daily summary message carries a short code of the
  log, so a log rebuilt from scratch no longer fits the code on your phone. It makes an edit visible,
  it does not prevent it. Lines an older version writes, or that a crash cut off, read "not checked",
  never "changed". Nothing about it can stop an entry from being written: another program that holds a
  log is waited for 0.2 seconds, once a minute at most.
- An entry that fails is followed up instead of dropped. A passing fault (the venue is busy or not
  reachable) with surely nothing placed is tried again after 1, 3 and 8 minutes, within the first 10%
  of the candle (`execution.entry_retry_cutoff`; 0 switches it off). Anything a person should decide,
  and a retry that ran out of time, goes to the approvals with the reason. An order that may have
  reached the venue is never sent again. Your limits stay as they are. Each signal has one record
  (`entry_tries.json`), so it is entered at most once, also after a restart: before, a restart within
  the candle entered a failed, skipped or already closed signal again. `opentradingagents trading`
  lists the records in `entry_tries`. An adapter says when nothing was placed; CCXT and Fortell do,
  and on any other adapter a refused order ends as before while a failed price read is tried again.
- Dashboard: the Positions page now has four tabs over the data the desk already holds, each with
  its own Venue, Strategy, Market, side-or-kind filters and a search box. A filter select stays shown
  while a value is set (with a Clear control), so a tab is never left empty with no visible reason,
  and the Venue select is always shown. Open positions keeps the total-risk row. Open orders lists
  the stop and take-profit orders for each open position, grouped under the position; a position can
  carry several orders (a stop plus one or more take profits). Each row is honest about its source:
  when an adapter read the venue's own list on the same snapshot it reads the position (Fortell,
  Jupiter, Phoenix), the row is tagged "at venue"; an order that matches neither the desk's order ids nor its
  stop and target prices is "not in OTA's record"; a status the desk does not recognise reads "status unclear", never shown as
  active; and a venue list with no stop reads "No stop seen at the venue" with the desk's own recorded
  stop beside it. When there is no venue read, the desk's own record shows instead, tagged "placed"
  and named as the desk's own record, not a venue read. Order history reads only real order events
  from the desk's own journal, newest first (within one trade too: take profit, stop, then the entry);
  an "opened" event becomes the orders it actually placed (Entry filled, plus Stop placed / Take
  profit placed only when that order was recorded), an "open_unprotected" splits into Entry filled and
  a "Stop refused" row with the reason, a close shows its exit price and the trade's P&L, and a reject,
  failure or skip leaves side, price and size blank rather than invent one.
  Rows group by trade, and a row's "Trade" link narrows to that one trade's orders; past and open
  positions carry an "Orders" link that opens the history on their trade.
- Dashboard: the venue selector is always shown, even with one venue or none, so it is clear that
  more than one venue can connect. Its menu has a "Connected" section over the connected venues and an
  "Add a venue" section whose entries open the Connections page at that venue.
- Dashboard: a search box is on every Desk stage, beside Sort, and it keeps focus and the caret while
  the page repaints.
- Dashboard: the Agents page brings back the per-type filter chips with counts (Build, Backtest,
  Paper, Live, Stopped, News, Trade settings, Limits, Kill and Risk changes); a type with no entries
  is hidden, and the pinned risk-change rows stay.
- Dashboard: the small chart on each strategy card now keeps a fixed height so cards line up. With
  five or more points it draws the chart; with one to four it shows the points with a faint guide
  line and a count such as "3 trades so far"; with none it shows a flat baseline and "No trades yet",
  so the line is never misleading.
- Dashboard: the top bar carries a live strip that says what is happening now, built only from data
  already held: open positions with their P&L, a position near its stop or with no stop, a recent
  fill, a running backtest with its phase, a recent signal, approvals waiting and the next candle
  countdown. Urgent items (an approval, a near-stop or a no-stop position) are pinned at the left and
  never scroll or fade; only the rest scroll, and only when they do not fit. On a phone the urgent
  items stay in a short form that fits beside the Stop button and the rest rotate. The near-stop
  distance uses the same price source as the Positions page. Items are ordered by urgency and new
  ones are briefly highlighted. The numbers refresh in place without restarting the motion, the edges
  fade softly, the motion pauses on hover or keyboard focus, and it
  respects reduced-motion by showing a static list. On a phone it shows one item at a time and
  rotates. When nothing is live it reads one calm line. It is a shrink-first cell, so it never takes
  width from the Stop-all button.
- A **lessons** list: a short, editable note of what past work taught, so an agent reads it
  before building the next strategy instead of repeating a dead end. `opentradingagents lessons`
  lists; `--add "text"` (with `--about` and `--strategy`), `--edit ID "text"` and `--remove ID`
  change it. Naming a strategy attaches the numbers from its latest recorded run; the agent never
  types those. At most 20 are kept, so the list stays read: a 21st is refused with a plain ask to
  edit, merge or remove one first, and a near-duplicate is refused with the one it matches. A
  lesson is one person's result on past data, not a rule, and it never changes your limits,
  trading modes, permissions or any hard rule. Text is plain only: anything key-shaped, or with
  invisible or direction-changing characters, is refused. The dashboard's Agents page gets a
  compact Lessons card to add, edit and remove them, and add/edit/remove are journalled.
- The case against: before testing an idea, your agent writes down why it may fail and which result would prove it wrong.
  `backtest` reads that back beside the numbers and says when it was written or changed after the first test. It is a
  note: it never changes a verdict.
- Away alerts, optional and off by default: a message on your phone through Slack, Discord, Telegram,
  ntfy or any webhook when something needs you. Per channel you choose urgent problems, decisions
  waiting, trades and a daily summary. A still-alive ping lets an outside monitor warn you when the
  computer sleeps or the engine hangs. You add a channel on the Connections page only; its address is
  kept like an API key and shown masked. Messages hold no keys, account numbers or links, and no money
  amounts unless you switch them on. `alerts` shows the status; no command takes an address.
- A **Data** page and its first two outside data sources. Connections is where you trade; Data is
  what your strategies and your agent can read. A new "Data" item sits next to Connections (under
  "More" on a phone) and lists every source as a card: what it gives, On/Off, what it needs
  (nothing, a contact, a key), its state (Ready, Needs a contact, Off, Limited, Error with a plain
  reason), last update, what it covers, which strategies use it, a link to its official page, and a
  Test button that makes one small request. Prices sources (the candle sources that exist today)
  are shown as "Built in" and cannot be switched off here. Outside sources start **off** and make
  no request until you switch them on; a key, if one were ever needed, is entered only on the page
  and stored with the OS keychain. A small code registry (`dashboard/sources.py`) backs it, so a
  later source is one more entry with nothing special-cased in the page. The same switches are on
  the command line: `opentradingagents sources`, `sources --on <id> --contact ...`, `--off`,
  `--test`. Settings live in `~/.opentradingagents/sources.json`, written atomically and owner-only
  (0600) under the shared lock, so the page and the command line never lose each other's change.
  The page's source list, filings and rates are POST endpoints behind the page token, so another
  web page cannot read the settings or trigger an outside request in your name.
  - **SEC EDGAR** (company filings), used by the news check for US stocks. No key; it asks for a
    contact you type yourself, sent only to the SEC (never read from git, the environment or a
    profile), validated as an email or an https address and shown back only masked
    (`y***@example.com`); it is never logged, journalled or returned in full. Without it the source
    stays "Needs a contact" and sends nothing. At most two
    requests a second, one at a time, to the two SEC hosts over HTTPS with no redirects, cached and
    with a back-off on 403/429. `opentradingagents filings SYMBOL [--days 30]` lists recent filings
    in plain words (8-K item meanings such as results, a leadership change, bankruptcy, a delisting
    notice; 10-Q, 10-K, Form 4, S-1/424B offerings), the acceptance time in UTC, and a link. When
    the source is on, the news check brief and the news check card list the important recent
    filings as sources to look at; your agent still decides, and nothing is blocked by a filing.
    The market's asset class decides what is looked up (from the repo's own tables, no denylist):
    only a US stock is looked up from the page or a news check, and on the command line an exact
    ticker you typed; a crypto pair, commodity, FX pair, index or ETF says "no filings for this
    market".
  - **US Treasury** daily rates (Economy). No key; the public yield-curve XML, parsed with
    document-type and entity declarations refused at the parser itself (so a UTF-16 payload a
    raw-byte scan would miss is still caught, and no internal entity is ever expanded). A day's
    rate is used only from the start of the next US business day (06:00 UTC, which is after
    midnight in New York all year), so a backtest never sees it early. A past year is kept without
    a refetch only once it is final (fetched after the year ended), so the last days of a year are
    never missing forever. `opentradingagents rates [--days N]` shows the latest known 3-month,
    2-year and 10-year rates and the 10y-2y gap (given only when both tenors are from the same
    day). A reader built with the same timing rule, and with binary-search lookups for a long
    backtest, is ready to plug into a strategy's `inputs:`; it is not wired into any strategy yet.
- `inputs: [funding, open_interest]` in strategy.md: a strategy can read the settled funding rate and
  open interest beside price, as known at each candle's close, the same in backtest, paper and live.
  When one is unknown no new position is opened. `list --inputs` shows which sources have them.
- Practice run: before going live, see the exact order your real account would place next, what
  is lost if its stop is hit, and every check a live entry makes, with nothing sent. A button on
  the paper page and `opentradingagents practice NAME --symbol SYM`; read-only, it changes nothing.
- An entry is refused when the exchange would liquidate it before its stop-loss, or less than
  `execution.liquidation_buffer_pct` (default 20% of the stop distance) past it. The refusal is
  journalled like other refusals and names the highest leverage at which that stop still works.
  Isolated margin uses the formula in `dashboard/liquidation.py`, at the worst fill the slippage
  limit allows; without the venue's maintenance margin only the farthest the liquidation can be
  is known, so a refusal on it is certain and anything else is "not checked", never "safe".
  Cross margin is "not checked" unless the venue gives a figure (new optional
  `BaseAdapter.liquidation_terms`, default None). After a fill, the venue's own liquidation is
  compared with the stop once and one `liquidation_before_stop` alert is raised when it comes
  first; nothing is closed. Shown in the approval box when useful, on a position only when the
  venue's figure is before or near the stop, and
  from the CLI as `opentradingagents liquidation` (JSON with `says`, no venue call).
- `backtest --why-few`: shows where the candles went when a strategy makes few trades. How many were
  warm-up, spent in a trade or free to enter, which rule held the free ones back, and how many entry
  signals became trades or were refused and why. Works for one market and for a pooled run, not for a
  rank strategy. It is on the strategy page too. Report only: the verdict, the pass rules and the
  number of tries stay the same. A run on one market that misses `trades_min` names the flag.
- `order-delay`: a read-only report of how long each live trade took from the signal to the
  order, and what that delay cost, measured from the signal's own price. A backtest fills at the candle close; live, time passes first.
  The live engine now writes timing marks on each live entry and signal exit (candle close, when
  the decision was made, an approval asked and answered when one was used, the order sent and the
  venue's answer), reduced to three plain buckets: "your computer" (the candle arriving and the
  decision, plus preparing and sending the order), "waiting for you" (a person answering an
  approval, never folded into the machine's time) and "the exchange" (the order's round trip).
  Beside them it shows how far price moved from the signal price to the fill, in percent and for
  or against you. It reports the middle value and the slowest per strategy and market and for all,
  and says plainly when there are too few trades to judge. Durations inside one process use a
  monotonic clock; only the candle close is wall time, and a clock that moved back reads
  "unknown", never a negative duration. Retries after a no-fill keep the filled order's time and
  the number of tries. Recording a time can never slow or stop an order. The dashboard shows one
  line in a trade's details and a small summary where a strategy's live results are shown; paper
  has no order, so nothing is shown there. Old journal rows without the marks keep working and are
  simply not counted. New module `dashboard/leadtime.py`; no venue is named in the core.
- Live motion on the dashboard. A number that changed counts to its new value with a short green or
  red flash, a new activity row slides in with the colour of what happened, a strategy card lights up
  when it trades, and the account curve moves with the live value. Only real changes move: opening a
  page, switching tabs or redrawing does not. Switch it off under Your profile; the system setting
  for reduced motion is respected.
- A full disk no longer stops the way out of a trade. When positions, the kill switch, a stop of new
  trades, the reached loss floor or the trade log cannot be saved, they are kept in memory: the kill
  switch, exits, stops hit at the venue, trailing stops, time limits and the loss floor go on. Before,
  the kill switch closed nothing and an exit was sent but never booked. No new trade opens until
  everything is saved, and an entry goes out only when its position can be saved. The page says it on
  top ("Nothing can be saved"), an alert is sent, and a command that could not save ends with an error.
  It is all written when there is room again. What is only in memory is lost if the app stops first.
- `wait --for KIND [KIND ...]`: your agent waits quietly (local files only, no venue call) until a
  signal, trade, approval, problem or stop happens and gets one answer with a `cursor`; `--since CURSOR`
  continues with no event missed or repeated. Read-only: it never approves, closes or changes anything.
- "What if": its own page (at `#whatif`, in the left menu next to Activity and under More on a
  phone, and reached from the What if link in the Real | Paper | What if switch on the Overview
  and Positions) that shows how the signals you did NOT trade would have ended, and which rule
  stopped each. The What if entry in the switch is a link that leaves the page, not an account
  mode, so the Overview is exactly what it is without the feature. It counts only the entry
  signals a live strategy was refused (most often "N positions are already open", also "open
  trades could lose X at their stops", a size under the venue minimum, or a market already
  held), joins each to the price it was logged with, and simulates its outcome with the same
  rules the backtest uses: entry at the next bar's open, the stop assumed to fill first when
  stop and target share a bar, a gap filled at the open, the venue's own costs, and the
  strategy's trailing, time-limit and exit-signal rules when it is still present. A refused
  signal that was opened on a retry is not counted; repeats of a state strategy while one
  what-if trade is open are not counted; one signal sent to two accounts is counted per
  account. The headline is in R (result over risk) and in dollars at the middle planned risk of
  the real trades on the account each signal was refused on, never the per-trade limit or another
  account's size (an ended account and the new one on a connection are two; R only, and no word on its loss floor, while that account has no real trade); a by-rule table says whether each rule "helped" (they would have lost) or "cost you"
  (they would have made), or is "too few to tell" under 20 finished signals; a list and a
  running-R curve sit next to the real account's result. An honest "if you had taken every
  one" block shows the most positions open at once, the worst running drop, whether each
  account's loss floor would have held at the worst moment (walked through time: the result so far
  minus the planned risk of everything open then, real and what-if), and a "with one more slot" estimate against the real trades
  for the max open positions limit plus 1, 2 and 3. It is labelled an estimate from past
  prices, not advice, and never suggests changing a limit. Losers are shown as plainly as
  winners. A compact "N signals not traded: +X R" line on the Desk links to it. Prices are
  computed in the background, one market at a time, cached on disk (finished outcomes are
  final and never recomputed, open ones refresh when a new candle closes); nothing here calls
  a venue on a page load or from the trading loop, so a price error cannot disturb trading.
  New command `opentradingagents what-if [--strategy X] [--symbol Y] [--connection Z]
  [--account A] [--since DATE] [--rule R] [--extra-slots N]` and endpoint `GET /api/whatif` return the same
  JSON with a `says` summary.
- See the dashboard from another device, behind a rotating access code. Off by default; the
  local dashboard does not change. `dashboard --remote` adds a second listener on its own
  loopback port (8766) where every request needs a session, starts a Cloudflare quick tunnel
  when `cloudflared` is installed (or takes `--public-host` for your own tunnel or Tailscale),
  and prints the link. `access-code` prints the 10-digit code, which changes every 10 minutes.
  Wrong codes slow down rather than pause: after 5, each one makes the next try wait longer, up
  to a minute, and a browser that signed in before has its own count, so a stranger with the link
  cannot block the owner. A browser stays signed in for 12 hours, with Sign out and
  `remote --end-sessions`. What the link may do is checked by the server on every request:
  `read` (see everything, change nothing, the default), `view` (also press Stop all trading and
  Stop new trades; allowing new trades again needs `full`),
  `full` (all but keys) and keys over the link. Only the user raises it, on a dashboard page,
  with a passphrase only they know (stored as a salted PBKDF2 hash, never shown by any command);
  the first one is set, and a forgotten one cleared, only on the page of the computer that runs the
  dashboard, never over the link and by no command, so nobody else can claim it that way;
  the command line can only lower. What is in force is the lower of config.yaml and what a page
  approved, so a hand edit of config.yaml raises nothing. Power is per browser: one that only
  entered the code gets view and stop at most; full control and keys need the passphrase in that
  browser, and lowering ends every unlock at once. Sign-ins, wrong codes, unlocks, raises and
  lowers are journalled, and every action over the link is marked `remote`, never `dashboard`. This computer's own page shows a calm "Remote access
  is on" banner (what the link may do, how many browsers are signed in and unlocked, End all
  sessions, Manage); a user who never used remote access sees nothing. Both pages open a **Remote
  access** panel, on this computer from the banner's Manage and on the remote page from Manage in
  the top bar: it shows what the link may do now, picks a level with its risk note, carries the
  passphrase field only when raising, changes the passphrase (and on this computer's page also sets
  the first one and clears a forgotten one), and offers Unlock on a locked remote browser.
  Passphrase fields are cleared after every answer and the live form is never rebuilt while you
  type. The tunnel stops with the dashboard, also when the dashboard is killed. Remote pages update every few
  seconds and say which mode they are in. New skill `opentradingagents-remote`, and GrokBot in
  INSTALL.md.
- Accounts on a connection. When the account behind a connection ends (time ran out, its loss
  limit, it passed) or a new one starts on the same keys, OTA now notices it, carefully: a new
  account id must show on two good reads, an error or a read with no id never counts. Nothing
  new opens on that connection until you choose: its strategies are switched off and offered
  back, waiting approvals are cancelled, and a position of the old account is looked for on the
  venue before it is taken off the books (its result then reads "not known", never an estimate).
  One card on Overview, Positions and Activity says what ended and why, with its result, and
  "Start on the new account" asks for the new account's own loss floor (required, it can only
  tighten the shared one) and which strategies trade on it, nothing preselected. The loss is
  then counted from the new account's balance. An order prepared for one account is refused if
  the venue shows another at send time. An Account menu next to the venue menu shows the
  account now (the default), an ended one (read only) or all of them (P&L added up; floors,
  room and equity never joined). New `opentradingagents accounts`, and `--account` on `trading`
  and `review`. A balance that rises with nothing open is held as a top-up or reset, not
  profit, until you choose how the loss is counted. Adapters may say which account they trade
  through the optional `account_identity()`; Fortell does it from reads it already makes.
  Existing homes need no step: records are added in `accounts.json` (0600); `trades.jsonl` is
  never rewritten. Old rows go to the current account only where it can be shown (the venue's
  start time, or the connection was set up on this account), else to "Earlier account".
  A start that is refused changes nothing: every check runs first, the start is put on record,
  and only then is a position moved or taken off the books; one cut off by a crash is finished
  at the next start of the app, and nothing new opens until then. An account marked ended by
  mistake can be taken back on the page ("It has not ended"): the venue is read again and must
  say itself that the account is active, the loss count, floors and limits stay as they were and
  its strategies stay off. Each of these choices is for the account the page showed: if another
  one is there by then, nothing is changed and the page asks you to look again. A
  position the app cannot tell from your own trade is held for your answer, and Stop all trading
  does not close it: the notice, the position, the confirm window and the stop summary say so.
- A new account and the loss floor work together. The floor you set for one account now closes its
  positions when it is the tighter one; before, it only refused new entries. A new account with a
  smaller balance is never read as a loss of the old one, so nothing is closed over it. Starting it
  clears a floor the old account had reached, never one of its own, and measures its balance and
  currency together. Raising the shared floor does not free an account stopped at its own floor;
  Re-measure does. The time its strategies were off while it waited is on record, so live vs
  backtest does not count that time as missed trades.
- Start from your goal. Onboarding now begins with the goal in your own words plus a kind
  (learn, test or trade), defined once so the chat and the dashboard share it. The kind shapes
  the rest: learn and test are not asked about a venue, risk per trade or the loss floor until
  you decide to trade; trade asks everything. Beginners get "let your agent decide" for the
  trader type and a one-tap "use the recommended rules" for the pass rules, both recorded as
  real choices; the floor is still never defaulted and never set by an agent. A new
  `opentradingagents next` command, and one derivation shared by the CLI, the Overview and the
  Desk, says where you are on the one path (Setup, Describe, Backtest, Paper, Live), the next
  thing to do, and whether it is yours or your agent's to do, and never goes backward. The
  Overview gains a goal card below the limits, with the one path, the next thing to do, one
  button only when you must act, and an account's extra steps after Live; it shows a short
  "Live" card once something trades. The Describe step starts from the goal with two ways in,
  each giving the exact sentence to say; the profile is grouped (Your goal, About you, Where you
  trade, Limits and rules) instead of a numbered quiz, with each answered question on one row you
  can open to change. An
  optional, generic adapter hook (`BaseAdapter.journey`) lets an account show its own extra
  steps after Live, under that account's name, read from the last cached account read and never
  from a fresh venue call; no real venue uses it yet. The money rules are unchanged: `profile
  --set` and `limits --set` can still only tighten, and a first floor is still set only in the
  dashboard. The first-run screen does not come back after the upgrade for someone already set up
  (anything deployed, or a profile from before the goal question). `next` writes no file. The
  paper progress on the dashboard is worked out on its own thread, at most every five minutes,
  so the live loop never waits for it.
- Stop new trades: an account-wide switch (`stop-entries [--for 8h]`, and a calmer button beside
  "Stop all trading" in the dashboard) that opens no new position while every open position keeps
  its stop, target, trailing stop, time limit and exit signals. Your agent can stop new trades from
  the CLI; only you can allow them again, with "Allow new trades" in the dashboard.
- The approval box says "Price has not moved since the signal" instead of "+0.00% against you".
- `live-check <strategy> [--symbol X] [--connection NAME]`: live vs backtest, report-only. For a
  strategy and market that has traded on a connection, it replays the same backtest engine over
  the same dates, with the same candles source, exits and venue costs, and lines the two up trade
  by trade: did live take the trades the backtest took, at what price and with what result? It
  matches a live trade to a backtest trade by strategy, market, side and the signal bar in the
  signal id (the bar before the backtest trade's fill), never by nearest date, and splits the
  trades into matched (including trades the backtest still holds, and positions still open live),
  live only, trades live took a candle or two late, and backtest only. A backtest-only trade is a
  miss only inside the live window and while the connection was on, with the reason the journal
  recorded (skipped, rejected with its reasons, a failed order's message, no fill, a pause, the
  kill switch, an expired approval) or "no record of why"; trades before the strategy went live,
  or while it was off, are not misses. The live window starts at the earlier of the deployment's
  start and the first live trade, and off stretches are read from both the deployment journal and
  the trade_settings rows. For matched trades it shows the entry difference in bps (signed so
  positive is worse for you; not judged when the replay prices are a different venue's), the
  result in R in both and the gap, with a 95% interval of the mean gap to say what luck explains,
  comparing in R rather than money because live sizing differs. Both sides pay the same fees: a
  close the engine worked out itself has the entry fee (and the exit fee, when the venue gave none)
  taken off before it is compared, a result the venue reported is used as it is, and an older close
  that does not say which it was is marked and never settles the verdict. The `closed` journal row
  now records this as `pnl_fees` (`all`, `exit` or `none`). It replays the locked version the live
  row runs. It measures the entry
  slippage against `expected_price` and reads it against the `slippage_bps` the backtest assumed,
  with count, mean, median and range, and keeps the delay from the signal bar's close separate.
  With fewer than ten trades it says the sample is too small and still shows the numbers, and it
  only states a difference from the assumption when it is more than noise. When the measured
  slippage is clearly above the assumption it shows the exact `--slippage-bps N` flag to re-run
  the backtest at the measured rate, as a suggestion only. The live detail page shows it as a
  "Live vs backtest" section, computed on demand when the page opens. It changes nothing: not a
  setting, not a mode, not a cost.
- `streak <strategy>`: report-only, how long a run of losses in a row is normal over the next 50
  and 100 trades (plain and block resampled, the longer kept) and what the 1-in-20 run costs at
  your risk. Without `--symbol` all the strategy's markets count together, in the order the trades
  closed. Shows on the Ready-to-trade card, the go-live banner, and the `backtest` output.
- `odds`: the chance to pass an account's rules (profit target, loss limits, deadline), or to be in
  profit after N trades, beside the same number with no edge and a likely range. Report only. Also on
  the connection card; `--strategy` works from a saved backtest without a connection. It gives no figure
  under 20 finished trades or when they were all wins or all losses, and never says 0% or 100%.
- Strategy code check: `validate` now reads and tries each `signal.py` for common mistakes: reaching the network, files or
  keys, a different answer for the same candles, an entry with no stop or a stop on the wrong side, a crash on flat prices.
  Code seen to reach outside is reported and not run. It catches mistakes; it is not a sandbox, so read a stranger's code.
- What was tested is what trades. Starting paper or going live saves a locked copy of the
  strategy (`strategy.md` and its `.py` files) under `versions/<id>/`, and that row runs the copy:
  signals, exits, stops, targets, risk, timeframe, lookback and data source. An edit to the files
  no longer reaches a running strategy at the next candle. The row shows "Edited since it started"
  with the changes in plain words (settings old and new, code files with line counts) and keeps
  the locked version until the user switches it. `version-diff` and
  `version-switch --confirm-switch` (CLI) and the row line on the Desk (page) do this. A paper
  switch starts the paper record again from now, with the old dates in the journal. A live switch
  runs the go-live checks for the exact version, with the same `--anyway` escape and no other.
  An open position keeps the version it opened under, with its exits, until it closes; a switch
  never moves a stop at the exchange. Rows from before this release are locked at the first start
  to the files as they are (same signals, no order, no paper restart) and say "not known if this
  is what was tested". A missing or changed copy opens nothing and keeps exits running.
  `execution.lock_version` (default on) and `version-lock --on/--off` restore today's behaviour;
  a live row follows the files only with `--confirm-switch`.
- `backtest --nearby`: a report-only robustness check for your settings. It nudges each numeric
  parameter one at a time by about -20%, -10%, +10% and +20% (an integer setting moves by at
  least one, and two steps that land on the same whole number merge, so each row shows the real
  change next to the value it tried), re-runs the same backtest (same candles, costs, exits and
  funding; only that one parameter changes), and reports how many of those nearby settings still
  make money with at least half the base steadiness. It labels the result steady, mixed or
  fragile: steady needs both 80% or more holding overall AND no single setting that broke on
  half or more of its own steps, so one setting that falls apart makes the whole thing mixed and
  is named plainly. A step whose numbers come back exactly equal to the base run changed nothing,
  so it is marked "no effect" and kept out of the counts rather than padding the score. It names
  the weakest setting when something fails, and adds one plain sentence to the result. It is a
  check, not an optimiser: it never names or ranks a best
  setting, never changes the pass or fail verdict, and its neighbour runs are not recorded as
  runs or counted as tried variants. Works on single-market, ranking and pooled runs; with
  `--holdout` the neighbours never see the held-back tail. The backtest detail page shows it as
  a "Do nearby settings work too?" card in "Is the edge real?". Runs saved before this existed
  are unaffected, and without the flag the output is byte-for-byte as before.
- Two optional entry pauses, both off until you switch them on, under `limits` in the config
  (and on the Connections page, Your limits). They refuse only NEW entries; exits, stops,
  targets, trailing stops, the kill switch and anything already open are never touched, and
  paper tracking is not affected. **Pause after stops** (per connection): `pause_after_stops`
  stop-outs within `pause_stops_window_hours` pause new entries for `pause_stops_hours`.
  **Pause after a loss** (per strategy, market, side and connection): a losing close pauses
  new entries on that side for `pause_after_loss_candles` candle closes of the strategy's
  timeframe; the other side stays open and a later winning close clears it. The CLI can switch
  a pause on or make it stricter; switching one off or loosening it is done in the dashboard.
  Choosing a pause does not count as choosing your money limits. Not modelled in backtests.

### Changed
- **Setup says where each button goes.** The top-right header button now reads "Go to dashboard"
  instead of "Skip", and it leaves setup from any screen: on a local session it does what "Not now"
  does on the last screen, and over a remote link it only closes setup. The step-by-step move is now a
  "Skip this step" button in the footer, just left of Next, on every screen but the last (where it
  would be the same as leaving). "Not now", Start, Back and Next are unchanged, and neither new button
  saves anything typed but not submitted.
- The Overview activity feed shows the short form of a signal, skip and refusal as well as a fill and a
  close, so each reads as one whole sentence; the figures are on the row's details page. The Agents card
  grows with its content instead of scrolling inside a fixed height. A backtest run made only to look
  (`backtest --no-record`) now reads as a sentence, "Quick test &lt;strategy> &lt;pass or fail>, not saved".
- **Backtests and new paper records charge every cost of the venue they stand for.** Funding is charged
  at every settlement a position was held through: the venue's own settled history (Phoenix, Binance
  USD-M, Hyperliquid and its dexes, and Phoenix for Fortell), else the Binance perpetual of the same coin
  as a named stand-in, else a stated typical rate that is marked assumed. Slippage is the mean of your own
  fills on the venue once there are 30 real entries, and stops get their own number from 30 stop fills
  (`--stop-slippage-bps` replaces it). The result has what fee, slippage and funding each took in dollars
  (`cost_usd`, `costs.charged_usd`), and on a stock that trades 24/7 what its stops at the US open took,
  and the results page shows it. Those stops are left out of your measured stop slippage, so they are
  charged once. Random entries, nearby settings and the sceptic check's reruns pay what the run paid, and
  the tests of Auto ideas, the sealed part and the parked ideas included, charge the same costs.
  **A new run of an old strategy can show
  a different return.** Saved runs and paper records already running keep their numbers and are marked
  "made without funding". `--funding-bps 0` runs without funding, as before. With `--holdout`, both parts
  now pay `--funding-bps`; it was dropped before. A flat `--funding-bps` is paid for the time held, also
  across a hole in the candles. A shared report leaves out your fill counts.
- **A signal that is checked too long after its candle closed no longer opens a trade.** It opened before, at
  whatever the price was by then. Now that one entry is skipped, on Auto and on Ask me, and the journal says "this
  signal was checked N min after its candle closed, so it may be old". The limit is 5 minutes on candles of 1h and
  longer and a tenth of the candle on shorter ones, never less than 2 minutes. Every other trade opens as usual, and
  exits, stops and closes always go out. A signal missed while the app was off or asleep still follows your late
  signal setting; retries, approvals and a strategy switched on in the middle of a candle work as before.
- Turning trading back on after the kill switch is the user's step, in the dashboard: `unkill` is
  removed, and **Resume trading** now shows on every banner that says trading is stopped, also while
  a position is still open. The dashboard's web address refuses what loosens when the call does not
  come from the page: resuming, a looser limit or pass rule, a strategy set to trade more, going
  live, approving an order, connecting or removing a connection, and measuring the loss floor again.
  Stopping, tightening and switching off need no such check, but are recorded as a script's and
  handled as from the CLI: a tighter rule keeps the losses counted so far and a reached floor stays
  reached. `promote` and `trade` stay the way for your agent after your yes. A program running as you can still imitate a browser: this stops a habit, not an attacker.
- The deflated Sharpe now counts every try, not every strategy. The trial count used to be the
  number of distinct strategies with a recorded backtest, so forty settings of one strategy
  counted as one try and an edited `signal.py` under the same `version:` was not counted at all.
  Each run now stores a `fingerprint` of its exact version (every `.py` file plus the settings
  that decide what it does), and the count has two honest ends: the **strict** end counts every
  distinct version on every distinct market, over all strategies (the same version run again
  with other costs or more bars is not a new try, but running one idea on several markets and
  keeping the best is, because that is a choice made on the results); the **lenient** end counts
  only the distinct strategies. The `deflated` block reports both counts and the probability at
  each (`deflated_sharpe` strict, `deflated_sharpe_lenient`), the `says` line names both, and the
  backtest page shows the range. `--nearby` neighbours are never counted. Old runs with no
  fingerprint fall back to strategy + version + params. **The pass rules, defaults and verdict
  logic do not change**, and `deflated_sharpe_min` stays opt-in and off by default. But that
  floor now reads the stricter count, so a user who has turned it on can see a run that used to
  pass now fail, because the honest trial count is higher. Nothing running on paper or live
  changes. `--trials N` still sets the count by hand and overrides both ends.
- `backtest --holdout` now records that the held-back window was looked at, with its dates and
  result, and says how many distinct versions of the strategy have now looked at an overlapping
  window ("3 versions have looked at this held-back window, so it is no longer unseen"). A second look by the same
  version is not a new look. Nothing is blocked; this is honesty, not a sealed exam.
- The "how many tries" counter (`variants.py`, the per-strategy variant count and its
  best-of-N warning) now uses the same fingerprint, so an edited `signal.py` counts as a new
  version and a re-run with other costs does not. It also reports "version N of this strategy"
  and how many versions have been tried in all.
- "Stop all trading" now gives instant, honest feedback instead of a silent wait. Within a frame
  of confirming, the dialog closes and a banner with a spinner says "Stopping trading..."; a second
  click cannot send it twice, and the top Stop button steps aside while it runs. As each position
  closes, the engine's own trade events feed a live line ("2 of 4 closed. Latest: ZEPH closed +$0.45") and
  mark that row "Closing..." then leaving, so the long one-by-one close is visible as it happens.
  When the engine confirms the result, a summary stays until dismissed: "Trading stopped. 4
  positions closed, +$1.48", or, in the danger style, which position is still open and that the
  app keeps trying to close it. The result is never claimed before the engine confirms it. If the
  request fails, times out, the page is reloaded mid-stop, or the stop came from the command line or
  another tab, the banner reads the real state from the server ("Stopping. 2 positions are still
  open.") rather than a local guess. The same calm progress banner covers Resume. The close order,
  locking and close logic are unchanged; only the feedback is new. The banner announces itself to
  screen readers (aria-live), respects reduced motion, and does not shift the layout.
- `promote --to live --approval auto` now needs `--confirm-auto`, as `trade --mode auto` already did. Before, it
  started trading without asking. `--approval ask` works as before.
- README: the title is now "OTA: Open Trading Agents", and it opens with what OTA is and what
  makes it different. Package, plugin and command names are unchanged.
- A strategy card now says which saved run its numbers come from and whether that run charged
  costs. One quiet line under the figures reads, for example, "Try 1 of 2 · best with costs ·
  costs 4.5 + 3 bps", or "Latest try · no costs charged" in amber, or "costs not recorded" for an
  older run. When several runs exist, a run that charged real costs is now picked over one that
  charged none or did not record them, so a no-cost best case never becomes the headline while a
  costed run exists. A no-cost run is used only when nothing else exists. The number, the
  sparkline, the verdict and the line always name the same run, and the paper page is compared
  against the costed backtest. Pass rules and saved results are unchanged.
- The paper detail page now reads as the twin of the backtest detail page: one header banner with
  the single answer to "how is it doing?" (ready, not ready yet with the plain reason, drifting,
  behind the backtest, or too early), its own glyph for each state, and the single Go live button
  inside the banner; a chip row; the same six tiles (each paper number against the backtest's);
  three columns for what it holds now, the last closed trade, and the readiness checklist; the
  equity curve; a two-column "Paper vs backtest" in the Tuned-vs-untuned style; the fills in the
  backtest trade-table style with every closed trade kept behind a "Show all" button; and a slim
  row naming the backtest it is the forward test of. The price source is shown as a safe label, so
  a file path or a feed URL never reaches the page. On a phone each trade row is two lines and the
  page never scrolls sideways. No number is shown three times any more, and there is only one Go
  live button.
- On a phone, the Connections tab no longer shows a blank blue dot when nothing is connected yet.
- Backtests, the strategy card and paper charge the costs of the venue you trade on, not of the
  source the prices come from. Pick the venue once: the one a strategy is set to trade on, else
  `execution.venue` in the config, else your only connected venue, else the one picked during
  setup. `backtest --venue <name>` tests another. Costs you type (`--fee-bps`, `--slippage-bps`,
  or `execution` in the config) always win. With no venue, or one whose costs are not known, a
  typical 10 + 5 bps per side is charged and the result warns that it is an assumption. Every
  result keeps where its costs came from. **Backtests run without cost flags, and strategy cards,
  charged nothing before, so they will now read lower;** `--fee-bps 0 --slippage-bps 0` still
  runs free. Results already saved are not changed.

### Fixed
- The "Finish setting up" window no longer looks stuck. It read the history of your test runs once for
  every strategy, so on a long history it could sit on "Reading your account" for a long time. It now reads the
  history once. While it loads it shows a small spinner (still, if you ask for less motion), no money line
  until the answer is in (it used to say "practice money" even for a real or evaluation account), and after
  about eight seconds a calm line that you can close the window. On an error it keeps the message and a
  "Try again" button.
- The runs list the Desk polls is much lighter. `GET /api/runs` with no strategy sends one row a run for
  the whole history, and the equity curve is the bulk of it; on a long history that is megabytes on every
  Desk load. The list now carries no trades and a small thinned curve (at most 48 points, always the first,
  last, lowest and highest) in place of the full one, so each card's sparkline looks the same and draws from
  the list with no extra request. It is built once and read again only when the file changed. A strategy's
  own runs and a single run by number are unchanged: the full curve and the trades are still there.
- The Venue menu now lists each venue once. Two accounts of the same venue used to make two rows that both read the same venue name. There is now one row per venue, with a
  quiet "2 accounts" when it holds more than one, and choosing it scopes the Desk to all of that venue's
  accounts. The accounts are told apart in the Account menu beside it, each with its connection and size
  on a second line, and picking one narrows the Desk (and the What if line, which reads one account) to
  that one account. The Account menu lists the venue's accounts, so picking one no longer empties it, and
  a scope you saved before this change still leads to its venue. Following this, three spots that still
  read the venue name twice for two accounts of one venue now tell them apart by the account (its label,
  and its connection when two accounts share a label): the Overview card, which shows the named single
  account when one is picked under "All venues" instead of the "All accounts" title; the equity chart
  legend; and the Limits per-venue columns, whose corner reads "Per account" when the columns are one
  venue. The narrow legend and headings clip a long name with an ellipsis and keep the whole name in the
  hover.
- The live price stream no longer drops again and again with many markets. After a reconnect every market was read and
  worked out again before the stream was read, which took longer than the minute the venue waits for an answer, so it ended
  the stream and everything began again, at full processor use. The stream is read at once now, missed candles are read
  beside it, and only a market with a new closed candle or an open position is worked out again. A closed candle is never
  decided on while candles before it are missing.
- **A stop-loss at Fortell that is not the one that was set is no longer taken for it.** After an entry any stop on the market
  counted. Now its trigger, its side and the size it covers are compared, out of the same account read. One that triggers
  further away, would not close this side or covers only a part is said like a missing stop. A closer stop is fine, and
  what Fortell leaves empty is never held against it.
- **A strategy set to Off still leaves its open trade when it turns to the other side.** Only a plain exit got through
  before, so a reversal left the trade open. The same for a reversal that comes too late to open a new trade. It closes
  the trade and opens nothing.
- **A strategy's exit reaches a trade that outlived its simulated one.** A strategy was asked what to do with the position of
  its simulation. When the simulation was stopped out on its own prices and the real trade was not, it was told it held
  nothing and its exit never came. It is now asked once per closed candle with the side really held, and only a way out is
  taken from the answer. Nothing opens because of it.
- **An open gain that a stop can still give back now counts as risk.** The room before your loss limit comes from the
  account's value, which already holds open gains and losses, but an open trade was counted from its entry to its stop. A
  trade with $0.70 at risk and a $2.00 open gain can give back $2.70 and counted as $0.70, and an open loss counted twice
  in part. The entry check now counts from the price now, with no extra call to the venue. Open risk on the page and your
  own max open risk keep the figure from the entry.
- **An overloaded computer could stop the position check.** Every page request worked out the whole state on its
  own, part of it while holding a lock the trading loops need, and read the whole backtest history each time.
  With a dozen requests at once the open positions went unchecked for 16 minutes. Now the state and the other
  heavy answers are worked out once for all who ask, never under that lock, and the loops only ask for the state
  to be sent. When too many requests work at once the page is told "busy" and asks again by itself; Stop all
  trading, Stop new trades and approvals always go first. A state that could not be renewed in time shows its age.
  The app also says itself when the position check is late (three times its pace): a line on the page, an item
  under Alerts, a message to your alert channels when positions are open and it lasts two minutes, and
  `position_check` in `opentradingagents trading` (`dashboard/busy.py`). No trading rule is changed.
- **A test on a market the strategy does not list is found again.** The sceptic check said "no run on this market" for a strategy
  tested on a market that its own file does not name, although the test was on record. It now uses that market's own main run.
  Its reruns are also charged the stop at the US open and the event pause of the run they repeat.
- A goal you are typing on Your profile is no longer lost when the page repaints. Only a goal with a kind was kept.
- The activity log check no longer says "edited" when nobody edited anything. When a program was paused while
  it held the log and others wrote more than 50 entries meanwhile, the check took its entry for a changed one.
  It now says that the order of these entries cannot be checked, as it did for fewer of them.
- The backtest now fills four edge cases the way live trading does. **A backtest you run again can show
  other numbers than before, with the same rules and the same prices**; a saved run keeps its numbers until
  you run it again, paper results are worked out again by themselves. Longs and shorts are treated the same.
  - A price that jumps over the target fills at the open it jumped to, not at the target, as a jump over
    the stop already did. Results with such jumps get better.
  - An entry whose target the next open has already reached is skipped, as live skips it, and counted in
    `skipped_entries`. It used to be booked at the target, a price that may never have traded. The check
    behind `--why-few` counts these on their own.
  - In a run with a warm-up (paper, live against backtest, the held-out part), the first traded bar now
    counts in the worst drop, the Sharpe and the deflated Sharpe. A trade that lost 20% on that bar showed
    a worst drop of 0%.
  - `--funding-bps` is paid for the time a position is held, also over hours that are missing from the
    data, in single-market and ranking strategies. On candles of the US session only, a position held over
    nights and weekends paid for about a fifth of that time.
  - The What if page judges a new result by the same two target rules. A finished one keeps its number.
- A connection refused over a security certificate now says what to do. "CERTIFICATE_VERIFY_FAILED ...
  (_ssl.c:1032)" told nobody that the date on the computer was wrong. The connect window, Test, the Finish setup
  card, price reads, the data sources and the command line now say the likely cause, what to do, how to check
  whether the site itself is at fault, and that the key was not sent. An expired certificate, one from an unknown
  issuer (with the "Install Certificates" step for Python from python.org on a Mac) and one for another name are
  told apart. The technical text is kept behind the message, without keys, and in the trade journal. Certificate
  checks stay on, with no setting to turn them off, and nothing about orders changed.
- A safety setting you had just made stricter could be put back to the looser one. When you saved it on the page
  in the same moment as your agent saved a change, the agent's change was judged against the older setting and
  then written over yours. The sceptic check, late signals, the news sources, the test plan, the hard limits, the
  pass rules a program posts to the dashboard and switching the version lock off are now read, judged and written
  as one step. A set of limits is written all or none. The book recorder no longer loses one of two changes made at
  once. Trading does not wait for any of this.
- **Keys typed for your own adapter went to a venue.** In the connect window, picking a built-in venue first and
  then your own adapter under "More" sent the keys you typed for the adapter to that venue. The window now sends
  only what it shows as chosen, in every order of clicks, and typed keys are cleared when you choose something
  else. As a second guard, the dashboard refuses a request that names parts of two connections before a key is
  used or saved. If you tried it in that order before, make a new key at your broker.
- Phone: the tab bar no longer covers the last row of the connect window (Connect & test) and of Finish setup.
- Three follow-ups to late signals, the event pause and the order book check. An entry that goes out late
  (found when the app was back on, tried again after a passing fault, approved after a wait, or brought late
  by a slow price source) is checked against the **event pause** at the moment it is sent too, and is held
  when the pause covers either moment. An entry on time, a backtest, paper and a practice run decide as
  before. When your own switch-off rule fires while the **order book** is read, the journal names the rule and
  its reason, not a changed setting. Over the **remote link**, the settings that only the computer itself may
  change (late signals, order book check, event pause, news sources, sceptic check) show their buttons as not
  available and say where to change them.
- Over the remote link, the Finish setup card could show the balance and settings from before a change for up
  to 30 seconds, when it was read right after that change.
- What you choose while a signal is being worked out now wins over it. The live loop hands an entry to the
  trader with the setting it saw a moment before; when you switched the strategy to Off or Ask, switched its
  version or dropped it in between, the entry could still go out. The trader now reads the live row again, under
  its lock, before every entry, and sends nothing when it changed or cannot be read. The journal says why. An exit
  and the close of a reversal always go through.
- macOS: exchange keys belong to one data folder. The Keychain was asked by connection name alone, so a
  second dashboard on another `OPENTRADINGAGENTS_HOME` (a preview, a test, a copy) with a connection of
  the same name was given the keys of the first and could close its positions. The usual folder keeps
  its keys as they are. If you run on another folder, connect the exchange there once more.
- A failed entry that waits to be tried again now also ends for good when new trades were stopped or
  the loss floor was reached since its first try. Before, it could still go out by itself after you
  allowed new trades again or released the floor.
- `validate` reads every file in a strategy's folder, not only `signal.py`. A second `.py` file could
  reach the network unseen, or take the place of a Python module by having its name; compiled files
  and packages could not be read at all. All of these are errors now, and a running strategy never
  loads them. The `.py` file itself runs, never a compiled copy of it from `__pycache__`.
- `validate` refuses a name that an allowed module only uses itself. `from dashboard.library import
  Path` passed, and `Path(...).replace(...)` renames a file.
- A strategy can no longer change what it shares with the app and every other strategy.
  `library.load("repos").clear()` emptied the list the Library page shows: the library now gives out
  copies. `validate` refuses an attribute write on anything but a strategy's own `self`
  (`statistics.mean = mine`), a change to an imported name, and what Python itself shares, such as
  `decimal.getcontext()` or `random.seed()`. The process that tries the strategy also compares the
  shared modules, and a strategy that ends that process early is an error, not "skipped".
- A file beside `signal.py` with the name of an installed package is an error in `validate`, and a new
  backtest or start with it is refused: which of the two ran depended on the computer. A strategy that
  already runs keeps loading as it did, so its exits keep running.
- A change to a strategy's `inputs` (funding, open interest) is now a new version, so a running
  strategy shows it as an edit. Strategies without inputs keep their id. A copy locked before this
  keeps running, and is not called edited while its files are the same.
- Dashboard on a phone: the Limits table no longer shows "Opened" and "Side" on every row. Each table
  names its own values.
- Sharing a backtest report no longer crashes. The "Is the edge real?" block of the report was
  built and then not returned, so any run saved with those checks could not be shared.
- A position whose stop was refused and whose emergency close failed too is no longer lost.
  Some adapters said it was closed, and the app journalled a plain failure with no record, so
  nothing tried the close again and the kill switch could not see it. It is now kept as open
  without a stop, said plainly, and closed as soon as the exchange allows it. Its risk counts as
  unmeasured until then.
- Stop all trading no longer gives up at the first connection it cannot use. Missing keys, or
  any error other than an adapter's own, stopped the loop and left every position after it
  open. Each position is now tried on its own, one that cannot be closed is retried like any
  refused close, and the page names what is still open instead of counting it as closed. The
  reply of `kill` keeps `closed` for closes that went through and adds `failed`.
- Live trading now honours a strategy's `allow_short` and `max_leverage`, as the backtest does.
  Live ignored both: a long-only strategy could open a short, and one capped at 1x its equity
  could open several times that. A short signal from a strategy that does not short closes its
  long and opens nothing. A strategy that sets no `max_leverage` has the default, 1.0, so its
  live positions are now held to 1x the account's equity, the size its backtest used.
- Two approval requests for one market can no longer open two positions. Approving a second
  request from the same strategy placed a second order and overwrote the first position's
  record. A newer signal now replaces the older waiting request, and an approval is refused
  while that market already has a position on the connection.
- One line of the trade journal cut off by a crash no longer stops every entry until the file is
  repaired by hand. The line is skipped, reported once, and counted on the safe side: as one order
  if it may be from the last hour, and as an unknown loss if it may be from today, which refuses
  entries when an account's balance today is not known either.

- On an exchange that lists its closed trades, a position is no longer booked closed only because
  a few reads did not show it. The app waits until the exchange lists the close, and books that
  figure. Until then it stays covered by its exits, the kill switch and the limits. After ten
  minutes with neither the position nor its close, it is booked as an estimate, and says so.
- `opentradingagents profile --set` is no longer a side door around the tighten-only
  limits. Its two money answers (risk per trade and the loss floor) land in the hard limits
  and were written with no direction check, no finite check and no journal entry, so
  `profile --set max_total_loss_usd=1000000` undid a floor `limits --set` would have kept.
  Every money answer from outside the dashboard now passes the same gate as `limits --set`
  (`state.limits_loosening_reason`): it can only tighten, a first floor is refused with the
  same sentence, and each change is journalled as `limits_set`. A refused answer writes
  nothing and is not marked answered. The dashboard's profile page keeps its own path and can
  still set or raise them. Money answers must be finite everywhere. `init --force` keeps the
  limits already in config.yaml and refuses to replace a file it cannot read.
- A position whose reads fail to show it is no longer booked closed across a gap in the reads.
  The clock ran from the first miss for ever, so one miss, ten minutes of sleep and one more
  miss booked a live position closed and cancelled its stop. A gap longer than two minutes (or
  three check intervals) now starts the count and the clock over.
- A close never trusts one empty read, and never cancels protection before the position is
  confirmed gone. An adapter's `close()` took one position read that did not show the position
  as "nothing to close": it cancelled the position's stop and target and returned `{}`, which
  the engine booked as closed at once. One such read can miss a position that is still open,
  which then had no stop and was no longer tracked. Now `close()` cancels nothing on an empty
  read; the engine counts it as one miss in the reconcile check that already books a close the
  venue made (two fresh reads in a row, no stop or target of it still active) and books it,
  with the venue's own fill and reason, and cancels the leftovers only once confirmed. Until
  then the position stays on the books with its stop and the close is retried like a refused
  one (not while a miss is being confirmed, so no extra orders). After a close order, every
  adapter cancels the stop only when one more fresh read agrees (`BaseAdapter.confirm_closed`).
  Fortell's `close()` cancelled the stop right after the order without checking the account; it
  now waits for the position to leave, and a refusal named in a 200 reply counts only while
  the position still shows. Covers CCXT (and Hyperliquid), Bullet, Imperial, Jupiter Perps,
  Pacifica, Phoenix and Fortell.
- One number that is not a number (NaN) no longer switches a limit off. Every comparison with
  NaN is false, so a single NaN P&L from an exchange let entries past the daily loss limit until
  midnight UTC, and a hand-written `.nan` or `.inf` limit in config.yaml did the same. An entry
  is now refused, naming the number, when a limit, the order or the account holds one; a close
  is never booked with one.
- Exits are no longer lost to a late or sleeping dashboard. An exit signal for a position
  your agent holds for that strategy never expires now (entries still do), and the live loop
  catches up an exit it never sent: if the dashboard was asleep or stopped on the exit bar,
  the simulated position is flat by the next bar and no exit signal comes again. It closes a
  live position only when its own entry signal (strategy, market, side, bar) matches exactly
  one simulated trade that filled on the next candle and ended by an exit signal on a later
  bar, and the strategy is not on that same side again now (then its next exit closes it, and
  closing early would only pay the costs twice). The close goes through the normal path
  (retried if refused), one at a time per position, journalled as `exit_caught_up`. Not
  caught up: a simulated stop, stop gap, target or trailing stop (the venue runs the real
  stop and target, and `manage_exits` moves the trailing stop at the venue again at the next
  bar), and a time limit (`manage_exits` already counts bars from the live position's own
  open, also after a sleep). New positions record their timeframe; one whose timeframe no
  longer matches the strategy is left alone.
- macOS: an exchange key is no longer put on a command line, where other programs could read it
  while it was saved, and never shows in an error. A failed Keychain write put the whole key in
  the message the page shows. The key now goes to `security` on stdin, a failed write gives a
  fixed message, and key values are hidden in an exchange's error text when connecting or
  testing.
- The daily loss limit (`limits.max_daily_loss_usd`) counts open trades, fees and funding, not
  only trades closed today. Per connection it uses the worse of today's closed trades and how
  far the account has moved since 00:00 UTC (`day_equity.json`). When the account cannot be
  read, closed trades count as before. `trading` shows the number under `today`.
- The loss floor (`limits.max_total_loss_usd`) now does what the dashboard says: once a
  connection is down that much, your agent closes every position it opened there (never one
  opened by hand) and places nothing new until you raise the floor or press Re-measure on the
  connection. Before, only new entries were refused. It needs two separate account reads in a
  row at or past the floor, at least 15 s apart, the second one uncached, with a finite
  baseline and a finite equity above zero; an unreadable balance never closes anything. The
  latch survives a restart (`floor_latch.json`) and no CLI command clears it. A refused close
  is retried as any other. New: `floor_reached` / `floor_released` journal events, the notice
  and Re-measure button on the connection (`/api/connections/rebaseline`), and
  `floor_latched` in `trading`. While a floor is set but the account's loss cannot be measured
  (no starting balance above zero, as for an account connected while it was empty and funded
  later, or the balance read fails), new entries are refused with that reason
  instead of the check being skipped. CCXT connections can now be measured at all:
  `balance("")` raised there, so the floor was never checked. It reads only the currency
  the baseline was measured in (`baseline_currency`, recorded at connect and at Re-measure),
  so money moved between USDT and USDC can neither hide a loss nor invent one; a missing or
  zero total there is unreadable, and a connection saved before this has to be re-measured
  before it trades (its row says so and offers Re-measure). CCXT's total may leave out open positions' unrealised P&L on some
  exchanges. An adapter's missing equity field is an error, not 0, the starting capital or
  a narrower figure such as the wallet balance (Bullet, Pacifica, Hyperliquid, Imperial,
  Jupiter Perps, Fortell). On a phone, a connected account's tag and
  buttons wrap under its name instead of running off the screen.
  **Two things to know.** A withdrawal reads as a loss, so a large enough one closes positions:
  press Re-measure right after you move money. And CCXT connections that exist already refuse
  new entries after this upgrade, until you press Re-measure once on each (Connections page).
- The redesigned dashboard's Activity shows every warning the engine writes: a position kept
  open while the exchange does not list it, one booked closed after going missing, and a missed
  exit being caught up. An event the page does not know is shown with its message. A failed
  close reads `close failed`, not `order refused`. Actions from the command line and from any
  agent are listed, under `Agent`. A loss floor keeps its cents (`$94.50`, not `$95`).
- An entry whose outcome is unknown is never sent again, and is tracked. Several adapters
  turned "the account does not show the position yet" (or a lost reply) into `NoFillError`,
  which the engine retries with a new order: a slow account view could open the position
  twice. Now only the venue saying plainly that nothing filled is a `NoFillError`; an order the
  venue took with no position showing yet, a reply lost to a timeout, a 5xx or an unreadable
  body, or a position read that fails after the order raises the existing
  `UnknownOrderError` (now with the order's ID). The engine records it as a provisional
  position (signal, stop, target, the size asked for): it counts against the position, risk
  and orders-per-hour limits, exits and the kill switch cover it, and reconcile settles it,
  filling in the real entry and size when the venue shows it (`open_confirmed`) or dropping it
  with no P&L after two reads in a row do not (`open_not_filled`). Before, an
  `UnknownOrderError` was journalled as failed and the position, if it existed, was not
  tracked at all. Covered: Fortell, Bullet, Pacifica, Phoenix (landed but not shown),
  Jupiter Perps (request landed, no keeper fill yet), Imperial (order taken, no position)
  and CCXT (no final order record and no position). A failed stop read-back after a real
  fill no longer loses the fill.

### Added
- An optional news check, off unless a strategy asks for it with `news_check: true`. The strategy
  is held between backtest and paper, and between paper and live, until the news was looked at.
  Your agent reads the news with its own tools and records it with `opentradingagents news-check`:
  nothing in the core uses a news feed or a key. Nothing found opens the step. Something found is
  weighed against the backtest: the agent picks go, wait or reject, or you do with `decide: user`.
  Before live it is always you, in the dashboard, and an agent cannot undo your answer.
  `news-checks --held-back` shows what a held strategy would have done on paper since.
- Pooled backtests: `backtest <name> --symbols A,B,C`, `--universe <list>` or `--all-markets`
  on a single-market strategy runs the same rule on every market with equal capital
  (`dashboard/pooled.py`). Curves are summed on a union calendar (daily bars bucketed to the
  UTC date, so session-open and midnight stamps line up; a market is held as cash before its
  first bar and after its last), trades are pooled, and the verdict, one common out-of-sample
  split, walk-forward and deflated Sharpe read the pooled result. The report adds
  `per_symbol`, `breadth`, `concentration`, `concurrency`, `n_eff` and an equal-weight
  buy-and-hold. One run is recorded per list, and each further list tried for a strategy
  adds a trial. `--holdout` and `--random-entry` are refused for pooled runs for now.
- Named lists of markets in `dashboard/universes/` (`us-sector-etfs`, `us-asset-class-etfs`,
  `commodities`, `crypto-majors`), overridable in `~/.opentradingagents/universes/`, and
  `list --universes`. Each notes that it is today's members, so backtests carry survivorship
  bias.
- `data.load_many` fetches a list of markets one at a time, skipping and listing a market
  that fails or is too short and stopping at once on a rate limit. `csv:<path>` accepts a
  `{symbol}` placeholder. The Yahoo provider and Binance klines are paced by token buckets.
- `opentradingagents review`: an honest review of your own trading journal over a window
  (default last 7 days; `--days N`, `--since YYYY-MM-DD`, `--connection`, `--strategy`). It
  reads only the desk's own recorded files and never calls a venue, fetches a price, or
  touches any order, mode, limit or connection. It reports totals (wins, losses, net P&L,
  fees, biggest win and loss); breakdowns by strategy, symbol, side, hour-of-day (UTC),
  weekday, holding time and close reason; stop overshoot (realised loss vs the risk planned at
  entry); refused entries grouped by reason, with a hypothetical outcome only where recorded
  signal prices can tell it; manual actions; and same-side concentration. Every slice carries
  its sample size, using the uncertainty helpers in `dashboard/stats.py`. A slice is only
  raised as a finding when it has at least 10 trades and its win-rate range, widened with a
  Bonferroni correction for the number of slices compared, still excludes the overall rate;
  everything thinner is listed as "too few trades to tell". Findings are phrased as
  observations to check, never as advice and never as a reason to raise risk or loosen a
  limit. JSON by default with a plain-English `says` list first; `--text` for a readable
  report. Ids, keys and signatures are redacted. (`dashboard/review.py`)
- A configurable schedule runs the review automatically. `review --schedule daily --at 18:00`,
  `--schedule weekly --weekday 6 --at 18:00`, `--schedule days --interval-days N --at 00:00
  --timezone Asia/Kolkata`, or `--schedule off`; `review --schedule` alone shows it. The time
  of day takes minutes and an IANA timezone (default UTC, read with the standard-library
  `zoneinfo`); an unknown zone is refused with a clear error. The every-N-days cadence is
  anchored to the last completed run so it does not drift, and a missed run (dashboard off)
  runs once at next start, not once per missed slot. The running dashboard writes each due
  report to `reviews/YYYY-MM-DD.json` (plus `.txt`), keeps the last N, records a
  `review_ready` journal event and raises a dashboard notification. `review --latest` prints
  the latest stored report. New config block `review` in `state.DEFAULT_CONFIG`. Changing the
  schedule is read-only, so it is allowed from the CLI.

### Fixed
- The review schedule reads an unquoted `every: off` as off. PyYAML reads that word as
  false, which the schedule refused, and a config written without PyYAML had it unquoted.
  The built-in parser now reads and writes `on` and `off` the way PyYAML does.

### Changed
- The Sharpe of a market that closes is no longer too high. It was annualised with 365 days of
  bars on every market, so daily US stocks, which print about 252 bars a year, read about 20%
  high and a true 0.84 passed the 1.0 rule as 1.01. The rate now comes from the data's own bar
  times (`backtest.bars_per_year`), holidays included, for single-market, holdout, universe and
  pooled runs, and is kept with each result. **Sharpe figures on stocks, ETFs and other markets
  with closing hours will read lower;** markets open every day are unchanged. Saved results are
  not rewritten, and the deflated Sharpe reads each one back at the rate it was made with.
- `backtest --symbols` on a single-market strategy used to be ignored silently; it now runs
  a pooled test. Strategies that rank markets against each other keep their `--symbols`.
- The first-run screen no longer covers the stop button. "Stop all trading" shows on it
  whenever an exchange is connected, its confirm dialog and any failed-close message appear
  above it, and it does not open by itself for someone who already has a connection or an
  open position.
- Paper, live and `signal` refuse a strategy that ranks markets against each other with a
  plain sentence, instead of failing with a confusing error.
- Paper is never "Ready for real money" on results that miss part of its run. When a track
  has run longer than the prices on hand, its figures cover only the latest part, while its
  day count ran from the start, so one that lost money earlier could read as ready. It now
  says how much of the run the prices still cover.
- `opentradingagents limits --set` can now only hold a hard limit the same or make it
  stricter: a smaller money or count cap, a shorter allow-list of symbols, or a lower
  total-loss floor. A change that loosens a limit, or that sets the floor for the first
  time, is refused whole (nothing is written) and points your agent to the dashboard
  (Connections, Limits), where you decide. Each limit's safe direction lives in one table
  in the code, so a new limit has to declare its own. The dashboard endpoint is unchanged
  and can still loosen. This is a guard rail on the supported agent path, not a sandbox: an
  agent with shell access could still edit the config file by hand.
### Fixed
- Yahoo candles: a stock split no longer reads as a crash. Yahoo re-adjusts its whole
  history after a split, and the cache joined the new prices onto the old ones. When a day
  held by both has a close more than 0.5% apart, the cache is dropped and fetched again.

### Added
- `backtest --funding-bps PER_8H`: perpetual funding as a backtest cost, charged on position notional and pro-rated by bar duration (positive means longs pay shorts). Off by default. Reported in `costs`, per trade and as `funding_usd`, with a line in `says` when it moves the return by more than a tenth.
### Fixed
- Library pictures are fetched only over https and only from the hosts the library uses. A
  card's `imageUrl` was opened as it stood, so a `file://` address read a local file and an
  `http://` one could reach the local network. A redirect to any other host is refused.

### Added
- Deflated Sharpe Ratio on every backtest (`dashboard/deflated.py`, pure standard library):
  `deflated_sharpe` (0 to 1) and `trials` report the chance the edge is real once the number
  of ideas tried is accounted for, following Bailey and Lopez de Prado (2014). It is computed
  on the same per-bar returns as the Sharpe. Report only by default; an opt-in rule
  `deflated_sharpe_min` lets a user make it gate the verdict.
- `opentradingagents backtest --trials N` sets how many ideas were tried (default: the
  distinct strategies with a recorded backtest). The across-trials Sharpe variance is read
  from the recorded runs when available, else a documented fallback.
- `opentradingagents backtest --holdout PCT` carves the last PCT of bars off first as an
  untouched final slice, reported separately under `holdout`; the usual in/out-of-sample
  split runs on the rest. Default off, so existing results are unchanged.
### Fixed
- `init --force` keeps the paper gate (`promotion`), the pass rules (`rules`) and the
  execution guards (`execution`), as it already kept the hard limits. It used to reset them
  to the shipped values without saying so, which could loosen a gate the user had set.

### Added
- Floor-hit odds: how likely an account is to reach its loss floor, from the room left and
  how the deployed strategies actually trade. A fixed-seed Monte Carlo over the next N trades,
  in R multiples read from live trades, then paper, then backtests (labelled which). Shown as
  `opentradingagents risk` and as a compact line with a structured hover on each connection in
  the dashboard, computed in the background and cached so it never blocks the page. Report
  only: it changes no limit and names no single number as the answer.
### Fixed
- `indicators.structure` reports a broken swing once. The same break used to come back on
  every bar that closed beyond the level. `order_blocks` lists a candle once, even when two
  breaks start from it.
- An order whose reply is lost (a timeout or a dropped connection) is no longer taken as "not
  placed". CCXT exchanges and Hyperliquid send a client order ID made before sending and look it
  up; Imperial checks the position and Jupiter Perps the transaction signature. Found: the stop
  goes on as usual. Not found: the error stands. Cannot tell: a new `UnknownOrderError`, never
  retried.
- Plain error messages: an expired API key is no longer shown as an expired signal, a venue
  that has paused new trades is no longer called a server fault that will be retried, and an
  amount such as $49.80 keeps its cents.
### Added
- Two optional hard limits on what is open as a whole: `max_open_risk_usd` (the most lost if
  every open stop hits, the new entry included) and `max_same_side_positions` (the most
  positions long, or short, at once). Both are off until the user sets them; exits are never
  blocked.
- An always-on check of the room left before a floor, with no setting needed: an entry is
  refused when the stops already open on its connection plus its own could lose more than the
  room left before the nearer floor (your `max_total_loss_usd` minus what is lost so far, or
  what the exchange still allows). Stops fill past their price in fast moves, so every stop,
  open or new, counts `stop_overshoot_pct` worse (default 20; 0 switches the allowance off).
  An open position with no stop to measure refuses new entries. Exits are never blocked.
- `opentradingagents trading` shows, per connection under `floors`, the open risk to the
  stops, the room to your floor and to the exchange's, and the most one more entry may risk
  (`new_risk_allowed_usd`).
- `limits --set` keeps to the tighten-only rule for these too: it may switch
  `max_open_risk_usd` or `max_same_side_positions` on or lower them, and may raise
  `stop_overshoot_pct`. Switching a cap off, raising it, or lowering the allowance is done in
  the dashboard. A limit with no declared direction is now refused by the CLI, not accepted.
- A per-strategy switch-off rule the user decides in advance: max live drawdown, max losing
  streak, or minimum win rate after N trades. When crossed, that live strategy is switched to
  off (no new entries; held positions still exit), journalled and notified. No default
  numbers. `opentradingagents switch-off`, `limits --set switch_off_...`, and
  `promote --switch-off`. The defaults under `limits` keep to the tighten-only rule of
  `limits --set`: the CLI may set one or make it stricter (a smaller drawdown, streak or
  trade count, a higher win rate); clearing or loosening one is done in the dashboard. The
  same holds for one strategy's own rule (`switch-off`, `promote --switch-off`): the CLI may
  set it or make it stricter, never clear, remove a threshold or loosen it. It cannot switch
  back on a strategy its rule switched off, go live with it on another connection or account
  while it is off, or delete a live entry a rule covers (`trade --remove`, `discard`). A stricter change keeps the losses
  already counted; only a change the user makes starts the count again.

### Added
- `opentradingagents agent` saves the name the desk credits your actions to, so a name survives
  a fresh shell where an exported `OPENTRADINGAGENTS_AGENT` would be lost: `agent --set <name>`
  saves it, `agent` shows the name in force and where it comes from, `agent --clear` removes it.
  Order of precedence: `OPENTRADINGAGENTS_AGENT`, then a confirmed host marker (`CLAUDECODE=1`),
  then the saved name, then `cli`. The name is only a label and grants no right; reserved words
  such as `dashboard` are refused. GrokBot is now a supported agent in the dashboard's Agents page.
- The Actions list shows each agent's own mark in a clearer badge, and a question mark when no
  agent was recorded. A stopped deployment reads "Stopped" and a discarded one "Removed", where
  they read "Live" and "Paper" before.
- The Agents page's "Connect an agent" window now lets you pick your agent at the top (Claude
  Code, Codex, Cursor, Gemini CLI, GitHub Copilot, Windsurf, GrokBot, or any other) and shows
  that agent's own true steps in place, matching `INSTALL.md`: clone and open it (or, for Claude
  Code, add and install the plugin), name it with `agent --set`, and ask "what can
  opentradingagents do?" to confirm. No step tells you to copy skills into a vague folder. Cursor,
  GitHub Copilot and Windsurf are supported agents too, each with its own card and mark.

### Fixed
- Every journalled action now records who did it, so the Agents page stops crediting actions to
  Claude that Claude never took. Starting, going live, stopping, discarding or removing a
  deployment, from the command line, stamps the acting agent (or `cli`); the same change made in
  the dashboard is stamped `dashboard` and is not listed as an agent action. An entry with no
  recorded source reads as unknown ("Not recorded"), never as Claude, and is credited to no one.

## [0.2.0] - 2026-12-16

### Added
- Phoenix, Hyperliquid and trade.xyz as candle sources (#11).
- Trade your own account on Hyperliquid and trade.xyz (#12) and on Phoenix (#13).
- Experimental venues: Pacifica (#33), Imperial (#34), Bullet (#35) and Jupiter Perps (#36).
- Run one strategy on several exchanges, each priced on its own venue (#37).
- Dashboard redesign: new visual language, Library detail pages, a Connections tree, a
  multi-exchange step 4 and per-strategy pages (#40).
- Library detail API: an item's relationships, concept cluster and tier, and what implements
  it (#39).
- Finish setup after connecting: account-aware limits, what to trade, and ask-or-auto (#15).
- Journal records who changed the kill switch and the risk limits (#38).
- `opentradingagents --version` prints the version.

### Changed
- Paper tracks charge realistic fees and slippage by default, and read the prices of the
  venue the strategy trades on (#31, #25).
- Paper warms up on history, like the live signal does (#9).
- A paper track must be profitable after costs before it can go to real money (#29).
- Position size follows the venue's own free-margin rule rather than a fixed reserve
  (#14, #24).
- Reconcile at the venue's pace: Fortell positions are checked every 60 s (#28).
- An approved entry re-prices at the current price instead of being dropped as stale, and a
  missed fill is retried (#21).
- The live toggle asks "trade it anyway?" instead of dead-ending on a CLI flag (#17).
- Limits set while the dashboard runs are enforced on the next order (#18).
- Fortell orders name their ledger, and a stop or target close records Fortell's own net
  result (#22, #23).
- "Open <strategy>" lands on its row on the Desk (#8); a backtest row says what it was
  tested on (#3); choosing the shipped rules is still a choice (#5).

### Fixed
- Fortell and Phoenix respect rate limits so the dashboard cannot exhaust an API key or the
  public API (#26, #32).
- Fortell free margin is read as the cash, not the evaluation's margin limit (#24).
- Fortell candles: a short page no longer ends the history silently (#16).
- Fortell never asks for more than 300 bps slippage, so a close is no longer refused and
  left open (#46).
- Connections: a connected venue fills its own catalogue row (#30).
- Library: broken S3 images, with image keys URL-encoded and the cache written atomically
  (#39).
- The zero-dependency YAML reader reads `{}` and `[]` (#7).

### Security
- Phoenix: every instruction's accounts and arguments are checked before signing (#19).
- Jupiter Perps: the read-only account check also refuses a writable account (#45).

[Unreleased]: https://github.com/FortellFi/opentradingagents/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/FortellFi/opentradingagents/releases/tag/v0.2.0
