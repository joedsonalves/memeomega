"""What looks wrong right now, read from the captures themselves.

This module exists because of a specific failure, and not a technical one. The
warning that a position with no stop and no time-stop has no exit at all was
already written - in the settings help text, in a vault note, in a commit
message. And it was already happening, in the open positions, for hours, while
nobody looked. It took a person reading the dashboard and asking "isn't this
slightly broken?" to notice two positions sitting at -100%.

Writing a warning is not the same as checking whether it is happening. So the
checks below read the last captures and say what is off, in the same place the
numbers are shown. Each one answers a question somebody had to ask out loud
once:

* is it even collecting? (it had stopped for three hours, silently)
* are these prices current, or from the moment of entry?
* is a position down to nothing and still open?
* are sources refusing, or disagreeing with each other?
* is the queue starving one chain?

Nothing here blocks anything. It reports.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from . import settings, store

CRITICAL, WARNING, NOTE = "critical", "warning", "note"


@dataclass
class Finding:
    level: str
    title: str
    detail: str


def _minutes_since(ms: int | None) -> float | None:
    if not ms:
        return None
    return (store.now_ms() - ms) / 60_000


def still_collecting(con) -> list[Finding]:
    ultimo = con.execute("SELECT MAX(first_seen_ms) m FROM launches").fetchone()["m"]
    idade = _minutes_since(ultimo)
    if idade is None:
        return [Finding(CRITICAL, "Nothing has ever been captured", "the launches table is empty")]
    ciclo = settings.get(con, "cycle_seconds") / 60.0
    if idade > max(15.0, ciclo * 5):
        return [Finding(CRITICAL, "It is not collecting",
                        f"the last launch was seen {idade:.0f} minutes ago, with a {ciclo:.0f}-minute cycle. "
                        f"The runner is probably not running - and a stopped hunt looks exactly like a quiet night.")]
    return []


def prices_are_current(con) -> list[Finding]:
    achados = []
    velhas = []
    for p in con.execute("SELECT * FROM paper_positions WHERE closed_at_ms IS NULL"):
        linha = con.execute(
            "SELECT MAX(taken_at_ms) m FROM snapshots WHERE chain=? AND address=?",
            (p["chain"], p["address"]),
        ).fetchone()
        idade = _minutes_since(linha["m"] if linha else None)
        if idade is None or idade > 20:
            velhas.append(f"{p['symbol'] or p['address'][:10]} ({idade:.0f} min)" if idade else
                          f"{p['symbol'] or p['address'][:10]} (never priced)")
    if velhas:
        achados.append(Finding(
            WARNING, "Positions are showing stale prices",
            "the number on screen is not what the market says now: " + ", ".join(velhas[:6]),
        ))
    return achados


def positions_at_zero(con) -> list[Finding]:
    """A position down to nothing and still open - the hole that was written about."""
    achados = []
    for p in con.execute("SELECT * FROM paper_positions WHERE closed_at_ms IS NULL"):
        linha = con.execute(
            "SELECT json_extract(payload,'$.price_usd') preco, json_extract(payload,'$.liquidity_usd') liq"
            " FROM snapshots WHERE chain=? AND address=? ORDER BY taken_at_ms DESC LIMIT 1",
            (p["chain"], p["address"]),
        ).fetchone()
        if not linha or not linha["preco"] or not p["entry_price_usd"]:
            continue
        variacao = linha["preco"] / p["entry_price_usd"] - 1
        if variacao <= -0.9:
            achados.append(Finding(
                CRITICAL, f"{p['symbol'] or p['address'][:10]} is down {variacao:.0%} and still open",
                f"liquidity ${linha['liq'] or 0:,.0f}. The hold-to-target rule cannot close this - "
                f"the target was never going to arrive. Check the rug exit is on.",
            ))
    return achados


def sources_are_answering(con) -> list[Finding]:
    achados = []
    total = con.execute("SELECT COUNT(*) c FROM vitals WHERE taken_at_ms > ?",
                        (store.now_ms() - 3_600_000,)).fetchone()["c"]
    sem_dado = con.execute("SELECT COUNT(*) c FROM vitals WHERE no_data=1 AND taken_at_ms > ?",
                           (store.now_ms() - 3_600_000,)).fetchone()["c"]
    if total and sem_dado / total > 0.5:
        achados.append(Finding(
            WARNING, "More than half the measurements failed in the last hour",
            f"{sem_dado} of {total} came back unreadable - usually a rate limit, occasionally a "
            f"source that stopped answering for a whole chain.",
        ))
    return achados


def chains_are_shared(con) -> list[Finding]:
    """One chain taking every measurement slot is a queue problem, not coverage."""
    corte = store.now_ms() - 3_600_000
    linhas = con.execute(
        "SELECT chain, COUNT(*) n FROM vitals WHERE no_data=0 AND taken_at_ms > ? GROUP BY chain",
        (corte,),
    ).fetchall()
    if len(linhas) < 2:
        return []
    total = sum(l["n"] for l in linhas)
    maior = max(linhas, key=lambda l: l["n"])
    esperadas = len(settings.chains(con))
    if esperadas > 1 and maior["n"] / total > 0.85:
        return [Finding(
            WARNING, f"{maior['chain']} took {maior['n'] / total:.0%} of the measurements",
            "with several chains configured, one taking nearly all the slots usually means the "
            "queue is ordered globally instead of per chain.",
        )]
    return []


def entries_are_possible(con) -> list[Finding]:
    """A filter nothing can pass is indistinguishable from a broken hunt."""
    corte = store.now_ms() - 3_600_000
    recusas = con.execute(
        "SELECT reason, COUNT(*) n FROM paper_skips WHERE at_ms > ? GROUP BY reason ORDER BY n DESC",
        (corte,),
    ).fetchall()
    compras = con.execute(
        "SELECT COUNT(*) c FROM paper_trades WHERE side='buy' AND at_ms > ?", (corte,)
    ).fetchone()["c"]
    if recusas and not compras and settings.get(con, "paper_trading"):
        principal = recusas[0]
        return [Finding(
            NOTE, "Nothing was bought in the last hour",
            f"most common refusal: \"{principal['reason']}\" ({principal['n']} times). "
            f"That may be correct - or a threshold nothing can clear.",
        )]
    return []


def run(con) -> list[Finding]:
    achados: list[Finding] = []
    for verificacao in (still_collecting, prices_are_current, positions_at_zero,
                        sources_are_answering, chains_are_shared, entries_are_possible):
        try:
            achados.extend(verificacao(con))
        except Exception as erro:  # a broken check must not hide the others
            achados.append(Finding(NOTE, "A review check failed", f"{verificacao.__name__}: {erro}"))
    ordem = {CRITICAL: 0, WARNING: 1, NOTE: 2}
    achados.sort(key=lambda f: ordem.get(f.level, 9))
    return achados


def as_dicts(con) -> list[dict]:
    return [{"level": f.level, "title": f.title, "detail": f.detail} for f in run(con)]
