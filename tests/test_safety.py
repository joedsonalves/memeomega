"""The safety gate must fail closed. These tests are what proves it does."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import safety  # noqa: E402


def test_silence_is_never_clean():
    """Every check unknown must leave the token untradeable."""
    resultado = safety.assess("robinhood", "0xabc", snapshot={}, skip_network=True)
    assert resultado.verdict == safety.UNKNOWN
    assert resultado.tradeable is False


def test_liquidity_below_the_floor_blocks_immediately():
    resultado = safety.assess("bnb", "0xabc", snapshot={"liquidity_usd": 10.0}, skip_network=True)
    assert resultado.verdict == safety.BLOCKED
    assert resultado.tradeable is False
    assert len(resultado.checks) == 1, "a blocked check must stop the assessment"


def test_buys_without_sells_is_suspect():
    """The honeypot shape on a chain where no simulator exists."""
    instantaneo = {"liquidity_usd": 5000.0, "buys_5m": 25, "sells_5m": 0}
    resultado = safety.assess("robinhood", "0xabc", snapshot=instantaneo, skip_network=True)
    assert resultado.verdict == safety.SUSPECT
    assert resultado.tradeable is False
    assert any("zero sells" in r for r in resultado.reasons)


def test_people_getting_out_reads_clean():
    instantaneo = {"liquidity_usd": 5000.0, "buys_5m": 25, "sells_5m": 9, "top10_pct": 40.0, "dev_pct": 1.0}
    resultado = safety.assess("robinhood", "0xabc", snapshot=instantaneo, skip_network=True)
    assert resultado.verdict == safety.CLEAN
    assert resultado.tradeable is True


def test_bundling_alone_does_not_block():
    """Measured: bundlers hold a median of 39% on these launchpads.

    A rule that blocks on that blocks the entire venue, which is why
    concentration is weighed rather than treated as a verdict.
    """
    instantaneo = {"liquidity_usd": 5000.0, "buys_5m": 12, "sells_5m": 4, "top10_pct": 39.0}
    assert safety.assess("robinhood", "0xabc", snapshot=instantaneo, skip_network=True).verdict == safety.CLEAN


def test_deployer_holding_the_supply_is_suspect():
    instantaneo = {"liquidity_usd": 5000.0, "buys_5m": 12, "sells_5m": 4, "dev_pct": 55.0}
    assert safety.assess("bnb", "0xabc", snapshot=instantaneo, skip_network=True).verdict == safety.SUSPECT


def test_unsupported_chain_is_unknown_not_clean():
    verificacao = safety.honeypot_is("robinhood", "0xabc")
    assert verificacao.verdict == safety.UNKNOWN
    assert "not covered" in verificacao.detail


def test_a_text_setting_survives_its_commas():
    """The comma-to-dot swap is for decimals, and it ate the chain list.

    "robinhood,solana,bnb,base" was stored as "robinhood.solana.bnb.base". The
    save reported success, the value looked plausible, and the hunt silently
    stopped discovering anything - the same failure mode this project exists to
    prevent, written into the settings layer.
    """
    import sqlite3

    from omega import settings as cfg

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    cfg.ensure_schema(con)

    cfg.set(con, "chains", "robinhood,solana,bnb,base")
    assert cfg.chains(con) == ("robinhood", "solana", "bnb", "base")

    # and a decimal typed the Brazilian way still works
    cfg.set(con, "paper_stake_usd", "1,5")
    assert cfg.get(con, "paper_stake_usd") == 1.5
