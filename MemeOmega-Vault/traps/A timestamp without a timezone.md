---
tags: [trap]
---

# A timestamp without a timezone is UTC, never the machine's clock

Birdeye reports `liquidityAddedAt` as `2026-09-15T15:53:03` with no offset.
Python reads that as local time. On a UTC-3 machine every launch was recorded as
being born **three hours in the future**.

**What breaks:** the measurement window lands in a minute that has not happened.
The provider correctly returns nothing. And "nothing" gets filed as *this launch
never traded* - the graveyard, manufactured out of a timezone.

It was caught only because an age column printed `-179.2min`. Nothing else
complained.

**The fix, already in the code:** every source parses timestamps with an
explicit rule - missing offset means UTC - and the store refuses a birth in the
future as bad data. See `test_naive_timestamps_are_read_as_utc_not_as_local_time`.
