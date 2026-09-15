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

    def snapshot(self, chain: str, address: str) -> dict:
        dados = self._get(f"{self.BASE}/latest/dex/tokens/{address}")
        pares = [p for p in (dados.get("pairs") or []) if p.get("chainId") == CHAINS[chain]]
        if not pares:
            return {}
        # the pair with the most liquidity is the one that describes the token
        par = max(pares, key=lambda p: float(((p.get("liquidity") or {}).get("usd")) or 0))
        txns = (par.get("txns") or {}).get("m5") or {}
        return {
            "source": self.name,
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
