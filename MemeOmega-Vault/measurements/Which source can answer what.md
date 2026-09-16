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
| **the chain itself** | **no** | **only** | no | **yes, from swap logs** | no | public RPC, no month |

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

## Birdeye is metered, and the table above never said so (2026-09-16)

The row reads "60 rpm, account-wide", which is the rate limit and is true. It is
not the constraint. **Birdeye bills in compute units: 30,000 a month on the free
plan**, and OHLCV is one of the expensive calls. Modelled as "a rate limit and
no month", it was allowed to spend the allowance as fast as the loop could ask -
and it did, in about a day.

The arithmetic matches the failure exactly: **997 recorded calls x ~30 CU =
29,910**, and Birdeye began answering `Compute units usage limit exceeded` to
everything right about there.

**The fix:** the allowance is turned into a monthly call budget
(`BIRDEYE_MONTHLY_CU / BIRDEYE_CU_PER_CALL`) and paced by the same machinery
that protects Codex. On the free plan that is roughly **a thousand calls a
month - one every 43 minutes**, which settles what Birdeye is: a precision
instrument, not a workhorse, exactly as [[../decisions/ADR 007 - A metered source is a precision instrument]]
says of the others.

**Consequence to face rather than work around:** with Birdeye paced to 33 calls
a day, candle coverage of Robinhood Chain is Codex at 14 portraits an hour plus
Birdeye at one an hour. Either a paid plan (Lite is $39/month for 2.5M CU, which
is ~83,000 calls) or the portrait on Robinhood is a rationed thing that has to
be aimed at the launches already showing signs of life.

## What the meme-coin API threads are actually worth (2026-09-16)

Read through a Solana monitoring thread and three vendor comparisons, looking
for something that fills the candle gap. What survived:

* **Jupiter price API** - keyless, 100 tokens per call, and the shape of the
  answer is good. It did not price a single one of 60 newborn pump.fun tokens,
  which is the only population this project cares about. It also returns
  `launchpad` and `createdAt`, which are worth having for free.
* **Build the candles instead of asking for them.** Someone in that thread polls
  a batch price endpoint every second and assembles their own one-minute OHLC.
  For this project it is the only path to a portrait on chains where nobody
  serves OHLCV free - and it is a real change: volume per minute cannot be
  derived from a price, so the portrait would have to be re-defined around what
  a snapshot does carry (rolling 5-minute volume, buys, sells).
* Everything else was Solana-only streaming behind a paid tier, or swap
  execution, which this project does not do.

**The uncomfortable part:** every one of those services is Solana-only, and
Solana is the chain that already works. The hole is Robinhood Chain, and none of
them reach it.

## The sixth source, which is not a vendor (2026-09-16)

Robinhood Chain has five public RPC endpoints and 0.101s blocks, and the swaps
are in the logs. Reading them directly ended the coverage hole that no ordering
could fix - see
[[../decisions/ADR 009 - Robinhood Chain is read from the chain, not from a vendor]].

It answers the one question none of the five could: **the first minutes of a
launch on the chain this project cares about most**, anchored on the contract's
birth rather than on a rolling window. It costs ~30 RPC calls and ~7 seconds per
portrait, and it has no month to run out of.

What it still cannot do: discovery (a new pool has to be noticed by somebody
first), snapshots, or anything outside Robinhood Chain until the same treatment
is given to BNB and Base - which are covered today and do not need it yet.
