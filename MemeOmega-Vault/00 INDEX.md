# MemeOmega - index

The brain of the project. Read before touching an area; update in the same
delivery that produced the learning.

## What this is

A launch-research bot with one question: **can a FLYBRAIN be recognised while it
is still minutes old?** It measures the first minutes of every token it can
reach - volume, silent minutes, price move, counted from the contract's birth -
across five data sources, and records what became of each one.

It does not buy. It does not hold money. When it eventually does, the safety
gate in `omega/safety.py` comes first, and that is a rule, not a preference.

## Current priority

**Find the volume threshold.** Everything else - sources, storage, budget,
gate - exists to make that one number measurable. See
[[measurements/What the first minutes look like]].

## Map

- `decisions/` - what was decided, and the alternative that was refused
- `rules/` - the few rules that govern everything
- `traps/` - what is already known to break; open before touching the area
- `measurements/` - questions with a method, and the numbers when they exist
- `sessions/` - what happened, session by session

## Where the rest lives

- `README.md` - what the project is, for someone who just arrived
- `CLAUDE.md` - how to work in this repository
- `.env.example` - every API field, explicitly
