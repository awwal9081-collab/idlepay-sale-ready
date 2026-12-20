import os
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["JWT_SECRET"] = "idlepay-test-only-secret-not-for-production-123456"
os.environ["ENVIRONMENT"] = "development"
os.environ["TERMS_VERSION"] = "1.0"
# TestClient sends "Host: testserver"; TrustedHostMiddleware rejects it unless allowed.
os.environ["ALLOWED_HOSTS"] = "testserver,localhost,127.0.0.1"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.database import Base, get_db
from app.main import app
from app.models import *
from app.services import rate_limit
import app.api.auth as auth_module
import app.api.earnings as earnings_module
from app.services import hub as hub_module

class TestEmailSender:
    def __init__(self):
        self.messages = []
    def send_verification(self, email, verification_url):
        self.messages.append({"email": email, "url": verification_url})

@pytest.fixture
def db_session(tmp_path, monkeypatch):
    # A file-backed SQLite database gives the request session and the rate
    # limiter genuinely separate connections/transactions. WAL allows the
    # limiter's committed write while a request has an open read transaction.
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'idlepay-test.db'}",
        connect_args={"timeout": 10},
    )
    @event.listens_for(engine, "connect")
    def configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False,
                                       autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(rate_limit, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(hub_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(earnings_module, "SessionLocal", TestingSessionLocal)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

@pytest.fixture
def email_sender(monkeypatch):
    sender = TestEmailSender()
    monkeypatch.setattr(auth_module, "email_sender", sender)
    return sender

@pytest.fixture
def client(db_session, monkeypatch, email_sender):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

@pytest.fixture
def registered_user(client, email_sender):
    response = client.post("/auth/register", json={
        "email": "registered@example.com",
        "password": "Strong-Test-Password-123!",
        "age_confirmed": True,
        "terms_version": "1.0",
    })
    assert response.status_code == 202
    from urllib.parse import urlsplit, parse_qs
    token = parse_qs(urlsplit(email_sender.messages[0]["url"]).fragment)["token"][0]
    verified = client.post("/auth/verify", json={"token": token, "password": "Strong-Test-Password-123!"})
    assert verified.status_code == 200
    return {"email": "registered@example.com", "password": "Strong-Test-Password-123!"}


@pytest.fixture
def partner_key(db_session):
    from app.core.security import hash_token
    from app.models.ledger import Partner
    key = "ipk_test_key_for_unit_tests_0123456789"
    db_session.add(Partner(name="TestPartner", api_key_hash=hash_token(key)))
    db_session.commit()
    return key

@pytest.fixture
def auth_headers(client, registered_user):
    response = client.post("/auth/login", json=registered_user)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

@pytest.fixture
def user_id(client, auth_headers):
    return client.get("/auth/me", headers=auth_headers).json()["id"]
