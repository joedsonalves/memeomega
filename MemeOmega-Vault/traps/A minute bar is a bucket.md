---
tags: [trap]
---

# A minute bar is a bucket, not an offset from birth

A token born at second 38 of a minute has the bar containing its own birth
starting 38 seconds BEFORE it.

**What breaks:** anchoring the windows on the exact birth instant pushes that
bar to index -1, and "minutes traded" comes out as **6 inside a 5-minute
window** - an impossible number that only shows up if somebody adds it up.

**The fix, already in the code:** minute zero is the bucket the contract was born
in (`vitals.bucket_of`), and only indices inside the window are counted. Verified
against Codex and Mobula, which both bucket the same way.
