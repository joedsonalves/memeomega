"""Codex: the only source that filters by 5-minute volume SERVER-SIDE.

That single feature is why it leads the discovery order. Everywhere else the
loop is "fetch fifty launches, then spend a call measuring each one"; here the
provider is asked directly for the launches that already show signs of life, so
one request replaces dozens and the quota lasts.

Measured caveat: deep history is thin. Bars for a token born five days ago came
back empty on Robinhood Chain, while a token born seconds ago answered fine. It
is a live instrument, not an archive.
"""

from __future__ import annotations

from .. import config
from ..errors import NoKey
from ..vitals import Candle
from .base import Launch, Source

NETWORKS = {"robinhood": 4663, "solana": 1399811149, "bnb": 56, "base": 8453, "polygon": 137, "ethereum": 1}


class Codex(Source):
    name = "codex"
    discovers = True
    serves_candles = True
    serves_snapshot = True
    chains = tuple(NETWORKS)

    URL = "https://graph.codex.io/graphql"

    def available(self) -> bool:
        return bool(config.CODEX_API_KEY)

    def _headers(self) -> dict:
        if not config.CODEX_API_KEY:
            raise NoKey("codex: CODEX_API_KEY is not set")
        return {"Authorization": config.CODEX_API_KEY}

    def _graphql(self, query: str, variables: dict = None, credits: int = 1) -> dict:
        resposta = self._post(self.URL, {"query": query, "variables": variables or {}}, self._headers(), credits)
        if "errors" in resposta:
            raise RuntimeError(f"codex: {resposta['errors']}")
        return resposta.get("data") or {}

    def discover(self, chain: str, limit: int = 30, min_volume_5m: float = 0.0):
        filtros = {"network": [NETWORKS[chain]]}
        if min_volume_5m > 0:
            filtros["volume5m"] = {"gt": min_volume_5m}
        dados = self._graphql(
            """
            query($filters: TokenFilters!, $limit: Int!) {
              filterTokens(filters: $filters,
                           rankings: { attribute: createdAt, direction: DESC },
                           limit: $limit) {
                results {
                  token { address symbol name createdAt }
                  createdAt volume5m txnCount5m liquidity buyCount5m
                }
              }
            }
            """,
            {"filters": filtros, "limit": limit},
        )
        saida = []
        for x in (dados.get("filterTokens") or {}).get("results") or []:
            t = x.get("token") or {}
            nascido = x.get("createdAt") or t.get("createdAt")
            saida.append(
                Launch(
                    chain=chain,
                    address=str(t.get("address") or ""),
                    source=self.name,
                    symbol=t.get("symbol"),
                    name=t.get("name"),
                    born_at_ms=int(nascido) * 1000 if nascido else None,
                    liquidity_usd=_float(x.get("liquidity")),
                    volume_5m_usd=_float(x.get("volume5m")),
                    buyers_5m=_int(x.get("buyCount5m")),
                    txns_5m=_int(x.get("txnCount5m")),
                )
            )
        return [x for x in saida if x.address]

    def candles_1m(self, chain: str, address: str, from_ms: int, to_ms: int):
        dados = self._graphql(
            """
            query($symbol: String!, $from: Int!, $to: Int!) {
              getBars(symbol: $symbol, from: $from, to: $to, resolution: "1",
                      removeEmptyBars: true, currencyCode: "USD") { t c volume }
            }
            """,
            {"symbol": f"{address}:{NETWORKS[chain]}", "from": from_ms // 1000, "to": to_ms // 1000},
        )
        barras = dados.get("getBars") or {}
        tempos = barras.get("t") or []
        return [
            Candle(ts_ms=int(tempos[i]) * 1000, close=_float((barras.get("c") or [])[i]), volume=_float((barras.get("volume") or [])[i]) or 0.0)
            for i in range(len(tempos))
        ]

    def snapshot(self, chain: str, address: str) -> dict:
        dados = self._graphql(
            """
            query($filters: TokenFilters!) {
              filterTokens(filters: $filters, limit: 1) {
                results { token { address symbol name createdAt }
                          priceUSD liquidity volume5m txnCount5m holders }
              }
            }
            """,
            {"filters": {"network": [NETWORKS[chain]], "tokenAddress": address}},
        )
        res = (dados.get("filterTokens") or {}).get("results") or []
        if not res:
            return {}
        x = res[0]
        t = x.get("token") or {}
        return {
            "source": self.name,
            "symbol": t.get("symbol"),
            "name": t.get("name"),
            "born_at_ms": int(t["createdAt"]) * 1000 if t.get("createdAt") else None,
            "price_usd": _float(x.get("priceUSD")),
            "liquidity_usd": _float(x.get("liquidity")),
            "holders": _int(x.get("holders")),
            "volume_5m_usd": _float(x.get("volume5m")),
            "txns_5m": _int(x.get("txnCount5m")),
        }


def _float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _int(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None
