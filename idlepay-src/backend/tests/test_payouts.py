import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.core.clock import utcnow
from app.core.money import GB
from app.core.security import create_access_token, hash_password
from app.models.ledger import LedgerEntry, Payout, PayoutEvent
from app.models.user import User
from app.services.payout_providers import PROVIDERS

EMAIL = "payee@example.com"


def usage(user_id, report_id, nbytes):
    now = utcnow()
    return {"report_id": report_id, "user_ref": user_id, "bytes": nbytes,
            "period_start": (now - timedelta(hours=1)).isoformat(), "period_end": now.isoformat()}


@pytest.fixture
def funded(client, auth_headers, partner_key, user_id):
    """The registered user with $6.00 available (60 GB shared)."""
    assert client.post("/sharing/consent", headers=auth_headers, json={"policy_version": "1.0", "daily_cap_gb": 100}).status_code == 200
    result = client.post("/partner/usage", headers={"X-Partner-Key": partner_key}, json={"reports": [usage(user_id, "fund", 60 * GB)]})
    assert result.json()["results"][0]["credited_micros"] == 6_000_000
    return auth_headers


def pay(client, headers, key="key-00000001", cents=500, method="PayPal", destination=EMAIL):
    return client.post("/payouts", headers={**headers, "Idempotency-Key": key},
                       json={"method": method, "destination": destination, "gross_cents": cents})


def balance(client, headers):
    return client.get("/earnings/summary", headers=headers).json()["balance_micros"]


def make_admin(db_session, client, email="boss@example.com"):
    admin = User(email=email, password_hash=hash_password("Admin-Password-123!"), email_verified=True, age_confirmed=True,
                 terms_version="1.0", consented_at=utcnow(), role="admin")
    db_session.add(admin)
    db_session.commit()
    return admin, {"Authorization": f"Bearer {create_access_token(str(admin.id))}"}


# ---- requesting ------------------------------------------------------------------------------
def test_payout_computes_fee_server_side_and_reserves_balance(client, db_session, funded):
    response = pay(client, funded)
    assert response.status_code == 201
    body = response.json()
    assert (body["gross_cents"], body["fee_cents"], body["net_cents"], body["status"]) == (500, 100, 400, "pending_review")
    assert body["destination_hint"] == "p***@example.com" and EMAIL not in response.text
    assert "first_payout" in body["review_reasons"]
    assert balance(client, funded) == 1_000_000  # $6.00 minus the $5.00 reserved
    reserve = db_session.scalar(select(LedgerEntry).where(LedgerEntry.kind == "payout_reserve"))
    assert reserve.amount_micros == -5_000_000


def test_client_cannot_choose_the_fee(client, funded):
    response = client.post("/payouts", headers={**funded, "Idempotency-Key": "key-00000002"},
                           json={"method": "PayPal", "destination": EMAIL, "gross_cents": 500, "fee_cents": 0, "net_cents": 500})
    assert response.status_code == 201 and response.json()["fee_cents"] == 100


def test_same_earnings_cannot_be_withdrawn_twice(client, funded):
    assert pay(client, funded, key="key-aaaaaaaa", cents=500).status_code == 201
    second = pay(client, funded, key="key-bbbbbbbb", cents=500)
    assert second.status_code == 400 and "available balance" in second.json()["detail"]
    assert balance(client, funded) == 1_000_000


def test_cannot_withdraw_more_than_balance(client, funded):
    assert pay(client, funded, cents=601).status_code == 400
    assert balance(client, funded) == 6_000_000


def test_minimum_payout(client, funded):
    assert pay(client, funded, cents=499).status_code == 400


@pytest.mark.parametrize("method,destination", [("PayPal", "not-an-email"), ("Bank transfer", "short"), ("USDC", "0x123")])
def test_destination_validation(client, funded, method, destination):
    assert pay(client, funded, method=method, destination=destination).status_code == 400


def test_idempotency_key_required_and_replays(client, db_session, funded):
    assert client.post("/payouts", headers=funded, json={"method": "PayPal", "destination": EMAIL, "gross_cents": 500}).status_code == 422
    first = pay(client, funded, key="replay-key-1")
    again = pay(client, funded, key="replay-key-1")
    assert first.status_code == 201 and again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(Payout)) == 1
    assert db_session.scalar(select(func.count()).select_from(LedgerEntry).where(LedgerEntry.kind == "payout_reserve")) == 1
    assert balance(client, funded) == 1_000_000


def test_same_key_with_different_details_is_a_conflict(client, funded):
    pay(client, funded, key="conflict-key", cents=500)
    assert pay(client, funded, key="conflict-key", cents=550).status_code == 409


def test_large_payouts_are_flagged(client, funded, monkeypatch):
    monkeypatch.setattr(settings, "LARGE_PAYOUT_CENTS", 500)
    assert "large_amount" in pay(client, funded).json()["review_reasons"]


def test_destination_is_stored_encrypted(client, db_session, funded):
    pay(client, funded)
    stored = db_session.scalar(select(Payout))
    assert EMAIL.encode() not in stored.destination_ciphertext
    from app.core.security import decrypt_payout_destination
    assert decrypt_payout_destination(stored.destination_ciphertext) == EMAIL


def test_payout_status_history_starts_at_pending(client, db_session, funded):
    pay(client, funded)
    event = db_session.scalar(select(PayoutEvent))
    assert (event.from_status, event.to_status, event.actor_user_id) == (None, "pending_review", None)


def test_users_see_only_their_own_payouts(client, db_session, funded):
    payout_id = pay(client, funded).json()["id"]
    assert len(client.get("/payouts", headers=funded).json()) == 1
    assert client.get(f"/payouts/{payout_id}", headers=funded).json()["user_id"] is None
    other = User(email="other@example.com", password_hash=hash_password("x" * 14), email_verified=True, age_confirmed=True,
                 terms_version="1.0", consented_at=utcnow())
    db_session.add(other)
    db_session.commit()
    stranger = {"Authorization": f"Bearer {create_access_token(str(other.id))}"}
    assert client.get(f"/payouts/{payout_id}", headers=stranger).status_code == 404
    assert client.get("/payouts", headers=stranger).json() == []
    assert client.get("/payouts").status_code == 401


# ---- admin review -------------------------------------------------------------------------------
def test_admin_endpoints_require_admin(client, funded):
    payout_id = pay(client, funded).json()["id"]
    assert client.get("/admin/payouts", headers=funded).status_code == 403
    assert client.post(f"/admin/payouts/{payout_id}/approve", headers=funded).status_code == 403
    assert client.get("/admin/payouts").status_code == 401


def test_admin_approves_and_history_records_actor(client, db_session, funded):
    admin, headers = make_admin(db_session, client)
    payout_id = pay(client, funded).json()["id"]
    listed = client.get("/admin/payouts?status=pending_review", headers=headers).json()
    assert [p["id"] for p in listed] == [payout_id] and listed[0]["user_id"]
    approved = client.post(f"/admin/payouts/{payout_id}/approve", headers=headers)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert client.post(f"/admin/payouts/{payout_id}/approve", headers=headers).status_code == 409
    last = db_session.scalars(select(PayoutEvent).order_by(PayoutEvent.id.desc())).first()
    assert (last.from_status, last.to_status, last.actor_user_id) == ("pending_review", "approved", admin.id)


def test_reject_returns_the_reserved_amount_once(client, db_session, funded):
    _, headers = make_admin(db_session, client)
    payout_id = pay(client, funded).json()["id"]
    assert balance(client, funded) == 1_000_000
    rejected = client.post(f"/admin/payouts/{payout_id}/reject", headers=headers, json={"reason": "Suspicious destination"})
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert balance(client, funded) == 6_000_000
    assert client.post(f"/admin/payouts/{payout_id}/reject", headers=headers, json={"reason": "again please"}).status_code == 409
    assert balance(client, funded) == 6_000_000
    assert client.post(f"/admin/payouts/{payout_id}/approve", headers=headers).status_code == 409


def test_reject_requires_a_reason(client, db_session, funded):
    _, headers = make_admin(db_session, client)
    payout_id = pay(client, funded).json()["id"]
    assert client.post(f"/admin/payouts/{payout_id}/reject", headers=headers, json={"reason": ""}).status_code == 422


def test_admin_cannot_review_their_own_payout(client, db_session):
    admin, headers = make_admin(db_session, client)
    db_session.add(LedgerEntry(user_id=admin.id, kind="earning", amount_micros=5_000_000, bytes_credited=0, day=utcnow().date()))
    db_session.commit()
    payout_id = pay(client, headers, key="admin-own-1").json()["id"]
    assert client.post(f"/admin/payouts/{payout_id}/approve", headers=headers).status_code == 403
    assert client.post(f"/admin/payouts/{payout_id}/reject", headers=headers, json={"reason": "self review"}).status_code == 403


def test_admin_2fa_is_enforced_when_required(client, db_session, funded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_2FA_REQUIRED", True)
    _, headers = make_admin(db_session, client)
    assert client.get("/admin/payouts", headers=headers).status_code == 403


# ---- sending (real money stays off) -----------------------------------------------------------------
class FakeProvider:
    sent = []
    fail = False

    def send(self, *, payout_id, method, destination, amount_cents):
        if FakeProvider.fail:
            raise RuntimeError("provider down")
        FakeProvider.sent.append((payout_id, method, destination, amount_cents))
        return "ext-123"


def approved_payout(client, db_session, funded, method="PayPal", destination=EMAIL):
    admin, headers = make_admin(db_session, client)
    payout_id = pay(client, funded, method=method, destination=destination).json()["id"]
    client.post(f"/admin/payouts/{payout_id}/approve", headers=headers)
    return payout_id, headers


def test_sending_is_disabled_by_default(client, db_session, funded):
    payout_id, headers = approved_payout(client, db_session, funded)
    assert settings.PAYOUTS_ENABLED is False and not PROVIDERS
    response = client.post(f"/admin/payouts/{payout_id}/send", headers=headers)
    assert response.status_code == 409 and "disabled" in response.json()["detail"]


def test_enabled_without_provider_still_refuses(client, db_session, funded, monkeypatch):
    payout_id, headers = approved_payout(client, db_session, funded)
    monkeypatch.setattr(settings, "PAYOUTS_ENABLED", True)
    assert client.post(f"/admin/payouts/{payout_id}/send", headers=headers).status_code == 409


def test_send_with_provider_marks_sent_once(client, db_session, funded, monkeypatch):
    FakeProvider.sent, FakeProvider.fail = [], False
    monkeypatch.setattr(settings, "PAYOUTS_ENABLED", True)
    monkeypatch.setattr(settings, "PAYOUT_PROVIDER", "fake")
    monkeypatch.setitem(PROVIDERS, "fake", FakeProvider)
    payout_id, headers = approved_payout(client, db_session, funded)
    sent = client.post(f"/admin/payouts/{payout_id}/send", headers=headers)
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert FakeProvider.sent == [(payout_id, "PayPal", EMAIL, 400)]  # the net amount, with the payout id as idempotency key
    assert client.post(f"/admin/payouts/{payout_id}/send", headers=headers).status_code == 409
    assert len(FakeProvider.sent) == 1


def test_provider_failure_leaves_payout_approved(client, db_session, funded, monkeypatch):
    FakeProvider.sent, FakeProvider.fail = [], True
    monkeypatch.setattr(settings, "PAYOUTS_ENABLED", True)
    monkeypatch.setattr(settings, "PAYOUT_PROVIDER", "fake")
    monkeypatch.setitem(PROVIDERS, "fake", FakeProvider)
    payout_id, headers = approved_payout(client, db_session, funded)
    assert client.post(f"/admin/payouts/{payout_id}/send", headers=headers).status_code == 502
    db_session.expire_all()
    assert db_session.get(Payout, uuid.UUID(payout_id)).status == "approved"
    FakeProvider.fail = False


def test_unapproved_payout_cannot_be_sent(client, db_session, funded, monkeypatch):
    monkeypatch.setattr(settings, "PAYOUTS_ENABLED", True)
    monkeypatch.setattr(settings, "PAYOUT_PROVIDER", "fake")
    monkeypatch.setitem(PROVIDERS, "fake", FakeProvider)
    _, headers = make_admin(db_session, client)
    payout_id = pay(client, funded).json()["id"]
    assert client.post(f"/admin/payouts/{payout_id}/send", headers=headers).status_code == 409


# ---- configuration -------------------------------------------------------------------------------------
def test_payout_data_key_is_required_outside_development():
    import base64, secrets
    from pydantic import ValidationError
    from app.config import Settings
    good = dict(DATABASE_URL="sqlite+pysqlite://", JWT_SECRET="j" * 40, ENVIRONMENT="production",
                REFRESH_GRACE_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
                PAYOUT_DATA_KEY=base64.b64encode(secrets.token_bytes(32)).decode())
    assert Settings(**good).PAYOUTS_ENABLED is False
    for override in ({"PAYOUT_DATA_KEY": None}, {"PAYOUT_DATA_KEY": "bad key!"}, {"PAYOUT_DATA_KEY": good["REFRESH_GRACE_KEY"]}):
        with pytest.raises(ValidationError):
            Settings(**{**good, **override})


# ---- network-specific crypto payout request validation -----------------------------------------
@pytest.mark.parametrize("method,destination", [
    ("USDT_TRON", "T" + "1" * 33),
    ("USDT_BSC", "0x" + "a" * 40),
])
def test_network_specific_usdt_destinations_are_accepted(client, funded, method, destination):
    response = pay(client, funded, key="crypto-network-" + method.lower(), method=method, destination=destination)
    assert response.status_code == 201
    assert response.json()["method"] == method
    assert destination not in response.text


@pytest.mark.parametrize("method,destination", [
    ("USDT_TRON", "0x" + "a" * 40),
    ("USDT_BSC", "T" + "1" * 33),
])
def test_usdt_network_mismatch_is_rejected(client, funded, method, destination):
    response = pay(client, funded, key="crypto-invalid-" + method.lower(), method=method, destination=destination)
    assert response.status_code == 400


def test_crypto_payout_requires_separate_enable_flag(client, db_session, funded, monkeypatch):
    FakeProvider.sent = []
    monkeypatch.setattr(settings, "PAYOUTS_ENABLED", True)
    monkeypatch.setattr(settings, "CRYPTO_PAYOUTS_ENABLED", False)
    monkeypatch.setattr(settings, "PAYOUT_PROVIDER", "fake")
    monkeypatch.setitem(PROVIDERS, "fake", FakeProvider)
    payout_id, headers = approved_payout(client, db_session, funded, method="USDT_TRON", destination="T" + "1" * 33)
    response = client.post(f"/admin/payouts/{payout_id}/send", headers=headers)
    assert response.status_code == 409 and "Crypto payouts are disabled" in response.json()["detail"]
    assert not FakeProvider.sent
