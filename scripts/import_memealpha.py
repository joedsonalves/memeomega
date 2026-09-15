"""Carry the measured launches over from MemeAlpha, without carrying its code.

What comes across is evidence, not implementation: every launch that was
observed there, the early portraits that still have their raw candles, and the
outcomes resolved from candles. Roughly 1,400 launches with a known ending is
not something worth re-collecting from zero, and it is what makes a threshold
argueable on day one instead of in a week.

Two things are done deliberately on the way in:

* **Portraits are recomputed, not copied.** The raw candles travel with each
  old measurement, so they are re-measured with THIS project's `vitals`, under
  the bucket rule and the timestamp rule. A number produced by the old code and
  filed next to numbers produced by the new one would be a quiet lie.
* **What could not be measured stays unmeasured.** Rows marked "too late",
  "no candle" or "no birth" are imported as launches without vitals, never as
  volume zero.

    python -m scripts.import_memealpha --source "C:/.../MemeAlpha/data/memealpha.db"
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from omega import store  # noqa: E402
from omega.vitals import Candle, measure  # noqa: E402

PADRAO = Path(
    r"C:\JOEDSON\CANAIS YT\MEU PROJETOS - PROGRAMAS\MemeAlpha\MemeAlpha\data\memealpha.db"
)


def _ms(texto) -> int | None:
    """MemeAlpha stores naive UTC datetimes. Naive means UTC here too."""
    if not texto:
        return None
    from datetime import datetime

    try:
        quando = datetime.fromisoformat(str(texto))
    except ValueError:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return int(quando.timestamp() * 1000)


class Antigo:
    """A launch as MemeAlpha recorded it, shaped like MemeOmega expects."""

    def __init__(self, linha):
        self.chain = linha["chain"]
        self.address = linha["contract_address"]
        self.symbol = linha["symbol"]
        self.name = None
        self.born_at_ms = _ms(linha["launched_at"]) or _ms(linha["descoberto_em"])
        self.liquidity_usd = linha["liquidez_inicial_usd"]
        self.raw = {}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=PADRAO)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    if not args.source.exists():
        print(f"MemeAlpha database not found at {args.source}")
        return

    origem = sqlite3.connect(f"file:{args.source}?mode=ro", uri=True)
    origem.row_factory = sqlite3.Row
    destino = store.connect()

    consulta = """
        SELECT o.*, t.chain, t.contract_address, t.symbol, t.launched_at, t.launch_factory_name
        FROM launch_observations o JOIN tokens t ON t.id = o.token_id
        ORDER BY o.descoberto_em
    """
    linhas = origem.execute(consulta).fetchall()
    if args.limit:
        linhas = linhas[: args.limit]

    contas = {"launches": 0, "vitals": 0, "outcomes": 0, "portraits_recomputed": 0, "unmeasurable": 0}

    for linha in linhas:
        lancamento = Antigo(linha)
        if not lancamento.address:
            continue
        store.record_launch(destino, lancamento, ["memealpha"], pool=None)
        contas["launches"] += 1

        # the early portrait, re-measured from the raw candles it carries
        bruto = linha["sinais_iniciais"]
        if bruto:
            try:
                dados = json.loads(bruto) or {}
            except (TypeError, ValueError):
                dados = {}
            if not isinstance(dados, dict):
                dados = {}
            velas_cruas = dados.get("velas") or []
            if velas_cruas and lancamento.born_at_ms:
                velas = [
                    Candle(ts_ms=int(v["t"]), close=v.get("c"), volume=v.get("v") or 0.0)
                    for v in velas_cruas
                    if v.get("t")
                ]
                vitais = measure(velas, lancamento.born_at_ms, source="memealpha/mobula")
                idade = None
                if linha["sinais_iniciais_em"] and lancamento.born_at_ms:
                    idade = (_ms(linha["sinais_iniciais_em"]) - lancamento.born_at_ms) / 60_000
                store.record_vitals(destino, lancamento.chain, lancamento.address, vitais, idade)
                contas["vitals"] += 1
                contas["portraits_recomputed"] += 1
            else:
                contas["unmeasurable"] += 1

        # the ending, which is what makes the portrait worth anything
        if linha["pico_mult"]:
            store.record_outcome(
                destino,
                lancamento.chain,
                lancamento.address,
                peak=linha["pico_mult"],
                minutes_to_peak=(linha["horas_ate_pico"] * 60.0) if linha["horas_ate_pico"] else None,
                last=(linha["preco_ultimo_usd"] / linha["preco_inicial_usd"])
                if (linha["preco_ultimo_usd"] and linha["preco_inicial_usd"])
                else None,
                source="memealpha",
                payload={"launchpad": linha["launchpad"], "origin": linha["fonte"]},
            )
            contas["outcomes"] += 1

    print("imported from MemeAlpha:")
    for chave, valor in contas.items():
        print(f"   {chave:<22} {valor}")

    with_outcome = destino.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0]
    winners = destino.execute("SELECT COUNT(*) FROM outcomes WHERE peak_multiple >= 2").fetchone()[0]
    print(f"\n   outcomes in the database: {with_outcome} ({winners} reached 2x or more)")


if __name__ == "__main__":
    main()
