# MemeOmega

A launch-research bot with one question: **can a FLYBRAIN be recognised while it
is still minutes old?**

FLYBRAIN traded $2,910 in its first minute, $36,796 in its first five, never had
a silent minute, and went on to +380,000%. Nothing about its holders, bundlers
or liquidity distinguished it from the launches that died that same hour - those
numbers were identical on both sides. What distinguished it was that people were
trading it, from minute zero.

MemeOmega measures exactly that, on every launch it can reach, across five data
sources, and records what became of each one.

## What it does

- **Discovers** newborn tokens on Robinhood Chain, Solana, BNB Chain and Base,
  merging what five providers see and recording which ones agreed.
- **Measures the first minutes** - volume, how many of those minutes had no
  trade at all, and how far the price moved - counted from the contract's birth,
  from 1-minute candles.
- **Assesses safety** on every measured launch: liquidity floor, buys versus
  sells, holder concentration, and a honeypot simulation where the chain
  supports one.
- **Resolves outcomes** a day later, so every portrait eventually has an answer
  next to it.

It does not buy anything. It holds no money and connects to no wallet.

## Quick start

```bash
cp .env.example .env          # fill in whichever keys you have; none is mandatory
python -m omega.runner        # one cycle
python -m omega.runner --loop # keep going
python -m scripts.status      # where the hunt stands
pytest -q                     # the traps, encoded
```

Python 3.11+. **No dependencies to install** - the standard library is the whole
list, on purpose (see `MemeOmega-Vault/decisions/ADR 003`).

## The sources, and why there are five

| source | key | Robinhood | discovery | candles | snapshot |
|---|---|---|---|---|---|
| Codex | yes | yes | server-side volume filter | yes | yes |
| Mobula | yes | yes | Pulse | yes | behavioural |
| Birdeye | yes | yes | new listings | yes | yes |
| GeckoTerminal | no | no | new pools | per pool | no |
| DexScreener | no | yes | no | no | buys vs sells |

The two keyless ones are the safety net: they are what still answers on the day
every quota is gone. Codex leads because it is the only one that filters by
5-minute volume at the server, which turns "fetch fifty launches and measure
each" into a single request.

## What it refuses to do

Confuse **"there is nothing there"** with **"I could not read it."** A
rate-limited provider produces a measurement marked `no_data` with a reason, not
a row full of zeros; a launch nothing is known about is never `CLEAN`. Three
separate studies in the project this descends from reached confident, wrong
conclusions exactly there, and every one of those mistakes is now a test in
`tests/`.

## The brain

`MemeOmega-Vault/` is an Obsidian vault carrying the decisions, the rules, the
traps and the measurements. Read the area you are about to touch before you
touch it; update it in the same delivery.
