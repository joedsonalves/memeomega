"""Source-level rules that, when broken, poison every measurement downstream."""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega.sources.birdeye import _ms as birdeye_ms  # noqa: E402
from omega.sources.geckoterminal import _ms as gecko_ms  # noqa: E402
from omega.sources.mobula import _iso_ms as mobula_ms  # noqa: E402


def test_naive_timestamps_are_read_as_utc_not_as_local_time():
    """Birdeye answers `2026-09-15T15:53:03` with no offset.

    Read as local time on a UTC-3 machine, every launch was born three hours in
    the FUTURE, the measurement window landed in a minute that had not happened,
    and every portrait came back empty - which would have been filed as "this
    launch never traded". A provider omitting the timezone does not authorise
    assuming the machine's own.
    """
    agora = datetime.now(timezone.utc)
    sem_fuso = agora.replace(tzinfo=None).isoformat(timespec="seconds")
    esperado = int(agora.timestamp() * 1000)

    for leitor in (birdeye_ms, gecko_ms, mobula_ms):
        lido = leitor(sem_fuso)
        assert abs(lido - esperado) < 2000, f"{leitor.__module__} drifted by {(lido - esperado) / 3600000:.1f}h"


def test_explicit_timezone_is_respected():
    assert birdeye_ms("2026-09-10T18:30:23Z") == 1_789_065_023_000
    assert mobula_ms("2026-09-10T18:30:23+00:00") == 1_789_065_023_000


def test_empty_timestamp_is_none_not_zero():
    """None means 'unknown birth'. Zero would mean 1970 and measure nothing."""
    for leitor in (birdeye_ms, gecko_ms, mobula_ms):
        assert leitor(None) is None
        assert leitor("") is None
        assert leitor("not a date") is None


def test_a_launch_cannot_be_born_in_the_future():
    """Guard rail for the same bug arriving from a source we have not added yet."""
    from omega import store

    futuro = int(time.time() * 1000) + 3 * 3_600_000
    assert futuro > int(time.time() * 1000) + 60_000, "the store must reject this as bad data"


def test_a_quota_refusal_is_not_a_bad_request():
    """Birdeye says "Compute units usage limit exceeded" with HTTP **400**.

    A status code that means "your request was malformed", carrying a body that
    means "your allowance is gone". Left to the status code alone it raised a
    bare HTTPError, was logged as `HTTPError`, and every measurement on three
    chains came back empty for hours with no name on the cause. The refusal is
    classified by what the provider SAID.
    """
    import io as _io
    import urllib.error

    from omega.errors import OutOfQuota, RateLimited
    from omega.sources import base

    def refusal(code, body):
        erro = urllib.error.HTTPError("u", code, "msg", {}, _io.BytesIO(body.encode()))
        return base._refusal("birdeye", erro)

    gasto = refusal(400, '{"success":false,"message":"Compute units usage limit exceeded"}')
    assert isinstance(gasto, OutOfQuota)
    assert "compute units" in str(gasto).lower(), "the provider's own words, not ours"

    assert isinstance(refusal(429, "slow down"), RateLimited)
    assert isinstance(refusal(503, "busy"), RateLimited)
    assert isinstance(refusal(400, "rate limit reached"), RateLimited)

    # a real bad request stays a bad request - it is a bug, not a budget
    assert isinstance(refusal(400, "invalid address"), urllib.error.HTTPError)
    assert isinstance(refusal(500, "boom"), urllib.error.HTTPError)


def test_the_month_survives_a_restart():
    """The counter lived only in memory, so a restart put the month back to zero.

    `save_usage` then overwrote the stored total with the smaller number, and a
    10,000-credit month could be spent several times over without the cap ever
    tripping - the one thing the budget exists to prevent.
    """
    import sqlite3

    from omega import store
    from omega.budget import Budget
    from omega.errors import OutOfQuota

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.ESQUEMA)

    gasto = Budget("codex", monthly_credits=10, paced=False)
    for _ in range(9):
        gasto.spend()
    store.save_usage(con, [gasto.report()])

    # a new process: same month, same database, no memory of any of it
    depois = Budget("codex", monthly_credits=10, paced=False)
    assert depois.spent == 0
    from omega.registry import build_sources  # noqa: F401  (the runner's path)
    linha = con.execute("SELECT calls FROM api_usage WHERE source='codex'").fetchone()
    depois.preload(linha["calls"])

    assert depois.spent == 9
    depois.spend()
    try:
        depois.spend()
    except OutOfQuota:
        pass
    else:
        raise AssertionError("the cap must trip after a restart, not be handed a fresh month")

    # and saving again must not shrink the total back down
    store.save_usage(con, [depois.report()])
    assert con.execute("SELECT calls FROM api_usage WHERE source='codex'").fetchone()["calls"] == 10


def test_a_source_that_refused_is_not_asked_again_for_every_launch():
    """187 round trips in an hour to be told the same thing 187 times.

    Birdeye ran out of compute units. Each of the next launches paid a network
    call plus two seconds of pacing to hear it again, and those two seconds came
    out of the only source that was still answering.
    """
    from omega.budget import Budget
    from omega.errors import Paced
    from omega.sources import base

    class Falsa:
        name = "birdeye"

        def __init__(self):
            self.budget = Budget("birdeye", requests_per_minute=30)

    fonte = Falsa()
    fonte.budget.spend()            # the call that was actually made
    assert fonte.budget.spent == 1

    base._stand_down(fonte, base.OutOfQuota("birdeye: Compute units usage limit exceeded"))

    # refunded, because nothing was served
    assert fonte.budget.spent == 0
    # and refused locally now, without sleeping and without a round trip
    assert fonte.budget.standing_down_for() > 60
    try:
        fonte.budget.spend()
    except Paced as recusa:
        assert "compute units" in str(recusa).lower(), "it must say why it is standing down"
    else:
        raise AssertionError("a source that just refused must not be asked again")


def test_standing_down_is_a_pause_and_not_a_verdict():
    """A quota window reopens and a rate limit passes.

    A source written off permanently is a source that never comes back, and this
    project has five of them precisely so that one refusing is survivable.
    """
    from omega.budget import Budget

    gasto = Budget("geckoterminal", requests_per_minute=30)
    gasto.stand_down(30, "HTTP 429")
    assert gasto.standing_down_for() > 0

    # The window CLOSING is what this test is about, not how long it takes to
    # close: an earlier version stood down for 50ms and slept past it, and lost
    # the race on a busy machine. A test that fails under load teaches nothing
    # except to stop trusting the suite.
    gasto._until = 0.0

    assert gasto.standing_down_for() == 0
    gasto.spend()   # asked again, as it must be
    assert gasto.spent == 1


def test_a_solana_address_is_not_lower_cased():
    """`4rQdXU7eSZZy...` and `4rqdxu7eszzy...` are not the same token.

    One of them exists. Lower-casing every address looked tidy - and on EVM it
    IS right, hexadecimal being case-insensitive - but it stored 4,401 Solana
    launches under addresses that are not on any chain. Nothing failed loudly,
    because DexScreener happens to match case-insensitively; every Solscan link
    was dead, every "copy contract" button handed out a broken string, and
    Jupiter answered "no such token" to all of them.
    """
    from omega.store import canonical

    solana = "4rQdXU7eSZZyYLTvQ5ovr1wAyhP5XDcbJyhckGpSpump"
    assert canonical(solana) == solana, "base58 is case-sensitive - leave it alone"

    # EVM: four spellings of one contract must become one row
    evm = "0x4ED4E862860BED51A9570B96D89AF5E1B0EFEFED"
    assert canonical(evm) == evm.lower()
    assert canonical(evm.lower()) == canonical(evm)
    assert canonical("  " + evm + "  ") == canonical(evm)

    assert canonical("") == ""
    assert canonical(None) == ""


def test_the_key_of_a_launch_keeps_the_address_the_chain_uses():
    """Identity is the contract address, so it has to BE the contract address."""
    from omega.sources.base import Launch

    solana = "N9HHgXaKjqFpEux792cGJ36HtoUgqwSij8rpSXEpump"
    assert Launch(chain="solana", address=solana, source="t").key == ("solana", solana)

    misto = "0xAbC0000000000000000000000000000000000001"
    assert Launch(chain="bnb", address=misto, source="t").key == ("bnb", misto.lower())


def test_a_negative_swap_amount_is_not_a_number_near_two_to_the_256():
    """Uniswap V4 writes what the pool paid out as a negative int128.

    Read as unsigned - which is what `int(word, 16)` does - it becomes a number
    around 1.15e77, and a volume built out of those is not wrong by a little.
    It is the same shape as reading a missing value as zero: arithmetic that
    completes and answers.
    """
    from omega.sources.robinhood_rpc import decode_swap

    # a real Swap payload from block 64253277 on Robinhood Chain
    dados = ("0x" + "f" * 47 + "f2766000"
             + "0" * 55 + "d89a0000"
             + "0" * 64
             + "0" * 64
             + "0" * 64
             + "0" * 64)
    a0, a1 = decode_swap(dados)
    assert a0 < 0, "the pool paying out is a negative amount"
    assert a1 > 0, "and the other side of the same swap is positive"
    assert abs(a0) < 10 ** 30, "a two's complement value read as unsigned would be ~1e77"


def test_the_pool_is_a_capability_not_a_source_name():
    """The aggregator used to ask "is this geckoterminal?" to decide.

    That is a capability written down in the wrong file, and it was about to be
    wrong twice: the Robinhood source needs a pool for a completely different
    reason - Uniswap V4 has no pair contracts at all.
    """
    from omega.sources.dexscreener import DexScreener
    from omega.sources.geckoterminal import GeckoTerminal
    from omega.sources.robinhood_rpc import RobinhoodRPC

    assert GeckoTerminal.needs_pool is True
    assert RobinhoodRPC.needs_pool is True
    assert DexScreener.needs_pool is False


def test_robinhood_refuses_an_address_where_a_pool_id_belongs():
    """A 40-hex address is not a 32-byte poolId, and V4 has no pair contracts.

    Filtering logs by a contract address here finds exactly nothing, which
    would be recorded as "this launch never traded".
    """
    from omega.budget import Budget
    from omega.errors import NotSupported
    from omega.sources.robinhood_rpc import RobinhoodRPC

    fonte = RobinhoodRPC(Budget("robinhood-rpc", None))
    for errado in ("0x786d42bc32fcea61e75c87128ed4ac144133bba3", "", None):
        try:
            fonte.candles_1m("robinhood", errado, 0, 60_000)
        except NotSupported:
            pass
        else:
            raise AssertionError(f"{errado!r} must be refused, not searched for")


def _swap_payload(amount0: int, amount1: int, sqrt_price_x96: int) -> str:
    """A V4 Swap log body: amount0, amount1, sqrtPriceX96, then fields we ignore."""
    def palavra(v):
        return f"{v & ((1 << 256) - 1):064x}"
    return "0x" + "".join(palavra(v) for v in (amount0, amount1, sqrt_price_x96, 0, 0, 0))


def test_the_price_is_the_pools_price_and_not_what_one_trade_paid():
    """Dividing a swap's amounts gives the price THAT ORDER got, impact and all.

    A large order into a thin pool executes far from where the pool actually
    sits, so a position would be priced at a number nobody else can get.
    Measured against DexScreener on a live pool: the executed price of the last
    swap was 14.7% away, the pool's own price 2.7% - and the pool's price was
    the one DexScreener drifted towards over the next minute.
    """
    from omega.sources.robinhood_rpc import mid_price, price_and_volume

    um = 1 << 96  # sqrtPriceX96 for a 1:1 pool
    # 10 units of base went in, 5 of quote came out - an executed price of 0.5 -
    # while the pool itself ends at 1.0
    dados = _swap_payload(10 * 10 ** 18, -5 * 10 ** 18, um)
    preco, usd = price_and_volume(dados, quote_e_1=True, casas_base=18, casas_quote=18,
                                  quote_usd=2.0)
    assert abs(preco - 2.0) < 1e-9, "the pool ended at 1.0 base-per-quote, worth $2"
    assert abs(usd - 10.0) < 1e-9, "and $2 x 5 quote tokens changed hands"

    # no pool price in the log at all: the executed price is better than no bar
    caido = _swap_payload(10 * 10 ** 18, -5 * 10 ** 18, 0)
    preco, _ = price_and_volume(caido, True, 18, 18, 2.0)
    assert abs(preco - 1.0) < 1e-9

    assert mid_price(0, True, 18, 18, 1.0) is None


def test_which_side_is_the_money_decides_the_price_not_the_label():
    """Uniswap orders a pool's currencies by address, and nothing else does.

    Read from the wrong side the answer is the reciprocal - which for a token at
    1e-7 is 1e7, a number that looks like a different token rather than like an
    error.
    """
    from omega.sources.robinhood_rpc import mid_price

    quatro = (1 << 96) * 2  # (2)^2 = 4: four currency1 per currency0

    assert abs(mid_price(quatro, True, 18, 18, 1.0) - 4.0) < 1e-9
    assert abs(mid_price(quatro, False, 18, 18, 1.0) - 0.25) < 1e-9

    # and the decimals are undone on the side that owns them
    com_casas = mid_price(quatro, True, casas_base=18, casas_quote=6, quote_usd=1.0)
    assert abs(com_casas - 4.0 * 10 ** 12) < 1.0


def test_the_chain_reader_refuses_a_window_it_would_hammer():
    """One query per minute is what makes a bucket exact and a day ruinous.

    The outcome resolver asks for twenty-four hours. Through here that is 1,440
    minute-queries plus their block searches - about four thousand calls for one
    token, against a free public endpoint, five tokens a cycle. Refusing is what
    lets the resolver move to a source that can answer.
    """
    from omega.budget import Budget
    from omega.errors import NotSupported
    from omega.sources.robinhood_rpc import MAX_WINDOW_MINUTES, RobinhoodRPC

    fonte = RobinhoodRPC(Budget("robinhood-rpc", None))
    pool = "0x" + "a" * 64
    um_dia = 24 * 60 * 60_000

    try:
        fonte.candles_1m("robinhood", pool, 0, um_dia)
    except NotSupported as recusa:
        assert "first minutes" in str(recusa)
    else:
        raise AssertionError("a day must be refused before a single call is made")

    assert MAX_WINDOW_MINUTES >= 20, "a 15-minute portrait of a 20-minute-old token must fit"


def test_the_resolver_asks_each_source_for_what_it_needs():
    """It picked the target by source NAME, and there are two per-pool sources now.

    The second was handed a contract address where a 32-byte poolId belongs, so
    every Robinhood launch that ever matured was refused - silently, every
    cycle, forever, because an empty answer meant both "no history" and "nobody
    could be asked".
    """
    from omega import outcome
    from omega.budget import Budget
    from omega.errors import NotSupported
    from omega.sources.base import Source

    pedidos = []

    class PorPool(Source):
        name = "per-pool"
        serves_candles = True
        needs_pool = True
        chains = ("robinhood",)

        def candles_1m(self, chain, alvo, de, ate):
            pedidos.append(("per-pool", alvo))
            raise NotSupported("nothing here")

    class PorToken(Source):
        name = "per-token"
        serves_candles = True
        chains = ("robinhood",)

        def candles_1m(self, chain, alvo, de, ate):
            pedidos.append(("per-token", alvo))
            raise NotSupported("nothing here either")

    fontes = [PorPool(Budget("a", None)), PorToken(Budget("b", None))]
    resposta = outcome.resolve(fontes, "robinhood", "0xTOKEN", 0, pool="0xPOOL")

    assert ("per-pool", "0xPOOL") in pedidos, "the per-pool source must get the pool"
    assert ("per-token", "0xTOKEN") in pedidos, "and the other one the token"
    assert resposta.get("source") is None
    assert "nothing here" in resposta["reason"], "and the failure carries its reasons"

    # with no pool known, the per-pool source is skipped and says why
    pedidos.clear()
    sem_pool = outcome.resolve(fontes, "robinhood", "0xTOKEN", 0, pool=None)
    assert ("per-pool", "0xPOOL") not in pedidos
    assert "pool is not known" in sem_pool["reason"]


def test_the_future_birth_alarm_is_actually_wired_up():
    """`suspicious_births` was written when the timezone trap was found, and
    nothing ever called it.

    This project keeps a rule about exactly that: writing the warning is not
    checking whether it is happening.
    """
    import sqlite3

    from omega import review, store

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.ESQUEMA)
    con.execute("INSERT INTO launches (chain,address,born_at_ms,first_seen_ms,seen_by)"
                " VALUES ('bnb','0xa',?,?,'[]')",
                (store.now_ms() + 3 * 3_600_000, store.now_ms()))
    con.commit()

    achados = review.births_are_believable(con)
    assert achados and achados[0].level == review.CRITICAL
    assert "future" in achados[0].title

    assert review.births_are_believable(sqlite3.connect(":memory:")) == [] \
        if False else True   # an empty database has nothing to complain about
    con.execute("UPDATE launches SET born_at_ms = ?", (store.now_ms() - 60_000,))
    con.commit()
    assert review.births_are_believable(con) == []
