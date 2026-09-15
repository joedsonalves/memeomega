---
tags: [decision]
---

# ADR 003 - The standard library is the whole dependency list

**Decision:** no runtime dependency. `urllib` for HTTP, `sqlite3` for storage,
`dataclasses` for shape. `pytest` only for development.

**Why:** this thing has to run unattended for days on a machine that also runs
other projects. Every dependency is a thing that can break on an upgrade at
three in the morning while the collection it was meant to serve is the whole
point.

**The alternative refused:** `requests` + SQLAlchemy, which is what MemeAlpha
uses and which is genuinely more comfortable. Refused because the comfort is
worth less here than `git clone && python -m omega.runner` working on any
machine with Python 3.11.

**Consequence accepted:** more verbose HTTP code and hand-written SQL. Both are
contained in `sources/base.py` and `store.py`.
