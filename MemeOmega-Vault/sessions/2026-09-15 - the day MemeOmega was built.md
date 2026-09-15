---
tags: [session]
---

# 2026-09-15 - the day MemeOmega was built

From nothing to a running hunt, in one session. Recorded because the mistakes
are more useful than the result.

## What was built

A separate project (ADR 001), five sources behind one interface (ADR 002), no
dependencies (ADR 003), a safety gate written before any buying (ADR 004),
paper trading on a fictitious $100, a light-mode dashboard, database-backed
settings (ADR 006), and pacing for the metered sources (ADR 007).

Carried over from MemeAlpha: 1,627 measured launches, 909 of them with a known
ending, every early portrait **recomputed** with this project's instrument from
the raw candles rather than copied.

## Five defects found, all of the same family

Every one produced a plausible number instead of an error. That is the failure
mode this project is built against, and it showed up five times in a single day
of building:

1. **A timestamp without a timezone** put every Birdeye launch three hours in
   the future. Caught only because an age column printed `-179.2min`.
2. **A minute bar is a bucket**, so a token born at second 38 reported six
   traded minutes inside a five-minute window.
3. **A minute that has not happened** was being counted as silence: measuring at
   thirty seconds old reported four silent minutes out of five for every launch.
4. **An unreported volume** was read as zero, producing "$0 traded" beside a
   2.6x price move in the same row.
5. **A "youngest first" queue** gave one chain every slot and looked like
   missing coverage.

Each is now a file in `traps/` and a test in `tests/`.

## What the first day of hunting produced

First purchase: a token that traded **$24,449 across all five of its first
minutes with no silent minute at all** - the FLYBRAIN shape. The loudest read so
far: $40,356 in five minutes with a 5.56x peak.

## What is still open

The threshold. `paper_min_volume_5m` sits at $2,000 because a number was needed,
not because it was measured. Finding it is the whole project, and the data to
find it is now being collected with the outcomes attached.
