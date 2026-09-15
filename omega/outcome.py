"""What actually happened to a launch, measured long after the portrait.

This is the other half of the dataset. The first-minutes portrait is the
question; the outcome is the answer, and without both there is nothing to
calibrate a threshold against. The peak is taken from candles over a wide
window rather than from sampled prices, because sampling a token every few
minutes produces two points and a guess.
"""

from __future__ import annotations

from .errors import SourceError
from .vitals import bucket_of

MATURE_AFTER_HOURS = 24.0


def resolve(sources, chain: str, address: str, born_at_ms: int, hours: float = MATURE_AFTER_HOURS,
            pool: str | None = None) -> dict:
    """Peak multiple and minutes-to-peak since birth, from 1-minute candles."""
    de = bucket_of(born_at_ms)
    ate = de + int(hours * 3_600_000)
    for fonte in sources:
        if not fonte.serves_candles or not fonte.covers(chain):
            continue
        alvo = pool if fonte.name == "geckoterminal" else address
        if fonte.name == "geckoterminal" and not pool:
            continue
        try:
            velas = fonte.candles_1m(chain, alvo, de, ate)
        except (SourceError, Exception):
            continue
        precos = [(c.ts_ms, c.close) for c in velas if c.close]
        if not precos:
            continue
        base = precos[0][1]
        topo_ts, topo = max(precos, key=lambda p: p[1])
        return {
            "source": fonte.name,
            "bars": len(velas),
            "peak_multiple": topo / base if base else None,
            "minutes_to_peak": (topo_ts - de) / 60_000,
            "last_multiple": (precos[-1][1] / base) if base else None,
        }
    return {}
