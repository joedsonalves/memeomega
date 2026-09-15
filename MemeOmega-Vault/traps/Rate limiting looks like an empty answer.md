---
tags: [trap]
---

# Rate limiting looks like an empty answer

Free tiers are small and every source refuses differently: Mobula allows 1
request per second, GeckoTerminal about 30 per minute, Birdeye 60 per minute
shared across every key on the account, Codex 10,000 requests per month.

**What breaks:** an HTTP 429 handled as "no data" turns a quota problem into a
false measurement, and the study that follows is confidently wrong.

**The fix, already in the code:** `omega/budget.py` charges before calling and
refuses locally when the monthly allowance is gone, so the program stops instead
of being throttled into noise; sources raise `RateLimited`; and the runner
spends what is left on the perishable half of the work - the first-minutes
portrait of a token born four minutes ago cannot be taken later, while
discovering one more launch always can.
