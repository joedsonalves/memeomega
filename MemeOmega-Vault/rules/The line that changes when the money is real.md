---
tags: [rule]
---

# The line that changes when the money is real

Everything here runs on a fictitious hundred dollars. That single fact relaxes
exactly one thing, and it is written down here so that nobody has to remember
which one.

## What is relaxed today, and only today

**`SUSPECT` and `UNKNOWN` are allowed through the safety gate, and marked.**
Only `BLOCKED` refuses an entry.

The reason is not laziness: honeypot.is does not cover Robinhood Chain, which is
where most of the launches worth studying are born. If `UNKNOWN` refused, that
chain could never be studied at all, and the study is the entire point of a
paper wallet. The single line is in `omega/paper.py`, marked in the code, and
the switch already exists: `safety_block_on_suspect` in the settings.

## What must be true before a single real dollar moves

1. **Explicit authorisation from the owner.** Not implied by any of this
   existing, not implied by good results. Said, for that purpose.
2. **`safety_block_on_suspect` on**, and `UNKNOWN` refused as well - which means
   in practice that a chain without a honeypot simulator cannot be traded until
   there is another way to prove a token can be sold.
3. **Mobula back on** (see
   [[../decisions/ADR 005 - Mobula is optional, and what its absence costs]]).
   The behavioural snapshot - deployer share, bundlers, insiders, top 10 - is
   not needed to *find* a FLYBRAIN, but it is exactly what is needed to avoid
   buying a trap, and no other source provides it.
4. **The private key never in this repository, never in `.env`, never in a
   process that also talks to five third-party APIs.** Encrypted keystore, and
   a separate signer.
5. **Dry run first**: build and sign without broadcasting, and confirm the whole
   path end to end, before any amount.
6. **Sizes that survive being wrong.** Measured base rate: of 909 launches with
   a known ending, 52 reached 2x and none reached 31x. The strategy is a
   lottery-ticket strategy and must be sized like one.

## What does not change

Everything else. The traps stay traps, `UNKNOWN` still ranks worse than
`CLEAN`, and a measurement that could not be taken is still recorded as such.
Real money makes the gate stricter; it never makes the arithmetic looser.
