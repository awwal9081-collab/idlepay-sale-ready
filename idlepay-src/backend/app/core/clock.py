"""Single source of the current time.

Every module reads time through utcnow()/timestamp() so tests can freeze or
advance it (token expiry, grace windows, rate-limit windows, TOTP steps) without
sleeping or patching individual modules. Overriding the clock is refused outside
development, so production code can never run on a fake clock.
"""
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.config import settings

_override: Callable[[], datetime] | None = None


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    if _override is not None:
        return _override()
    return datetime.now(timezone.utc)


def timestamp() -> float:
    """Current Unix time in seconds."""
    return utcnow().timestamp()


def set_clock(source: Callable[[], datetime]) -> None:
    if settings.ENVIRONMENT != "development":
        raise RuntimeError("The clock can only be overridden when ENVIRONMENT=development.")
    global _override
    _override = source


def reset_clock() -> None:
    global _override
    _override = None


class FrozenClock:
    """Test helper: a clock that stays put until advanced."""

    def __init__(self, start: datetime | None = None):
        start = start or datetime.now(timezone.utc)
        if start.tzinfo is None:
            raise ValueError("FrozenClock needs a timezone-aware datetime")
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)
