---
tags: [trap]
---

# A comma is not always a decimal point

The settings layer normalised "1,5" into "1.5" so a decimal could be typed
either way. Applied to every field, it turned the chain list

    robinhood,solana,bnb,base   ->   robinhood.solana.bnb.base

**What broke:** the save reported success. The stored value looked plausible.
The dashboard displayed it back without complaint. And the hunt quietly stopped
discovering anything at all - one cycle reported  with no error
anywhere, because it was looking for a chain named
"robinhood.solana.bnb.base", which does not exist.

Caught only because a cycle with zero discoveries stood out as implausible.

**The fix, already in the code:** the swap applies only to numeric kinds. Text
keeps its commas. Pinned by .

**Why it belongs here rather than in a changelog:** it is the same failure this
whole project is built against - a plausible value instead of an error - and I
wrote it into the settings layer myself, on the same day I wrote four notes
warning about it.
