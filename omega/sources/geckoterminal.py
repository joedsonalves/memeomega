"""GeckoTerminal: new pools and 1-minute candles with no key at all.

The safety net. It asks for nothing and answers anyway, which makes it the
source that still works on the day every quota is gone. Two limits worth
knowing: it does not cover Robinhood Chain, and its candles are per POOL, so a
token is only measurable here when the pool address is known - which discovery
provides.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ..vitals import Candle
from .base import Launch, Source

NETWORKS = {"solana": "solana", "bnb": "bsc", "base": "base", "polygon": "polygon_pos", "ethereum": "eth"}


class GeckoTerminal(Source):
    # its candles are per pool, and the pool is not the token
    name = "geckoterminal"
    discovers = True
    serves_candles = True
    needs_pool = True
    chains = tuple(NETWORKS)

    BASE = "https://api.geckoterminal.com/api/v2"

    def discover(self, chain: str, limit: int = 20):
        dados = self._get(f"{self.BASE}/networks/{NETWORKS[chain]}/new_pools", {"page": 1})
        saida = []
        for p in (dados.get("data") or [])[:limit]:
            atributos = p.get("attributes") or {}
            token_id = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id", "")
            endereco = token_id.split("_", 1)[1] if "_" in token_id else ""
            saida.append(
                Launch(
                    chain=chain,
                    address=endereco,
                    source=self.name,
                    symbol=(atributos.get("name") or "").split(" / ")[0] or None,
                    born_at_ms=_ms(atributos.get("pool_created_at")),
                    liquidity_usd=_float(atributos.get("reserve_in_usd")),
                    volume_5m_usd=_float(((atributos.get("volume_usd") or {}).get("m5"))),
                    raw={"pool": atributos.get("address")},
                )
            )
        return [x for x in saida if x.address]

    def candles_1m(self, chain: str, address: str, from_ms: int, to_ms: int):
        """`address` here must be the POOL address - see the module docstring."""
        dados = self._get(
            f"{self.BASE}/networks/{NETWORKS[chain]}/pools/{address}/ohlcv/minute",
            {"aggregate": 1, "limit": 100, "before_timestamp": to_ms // 1000},
        )
        lista = (((dados.get("data") or {}).get("attributes") or {}).get("ohlcv_list")) or []
        velas = []
        for linha in lista:
            ts = int(linha[0]) * 1000
            if from_ms <= ts <= to_ms:
                velas.append(Candle(ts_ms=ts, close=_float(linha[4]), volume=_float(linha[5])))
        return velas


def _ms(texto):
    """Milliseconds from an ISO timestamp, treating a MISSING timezone as UTC.

    Birdeye answers `2026-09-15T15:53:03` with no offset. Python then reads it
    as local time, and on a UTC-3 machine every launch was born three hours in
    the future - which made the measurement window land in a time that had not
    happened yet, and every portrait come back empty. A provider that omits the
    timezone is not granting permission to assume the machine's own.
    """
    if not texto:
        return None
    try:
        quando = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return int(quando.timestamp() * 1000)
    try:
        return int(datetime.fromisoformat(str(texto).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None
