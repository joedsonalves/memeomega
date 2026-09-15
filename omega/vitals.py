"""The first minutes of a token's life, measured honestly.

This module is the heart of MemeOmega and it exists because of three mistakes
that were paid for in wrong conclusions, not in theory:

1. **A candle series is sparse.** Providers only return a bar for a minute that
   had trades. Slicing `candles[:5]` and calling it "the first five minutes"
   describes half an hour on a dead token, and makes "silent minutes" come out
   as zero every single time - which is precisely the number that separates a
   launch somebody traded from one nobody touched.

2. **Bars are minute BUCKETS, not offsets from birth.** A token born at second
   38 has the bar containing its own birth starting 38 seconds before it. Using
   the exact birth instant as the anchor pushes that bar to index -1 and lets
   "minutes traded" exceed the size of the window. Minute zero is the bucket the
   contract was born in.

3. **"No data" is not "no trades".** An empty answer from a rate-limited API and
   a token nobody ever bought look identical if you let them. They are recorded
   as different outcomes here, always.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

WINDOWS = (1, 3, 5, 15)


@dataclass
class Candle:
    """One minute bucket. `ts_ms` is the START of the bucket, not the trade time.

    `volume` is None when the provider did not report one - which is NOT the
    same as zero. Birdeye omits `vUsd` on some pairs, and treating that as no
    volume produced launches showing "$0 traded" next to a 2.6x price move.
    """

    ts_ms: int
    close: float | None
    volume: float | None = None


@dataclass
class Window:
    minutes: int
    volume_usd: float
    volume_known: bool
    minutes_traded: int
    silent_minutes: int
    peak_multiple: float | None
    # A minute that has not happened yet is not a silent minute. Measuring a
    # token 30 seconds old was reporting "4 of 5 minutes silent" for every
    # single launch - the future, filed as evidence of death.
    complete: bool = True
    elapsed_minutes: int = 0


@dataclass
class Vitals:
    """What the first minutes looked like. `no_data` is a first-class answer."""

    no_data: bool = False
    reason: str | None = None
    source: str | None = None
    bars: int = 0
    first_price_usd: float | None = None
    windows: dict[int, Window] = field(default_factory=dict)
    candles: list[Candle] = field(default_factory=list)

    def window(self, minutes: int) -> Window | None:
        return self.windows.get(minutes)

    def move_from_open(self) -> float | None:
        """Last priced bar against the first. Below 1.0 means it is being sold into.

        Volume says somebody is trading; this says which way. A launch can be
        loud and finished at the same time - and one was bought that way.
        """
        precos = [c.close for c in self.candles if c.close]
        if len(precos) < 2 or not precos[0]:
            return None
        return precos[-1] / precos[0]

    def as_dict(self) -> dict:
        return {
            "no_data": self.no_data,
            "reason": self.reason,
            "source": self.source,
            "bars": self.bars,
            "first_price_usd": self.first_price_usd,
            "windows": {
                str(w.minutes): {
                    "volume_usd": w.volume_usd,
                    "volume_known": w.volume_known,
                    "minutes_traded": w.minutes_traded,
                    "silent_minutes": w.silent_minutes,
                    "peak_multiple": w.peak_multiple,
                    "complete": w.complete,
                    "elapsed_minutes": w.elapsed_minutes,
                }
                for w in self.windows.values()
            },
            # Raw candles travel with the measurement. Without them, fixing a
            # counting bug means spending quota again to recompute - which is
            # exactly what happened once and must not happen twice.
            "candles": [{"t": c.ts_ms, "c": c.close, "v": c.volume} for c in self.candles],
        }


def bucket_of(ts_ms: int) -> int:
    """The minute bucket a timestamp falls into."""
    return (ts_ms // 60_000) * 60_000


def measure(
    candles: list[Candle],
    born_at_ms: int,
    source: str | None = None,
    windows: tuple[int, ...] = WINDOWS,
    keep_candles: int = 25,
    now_ms: int | None = None,
) -> Vitals:
    """Build the first-minutes portrait from 1-minute candles since birth.

    `now_ms` decides which windows have actually elapsed. Without it a token
    measured one minute after birth reports four silent minutes out of five,
    and the future gets filed as evidence that nobody traded it.
    """
    if not candles:
        return Vitals(no_data=True, reason="no_candles", source=source)

    anchor = bucket_of(born_at_ms)
    ordered = sorted(candles, key=lambda c: c.ts_ms)
    base = next((c.close for c in ordered if c.close), None)

    vitals = Vitals(
        source=source,
        bars=len(ordered),
        first_price_usd=base,
        candles=ordered[:keep_candles],
    )

    agora = now_ms if now_ms is not None else int(time.time() * 1000)
    decorridos = max(0, int((agora - anchor) // 60_000))

    for minutes in windows:
        limit = anchor + minutes * 60_000
        inside = [c for c in ordered if anchor <= c.ts_ms < limit]
        # A BAR THAT EXISTS IS A MINUTE THAT TRADED. The series is sparse
        # precisely because a silent minute produces no bar at all, so presence
        # is the evidence - and it survives a provider that forgets to report
        # volume. An explicit zero still counts as silence.
        traded = {
            (c.ts_ms - anchor) // 60_000 for c in inside if c.volume is None or c.volume > 0
        }
        traded = {i for i in traded if 0 <= i < minutes}
        closes = [c.close for c in inside if c.close]
        volumes = [c.volume for c in inside if c.volume is not None]
        # silence is only counted over minutes that have already happened
        vividos = min(minutes, decorridos)
        vitals.windows[minutes] = Window(
            minutes=minutes,
            volume_usd=sum(volumes),
            volume_known=bool(volumes) or not inside,
            minutes_traded=len(traded),
            silent_minutes=max(0, vividos - len(traded)),
            peak_multiple=(max(closes) / base) if (closes and base) else None,
            complete=decorridos >= minutes,
            elapsed_minutes=vividos,
        )
    return vitals


def looks_alive(vitals: Vitals, min_volume_usd: float, max_silent_minutes: int, window: int = 5) -> bool:
    """The entry question, kept in one place so it can be argued about.

    Deliberately conservative: a measurement that could not be taken is NOT a
    signal of life. Absence of evidence is recorded as absence of evidence.
    """
    if vitals.no_data:
        return False
    w = vitals.window(window)
    if w is None or not w.complete:
        # an unfinished window is not evidence either way
        return False
    if not w.volume_known:
        # the provider did not report volume: that is not a quiet launch, it is
        # an unread one, and it must not pass on silence
        return False
    return w.volume_usd >= min_volume_usd and w.silent_minutes <= max_silent_minutes
