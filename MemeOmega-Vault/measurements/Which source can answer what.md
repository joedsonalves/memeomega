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

## What it looks like when a source runs out (2026-09-16)

The table above is what each source *can* do. This is what they were doing in
one measured hour, and the difference is the point:

| source | in that hour |
|---|---|
| **Codex** | 183 local refusals - paced to 1 call every 4.3 min, which is 14 an hour against ~360 attempts |
| **Birdeye** | 183 failures: **compute units spent**, answered with HTTP 400 on every call |
| **GeckoTerminal** | 126 without bars or rate-limited, **45 portraits that worked** |
| **DexScreener** | serves no candles, so it cannot take a portrait at all |

**45 of 228.** One keyless source was carrying the entire measurement, and
because it does not reach Robinhood Chain, **nothing at all was measured on
Robinhood or BNB for an hour** - on the venue this project was built around.

Two things follow, and only one of them is code.

* **Code:** a source that refuses is now left alone for a while
  (`Budget.stand_down`) instead of being asked again for every launch. Birdeye
  was costing a round trip plus two seconds of pacing, 183 times an hour, to say
  the same sentence - and those seconds came out of the only source still
  answering. See [[../traps/Rate limiting looks like an empty answer]].
* **Not code:** with Birdeye out of compute units, the candle coverage of
  Robinhood Chain is Codex alone, at fourteen portraits an hour. No amount of
  ordering fixes that. Either the Birdeye allowance comes back, or the first
  minutes on Robinhood are measured by Codex and nobody else - which means
  choosing which fourteen launches an hour matter, rather than measuring what
  the queue happens to reach.
