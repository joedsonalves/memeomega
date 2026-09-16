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
from ..errors import NotSupported, OutOfQuota, RateLimited, SourceError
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
        from ..store import canonical

        return (self.chain, canonical(self.address))


#: Words a provider uses when the answer is "you have spent your allowance".
#: Birdeye says it with **HTTP 400** and the body "Compute units usage limit
#: exceeded" - a status code that reads as "your request was malformed". Left
#: as a plain HTTPError it was logged as `HTTPError` for hours while every
#: measurement on three chains came back empty, which is the exact shape of
#: [[Rate limiting looks like an empty answer]]: a refusal wearing another name.
QUOTA_WORDS = ("compute unit", "usage limit", "quota", "credit", "plan limit", "exceeded")
RATE_WORDS = ("rate limit", "too many request", "throttl")

#: How long to leave a source alone after it refuses. A spent allowance does not
#: come back in a minute, so asking again on the next launch buys nothing and
#: costs a round trip plus the pacing wait; a rate limit does pass, so that one
#: is a short breath rather than a pause.
QUOTA_COOLDOWN_SECONDS = 30 * 60
RATE_COOLDOWN_SECONDS = 60


def _refusal(nome: str, erro: urllib.error.HTTPError) -> SourceError:
    """Name the refusal by what the provider SAID, not only by its status code."""
    try:
        corpo = erro.read().decode("utf-8", "replace")[:400]
    except Exception:
        corpo = ""
    dito = corpo.lower()
    recado = corpo.strip() or f"HTTP {erro.code}"
    if any(p in dito for p in QUOTA_WORDS):
        return OutOfQuota(f"{nome}: {recado}")
    if erro.code in (429, 503) or any(p in dito for p in RATE_WORDS):
        return RateLimited(f"{nome} refused with HTTP {erro.code}: {recado}")
    return erro


def _stand_down(fonte, recusa: SourceError) -> None:
    """A refusal is information: stop asking, refund what served nothing."""
    fonte.budget.refund()
    if isinstance(recusa, OutOfQuota):
        fonte.budget.stand_down(QUOTA_COOLDOWN_SECONDS, str(recusa))
    elif isinstance(recusa, RateLimited):
        fonte.budget.stand_down(RATE_COOLDOWN_SECONDS, str(recusa))


class Source:
    name = "base"
    # capabilities, declared so the aggregator does not have to guess
    discovers = False
    serves_candles = False
    serves_snapshot = False
    #: True when candles are served per POOL rather than per token. The
    #: aggregator used to check this by source name, which is a capability
    #: written down in the wrong file - and it was about to be wrong twice.
    needs_pool = False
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
            recusa = _refusal(self.name, erro)
            _stand_down(self, recusa)
            raise recusa from erro

    def _post(self, url: str, body: dict, headers: dict = None, credits: int = 1) -> dict:
        cabecalhos = {"User-Agent": UA, "Content-Type": "application/json"}
        cabecalhos.update(headers or {})
        self.budget.spend(credits)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=cabecalhos)
        try:
            with urllib.request.urlopen(req, timeout=45) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            recusa = _refusal(self.name, erro)
            _stand_down(self, recusa)
            raise recusa from erro
