"""Put more fictitious money in the paper wallet.

`PAPER_START_USD` seeds the wallet once, on the day the database is created, and
never again - a wallet is state, not configuration. Changing it in `.env`
afterwards does nothing at all, which is correct and is also exactly what it
looks like when something is broken. This is the way to add money afterwards.

    python -m scripts.fund_paper --to 10000     # top the CASH up to this
    python -m scripts.fund_paper --add 500      # deposit this much
    python -m scripts.fund_paper                # just say where it stands

**A deposit moves `started_usd` by the same amount**, and that is the whole
reason this is a script and not an UPDATE typed by hand. The dashboard reads
profit as equity minus what was started with, so paying in $9,900 without
recording it as a deposit would show up as $9,900 of winnings - the simulation
congratulating itself for money that was handed to it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import paper, settings, store  # noqa: E402


def stand(con) -> dict:
    carteira = paper.wallet(con)
    carteira["equity_usd"] = carteira["cash_usd"] + carteira["cost_in_positions_usd"]
    return carteira


def show(titulo: str, c: dict) -> None:
    print(f"\n {titulo}")
    print(f"   cash                 ${c['cash_usd']:>12,.2f}")
    print(f"   held in {c['open_positions']:>3} positions  ${c['cost_in_positions_usd']:>12,.2f}"
          f"   (at cost, not at market)")
    print(f"   realised pnl         ${c['realized_pnl_usd']:>+12,.2f}")
    print(f"   paid in              ${c['started_usd']:>12,.2f}")


def deposit(con, valor: float) -> None:
    con.execute(
        "UPDATE paper_wallet SET cash_usd = cash_usd + ?, started_usd = started_usd + ?"
        " WHERE id = 1",
        (valor, valor),
    )
    con.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--add", type=float, default=0.0, help="deposit this many dollars")
    parser.add_argument("--to", type=float, default=0.0, help="top the cash up to this figure")
    args = parser.parse_args()

    con = store.connect()
    paper.ensure_schema(con)
    antes = stand(con)
    show("before", antes)

    valor = args.add
    if args.to:
        valor = args.to - antes["cash_usd"]
        if valor <= 0:
            print(f"\n cash is already ${antes['cash_usd']:,.2f}. Taking money back OUT would make "
                  f"every number since the first trade unreadable, so this script will not do it.")
            return
    if valor <= 0:
        print("\n nothing to do. Pass --add or --to.")
        return

    deposit(con, valor)
    depois = stand(con)
    show("after", depois)
    print(f"\n deposited ${valor:,.2f}. `paid in` moved by the same amount, so the dashboard still")
    print(f" reads profit as what the trades earned and not as what was handed to them.")

    stake = settings.get(con, "paper_stake_usd")
    if stake:
        print(f"\n at ${stake:,.2f} a ticket that is {int(depois['cash_usd'] // stake):,} more entries.")


if __name__ == "__main__":
    main()
