"""Configuration from the environment, with no third-party dependency.

Reading a .env by hand is a dozen lines and removes an install step from a
project whose whole point is to run unattended.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env(path: Path | None = None) -> None:
    arquivo = path or ROOT / ".env"
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip())


load_env()


def text(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def number(name: str, default: int) -> int:
    try:
        return int(float(text(name) or default))
    except ValueError:
        return default


MOBULA_API_KEY = text("MOBULA_API_KEY")
MOBULA_MONTHLY_CREDITS = number("MOBULA_MONTHLY_CREDITS", 10_000)
CODEX_API_KEY = text("CODEX_API_KEY")
CODEX_MONTHLY_CREDITS = number("CODEX_MONTHLY_CREDITS", 10_000)
BIRDEYE_API_KEY = text("BIRDEYE_API_KEY")
BIRDEYE_RPM = number("BIRDEYE_RPM", 60)
# Birdeye does not bill in requests, it bills in COMPUTE UNITS: the free plan
# gets 30,000 a month, and OHLCV is one of the expensive calls. Treating it as
# "60 requests a minute, no month" is what spent the allowance in a day and then
# answered HTTP 400 to everything for hours. The two numbers below turn the
# allowance into a monthly call budget the pacing can work with; the per-call
# figure is an estimate until it is measured against a live quota.
BIRDEYE_MONTHLY_CU = number("BIRDEYE_MONTHLY_CU", 30_000)
BIRDEYE_CU_PER_CALL = max(1, number("BIRDEYE_CU_PER_CALL", 30))
GECKOTERMINAL_RPM = number("GECKOTERMINAL_RPM", 30)
# Robinhood Chain is read straight from its public RPC endpoints: no key, no
# month, only good manners.
ROBINHOOD_RPC_RPM = number("ROBINHOOD_RPC_RPM", 600)
DEXSCREENER_RPM = number("DEXSCREENER_RPM", 300)

DB_PATH = ROOT / text("OMEGA_DB_PATH", "data/memeomega.db")
CYCLE_SECONDS = number("OMEGA_CYCLE_SECONDS", 120)

# --- paper trading: fictitious money, no wallet, no chain interaction ---
PAPER_TRADING = text("PAPER_TRADING", "true").lower() in ("1", "true", "yes", "on")
# Seeds the wallet ONCE, on the day the database is created. Changing it later
# does nothing, which is correct - a wallet is state - and is also exactly what a
# broken setting looks like. `scripts.fund_paper` is how money is added after.
PAPER_START_USD = float(text("PAPER_START_USD", "100") or 100)
PAPER_STAKE_USD = float(text("PAPER_STAKE_USD", "1") or 1)
PAPER_MAX_POSITIONS = number("PAPER_MAX_POSITIONS", 25)
# Entry: the first-five-minutes rule. The floor is a guess on purpose - finding
# the number that belongs here is what this whole project is for.
PAPER_MIN_VOLUME_5M = float(text("PAPER_MIN_VOLUME_5M", "2000") or 2000)
PAPER_MAX_SILENT_MINUTES = number("PAPER_MAX_SILENT_MINUTES", 3)
# Exit: hold to the target, then give back half of everything above it.
# 30.0 = +3000%. Peak +5000% closes at +4000%; peak +10000% closes at +6500%.
PAPER_TARGET_PCT = float(text("PAPER_TARGET_PCT", "30") or 30)
PAPER_GIVEBACK_PCT = float(text("PAPER_GIVEBACK_PCT", "0.5") or 0.5)
# A stop-win above zero REPLACES the two lines above: take the gain and leave.
PAPER_STOP_WIN_PCT = float(text("PAPER_STOP_WIN_PCT", "0") or 0)        # 0 = off, 1 = +100%
PAPER_STOP_LOSS_PCT = float(text("PAPER_STOP_LOSS_PCT", "0") or 0)     # 0 = off, -0.8 = -80%
PAPER_TIME_STOP_HOURS = float(text("PAPER_TIME_STOP_HOURS", "0") or 0)  # 0 = off

# --- dashboard ---
WEB_PORT = number("OMEGA_WEB_PORT", 8500)

# Chains this project cares about, in the order they matter. Robinhood leads
# because that is where the launches whales actually bought were born - and
# only Mobula, Codex and DexScreener cover it at all.
CHAINS = ("robinhood", "solana", "bnb", "base")
