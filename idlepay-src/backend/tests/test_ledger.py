from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.clock import utcnow
from app.core.money import GB, earning_micros, fee_cents
from app.models.ledger import LedgerEntry, Partner
from app.models.user import User


def report(user_id, report_id, nbytes, **overrides):
    now = utcnow()
    body = {"report_id": report_id, "user_ref": user_id, "bytes": nbytes,
            "period_start": (now - timedelta(hours=1)).isoformat(), "period_end": now.isoformat()}
    body.update(overrides)
    return body


def send(client, key, *reports):
    return client.post("/partner/usage", headers={"X-Partner-Key": key}, json={"reports": list(reports)})


def consent(client, headers, cap=None):
    body = {"policy_version": "1.0", **({"daily_cap_gb": cap} if cap else {})}
    response = client.post("/sharing/consent", headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response


def summary(client, headers):
    return client.get("/earnings/summary", headers=headers).json()


# ---- money rules -------------------------------------------------------------------
def test_money_math():
    assert earning_micros(GB) == 100_000
    assert earning_micros(100 * GB) == 10_000_000
    assert earning_micros(9_999) == 0
    assert earning_micros(10_000) == 1
    assert fee_cents(500) == 100
    assert fee_cents(1234) == 247  # 246.8 rounds half up to 247
    assert fee_cents(1) == 0


# ---- who may create earnings --------------------------------------------------------
def test_partner_endpoint_requires_a_valid_partner_key(client, user_id):
    body = {"reports": [report(user_id, "r1", GB)]}
    assert client.post("/partner/usage", json=body).status_code == 401
    assert client.post("/partner/usage", headers={"X-Partner-Key": "nope"}, json=body).status_code == 401


def test_a_users_own_token_cannot_report_traffic(client, auth_headers, user_id):
    response = client.post("/partner/usage", headers=auth_headers, json={"reports": [report(user_id, "r1", 100 * GB)]})
    assert response.status_code == 401
    assert summary(client, auth_headers)["balance_micros"] == 0


def test_deactivated_partner_key_stops_working(client, db_session, partner_key, user_id):
    partner = db_session.scalar(select(Partner))
    partner.is_active = False
    db_session.commit()
    assert send(client, partner_key, report(user_id, "r1", GB)).status_code == 401


# ---- consent gate --------------------------------------------------------------------
def test_usage_without_consent_is_rejected_and_not_credited(client, auth_headers, partner_key, user_id):
    result = send(client, partner_key, report(user_id, "r1", 5 * GB)).json()["results"][0]
    assert result["status"] == "rejected" and result["reason"] == "no_consent" and result["credited_micros"] == 0
    assert summary(client, auth_headers)["balance_micros"] == 0


def test_withdrawing_consent_stops_credits(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    assert send(client, partner_key, report(user_id, "r1", GB)).json()["results"][0]["status"] == "credited"
    assert client.post("/sharing/withdraw", headers=auth_headers).status_code == 200
    later = send(client, partner_key, report(user_id, "r2", GB)).json()["results"][0]
    assert later["status"] == "rejected" and later["reason"] == "no_consent"
    assert summary(client, auth_headers)["balance_micros"] == 100_000


# ---- crediting, idempotency, caps -----------------------------------------------------
def test_credit_updates_balance_and_usage(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    result = send(client, partner_key, report(user_id, "r1", 2 * GB)).json()["results"][0]
    assert result["status"] == "credited" and result["credited_micros"] == 200_000
    data = summary(client, auth_headers)
    assert data["balance_micros"] == 200_000 and data["today_micros"] == 200_000
    assert data["used_today_gb"] == 2.0 and data["shared_gb"] == 2.0 and data["cap_gb"] == 10.0


def test_same_report_is_never_credited_twice(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    send(client, partner_key, report(user_id, "dup-1", GB))
    again = send(client, partner_key, report(user_id, "dup-1", GB)).json()["results"][0]
    assert again["status"] == "duplicate" and again["original_status"] == "credited" and again["credited_micros"] == 0
    assert summary(client, auth_headers)["balance_micros"] == 100_000


def test_duplicate_inside_one_batch_is_credited_once(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    results = send(client, partner_key, report(user_id, "b1", GB), report(user_id, "b1", GB)).json()["results"]
    assert [r["status"] for r in results] == ["credited", "duplicate"]


def test_users_daily_cap_is_enforced(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers, cap=10)
    assert send(client, partner_key, report(user_id, "c1", 8 * GB)).json()["results"][0]["status"] == "credited"
    second = send(client, partner_key, report(user_id, "c2", 5 * GB)).json()["results"][0]
    assert second["status"] == "capped" and second["credited_micros"] == 200_000  # only 2 GB of room was left
    third = send(client, partner_key, report(user_id, "c3", GB)).json()["results"][0]
    assert third["status"] == "capped" and third["credited_micros"] == 0
    assert summary(client, auth_headers)["balance_micros"] == 1_000_000  # exactly 10 GB = $1.00


def test_hard_cap_is_ten_dollars_a_day(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers, cap=100)
    result = send(client, partner_key, report(user_id, "huge", 150 * GB)).json()["results"][0]
    assert result["status"] == "capped" and result["credited_micros"] == 10_000_000
    assert summary(client, auth_headers)["balance_micros"] == 10_000_000


def test_cap_resets_the_next_utc_day(client, auth_headers, partner_key, user_id):
    from app.core import clock
    consent(client, auth_headers, cap=5)
    frozen = clock.FrozenClock()
    clock.set_clock(frozen)
    try:
        send(client, partner_key, report(user_id, "d1", 5 * GB, period_end=frozen.now.isoformat(),
                                         period_start=(frozen.now - timedelta(hours=1)).isoformat()))
        assert summary(client, auth_headers)["used_today_gb"] == 5.0
        frozen.advance(days=1)
        later = send(client, partner_key, report(user_id, "d2", 5 * GB, period_end=frozen.now.isoformat(),
                                                 period_start=(frozen.now - timedelta(hours=1)).isoformat()))
        assert later.json()["results"][0]["status"] == "credited"
    finally:
        clock.reset_clock()


def test_tiny_reports_use_up_cap_but_earn_zero_micros(client, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    result = send(client, partner_key, report(user_id, "tiny", 5_000)).json()["results"][0]
    assert result["status"] == "credited" and result["credited_micros"] == 0
    assert summary(client, auth_headers)["used_today_gb"] == pytest.approx(5e-6)


def test_unknown_and_inactive_users_are_rejected(client, db_session, auth_headers, partner_key, user_id):
    import uuid
    consent(client, auth_headers)
    unknown = send(client, partner_key, report(str(uuid.uuid4()), "u1", GB)).json()["results"][0]
    assert unknown["status"] == "rejected" and unknown["reason"] == "unknown_user"
    user = db_session.get(User, uuid.UUID(user_id))
    user.is_active = False
    db_session.commit()
    inactive = send(client, partner_key, report(user_id, "u2", GB)).json()["results"][0]
    assert inactive["reason"] == "unknown_user"


# ---- request validation -----------------------------------------------------------------
@pytest.mark.parametrize("override", [
    {"period_end": (utcnow() + timedelta(hours=1)).isoformat()},
    {"period_start": (utcnow() - timedelta(days=8)).isoformat()},
    {"period_start": "2030-01-01T00:00:00", "period_end": "2030-01-01T01:00:00"},
    {"bytes": -1},
    {"report_id": "has spaces!"},
])
def test_invalid_reports_are_rejected(client, partner_key, user_id, override):
    payload = report(user_id, "v1", GB)
    payload.update(override)
    assert send(client, partner_key, payload).status_code == 422


def test_batch_size_limit(client, partner_key, user_id):
    batch = [report(user_id, f"x{i}", 1) for i in range(501)]
    assert send(client, partner_key, *batch).status_code == 422


# ---- ledger reads ------------------------------------------------------------------------
def test_ledger_lists_only_own_entries_with_paging(client, db_session, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    for i in range(3):
        send(client, partner_key, report(user_id, f"l{i}", GB))
    page = client.get("/earnings/ledger?limit=2", headers=auth_headers).json()
    assert len(page["entries"]) == 2 and page["next_before_id"] is not None
    rest = client.get(f"/earnings/ledger?limit=2&before_id={page['next_before_id']}", headers=auth_headers).json()
    assert len(rest["entries"]) == 1 and rest["next_before_id"] is None
    assert client.get("/earnings/ledger").status_code == 401


def test_ledger_balance_always_equals_sum_of_entries(client, db_session, auth_headers, partner_key, user_id):
    consent(client, auth_headers)
    send(client, partner_key, report(user_id, "s1", 3 * GB))
    total = db_session.scalar(select(func.sum(LedgerEntry.amount_micros)))
    assert total == summary(client, auth_headers)["balance_micros"] == 300_000


def test_ledger_rows_have_valid_signs():
    from app.models.ledger import LedgerEntry as Entry
    names = {c.name for c in Entry.__table__.constraints if c.name}
    assert "ck_ledger_kind_sign" in names and "uq_ledger_payout_kind" in names


# ---- sharing settings ----------------------------------------------------------------------
def test_sharing_defaults_and_validation(client, auth_headers):
    state = client.get("/sharing", headers=auth_headers).json()
    assert state == {"active": False, "daily_cap_gb": 10, "current_policy_version": "1.0", "consented_policy_version": None}
    assert client.post("/sharing/consent", headers=auth_headers, json={"policy_version": "0.1"}).status_code == 400
    assert client.put("/sharing/settings", headers=auth_headers, json={"daily_cap_gb": 0}).status_code == 422
    assert client.put("/sharing/settings", headers=auth_headers, json={"daily_cap_gb": 101}).status_code == 422
    assert client.put("/sharing/settings", headers=auth_headers, json={"daily_cap_gb": 50}).json()["daily_cap_gb"] == 50


def test_consent_history_is_kept(client, db_session, auth_headers):
    from app.models.ledger import ConsentRecord
    consent(client, auth_headers)
    client.post("/sharing/withdraw", headers=auth_headers)
    consent(client, auth_headers)
    assert [r.granted for r in db_session.scalars(select(ConsentRecord).order_by(ConsentRecord.id))] == [True, False, True]


# ---- partner CLI --------------------------------------------------------------------------
def test_cli_creates_partner_key_that_works_and_is_stored_hashed(client, db_session, auth_headers, user_id, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from app import cli
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=db_session.get_bind(), expire_on_commit=False))
    key = cli.create_partner("Acme")
    db_session.rollback()  # end this session's read snapshot so it can see the row the CLI just committed
    stored = db_session.scalar(select(Partner).where(Partner.name == "Acme"))
    assert stored.api_key_hash != key and key not in stored.api_key_hash
    consent(client, auth_headers)
    assert send(client, key, report(user_id, "cli1", GB)).status_code == 200
    with pytest.raises(SystemExit):
        cli.create_partner("Acme")
    cli.deactivate_partner("Acme")
    assert send(client, key, report(user_id, "cli2", GB)).status_code == 401
