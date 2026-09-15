---
tags: [decision]
---

# ADR 006 - Settings live in the database, .env holds only what cannot change

**Decision:** anything that governs the hunt is a row in `settings`, editable
from the dashboard and read at the moment of use. The `.env` keeps API keys and
the database path - the things that genuinely cannot change while the process is
running.

**Why:** the entry floor is the number this project exists to find. A number
that is being searched for cannot live in a file that requires editing and a
restart to try a different value, because then it never gets tried.

**The alternative refused:** command-line flags. They vanish on restart and
leave no record of what was in force when a trade happened.

**How it is shaped:** one `Setting` definition per knob, and from that single
line comes the typed read, the dashboard field and its help text. Adding a knob
is adding a line. Percentages are stored as fractions and shown as whole
numbers, so nobody has to remember where the division by a hundred lives.

**Read at the moment of use, never cached in a module variable.** The value is
expected to change mid-cycle and take effect on the next one.
