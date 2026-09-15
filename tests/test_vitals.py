"""Every test here encodes a mistake that was actually made and paid for.

If one of these ever fails, a measurement somewhere is lying with a straight
face - which is the only failure mode this project really fears.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega.vitals import Candle, measure, looks_alive  # noqa: E402

MINUTE = 60_000
BIRTH = 1_789_065_023_000  # a real launch, born at second 23 of its minute


def candles(*pairs, anchor=BIRTH):
    """(minute offset, volume) -> candles aligned to minute buckets."""
    base = (anchor // MINUTE) * MINUTE
    return [Candle(ts_ms=base + m * MINUTE, close=1.0 + m, volume=v) for m, v in pairs]


def test_sparse_series_is_sliced_by_time_not_by_position():
    """Three bars at minutes 0, 17 and 31 are NOT 'the first three minutes'."""
    serie = candles((0, 50.0), (17, 40.0), (31, 10.0))
    v = measure(serie, BIRTH)
    w = v.window(5)
    assert w.volume_usd == 50.0, "minutes 17 and 31 must not count as the first five"
    assert w.minutes_traded == 1
    assert w.silent_minutes == 4, "four of the first five minutes had no trade at all"


def test_birth_bucket_is_minute_zero():
    """A token born at second 38 still has its birth bar as minute zero.

    Anchoring on the exact birth instant used to push that bar to index -1 and
    produced 'minutes_traded = 6' inside a 5-minute window.
    """
    born = BIRTH + 38_000  # second 38 of the same minute
    serie = candles((0, 10.0), (1, 10.0), (2, 10.0), (3, 10.0), (4, 10.0), anchor=born)
    w = measure(serie, born).window(5)
    assert w.minutes_traded == 5
    assert w.minutes_traded <= 5, "a 5-minute window can never contain 6 traded minutes"
    assert w.silent_minutes == 0


def test_no_candles_is_not_zero_volume():
    v = measure([], BIRTH)
    assert v.no_data is True
    assert v.reason == "no_candles"
    assert v.windows == {}, "an unmeasurable launch must not report volume 0"


def test_unmeasurable_never_looks_alive():
    """A launch that could not be read must never pass the entry filter."""
    assert looks_alive(measure([], BIRTH), min_volume_usd=0.0, max_silent_minutes=5) is False


def test_zero_volume_bars_count_as_silent():
    serie = candles((0, 100.0), (1, 0.0), (2, 0.0), (3, 5.0), (4, 0.0))
    w = measure(serie, BIRTH).window(5)
    assert w.minutes_traded == 2
    assert w.silent_minutes == 3
    assert w.volume_usd == 105.0


def test_peak_multiple_uses_the_first_priced_bar_as_base():
    serie = [
        Candle(BIRTH - (BIRTH % MINUTE) + 0 * MINUTE, close=1.0, volume=10.0),
        Candle(BIRTH - (BIRTH % MINUTE) + 1 * MINUTE, close=4.0, volume=10.0),
        Candle(BIRTH - (BIRTH % MINUTE) + 2 * MINUTE, close=2.0, volume=10.0),
    ]
    assert measure(serie, BIRTH).window(3).peak_multiple == 4.0


def test_the_flybrain_shape_passes_and_the_graveyard_shape_does_not():
    """The case the whole project exists for, against the median launch.

    FLYBRAIN traded $2,910 in its first minute and $36,796 in five, with no
    silent minute, and went on to +380,000%. A dead launch measured with the
    same instrument shows single-digit dollars and four silent minutes.
    """
    flybrain = candles((0, 2910.0), (1, 5618.0), (2, 8400.0), (3, 12956.0), (4, 6912.0))
    graveyard = candles((0, 3.0))

    regra = dict(min_volume_usd=1000.0, max_silent_minutes=1)
    assert looks_alive(measure(flybrain, BIRTH), **regra) is True
    assert looks_alive(measure(graveyard, BIRTH), **regra) is False


def test_candles_travel_with_the_measurement():
    """So that fixing a counting bug never costs API quota again."""
    v = measure(candles((0, 10.0), (1, 20.0)), BIRTH)
    assert len(v.as_dict()["candles"]) == 2


def test_a_minute_that_has_not_happened_is_not_a_silent_minute():
    """Measuring a token one minute old reported four silent minutes out of five.

    Every launch looked dead on arrival, because the future was being filed as
    evidence that nobody traded it. A window that has not elapsed is incomplete,
    and an incomplete window never passes the entry rule.
    """
    born = BIRTH
    serie = candles((0, 5000.0))
    um_minuto_depois = (born // MINUTE) * MINUTE + 90_000

    v = measure(serie, born, now_ms=um_minuto_depois)
    janela = v.window(5)
    assert janela.complete is False
    assert janela.elapsed_minutes == 1
    assert janela.silent_minutes == 0, "four minutes that have not happened are not silence"
    assert looks_alive(v, min_volume_usd=1000.0, max_silent_minutes=1) is False

    # once the five minutes have actually passed, the same series is judged
    cinco_depois = (born // MINUTE) * MINUTE + 6 * MINUTE
    janela_cheia = measure(serie, born, now_ms=cinco_depois).window(5)
    assert janela_cheia.complete is True
    assert janela_cheia.silent_minutes == 4


def test_unreported_volume_is_not_zero_volume():
    """Birdeye omits vUsd on some pairs. Zero there is a lie with a straight face.

    A bar that exists is a minute that traded - the series is sparse precisely
    because a silent minute produces no bar - so presence counts even when the
    provider forgets the volume. But an unknown volume can never pass the entry
    rule, because nothing was read.
    """
    base = (BIRTH // MINUTE) * MINUTE
    sem_volume = [Candle(ts_ms=base + m * MINUTE, close=1.0 + m, volume=None) for m in range(5)]
    v = measure(sem_volume, BIRTH, now_ms=base + 6 * MINUTE)
    janela = v.window(5)

    assert janela.minutes_traded == 5, "five bars exist, so five minutes traded"
    assert janela.silent_minutes == 0
    assert janela.volume_known is False
    assert janela.peak_multiple == 5.0
    assert looks_alive(v, min_volume_usd=0.0, max_silent_minutes=5) is False


def test_an_explicit_zero_still_counts_as_silence():
    base = (BIRTH // MINUTE) * MINUTE
    serie = [Candle(base, 1.0, 100.0), Candle(base + MINUTE, 1.0, 0.0)]
    janela = measure(serie, BIRTH, now_ms=base + 6 * MINUTE).window(5)
    assert janela.minutes_traded == 1
    assert janela.volume_known is True


def test_volume_without_direction_is_not_a_signal():
    """The mistake that bought OVER: $24,449 traded while falling 47%.

    Five minutes of real volume, no silent minute, and the price never once
    exceeded its own opening bar. Loud and finished at the same time.
    """
    base = (BIRTH // MINUTE) * MINUTE
    caindo = [
        Candle(base + 0 * MINUTE, close=1.14e-05, volume=9101.0),
        Candle(base + 1 * MINUTE, close=5.93e-06, volume=9845.0),
        Candle(base + 2 * MINUTE, close=5.96e-06, volume=4749.0),
        Candle(base + 3 * MINUTE, close=6.80e-06, volume=345.0),
        Candle(base + 4 * MINUTE, close=6.03e-06, volume=406.0),
    ]
    v = measure(caindo, BIRTH, now_ms=base + 6 * MINUTE)
    janela = v.window(5)

    assert janela.volume_usd > 24000, "the volume was real"
    assert janela.silent_minutes == 0, "and every minute traded"
    assert janela.peak_multiple == 1.0, "but it never beat its own first bar"
    assert v.move_from_open() < 0.55, "it was almost halved"

    # the old rule - volume and silence only - would have bought this
    assert looks_alive(v, min_volume_usd=2000.0, max_silent_minutes=3) is True
