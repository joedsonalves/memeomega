---
tags: [trap]
---

# An unreported number is not zero

Birdeye omits  on some pairs. Reading that as zero produced launches
showing **"/usr/bin/bash traded in five minutes"** next to a **2.6x price move** in the
same row - a contradiction sitting in plain sight in the dashboard.

**What it taught, beyond the fix:** a bar that exists IS a minute that traded.
The series is sparse precisely because a silent minute produces no bar, so the
presence of the bar is the evidence - and unlike volume, presence survives a
provider that forgets a field. An explicit zero still counts as silence; a
missing value does not.

**The fix, already in the code:**  is  when nothing was
reported, windows carry , minutes are counted as traded when a
bar exists, and a window whose volume was never reported can never pass the
entry rule - nothing was read, so nothing is concluded. Birdeye now falls back
to base-token volume times close before giving up.
