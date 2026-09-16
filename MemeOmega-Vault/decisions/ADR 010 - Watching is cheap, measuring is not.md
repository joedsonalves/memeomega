---
tags: [decision]
---

# ADR 010 - Watching is cheap, measuring is not

**Decision (2026-09-16):** the loop does two different jobs at two different
speeds. The **cycle** discovers and measures, every `cycle_seconds`. The
**watch** re-prices the open positions and applies the exit rule, every
`watch_seconds` (10 by default), on keyless sources alone.

## Why they cannot share a speed

They are not the same kind of work.

| | measuring a launch | watching a position |
|---|---|---|
| what it needs | 1-minute candles from a source that serves them | one price |
| what it costs | ~30 RPC calls or a metered credit, seconds each | one keyless request **per chain** |
| measured | 7.5s for one Robinhood portrait | **0.44s for fourteen positions** |
| how often it is worth doing | once, when the launch is 6-20 minutes old | as often as affordable |

Tying the exit to the measurement cycle meant the exit ran every two minutes,
because that is what measuring costs. A stop-win checked every two minutes is a
stop-win measured in luck: the first three that fired were all set at +30% and
closed at **+68%, +54% and +38%**. That spread is the sampling interval, not the
rule - and it cuts the other way just as hard when the price is falling.

## What it deliberately does not do

**It does not make entries faster, and nothing can.** The entry rule needs five
minutes of a launch to have HAPPENED. Polling does not create minutes - see
[[../traps/A minute that has not happened yet]], which is the same mistake from
the other end. The only entry latency worth attacking is how long it takes to
*notice* a launch, and that is discovery, not pricing.

**It does not write a research row.** Twelve positions priced every five seconds
is two hundred thousand `snapshots` rows a day. The position carries the live
price - it is what the exit rule and the dashboard read - and `snapshots` keeps
its one row per cycle. A record of what was measured must not become a log of
how often it was polled.

**It does not escalate.** A reading the keyless batch cannot settle is worth a
second opinion from a paced source once a cycle, not every five seconds.

## The cost, stated

One request per chain that holds a position: at five seconds that is 36 requests
a minute, **12% of DexScreener's published limit**, with no key involved. The
budget that matters here is politeness, not quota.

## The honest limitation

The watch stops while a cycle runs - one loop, one connection, no threads - so
the worst gap between exit checks is the interval **plus** a cycle, not the
interval. Fixing that means running the two on separate threads and sharing a
sqlite connection between them, which is a real change and not yet worth it.

**What would go further on Robinhood Chain:** one `eth_getLogs` against the V4
PoolManager with no pool filter returns every swap on the whole chain in a
block range, so a single keyless request could price every Robinhood position at
once, straight from the chain, with no vendor lag at all - and the same call
would notice new pools. See
[[ADR 009 - Robinhood Chain is read from the chain, not from a vendor]].
