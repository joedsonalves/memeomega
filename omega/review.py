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
* are the birth timestamps believable? (an alarm written and never once run)
* can it still buy? (the wallet hit exactly zero and the dashboard looked calm)
* are these prices current, or from the moment of entry?
* is there a position nothing can price any more? (one sat unreadable for four
  hours while the dashboard showed the change it had when it was last alive)
* is a position down to nothing and still open?
* are sources refusing, or disagreeing with each other?
* is the queue starving one chain?

Nothing here blocks anything. It reports.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from . import paper, settings, store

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
    """Stale, and WHY stale - two different problems wearing one symptom.

    The age is read from the position, not from the newest snapshot: a refused
    reading used to be written back as a fresh snapshot, so this check looked at
    a timestamp of its own making and never found anything wrong.
    """
    paper.ensure_schema(con)
    achados = []
    velhas, mudas = [], []
    for p in con.execute("SELECT * FROM paper_positions WHERE closed_at_ms IS NULL"):
        nome = p["symbol"] or p["address"][:10]
        idade = _minutes_since(p["last_price_at_ms"])
        if idade is None:
            mudas.append(f"{nome} (never priced)")
        elif idade > 60:
            mudas.append(f"{nome} ({idade / 60:.1f} h)")
        elif idade > 20:
            velhas.append(f"{nome} ({idade:.0f} min)")
    if mudas:
        achados.append(Finding(
            CRITICAL, f"{len(mudas)} position(s) nobody can price any more",
            "no free source has answered for " + ", ".join(mudas[:6]) +
            ". A pool that stopped being listed is usually a pool that was pulled - and the exit "
            "rule cannot fire on a price that never arrives, so these sit open at whatever they "
            "were worth when they were last readable.",
        ))
    if velhas:
        achados.append(Finding(
            WARNING, "Positions are showing stale prices",
            "the number on screen is not what the market says now: " + ", ".join(velhas[:6]),
        ))
    return achados


def positions_at_zero(con) -> list[Finding]:
    """A position down to nothing and still open - the hole that was written about."""
    paper.ensure_schema(con)
    achados = []
    for p in con.execute("SELECT * FROM paper_positions WHERE closed_at_ms IS NULL"):
        linha = con.execute(
            "SELECT json_extract(payload,'$.liquidity_usd') liq"
            " FROM snapshots WHERE chain=? AND address=? ORDER BY taken_at_ms DESC LIMIT 1",
            (p["chain"], p["address"]),
        ).fetchone()
        if not p["last_price_usd"] or not p["entry_price_usd"]:
            continue
        variacao = p["last_price_usd"] / p["entry_price_usd"] - 1
        if variacao <= -0.9:
            achados.append(Finding(
                CRITICAL, f"{p['symbol'] or p['address'][:10]} is down {variacao:.0%} and still open",
                f"liquidity ${(linha['liq'] if linha else 0) or 0:,.0f}. The hold-to-target rule "
                f"cannot close this - "
                f"the target was never going to arrive. Check the rug exit is on.",
            ))
    return achados


def sources_are_answering(con) -> list[Finding]:
    """Half the portraits failing is a number. WHICH source refused is an action.

    "usually a rate limit, occasionally a source that stopped answering" was
    true and useless: it took opening the database to find that Birdeye had run
    out of compute units, that Codex was paced out of 188 attempts, and that one
    keyless source was carrying every measurement that worked. The reasons are
    already stored on every failed row. This reads them.
    """
    corte = store.now_ms() - 3_600_000
    total = con.execute("SELECT COUNT(*) c FROM vitals WHERE taken_at_ms > ?", (corte,)).fetchone()["c"]
    sem_dado = con.execute("SELECT COUNT(*) c FROM vitals WHERE no_data=1 AND taken_at_ms > ?",
                           (corte,)).fetchone()["c"]
    if not total or sem_dado / total <= 0.5:
        return []

    recusas: dict[str, tuple[int, str]] = {}
    for linha in con.execute("SELECT reason FROM vitals WHERE no_data=1 AND taken_at_ms > ?", (corte,)):
        for parte in (linha["reason"] or "").split("; "):
            nome, _, dito = parte.partition(":")
            nome = nome.strip()
            if not nome:
                continue
            vezes, primeiro = recusas.get(nome, (0, ""))
            recusas[nome] = (vezes + 1, primeiro or _resumo(dito))
    culpa = ", ".join(f"{nome} ({vezes}x) - {dito}"
                      for nome, (vezes, dito) in sorted(recusas.items(), key=lambda i: -i[1][0]))

    servindo = con.execute(
        "SELECT source, COUNT(*) n FROM vitals WHERE no_data=0 AND taken_at_ms > ? GROUP BY source"
        " ORDER BY n DESC", (corte,),
    ).fetchall()
    quem = ", ".join(f"{l['source']} ({l['n']}x)" for l in servindo) or "nobody"

    achados = [Finding(
        WARNING, f"{sem_dado} of {total} measurements failed in the last hour",
        f"refused by: {culpa}. Still answering: {quem}.",
    )]
    if len(servindo) == 1:
        achados.append(Finding(
            CRITICAL, f"Every portrait now depends on {servindo[0]['source']}",
            "one keyless source is carrying the whole measurement. It is not a spare - when it "
            "rate-limits, the first minutes of every launch go unmeasured and the study stops "
            "collecting without stopping.",
        ))
    return achados


def _resumo(dito: str) -> str:
    """The provider's own sentence, short enough to sit in a line."""
    limpo = " ".join(dito.split())
    return (limpo[:70] + "...") if len(limpo) > 70 else (limpo or "no reason recorded")


def chains_are_shared(con) -> list[Finding]:
    """One chain taking everything is either a queue problem or a coverage one.

    They look identical from the outside and the fix is opposite, so the check
    has to tell them apart: it compares what was ATTEMPTED per chain - which is
    what the queue decides - before looking at what succeeded, which is what the
    sources decide. Blaming the queue for a source that does not cover a chain
    sends the next person to read the right code for the wrong reason.
    """
    corte = store.now_ms() - 3_600_000
    esperadas = len(settings.chains(con))
    if esperadas < 2:
        return []

    tentadas = con.execute(
        "SELECT chain, COUNT(*) n FROM vitals WHERE taken_at_ms > ? GROUP BY chain", (corte,)
    ).fetchall()
    if not tentadas:
        return []
    total_t = sum(l["n"] for l in tentadas)
    maior_t = max(tentadas, key=lambda l: l["n"])
    if maior_t["n"] / total_t > 0.85:
        return [Finding(
            WARNING, f"{maior_t['chain']} took {maior_t['n'] / total_t:.0%} of the measurement slots",
            "with several chains configured, one taking nearly all the attempts means the queue is "
            "ordered globally instead of per chain.",
        )]

    conseguidas = con.execute(
        "SELECT chain, COUNT(*) n FROM vitals WHERE no_data=0 AND taken_at_ms > ? GROUP BY chain",
        (corte,),
    ).fetchall()
    total_c = sum(l["n"] for l in conseguidas)
    if not total_c:
        return []
    maior_c = max(conseguidas, key=lambda l: l["n"])
    if maior_c["n"] / total_c > 0.85:
        mudas = sorted(l["chain"] for l in tentadas
                       if l["chain"] != maior_c["chain"]
                       and not any(c["chain"] == l["chain"] for c in conseguidas))
        return [Finding(
            WARNING, f"Only {maior_c['chain']} is actually being measured",
            f"the queue is fair - every chain got its share of attempts - but {maior_c['n']} of "
            f"{total_c} portraits that worked came from {maior_c['chain']}. "
            + (f"Nothing at all was measured on {', '.join(mudas)}. " if mudas else "")
            + "This is coverage, not ordering: the sources that serve candles there are refusing "
              "or do not reach those chains.",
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


def births_are_believable(con) -> list[Finding]:
    """Launches claiming to be born in the future - written long ago, never run.

    `store.suspicious_births` has existed since the timezone trap was found and
    nothing has ever called it. It is the exact failure this project keeps a
    rule about: writing the warning is not checking whether it is happening.

    A future birth is not harmless. The measurement window starts there, so the
    portrait describes minutes that have not happened; the queue filters on
    `born_at_ms BETWEEN`, so the launch is never measured at all and simply sits
    there being counted as discovered.
    """
    quantos = store.suspicious_births(con)
    if not quantos:
        return []
    return [Finding(
        CRITICAL, f"{quantos} launch(es) claim to be born in the future",
        "a provider is reporting a timestamp without a timezone and it is being read as local "
        "time. Those launches can never be measured - the queue looks for births in the past - "
        "and any portrait taken of one describes minutes that have not happened yet.",
    )]


def the_money_ran_out(con) -> list[Finding]:
    """A wallet at zero looks exactly like a night when nothing qualified.

    It is not the same thing at all: one is the filters doing their job, the
    other is a study that has stopped collecting while still writing rows. The
    difference is visible only in the refusals, which is where nobody looks.
    """
    paper.ensure_schema(con)
    if not settings.get(con, "paper_trading"):
        return []
    carteira = paper.wallet(con)
    aposta = settings.get(con, "paper_stake_usd")
    sem_caixa = con.execute(
        "SELECT COUNT(*) c FROM paper_skips WHERE reason LIKE '%out of cash%' AND at_ms > ?",
        (store.now_ms() - 3_600_000,),
    ).fetchone()["c"]

    # A refusal an hour old with money in the wallet now is history, not a
    # finding. A warning that does not look at the present is noise, and noise
    # is how the real ones stop being read.
    if sem_caixa and carteira["cash_usd"] >= max(aposta, 0.01):
        return [Finding(
            NOTE, f"It ran out of money {sem_caixa} time(s) in the last hour, and has since been funded",
            f"cash is ${carteira['cash_usd']:,.2f} now. Those refusals are what an empty wallet "
            f"looks like from the outside: a quiet night with nothing bought.",
        )]
    if sem_caixa:
        return [Finding(
            CRITICAL, f"It ran out of money {sem_caixa} time(s) in the last hour",
            f"cash is ${carteira['cash_usd']:,.2f} with ${carteira['cost_in_positions_usd']:,.2f} "
            f"tied up in {carteira['open_positions']} open positions. Nothing can be bought, so "
            f"the hunt keeps measuring and stops learning what the measurements were worth. "
            f"PAPER_START_USD only seeds the wallet the day the database is created - top it up "
            f"with `python -m scripts.fund_paper --to 10000`.",
        )]
    if aposta and carteira["cash_usd"] < aposta * 5:
        return [Finding(
            WARNING, "The wallet is nearly empty",
            f"${carteira['cash_usd']:,.2f} left at ${aposta:,.2f} a ticket - "
            f"{int(carteira['cash_usd'] // aposta)} more entries before it stops buying.",
        )]
    return []


def run(con) -> list[Finding]:
    achados: list[Finding] = []
    for verificacao in (still_collecting, births_are_believable, the_money_ran_out,
                        prices_are_current, positions_at_zero, sources_are_answering,
                        chains_are_shared, entries_are_possible):
        try:
            achados.extend(verificacao(con))
        except Exception as erro:  # a broken check must not hide the others
            achados.append(Finding(NOTE, "A review check failed", f"{verificacao.__name__}: {erro}"))
    ordem = {CRITICAL: 0, WARNING: 1, NOTE: 2}
    achados.sort(key=lambda f: ordem.get(f.level, 9))
    return achados


def as_dicts(con) -> list[dict]:
    return [{"level": f.level, "title": f.title, "detail": f.detail} for f in run(con)]
