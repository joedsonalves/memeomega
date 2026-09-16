"""Where the hunt stands, in one screen.

    python -m scripts.status
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from omega import review, store  # noqa: E402
from omega.registry import build_sources  # noqa: E402


def main() -> None:
    con = store.connect()
    contar = lambda sql, *p: con.execute(sql, p).fetchone()[0]  # noqa: E731

    lancamentos = contar("SELECT COUNT(*) FROM launches")
    medidos = contar("SELECT COUNT(DISTINCT address) FROM vitals WHERE no_data=0")
    sem_dado = contar("SELECT COUNT(DISTINCT address) FROM vitals WHERE no_data=1")
    resultados = contar("SELECT COUNT(*) FROM outcomes")

    print("=" * 66)
    print(" MemeOmega - hunting for the launch that goes somewhere")
    print("=" * 66)
    print(f" launches seen      {lancamentos}")
    print(f" first-minutes read {medidos}   (unreadable: {sem_dado})")
    print(f" outcomes resolved  {resultados}")

    print("\n By chain")
    for linha in con.execute("SELECT chain, COUNT(*) n FROM launches GROUP BY chain ORDER BY n DESC"):
        print(f"   {linha['chain']:<12} {linha['n']}")

    print("\n Agreement between sources (how many saw the same launch)")
    contagem = {}
    for linha in con.execute("SELECT seen_by FROM launches"):
        quantos = len(json.loads(linha["seen_by"]))
        contagem[quantos] = contagem.get(quantos, 0) + 1
    for quantos in sorted(contagem, reverse=True):
        print(f"   seen by {quantos} source(s): {contagem[quantos]}")

    print("\n Loudest first minutes recorded")
    consulta = """
        SELECT l.symbol, l.chain, v.payload, v.age_minutes
        FROM vitals v JOIN launches l ON l.chain=v.chain AND l.address=v.address
        WHERE v.no_data=0 ORDER BY json_extract(v.payload, '$.windows.5.volume_usd') DESC LIMIT 8
    """
    try:
        for linha in con.execute(consulta):
            dados = json.loads(linha["payload"])
            janela = (dados.get("windows") or {}).get("5") or {}
            print(f"   {(linha['symbol'] or '?'):<12} {linha['chain']:<10}"
                  f" vol5m ${janela.get('volume_usd', 0):>10,.0f}"
                  f" silent {janela.get('silent_minutes')}/5"
                  f" peak {janela.get('peak_multiple') or 0:.2f}x")
    except Exception as erro:
        print(f"   (could not rank: {erro})")

    print("\n API budget this month")
    for fonte in build_sources(con):
        linha = con.execute(
            "SELECT calls FROM api_usage WHERE source=? ORDER BY month DESC LIMIT 1", (fonte.name,)
        ).fetchone()
        gasto = linha["calls"] if linha else 0
        teto = fonte.budget.monthly_credits
        print(f"   {fonte.name:<14} {gasto:>6} used" + (f" of {teto}" if teto else " (no monthly cap)"))
    achados = review.run(con)
    print("")
    if achados:
        print(" What looks wrong right now")
        for a in achados:
            print(f"   [{a.level}] {a.title}")
            print(f"       {a.detail}")
    else:
        print(" Nothing looks wrong right now.")
    print("=" * 66)


if __name__ == "__main__":
    main()
