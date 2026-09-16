---
tags: [trap]
---

# A lower-cased address is a different token

Every address was lower-cased on the way into the database. On EVM chains that
is correct and useful: hexadecimal is case-insensitive, so four spellings of one
contract collapse into one row, which is what a primary key wants.

Solana is base58. **`4rQdXU7eSZZyYLTvQ5ovr1wAyhP5XDcbJyhckGpSpump` and
`4rqdxu7eszzyyltvq5ovr1wayhp5xdcbjyhckgpspump` are two different strings, and
only the first one exists.** 4,401 launches were stored under addresses that are
not on any chain.

## Why it went unnoticed for a day

DexScreener matches case-insensitively. It is the source that prices open
positions, the source behind the batch, the source that answers when everything
else refuses - and it answered every one of these mangled addresses without
complaint. The measurements were real, the prices were real, the study looked
fine.

What was quietly broken:

* every `solscan.io/token/...` link on the dashboard - dead, for every Solana
  token, since the first day;
* the "copy contract" button - it handed out a string that finds nothing when
  pasted anywhere;
* any provider that matches EXACTLY. Jupiter answers "no such token" for the
  lower-cased form and returns the token for the real one. So does an RPC node.
  A source consulted with a mangled address does not fail loudly - it truthfully
  reports that nothing is there, and that is the answer this project fears most:
  [[An unreported number is not zero]], arriving through the front door.

It was found by reading a Reddit thread about Solana price APIs, testing
Jupiter's batch endpoint against the database, and getting **0 of 60** tokens
priced.

## The fix

`store.canonical()`: lower-case only what starts with `0x`, leave everything
else exactly as the chain wrote it. One function, used by every write and by
`Launch.key`.

The rows already stored were repaired with `scripts.repair_addresses`, which
asks DexScreener for each address and reads the real spelling back out of the
answer - the one source that still finds a token under the mangled name.
**3,616 of 4,401 recovered**; the other 785 have been delisted and nobody can
identify them any more, so they stay as they are and stay unreachable.

## The general form

A normalisation is a claim about the data: "these two spellings mean the same
thing". Hexadecimal earns that claim. Base58 does not, and neither does anything
else whose alphabet uses case to carry meaning. Applying one encoding's rule to
another encoding is the same mistake as [[A comma is not a decimal point]], and
it fails the same way: quietly, with a plausible value.

See [[../rules/Identify a token only by contract address]] - a mangled address
is not the contract address.
