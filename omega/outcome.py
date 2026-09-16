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
    motivos: list[str] = []
    for fonte in sources:
        if not fonte.serves_candles or not fonte.covers(chain):
            continue
        # Ask the source what it needs, do not guess from its name. The name
        # check was written when one source served candles per pool; there are
        # two now, and the second was being handed a contract address where a
        # 32-byte poolId belongs - refused every time, silently, for every
        # Robinhood launch that ever matured.
        alvo = address
        if fonte.needs_pool:
            if not pool:
                motivos.append(f"{fonte.name}: the pool is not known")
                continue
            alvo = pool
        try:
            velas = fonte.candles_1m(chain, alvo, de, ate)
        except SourceError as erro:
            motivos.append(f"{fonte.name}: {erro}")
            continue
        except Exception as erro:
            motivos.append(f"{fonte.name}: {type(erro).__name__}")
            continue
        precos = [(c.ts_ms, c.close) for c in velas if c.close]
        if not precos:
            motivos.append(f"{fonte.name}: no bars")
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
    # Why it could not be answered is the difference between "this launch has no
    # history" and "nobody was asked properly", and the caller cannot tell them
    # apart from an empty dict.
    return {"reason": "; ".join(motivos) or "no source serves candles for this chain"}
