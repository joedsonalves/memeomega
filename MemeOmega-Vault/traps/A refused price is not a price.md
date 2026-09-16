---
tags: [trap]
---

# A refused price is not a price

Open positions stopped moving. The `change` column sat at the number it had
hours earlier, the `now` column said **"just now"** underneath it, and nothing
anywhere said anything was wrong. Three separate mistakes, stacked, each of
which produced a plausible wrong number instead of an error.

## One: the sanity check measured against the peak

`check_paper_exits` handed `believable_price` the position's **peak** as the
last known price. The peak only ever rises, so a position that multiplied and
came back down sits a long way from it - and every later reading then looked
like a wild jump and was refused. The position froze exactly when it started
moving, which is the only time it matters.

Measured: CLUB, entered at $0.000248, pool drained to $0.00000000058. The log
carried the line **"refused a 423,429x price jump reported by dexscreener
without corroboration"** once a cycle, for hours, while the dashboard showed it
roughly flat. The fall was real - DexScreener reported $0.13 of liquidity left
in the pool.

**The fix:** the reference is the last price that was *believed*, stored on the
position as `last_price_usd`. Never the peak.

## Two: the refused reading was written back as a fresh snapshot

On a refusal the old price was stored into `snapshots` with the current
timestamp, so the price age was computed from a row the refusal itself had
written. "A stale number that looks live is worse than none" was already a rule
here - and this is the code writing the stale number itself.

It also blinded [[../rules/Writing the warning is not checking it]]: the review
check that looks for stale prices was reading a timestamp of its own making and
could never find anything.

**The fix:** `believable_price` returns `None` on a refusal, never the old
number. A row in `snapshots` means a number somebody stood behind at that
moment. The position carries the time of its last real reading.

## Three: silence was not recorded anywhere

When no free source could answer, the loop did `continue` - no log line, no
mark on the position, and the exit rule never consulted at all, because the
loop gave up before reaching it. FANTA sat unreadable for **four hours** that
way: birdeye returning HTTP 400 for Robinhood Chain, DexScreener no longer
listing the pair, nothing in the log, the dashboard showing the change it had
when it was last alive.

**The fix:** a check that produces no price records the reason on the position
and says it out loud; `cross_check` reports who refused when nobody answers.
The dashboard shows the real age next to the reason, and the review flags
positions nobody can price any more.

## What corroborates a wild reading

The rule was: believe a wild move only if a second source says the same thing
in the same instant. But a token that rugged to dust is listed by one source
and nobody else, reporting the same number every cycle - so the refusal
repeated forever and the position never learned what had happened to it.

**A reading that arrives twice, cycles apart, is not one cached answer.** The
previously refused reading is kept on the position as `pending_price_usd`, and
the same number arriving again is believed. That closes the door the original
rule left open without reopening the one it shut: a single $72.20 reading for a
token trading at $0.000031 is still refused, and still refused on the second
cycle unless it comes back identical.

See [[A timestamp without a timezone]] and [[An unreported number is not zero]]
for the same shape: the error that answers instead of raising.
