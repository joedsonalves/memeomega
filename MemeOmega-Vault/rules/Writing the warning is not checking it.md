---
tags: [rule]
---

# Writing the warning is not checking whether it is happening

The warning that *a position with no stop and no time-stop has no exit at all*
was written three times before it mattered: in the settings help text, in a
vault note, and in a commit message. All three were correct. All three were
written **before** the thing they warned about started happening, and none of
them looked.

Meanwhile two positions sat at -100% in the open-positions table for hours. The
pool had been pulled, both data sources agreed on it, and the numbers were on
the screen the whole time. It took a person reading the dashboard and asking
"isn't this slightly broken?" for anybody to look.

**The rule:** a warning that lives only in prose is a note to a reader who may
never arrive. If a condition is worth warning about, it is worth a check that
reads the captures and says whether it is happening **now**, in the same place
the numbers are shown.

**How it is applied here:** `omega/review.py` runs on every status print and on
every dashboard refresh. Each of its checks exists because somebody had to ask
the question out loud once:

| check | the question it answers |
|---|---|
| still collecting | it had stopped for three hours, silently |
| prices are current | every position read -0.5%, which was the entry fee |
| positions at zero | two were rugged and still open |
| sources are answering | half the measurements failing reads like a quiet night |
| chains are shared | one chain taking every slot looks like missing coverage |
| entries are possible | a threshold nothing clears looks like a working filter |

It blocks nothing. It reports - which is the only thing that was missing.
