---
tags: [decision]
---

# ADR 002 - Five sources, in a deliberate order

**Decision:** Codex, Mobula, Birdeye, GeckoTerminal and DexScreener, asked in
that order, behind one interface.

**Why the order:**

1. **Codex first** - the only one that filters by 5-minute volume server-side,
   which replaces dozens of measurement calls with one request.
2. **Mobula second** - the only behavioural snapshot (bundlers, insiders, dev).
3. **Birdeye third** - covers Robinhood Chain, volume already in USD.
4. **GeckoTerminal and DexScreener last, always** - they need no key, so they
   are what still answers when every paid quota is gone.

**The alternative refused:** one provider, chosen as the best. Refused because
this project already lived through a single-source outage: when the Mobula quota
ran out, collection stopped and two studies died mid-sample. Redundancy here is
not elegance, it is uptime.

**Consequence accepted:** five schemas to maintain, five sets of quirks. The
`Source` base class keeps the quirks in one file each, and a provider that
cannot answer raises `NotSupported` rather than returning something empty.

**Agreement is data.** When several sources report the same token seconds after
birth, that is recorded in `seen_by` - it may turn out to be a signal in itself.
