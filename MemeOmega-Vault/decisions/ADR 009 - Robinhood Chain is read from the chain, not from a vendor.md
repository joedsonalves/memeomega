---
tags: [decision]
---

# ADR 009 - Robinhood Chain is read from the chain, not from a vendor

**Decision (2026-09-16):** the first-minutes portrait on Robinhood Chain is
built from swap logs pulled off the chain's own public RPC endpoints
(`omega/sources/robinhood_rpc.py`). No key, no month, no compute units.

## The problem it answers

Every provider that serves 1-minute candles here is rationed:

| source | on Robinhood Chain |
|---|---|
| Codex | paced at one call every 4.3 minutes = **14 portraits an hour** |
| Birdeye | free plan is 30,000 CU/month, **spent in a day** |
| GeckoTerminal | does not reach the chain |
| DexScreener | no candles, at all |

Measured: in one hour, **nothing at all was measured on Robinhood Chain** - the
venue this project was built around, and the one where the launches whales
actually bought were born. No amount of queue ordering or backing off fixes a
quota. See [[../measurements/Which source can answer what]].

## What made it possible, and what nearly hid it

Robinhood Chain is an Arbitrum Orbit chain with **five published public RPC
endpoints** and 0.101s blocks. The swaps are in the logs.

The one fact that decides the whole implementation: the DEX is **Uniswap V4**,
which has no pair contracts. Every pool lives in a single `PoolManager`, so what
DexScreener reports as a "pair address" is a 64-hex **poolId**, not an address.
Filtering logs by `address` finds nothing at all - and "nothing at all" is
indistinguishable from a launch that never traded, which is the failure this
project exists to refuse. Filtering by `topics[1] = poolId` finds everything.

Found because a 64-character "address" looked wrong in a debug line.

## What it gives that no vendor does

Minute buckets **anchored on the contract's own birth** instead of a rolling
window that happens to be five minutes wide when it is asked. A query per minute
means a query IS a bucket, decided by the chain's timestamps, with no
interpolation - which is what [[../traps/A minute bar is a bucket]] demands.

Measured on a live launch, 16 minutes old: 11 one-minute bars in 7.5 seconds
across 30 RPC calls.

    05:10  $7,335    05:14  $8,562    05:18  $48,591
    05:11  $17,640   05:15  $10,220   05:19  $88,253
    05:12  $25,434   05:16  $33,710   05:20  $104,362
    05:13  $6,425    05:17  $30,952

    first five minutes: $65,396 traded, 5/5 minutes, 0 silent, peak 2.24x

**The check that matters:** the last bar closes at $5.1497e-06 and DexScreener
independently reports $5.171e-06 for the same token - 0.4% apart, with the
decode, the decimals and the quote conversion all arrived at separately. A unit
error anywhere in that chain would not land within half a percent.

## What it borrows, stated plainly

Amounts, prices and timing come from the chain. **The dollar does not.** The
quote token's USD price comes from DexScreener's view of the same pool, because
a chain cannot say what a dollar is - one free call per portrait. If that price
is wrong the volume is wrong by the same factor, while the shape of the portrait
(which minutes traded, which were silent, how far the price moved) is untouched.

## The cost accepted

Thirty RPC calls and about seven seconds per portrait, against one call to a
vendor. That is the trade: a slow measurement that always works, instead of a
fast one rationed to fourteen an hour. Public endpoints disagree about what they
will serve - one answers `eth_blockNumber` and refuses `eth_getLogs`, another
caps how many logs one query may match - so the source tries each endpoint in
turn and halves a block range that is refused rather than giving up on it.

**What this opens, and is not built yet:** the same technique works on every EVM
chain here (BNB, Base) and would end the dependence on metered candles
altogether. It was not done for those because they are already covered - and
because a source per chain is a cost to justify, not a pattern to spread.
