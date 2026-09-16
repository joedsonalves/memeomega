"""Put the Solana addresses back the way the chain writes them.

Every address was lower-cased on the way into the database. On EVM chains that
is correct - hexadecimal is case-insensitive, and one spelling per contract is
what a primary key wants. On Solana it is destruction: base58 is
case-sensitive, so `4rQdXU7eSZZy...` became `4rqdxu7eszzy...`, an address that
does not exist. Four thousand four hundred launches were stored that way.

Nothing failed loudly, because DexScreener happens to match case-insensitively.
What did fail: every Solscan link on the dashboard, every "copy contract"
button, and anything matching exactly - a Solana RPC node, Jupiter - which
would have answered "no such token" and been believed.

The repair asks DexScreener for each stored address and reads the spelling back
out of its answer, because that is the one place that still finds a token under
the mangled name.

    python -m scripts.repair_addresses              # say what would change
    python -m scripts.repair_addresses --apply      # change it

Dry by default on purpose: this rewrites the identity column of eight tables.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import store  # noqa: E402

# every table that names a token, and the column it names it in
TABELAS = ("launches", "vitals", "snapshots", "safety", "outcomes",
           "paper_positions", "paper_trades", "paper_skips")

DEX = "https://api.dexscreener.com/latest/dex/tokens/"
LOTE = 30
PAUSA = 0.25  # comfortably inside DexScreener's 300/min


def spelling_of(enderecos: list[str], chain: str = "solana") -> dict:
    """Ask DexScreener what these tokens are really called. lower -> real."""
    encontrados = {}
    for inicio in range(0, len(enderecos), LOTE):
        parte = enderecos[inicio:inicio + LOTE]
        try:
            pedido = urllib.request.Request(DEX + ",".join(parte),
                                            headers={"User-Agent": "MemeOmega/1.0 (address repair)"})
            with urllib.request.urlopen(pedido, timeout=30) as resposta:
                dados = json.loads(resposta.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as erro:
            print(f"   batch {inicio // LOTE + 1}: {type(erro).__name__} - skipped")
            time.sleep(PAUSA)
            continue
        for par in (dados.get("pairs") or []):
            real = ((par.get("baseToken") or {}).get("address") or "")
            if real:
                encontrados[real.lower()] = real
        time.sleep(PAUSA)
        feito = min(inicio + LOTE, len(enderecos))
        print(f"   asked about {feito}/{len(enderecos)}, recovered {len(encontrados)}", end="\r", flush=True)
    print()
    return encontrados


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="write the corrections")
    parser.add_argument("--chain", default="solana", help="the chain to repair")
    args = parser.parse_args()

    con = store.connect()
    guardados = [linha["address"] for linha in con.execute(
        "SELECT DISTINCT address FROM launches WHERE chain=?", (args.chain,))]
    quebrados = [a for a in guardados if a == a.lower() and a != a.upper()]
    print(f" {len(guardados)} {args.chain} addresses stored, {len(quebrados)} of them all-lowercase")
    if not quebrados:
        print(" nothing to repair")
        return

    print(" asking DexScreener for the real spelling...")
    real_de = spelling_of(quebrados, args.chain)

    corrigir = {a: real_de[a] for a in quebrados if a in real_de and real_de[a] != a}
    perdidos = [a for a in quebrados if a not in real_de]
    print(f"\n {len(corrigir)} addresses to correct, {len(perdidos)} nobody could identify"
          f" (delisted - left as they are, and they stay unreachable)")
    for antigo, novo in list(corrigir.items())[:5]:
        print(f"   {antigo}\n-> {novo}")
    if not corrigir:
        return
    if not args.apply:
        print("\n dry run. Run again with --apply to write it.")
        return

    mudancas = {}
    for tabela in TABELAS:
        n = 0
        for antigo, novo in corrigir.items():
            ja = con.execute(f"SELECT 1 FROM {tabela} WHERE chain=? AND address=? LIMIT 1",
                             (args.chain, novo)).fetchone()
            if ja:
                # the correctly spelled row already exists: merging two histories
                # is a different decision from fixing a spelling, so it is left
                # alone and reported rather than guessed at.
                print(f"   {tabela}: {novo[:12]}... already present, left both")
                continue
            cur = con.execute(f"UPDATE {tabela} SET address=? WHERE chain=? AND address=?",
                              (novo, args.chain, antigo))
            n += cur.rowcount
        mudancas[tabela] = n
    con.commit()

    print("\n rows rewritten:")
    for tabela, n in mudancas.items():
        print(f"   {tabela:<18} {n}")


if __name__ == "__main__":
    main()
