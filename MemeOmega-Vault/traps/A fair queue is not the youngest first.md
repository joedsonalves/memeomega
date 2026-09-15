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

**The general form, worth remembering:** any "top N" over a mixed population
quietly becomes "top N of whichever group is loudest". If the groups are meant
to be compared, the quota has to be per group.
