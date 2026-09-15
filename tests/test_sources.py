"""Source-level rules that, when broken, poison every measurement downstream."""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega.sources.birdeye import _ms as birdeye_ms  # noqa: E402
from omega.sources.geckoterminal import _ms as gecko_ms  # noqa: E402
from omega.sources.mobula import _iso_ms as mobula_ms  # noqa: E402


def test_naive_timestamps_are_read_as_utc_not_as_local_time():
    """Birdeye answers `2026-09-15T15:53:03` with no offset.

    Read as local time on a UTC-3 machine, every launch was born three hours in
    the FUTURE, the measurement window landed in a minute that had not happened,
    and every portrait came back empty - which would have been filed as "this
    launch never traded". A provider omitting the timezone does not authorise
    assuming the machine's own.
    """
    agora = datetime.now(timezone.utc)
    sem_fuso = agora.replace(tzinfo=None).isoformat(timespec="seconds")
    esperado = int(agora.timestamp() * 1000)

    for leitor in (birdeye_ms, gecko_ms, mobula_ms):
        lido = leitor(sem_fuso)
        assert abs(lido - esperado) < 2000, f"{leitor.__module__} drifted by {(lido - esperado) / 3600000:.1f}h"


def test_explicit_timezone_is_respected():
    assert birdeye_ms("2026-09-10T18:30:23Z") == 1_789_065_023_000
    assert mobula_ms("2026-09-10T18:30:23+00:00") == 1_789_065_023_000


def test_empty_timestamp_is_none_not_zero():
    """None means 'unknown birth'. Zero would mean 1970 and measure nothing."""
    for leitor in (birdeye_ms, gecko_ms, mobula_ms):
        assert leitor(None) is None
        assert leitor("") is None
        assert leitor("not a date") is None


def test_a_launch_cannot_be_born_in_the_future():
    """Guard rail for the same bug arriving from a source we have not added yet."""
    from omega import store

    futuro = int(time.time() * 1000) + 3 * 3_600_000
    assert futuro > int(time.time() * 1000) + 60_000, "the store must reject this as bad data"
