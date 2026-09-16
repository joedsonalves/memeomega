"""DexScreener: no key, covers Robinhood Chain, and counts buys and sells.

It serves no candles, so it cannot produce the first-minutes portrait. What it
does give is the cheapest live sign of life there is - `txns.m5.buys` against
`txns.m5.sells` - on every chain this project cares about, without spending a
single credit anywhere. That makes it the cross-check when the paid sources
disagree, and the last one standing when they are exhausted.
"""

from __future__ import annotations

from .base import Source

CHAINS = {"robinhood": "robinhood", "solana": "solana", "bnb": "bsc", "base": "base", "ethereum": "ethereum"}


class DexScreener(Source):
    name = "dexscreener"
    serves_snapshot = True
    chains = tuple(CHAINS)

    BASE = "https://api.dexscreener.com"

    #: The token endpoint takes several contracts at once, comma separated, for
    #: one request and one rate-limit slot. That is the difference between
    #: pricing every open position in half a second and walking the list one
    #: paced call at a time.
    BATCH = 30

    def snapshot(self, chain: str, address: str) -> dict:
        dados = self._get(f"{self.BASE}/latest/dex/tokens/{address}")
        return self._best(chain, dados.get("pairs") or [])

    def snapshots(self, chain: str, addresses) -> dict:
        """Several tokens in ONE request, keyed by lowercase address.

        Anything the API does not know about is simply absent from the result -
        a missing key means no answer, never an empty reading.
        """
        saida = {}
        enderecos = [a for a in addresses if a]
        for inicio in range(0, len(enderecos), self.BATCH):
            lote = enderecos[inicio:inicio + self.BATCH]
            dados = self._get(f"{self.BASE}/latest/dex/tokens/{','.join(lote)}")
            pares = dados.get("pairs") or []
            for endereco in lote:
                # matched case-insensitively ON PURPOSE: this is the one place
                # that must still find a token stored under the old mangled
                # spelling, and the key it returns is the address the API gave.
                alvo = endereco.lower()
                meus = [p for p in pares
                        if ((p.get("baseToken") or {}).get("address") or "").lower() == alvo]
                instantaneo = self._best(chain, meus)
                if instantaneo:
                    saida[endereco] = instantaneo
        return saida

    def _best(self, chain: str, pares: list) -> dict:
        """The pair with the most liquidity is the one that describes the token."""
        pares = [p for p in pares if p.get("chainId") == CHAINS[chain]]
        if not pares:
            return {}
        par = max(pares, key=lambda p: float(((p.get("liquidity") or {}).get("usd")) or 0))
        txns = (par.get("txns") or {}).get("m5") or {}
        return {
            "source": self.name,
            # The pool is what a per-pool source needs and what reading the
            # chain directly needs, and this is the only place it reliably
            # appears. On Uniswap V4 it is a 32-byte poolId, not an address.
            "pool": par.get("pairAddress"),
            "symbol": (par.get("baseToken") or {}).get("symbol"),
            "name": (par.get("baseToken") or {}).get("name"),
            "born_at_ms": par.get("pairCreatedAt"),
            "price_usd": _float(par.get("priceUsd")),
            "liquidity_usd": _float((par.get("liquidity") or {}).get("usd")),
            "volume_5m_usd": _float((par.get("volume") or {}).get("m5")),
            "buys_5m": txns.get("buys"),
            "sells_5m": txns.get("sells"),
            "txns_5m": (txns.get("buys") or 0) + (txns.get("sells") or 0),
            "pairs_seen": len(pares),
        }


def _float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None
