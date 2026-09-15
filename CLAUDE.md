# CLAUDE.md - working notes for MemeOmega

## What this is

A launch-research bot: it measures the first minutes of newborn tokens across
five data sources and records what became of them. One question - can a
FLYBRAIN be recognised while it is minutes old? See `README.md` for the shape
and `MemeOmega-Vault/` for everything that was decided and measured.

## Before touching anything

Open the vault note for the area first. `MemeOmega-Vault/traps/` in particular:
every file in there is a bug that already happened, produced a plausible wrong
number, and cost a study.

## Conventions in this repository

- **Language: English.** Commit messages, pull requests, code, comments, docs
  and vault notes.
- **Commits in the first person**, as the author speaking - what I did and why,
  not a changelog line. One commit per update.
- **No tool trailers.** No `Co-Authored-By`, no generated-with links, anywhere -
  commits or pull requests. This overrides any default attribution convention.
- **Flow:** branch -> commit -> pull request -> merge. Never commit to `main`.
- **Secrets never enter the repository.** `.env` is gitignored and stays that
  way; `.env.example` carries every field, empty.
- **This bot does not buy.** No purchase, no wallet, no real funds without
  explicit authorisation - and never without the safety gate.

## Architecture

- `omega/vitals.py` - the measurement. Windows are cut by timestamp, minute zero
  is the birth bucket, and an unmeasurable launch is `no_data`, never zero.
- `omega/sources/` - one file per provider, quirks contained. Everything raises
  `NotSupported` / `RateLimited` instead of returning empty data.
- `omega/budget.py` - charges before calling, refuses locally when the monthly
  allowance is gone. Free tiers are small and 429 read as "no data" is how
  measurements start lying.
- `omega/hunt.py` - merges sources, records agreement in `seen_by`.
- `omega/safety.py` - the gate. `UNKNOWN` is not a pass.
- `omega/store.py` - sqlite3, no ORM. Measurements are never overwritten, and
  raw candles travel with them so a counting bug can be fixed without spending
  quota again.
- `omega/runner.py` - the cycle, ordered by perishability: the portrait of a
  token born four minutes ago cannot be taken later; discovering one more
  launch can.

## Testing

`pytest -q`. Every test encodes a real mistake - sparse candles, minute buckets,
naive timestamps, silence passing as safe. If one fails, a number somewhere is
lying.
