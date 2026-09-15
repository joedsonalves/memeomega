"""Can this token be sold again? The question that comes before any purchase.

MemeOmega does not buy anything today - it measures. This module exists anyway,
and exists *first*, because the moment a project starts ranking launches by how
loud their first minute was, it has built a machine that finds exactly the
tokens a honeypot author wants found: brand new, thin, and suddenly busy.

Four rules govern every check here:

1. **Unknown is not safe.** A check that could not run returns UNKNOWN and the
   verdict never rises above SUSPECT. Absence of evidence is recorded as such.
2. **The cheapest check runs first**, and one BLOCKED ends the assessment - no
   reason to spend credits confirming what is already disqualifying.
3. **Buying with nobody selling is the loudest free signal there is.** A token
   with dozens of buys and zero sells in five minutes is either the best launch
   of the day or a contract that will not let anyone out. Treated as SUSPECT
   until something else settles it.
4. **Concentration is context, not verdict.** On these launchpads bundling is
   the norm - a measured median of 39% of supply - so a high number is a flag
   to weigh, not an automatic block, or nothing would ever pass.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field

UA = "MemeOmega/1.0 (safety check)"

# honeypot.is covers these EVM chains. Robinhood Chain is NOT among them -
# confirmed by asking: chainID 4663 answers "Invalid chain". That gap is the
# reason the free sell-pressure check below matters so much.
HONEYPOT_CHAIN_IDS = {"ethereum": 1, "bnb": 56, "base": 8453, "polygon": 137, "arbitrum": 42161}

CLEAN, SUSPECT, BLOCKED, UNKNOWN = "CLEAN", "SUSPECT", "BLOCKED", "UNKNOWN"
_ORDER = {CLEAN: 0, UNKNOWN: 1, SUSPECT: 2, BLOCKED: 3}

# Thresholds live here, named, so they can be argued with instead of hunted for.
MIN_LIQUIDITY_USD = 500.0
MAX_SELL_TAX_PCT = 15.0
MAX_TOP10_PCT = 95.0          # above this the float is effectively one wallet
MAX_DEV_PCT = 30.0
SUSPICIOUS_BUYS_NO_SELLS = 8  # buys in 5 minutes with zero sells


@dataclass
class Check:
    name: str
    verdict: str
    detail: str


@dataclass
class Safety:
    """The verdict is the WORST check, and silence ranks worse than clean.

    Ordering it any other way is how a gate ends up passing a token because
    nothing could be read about it.
    """

    checks: list[Check] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        if not self.checks:
            return UNKNOWN
        return max((c.verdict for c in self.checks), key=lambda v: _ORDER[v])

    @property
    def reasons(self) -> list[str]:
        return [f"{c.name}: {c.detail}" for c in self.checks]

    @property
    def tradeable(self) -> bool:
        """Deliberately strict: only CLEAN passes, and only a human flips that."""
        return self.verdict == CLEAN

    def add(self, name: str, verdict: str, detail: str) -> "Safety":
        self.checks.append(Check(name, verdict, detail))
        return self

    def as_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "tradeable": self.tradeable,
            "checks": [{"name": c.name, "verdict": c.verdict, "detail": c.detail} for c in self.checks],
        }


def honeypot_is(chain: str, address: str, timeout: int = 15) -> Check:
    """Simulated buy and sell, from honeypot.is. Free, and the only direct test."""
    chain_id = HONEYPOT_CHAIN_IDS.get(chain)
    if chain_id is None:
        return Check("honeypot.is", UNKNOWN, f"chain {chain} is not covered by honeypot.is")
    url = f"https://api.honeypot.is/v2/IsHoneypot?address={address}&chainID={chain_id}"
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as erro:
        return Check("honeypot.is", UNKNOWN, f"could not read: {type(erro).__name__}")
    except Exception as erro:
        return Check("honeypot.is", UNKNOWN, f"could not read: {type(erro).__name__}")

    resultado = dados.get("honeypotResult") or {}
    if resultado.get("isHoneypot"):
        razao = (resultado.get("honeypotReason") or "contract refuses to sell")
        return Check("honeypot.is", BLOCKED, razao)

    simulacao = dados.get("simulationResult") or {}
    taxa_venda = simulacao.get("sellTax")
    if taxa_venda is not None and taxa_venda >= MAX_SELL_TAX_PCT:
        return Check("honeypot.is", BLOCKED, f"sell tax {taxa_venda:.1f}% (limit {MAX_SELL_TAX_PCT:.0f}%)")
    if not dados.get("simulationSuccess", True):
        return Check("honeypot.is", SUSPECT, "the sell simulation did not complete")
    return Check("honeypot.is", CLEAN, f"sell simulated, tax {taxa_venda if taxa_venda is not None else '?'}%")


def sell_pressure(snapshot: dict) -> Check:
    """Are people getting OUT? The free check that works where honeypot.is cannot.

    Robinhood Chain has no honeypot simulator, and it is where most of the
    launches worth looking at are born. Buys with no sells is not proof of a
    trap, but it is the same shape, and it costs nothing to notice.
    """
    compras = snapshot.get("buys_5m")
    vendas = snapshot.get("sells_5m")
    if compras is None or vendas is None:
        return Check("sell pressure", UNKNOWN, "no buy/sell counts available")
    if compras >= SUSPICIOUS_BUYS_NO_SELLS and vendas == 0:
        return Check("sell pressure", SUSPECT, f"{compras} buys and zero sells in 5 minutes")
    if vendas > 0:
        return Check("sell pressure", CLEAN, f"{compras} buys / {vendas} sells - people are getting out")
    return Check("sell pressure", UNKNOWN, f"only {compras} buys so far, too early to tell")


def liquidity_floor(snapshot: dict, floor: float | None = None) -> Check:
    minimo = MIN_LIQUIDITY_USD if floor is None else floor
    liquidez = snapshot.get("liquidity_usd")
    if liquidez is None:
        return Check("liquidity", UNKNOWN, "no liquidity reported")
    if liquidez < minimo:
        return Check("liquidity", BLOCKED, f"${liquidez:,.0f} is below the ${minimo:,.0f} floor")
    return Check("liquidity", CLEAN, f"${liquidez:,.0f}")


def concentration(snapshot: dict) -> Check:
    """Context, not verdict - bundling is the norm on these launchpads."""
    top10 = snapshot.get("top10_pct")
    dev = snapshot.get("dev_pct")
    if top10 is None and dev is None:
        return Check("concentration", UNKNOWN, "no holder distribution available")
    if dev is not None and dev >= MAX_DEV_PCT:
        return Check("concentration", SUSPECT, f"the deployer holds {dev:.0f}% of supply")
    if top10 is not None and top10 >= MAX_TOP10_PCT:
        return Check("concentration", SUSPECT, f"top 10 hold {top10:.0f}% - the float is one wallet")
    partes = []
    if top10 is not None:
        partes.append(f"top 10 {top10:.0f}%")
    if dev is not None:
        partes.append(f"dev {dev:.0f}%")
    return Check("concentration", CLEAN, ", ".join(partes))


def assess(chain: str, address: str, snapshot: dict | None = None, skip_network: bool = False,
           min_liquidity_usd: float | None = None) -> Safety:
    """Run every check, cheapest first, stopping at the first BLOCKED."""
    snapshot = snapshot or {}
    resultado = Safety()

    for verificacao in (liquidity_floor(snapshot, min_liquidity_usd), sell_pressure(snapshot),
                        concentration(snapshot)):
        resultado.add(verificacao.name, verificacao.verdict, verificacao.detail)
        if verificacao.verdict == BLOCKED:
            return resultado

    if not skip_network:
        rede = honeypot_is(chain, address)
        resultado.add(rede.name, rede.verdict, rede.detail)

    # Nothing rises to CLEAN on silence alone: if every check came back UNKNOWN,
    # the verdict stays UNKNOWN and `tradeable` is False.
    return resultado
