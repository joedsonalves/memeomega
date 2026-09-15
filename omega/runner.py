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

from . import config, hunt, outcome, safety, store
from .registry import build_sources

# Only tokens younger than this get a portrait - after it, the window the
# project cares about has already closed.
PORTRAIT_MAX_AGE_MINUTES = 20.0
# Server-side floor for Codex discovery. Zero would return every launch and
# spend the quota describing the graveyard.
DISCOVERY_MIN_VOLUME_5M = 50.0


def log(mensagem: str) -> None:
    carimbo = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{carimbo}] {mensagem}", flush=True)


def cycle(sources, con) -> dict:
    resumo = {"discovered": 0, "measured": 0, "no_data": 0, "matured": 0}

    for chain in config.CHAINS:
        achados = hunt.discover(sources, chain, limit=25, min_volume_5m=DISCOVERY_MIN_VOLUME_5M, log=log)
        for item in achados.values():
            lancamento = item["launch"]
            store.record_launch(con, lancamento, item["seen_by"], pool=lancamento.raw.get("pool"))
        resumo["discovered"] += len(achados)
        if achados:
            log(f"{chain}: {len(achados)} launches seen")

    # the perishable half
    for linha in store.pending_measurement(con, PORTRAIT_MAX_AGE_MINUTES, limit=12):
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
        avaliacao = safety.assess(linha["chain"], linha["address"], instantaneo)
        store.record_safety(con, linha["chain"], linha["address"], avaliacao)
        resumo.setdefault("safety", {})
        resumo["safety"][avaliacao.verdict] = resumo["safety"].get(avaliacao.verdict, 0) + 1

        log(
            f"  {linha['symbol'] or linha['address'][:10]:<12} [{vitais.source}] "
            f"vol5m ${janela.volume_usd:>9,.0f} traded {janela.minutes_traded}/5 "
            f"silent {janela.silent_minutes} peak {janela.peak_multiple or 0:.2f}x "
            f"| safety {avaliacao.verdict}"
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

    store.save_usage(con, [f.budget.report() for f in sources])
    return resumo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="keep running")
    parser.add_argument("--seconds", type=int, default=config.CYCLE_SECONDS)
    args = parser.parse_args()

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
        time.sleep(args.seconds)


if __name__ == "__main__":
    main()
