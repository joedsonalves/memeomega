---
tags: [trap]
---

# A monthly allowance is a rate, not a finish line

Codex and Mobula give 10,000 requests a month. That is **one request every 4.3
minutes** - not ten thousand requests to be spent as fast as the loop can ask.

**What breaks:** a two-minute cycle asking four chains plus twelve measurements
spends 11,520 requests a day. That is **35x** what the month allows: the quota
is gone in under a day, and the remaining twenty-nine days measure nothing.
Worse, the first thing that happens after the quota runs out is HTTP 429, which
is the very answer this project must never read as "no data".

**The fix, already in the code:** `omega/budget.py` derives a pace from the
allowance and refuses a call that would run ahead of the month - immediately,
with `Paced`, **without sleeping**. The hunt does not stall; it simply uses a
keyless source for that cycle. Which is the whole reason there are five.

**Consequence worth stating:** the metered sources become precision
instruments, not the workhorse. Codex answers roughly once every four minutes
and is spent where only it can help - the server-side volume filter. Birdeye,
GeckoTerminal and DexScreener carry the volume of the work.

## The counter forgot the month at every restart (2026-09-16)

`Budget._spent` lived only in memory. A restart put the month back to zero, and
`store.save_usage` then **overwrote** the stored total with the smaller number -
so the recorded spend was not the month's, it was this process's. The cap that
this whole note is about could therefore never trip: ten thousand credits could
be spent several times over, one restart at a time, and the dashboard would
show two.

**The fix:** `build_sources(con)` preloads each budget from `api_usage` for the
current month, and the runner opens the database *before* building its sources.
The pace between calls stays per-process, which is right - that one is about
this loop, not about the month.

**Worth knowing when reading the numbers:** the stored totals from before this
fix are understated by every restart that happened. The counting is honest from
here, not backwards.
