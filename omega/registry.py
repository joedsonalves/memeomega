"""Which sources exist, in the order they are asked.

The order is not alphabetical and not arbitrary. Codex leads discovery because
it is the only provider that filters by 5-minute volume server-side, which
turns "fetch fifty launches and measure each" into a single request. The two
keyless sources sit at the end as the safety net: they are what still answers on
the day every quota is gone.
"""

from __future__ import annotations

from . import config
from .budget import Budget
from .sources.birdeye import Birdeye
from .sources.codex import Codex
from .sources.dexscreener import DexScreener
from .sources.geckoterminal import GeckoTerminal
from .sources.mobula import Mobula


def build_sources() -> list:
    fontes = [
        # paced: the monthly allowance spread across the month, so a metered
        # source answers roughly once every four minutes instead of emptying
        # itself in an afternoon
        Codex(Budget("codex", config.CODEX_MONTHLY_CREDITS, requests_per_minute=120)),
        Mobula(Budget("mobula", config.MOBULA_MONTHLY_CREDITS, requests_per_minute=55)),
        # no month to pace against - only a per-minute ceiling, kept under the
        # published one because it is shared across every key on the account
        Birdeye(Budget("birdeye", None, requests_per_minute=max(1, config.BIRDEYE_RPM // 2))),
        GeckoTerminal(Budget("geckoterminal", None, requests_per_minute=config.GECKOTERMINAL_RPM)),
        DexScreener(Budget("dexscreener", None, requests_per_minute=config.DEXSCREENER_RPM)),
    ]
    return [f for f in fontes if f.available()]
