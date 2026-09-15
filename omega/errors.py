"""Failure modes that must never collapse into each other.

The whole project rests on one distinction: "there is nothing there" and "I
could not read it" are different answers. Sources raise these instead of
returning an empty result, so the caller has to decide consciously.
"""


class SourceError(RuntimeError):
    """Base for anything a data source can refuse."""


class RateLimited(SourceError):
    """The provider refused for rate limiting. Try later; conclude nothing."""


class OutOfQuota(SourceError):
    """The local budget for this source is spent. No call was even attempted."""


class Paced(SourceError):
    """Calling now would spend the monthly allowance faster than the month passes.

    Not an error and not exhaustion: the source is fine and the quota is fine,
    this call is simply early. Raised WITHOUT sleeping so the hunt moves on to a
    free source instead of standing still.
    """


class NotSupported(SourceError):
    """This source does not cover this chain, or this capability."""


class NoKey(SourceError):
    """The source needs a key and none is configured."""
