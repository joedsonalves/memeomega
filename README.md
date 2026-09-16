<div align="center">

# MemeOmega

**Can a FLYBRAIN be recognised while it is still minutes old?**

*A launch-research bot that measures the first minutes of newborn tokens across six data sources — and writes down what became of every one of them.*

<br>

[![License](https://img.shields.io/badge/license-MIT-22c55e?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/dependencies-none-16a34a?style=flat-square)](#no-dependencies-on-purpose)
[![Tests](https://img.shields.io/badge/tests-52%20passing-16a34a?style=flat-square&logo=pytest&logoColor=white)](tests/)
[![Build step](https://img.shields.io/badge/build%20step-none-16a34a?style=flat-square)](#quick-start)

[![Platform](https://img.shields.io/badge/platform-Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-6b7280?style=flat-square)](#quick-start)
[![Storage](https://img.shields.io/badge/storage-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)](omega/store.py)
[![Dashboard](https://img.shields.io/badge/dashboard-http.server-0ea5e9?style=flat-square)](omega/web.py)
[![Code](https://img.shields.io/badge/code-4.6k%20lines-64748b?style=flat-square)](omega/)
[![Vault](https://img.shields.io/badge/vault-35%20notes-7c3aed?style=flat-square&logo=obsidian&logoColor=white)](MemeOmega-Vault/)

[![Chains](https://img.shields.io/badge/chains-Robinhood%20%C2%B7%20Solana%20%C2%B7%20BNB%20%C2%B7%20Base-8b5cf6?style=flat-square)](#the-sources-and-why-there-are-six)
[![Sources](https://img.shields.io/badge/data%20sources-6-0ea5e9?style=flat-square)](#the-sources-and-why-there-are-six)
[![Settings](https://img.shields.io/badge/live%20settings-24-0ea5e9?style=flat-square)](omega/settings.py)
[![Money](https://img.shields.io/badge/money-paper%20only-f59e0b?style=flat-square)](#it-does-not-buy-anything)
[![Wallet](https://img.shields.io/badge/wallet-none-f59e0b?style=flat-square)](#it-does-not-buy-anything)
[![Status](https://img.shields.io/badge/status-research-ec4899?style=flat-square)](#the-brain)

</div>

---

FLYBRAIN traded **$2,910 in its first minute**, **$36,796 in its first five**, never
had a silent minute, and went on to **+380,000%**. Nothing about its holders,
bundlers or liquidity distinguished it from the launches that died that same
hour — those numbers were identical on both sides. What distinguished it was
that **people were trading it, from minute zero**.

MemeOmega measures exactly that, on every launch it can reach, and records what
became of each one.

## What it does

| | |
|---|---|
| **Discovers** | newborn tokens on Robinhood Chain, Solana, BNB Chain and Base, merging what every provider sees and recording which of them agreed |
| **Measures the first minutes** | volume, how many of those minutes had no trade at all, and how far the price moved — counted from the contract's birth, never from "now minus five" |
| **Assesses safety** | liquidity floor, buys versus sells, holder concentration, and a honeypot simulation where the chain supports one |
| **Paper-trades** | a fictitious $100, with gas and slippage modelled, because at $1 a ticket the friction *is* the result |
| **Resolves outcomes** | a day later, so every portrait eventually has an answer next to it |

## Quick start

```bash
cp .env.example .env           # fill in whichever keys you have — none is mandatory
python -m omega.runner --loop  # the hunt
python -m omega.web            # the dashboard, on http://localhost:8500
python -m scripts.status       # where things stand, in one screen
pytest -q                      # the traps, encoded
```

On Windows, `start.bat` runs the dashboard and the hunt together.

### No dependencies, on purpose

Python 3.11+ and the standard library. No install step, no lockfile, nothing to
break in six months — see
[`ADR 003`](MemeOmega-Vault/decisions/ADR%20003%20-%20The%20standard%20library%20is%20the%20whole%20dependency%20list.md).

## How a cycle runs

```mermaid
flowchart LR
    D["discover<br/><i>who was just born</i>"] --> M["measure<br/><i>the first minutes</i>"]
    M --> S["safety gate<br/><i>can it be sold again?</i>"]
    S --> P["paper trade<br/><i>$1 a ticket</i>"]
    P --> O["outcome<br/><i>a day later</i>"]
    W["watch<br/><i>every 10s, keyless</i>"] -.->|"exits"| P
    style D fill:#8b5cf6,color:#fff,stroke:none
    style M fill:#0ea5e9,color:#fff,stroke:none
    style S fill:#f59e0b,color:#fff,stroke:none
    style P fill:#22c55e,color:#fff,stroke:none
    style O fill:#64748b,color:#fff,stroke:none
    style W fill:#ec4899,color:#fff,stroke:none
```

The order is deliberate: the portrait of a token born four minutes ago **cannot
be taken later**, while discovering one more launch always can. When quota runs
out, it runs out on the least urgent work.

## The sources, and why there are six

| source | key | Robinhood | discovery | candles | snapshot | limit |
|---|:---:|:---:|---|---|---|---|
| **Codex** | yes | yes | server-side volume filter | yes | yes | 10,000/month → 1 call per 4.3 min |
| **Mobula** | yes | yes | Pulse | yes | **behavioural** | 10,000/month *(currently off)* |
| **Birdeye** | yes | yes | new listings | yes | yes | **30,000 compute units**/month |
| **GeckoTerminal** | **no** | no | new pools | per pool | no | ~30 rpm |
| **DexScreener** | **no** | yes | no | no | **buys vs sells**, 30 tokens per call | generous |
| **the chain itself** | **no** | **only** | not yet | **from V4 swap logs** | prices, all pools in one call | public RPC, no month |

The keyless ones are the safety net: they are what still answers on the day
every quota is gone. And the last row is the one that cannot run out — Robinhood
Chain is read straight from its own RPC endpoints, because every vendor that
serves candles there is rationed
([`ADR 009`](MemeOmega-Vault/decisions/ADR%20009%20-%20Robinhood%20Chain%20is%20read%20from%20the%20chain,%20not%20from%20a%20vendor.md)).

## What it refuses to do

> **Confuse "there is nothing there" with "I could not read it."**

A rate-limited provider produces a measurement marked `no_data` **with a
reason**, never a row full of zeros. A launch nothing is known about is never
`CLEAN`. A price that could not be corroborated is not written down as a price.

Three separate studies in the project this descends from reached confident,
wrong conclusions in exactly that gap. Every one of those mistakes is now a file
in [`MemeOmega-Vault/traps/`](MemeOmega-Vault/traps/) **and** a test in
[`tests/`](tests/) — if a test here fails, a number somewhere is lying.

## It does not buy anything

No wallet, no key, no signature, no funds. The paper trader writes rows and
nothing else. Before that ever changes, there is a line to read first:
[`The line that changes when the money is real`](MemeOmega-Vault/rules/The%20line%20that%20changes%20when%20the%20money%20is%20real.md).

## The brain

[`MemeOmega-Vault/`](MemeOmega-Vault/) is an Obsidian vault carrying every
decision, rule, trap and measurement — 35 notes, written as they were learned.
`traps/` in particular: every file in there is a bug that already happened,
produced a plausible wrong number, and cost a study.

Read the area you are about to touch before you touch it. Update it in the same
delivery.

<div align="center">
<br>
<sub><a href="LICENSE">MIT</a> · research code, not financial advice · it measures, it does not recommend</sub>
</div>
