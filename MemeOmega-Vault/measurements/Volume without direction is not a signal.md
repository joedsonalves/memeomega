---
tags: [measurement]
---

# Volume without direction is not a signal

The first entry rule bought a launch called OVER because it traded **$24,449 in
its first five minutes with not one silent minute**. Both numbers were true.
The rule was still wrong.

## What the raw candles showed

| minute | close | volume |
|---|---|---|
| 0 | 0.0000114281 | $9,102 |
| 1 | 0.0000059386 | $9,845 |
| 2 | 0.0000059630 | $4,750 |
| 3 | 0.0000068005 | $346 |
| 4 | 0.0000060384 | $406 |

The price **halved in minute one** and never came back. Peak multiple across the
window: **1.00x** - it never once beat its own opening bar. Price from first to
last candle: **0.53x**.

The volume was not fake. Birdeye independently reported 33 buyers and 77
transactions in those five minutes. People were trading it. They were **selling**
it.

## The contrast that names the rule

| | volume 5min | peak 5min | direction |
|---|---|---|---|
| FLYBRAIN (the target) | $36,796 | **3.82x** | rising |
| OVER (bought) | $24,449 | **1.00x** | 0.53x |
| JACKCAT (bought) | $2,341 | 1.00x | 0.99x |

Volume says somebody is trading. It does not say which way. A launch can be
loud and finished at the same time, and the rule as written could not tell the
difference.

## The other half: four holders

Checked on the explorer afterwards, OVER had **four holders** - against 33
buyers and 77 transactions in its first five minutes. Everyone who bought had
already left. That is the bundler-and-dump shape, and it is consistent with
everything the candles said.

DexScreener had no chart for it at all, which is its own small signal: the pair
was never indexed.

## What changed

Two settings, both computed from data already collected:

- `paper_min_peak_multiple` (1.2) - the price must actually have gone up.
- `paper_max_drawdown` (35%) - refuse a launch already that far below its own
  first bar.

Re-evaluated against the rule, **neither of the two purchases would be made
again**. That is the point of paper money.

## What is still not known

Whether 1.2x is the right floor. FLYBRAIN reached 3.82x by minute five, but a
floor set there would also refuse launches that climb slower and still go
somewhere. The dataset that answers it - portraits with outcomes attached - is
being collected now; today there are 909 outcomes and 35 portraits, and they do
not yet overlap, because the portraits are hours old and the outcomes are days
old.

See [[What the first minutes look like]].
