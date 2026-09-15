---
tags: [rule]
---

# Unknown is never safe

"There is nothing there" and "I could not read it" are different answers, and no
part of this codebase is allowed to collapse them.

**Why:** it has already happened, twice, in the project this one descends from.
A rate-limited API returned nothing and a study concluded that 138 of 200
launches were dead. A sparse candle series was sliced by position and "silent
minutes" came out as zero for every token ever measured. Both times the number
looked fine. That is the whole danger: this failure mode does not raise an
exception, it produces a plausible result.

**How to apply:**

- Sources raise `RateLimited`, `OutOfQuota` or `NotSupported` instead of
  returning empty data.
- A measurement that could not be taken is stored with `no_data = 1` and a
  reason, never as volume 0.
- The safety verdict of a token nothing is known about is `UNKNOWN`, and
  `UNKNOWN` ranks worse than `CLEAN`.

See [[../traps/A candle series is sparse]] and [[../traps/A timestamp without a timezone]].
