"""The hunt: combine every source into one view of a newborn launch.

The question this project exists to answer is narrow - can a FLYBRAIN be
recognised while it is still minutes old? - and the answer has to come from
several providers at once, because no single one covers every chain, every
capability and every minute.

Three rules shape everything here:

* **Agreement is data.** When four sources all report the same token seconds
  after birth, that is itself information; `seen_by` is stored for exactly that.
* **A failure is recorded as a failure.** A rate-limited provider produces a
  vitals row with `no_data` set, never a row full of zeros.
* **The perishable thing goes first.** The first-minutes portrait cannot be
  taken later; discovering one more launch always can.
"""

from __future__ import annotations

import time

from .errors import NotSupported, SourceError
from .vitals import Vitals, measure

MAX_DISCOVERY_AGE_MINUTES = 30.0


def discover(sources, chain: str, limit: int = 25, min_volume_5m: float = 0.0, log=print) -> dict:
    """Merge every source's view of what was just born on one chain."""
    achados: dict = {}
    for fonte in sources:
        if not fonte.discovers or not fonte.covers(chain):
            continue
        try:
            if fonte.name == "codex" and min_volume_5m:
                lote = fonte.discover(chain, limit=limit, min_volume_5m=min_volume_5m)
            else:
                lote = fonte.discover(chain, limit=limit)
        except SourceError as erro:
            log(f"  [{fonte.name}] discovery unavailable: {erro}")
            continue
        except Exception as erro:  # a broken provider must not stop the hunt
            log(f"  [{fonte.name}] discovery failed: {type(erro).__name__}: {erro}")
            continue
        for lancamento in lote:
            atual = achados.get(lancamento.key)
            if atual is None:
                achados[lancamento.key] = {"launch": lancamento, "seen_by": [fonte.name]}
            else:
                atual["seen_by"].append(fonte.name)
                # keep the earliest birth we were told about, and any field the
                # first source left empty
                antigo = atual["launch"]
                if lancamento.born_at_ms and (not antigo.born_at_ms or lancamento.born_at_ms < antigo.born_at_ms):
                    antigo.born_at_ms = lancamento.born_at_ms
                for campo in ("symbol", "name", "liquidity_usd", "volume_5m_usd", "buyers_5m", "txns_5m"):
                    # same rule: a source that reported zero volume has told us
                    # something, and it is not the same as not being asked
                    if getattr(antigo, campo) is None and getattr(lancamento, campo) is not None:
                        setattr(antigo, campo, getattr(lancamento, campo))
                if lancamento.raw.get("pool") and not antigo.raw.get("pool"):
                    antigo.raw["pool"] = lancamento.raw["pool"]
    return achados


def measure_launch(sources, chain: str, address: str, born_at_ms: int, minutes: int = 15,
                   pool: str | None = None, log=print) -> Vitals:
    """First source that can serve candles wins; failures are reported, not hidden."""
    de, ate = born_at_ms, born_at_ms + minutes * 60_000
    motivos = []
    for fonte in sources:
        if not fonte.serves_candles or not fonte.covers(chain):
            continue
        alvo = address
        if fonte.needs_pool:
            if not pool:
                motivos.append(f"{fonte.name}: the pool is not known yet")
                continue
            alvo = pool
        try:
            velas = fonte.candles_1m(chain, alvo, de, ate)
        except (SourceError, NotSupported) as erro:
            motivos.append(f"{fonte.name}: {erro}")
            continue
        except Exception as erro:
            motivos.append(f"{fonte.name}: {type(erro).__name__}")
            continue
        if velas:
            return measure(velas, born_at_ms, source=fonte.name)
        motivos.append(f"{fonte.name}: no bars")
    v = Vitals(no_data=True, reason="; ".join(motivos) or "no source could serve candles")
    return v


def cross_check(sources, chain: str, address: str, log=print) -> dict:
    """Everything the free sources know, merged - not just the first to answer.

    Stopping at the first answer threw away the one field that matters most for
    safety: DexScreener is the only source that reports buys AND sells in the
    last five minutes, and it was being skipped whenever Birdeye replied first.
    Each field keeps the first non-empty value, and `sources` records who
    contributed, so a disagreement is visible instead of averaged away.
    """
    juntado: dict = {"sources": []}
    falhas: list[str] = []
    perguntadas = 0
    for fonte in sources:
        if not fonte.serves_snapshot or not fonte.covers(chain):
            continue
        if fonte.budget.monthly_credits is not None:
            continue  # keep the paid ones for what only they can do
        perguntadas += 1
        try:
            dados = fonte.snapshot(chain, address)
        except SourceError as erro:
            falhas.append(f"{fonte.name}: {erro}")
            continue
        except Exception as erro:
            falhas.append(f"{fonte.name}: {type(erro).__name__}")
            continue
        if not dados:
            continue
        juntado["sources"].append(fonte.name)
        if dados.get("price_usd"):
            juntado.setdefault("prices", {})[fonte.name] = dados["price_usd"]
        for chave, valor in dados.items():
            if chave == "source":
                continue
            # A reported ZERO is an answer. Counting it as an empty slot let a
            # later source overwrite it, and on the one field where that
            # matters it reversed the safety verdict: DexScreener saying 25
            # buys and no sells is the honeypot shape, SUSPECT - until Birdeye's
            # 4 sells filled the "empty" zero and it read CLEAN. Only a value
            # nobody reported is missing.
            if chave not in juntado and valor not in (None, ""):
                juntado[chave] = valor
    if not juntado["sources"]:
        # Silence here is what made a dead token indistinguishable from a quiet
        # one: the caller received {} either way, and an open position simply
        # stopped moving with nothing anywhere saying why.
        # "nobody covers this chain" and "everybody looked and found nothing"
        # are different facts with the same empty result. Saying the first when
        # the second happened sends the reader to check the coverage table for
        # a token that is simply too new to be listed anywhere.
        if falhas:
            motivo = "; ".join(falhas)
        elif perguntadas:
            motivo = f"{perguntadas} free source(s) answered, none of them knows it yet"
        else:
            motivo = "no free source covers this chain"
        log(f"  [{chain}] nobody could read {address[:10]}: {motivo}")
        return {}
    return juntado


def quick_prices(sources, rows, log=print) -> dict:
    """One request per chain for a whole list of tokens, keyed by (chain, address).

    `cross_check` asks every free source about ONE token. The free sources are
    paced - Birdeye and GeckoTerminal at one call every two seconds - so asking
    all of them about every open position turned a list of twenty-five into a
    two-minute walk, and a gain that has to survive a two-minute walk is not a
    gain: the position at +68% was priced ninety seconds after the one that had
    already rugged.

    DexScreener takes thirty contracts in a single call and reports everything
    an open position needs - price, liquidity, buys and sells. What comes back
    here has the same shape `cross_check` produces, so the caller can escalate
    to the full cross-check for the few readings the batch cannot settle alone.
    """
    fonte = next((f for f in sources if f.name == "dexscreener" and f.serves_snapshot), None)
    if fonte is None:
        return {}
    por_rede: dict = {}
    for linha in rows:
        if fonte.covers(linha["chain"]):
            por_rede.setdefault(linha["chain"], []).append(linha["address"])

    saida = {}
    for chain, enderecos in por_rede.items():
        try:
            lote = fonte.snapshots(chain, enderecos)
        except (SourceError, NotSupported) as erro:
            log(f"  [{fonte.name}] batch for {chain} unavailable: {erro}")
            continue
        except Exception as erro:
            log(f"  [{fonte.name}] batch for {chain} failed: {type(erro).__name__}")
            continue
        for endereco, dados in lote.items():
            saida[(chain, endereco)] = _one_source_snapshot(fonte.name, dados)
    return saida


def _one_source_snapshot(nome: str, dados: dict) -> dict:
    """A single provider's reading, shaped like a merged one so it reads the same."""
    juntado: dict = {"sources": [nome]}
    if dados.get("price_usd"):
        juntado["prices"] = {nome: dados["price_usd"]}
    for chave, valor in dados.items():
        if chave != "source" and valor not in (None, ""):
            juntado[chave] = valor
    return juntado


def age_minutes(born_at_ms: int | None) -> float | None:
    if not born_at_ms:
        return None
    return (time.time() * 1000 - born_at_ms) / 60_000
