# MemeOmega - index

The brain of the project. Read before touching an area; update in the same
delivery that produced the learning.

## What this is

A launch-research bot with one question: **can a FLYBRAIN be recognised while it
is still minutes old?** It measures the first minutes of every token it can
reach - volume, silent minutes, price move, counted from the contract's birth -
across five data sources, records what became of each one, and paper-trades a
fictitious $100 against the answer.

It does not buy anything real. Before it ever does, read
[[rules/The line that changes when the money is real]].

## Current state (2026-09-15)

- Hunting Robinhood Chain, Solana, BNB and Base; ~350 launches seen per cycle.
- **Robinhood Chain is measured from its own RPC**, not from a vendor - see
  [[decisions/ADR 009 - Robinhood Chain is read from the chain, not from a vendor]].
- **Mobula is off** and that is fine for now - see
  [[decisions/ADR 005 - Mobula is optional, and what its absence costs]].
- Paper trading on, $100, $1 per ticket, entry at $2,000 of five-minute volume.
- Exit: hold to the target, unless a **stop-win** is set - see
  [[decisions/ADR 008 - The stop-win is a switch, not another layer]].
- Open positions re-priced every 10s between cycles, keyless - see
  [[decisions/ADR 010 - Watching is cheap, measuring is not]].
- Dashboard on `http://localhost:8500`, settings editable there.

## Current priority

**Find the volume threshold.** The entry floor is a placeholder. Everything
else - sources, pacing, storage, gate, wallet - exists to make that one number
measurable. See [[measurements/What the first minutes look like]].

## Map

- `decisions/` - what was decided, and the alternative that was refused
- `rules/` - the few rules that govern everything
- `traps/` - what is already known to break; open before touching the area
- `measurements/` - questions with a method, and the numbers when they exist
- `sessions/` - what happened, session by session

## The traps, in one place

Each one produced a plausible number instead of an error:

- [[traps/A candle series is sparse]]
- [[traps/A minute bar is a bucket]]
- [[traps/A minute that has not happened yet]]
- [[traps/A timestamp without a timezone]]
- [[traps/An unreported number is not zero]]
- [[traps/A fair queue is not the youngest first]]
- [[traps/A monthly allowance is a rate]]
- [[traps/Rate limiting looks like an empty answer]]
- [[traps/A refused price is not a price]]
- [[traps/A protection that is off looks like one that is on]]
- [[traps/A lower-cased address is a different token]]

## Where the rest lives

- `README.md` - what the project is, for someone who just arrived
- `CLAUDE.md` - how to work in this repository
- `.env.example` - every API field, explicitly
