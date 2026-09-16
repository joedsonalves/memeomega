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

## And the refusal does not always wear its own name (2026-09-16)

Birdeye answers an exhausted allowance with **HTTP 400** and the body
`{"success":false,"message":"Compute units usage limit exceeded"}`. Four hundred
means "your request was malformed" - so the code, which classified refusals by
status code alone, raised a bare `HTTPError`. The log said `HTTPError`, the
measurements said `no_data`, and **86 of 105 portraits in half an hour came back
empty** with nothing naming the cause. Solana still answered, so the source
looked alive.

**The fix:** `sources/base._refusal` reads the body and classifies by what the
provider SAID - quota words become `OutOfQuota`, rate words and 429/503 become
`RateLimited`, and a genuine bad request stays an `HTTPError`, because that one
is a bug and not a budget. The provider's own sentence is carried into the
message instead of being replaced by ours.

**The general form:** a status code is the provider's opinion about the shape of
the request. The body is the provider's statement about what happened. When they
disagree, the body is the one that knows.

## Asking again is not free (2026-09-16)

Naming the refusal was half of it. The other half: the loop asked the exhausted
source again for **every single launch** - 183 times in an hour, each one a
network round trip plus the two-second pacing wait, to be told the same thing.
Those two seconds were taken from the only source that was still answering.

**The fix:** `Budget.stand_down(seconds, why)`. A quota refusal parks the source
for thirty minutes, a rate limit for one, and during that window `spend()`
refuses locally with `Paced` - no call, no sleep, and the reason carried in the
message. The credit charged for the refused call is refunded, because nothing
was served.

Deliberately a pause and not a verdict: a quota window reopens and a rate limit
passes, so the source is asked again when it expires. A source written off
permanently is a source that never comes back, and there are five of them
precisely so that one refusing is survivable.
