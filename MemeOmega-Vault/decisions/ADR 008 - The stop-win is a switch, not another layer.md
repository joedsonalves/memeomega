---
tags: [decision]
---

# ADR 008 - The stop-win is a switch, not another layer

**Decision (2026-09-15):** `paper_stop_win_pct` closes the position at a fixed
gain. Above zero it is on, and while it is on, **"Hold until (%)" and "Give back
above target (%)" are not consulted at all**. Zero leaves the stated
hold-to-target rule exactly as it was.

## Why not run both

The two rules answer the same question in opposite ways. Hold-to-target is a
lottery ticket: nothing closes the position below +3000%, and the measured base
rate says it will almost never fire. A stop-win takes a fixed gain and leaves.
Running both would mean the stop-win always fires first - it is the lower
number, by definition - and the hold-to-target rule would be in the code, in the
dashboard and in the vault while never once being the reason a position closed.
Neither would be under test. One of them has to be off.

That is why the setting is a switch and not a ceiling: the reading of "0 = off"
is the whole point, and the two settings it overrides say so in their own help
text rather than leaving the reader to find out from the outcome.

## What it does not replace

The stop-loss, the time-stop and the rug exit still apply. Those are not the
exit *rule*, they are the refusal to sit in something that has stopped being a
position - see [[../traps/A refused price is not a price]] for what happens when
a position cannot even be priced.

## Measured against the price now, not the peak

Exits are checked once a cycle. A peak touched between two checks was never a
price anyone could have sold at, and taking it would be the simulation
flattering itself, the same way ignoring gas and slippage would.

**Consequence worth stating:** with a stop-win on, this stops being a study of
whether a FLYBRAIN can be recognised early and becomes a study of whether a
fixed gain can be taken repeatedly. Both are worth measuring. They are not the
same measurement, and the numbers from one do not answer the other.
