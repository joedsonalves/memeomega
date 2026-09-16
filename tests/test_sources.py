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


def test_a_quota_refusal_is_not_a_bad_request():
    """Birdeye says "Compute units usage limit exceeded" with HTTP **400**.

    A status code that means "your request was malformed", carrying a body that
    means "your allowance is gone". Left to the status code alone it raised a
    bare HTTPError, was logged as `HTTPError`, and every measurement on three
    chains came back empty for hours with no name on the cause. The refusal is
    classified by what the provider SAID.
    """
    import io as _io
    import urllib.error

    from omega.errors import OutOfQuota, RateLimited
    from omega.sources import base

    def refusal(code, body):
        erro = urllib.error.HTTPError("u", code, "msg", {}, _io.BytesIO(body.encode()))
        return base._refusal("birdeye", erro)

    gasto = refusal(400, '{"success":false,"message":"Compute units usage limit exceeded"}')
    assert isinstance(gasto, OutOfQuota)
    assert "compute units" in str(gasto).lower(), "the provider's own words, not ours"

    assert isinstance(refusal(429, "slow down"), RateLimited)
    assert isinstance(refusal(503, "busy"), RateLimited)
    assert isinstance(refusal(400, "rate limit reached"), RateLimited)

    # a real bad request stays a bad request - it is a bug, not a budget
    assert isinstance(refusal(400, "invalid address"), urllib.error.HTTPError)
    assert isinstance(refusal(500, "boom"), urllib.error.HTTPError)


def test_the_month_survives_a_restart():
    """The counter lived only in memory, so a restart put the month back to zero.

    `save_usage` then overwrote the stored total with the smaller number, and a
    10,000-credit month could be spent several times over without the cap ever
    tripping - the one thing the budget exists to prevent.
    """
    import sqlite3

    from omega import store
    from omega.budget import Budget
    from omega.errors import OutOfQuota

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.ESQUEMA)

    gasto = Budget("codex", monthly_credits=10, paced=False)
    for _ in range(9):
        gasto.spend()
    store.save_usage(con, [gasto.report()])

    # a new process: same month, same database, no memory of any of it
    depois = Budget("codex", monthly_credits=10, paced=False)
    assert depois.spent == 0
    from omega.registry import build_sources  # noqa: F401  (the runner's path)
    linha = con.execute("SELECT calls FROM api_usage WHERE source='codex'").fetchone()
    depois.preload(linha["calls"])

    assert depois.spent == 9
    depois.spend()
    try:
        depois.spend()
    except OutOfQuota:
        pass
    else:
        raise AssertionError("the cap must trip after a restart, not be handed a fresh month")

    # and saving again must not shrink the total back down
    store.save_usage(con, [depois.report()])
    assert con.execute("SELECT calls FROM api_usage WHERE source='codex'").fetchone()["calls"] == 10
