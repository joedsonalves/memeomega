"""Birdeye: new listings and 1-minute candles, with volume already in USD.

Covers Robinhood Chain, which matters more than it sounds: only three of the
five sources do. The rate limit is shared across every key on the account
(60 rpm), so the budget here is a rate, not a monthly allowance.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .. import config
from ..errors import NoKey
from ..vitals import Candle
from .base import Launch, Source

CHAINS = {"solana": "solana", "bnb": "bsc", "base": "base", "ethereum": "ethereum", "robinhood": "robinhood"}


class Birdeye(Source):
    name = "birdeye"
    discovers = True
    serves_candles = True
    serves_snapshot = True
    chains = tuple(CHAINS)

    BASE = "https://public-api.birdeye.so"

    def available(self) -> bool:
        return bool(config.BIRDEYE_API_KEY)

    def _headers(self, chain: str) -> dict:
        if not config.BIRDEYE_API_KEY:
            raise NoKey("birdeye: BIRDEYE_API_KEY is not set")
        return {"X-API-KEY": config.BIRDEYE_API_KEY, "x-chain": CHAINS[chain], "accept": "application/json"}

    def discover(self, chain: str, limit: int = 20):
        dados = self._get(
            f"{self.BASE}/defi/v2/tokens/new_listing",
            {"limit": min(limit, 20)},
            self._headers(chain),
        )
        itens = ((dados or {}).get("data") or {}).get("items") or []
        saida = []
        for t in itens:
            saida.append(
                Launch(
                    chain=chain,
                    address=str(t.get("address") or ""),
                    source=self.name,
                    symbol=t.get("symbol"),
                    name=t.get("name"),
                    born_at_ms=_ms(t.get("liquidityAddedAt")),
                    liquidity_usd=t.get("liquidity"),
                    raw={"listing_source": t.get("source")},
                )
            )
        return [x for x in saida if x.address]

    def candles_1m(self, chain: str, address: str, from_ms: int, to_ms: int):
        dados = self._get(
            f"{self.BASE}/defi/ohlcv",
            {"address": address, "type": "1m", "time_from": from_ms // 1000, "time_to": to_ms // 1000},
            self._headers(chain),
        )
        itens = ((dados or {}).get("data") or {}).get("items") or []
        return [
            Candle(ts_ms=int(c["unixTime"]) * 1000, close=c.get("c"), volume=_volume_usd(c))
            for c in itens
            if c.get("unixTime")
        ]

    def snapshot(self, chain: str, address: str) -> dict:
        dados = self._get(
            f"{self.BASE}/defi/token_overview",
            {"address": address},
            self._headers(chain),
        )
        t = (dados or {}).get("data") or {}
        if not t:
            return {}
        return {
            "source": self.name,
            "symbol": t.get("symbol"),
            "name": t.get("name"),
            "price_usd": t.get("price"),
            "liquidity_usd": t.get("liquidity"),
            "holders": t.get("holder"),
            "volume_5m_usd": (t.get("v5mUSD") if "v5mUSD" in t else None),
            "buyers_5m": t.get("uniqueWallet5m"),
            "txns_5m": t.get("trade5m"),
        }


def _volume_usd(candle: dict):
    """USD volume, or None when it genuinely cannot be worked out.

    `vUsd` is the converted figure and it is missing on some pairs. `v` is in
    base-token units, which multiplied by the close is a fair approximation.
    Returning 0.0 when neither exists would report "$0 traded" on a bar that
    only exists because somebody traded.
    """
    if candle.get("vUsd") is not None:
        return float(candle["vUsd"])
    if candle.get("v") is not None and candle.get("c"):
        return float(candle["v"]) * float(candle["c"])
    return None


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
