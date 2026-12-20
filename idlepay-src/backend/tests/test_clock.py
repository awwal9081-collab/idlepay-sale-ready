from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.core import clock
from app.core.clock import FrozenClock


@pytest.fixture(autouse=True)
def restore_clock():
    yield
    clock.reset_clock()


def register(client, password="Strong-Test-Password-123!"):
    return client.post("/auth/register", json={"email": "test@example.com", "password": password,
                                               "age_confirmed": True, "terms_version": "1.0"})


def test_default_clock_is_timezone_aware_utc():
    now = clock.utcnow()
    assert now.tzinfo is not None and now.utcoffset() == timedelta(0)
    assert abs(clock.timestamp() - datetime.now(timezone.utc).timestamp()) < 5


def test_frozen_clock_stays_put_until_advanced():
    frozen = FrozenClock(datetime(2030, 1, 1, tzinfo=timezone.utc))
    clock.set_clock(frozen)
    assert clock.utcnow() == datetime(2030, 1, 1, tzinfo=timezone.utc)
    frozen.advance(hours=25)
    assert clock.utcnow() == datetime(2030, 1, 2, 1, tzinfo=timezone.utc)
    clock.reset_clock()
    assert clock.utcnow().year != 2030


def test_frozen_clock_requires_timezone():
    with pytest.raises(ValueError):
        FrozenClock(datetime(2030, 1, 1))


def test_clock_cannot_be_overridden_outside_development(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with pytest.raises(RuntimeError):
        clock.set_clock(lambda: datetime(2030, 1, 1, tzinfo=timezone.utc))


def test_verification_token_expires_after_24_hours(client, email_sender):
    from urllib.parse import parse_qs, urlsplit
    frozen = FrozenClock()
    clock.set_clock(frozen)
    assert register(client).status_code == 202
    token = parse_qs(urlsplit(email_sender.messages[-1]["url"]).fragment)["token"][0]
    frozen.advance(hours=25)
    response = client.post("/auth/verify", json={"token": token, "password": "Strong-Test-Password-123!"})
    assert response.status_code == 400


def test_verification_token_still_valid_before_expiry(client, email_sender):
    from urllib.parse import parse_qs, urlsplit
    frozen = FrozenClock()
    clock.set_clock(frozen)
    register(client)
    token = parse_qs(urlsplit(email_sender.messages[-1]["url"]).fragment)["token"][0]
    frozen.advance(hours=23)
    assert client.post("/auth/verify", json={"token": token, "password": "Strong-Test-Password-123!"}).status_code == 200
