---
tags: [decision]
---

# ADR 007 - A metered source is a precision instrument, not the workhorse

**Decision:** Codex and Mobula are paced by their monthly allowance - one call
every 4.3 minutes each - and everything else is carried by the keyless sources.

**Why:** 10,000 requests a month is a RATE. The cycle as originally written
would have spent 11,520 a day, thirty-five times what the month allows. See
[[../traps/A monthly allowance is a rate]].

**How the refusal works, and why it matters:** a call that would run ahead of
the month raises `Paced` **immediately, without sleeping**. Blocking for four
minutes would have made the pacing correct and the hunt useless. Refusing
instantly lets the cycle continue on a free source - which is what five sources
were for.

**Consequence:** Codex is spent only where nothing else can help, which is its
server-side volume filter - one request returning the launches that already show
signs of life, instead of fifty that must each be measured. Birdeye,
GeckoTerminal and DexScreener do the bulk.

**What this predicts:** if a future change makes the hunt depend on a metered
source for routine work, the quota dies again. The test is simple - if it is
called every cycle, it is the wrong source for that job.
