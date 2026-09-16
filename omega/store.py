"""Storage: plain sqlite3, no ORM, no dependency to install.

Two decisions worth stating. First, a measurement is never overwritten - every
reading is a new row, because the same launch measured at minute 5 and at minute
30 are different facts and the second does not correct the first. Second, the
raw candles are stored with the measurement, so a counting bug can be fixed
without spending API quota to fetch the same minutes again.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS launches (
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  symbol TEXT,
  name TEXT,
  born_at_ms INTEGER,
  first_seen_ms INTEGER NOT NULL,
  seen_by TEXT NOT NULL,          -- json list: agreement between sources is a signal
  liquidity_usd REAL,
  pool TEXT,
  PRIMARY KEY (chain, address)
);

CREATE TABLE IF NOT EXISTS vitals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  taken_at_ms INTEGER NOT NULL,
  age_minutes REAL,
  source TEXT,
  no_data INTEGER NOT NULL DEFAULT 0,
  reason TEXT,
  bars INTEGER,
  payload TEXT NOT NULL            -- full portrait, raw candles included
);
CREATE INDEX IF NOT EXISTS ix_vitals_token ON vitals (chain, address);

CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  taken_at_ms INTEGER NOT NULL,
  source TEXT NOT NULL,
  payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_snapshots_token ON snapshots (chain, address);

CREATE TABLE IF NOT EXISTS outcomes (
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  measured_at_ms INTEGER NOT NULL,
  peak_multiple REAL,
  minutes_to_peak REAL,
  last_multiple REAL,
  source TEXT,
  payload TEXT,
  PRIMARY KEY (chain, address)
);

CREATE TABLE IF NOT EXISTS safety (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  taken_at_ms INTEGER NOT NULL,
  verdict TEXT NOT NULL,
  tradeable INTEGER NOT NULL,
  payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_safety_token ON safety (chain, address);

CREATE TABLE IF NOT EXISTS outcome_misses (
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0,
  last_try_ms INTEGER NOT NULL,
  reason TEXT,
  PRIMARY KEY (chain, address)
);

CREATE TABLE IF NOT EXISTS api_usage (
  source TEXT NOT NULL,
  month TEXT NOT NULL,
  calls INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (source, month)
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    destino = Path(path or config.DB_PATH)
    destino.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(destino, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def now_ms() -> int:
    return int(time.time() * 1000)


def canonical(address: str) -> str:
    """The contract address, written the one way this project will write it.

    An EVM address is hexadecimal and case-insensitive, so lower-casing it turns
    four spellings of one contract into one row. A Solana address is **base58,
    and case-insensitive it is not**: `4rQdXU7eSZZy...` and
    `4rqdxu7eszzy...` are not the same string, and only the first one exists.

    Lower-casing everything looked tidy and quietly stored 4,401 Solana
    launches under addresses that do not exist. Nothing broke loudly, because
    DexScreener happens to match case-insensitively - but every Solscan link on
    the dashboard was dead, every "copy contract" button handed out a broken
    address, and any provider that matches exactly (Jupiter, an RPC node) would
    have found nothing and been believed.

    See [[rules/Identify a token only by contract address]]: a mangled address
    is not the contract address.
    """
    limpo = (address or "").strip()
    return limpo.lower() if limpo[:2].lower() == "0x" else limpo


def record_launch(con, launch, seen_by: list[str], pool: str | None = None) -> None:
    linha = con.execute(
        "SELECT seen_by FROM launches WHERE chain=? AND address=?",
        (launch.chain, canonical(launch.address)),
    ).fetchone()
    if linha:
        vistos = sorted(set(json.loads(linha["seen_by"])) | set(seen_by))
        con.execute(
            "UPDATE launches SET seen_by=?, symbol=COALESCE(symbol,?), born_at_ms=COALESCE(born_at_ms,?),"
            " liquidity_usd=COALESCE(?, liquidity_usd), pool=COALESCE(pool,?) WHERE chain=? AND address=?",
            (json.dumps(vistos), launch.symbol, launch.born_at_ms, launch.liquidity_usd, pool,
             launch.chain, canonical(launch.address)),
        )
    else:
        con.execute(
            "INSERT INTO launches (chain, address, symbol, name, born_at_ms, first_seen_ms, seen_by, liquidity_usd, pool)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (launch.chain, canonical(launch.address), launch.symbol, launch.name, launch.born_at_ms,
             now_ms(), json.dumps(sorted(set(seen_by))), launch.liquidity_usd, pool),
        )
    con.commit()


def remember_pool(con, chain: str, address: str, pool: str | None) -> None:
    """Keep the pool the first time any source mentions it, and never overwrite.

    Discovery does not always carry it - on Robinhood Chain it never did, which
    left every per-pool source unable to answer for the chain that matters most.
    """
    if not pool:
        return
    con.execute(
        "UPDATE launches SET pool=COALESCE(pool,?) WHERE chain=? AND address=?",
        (pool, chain, canonical(address)),
    )
    con.commit()


def record_vitals(con, chain: str, address: str, vitals, age_minutes: float | None) -> None:
    con.execute(
        "INSERT INTO vitals (chain, address, taken_at_ms, age_minutes, source, no_data, reason, bars, payload)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (chain, canonical(address), now_ms(), age_minutes, vitals.source, int(vitals.no_data),
         vitals.reason, vitals.bars, json.dumps(vitals.as_dict())),
    )
    con.commit()


def record_snapshot(con, chain: str, address: str, payload: dict) -> None:
    con.execute(
        "INSERT INTO snapshots (chain, address, taken_at_ms, source, payload) VALUES (?,?,?,?,?)",
        (chain, canonical(address), now_ms(), payload.get("source", "?"), json.dumps(payload)),
    )
    con.commit()


def record_outcome_miss(con, chain: str, address: str, reason: str | None) -> None:
    """Remember that this one could not be answered, and when.

    Without it the queue is `ORDER BY born_at_ms LIMIT 5`, which is the same
    five launches every cycle for as long as they keep failing - and the thirty
    behind them are never reached at all. A failure that is not written down is
    a failure that repeats.
    """
    con.execute(
        "INSERT INTO outcome_misses (chain, address, tries, last_try_ms, reason) VALUES (?,?,1,?,?)"
        " ON CONFLICT(chain, address) DO UPDATE SET tries = tries + 1,"
        " last_try_ms = excluded.last_try_ms, reason = excluded.reason",
        (chain, canonical(address), now_ms(), reason),
    )
    con.commit()


def pending_outcomes(con, mature_before_ms: int, limit: int = 5, retry_after_ms: int = 3_600_000) -> list:
    """Matured launches that still have no outcome, least recently tried first.

    Something that has never been tried goes ahead of something that failed an
    hour ago, and something that failed a minute ago waits. A launch nobody can
    resolve should cost one attempt an hour, not one attempt a cycle forever.
    """
    return con.execute(
        "SELECT l.* FROM launches l"
        " LEFT JOIN outcome_misses m ON m.chain=l.chain AND m.address=l.address"
        " WHERE l.born_at_ms <= ?"
        " AND NOT EXISTS (SELECT 1 FROM outcomes o WHERE o.chain=l.chain AND o.address=l.address)"
        " AND EXISTS (SELECT 1 FROM vitals v WHERE v.chain=l.chain AND v.address=l.address"
        "             AND v.no_data=0)"
        " AND COALESCE(m.last_try_ms, 0) <= ?"
        " ORDER BY COALESCE(m.last_try_ms, 0), l.born_at_ms LIMIT ?",
        (mature_before_ms, now_ms() - retry_after_ms, limit),
    ).fetchall()


def record_outcome(con, chain: str, address: str, peak: float | None, minutes_to_peak: float | None,
                   last: float | None, source: str | None, payload: dict | None = None) -> None:
    con.execute(
        "INSERT OR REPLACE INTO outcomes (chain, address, measured_at_ms, peak_multiple, minutes_to_peak,"
        " last_multiple, source, payload) VALUES (?,?,?,?,?,?,?,?)",
        (chain, canonical(address), now_ms(), peak, minutes_to_peak, last, source, json.dumps(payload or {})),
    )
    con.commit()


def record_safety(con, chain: str, address: str, assessment) -> None:
    """Every assessment is kept, including the ones that could not decide.

    A token that came back UNKNOWN twice and CLEAN once is a different story
    from one that was always CLEAN, and only the history tells them apart.
    """
    con.execute(
        "INSERT INTO safety (chain, address, taken_at_ms, verdict, tradeable, payload) VALUES (?,?,?,?,?,?)",
        (chain, canonical(address), now_ms(), assessment.verdict, int(assessment.tradeable),
         json.dumps(assessment.as_dict())),
    )
    con.commit()


def save_usage(con, reports: list[dict]) -> None:
    from datetime import datetime, timezone

    mes = datetime.now(timezone.utc).strftime("%Y-%m")
    for r in reports:
        con.execute(
            "INSERT INTO api_usage (source, month, calls) VALUES (?,?,?)"
            " ON CONFLICT(source, month) DO UPDATE SET calls=excluded.calls",
            (r["source"], mes, r["spent"]),
        )
    con.commit()


def pending_measurement(con, max_age_minutes: float, limit: int = 25,
                        min_age_minutes: float = 0.0) -> list[sqlite3.Row]:
    """Launches never measured yet, youngest first - the portrait is perishable.

    A birth in the FUTURE is bad data, never a very new token: it means a source
    reported a naive timestamp and somebody read it in local time. Asking for
    candles from a minute that has not happened returns nothing, and "nothing"
    would be filed as "this launch never traded".
    """
    oldest = now_ms() - int(max_age_minutes * 60_000)
    # young enough to still matter, old enough for the window to exist
    newest = now_ms() - int(min_age_minutes * 60_000)
    return con.execute(
        "SELECT * FROM launches l"
        " WHERE l.born_at_ms IS NOT NULL AND l.born_at_ms BETWEEN ? AND ?"
        " AND NOT EXISTS (SELECT 1 FROM vitals v WHERE v.chain=l.chain AND v.address=l.address AND v.no_data=0)"
        " ORDER BY l.born_at_ms DESC LIMIT ?",
        (oldest, newest, limit),
    ).fetchall()


def pending_by_chain(con, chains, max_age_minutes: float, min_age_minutes: float,
                     per_chain: int) -> list:
    """The measurement queue, shared fairly between chains.

    Taking the youngest launches overall sounds neutral and is not: Robinhood
    Chain produces a launch every few seconds while Base produces one every few
    minutes, so a global "youngest first" gave Robinhood every slot and the
    other chains were never measured at all. The dashboard showed one chain and
    it looked like a coverage problem - it was a queue problem.
    """
    saida = []
    for chain in chains:
        oldest = now_ms() - int(max_age_minutes * 60_000)
        newest = now_ms() - int(min_age_minutes * 60_000)
        saida.extend(con.execute(
            "SELECT * FROM launches l"
            " WHERE l.chain = ? AND l.born_at_ms IS NOT NULL AND l.born_at_ms BETWEEN ? AND ?"
            " AND NOT EXISTS (SELECT 1 FROM vitals v WHERE v.chain=l.chain AND v.address=l.address"
            "                 AND v.no_data=0)"
            " ORDER BY l.born_at_ms DESC LIMIT ?",
            (chain, oldest, newest, per_chain),
        ).fetchall())
    return saida


def suspicious_births(con) -> int:
    """How many launches claim to be born in the future - a data-quality alarm."""
    return con.execute(
        "SELECT COUNT(*) FROM launches WHERE born_at_ms > ?", (now_ms() + 60_000,)
    ).fetchone()[0]
