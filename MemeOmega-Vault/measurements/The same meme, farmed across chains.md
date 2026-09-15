---
tags: [measurement]
---

# The same meme, farmed across chains

Four positions were opened on a token called 果蝇 within three hours - two on
Base, two on BNB Chain. Four **different contracts**:

```
bnb    0x110b71482acf47aa4debc658baefe720d1c37777
bnb    0xb6a3557144262ec4bdaa057e63245d5a99989777
base   0xfb3228bdc93a841644f848eec2d7990c9adbec29
base   0xd79de370e8cc4171813bcc89b091011affcaec29
```

Look at the endings: `777` twice on BNB, `c29` twice on Base. Vanity suffixes
that match within each chain - the same operator deploying the same meme in
series, on two chains, minutes apart.

## What it says about the hunt

The instrument is working: it found launches with real volume climbing in their
first minutes. What it found is a **farm**. Somebody is manufacturing the
conditions this project looks for, repeatedly, and the bot bought four tickets
on the same wave with four separate dollars.

The identity rule held correctly - four contracts are four tokens, and merging
them by name would have been the other mistake. What was missing is a
concentration rule, which is a different question: *how many bets on the same
story*.

## What changed

`paper_max_per_symbol`, default 1. Not an identity rule - a portfolio one.

## What is worth having and is not collected yet

**The deployer.** A repeat deployer is a much stronger signal than a repeated
name, and it survives a renamed copy. Mobula reports `deployer` and
`deployerTokensCount` in one call - and Mobula is currently off, see
[[../decisions/ADR 005 - Mobula is optional, and what its absence costs]]. This
is the second thing its absence costs, after holder concentration.
