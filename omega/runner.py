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
from .errors import SourceError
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
        # A source that reads per pool cannot start without one, and discovery
        # does not always carry it - on Robinhood Chain it never does. Asking
        # the free sources first costs a second and is the difference between a
        # portrait and a `no_data` row.
        if not linha["pool"]:
            adiantado = hunt.cross_check(sources, linha["chain"], linha["address"], log=log)
            if adiantado.get("pool"):
                store.remember_pool(con, linha["chain"], linha["address"], adiantado["pool"])
                linha = dict(linha, pool=adiantado["pool"])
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
            # A launch discovered without its pool can still be measured next
            # cycle by the sources that need one - but only if the pool is kept
            # the moment somebody mentions it.
            store.remember_pool(con, linha["chain"], linha["address"], instantaneo.get("pool"))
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
        if not r.get("source"):
            # An empty dict used to mean both "nothing to say" and "nobody could
            # be asked", and the second one was invisible: the same five
            # launches were retried every cycle, forever, in silence.
            log(f"  outcome {linha['symbol'] or linha['address'][:10]:<12} unresolved: {r.get('reason')}")
            continue
        store.record_outcome(con, linha["chain"], linha["address"], r.get("peak_multiple"),
                             r.get("minutes_to_peak"), r.get("last_multiple"), r.get("source"), r)
        resumo["matured"] += 1
        log(f"  outcome {linha['symbol'] or linha['address'][:10]:<12} peak {r.get('peak_multiple') or 0:.2f}x"
            f" at minute {r.get('minutes_to_peak') or 0:.0f}")

    resumo["sold"] = check_paper_exits(sources, con)
    store.save_usage(con, [f.budget.report() for f in sources])
    return resumo


def chain_prices(sources, con, fila, lote: dict | None = None) -> dict:
    """The Robinhood positions, priced from the chain, in one request for all.

    DexScreener is a minute behind the chain - measured, watching its number
    climb towards one already read from the logs - and a minute is a long time
    in the only window this project cares about. Where the pool is known, the
    chain answers first and DexScreener stays as the second opinion, which is
    also what turns a violent move into a corroborated one instead of a refused
    one.
    """
    fonte = next((f for f in sources if f.name == "robinhood-rpc"), None)
    if fonte is None:
        return {}
    pools = {}
    for posicao in fila:
        if posicao["chain"] != "robinhood":
            continue
        chave = (posicao["chain"], posicao["address"])
        linha = con.execute("SELECT pool FROM launches WHERE chain=? AND address=?", chave).fetchone()
        pool = linha["pool"] if linha else None
        if not pool:
            # The batch already carries it: DexScreener names the pool in every
            # answer, and a position bought before that was kept would otherwise
            # never be reachable from the chain at all.
            pool = ((lote or {}).get(chave) or {}).get("pool")
            if pool:
                store.remember_pool(con, posicao["chain"], posicao["address"], pool)
        if pool:
            pools[pool.lower()] = chave
    if not pools:
        return {}
    try:
        lidos = fonte.prices(list(pools))
    except SourceError as erro:
        log(f"  [{fonte.name}] the chain feed is unavailable: {erro}")
        return {}
    return {
        pools[pool]: {
            "sources": [fonte.name],
            "prices": {fonte.name: dados["price_usd"]},
            "price_usd": dados["price_usd"],
            "swaps_1m": dados["swaps"],
        }
        for pool, dados in lidos.items() if pool in pools
    }


def merge_reading(lote: dict, cadeia: dict) -> dict:
    """Two readings of one token, kept as two - never averaged into one number.

    `prices` carrying both is what lets a wild move be believed on the spot
    instead of waiting a cycle for the same number to arrive twice.
    """
    if not cadeia:
        return lote or {}
    if not lote:
        return dict(cadeia)
    juntado = dict(lote)
    juntado["prices"] = dict(lote.get("prices") or {}, **cadeia["prices"])
    juntado["sources"] = sorted(set((lote.get("sources") or []) + cadeia["sources"]))
    juntado["price_usd"] = cadeia["price_usd"]
    juntado["swaps_1m"] = cadeia.get("swaps_1m")
    return juntado


def check_paper_exits(sources, con, rapido: bool = False) -> int:
    """Price every open position and apply the exit rule.

    Prices come from the FREE sources only. Spending a metered credit to
    re-price a one-dollar fictitious position would be paying real quota for
    imaginary money.

    A check that produces no price is recorded and said out loud. It used to
    `continue` in silence, and that is how a position sat for four hours
    showing the change it had when it was last readable: nothing in the log,
    a fresh-looking timestamp on the dashboard, and the exit rule never even
    consulted, because the loop gave up before reaching it.

    `rapido` is the pass that runs between cycles, every few seconds, on the
    keyless batch alone: it does not escalate to the paced sources, does not
    write a research row, and says nothing unless it sells something. The point
    of it is that a stop-win checked once every two minutes is a stop-win
    measured in luck - the first three that fired were set at +30% and closed at
    +68%, +54% and +38%, which is the sampling interval and not the rule.
    """
    if not settings.get(con, "paper_trading"):
        return 0
    paper.ensure_schema(con)
    fechadas = 0
    # Perishability again, the same rule the cycle itself is ordered by: the
    # position with the most to lose is priced first, because this walk takes
    # minutes and a gain is the only thing in the list that can evaporate
    # during it.
    fila = paper.exit_queue(con)
    # One request per chain prices the whole list. The paced sources are then
    # asked only about the positions this cannot settle on its own - which is
    # exactly when a second opinion is worth two seconds of waiting.
    lote = hunt.quick_prices(sources, fila, log=log)
    cadeia = chain_prices(sources, con, fila, lote)
    for posicao in fila:
        nome = posicao["symbol"] or posicao["address"][:10]
        chave = (posicao["chain"], posicao["address"])
        instantaneo = merge_reading(lote.get(chave), cadeia.get(chave))
        # The reference is the last price that was BELIEVED, never the peak. A
        # position that multiplied and came back down sits a long way from its
        # own peak, so measuring against the peak made every later reading look
        # like a wild jump - and refused all of them, permanently. One position
        # spent hours refusing the same 423,429x fall that had simply happened.
        referencia = posicao["last_price_usd"] or posicao["entry_price_usd"]
        preco, recusa = paper.believable_price(instantaneo, referencia, posicao["pending_price_usd"])
        if preco is None and not rapido:
            # A wild or missing reading is worth a second opinion - but not
            # every five seconds, and not from the sources that charge for it.
            instantaneo = hunt.cross_check(sources, posicao["chain"], posicao["address"], log=log) or instantaneo
            preco, recusa = paper.believable_price(instantaneo, referencia, posicao["pending_price_usd"])
        if preco is None:
            if rapido:
                continue
            nota = recusa or ("no free source answered" if not instantaneo else
                              f"{', '.join(instantaneo.get('sources') or ['a source'])} answered with no price")
            paper.price_missed(con, posicao, paper.reading(instantaneo), nota)
            log(f"  {nome}: {nota}")
            continue
        pico = paper.price_seen(con, posicao, preco, instantaneo, record=not rapido)
        motivo = paper.rug_reason(con, posicao, preco, instantaneo) or paper.exit_reason(con, posicao, preco, pico)
        if not motivo:
            continue
        resultado = paper.close(con, posicao, preco, motivo)
        fechadas += 1
        log(f"  SOLD {nome:<12} {motivo} -> pnl ${resultado['pnl_usd']:+.2f}")
    return fechadas


def watch(sources, con, ate: float) -> None:
    """Re-price the open positions every few seconds until the next cycle.

    The full cycle is slow because measuring a newborn launch is slow, and an
    open position should not have to wait behind it. This costs one keyless
    request per chain that holds something - 14 positions priced in 0.44s -
    so it can run at seconds instead of minutes without a key or a quota.

    It stops at the appointed time rather than running alongside the cycle: one
    loop, one connection, no threads. The honest consequence is that exits pause
    while a cycle is measuring, so the worst gap is this interval plus a cycle.
    """
    while True:
        intervalo = settings.get(con, "watch_seconds")
        falta = ate - time.monotonic()
        if falta <= 0:
            return
        if intervalo <= 0:
            time.sleep(falta)
            return
        time.sleep(min(intervalo, falta))
        if time.monotonic() >= ate:
            return
        try:
            check_paper_exits(sources, con, rapido=True)
        except KeyboardInterrupt:
            raise
        except Exception as erro:
            log(f"watch failed: {type(erro).__name__}: {erro}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="keep running")
    parser.add_argument("--seconds", type=int, default=0, help="override the configured cycle")
    args = parser.parse_args()

    trava = only_one_runner()
    if trava is None:
        log("another runner is already collecting - this one is stepping aside")
        return

    con = store.connect()
    # The database first: a source built without it believes the month is
    # untouched, and every restart would hand it a fresh allowance.
    sources = build_sources(con)
    if not sources:
        log("no source is configured - copy .env.example to .env and fill in at least one key")
        return
    log(f"sources: {', '.join(f.name for f in sources)}")
    for fonte in sources:
        gasto = fonte.budget.report()
        if gasto["monthly_credits"]:
            log(f"  {fonte.name}: {gasto['spent']} of {gasto['monthly_credits']} credits used this month")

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
        espera_ate = time.monotonic() + (args.seconds or settings.get(con, "cycle_seconds"))
        watch(sources, con, espera_ate)


if __name__ == "__main__":
    main()
