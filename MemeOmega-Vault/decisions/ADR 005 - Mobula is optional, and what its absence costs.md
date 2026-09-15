---
tags: [decision]
---

# ADR 005 - Mobula is optional, and what its absence costs

**Decision (2026-09-15):** the Mobula key was commented out of `.env`, and the
project keeps working. It is not a required source.

## Measured, with it off

| capability | who covers it without Mobula |
|---|---|
| discovery | codex, birdeye, geckoterminal |
| 1-minute candles | codex, birdeye, geckoterminal |
| snapshot (price, liquidity) | codex, birdeye, dexscreener |
| Robinhood Chain | codex, birdeye, dexscreener |
| **behavioural snapshot** (bundlers, insiders, deployer, top 10) | **nobody** |

Losing the last row has one concrete effect: the `concentration` check in the
safety gate returns `UNKNOWN` permanently.

## Why that is acceptable now and not later

To **find** a FLYBRAIN it changes nothing - it is already measured that
behavioural metrics do not separate the winners from the graveyard. Bundlers
held 39% of FLYBRAIN's supply, which is simply the norm on that launchpad, and
liquidity was $4,298 for winners against $4,256 for the rest. What separates
them is people trading, and that comes from candles.

To **avoid buying a trap with real money**, it matters a great deal: "the
deployer holds 55% of the supply" is precisely the sentence that is missing, and
no other source says it.

**So:** leave it off while the money is fictitious. Turn it back on before real
money - see [[../rules/The line that changes when the money is real]]. If it
stays off, the alternative is to pull holders and top-10 from Codex and Birdeye,
which carry part of it.

**Design consequence worth keeping:** because every source declares what it can
do and raises `NotSupported` for the rest, removing one was a one-line change in
`.env` and nothing else. That is the whole argument for ADR 002.
