---
tags: [trap]
---

# A fair queue is not "the youngest first"

The dashboard showed Robinhood Chain and almost nothing else, and it read like a
coverage problem. Discovery was in fact seeing every chain - 2,169 Robinhood,
780 Solana, 526 BNB, 294 Base in one hour.

**What broke:** the measurement queue took the youngest launches *overall*.
Robinhood produces one every few seconds; Base produces one every few minutes.
"Youngest first" sounds neutral and is not - it hands every slot to the busiest
venue, permanently.

**The fix, already in the code:** the queue is filled per chain
(`store.pending_by_chain`). Within an hour the measurements went from
Robinhood-only to 98 Robinhood, 19 BNB, 18 Base.

## It happened again, on the other queue (2026-09-16)

The exit loop walked the open positions **newest first** and asked every free
source about each one. Birdeye and GeckoTerminal are paced at one call every two
seconds, so twenty-five positions took **about two minutes** - and the order
decided who waited. The rugged tokens were priced first and sold; the position
at +68% was reached ninety seconds later. The sell log read as if the bot were
choosing to dump the dead ones and sit on the winners.

"Newest first" sounds neutral, exactly like "youngest first" did.

**The fix:** two things, and the order is the smaller one.

* `paper.exit_queue` orders by the largest unrealised gain, on the last price
  that was believed. A position at -96% will still be at -96% at the end of the
  walk; a gain is the only thing in the list that evaporates while it waits.
* The walk itself was the real problem. DexScreener takes **thirty contracts in
  one request**, and reports everything an open position needs. One call per
  chain now prices the whole list in about a second, and the paced sources are
  asked only about the readings the batch cannot settle - which is precisely
  when a second opinion is worth two seconds.

Measured on the live database: twenty-five positions, **1.2 seconds** for the
whole exit cycle against roughly two minutes before.

**The general form, worth remembering:** any "top N" over a mixed population
quietly becomes "top N of whichever group is loudest". If the groups are meant
to be compared, the quota has to be per group.
