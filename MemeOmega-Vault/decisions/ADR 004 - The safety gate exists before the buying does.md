---
tags: [decision]
---

# ADR 004 - The safety gate exists before the buying does

**Decision:** `omega/safety.py` was written before any purchase code exists, and
runs on every launch that gets measured.

**Why:** a system that ranks launches by how loud their first minute was is a
system that finds new, thin, suddenly-busy tokens. That is the target profile
this project wants. It is also the exact profile a honeypot author builds.
Writing the gate afterwards means writing it while looking at a candidate one
wants to approve.

**What it checks, cheapest first:**

| check | cost | what it catches |
|---|---|---|
| liquidity floor | free, local | a pool too thin to exit |
| **buys with no sells** | free | the honeypot shape where no simulator exists |
| concentration | free, needs snapshot | deployer holding the supply |
| honeypot.is simulation | free, network | a contract that refuses to sell, and sell tax |

**The decision that matters most:** `UNKNOWN` is not a pass. The verdict is the
worst check, silence ranks worse than clean, and only `CLEAN` sets `tradeable`.

**Known consequence:** on Robinhood Chain, honeypot.is does not answer, so
nothing there can currently reach `CLEAN` on the network check alone. That is
recorded rather than worked around - and it is why the free buys-versus-sells
check was built: it is the only sell-side evidence available on that chain.

**Bundling is weighed, not blocked.** Measured median of 39% of supply in
bundlers on these launchpads: a rule that blocks on that blocks the venue.
