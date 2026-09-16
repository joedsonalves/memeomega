"""Robinhood Chain, read from the chain instead of from a vendor.

Every provider that serves 1-minute candles on this chain is rationed. Codex is
paced to fourteen portraits an hour, Birdeye's free plan is 30,000 compute units
a month and spent them in a day, GeckoTerminal does not reach the chain at all.
The venue this project was built around was the one it could not measure - and
no amount of ordering or backing off fixes a quota.

So this source asks nobody. Robinhood Chain is an Arbitrum Orbit chain with
**five public RPC endpoints**, no key, and the swaps are right there in the
logs. Reading them gives something no provider offers: minute buckets anchored
on the contract's own birth, rather than a rolling window that happens to be
five minutes wide when it is asked.

## What had to be learned first

* The DEX is **Uniswap V4**, which has no pair contracts. Every pool lives
  inside one singleton, so a "pair address" here is a 64-hex `poolId` and not an
  address at all - filtering logs by `address` finds nothing, and filtering by
  `topics[1] = poolId` finds everything. That single fact is the whole file.
* Blocks are ~0.101s, so five minutes is roughly 3,000 blocks and one query
  covering a fifteen-minute portrait returns a few thousand swaps in about a
  second.
* The quote asset is not WETH. It is whatever the pool was opened against, so
  the conversion to dollars has to come from the pair, not from an assumption.

## What it trusts, and what it does not

Amounts, prices and timing come from the chain. **The dollar is borrowed**: the
quote token's USD price comes from DexScreener's view of the same pool, because
a chain cannot tell you what a dollar is. That is one free call per portrait,
recorded here rather than hidden: if that price is wrong, the volume is wrong by
the same factor, and the shape of the portrait - which minutes traded, which
were silent, how far the price moved - is unaffected.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .. import config
from ..errors import NotSupported, SourceError
from ..vitals import Candle
from .base import Source

CHAIN_ID = 4663
# Published for chain 4663. Ordered by how they behaved when asked: the first
# one refused eth_getLogs, which is exactly why there is more than one.
RPCS = (
    "https://rpc.mainnet.chain.robinhood.com",
    "https://robinhood-rpc.publicnode.com",
    "https://rpc.arrowrpc.com",
    "https://rpc.ordofi.network",
)

#: Uniswap V4 keeps every pool in one contract, and this is it on this chain.
#: Confirmed by asking: 5,773 of the 8,014 events carrying one poolId in fifteen
#: minutes were emitted from here.
POOL_MANAGER = "0x8366a39cc670b4001a1121b8f6a443a643e40951"
#: keccak("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)")
SWAP_TOPIC = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"

#: Measured over a thousand blocks. Used only to guess where to start looking;
#: every boundary is then confirmed against the real timestamps.
BLOCK_SECONDS = 0.101
MINUTE = 60_000
#: How far back the chain-wide feed looks. Measured: 600 blocks is about a
#: minute and carried 2,078 swaps across 360 pools in one 0.71s request - the
#: whole chain's trading, for the price of a single call.
FEED_BLOCKS = 600
#: One query per minute is what makes a bucket exact, and it is also what makes
#: a long window ruinous: the outcome resolver asks for TWENTY-FOUR HOURS, which
#: through here would be 1,440 minute-queries plus their block searches - some
#: four thousand calls for one token, against a public endpoint, five tokens a
#: cycle. This source is a first-minutes instrument and now says so out loud
#: instead of trying and taking all night.
MAX_WINDOW_MINUTES = 40
#: A pool's decimals never change; what the quote token is WORTH does, slowly.
#: Re-asked at most this often.
REFERENCE_TTL_MS = 5 * MINUTE
DEX_PAIR = "https://api.dexscreener.com/latest/dex/pairs/robinhood/"


def _signed(palavra: int) -> int:
    """Two's complement, as the ABI writes a negative amount."""
    return palavra - (1 << 256) if palavra >= (1 << 255) else palavra


def _word(dados: str, i: int) -> int:
    return _signed(int(dados[2 + i * 64:2 + (i + 1) * 64] or "0", 16))


def price_and_volume(dados: str, quote_e_1: bool, casas_base: int, casas_quote: int,
                     quote_usd: float):
    """One swap, in dollars: (price of the pool after it, value traded).

    A function of its arguments and nothing else, because this is the piece
    where a units mistake would be invisible and total - decimals applied to the
    wrong side, or quote and base swapped, still produces a number.

    The price is read from `sqrtPriceX96`, which is where the POOL ended up, not
    from dividing one swap's amounts by each other. Those are different numbers:
    dividing the amounts gives the price that trade executed at, impact and all,
    so a single large order into a thin pool reports a price nobody else can
    get. Measured against DexScreener on a live pool, the executed price of the
    last swap was 14.7% away and the pool's own price was within 1%.
    """
    a0, a1 = decode_swap(dados)
    quantidade_quote = abs(a1 if quote_e_1 else a0) / (10 ** casas_quote)
    quantidade_base = abs(a0 if quote_e_1 else a1) / (10 ** casas_base)
    if not quantidade_base or not quantidade_quote:
        return None
    usd = quantidade_quote * quote_usd
    preco = mid_price(_word_unsigned(dados, 2), quote_e_1, casas_base, casas_quote, quote_usd)
    if preco is None:
        # no usable pool price: fall back to what the trade itself paid, and it
        # is better than nothing only because the alternative is no bar at all
        preco = usd / quantidade_base
    return preco, usd


def mid_price(sqrt_price_x96: int, quote_e_1: bool, casas_base: int, casas_quote: int,
              quote_usd: float):
    """The pool's own price in dollars, from the square root Uniswap stores.

    (sqrtPriceX96 / 2^96)^2 is currency1 per currency0 in raw units. Which of
    those is the token and which is the money depends on the address ordering
    that built the pool, and the decimals have to be undone on the right side -
    get either wrong and the answer is off by a power of ten, which on a
    memecoin priced at 1e-7 looks entirely plausible.
    """
    if not sqrt_price_x96:
        return None
    casas0, casas1 = (casas_base, casas_quote) if quote_e_1 else (casas_quote, casas_base)
    bruto = (sqrt_price_x96 / (1 << 96)) ** 2          # currency1 per currency0, raw
    if not bruto:
        return None
    um_por_zero = bruto * (10 ** casas0) / (10 ** casas1)
    em_quote = um_por_zero if quote_e_1 else 1 / um_por_zero
    return em_quote * quote_usd


def _word_unsigned(dados: str, i: int) -> int:
    return int(dados[2 + i * 64:2 + (i + 1) * 64] or "0", 16)


def decode_swap(dados: str) -> tuple[int, int]:
    """(amount0, amount1) from a V4 Swap, signed, from the POOL's side.

    Negative is what the pool paid out. Both directions are volume, so the sign
    is dropped when counting - but it is decoded correctly first, because a
    two's complement number read as unsigned is a number near 2^256 and would
    have produced a plausible, gigantic, wrong answer.
    """
    return _word(dados, 0), _word(dados, 1)


class RobinhoodRPC(Source):
    name = "robinhood-rpc"
    serves_candles = True
    needs_pool = True
    chains = ("robinhood",)

    def __init__(self, budget):
        super().__init__(budget)
        self._rpc = list(RPCS)
        self._decimais: dict[str, int] = {}
        self._pares: dict[str, dict] = {}
        self._referencias: dict[str, dict] = {}

    def available(self) -> bool:
        return True

    # --- plumbing ---------------------------------------------------------
    def _call(self, metodo: str, params: list):
        """One JSON-RPC call, trying each endpoint before giving up.

        A public endpoint refusing one method is not the chain being
        unreachable: the first RPC in the list answers `eth_blockNumber` and
        refuses `eth_getLogs` with HTTP 403.
        """
        corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}).encode()
        recusas = []
        for url in list(self._rpc):
            self.budget.spend()
            pedido = urllib.request.Request(
                url, data=corpo,
                headers={"User-Agent": "MemeOmega/1.0", "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(pedido, timeout=30) as resposta:
                    dados = json.loads(resposta.read().decode("utf-8"))
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as erro:
                recusas.append(f"{url}: {type(erro).__name__}")
                continue
            if "error" in dados:
                recusas.append(f"{url}: {str(dados['error'])[:60]}")
                continue
            if dados.get("result") is None:
                # An endpoint a few blocks behind the head answers `null` rather
                # than refusing. Taken at face value that is "this block has no
                # timestamp", which is the sort of empty answer this project
                # treats as a failure and not as data.
                recusas.append(f"{url}: answered null")
                continue
            # the endpoint that answered goes to the front for the next call
            self._rpc.remove(url)
            self._rpc.insert(0, url)
            return dados.get("result")
        raise SourceError(f"{self.name}: no endpoint served {metodo} ({'; '.join(recusas)})")

    def _block_number(self) -> int:
        return int(self._call("eth_blockNumber", []), 16)

    def _timestamp_of(self, bloco: int) -> int:
        cabecalho = self._call("eth_getBlockByNumber", [hex(bloco), False])
        return int(cabecalho["timestamp"], 16) * 1000

    def _block_at(self, quando_ms: int, ultimo: int, ultimo_ms: int, palpite: int | None = None) -> int:
        """The first block at or after a moment, found by walking towards it.

        The block time is only a guess about where to start; every step checks
        the real timestamp. Estimating the whole thing is how a measurement ends
        up describing minutes that are not the ones it claims.
        """
        if palpite is None:
            palpite = max(1, ultimo - int((ultimo_ms - quando_ms) / 1000 / BLOCK_SECONDS))
        for _ in range(8):
            palpite = max(1, min(palpite, ultimo))
            visto = self._timestamp_of(palpite)
            desvio = (quando_ms - visto) / 1000
            if abs(desvio) <= 1.0:
                break
            palpite += int(desvio / BLOCK_SECONDS)
        return max(1, min(palpite, ultimo))

    def _reference(self, pool: str) -> dict:
        """What it takes to turn a swap into dollars, worked out once per pool.

        The chain says how much of each token moved. It cannot say what that is
        worth, so the quote token's USD price is borrowed from DexScreener's
        view of the same pool - and which of amount0/amount1 IS the quote comes
        from Uniswap V4 ordering its currencies by address, never from which
        token a dashboard chooses to call "base".
        """
        guardado = self._referencias.get(pool)
        if guardado and (time.time() * 1000 - guardado["lido_ms"]) < REFERENCE_TTL_MS:
            return guardado

        par = self._pair(pool)
        preco_usd = float(par.get("priceUsd") or 0)
        preco_nativo = float(par.get("priceNative") or 0)
        if not preco_usd or not preco_nativo:
            raise SourceError(f"{self.name}: the pool has no reference price yet")
        base = (par.get("baseToken") or {}).get("address") or ""
        quote = (par.get("quoteToken") or {}).get("address") or ""
        referencia = {
            "quote_usd": preco_usd / preco_nativo,
            "quote_e_1": quote.lower() > base.lower(),
            "casas_base": self._decimals(base),
            "casas_quote": self._decimals(quote),
            "lido_ms": time.time() * 1000,
        }
        self._referencias[pool] = referencia
        return referencia

    def _pair(self, pool: str) -> dict:
        """The pool as DexScreener sees it - for the dollar, and nothing else."""
        if pool in self._pares:
            return self._pares[pool]
        pedido = urllib.request.Request(DEX_PAIR + pool, headers={"User-Agent": "MemeOmega/1.0"})
        try:
            with urllib.request.urlopen(pedido, timeout=20) as resposta:
                dados = json.loads(resposta.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as erro:
            raise SourceError(f"{self.name}: no reference price for the pool ({type(erro).__name__})")
        pares = dados.get("pairs") or ([dados["pair"]] if dados.get("pair") else [])
        if not pares:
            raise SourceError(f"{self.name}: DexScreener does not know pool {pool[:12]}")
        self._pares[pool] = pares[0]
        return pares[0]

    def _decimals(self, token: str) -> int:
        if token in self._decimais:
            return self._decimais[token]
        try:
            bruto = self._call("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
            casas = int(bruto, 16)
        except (SourceError, TypeError, ValueError):
            casas = 18
        self._decimais[token] = casas
        return casas

    # --- the portrait -----------------------------------------------------
    def candles_1m(self, chain: str, pool: str, from_ms: int, to_ms: int):
        """One query per minute, so a query IS a minute.

        Two of the public endpoints refuse a query that matches too many logs -
        a single token produced 6,077 swaps in five minutes - so the window has
        to be cut up anyway. Cutting it on minute boundaries instead of on an
        arbitrary block count means the bucket is decided by the chain's own
        timestamps, not by interpolating between them: a bar exists because
        swaps happened in that minute, which is what
        [[traps/A minute bar is a bucket]] asks for.
        """
        if chain != "robinhood":
            raise NotSupported(f"{self.name} only reads Robinhood Chain")
        if not pool or len(pool) != 66:
            raise NotSupported(f"{self.name} needs a V4 poolId (32 bytes), got {pool!r}")
        minutos = (to_ms - from_ms) / MINUTE
        if minutos > MAX_WINDOW_MINUTES:
            raise NotSupported(
                f"{self.name} reads one minute per query: {minutos:.0f} minutes would be "
                f"{minutos:.0f} queries. It serves the first minutes, not a day.")

        referencia = self._reference(pool)
        ultimo = self._block_number()
        ultimo_ms = self._timestamp_of(ultimo)
        primeiro_balde = (from_ms // MINUTE) * MINUTE
        fim = min(to_ms, ultimo_ms)

        velas = []
        bloco_inicio = None
        balde = primeiro_balde
        while balde < fim:
            if bloco_inicio is None:
                bloco_inicio = self._block_at(balde, ultimo, ultimo_ms)
            bloco_fim = self._block_at(balde + MINUTE, ultimo, ultimo_ms, palpite=bloco_inicio + self._por_minuto())
            if bloco_fim > bloco_inicio:
                registros = self._logs(pool, bloco_inicio, bloco_fim - 1)
                vela = self._candle(balde, registros, referencia)
                if vela is not None:
                    velas.append(vela)
            bloco_inicio = bloco_fim
            balde += MINUTE
        return velas

    def _por_minuto(self) -> int:
        return max(1, int(60 / BLOCK_SECONDS))

    def _candle(self, balde, registros, referencia):
        """A minute of swaps, added up. No swaps means NO BAR, never a zero.

        The difference decides whether a silent minute is silence or a gap in
        the reading - see [[traps/An unreported number is not zero]].
        """
        volume = 0.0
        fechamento = None
        ultimo_bloco = -1
        for registro in registros:
            lido = price_and_volume(registro["data"], referencia["quote_e_1"],
                                    referencia["casas_base"], referencia["casas_quote"],
                                    referencia["quote_usd"])
            if lido is None:
                continue
            preco, usd = lido
            volume += usd
            bloco = int(registro["blockNumber"], 16)
            if bloco >= ultimo_bloco:
                ultimo_bloco = bloco
                fechamento = preco
        if fechamento is None:
            return None
        return Candle(ts_ms=balde, close=fechamento, volume=volume)

    def prices(self, pools, blocks: int = FEED_BLOCKS) -> dict:
        """Every one of these pools priced by ONE request, from the chain.

        The V4 PoolManager emits every swap on the chain, so asking it WITHOUT a
        pool filter and keeping the ones we hold costs the same single call
        whether there is one position or forty. Measured: 2,078 swaps across 360
        pools in 0.71 seconds.

        A pool with no swap in the window is simply absent from the answer. No
        trade is not a price of zero, and the caller keeps what it already knew.
        """
        alvos = {p.lower() for p in pools if p}
        if not alvos:
            return {}
        topo = self._block_number()
        registros = self._logs(None, max(1, topo - blocks), topo)

        ultimos = {}
        contagem = {}
        for registro in registros:
            topicos = registro.get("topics") or []
            if len(topicos) < 2:
                continue
            pool = topicos[1].lower()
            if pool not in alvos:
                continue
            bloco = int(registro["blockNumber"], 16)
            contagem[pool] = contagem.get(pool, 0) + 1
            if pool not in ultimos or bloco >= ultimos[pool][0]:
                ultimos[pool] = (bloco, registro["data"])

        saida = {}
        for pool, (bloco, dados) in ultimos.items():
            try:
                referencia = self._reference(pool)
            except SourceError:
                continue
            lido = price_and_volume(dados, referencia["quote_e_1"], referencia["casas_base"],
                                    referencia["casas_quote"], referencia["quote_usd"])
            if lido is None:
                continue
            saida[pool] = {"source": self.name, "price_usd": lido[0],
                           "swaps": contagem[pool], "block": bloco}
        return saida

    def _logs(self, pool, de: int, ate: int, profundidade: int = 0) -> list:
        """Swaps for one pool over a block range, split in half when refused.

        The refusal is a size limit, not an outage - "logs matched by query
        exceeds limit" - so the answer is a smaller question, not a different
        source. Six thousand swaps in five minutes is normal here.
        """
        topicos = [SWAP_TOPIC, pool] if pool else [SWAP_TOPIC]
        try:
            return self._call("eth_getLogs", [{
                "fromBlock": hex(de), "toBlock": hex(ate),
                "address": POOL_MANAGER, "topics": topicos,
            }]) or []
        except SourceError:
            if ate <= de or profundidade >= 5:
                raise
            meio = (de + ate) // 2
            return (self._logs(pool, de, meio, profundidade + 1)
                    + self._logs(pool, meio + 1, ate, profundidade + 1))
