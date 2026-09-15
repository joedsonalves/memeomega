---
tags: [trap]
---

# A candle series is sparse: only minutes that traded exist

Every provider tested - Mobula, Codex, Birdeye, GeckoTerminal - returns a bar
only for a minute that had trades. There is no empty bar for a silent minute.

**What breaks:** slicing `candles[:5]` and calling it "the first five minutes".
On a dead token those five bars can span half an hour, and "silent minutes"
comes out as zero for everything, because a silent minute produces nothing to
count. That was precisely the metric meant to separate a launch somebody traded
from one nobody touched.

**The fix, already in the code:** every window is cut by the candle's TIMESTAMP
against the birth, never by its position in the list. See `omega/vitals.py` and
the test `test_sparse_series_is_sliced_by_time_not_by_position`.
