"""Paper trading: a fictitious $100 that buys nothing and teaches everything.

No wallet, no key, no chain interaction - this only writes rows. What it buys
is the answer to a question no amount of observation gives on its own: of the
launches that looked alive in their first five minutes, what would actually have
happened to the money?

The friction is modelled rather than ignored, because at this size it decides
the result: a $1 entry pays gas twice and a DEX fee twice, which is roughly 11%
that the trade has to win back before the first cent of profit. A simulation
that skips that is a simulation that flatters itself.

The exit rule is the one stated for this strategy: hold with no exit at all
until **+3000%**, then tolerate giving back **half of everything gained above
that line**. With the defaults, a peak of +5000% closes at +4000% and a peak of
+10000% closes at +6500%. It is deliberately a lottery-ticket rule, and the
measured base rate says it will almost never fire - which is exactly the thing
worth finding out with fake money instead of real.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from . import config, safety as safety_mod, settings, store

# --- what a trade costs, modelled ---
DEX_FEE_PCT = 0.005          # each leg
GAS_USD_PER_LEG = 0.05       # measured on Robinhood Chain
SLIPPAGE_CAP = 0.5


@dataclass
class Decision:
    taken: bool
    reason: str
    detail: dict | None = None


def ensure_schema(con) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS paper_wallet (
          id INTEGER PRIMARY KEY CHECK (id = 1),
          cash_usd REAL NOT NULL,
          started_usd REAL NOT NULL,
          created_at_ms INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS paper_positions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          chain TEXT NOT NULL,
          address TEXT NOT NULL,
          symbol TEXT,
          quantity REAL NOT NULL,
          entry_price_usd REAL NOT NULL,
          cost_usd REAL NOT NULL,
          gas_paid_usd REAL NOT NULL DEFAULT 0,
          peak_price_usd REAL,
          opened_at_ms INTEGER NOT NULL,
          closed_at_ms INTEGER,
          open_reason TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_positions_open ON paper_positions (closed_at_ms);

        CREATE TABLE IF NOT EXISTS paper_trades (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          chain TEXT NOT NULL,
          address TEXT NOT NULL,
          symbol TEXT,
          side TEXT NOT NULL,
          at_ms INTEGER NOT NULL,
          price_usd REAL NOT NULL,
          quantity REAL NOT NULL,
          usd REAL NOT NULL,
          fee_usd REAL NOT NULL,
          gas_usd REAL NOT NULL,
          pnl_usd REAL,
          reason TEXT,
          payload TEXT
        );

        CREATE TABLE IF NOT EXISTS paper_skips (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          chain TEXT NOT NULL,
          address TEXT NOT NULL,
          at_ms INTEGER NOT NULL,
          reason TEXT NOT NULL,
          detail TEXT
        );
        """
    )
    linha = con.execute("SELECT 1 FROM paper_wallet WHERE id = 1").fetchone()
    if linha is None:
        con.execute(
            "INSERT INTO paper_wallet (id, cash_usd, started_usd, created_at_ms) VALUES (1, ?, ?, ?)",
            (config.PAPER_START_USD, config.PAPER_START_USD, store.now_ms()),
        )
    con.commit()


def wallet(con) -> dict:
    linha = con.execute("SELECT * FROM paper_wallet WHERE id = 1").fetchone()
    abertas = con.execute(
        "SELECT COUNT(*) n, COALESCE(SUM(cost_usd), 0) custo FROM paper_positions WHERE closed_at_ms IS NULL"
    ).fetchone()
    realizado = con.execute(
        "SELECT COALESCE(SUM(pnl_usd), 0) FROM paper_trades WHERE side = 'sell'"
    ).fetchone()[0]
    return {
        "cash_usd": linha["cash_usd"],
        "started_usd": linha["started_usd"],
        "open_positions": abertas["n"],
        "cost_in_positions_usd": abertas["custo"],
        "realized_pnl_usd": realizado,
    }


def open_positions(con) -> list:
    return con.execute(
        "SELECT * FROM paper_positions WHERE closed_at_ms IS NULL ORDER BY opened_at_ms DESC"
    ).fetchall()


def _slippage(size_usd: float, liquidity_usd: float | None) -> float:
    """Price impact ~= order / (2 x pool). No liquidity reported means assume bad."""
    if not liquidity_usd or liquidity_usd <= 0:
        return 0.05
    return min(size_usd / (2 * liquidity_usd), SLIPPAGE_CAP)


def _skip(con, chain: str, address: str, reason: str, detail: dict | None = None) -> Decision:
    con.execute(
        "INSERT INTO paper_skips (chain, address, at_ms, reason, detail) VALUES (?,?,?,?,?)",
        (chain, address.lower(), store.now_ms(), reason, json.dumps(detail or {})),
    )
    con.commit()
    return Decision(False, reason, detail)


def maybe_enter(con, chain: str, address: str, symbol: str | None, vitals, assessment,
                snapshot: dict | None = None) -> Decision:
    """The entry rule, in one place, with every refusal recorded.

    Refusals are stored on purpose: "why did it not buy this one" is a question
    that gets asked constantly, and reconstructing the answer later from logs is
    how people end up guessing.
    """
    if not settings.get(con, "paper_trading"):
        return Decision(False, "paper trading is off")

    snapshot = snapshot or {}
    ensure_schema(con)

    if assessment.verdict == safety_mod.BLOCKED:
        return _skip(con, chain, address, "safety: BLOCKED", assessment.as_dict())
    if assessment.verdict == safety_mod.SUSPECT and settings.get(con, "safety_block_on_suspect"):
        return _skip(con, chain, address, "safety: SUSPECT refused", assessment.as_dict())

    # Fictitious money, so SUSPECT and UNKNOWN are allowed through and marked -
    # otherwise nothing on Robinhood Chain could ever be studied, since
    # honeypot.is does not answer there. THIS IS THE LINE THAT CHANGES when the
    # money stops being fake: then only CLEAN passes.
    if vitals.no_data:
        return _skip(con, chain, address, "no measurement", {"reason": vitals.reason})

    janela = vitals.window(5)
    if janela is None:
        return _skip(con, chain, address, "no 5-minute window")
    if not janela.complete:
        # the window has not elapsed yet - refusing here is not caution, it is
        # arithmetic: there is nothing to judge
        return _skip(con, chain, address, "window not elapsed yet",
                     {"elapsed_minutes": janela.elapsed_minutes})
    piso = settings.get(con, "paper_min_volume_5m")
    if janela.volume_usd < piso:
        return _skip(con, chain, address, "too quiet",
                     {"volume_5m": janela.volume_usd, "floor": piso})
    limite_mudos = settings.get(con, "paper_max_silent_minutes")
    if janela.silent_minutes > limite_mudos:
        return _skip(con, chain, address, "too many silent minutes",
                     {"silent": janela.silent_minutes, "limit": limite_mudos})

    # Volume says somebody is trading. These two say which way, and skipping
    # them bought a launch that traded $24,449 while falling 47% from its own
    # first bar.
    pico_minimo = settings.get(con, "paper_min_peak_multiple")
    if pico_minimo and (janela.peak_multiple or 0) < pico_minimo:
        return _skip(con, chain, address, "loud but going nowhere",
                     {"peak_multiple": janela.peak_multiple, "floor": pico_minimo})

    queda_maxima = settings.get(con, "paper_max_drawdown")
    movimento = vitals.move_from_open()
    if queda_maxima and movimento is not None and movimento < (1 - queda_maxima):
        return _skip(con, chain, address, "already being sold into",
                     {"move_from_open": movimento, "limit": 1 - queda_maxima})

    ja_aberta = con.execute(
        "SELECT 1 FROM paper_positions WHERE chain=? AND address=? AND closed_at_ms IS NULL",
        (chain, address.lower()),
    ).fetchone()
    if ja_aberta:
        return _skip(con, chain, address, "already holding it")

    abertas = con.execute(
        "SELECT COUNT(*) FROM paper_positions WHERE closed_at_ms IS NULL"
    ).fetchone()[0]
    teto_posicoes = settings.get(con, "paper_max_positions")
    if teto_posicoes and abertas >= teto_posicoes:
        return _skip(con, chain, address, "position limit reached", {"open": abertas})

    # Identity is the contract - but holding four contracts that share one name
    # is four tickets on the same wave, and usually the same deployer running a
    # copy farm. Seen: the same meme bought four times across two chains, the
    # addresses ending in matching vanity suffixes.
    teto_simbolo = settings.get(con, "paper_max_per_symbol")
    if teto_simbolo and symbol:
        iguais = con.execute(
            "SELECT COUNT(*) FROM paper_positions WHERE symbol=? AND closed_at_ms IS NULL",
            (symbol,),
        ).fetchone()[0]
        if iguais >= teto_simbolo:
            return _skip(con, chain, address, "already holding this name",
                         {"symbol": symbol, "held": iguais, "limit": teto_simbolo})

    preco = snapshot.get("price_usd")
    if not preco and vitals.candles:
        preco = next((c.close for c in reversed(vitals.candles) if c.close), None)
    if not preco:
        return _skip(con, chain, address, "no price to enter at")

    carteira = wallet(con)
    stake = min(settings.get(con, "paper_stake_usd"), carteira["cash_usd"] - GAS_USD_PER_LEG)
    if stake <= 0:
        return _skip(con, chain, address, "out of cash", {"cash": carteira["cash_usd"]})

    derrapagem = _slippage(stake, snapshot.get("liquidity_usd"))
    preco_execucao = preco * (1 + derrapagem) * (1 + DEX_FEE_PCT)
    quantidade = stake / preco_execucao
    taxa = stake * DEX_FEE_PCT

    motivo = (f"first 5 minutes: ${janela.volume_usd:,.0f} traded, {janela.silent_minutes} silent, "
              f"safety {assessment.verdict}")

    con.execute(
        "INSERT INTO paper_positions (chain, address, symbol, quantity, entry_price_usd, cost_usd,"
        " gas_paid_usd, peak_price_usd, opened_at_ms, open_reason) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (chain, address.lower(), symbol, quantidade, preco_execucao, stake,
         GAS_USD_PER_LEG, preco_execucao, store.now_ms(), motivo),
    )
    con.execute(
        "INSERT INTO paper_trades (chain, address, symbol, side, at_ms, price_usd, quantity, usd,"
        " fee_usd, gas_usd, pnl_usd, reason, payload) VALUES (?,?,?,'buy',?,?,?,?,?,?,NULL,?,?)",
        (chain, address.lower(), symbol, store.now_ms(), preco_execucao, quantidade, stake,
         taxa, GAS_USD_PER_LEG, motivo, json.dumps({"safety": assessment.as_dict(),
                                                    "vitals": vitals.as_dict().get("windows")})),
    )
    con.execute("UPDATE paper_wallet SET cash_usd = cash_usd - ? WHERE id = 1", (stake + GAS_USD_PER_LEG,))
    con.commit()
    return Decision(True, motivo, {"stake_usd": stake, "price": preco_execucao})


#: A reading this far from the last known price is not believed on its own.
#: It has to be corroborated by a second source - because the whole point of
#: this project is a token that multiplies, so a hard ceiling would reject
#: exactly the event being hunted.
PRICE_SANITY_RATIO = 50.0


def believable_price(snapshot: dict, last_known: float | None) -> tuple[float | None, str | None]:
    """The price to use, and why another one was refused.

    A position showed a peak of 2,295,235x because one reading came back at
    $72.20 for a token trading at $0.000031 - a different token entirely, or a
    cached answer for one. The peak only ever rises, so a single bad number
    poisons it permanently.

    Corroboration decides it: a wild move confirmed by two sources is believed,
    because that is the event this project exists to catch. Alone, it is not.
    """
    precos = (snapshot or {}).get("prices") or {}
    if not precos:
        valor = (snapshot or {}).get("price_usd")
        return (valor, None) if valor else (None, None)

    valores = sorted(precos.values())
    mediana = valores[len(valores) // 2]
    if not last_known:
        return mediana, None

    razao = max(mediana / last_known, last_known / mediana) if mediana and last_known else 1.0
    if razao < PRICE_SANITY_RATIO:
        return mediana, None

    # wild move: believe it only if two sources say the same thing
    if len(valores) >= 2 and max(valores) / min(valores) < 2.0:
        return mediana, None
    return last_known, (
        f"refused a {razao:,.0f}x price jump reported by "
        f"{', '.join(precos)} without corroboration ({precos})"
    )


def rug_reason(con, position, price: float, snapshot: dict | None) -> str | None:
    """Has the pool been pulled? A different question from "has it gone down".

    Holding a rugged token is not holding a position, it is holding nothing, and
    the hold-to-target rule cannot help because the target will never arrive.
    Measured on day one: two copies of the same meme went from $25,835 of
    liquidity to zero within fifteen minutes of purchase, both confirmed by two
    independent sources, and both positions simply sat there.
    """
    if not settings.get(con, "paper_rug_exit"):
        return None
    snapshot = snapshot or {}
    piso = settings.get(con, "paper_rug_liquidity_usd")

    liquidez = snapshot.get("liquidity_usd")
    if liquidez is not None and liquidez < piso:
        return f"the pool is gone (liquidity ${liquidez:,.0f})"

    entrada = position["entry_price_usd"]
    if entrada and price < entrada * 0.01 and not snapshot.get("buys_5m"):
        return f"price at {price / entrada:.4%} of entry with nobody buying"
    return None


def exit_reason(con, position, price: float, peak: float) -> str | None:
    """Hold until the target, then give back half of the excess. Nothing else.

    floor = target + (peak_gain - target) x (1 - giveback)
    """
    entrada = position["entry_price_usd"]
    if not entrada:
        return None
    variacao = (price - entrada) / entrada
    ganho_pico = (max(peak, price) - entrada) / entrada

    stop = settings.get(con, "paper_stop_loss_pct")
    if stop < 0 and variacao <= stop:
        return f"stop-loss ({variacao:.0%})"
    tempo = settings.get(con, "paper_time_stop_hours")
    if tempo > 0:
        horas = (store.now_ms() - position["opened_at_ms"]) / 3_600_000
        if horas > tempo:
            return f"time-stop ({horas:.1f}h)"

    alvo = settings.get(con, "paper_target_pct")
    if ganho_pico < alvo:
        return None
    piso = alvo + (ganho_pico - alvo) * (1 - settings.get(con, "paper_giveback_pct"))
    if variacao <= piso:
        return (f"target reached and given back: peak +{ganho_pico:.0%}, now {variacao:+.0%}, "
                f"floor +{piso:.0%}")
    return None


def close(con, position, price: float, reason: str) -> dict:
    derrapagem = _slippage(position["quantity"] * price, None)
    preco_execucao = price * (1 - derrapagem) * (1 - DEX_FEE_PCT)
    recebido = position["quantity"] * preco_execucao
    gas_total = (position["gas_paid_usd"] or 0) + GAS_USD_PER_LEG
    pnl = recebido - position["cost_usd"] - gas_total

    con.execute(
        "INSERT INTO paper_trades (chain, address, symbol, side, at_ms, price_usd, quantity, usd,"
        " fee_usd, gas_usd, pnl_usd, reason, payload) VALUES (?,?,?,'sell',?,?,?,?,?,?,?,?,?)",
        (position["chain"], position["address"], position["symbol"], store.now_ms(), preco_execucao,
         position["quantity"], recebido, recebido * DEX_FEE_PCT, GAS_USD_PER_LEG, pnl, reason, "{}"),
    )
    con.execute("UPDATE paper_positions SET closed_at_ms = ? WHERE id = ?", (store.now_ms(), position["id"]))
    con.execute("UPDATE paper_wallet SET cash_usd = cash_usd + ? WHERE id = 1",
                (recebido - GAS_USD_PER_LEG,))
    con.commit()
    return {"pnl_usd": pnl, "received_usd": recebido, "reason": reason}
