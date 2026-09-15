"""What every source is asked for, and what it is allowed to answer.

No source implements all three capabilities, and that is the point: MemeOmega
combines them. A source that cannot answer raises NotSupported rather than
returning something empty that reads like an answer.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from ..budget import Budget
from ..errors import NotSupported, RateLimited
from ..vitals import Candle

UA = "MemeOmega/1.0 (launch research)"


@dataclass
class Launch:
    """A token that was just born, as seen by one source."""

    chain: str
    address: str
    source: str
    symbol: str = None
    name: str = None
    born_at_ms: int = None
    liquidity_usd: float = None
    volume_5m_usd: float = None
    buyers_5m: int = None
    txns_5m: int = None
    raw: dict = field(default_factory=dict)

    @property
    def key(self):
        return (self.chain, self.address.lower())


class Source:
    name = "base"
    # capabilities, declared so the aggregator does not have to guess
    discovers = False
    serves_candles = False
    serves_snapshot = False
    chains = ()

    def __init__(self, budget: Budget):
        self.budget = budget

    def available(self) -> bool:
        return True

    def covers(self, chain: str) -> bool:
        return chain in self.chains

    def discover(self, chain: str, limit: int = 30):
        raise NotSupported(f"{self.name} does not discover launches")

    def candles_1m(self, chain: str, address: str, from_ms: int, to_ms: int):
        raise NotSupported(f"{self.name} does not serve 1-minute candles")

    def snapshot(self, chain: str, address: str) -> dict:
        raise NotSupported(f"{self.name} does not serve token snapshots")

    # --- shared plumbing ---
    def _get(self, url: str, params: dict = None, headers: dict = None, credits: int = 1) -> dict:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        cabecalhos = {"User-Agent": UA, "Accept": "application/json"}
        cabecalhos.update(headers or {})
        self.budget.spend(credits)
        req = urllib.request.Request(url, headers=cabecalhos)
        try:
            with urllib.request.urlopen(req, timeout=40) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            if erro.code in (429, 503):
                raise RateLimited(f"{self.name} refused with HTTP {erro.code}") from erro
            raise

    def _post(self, url: str, body: dict, headers: dict = None, credits: int = 1) -> dict:
        cabecalhos = {"User-Agent": UA, "Content-Type": "application/json"}
        cabecalhos.update(headers or {})
        self.budget.spend(credits)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=cabecalhos)
        try:
            with urllib.request.urlopen(req, timeout=45) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            if erro.code in (429, 503):
                raise RateLimited(f"{self.name} refused with HTTP {erro.code}") from erro
            raise
