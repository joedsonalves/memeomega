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
GECKOTERMINAL_RPM = number("GECKOTERMINAL_RPM", 30)
DEXSCREENER_RPM = number("DEXSCREENER_RPM", 300)

DB_PATH = ROOT / text("OMEGA_DB_PATH", "data/memeomega.db")
CYCLE_SECONDS = number("OMEGA_CYCLE_SECONDS", 120)

# Chains this project cares about, in the order they matter. Robinhood leads
# because that is where the launches whales actually bought were born - and
# only Mobula, Codex and DexScreener cover it at all.
CHAINS = ("robinhood", "solana", "bnb", "base")
