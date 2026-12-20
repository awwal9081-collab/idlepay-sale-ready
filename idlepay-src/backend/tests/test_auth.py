from datetime import timedelta
from urllib.parse import urlsplit, parse_qs
import uuid
import jwt
import pyotp
import pytest
from sqlalchemy import select
from app.config import settings
from app.models.user import User
from app.models.auth_token import RefreshToken, EmailVerificationToken
from app.models.auth_token import RateLimitBucket
from app.core.security import hash_password, create_access_token, utcnow, hash_token
from app.services.rate_limit import identity_key
import app.api.auth as auth_module

PASSWORD = "Strong-Test-Password-123!"

def register(client, email="test@example.com", **overrides):
    payload = {"email": email, "password": "Strong-Test-Password-123!", "age_confirmed": True, "terms_version": "1.0"}
    payload.update(overrides)
    return client.post("/auth/register", json=payload)

def verification_token(sender, index=0):
    return parse_qs(urlsplit(sender.messages[index]["url"]).fragment)["token"][0]

def test_register_returns_202(client):
    assert register(client).status_code == 202

def test_duplicate_registration_same_status_and_body(client):
    first = register(client)
    second = register(client)
    assert (first.status_code, first.json()) == (second.status_code, second.json())

def test_registration_age_confirmation_required(client):
    response = register(client, age_confirmed=False)
    assert response.status_code == 400

def test_registration_current_terms_required(client):
    response = register(client, terms_version="old")
    assert response.status_code == 400

def test_registration_persists_age_and_terms_consent(client, db_session):
    register(client)
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    assert user.age_confirmed is True and user.terms_version == "1.0" and user.consented_at is not None

def test_registration_unique_constraint_race_returns_generic_response(client, db_session, monkeypatch):
    from sqlalchemy.exc import IntegrityError
    first = register(client)
    # Force the insert/flush to lose a unique-key race. The follow-up lookup
    # simulates the competing transaction's committed email row.
    original_flush = db_session.flush
    original_scalar = db_session.scalar
    scalar_calls = {"count": 0}
    def race_flush(*args, **kwargs):
        raise IntegrityError("INSERT users", {}, Exception("duplicate key"))
    def race_scalar(statement, *args, **kwargs):
        scalar_calls["count"] += 1
        if scalar_calls["count"] == 1:
            return None  # pre-insert existence check
        return uuid.uuid4()  # post-rollback check sees the winning insert
    monkeypatch.setattr(db_session, "flush", race_flush)
    monkeypatch.setattr(db_session, "scalar", race_scalar)
    raced = register(client, email="race@example.com")
    monkeypatch.setattr(db_session, "flush", original_flush)
    monkeypatch.setattr(db_session, "scalar", original_scalar)
    assert raced.status_code == first.status_code and raced.json() == first.json()

def test_verification_link_uses_frontend_fragment(client, email_sender):
    register(client)
    url = email_sender.messages[0]["url"]
    assert "#token=" in url and "?token=" not in url

def test_verification_marks_user_verified(client, email_sender, db_session):
    register(client)
    token = verification_token(email_sender)
    assert client.post("/auth/verify", json={"token": token, "password": PASSWORD}).status_code == 200
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    assert user.email_verified is True

def test_verification_token_is_single_use(client, email_sender):
    register(client); token = verification_token(email_sender)
    assert client.post("/auth/verify", json={"token": token, "password": PASSWORD}).status_code == 200
    assert client.post("/auth/verify", json={"token": token, "password": PASSWORD}).status_code == 400

def test_verification_rejects_unknown_token(client):
    assert client.post("/auth/verify", json={"token": "x" * 50, "password": PASSWORD}).status_code == 400

def test_verification_expiry(client, email_sender, db_session):
    register(client); token = verification_token(email_sender)
    record = db_session.scalar(select(EmailVerificationToken))
    record.expires_at = utcnow() - timedelta(seconds=1); db_session.commit()
    assert client.post("/auth/verify", json={"token": token, "password": PASSWORD}).status_code == 400

def test_login_unknown_email_generic_401(client):
    response = client.post("/auth/login", json={"email":"unknown@example.com","password":"Strong-Test-Password-123!"})
    assert response.status_code == 401 and response.json()["detail"] == auth_module.GENERIC_LOGIN_ERROR

def test_login_unknown_email_runs_dummy_argon2(client, monkeypatch):
    calls = []
    original = auth_module.verify_password
    def wrapped(password, encoded):
        calls.append(encoded)
        return original(password, encoded)
    monkeypatch.setattr(auth_module, "verify_password", wrapped)
    client.post("/auth/login", json={"email":"absent@example.com","password":"Strong-Test-Password-123!"})
    from app.core.security import DUMMY_PASSWORD_HASH
    assert calls == [DUMMY_PASSWORD_HASH]

def test_login_wrong_password_generic_401(client, registered_user):
    response = client.post("/auth/login", json={"email":registered_user["email"],"password":"Wrong-Password-123!"})
    assert response.status_code == 401 and response.json()["detail"] == auth_module.GENERIC_LOGIN_ERROR

def test_login_unverified_account_generic_401(client):
    register(client)
    response = client.post("/auth/login", json={"email":"test@example.com","password":"Strong-Test-Password-123!"})
    assert response.status_code == 401 and response.json()["detail"] == auth_module.GENERIC_LOGIN_ERROR

def test_login_inactive_account_generic_401(client, registered_user, db_session):
    user = db_session.scalar(select(User).where(User.email == registered_user["email"]))
    user.is_active = False; db_session.commit()
    response = client.post("/auth/login", json=registered_user)
    assert response.status_code == 401 and response.json()["detail"] == auth_module.GENERIC_LOGIN_ERROR

def test_login_returns_access_and_refresh(client, registered_user):
    response = client.post("/auth/login", json=registered_user)
    assert response.status_code == 200
    assert response.json()["access_token"] and response.json()["refresh_token"]

def test_failed_login_counter_commits(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_LIMIT", 50)
    client.post("/auth/login", json={"email":"nope@example.com","password":"Wrong-Password-123!"})
    key = identity_key("login-email-ip", "nope@example.com:testclient")
    row = db_session.get(RateLimitBucket, key)
    assert row is not None and row.count == 1

def test_rate_limit_returns_429(client, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_LIMIT", 2)
    payload = {"email":"blocked@example.com","password":"Wrong-Password-123!"}
    assert client.post("/auth/login", json=payload).status_code == 401
    assert client.post("/auth/login", json=payload).status_code == 401
    assert client.post("/auth/login", json=payload).status_code == 429

def test_rate_limit_increments_after_429(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_LIMIT", 1)
    payload = {"email":"blocked2@example.com","password":"Wrong-Password-123!"}
    client.post("/auth/login", json=payload)
    assert client.post("/auth/login", json=payload).status_code == 429
    row = db_session.get(RateLimitBucket, identity_key("login-email-ip", "blocked2@example.com:testclient"))
    assert row.count == 2

def test_refresh_rotates_token(client, registered_user):
    login = client.post("/auth/login", json=registered_user).json()
    rotated = client.post("/auth/refresh", json={"refresh_token":login["refresh_token"]})
    assert rotated.status_code == 200 and rotated.json()["refresh_token"] != login["refresh_token"]

def test_refresh_grace_returns_same_replacement(client, registered_user):
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    first = client.post("/auth/refresh", json={"refresh_token":original}).json()["refresh_token"]
    second = client.post("/auth/refresh", json={"refresh_token":original}).json()["refresh_token"]
    assert first == second

def test_refresh_replay_outside_grace_revokes_family(client, registered_user, db_session, monkeypatch):
    monkeypatch.setattr(settings, "REFRESH_GRACE_SECONDS", 0)
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    child = client.post("/auth/refresh", json={"refresh_token":original}).json()["refresh_token"]
    # Force grace expiry deterministically.
    parent = db_session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(original)))
    parent.grace_until = utcnow() - timedelta(seconds=1); db_session.commit()
    replay = client.post("/auth/refresh", json={"refresh_token":original})
    assert replay.status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token":child}).status_code == 401
    rows = db_session.execute(select(RefreshToken)).scalars().all()
    assert all(row.revoked_at is not None for row in rows)

def test_refresh_unknown_token_rejected(client):
    assert client.post("/auth/refresh", json={"refresh_token":"z" * 60}).status_code == 401

def test_logout_revokes_entire_family(client, registered_user, db_session):
    original = client.post("/auth/login", json=registered_user).json()["refresh_token"]
    child = client.post("/auth/refresh", json={"refresh_token":original}).json()["refresh_token"]
    assert client.post("/auth/logout", json={"refresh_token":child}).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token":original}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token":child}).status_code == 401
    assert all(row.revoked_at is not None for row in db_session.execute(select(RefreshToken)).scalars())

def test_me_valid_token(client, registered_user):
    login = client.post("/auth/login", json=registered_user).json()
    response = client.get("/auth/me", headers={"Authorization":f"Bearer {login['access_token']}"})
    assert response.status_code == 200 and response.json()["email"] == registered_user["email"]

def test_me_invalid_token(client):
    assert client.get("/auth/me", headers={"Authorization":"Bearer invalid"}).status_code == 401

def test_me_expired_token(client, registered_user):
    user = User
    from app.models.user import User as UserModel
    import uuid as uuid_module
    uid = uuid_module.uuid4()
    payload = {"sub":str(uid),"type":"access","iat":utcnow()-timedelta(hours=1),
               "exp":utcnow()-timedelta(minutes=1),"jti":"expired"}
    expired = jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization":f"Bearer {expired}"}).status_code == 401

def test_me_wrong_token_type(client):
    payload = {"sub":str(uuid.uuid4()),"type":"refresh","iat":utcnow(),
               "exp":utcnow()+timedelta(minutes=1),"jti":"wrong-type"}
    wrong = jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization":f"Bearer {wrong}"}).status_code == 401

def test_me_inactive_user_rejected(client, registered_user, db_session):
    login = client.post("/auth/login", json=registered_user).json()
    user = db_session.scalar(select(User).where(User.email == registered_user["email"]))
    user.is_active = False; db_session.commit()
    assert client.get("/auth/me", headers={"Authorization":f"Bearer {login['access_token']}"}).status_code == 401

def test_admin_route_denies_normal_user(client, registered_user):
    token = client.post("/auth/login", json=registered_user).json()["access_token"]
    assert client.get("/auth/admin/check", headers={"Authorization":f"Bearer {token}"}).status_code == 403

def test_admin_setup_session_and_enable_2fa(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_2FA_REQUIRED", True)
    admin = User(email="admin@example.com", password_hash=hash_password("Admin-Password-123!"),
                 email_verified=True, age_confirmed=True, terms_version="1.0",
                 consented_at=utcnow(), role="admin")
    db_session.add(admin); db_session.commit()
    login = client.post("/auth/login", json={"email":admin.email,"password":"Admin-Password-123!"}).json()
    assert login["requires_2fa_setup"] is True and login["setup_token"]
    headers = {"Authorization":f"Bearer {login['setup_token']}"}
    setup = client.post("/auth/admin/2fa/setup", headers=headers)
    assert setup.status_code == 200
    code = pyotp.TOTP(setup.json()["secret"]).now()
    enabled = client.post("/auth/admin/2fa/enable", headers=headers, json={"code":code})
    assert enabled.status_code == 200
    assert client.get("/auth/admin/check", headers={"Authorization":f"Bearer {create_access_token(admin.id)}"}).status_code == 200

def test_admin_setup_token_cannot_access_regular_me(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_2FA_REQUIRED", True)
    admin = User(email="setupadmin@example.com", password_hash=hash_password("Admin-Password-123!"),
                 email_verified=True, age_confirmed=True, terms_version="1.0",
                 consented_at=utcnow(), role="admin")
    db_session.add(admin); db_session.commit()
    result = client.post("/auth/login", json={"email":admin.email,"password":"Admin-Password-123!"}).json()
    assert client.get("/auth/me", headers={"Authorization":f"Bearer {result['setup_token']}"}).status_code == 401


def test_me_deleted_user_rejected(client, db_session):
    user = User(email="deleted@example.com", password_hash=hash_password("Password-Deleted-123!"),
                email_verified=True, age_confirmed=True, terms_version="1.0", consented_at=utcnow())
    db_session.add(user); db_session.commit()
    token = create_access_token(user.id)
    db_session.delete(user); db_session.commit()
    response = client.get("/auth/me", headers={"Authorization":f"Bearer {token}"})
    assert response.status_code == 401


def test_production_requires_real_email_provider():
    from app.services.email import build_email_sender
    with pytest.raises(RuntimeError):
        build_email_sender("production", "")


def test_admin_without_totp_cannot_use_admin_route(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_2FA_REQUIRED", True)
    admin = User(email="nototp@example.com", password_hash=hash_password("Admin-Password-123!"),
                 email_verified=True, age_confirmed=True, terms_version="1.0",
                 consented_at=utcnow(), role="admin", totp_enabled=False)
    db_session.add(admin); db_session.commit()
    token = create_access_token(admin.id)
    response = client.get("/auth/admin/check", headers={"Authorization":f"Bearer {token}"})
    assert response.status_code == 403


def test_admin_login_requires_totp_after_enrollment(client, db_session):
    secret = pyotp.random_base32()
    admin = User(email="totpadmin@example.com", password_hash=hash_password("Admin-Password-123!"),
                 email_verified=True, age_confirmed=True, terms_version="1.0",
                 consented_at=utcnow(), role="admin", totp_secret=secret, totp_enabled=True)
    db_session.add(admin); db_session.commit()
    missing = client.post("/auth/login", json={"email":admin.email,"password":"Admin-Password-123!"})
    assert missing.status_code == 401
    code = pyotp.TOTP(secret).now()
    success = client.post("/auth/login", json={"email":admin.email,"password":"Admin-Password-123!","totp_code":code})
    assert success.status_code == 200 and success.json()["access_token"]
