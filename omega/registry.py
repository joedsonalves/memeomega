"""Which sources exist, in the order they are asked.

The order is not alphabetical and not arbitrary. Codex leads discovery because
it is the only provider that filters by 5-minute volume server-side, which
turns "fetch fifty launches and measure each" into a single request. The two
keyless sources sit at the end as the safety net: they are what still answers on
the day every quota is gone.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import config
from .budget import Budget
from .sources.birdeye import Birdeye
from .sources.codex import Codex
from .sources.dexscreener import DexScreener
from .sources.geckoterminal import GeckoTerminal
from .sources.mobula import Mobula
from .sources.robinhood_rpc import RobinhoodRPC


def build_sources(con=None) -> list:
    """The sources that are usable, with the month they are already in.

    `con` is optional only so a script can ask what exists without a database.
    The runner always passes it: without it every restart tells each metered
    source that the month is untouched.
    """
    fontes = [
        # paced: the monthly allowance spread across the month, so a metered
        # source answers roughly once every four minutes instead of emptying
        # itself in an afternoon
        Codex(Budget("codex", config.CODEX_MONTHLY_CREDITS, requests_per_minute=120)),
        Mobula(Budget("mobula", config.MOBULA_MONTHLY_CREDITS, requests_per_minute=55)),
        # Birdeye HAS a month, in compute units rather than in calls, and
        # pretending otherwise emptied it in a day. The allowance is turned into
        # a call budget so the same pacing that protects Codex protects this
        # one: on the free plan that is roughly a thousand calls a month, which
        # makes it a precision instrument and not a workhorse - see
        # ADR 007 and traps/A monthly allowance is a rate.
        Birdeye(Budget("birdeye", max(1, config.BIRDEYE_MONTHLY_CU // config.BIRDEYE_CU_PER_CALL),
                       requests_per_minute=max(1, config.BIRDEYE_RPM // 2))),
        GeckoTerminal(Budget("geckoterminal", None, requests_per_minute=config.GECKOTERMINAL_RPM)),
        DexScreener(Budget("dexscreener", None, requests_per_minute=config.DEXSCREENER_RPM)),
        # and the one that asks nobody: the chain itself, for the chain that no
        # vendor will serve for free. Last in the order because it costs more
        # calls than an API does - and first in practice on Robinhood, because
        # it is the only one still answering there.
        RobinhoodRPC(Budget("robinhood-rpc", None, requests_per_minute=config.ROBINHOOD_RPC_RPM)),
    ]
    usaveis = [f for f in fontes if f.available()]
    if con is not None:
        mes = datetime.now(timezone.utc).strftime("%Y-%m")
        for fonte in usaveis:
            linha = con.execute(
                "SELECT calls FROM api_usage WHERE source=? AND month=?", (fonte.name, mes)
            ).fetchone()
            if linha:
                fonte.budget.preload(linha["calls"])
    return usaveis
