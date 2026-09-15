"""The loop: discover, measure what is perishable, then look back.

Order matters and is deliberate. Measuring the first minutes of a token born
four minutes ago can only be done now; discovering one more launch, or scoring
one born yesterday, can always wait for the next cycle. When quota runs out it
must run out on the least urgent work.

    python -m omega.runner            # one cycle
    python -m omega.runner --loop     # forever, OMEGA_CYCLE_SECONDS apart
"""

from __future__ import annotations

import argparse
import json
import time
import traceback
from datetime import datetime, timezone

from . import config, hunt, outcome, paper, safety, settings, store
from .registry import build_sources

# Only tokens younger than this get a portrait - after it, the window the
# project cares about has already closed.
PORTRAIT_MAX_AGE_MINUTES = 20.0
# Measuring at 30 seconds old reported four silent minutes out of five for
# every launch, because four of them had not happened. The portrait is taken
# once the window it describes actually exists.
PORTRAIT_MIN_AGE_MINUTES = 6.0
# Server-side floor for Codex discovery. Zero would return every launch and
# spend the quota describing the graveyard.
DISCOVERY_MIN_VOLUME_5M = 50.0


def only_one_runner(port: int = 8501):
    """Refuse to start when another runner already is.

    Two loops running at once is not twice the collection - it is the same work
    done twice out of the same monthly allowance, and a log so interleaved that
    it took a second look to notice. A bound socket is the lock: it cannot go
    stale, because it dies with the process holding it.
    """
    import socket

    trava = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        trava.bind(("127.0.0.1", port))
    except OSError:
        return None
    trava.listen(1)
    return trava  # kept alive for the life of the process, on purpose


def log(mensagem: str) -> None:
    carimbo = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{carimbo}] {mensagem}", flush=True)


def cycle(sources, con) -> dict:
    resumo = {"discovered": 0, "measured": 0, "no_data": 0, "matured": 0}
    chains = settings.chains(con)
    pedidas = str(settings.get(con, "chains"))
    if len(chains) != len([c for c in pedidas.split(",") if c.strip()]):
        log(f"WARNING: the configured chains ({pedidas!r}) are not all recognised - hunting {chains}")
    piso_descoberta = settings.get(con, "discovery_min_volume_5m")

    for chain in chains:
        achados = hunt.discover(sources, chain, limit=25, min_volume_5m=piso_descoberta, log=log)
        for item in achados.values():
            lancamento = item["launch"]
            store.record_launch(con, lancamento, item["seen_by"], pool=lancamento.raw.get("pool"))
        resumo["discovered"] += len(achados)
        if achados:
            log(f"{chain}: {len(achados)} launches seen")

    # The perishable half, shared fairly between chains: Robinhood produces a
    # launch every few seconds and Base one every few minutes, so a global
    # "youngest first" queue silently gave Robinhood every slot.
    por_ciclo = max(1, settings.get(con, "measure_per_cycle"))
    por_rede = max(1, por_ciclo // max(1, len(chains)))
    fila = store.pending_by_chain(
        con, chains,
        max_age_minutes=settings.get(con, "portrait_max_age_minutes"),
        min_age_minutes=settings.get(con, "portrait_min_age_minutes"),
        per_chain=por_rede,
    )
    for linha in fila:
        idade = hunt.age_minutes(linha["born_at_ms"])
        vitais = hunt.measure_launch(
            sources, linha["chain"], linha["address"], linha["born_at_ms"],
            minutes=15, pool=linha["pool"], log=log,
        )
        store.record_vitals(con, linha["chain"], linha["address"], vitais, idade)
        if vitais.no_data:
            resumo["no_data"] += 1
            continue
        resumo["measured"] += 1
        janela = vitais.window(5)

        # The free sources answer the safety question, so it is asked about
        # every launch that could be measured - not only about the ones that
        # look good. A gate consulted after the decision is decoration.
        instantaneo = hunt.cross_check(sources, linha["chain"], linha["address"], log=log)
        if instantaneo:
            store.record_snapshot(con, linha["chain"], linha["address"], instantaneo)
        avaliacao = safety.assess(linha["chain"], linha["address"], instantaneo,
                                  min_liquidity_usd=settings.get(con, "safety_min_liquidity_usd"))
        store.record_safety(con, linha["chain"], linha["address"], avaliacao)
        resumo.setdefault("safety", {})
        resumo["safety"][avaliacao.verdict] = resumo["safety"].get(avaliacao.verdict, 0) + 1

        decisao = paper.maybe_enter(con, linha["chain"], linha["address"], linha["symbol"],
                                    vitais, avaliacao, instantaneo)
        if decisao.taken:
            resumo["bought"] = resumo.get("bought", 0) + 1

        log(
            f"  {linha['symbol'] or linha['address'][:10]:<12} [{vitais.source}] "
            f"vol5m ${janela.volume_usd:>9,.0f} traded {janela.minutes_traded}/5 "
            f"silent {janela.silent_minutes} peak {janela.peak_multiple or 0:.2f}x "
            f"| safety {avaliacao.verdict}"
            + ("  -> BOUGHT" if decisao.taken else "")
        )

    # the half that can wait: what became of the launches measured yesterday
    maduros = con.execute(
        "SELECT l.* FROM launches l WHERE l.born_at_ms <= ?"
        " AND NOT EXISTS (SELECT 1 FROM outcomes o WHERE o.chain=l.chain AND o.address=l.address)"
        " AND EXISTS (SELECT 1 FROM vitals v WHERE v.chain=l.chain AND v.address=l.address AND v.no_data=0)"
        " ORDER BY l.born_at_ms LIMIT 5",
        (store.now_ms() - int(outcome.MATURE_AFTER_HOURS * 3_600_000),),
    ).fetchall()
    for linha in maduros:
        r = outcome.resolve(sources, linha["chain"], linha["address"], linha["born_at_ms"], pool=linha["pool"])
        if not r:
            continue
        store.record_outcome(con, linha["chain"], linha["address"], r.get("peak_multiple"),
                             r.get("minutes_to_peak"), r.get("last_multiple"), r.get("source"), r)
        resumo["matured"] += 1
        log(f"  outcome {linha['symbol'] or linha['address'][:10]:<12} peak {r.get('peak_multiple') or 0:.2f}x"
            f" at minute {r.get('minutes_to_peak') or 0:.0f}")

    resumo["sold"] = check_paper_exits(sources, con)
    store.save_usage(con, [f.budget.report() for f in sources])
    return resumo


def check_paper_exits(sources, con) -> int:
    """Price every open position and apply the exit rule.

    Prices come from the FREE sources only. Spending a metered credit to
    re-price a one-dollar fictitious position would be paying real quota for
    imaginary money.
    """
    if not settings.get(con, "paper_trading"):
        return 0
    paper.ensure_schema(con)
    fechadas = 0
    for posicao in paper.open_positions(con):
        instantaneo = hunt.cross_check(sources, posicao["chain"], posicao["address"], log=log)
        ultimo = posicao["peak_price_usd"] or posicao["entry_price_usd"]
        preco, recusa = paper.believable_price(instantaneo, ultimo)
        if recusa:
            log(f"  {posicao['symbol'] or posicao['address'][:10]}: {recusa}")
        if not preco:
            continue
        # Store it: without this the dashboard keeps showing the price from the
        # moment of entry forever, and every position reads the same -0.5% -
        # which is just the entry fee, mistaken for a market that never moves.
        if instantaneo:
            instantaneo = dict(instantaneo, price_usd=preco)
            store.record_snapshot(con, posicao["chain"], posicao["address"], instantaneo)
        pico = max(posicao["peak_price_usd"] or 0, preco)
        if pico > (posicao["peak_price_usd"] or 0):
            con.execute("UPDATE paper_positions SET peak_price_usd = ? WHERE id = ?", (pico, posicao["id"]))
            con.commit()
        motivo = paper.rug_reason(con, posicao, preco, instantaneo) or paper.exit_reason(con, posicao, preco, pico)
        if not motivo:
            continue
        resultado = paper.close(con, posicao, preco, motivo)
        fechadas += 1
        log(f"  SOLD {posicao['symbol'] or posicao['address'][:10]:<12} {motivo} -> pnl ${resultado['pnl_usd']:+.2f}")
    return fechadas


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="keep running")
    parser.add_argument("--seconds", type=int, default=0, help="override the configured cycle")
    args = parser.parse_args()

    trava = only_one_runner()
    if trava is None:
        log("another runner is already collecting - this one is stepping aside")
        return

    sources = build_sources()
    if not sources:
        log("no source is configured - copy .env.example to .env and fill in at least one key")
        return
    log(f"sources: {', '.join(f.name for f in sources)}")
    con = store.connect()

    while True:
        try:
            resumo = cycle(sources, con)
            log(f"cycle done: {json.dumps(resumo)}")
        except KeyboardInterrupt:
            raise
        except Exception:
            log("cycle failed:")
            traceback.print_exc()
        if not args.loop:
            return
        # read at the moment of use: changing it in the dashboard takes effect
        # on the next cycle, without a restart
        time.sleep(args.seconds or settings.get(con, "cycle_seconds"))


if __name__ == "__main__":
    main()
