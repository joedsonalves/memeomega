---
tags: [rule]
---

# No purchase without the safety gate

No signal becomes a position - not even a simulated one - before
`omega.safety.assess()` has run and returned a verdict that is recorded.

**Why:** the moment this project started ranking launches by how loud their
first minute was, it became a machine that finds exactly what a honeypot author
wants found: a brand-new token, thin, suddenly busy. The measurement that makes
the project useful is the same measurement that makes it a target.

**How to apply:** the gate runs on every launch that could be measured, not only
on the ones that look promising - a gate consulted after the decision is
decoration. `UNKNOWN` is not a pass: only `CLEAN` sets `tradeable`, and only a
human changes that.

See [[Unknown is never safe]] and [[../decisions/ADR 004 - The safety gate exists before the buying does]].
