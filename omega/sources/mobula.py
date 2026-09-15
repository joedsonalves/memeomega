"""Mobula: launch feed (Pulse), 1-minute candles and the behavioural snapshot.

The only source here that reports bundler, insider and dev concentration in a
single call. Measured caveat kept in code because it cost a whole study: the
`from` parameter of the OHLCV endpoint is IGNORED unless `to` travels with it -
the API then answers with the most recent candles as if nothing was asked, so a
"since launch" window silently becomes "the last few minutes".
"""

from __future__ import annotations

from .. import config
from ..errors import NoKey
from ..vitals import Candle
from .base import Launch, Source

CHAIN_IDS = {
    "robinhood": "evm:4663",
    "solana": "solana:solana",
    "bnb": "evm:56",
    "base": "evm:8453",
    "polygon": "evm:137",
    "ethereum": "evm:1",
}


class Mobula(Source):
    name = "mobula"
    discovers = True
    serves_candles = True
    serves_snapshot = True
    chains = tuple(CHAIN_IDS)

    BASE = "https://api.mobula.io"

    def available(self) -> bool:
        return bool(config.MOBULA_API_KEY)

    def _headers(self) -> dict:
        if not config.MOBULA_API_KEY:
            raise NoKey("mobula: MOBULA_API_KEY is not set")
        return {"Authorization": config.MOBULA_API_KEY}

    def discover(self, chain: str, limit: int = 30):
        dados = self._get(
            f"{self.BASE}/api/2/pulse",
            {"assetMode": "false", "chainId": CHAIN_IDS[chain], "model": "default"},
            self._headers(),
            credits=5,
        )
        saida = []
        for secao in ("new", "bonding"):
            itens = ((dados or {}).get(secao) or {}).get("data") or []
            for t in itens[:limit]:
                nascimento = t.get("created_at") or t.get("createdAt")
                saida.append(
                    Launch(
                        chain=chain,
                        address=str(t.get("address") or ""),
                        source=self.name,
                        symbol=t.get("symbol"),
                        name=t.get("name"),
                        born_at_ms=_iso_ms(nascimento),
                        liquidity_usd=t.get("liquidity"),
                        volume_5m_usd=t.get("volume_5min"),
                        buyers_5m=t.get("buyers_5min"),
                        txns_5m=t.get("buys_5min"),
                        raw={"bundlers_pct": t.get("bundlersHoldings"), "dev_pct": t.get("devHoldings")},
                    )
                )
        return [x for x in saida if x.address]

    def candles_1m(self, chain: str, address: str, from_ms: int, to_ms: int):
        dados = self._get(
            f"{self.BASE}/api/2/token/ohlcv-history",
            {
                "address": address,
                "chainId": CHAIN_IDS[chain],
                "period": "1m",
                "usd": "true",
                "amount": max(10, (to_ms - from_ms) // 60_000 + 5),
                "from": from_ms,
                "to": to_ms,  # never send `from` alone - see the module docstring
            },
            self._headers(),
            credits=5,
        )
        itens = (dados or {}).get("data") or []
        return [
            Candle(ts_ms=int(c.get("t", c.get("time"))), close=c.get("c", c.get("close")), volume=c.get("v", c.get("volume")) or 0.0)
            for c in itens
            if c.get("t", c.get("time")) is not None
        ]

    def snapshot(self, chain: str, address: str) -> dict:
        dados = self._get(
            f"{self.BASE}/api/2/token/details",
            {"chainId": CHAIN_IDS[chain], "address": address},
            self._headers(),
            credits=1,
        )
        t = (dados or {}).get("data") or {}
        if not t:
            return {}
        return {
            "source": self.name,
            "symbol": t.get("symbol"),
            "name": t.get("name"),
            "born_at_ms": _iso_ms(t.get("createdAt") or t.get("created_at")),
            "price_usd": t.get("priceUSD"),
            "liquidity_usd": t.get("liquidityUSD"),
            "holders": t.get("holdersCount"),
            "top10_pct": t.get("top10HoldingsPercentage"),
            "bundlers_pct": t.get("bundlersHoldingsPercentage"),
            "insiders_pct": t.get("insidersHoldingsPercentage"),
            "dev_pct": t.get("devHoldingsPercentage"),
            "launchpad": (t.get("sourceMetadata") or {}).get("name") or t.get("source"),
        }


def _iso_ms(texto):
    """Same rule as every other source: no timezone means UTC, never local."""
    if not texto:
        return None
    from datetime import datetime, timezone

    try:
        quando = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return int(quando.timestamp() * 1000)
