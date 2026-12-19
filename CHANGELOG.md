# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The version in `.claude-plugin/plugin.json` must be bumped for an update to reach users who
installed the plugin, so every release bumps it together with `dashboard/__init__.py`.

## [Unreleased]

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
