---
tags: [decision]
---

# ADR 001 - A new project instead of a new branch

**Decision (2026-09-15):** launch hunting leaves MemeAlpha and becomes
MemeOmega, a separate repository with its own database, its own brain and its
own dependencies - which is to say, none.

**Why:** MemeAlpha is a whale-following bot that grew a launch branch. Two
things forced the split. The measured one: whales do not trade launches - of the
20 tokens the top 50 bought in 48 hours, none was younger than seven days and
the median was 44 days old. The two strategies never look at the same token. The
practical one: a launch portrait is perishable and a whale signal is not, so the
two compete for the same API quota with opposite urgencies, and inside one
process the perishable one always lost.

**The alternative refused:** a second category inside MemeAlpha, which is what
ADR 032 there already built. It works, and it stays - but it inherits a single
Mobula key, a whale-shaped database and a cycle tuned for a different clock.

**What comes across:** the measurements (they were expensive and they are true),
the traps (they will happen again), and the tests that encode them. Not the
code - a bot that follows whales and a bot that reads newborn tokens share
almost nothing but the lessons.
