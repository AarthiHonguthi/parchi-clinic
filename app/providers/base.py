"""Shared provider plumbing: key checks, timeouts, a circuit breaker and optional daily caps.

State here is per process. Parchi runs as one process per clinic, so that is enough.
"""

import time
from dataclasses import dataclass, field
from datetime import date

from app import config


@dataclass(frozen=True)
class Transcript:
    text: str
    unclear: bool
    provider: str


class ProviderUnavailable(Exception):
    """No key, over the daily cap, circuit open, timeout or provider error. Callers fall back."""


@dataclass
class Guard:
    name: str
    key_env: str
    cap_env: str
    failures: int = 0
    open_until: float = 0.0
    day: date | None = None
    used: int = 0
    default_cap: int | None = None  # used when cap_env is not set
    _limit_cache: dict[str, int | None] = field(default_factory=dict)

    def key(self) -> str:
        key = config.env(self.key_env)
        if not key:
            raise ProviderUnavailable("key not set")
        if time.monotonic() < self.open_until:
            raise ProviderUnavailable(f"{self.name} paused after repeated failures")
        today = config.today()
        if self.day != today:
            self.day, self.used = today, 0
        limit = config.daily_limit(self.cap_env)
        if limit is None:
            limit = self.default_cap
        if limit is not None and self.used >= limit:
            raise ProviderUnavailable("daily limit reached")
        self.used += 1
        return key

    def ok(self) -> None:
        self.failures = 0

    def failed(self) -> None:
        self.failures += 1
        if self.failures >= 3:
            self.open_until = time.monotonic() + 60
            self.failures = 0
