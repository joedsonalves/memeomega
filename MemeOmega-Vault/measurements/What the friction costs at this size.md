---
tags: [measurement]
---

# What the friction costs at this size

A one-dollar entry is not a one-dollar bet. Traced through a real paper trade,
with the numbers from the wallet:

| | |
|---|---|
| starting balance | $100.0000 |
| stake | −$1.0000 |
| gas, entry leg | −$0.0500 |
| **cash after buying** | **$98.9500** |
| position market value | $0.9949 |
| **equity** | **$99.9449** |

The $0.055 difference is the whole lesson: $0.05 of gas plus $0.0051 of DEX fee
and slippage the market has not given back. And the exit is not paid yet -
another ~$0.055 when it sells.

**Round trip on a $1 stake: roughly 11%** that the trade has to win before the
first cent of profit.

## Why this is modelled rather than ignored

Because at this size it decides the outcome. A simulation that skips gas and
fees on a one-dollar ticket reports a strategy that does not exist. The same
friction was measured at 3.5% on a $4 entry in the previous project - it is not
a constant, it is a tax on being small.

## What it implies for the stake

Either the stake grows until friction is noise, or the strategy needs a win
large enough that 11% is irrelevant - which is precisely what a +3000% target
assumes. Those are the only two honest options, and the second one is the bet
this project is actually making.
