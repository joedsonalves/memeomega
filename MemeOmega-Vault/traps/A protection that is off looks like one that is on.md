---
tags: [trap]
---

# A protection that is off looks like one that is on

The stop-loss was set to **10** in the dashboard. It saved, it displayed, and it
did nothing at all.

```python
stop = settings.get(con, "paper_stop_loss_pct")   # +0.1
if stop < 0 and variacao <= stop:                 # never true
```

The code was written expecting a negative number - `-0.8 = -80%`, as the `.env`
comment says - and a positive one made the guard fall through silently. Nobody
types `10` in a field called "Stop-loss (%)" meaning "close when I am up 10%".
The number on the screen was read as protection, for hours, across a dozen
positions falling to -96%.

**The fix:** the magnitude is what is meant. `abs()` on the setting, `10` and
`-10` both close at -10%, and the help text says so. Zero is still off, and off
is still a decision someone can make on purpose.

**What it teaches, beyond the fix:** this project already refuses to let a
missing number read as zero, and refuses to let an unknown safety verdict read
as clean. This is the same failure in a place nobody was watching - a
**configuration** that is silently inert. A setting that cannot take effect must
say so, or it is a gauge wired to nothing.

**Where else to look for this shape:** any setting whose "off" is a value rather
than a switch, and any guard written as `if value < 0` or `if value > 0` around
a number a person types. See [[Unknown is never safe]] for the same rule applied
to the gate, and [[../rules/Writing the warning is not checking it]] for why the
review now has to read the captures rather than the intentions.
