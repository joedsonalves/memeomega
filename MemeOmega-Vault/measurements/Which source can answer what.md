---
tags: [measurement]
---

# Which source can answer what (measured by asking, 2026-09-15)

No single provider covers the question. This table is why there are five.

| source | key | Robinhood Chain | discovery | 1-min candles | snapshot | limit |
|---|---|---|---|---|---|---|
| **Codex** | yes | **yes** | `filterTokens` | yes (live) | yes | 10,000/month |
| **Mobula** | yes | **yes** | Pulse | yes | yes, **behavioural** | 10,000/month, 1 req/s |
| **Birdeye** | yes | **yes** | `new_listing` | yes | yes | 60 rpm, account-wide |
| **GeckoTerminal** | **no** | no | `new_pools` | yes (per pool) | no | ~30 rpm |
| **DexScreener** | **no** | **yes** | no | no | yes, **buys vs sells** | generous |

## What each one is actually for

- **Codex leads discovery** because it is the only source that filters by
  5-minute volume SERVER-SIDE. One request returns the launches that already
  show signs of life, instead of fifty that have to be measured one by one. On a
  10,000-request budget that difference is the whole project.
- **Mobula is the only behavioural snapshot**: bundlers, insiders, deployer
  share, top 10, in one call. Measured caveat: its OHLCV ignores `from` unless
  `to` travels with it, and answers with the most recent candles instead.
- **Birdeye** reaches Robinhood Chain and reports volume already in USD.
- **DexScreener is the safety instrument.** It is the only source that reports
  buys AND sells in the last five minutes, it needs no key, and it covers the
  chain where honeypot.is does not work. See
  [[../rules/No purchase without the safety gate]].
- **GeckoTerminal is the last one standing** when every quota is gone. It asks
  for nothing and answers anyway.

## Known gaps

- honeypot.is does not cover Robinhood Chain (chainID 4663 answers "Invalid
  chain"), which is where most of the interesting launches are born.
- Codex has no deep history: bars for a token born five days ago came back
  empty, while a token born seconds ago answered fine. It is a live instrument,
  not an archive.
