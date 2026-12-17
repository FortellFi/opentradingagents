---
name: Venue request
about: Ask for support for an exchange, broker or prop-firm venue
title: "[venue] "
labels: [venue]
---

**Venue name**
The exchange, broker or prop firm.

**Type**
- [ ] Crypto exchange (spot / futures)
- [ ] Prop-firm evaluation
- [ ] Broker / other

**How it is accessed**
CCXT id, public API docs link, or a description of the API. Does it need an API key, and is
there a paper/testnet mode?

**Market data**
Where do candles come from (public endpoint, websocket, key-gated)? Timeframes and history
available?

**Note**
Venue adapters are generic; anything specific to *your* workflow on a venue (for example an
evaluation pipeline) is community content you author — see [`community/`](../../community).
Never include API keys in this issue.
