---
tags: [trap]
---

# A minute that has not happened yet is not a silent minute

Measuring a token thirty seconds after birth reported **four silent minutes out
of five** - for every single launch, without exception.

**What breaks:** the window being described had not elapsed. Four of those five
minutes were still in the future, and the future was being filed as evidence
that nobody traded it. Every launch looked dead on arrival, and the entry rule
refused all of them for the one reason that was not true.

It is the same confusion as [[../rules/Unknown is never safe]], moved into time:
*not yet* read as *not there*.

**The fix, already in the code:** a window knows whether it has elapsed
(`complete`, `elapsed_minutes`), silence is counted only over minutes that
actually happened, an incomplete window never passes the entry rule, and the
portrait is taken once the token is at least six minutes old
(`PORTRAIT_MIN_AGE_MINUTES`) rather than at the first sighting.
