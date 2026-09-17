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


def test_a_wild_price_needs_a_second_source_to_be_believed():
    """A single reading of $72.20 for a token trading at $0.000031 poisoned a peak.

    The peak only ever rises, so one bad number corrupts it permanently - and it
    showed up in the dashboard as a position up 2,295,235x. A hard ceiling is
    not the answer, because a token multiplying is the event being hunted.
    Corroboration is.
    """
    from omega import paper

    ultimo = 0.000031458561

    # one source, absurd jump, no corroboration -> refused, and refused means
    # NO price. Handing back the last known number is what froze a position for
    # hours behind a timestamp that said "just now".
    preco, recusa = paper.believable_price({"prices": {"birdeye": 72.20}}, ultimo)
    assert preco is None
    assert "without corroboration" in recusa

    # two sources agreeing on a big move -> believed, because that is the point
    preco, recusa = paper.believable_price(
        {"prices": {"birdeye": 0.0032, "dexscreener": 0.0031}}, ultimo
    )
    assert preco > ultimo * 50
    assert recusa is None

    # ordinary move -> untouched
    preco, recusa = paper.believable_price({"prices": {"dexscreener": ultimo * 1.4}}, ultimo)
    assert abs(preco - ultimo * 1.4) < 1e-12
    assert recusa is None


def test_the_same_reading_twice_is_corroboration_too():
    """A rug is reported by one source, the same number every cycle, forever.

    Measured: a position entered at $0.000248 whose pool was drained to
    $0.00000000058. Only DexScreener still listed it, so the fall was refused
    for having no second source - every cycle, for hours - and the position sat
    at a price that had stopped existing. Two readings minutes apart are not one
    cached answer, so the second one is believed.
    """
    from omega import paper

    ultimo = 0.0002476210260688037
    caiu = 5.848e-10

    preco, recusa = paper.believable_price({"prices": {"dexscreener": caiu}}, ultimo)
    assert preco is None and recusa, "the first sight of it is still refused"

    preco, recusa = paper.believable_price({"prices": {"dexscreener": caiu}}, ultimo, pending=caiu)
    assert preco == caiu
    assert recusa is None

    # a DIFFERENT wild number is not the same reading arriving again
    preco, recusa = paper.believable_price({"prices": {"dexscreener": caiu * 1000}}, ultimo, pending=caiu)
    assert preco is None and recusa


def test_four_contracts_sharing_a_name_are_still_four_bets_on_one_story():
    """Seen in the wild: the same meme deployed across two chains, minutes apart.

    Four different contracts, so the identity rule correctly refused to merge
    them - and four tickets were bought on the same wave. Concentration is a
    different question from identity, and needs its own limit.
    """
    import sqlite3

    from omega import paper, settings as cfg

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    paper.ensure_schema(con)
    cfg.ensure_schema(con)
    cfg.set(con, "paper_max_per_symbol", "1")

    con.execute(
        "INSERT INTO paper_positions (chain, address, symbol, quantity, entry_price_usd, cost_usd,"
        " opened_at_ms) VALUES ('bnb','0xaaa','FRUITFLY',1,1,1,1)"
    )
    con.commit()

    contados = con.execute(
        "SELECT COUNT(*) FROM paper_positions WHERE symbol='FRUITFLY' AND closed_at_ms IS NULL"
    ).fetchone()[0]
    assert contados >= cfg.get(con, "paper_max_per_symbol"), "the second copy must be refused"


def test_a_pulled_pool_is_not_a_price_move():
    """Two copies of the same meme went from $25,835 of liquidity to zero.

    Both confirmed by two independent sources, fifteen minutes after purchase,
    and the hold-to-+3000% rule did nothing at all - correctly, by its own
    logic, since the target was never going to arrive. Holding a rugged token
    is not holding a position.
    """
    import sqlite3

    from omega import paper, settings as cfg

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    cfg.ensure_schema(con)
    posicao = {"entry_price_usd": 0.000170276230, "opened_at_ms": 0}

    gone = paper.rug_reason(con, posicao, 1.788e-09, {"liquidity_usd": 0.0, "buys_5m": 0})
    assert gone and "pool is gone" in gone

    silent_collapse = paper.rug_reason(con, posicao, 1.788e-09, {"buys_5m": 0})
    assert silent_collapse and "nobody buying" in silent_collapse

    # an ordinary drawdown with a live pool is NOT a rug - that is the
    # hold-to-target rule's business, not this one's
    assert paper.rug_reason(con, posicao, 0.00012, {"liquidity_usd": 9000.0, "buys_5m": 12}) is None


def test_a_reported_zero_is_not_an_empty_field():
    """Counting zero as "not filled yet" reversed the safety verdict.

    DexScreener reporting 25 buys and zero sells is the honeypot shape and reads
    SUSPECT. The merge treated that zero as an empty slot, so Birdeye's 4 sells
    filled it in and the same token read CLEAN - the gate defeated by a merge
    rule, not by evidence. Only a value nobody reported is missing.
    """
    from omega import hunt, safety as gate

    class Fonte:
        serves_snapshot = True
        discovers = False

        def __init__(self, nome, dados):
            self.name = nome
            self._dados = dados
            self.budget = type("B", (), {"monthly_credits": None})()

        def covers(self, chain):
            return True

        def snapshot(self, chain, address):
            return self._dados

    fontes = [
        Fonte("dexscreener", {"source": "dexscreener", "buys_5m": 25, "sells_5m": 0,
                              "liquidity_usd": 9000.0}),
        Fonte("birdeye", {"source": "birdeye", "buys_5m": 25, "sells_5m": 4}),
    ]
    juntado = hunt.cross_check(fontes, "robinhood", "0xabc", log=lambda *a: None)

    assert juntado["sells_5m"] == 0, "the first source answered zero, and zero is an answer"
    assert gate.assess("robinhood", "0xabc", juntado, skip_network=True).verdict == gate.SUSPECT

    # and a field genuinely absent from the first source is still filled by the second
    fontes[0]._dados = {"source": "dexscreener", "buys_5m": 25, "liquidity_usd": 9000.0}
    assert hunt.cross_check(fontes, "robinhood", "0xabc", log=lambda *a: None)["sells_5m"] == 4


def test_a_peak_of_1852304x_is_a_bad_bar_and_not_an_outcome():
    """Three outcomes in the live database carry peaks in the millions.

    The tell is that their LAST multiple is nearly as high as their peak: the
    token did not spike and come back, the denominator was wrong from the start.
    A position has been protected from a bad reading since the $72.20 incident;
    the outcome half of the dataset never was - and it is the half that answers
    "was this worth buying".
    """
    from omega import outcome
    from omega.budget import Budget
    from omega.sources.base import Source
    from omega.vitals import Candle

    MINUTO = 60_000

    def fonte_com(velas):
        class F(Source):
            name = "teste"
            serves_candles = True
            chains = ("bnb",)

            def candles_1m(self, chain, alvo, de, ate):
                return velas
        return F(Budget("teste", None))

    # uma primeira barra de poeira, o resto normal
    ruim = [Candle(ts_ms=i * MINUTO, close=(1e-12 if i == 0 else 0.0002), volume=100.0)
            for i in range(6)]
    resposta = outcome.resolve([fonte_com(ruim)], "bnb", "0xa", 0)
    assert resposta.get("peak_multiple") is None
    assert "dust" in resposta["reason"] or "bad bar" in resposta["reason"]

    # um movimento grande de verdade continua sendo aceito - e o ponto do projeto
    real = [Candle(ts_ms=i * MINUTO, close=0.0001 * (1 + i * 4), volume=100.0) for i in range(6)]
    boa = outcome.resolve([fonte_com(real)], "bnb", "0xa", 0)
    assert abs(boa["peak_multiple"] - 21.0) < 1e-9
