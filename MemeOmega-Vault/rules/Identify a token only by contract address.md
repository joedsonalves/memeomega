---
tags: [rule]
---

# Identify a token only by contract address

A token is `(chain, contract_address)`. Never the ticker, never the name.

**Why:** tickers repeat constantly on these launchpads - a single discovery
cycle here returned three different tokens called TAYO and two called SHIRAYUKI.
Resolving by symbol was measured at roughly 30% accuracy in the previous
project, and the 70% that failed did not fail loudly.

**How to apply:** every table is keyed by `(chain, address)`; the symbol is
carried for display only, and a mismatch between sources is a display detail,
never an identity question.
