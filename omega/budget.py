"""Spending control per source: monthly credits and requests per minute.

Written before the first API call on purpose. The previous project learned the
hard way that a free tier disappears in an afternoon, and that the punishment -
HTTP 429 read as "no data" - poisons the measurements instead of stopping the
program.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .errors import OutOfQuota, Paced


SECONDS_IN_A_MONTH = 30 * 24 * 3600


@dataclass
class Budget:
    """Spending control with two different clocks.

    A monthly allowance is not a limit to be raced to, it is a RATE. Ten
    thousand requests a month is one request every 4.3 minutes, and a loop that
    ignores that spends the month in a day and then measures nothing for
    twenty-nine more. So a metered source is paced: a call that would run ahead
    of the month is refused with `Paced`, immediately and without sleeping, and
    the hunt uses a free source instead.

    Free sources have no month to pace against, only a per-minute ceiling, and
    there the wait is short enough to simply take.
    """

    name: str
    monthly_credits: int | None = None
    requests_per_minute: int | None = None
    paced: bool = True
    _spent: dict = field(default_factory=dict)
    _last_call: float = 0.0
    _until: float = 0.0
    _why: str = ""
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _month(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @property
    def spent(self) -> int:
        return self._spent.get(self._month(), 0)

    @property
    def left(self):
        if self.monthly_credits is None:
            return None
        return max(0, self.monthly_credits - self.spent)

    @property
    def seconds_between_calls(self) -> float:
        """The pace the monthly allowance implies. Zero when there is no month."""
        if not self.monthly_credits or not self.paced:
            return 0.0
        return SECONDS_IN_A_MONTH / self.monthly_credits

    def next_call_in(self) -> float:
        """Seconds until this source may be asked again. Zero means now."""
        if not self.seconds_between_calls:
            return 0.0
        return max(0.0, self.seconds_between_calls - (time.monotonic() - self._last_call))

    def stand_down(self, seconds: float, why: str) -> None:
        """Stop asking a source that has just said no. Locally, for a while.

        Birdeye ran out of compute units and answered HTTP 400 to every call.
        The loop asked it again for each of the next 187 launches - one network
        round trip and two seconds of pacing each, an hour long, to be told the
        same thing every time. A refusal is information: the source is out, and
        it will still be out one second later.

        Kept deliberately short-sighted: this is a pause, not a verdict. When it
        expires the source is asked again, because a quota window reopens and a
        rate limit passes, and a source written off permanently is a source that
        never comes back.
        """
        with self._lock:
            self._until = max(self._until, time.monotonic() + seconds)
            self._why = why

    def standing_down_for(self) -> float:
        """Seconds left before this source may be asked again. Zero means now."""
        return max(0.0, self._until - time.monotonic())

    def spend(self, credits: int = 1) -> None:
        """Charge before calling. Refuses early instead of sleeping on a metered source."""
        with self._lock:
            falta_pausa = self._until - time.monotonic()
            if falta_pausa > 0:
                raise Paced(f"{self.name}: standing down for {falta_pausa / 60:.1f} min ({self._why})")
            if self.monthly_credits is not None and self.spent + credits > self.monthly_credits:
                raise OutOfQuota(f"{self.name}: monthly budget of {self.monthly_credits} credits is spent")
            if self.seconds_between_calls:
                falta = self.seconds_between_calls - (time.monotonic() - self._last_call)
                if falta > 0:
                    raise Paced(
                        f"{self.name}: next call in {falta / 60:.1f} min "
                        f"(pace: 1 every {self.seconds_between_calls / 60:.1f} min)"
                    )
            if self.requests_per_minute:
                minimo = 60.0 / self.requests_per_minute
                espera = minimo - (time.monotonic() - self._last_call)
                if espera > 0:
                    time.sleep(espera)
            self._last_call = time.monotonic()
            mes = self._month()
            self._spent[mes] = self._spent.get(mes, 0) + credits

    def preload(self, spent: int) -> None:
        """Start the month where the database says it already is.

        The counter lived only in memory, so every restart put the month back to
        zero and `save_usage` then OVERWROTE the stored total with the smaller
        number. A 10,000-credit month could be spent several times over and the
        cap would never trip - the one thing this class exists to prevent. The
        pace between calls is still per-process, which is correct: it is about
        this loop, not about the month.
        """
        with self._lock:
            mes = self._month()
            self._spent[mes] = max(self._spent.get(mes, 0), int(spent or 0))

    def refund(self, credits: int = 1) -> None:
        """Give credits back when the provider refused without serving data."""
        with self._lock:
            mes = self._month()
            self._spent[mes] = max(0, self._spent.get(mes, 0) - credits)

    def report(self) -> dict:
        return {
            "source": self.name,
            "spent": self.spent,
            "monthly_credits": self.monthly_credits,
            "left": self.left,
            "requests_per_minute": self.requests_per_minute,
            "seconds_between_calls": round(self.seconds_between_calls, 1),
            "next_call_in": round(self.next_call_in(), 1),
            "standing_down_for": round(self.standing_down_for(), 1),
            "standing_down_why": self._why if self.standing_down_for() else "",
        }
