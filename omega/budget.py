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

from .errors import OutOfQuota


@dataclass
class Budget:
    name: str
    monthly_credits: int | None = None
    requests_per_minute: int | None = None
    _spent: dict = field(default_factory=dict)
    _last_call: float = 0.0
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

    def spend(self, credits: int = 1) -> None:
        """Wait out the rate limit, then charge. Raises OutOfQuota BEFORE calling."""
        with self._lock:
            if self.monthly_credits is not None and self.spent + credits > self.monthly_credits:
                raise OutOfQuota(f"{self.name}: monthly budget of {self.monthly_credits} credits is spent")
            if self.requests_per_minute:
                minimo = 60.0 / self.requests_per_minute
                espera = minimo - (time.monotonic() - self._last_call)
                if espera > 0:
                    time.sleep(espera)
            self._last_call = time.monotonic()
            mes = self._month()
            self._spent[mes] = self._spent.get(mes, 0) + credits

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
        }
