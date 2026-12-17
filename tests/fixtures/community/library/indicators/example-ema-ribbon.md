---
name: EMA Ribbon
author: example
family: trend
description: A stack of several EMAs of increasing length; their spread and order read trend direction and strength at a glance.
licence: CC-BY-4.0
verified: false
---

# EMA Ribbon

> **Example community indicator** (`author: example`). It shows the frontmatter a community
> library entry needs: `name`, `author` (GitHub handle), `family`, `description`, `licence`.
> `verified:` is optional and defaults to false — a maintainer sets it true after review.

An EMA ribbon plots several exponential moving averages of increasing length together. When
the shorter EMAs sit above the longer ones and the band fans out, the trend is up and
strengthening; when they compress and cross, momentum is stalling or turning.

It is a visual aid, not a signal on its own. A strategy built on it still needs explicit
entry, exit and risk rules — the ribbon only describes the backdrop.

**Family:** trend. **Licence:** CC-BY-4.0 (example value).
