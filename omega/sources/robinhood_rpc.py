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
DEX_PAIR = "https://api.dexscreener.com/latest/dex/pairs/robinhood/"


def _signed(palavra: int) -> int:
    """Two's complement, as the ABI writes a negative amount."""
    return palavra - (1 << 256) if palavra >= (1 << 255) else palavra


def _word(dados: str, i: int) -> int:
    return _signed(int(dados[2 + i * 64:2 + (i + 1) * 64] or "0", 16))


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

        par = self._pair(pool)
        preco_usd = float(par.get("priceUsd") or 0)
        preco_nativo = float(par.get("priceNative") or 0)
        if not preco_usd or not preco_nativo:
            raise SourceError(f"{self.name}: the pool has no reference price yet")
        quote_usd = preco_usd / preco_nativo

        base = (par.get("baseToken") or {}).get("address") or ""
        quote = (par.get("quoteToken") or {}).get("address") or ""
        # Uniswap V4 orders a pool's currencies by address, so which of amount0
        # and amount1 is the money is decided by that comparison and never by
        # which token the dashboard calls "base".
        quote_e_1 = quote.lower() > base.lower()
        casas_base = self._decimals(base)
        casas_quote = self._decimals(quote)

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
                vela = self._candle(balde, registros, quote_e_1, casas_base, casas_quote, quote_usd)
                if vela is not None:
                    velas.append(vela)
            bloco_inicio = bloco_fim
            balde += MINUTE
        return velas

    def _por_minuto(self) -> int:
        return max(1, int(60 / BLOCK_SECONDS))

    def _candle(self, balde, registros, quote_e_1, casas_base, casas_quote, quote_usd):
        """A minute of swaps, added up. No swaps means NO BAR, never a zero.

        The difference decides whether a silent minute is silence or a gap in
        the reading - see [[traps/An unreported number is not zero]].
        """
        volume = 0.0
        fechamento = None
        ultimo_bloco = -1
        for registro in registros:
            a0, a1 = decode_swap(registro["data"])
            quantidade_quote = abs(a1 if quote_e_1 else a0) / (10 ** casas_quote)
            quantidade_base = abs(a0 if quote_e_1 else a1) / (10 ** casas_base)
            if not quantidade_base or not quantidade_quote:
                continue
            usd = quantidade_quote * quote_usd
            volume += usd
            bloco = int(registro["blockNumber"], 16)
            if bloco >= ultimo_bloco:
                ultimo_bloco = bloco
                fechamento = usd / quantidade_base
        if fechamento is None:
            return None
        return Candle(ts_ms=balde, close=fechamento, volume=volume)

    def _logs(self, pool: str, de: int, ate: int, profundidade: int = 0) -> list:
        """Swaps for one pool over a block range, split in half when refused.

        The refusal is a size limit, not an outage - "logs matched by query
        exceeds limit" - so the answer is a smaller question, not a different
        source. Six thousand swaps in five minutes is normal here.
        """
        try:
            return self._call("eth_getLogs", [{
                "fromBlock": hex(de), "toBlock": hex(ate),
                "address": POOL_MANAGER, "topics": [SWAP_TOPIC, pool],
            }]) or []
        except SourceError:
            if ate <= de or profundidade >= 5:
                raise
            meio = (de + ate) // 2
            return (self._logs(pool, de, meio, profundidade + 1)
                    + self._logs(pool, meio + 1, ate, profundidade + 1))
