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

#: A first bar whose close is dust makes every later bar a miracle. Three
#: outcomes in the live database carry peaks of 1,852,304x, 151,640x and
#: 74,620x - and their LAST multiple is nearly as high, which is the tell: the
#: token did not spike and come back, the denominator was wrong from the start.
#: Positions have been protected from this since the $72.20 reading; the outcome
#: half of the dataset never was, and it is the half that answers "was this
#: worth buying".
MAX_BELIEVABLE_PEAK = 1_000.0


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
        base = _believable_base(precos)
        if base is None:
            motivos.append(f"{fonte.name}: the first bars are dust, every multiple would be a miracle")
            continue
        topo_ts, topo = max(precos, key=lambda p: p[1])
        if topo / base > MAX_BELIEVABLE_PEAK:
            motivos.append(f"{fonte.name}: {topo / base:,.0f}x is not a price move, it is a bad bar")
            continue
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


def _believable_base(precos: list[tuple[int, float]]) -> float | None:
    """The opening price, refused when it is dust next to the rest of the day.

    Taking the first bar's close on faith is what produced a 1,852,304x outcome:
    one bad opening bar and the entire history after it reads as a miracle. The
    median of the first few bars is compared against it, and a first bar a
    thousand times below its own neighbours is not an opening price.
    """
    if not precos:
        return None
    primeiro = precos[0][1]
    vizinhos = sorted(p for _, p in precos[:5])
    mediana = vizinhos[len(vizinhos) // 2]
    if not primeiro or not mediana:
        return None
    if mediana / primeiro > MAX_BELIEVABLE_PEAK:
        return None
    return primeiro
