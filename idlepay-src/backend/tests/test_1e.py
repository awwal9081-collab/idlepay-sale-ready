import base64
import hashlib
import json
import logging
import os
import re
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pyotp
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from starlette.requests import Request

from app.config import Settings, settings
from app.core.security import (decrypt_refresh_token, encrypt_refresh_token, hash_password, hash_token, utcnow)
from app.models.auth_token import RefreshToken
from app.models.user import User
from app.services import rate_limit
from app.services.two_factor import consume_totp, find_matching_step
import app.api.auth as auth_module
from datetime import timedelta
import uuid

PASSWORD = "Strong-Test-Password-123!"
ADMIN_PASSWORD = "Admin-Password-123!"


def register(client, email="test@example.com", password=PASSWORD):
    return client.post("/auth/register", json={"email": email, "password": password,
                                               "age_confirmed": True, "terms_version": "1.0"})


def token_from(sender, index=-1):
    return parse_qs(urlsplit(sender.messages[index]["url"]).fragment)["token"][0]


def verify(client, token, password=PASSWORD):
    return client.post("/auth/verify", json={"token": token, "password": password})


def login(client, email="test@example.com", password=PASSWORD, **extra):
    return client.post("/auth/login", json={"email": email, "password": password, **extra})


def make_admin(db_session, email="admin1e@example.com", **fields):
    admin = User(email=email, password_hash=hash_password(ADMIN_PASSWORD), email_verified=True,
                 age_confirmed=True, terms_version="1.0", consented_at=utcnow(), role="admin", **fields)
    db_session.add(admin)
    db_session.commit()
    return admin


def audit_events(caplog):
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "idlepay.auth"]


# ---- client IP / trusted proxies -------------------------------------------------
def make_request(peer, forwarded=None):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded is not None else []
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


def test_untrusted_peer_cannot_spoof_forwarded_header(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "")
    assert auth_module._client_ip(make_request("198.51.100.7", "203.0.113.9")) == "198.51.100.7"


def test_peer_outside_trusted_range_is_not_trusted(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("192.0.2.1", "203.0.113.9")) == "192.0.2.1"


def test_trusted_proxy_forwards_client_ip(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("10.0.0.5", "203.0.113.9")) == "203.0.113.9"


def test_chain_skips_trusted_proxy_hops(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("10.0.0.5", "203.0.113.9, 10.0.0.7")) == "203.0.113.9"


def test_spoofed_leading_entry_is_ignored(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("10.0.0.5", "1.2.3.4, 203.0.113.9")) == "203.0.113.9"


def test_invalid_forwarded_header_falls_back_to_peer(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("10.0.0.5", "not-an-ip")) == "10.0.0.5"


def test_trusted_peer_without_header_uses_peer(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert auth_module._client_ip(make_request("10.0.0.5")) == "10.0.0.5"


# ---- rate limiter fails closed -----------------------------------------------------
class BrokenSession(Session):
    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("database unavailable"))


def test_rate_limiter_fails_closed_with_503(client, db_session, monkeypatch):
    monkeypatch.setattr(rate_limit, "SessionLocal", sessionmaker(bind=db_session.get_bind(), class_=BrokenSession))
    response = login(client)
    assert response.status_code == 503
    assert db_session.scalar(select(RefreshToken)) is None


def test_rate_limiter_503_when_session_cannot_be_created(client, monkeypatch):
    def broken_factory():
        raise RuntimeError("no connection")
    monkeypatch.setattr(rate_limit, "SessionLocal", broken_factory)
    assert login(client).status_code == 503


# ---- production configuration -----------------------------------------------------
GOOD_KEY = base64.b64encode(secrets.token_bytes(32)).decode()


def build(**overrides):
    values = dict(DATABASE_URL="sqlite+pysqlite://", JWT_SECRET="j" * 40, ENVIRONMENT="production",
                  REFRESH_GRACE_KEY=GOOD_KEY, PAYOUT_DATA_KEY=base64.b64encode(secrets.token_bytes(32)).decode())
    values.update(overrides)
    return Settings(**values)


def test_production_accepts_valid_configuration():
    assert build().ADMIN_2FA_REQUIRED is True


def test_production_rejects_short_secret():
    with pytest.raises(ValidationError):
        build(JWT_SECRET="short")


def test_production_rejects_placeholder_secret():
    with pytest.raises(ValidationError):
        build(JWT_SECRET="REPLACE_WITH_A_RANDOM_SECRET_AT_LEAST_32_BYTES")


def test_production_requires_grace_key():
    with pytest.raises(ValidationError):
        build(REFRESH_GRACE_KEY=None)
    with pytest.raises(ValidationError):
        build(REFRESH_GRACE_KEY="")


def test_grace_key_must_be_32_bytes_of_base64():
    with pytest.raises(ValidationError):
        build(REFRESH_GRACE_KEY="not base64!!")
    with pytest.raises(ValidationError):
        build(REFRESH_GRACE_KEY=base64.b64encode(b"short").decode())


def test_grace_key_must_differ_from_jwt_secret():
    with pytest.raises(ValidationError):
        build(JWT_SECRET=GOOD_KEY)


def test_development_generates_random_grace_key():
    one = Settings(DATABASE_URL="sqlite+pysqlite://", JWT_SECRET="dev", ENVIRONMENT="development")
    two = Settings(DATABASE_URL="sqlite+pysqlite://", JWT_SECRET="dev", ENVIRONMENT="development")
    assert one.REFRESH_GRACE_KEY != two.REFRESH_GRACE_KEY
    assert one.ADMIN_2FA_REQUIRED is False


def test_grace_ciphertext_is_not_readable_with_jwt_secret_key():
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ciphertext = encrypt_refresh_token("secret-token-value")
    assert decrypt_refresh_token(ciphertext) == "secret-token-value"
    derived = hashlib.sha256(settings.JWT_SECRET.encode()).digest()
    with pytest.raises(InvalidTag):
        AESGCM(derived).decrypt(ciphertext[:12], ciphertext[12:], b"idlepay-refresh-grace-v1")


# ---- email sender startup ---------------------------------------------------------
def test_non_development_cannot_use_development_sender():
    from app.services.email import build_email_sender
    with pytest.raises(RuntimeError):
        build_email_sender("production", "development")


def test_registered_provider_is_used_outside_development(monkeypatch):
    from app.services import email as email_module
    sentinel = object()
    monkeypatch.setitem(email_module.PROVIDERS, "reviewed", lambda: sentinel)
    assert email_module.build_email_sender("production", "reviewed") is sentinel


def test_development_default_sender():
    from app.services.email import DevelopmentEmailSender, build_email_sender
    assert isinstance(build_email_sender("development", ""), DevelopmentEmailSender)


# ---- TOTP reuse and rate limit ----------------------------------------------------
def test_find_matching_step_accepts_adjacent_windows_only():
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    now = 1_700_000_000.0
    step = int(now // 30)
    assert find_matching_step(secret, totp.generate_otp(step - 1), now=now) == step - 1
    assert find_matching_step(secret, totp.generate_otp(step + 1), now=now) == step + 1
    assert find_matching_step(secret, totp.generate_otp(step - 3), now=now) is None


def test_find_matching_step_rejects_non_ascii_and_non_digits():
    secret = pyotp.random_base32()
    assert find_matching_step(secret, "abcdef") is None
    assert find_matching_step(secret, "\uff11\uff12\uff13\uff14\uff15\uff16") is None
    assert find_matching_step("", "123456") is None


def test_consume_totp_rejects_reuse(db_session):
    secret = pyotp.random_base32()
    admin = make_admin(db_session, totp_secret=secret, totp_enabled=True)
    code = pyotp.TOTP(secret).now()
    assert consume_totp(db_session, admin, code) == "ok"
    db_session.commit()
    assert consume_totp(db_session, admin, code) == "reused"
    assert consume_totp(db_session, admin, "000000") in ("invalid", "reused")


def test_totp_code_cannot_be_reused_for_login(client, db_session):
    secret = pyotp.random_base32()
    make_admin(db_session, totp_secret=secret, totp_enabled=True)
    payload = {"email": "admin1e@example.com", "password": ADMIN_PASSWORD, "totp_code": pyotp.TOTP(secret).now()}
    assert client.post("/auth/login", json=payload).status_code == 200
    assert client.post("/auth/login", json=payload).status_code == 401


def test_totp_attempts_have_their_own_rate_limit(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "TOTP_LIMIT", 2)
    secret = pyotp.random_base32()
    make_admin(db_session, totp_secret=secret, totp_enabled=True)
    wrong = {"email": "admin1e@example.com", "password": ADMIN_PASSWORD, "totp_code": "000000"}
    assert client.post("/auth/login", json=wrong).status_code == 401
    assert client.post("/auth/login", json=wrong).status_code == 401
    assert client.post("/auth/login", json=wrong).status_code == 429


def test_enrollment_code_cannot_be_reused_to_log_in(client, db_session):
    make_admin(db_session)
    setup_login = login(client, "admin1e@example.com", ADMIN_PASSWORD).json()
    headers = {"Authorization": f"Bearer {setup_login['setup_token']}"}
    secret = client.post("/auth/admin/2fa/setup", headers=headers).json()["secret"]
    code = pyotp.TOTP(secret).now()
    assert client.post("/auth/admin/2fa/enable", headers=headers, json={"code": code}).status_code == 200
    assert login(client, "admin1e@example.com", ADMIN_PASSWORD, totp_code=code).status_code == 401


# ---- security headers --------------------------------------------------------------
def test_security_headers_in_development(client):
    response = client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in response.headers
    assert "content-security-policy" not in response.headers


def test_security_headers_outside_development(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    response = client.get("/health")
    assert "max-age=31536000" in response.headers["strict-transport-security"]
    assert "default-src 'none'" in response.headers["content-security-policy"]


def test_unknown_host_is_rejected(client):
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400


# ---- unverified-account re-registration -------------------------------------------
def test_reregistration_replaces_unverified_password_and_token(client, email_sender):
    first = register(client, password="First-Password-12345!")
    old_token = token_from(email_sender)
    second = register(client, password="Second-Password-12345!")
    assert second.status_code == 202 and second.json() == first.json()
    assert len(email_sender.messages) == 2
    new_token = token_from(email_sender)
    assert new_token != old_token
    assert verify(client, old_token, "Second-Password-12345!").status_code == 400
    assert verify(client, new_token, "First-Password-12345!").status_code == 400
    assert verify(client, new_token, "Second-Password-12345!").status_code == 200
    assert login(client, password="Second-Password-12345!").status_code == 200
    assert login(client, password="First-Password-12345!").status_code == 401


def test_reregistration_cannot_change_a_verified_account(client, email_sender):
    register(client)
    assert verify(client, token_from(email_sender)).status_code == 200
    again = register(client, password="Attacker-Password-12345!")
    assert again.status_code == 202
    assert len(email_sender.messages) == 1
    assert login(client).status_code == 200
    assert login(client, password="Attacker-Password-12345!").status_code == 401


def test_reregistration_leaves_inactive_and_admin_accounts_alone(client, email_sender, db_session):
    register(client)
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    user.is_active = False
    db_session.commit()
    original_hash = user.password_hash
    register(client, password="Attacker-Password-12345!")
    db_session.expire_all()
    assert db_session.scalar(select(User).where(User.email == "test@example.com")).password_hash == original_hash
    assert len(email_sender.messages) == 1


def test_verification_requires_the_stored_password(client, email_sender):
    register(client)
    token = token_from(email_sender)
    assert verify(client, token, "Some-Other-Password-123!").status_code == 400
    assert verify(client, token).status_code == 200  # the token was not consumed by the failed attempt


# ---- resend verification ----------------------------------------------------------
def test_resend_replaces_old_token(client, email_sender):
    register(client)
    old_token = token_from(email_sender)
    response = client.post("/auth/resend-verification", json={"email": "test@example.com"})
    assert response.status_code == 202 and len(email_sender.messages) == 2
    new_token = token_from(email_sender)
    assert new_token != old_token
    assert verify(client, old_token).status_code == 400
    assert verify(client, new_token).status_code == 200


def test_resend_response_is_generic_and_sends_nothing_for_unknown_or_verified(client, email_sender):
    unknown = client.post("/auth/resend-verification", json={"email": "nobody@example.com"})
    register(client)
    assert verify(client, token_from(email_sender)).status_code == 200
    verified = client.post("/auth/resend-verification", json={"email": "test@example.com"})
    assert (unknown.status_code, unknown.json()) == (verified.status_code, verified.json())
    assert len(email_sender.messages) == 1


def test_resend_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "RESEND_LIMIT", 1)
    assert client.post("/auth/resend-verification", json={"email": "a@example.com"}).status_code == 202
    assert client.post("/auth/resend-verification", json={"email": "a@example.com"}).status_code == 429


# ---- refresh grace data cleared ---------------------------------------------------
def test_grace_data_is_cleared_when_family_is_revoked_by_logout(client, registered_user, db_session):
    original = login(client, registered_user["email"], registered_user["password"]).json()["refresh_token"]
    child = client.post("/auth/refresh", json={"refresh_token": original}).json()["refresh_token"]
    db_session.expire_all()
    assert db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original))).replacement_token_ciphertext
    assert client.post("/auth/logout", json={"refresh_token": child}).status_code == 200
    db_session.expire_all()
    for row in db_session.execute(select(RefreshToken)).scalars():
        assert row.replacement_token_ciphertext is None and row.grace_until is None and row.revoked_at is not None


def test_grace_data_is_cleared_on_replay_revocation(client, registered_user, db_session):
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    client.post("/auth/refresh", json={"refresh_token": original})
    parent = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original)))
    parent.grace_until = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.post("/auth/refresh", json={"refresh_token": original}).status_code == 401
    db_session.expire_all()
    for row in db_session.execute(select(RefreshToken)).scalars():
        assert row.replacement_token_ciphertext is None and row.grace_until is None


def test_expired_grace_data_is_cleared_on_next_rotation(client, registered_user, db_session):
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    child = client.post("/auth/refresh", json={"refresh_token": original}).json()["refresh_token"]
    parent = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original)))
    parent.grace_until = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.post("/auth/refresh", json={"refresh_token": child}).status_code == 200
    db_session.expire_all()
    parent = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original)))
    assert parent.replacement_token_ciphertext is None and parent.grace_until is None


def test_login_sweeps_other_accounts_expired_grace_data(client, registered_user, db_session):
    other = User(email="other@example.com", password_hash=hash_password(PASSWORD), email_verified=True,
                 age_confirmed=True, terms_version="1.0", consented_at=utcnow())
    db_session.add(other)
    db_session.commit()
    stale = RefreshToken(user_id=other.id, family_id=uuid.uuid4(), token_hash="h" * 64,
                         expires_at=utcnow() + timedelta(days=1), used_at=utcnow(),
                         grace_until=utcnow() - timedelta(minutes=5), replacement_token_ciphertext=b"stale")
    db_session.add(stale)
    db_session.commit()
    assert client.post("/auth/login", json=registered_user).status_code == 200
    db_session.expire_all()
    row = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == "h" * 64))
    assert row.replacement_token_ciphertext is None and row.grace_until is None


# ---- development verification command ---------------------------------------------
def test_dev_verify_refuses_outside_development(monkeypatch, capsys):
    from app import dev_verify
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert dev_verify.main(["a@example.com"]) == 1
    assert "refusing" in capsys.readouterr().err.lower()


def test_dev_verify_refuses_non_local_database(monkeypatch, capsys):
    from app import dev_verify
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+psycopg://u:p@db.internal:5432/idlepay")
    assert dev_verify.main(["a@example.com"]) == 1
    assert "local database" in capsys.readouterr().err


def test_dev_verify_prints_a_working_link(client, db_session, monkeypatch, capsys, email_sender):
    from app import dev_verify
    register(client)
    monkeypatch.setattr(dev_verify, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    assert dev_verify.main(["test@example.com"]) == 0
    token = re.search(r"#token=(\S+)", capsys.readouterr().out).group(1)
    assert verify(client, token).status_code == 200


# ---- audit logging ----------------------------------------------------------------
def test_login_events_are_logged_without_secrets(client, registered_user, caplog):
    caplog.set_level(logging.INFO, logger="idlepay.auth")
    login(client, registered_user["email"], "Wrong-Password-999!")
    success = login(client, registered_user["email"], registered_user["password"]).json()
    events = audit_events(caplog)
    assert any(e["event"] == "login" and e["outcome"] == "failure" and e["reason"] == "bad_password" for e in events)
    assert any(e["event"] == "login" and e["outcome"] == "success" for e in events)
    text = caplog.text
    for forbidden in (registered_user["password"], "Wrong-Password-999!", registered_user["email"],
                      success["access_token"], success["refresh_token"]):
        assert forbidden not in text
    assert all(e.get("email_hint", "r***@example.com") == "r***@example.com" for e in events)


def test_refresh_replay_and_logout_are_logged(client, registered_user, db_session, caplog):
    caplog.set_level(logging.INFO, logger="idlepay.auth")
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    child = client.post("/auth/refresh", json={"refresh_token": original}).json()["refresh_token"]
    parent = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original)))
    parent.grace_until = utcnow() - timedelta(seconds=1)
    db_session.commit()
    client.post("/auth/refresh", json={"refresh_token": original})
    client.post("/auth/logout", json={"refresh_token": child})
    names = [e["event"] for e in audit_events(caplog)]
    assert "refresh_replay" in names
    for token in (original, child):
        assert token not in caplog.text


def test_admin_2fa_changes_are_logged_without_secret(client, db_session, caplog):
    caplog.set_level(logging.INFO, logger="idlepay.auth")
    make_admin(db_session)
    setup_login = login(client, "admin1e@example.com", ADMIN_PASSWORD).json()
    headers = {"Authorization": f"Bearer {setup_login['setup_token']}"}
    secret = client.post("/auth/admin/2fa/setup", headers=headers).json()["secret"]
    client.post("/auth/admin/2fa/enable", headers=headers, json={"code": "000000"})
    client.post("/auth/admin/2fa/enable", headers=headers, json={"code": pyotp.TOTP(secret).now()})
    events = audit_events(caplog)
    assert any(e["event"] == "admin_2fa_setup" for e in events)
    assert any(e["event"] == "admin_2fa_enable" and e["outcome"] == "failure" for e in events)
    assert any(e["event"] == "admin_2fa_enable" and e["outcome"] == "success" for e in events)
    assert secret not in caplog.text


def test_rate_limit_block_is_logged(client, caplog, monkeypatch):
    caplog.set_level(logging.INFO, logger="idlepay.auth")
    monkeypatch.setattr(settings, "LOGIN_LIMIT", 1)
    login(client, "x@example.com")
    login(client, "x@example.com")
    assert any(e["event"] == "rate_limited" for e in audit_events(caplog))
    assert "x@example.com" not in caplog.text


# ---- migrations and models agree --------------------------------------------------
def test_model_declares_one_unique_email_index():
    from sqlalchemy import UniqueConstraint
    from app.database import Base
    table = Base.metadata.tables["users"]
    indexes = {index.name: index for index in table.indexes}
    assert indexes["ix_users_email"].unique is True
    assert not [c for c in table.constraints
                if isinstance(c, UniqueConstraint) and {col.name for col in c.columns} == {"email"}]


POSTGRES_URL = os.environ.get("IDLEPAY_TEST_POSTGRES_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="set IDLEPAY_TEST_POSTGRES_URL to a throwaway PostgreSQL database")
def test_migrations_match_models():
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from app.database import Base
    assert "test" in (make_url(POSTGRES_URL).database or "").lower(), \
        "Refusing to run: the database name must contain 'test' (migrations are applied then rolled back)."
    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    engine = create_engine(POSTGRES_URL)
    try:
        with engine.begin() as connection:
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
            diff = compare_metadata(MigrationContext.configure(connection, opts={"compare_type": True}), Base.metadata)
            command.downgrade(cfg, "base")
    finally:
        engine.dispose()
    assert diff == []
