"""Usage crediting and balance logic. All money is integer micro-dollars.

Rules enforced here, on the server only:
- earnings come from authenticated partner reports, never from a user's own request;
- sharing consent must be active, or the report is rejected and nothing is credited;
- a user earns at most min(their own daily cap, 100 GB = $10) per UTC day;
- ledger rows are only ever inserted; a balance is the sum of a user's rows;
- each (partner_id, report_id) is processed once.
Concurrent work for one user is serialized by locking that user's row (SELECT ... FOR UPDATE on PostgreSQL).
"""
import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import utcnow
from app.core.money import DAILY_CAP_BYTES, DAILY_CAP_MICROS, DEFAULT_USER_CAP_GB, GB, earning_micros
from app.models.ledger import ConsentRecord, LedgerEntry, SharingSettings, UsageReport
from app.models.user import User

CONSENT_KIND = "bandwidth_sharing"


def lock_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.scalar(select(User).where(User.id == user_id).with_for_update())


def balance_micros(db: Session, user_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(LedgerEntry.amount_micros), 0)).where(LedgerEntry.user_id == user_id)))


def credited_today(db: Session, user_id: uuid.UUID, day: date) -> tuple[int, int]:
    row = db.execute(
        select(func.coalesce(func.sum(LedgerEntry.bytes_credited), 0), func.coalesce(func.sum(LedgerEntry.amount_micros), 0))
        .where(LedgerEntry.user_id == user_id, LedgerEntry.kind == "earning", LedgerEntry.day == day)).one()
    return int(row[0]), int(row[1])


def current_consent(db: Session, user_id: uuid.UUID) -> ConsentRecord | None:
    return db.scalar(select(ConsentRecord).where(ConsentRecord.user_id == user_id, ConsentRecord.kind == CONSENT_KIND)
                     .order_by(ConsentRecord.id.desc()).limit(1))


def has_active_consent(db: Session, user_id: uuid.UUID) -> bool:
    record = current_consent(db, user_id)
    return bool(record and record.granted)


def daily_cap_gb(db: Session, user_id: uuid.UUID) -> int:
    settings_row = db.get(SharingSettings, user_id)
    return settings_row.daily_cap_gb if settings_row else DEFAULT_USER_CAP_GB


def effective_cap_bytes(db: Session, user_id: uuid.UUID) -> int:
    return min(daily_cap_gb(db, user_id) * GB, DAILY_CAP_BYTES)


def snapshot(db: Session, user_id: uuid.UUID) -> dict:
    today_bytes, today_micros = credited_today(db, user_id, utcnow().date())
    total_bytes = int(db.scalar(select(func.coalesce(func.sum(LedgerEntry.bytes_credited), 0))
                                .where(LedgerEntry.user_id == user_id, LedgerEntry.kind == "earning")))
    cap_bytes = effective_cap_bytes(db, user_id)
    return {"balance_micros": balance_micros(db, user_id), "today_micros": today_micros,
            "daily_cap_micros": DAILY_CAP_MICROS, "shared_gb": total_bytes / GB,
            "used_today_gb": today_bytes / GB, "cap_gb": cap_bytes / GB}


def _result(report_id: str, status: str, micros: int = 0, reason: str | None = None, original: str | None = None) -> dict:
    return {"report_id": report_id, "status": status, "credited_micros": micros, "reason": reason, "original_status": original}


def _existing(db: Session, partner_id: uuid.UUID, report_id: str) -> UsageReport | None:
    return db.scalar(select(UsageReport).where(UsageReport.partner_id == partner_id, UsageReport.report_id == report_id))


def _duplicate(row: UsageReport) -> dict:
    return _result(row.report_id, "duplicate", 0, None, row.status)


def process_report(db: Session, partner_id: uuid.UUID, report) -> dict:
    """Process one partner report in its own transaction and return a per-report result."""
    row = _existing(db, partner_id, report.report_id)
    if row is not None:
        return _duplicate(row)
    user = lock_user(db, report.user_ref)
    if user is None or not user.is_active:
        db.rollback()
        return _result(report.report_id, "rejected", 0, "unknown_user")
    row = _existing(db, partner_id, report.report_id)  # re-check now that the user is locked
    if row is not None:
        db.rollback()
        return _duplicate(row)

    now = utcnow()
    credit_bytes, status, reason = 0, "rejected", "no_consent"
    if has_active_consent(db, user.id):
        used_bytes, _ = credited_today(db, user.id, now.date())
        allowed = max(0, effective_cap_bytes(db, user.id) - used_bytes)
        credit_bytes = min(report.bytes, allowed)
        status, reason = ("credited", None) if credit_bytes == report.bytes else ("capped", "daily_cap")
    micros = earning_micros(credit_bytes)

    usage = UsageReport(partner_id=partner_id, report_id=report.report_id, user_id=user.id, bytes_reported=report.bytes,
                        bytes_credited=credit_bytes, micros_credited=micros, status=status, reason=reason,
                        period_start=report.period_start, period_end=report.period_end, received_at=now)
    db.add(usage)
    try:
        db.flush()
        if micros > 0 or credit_bytes > 0:
            db.add(LedgerEntry(user_id=user.id, kind="earning", amount_micros=micros, bytes_credited=credit_bytes,
                               day=now.date(), usage_report_id=usage.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        row = _existing(db, partner_id, report.report_id)
        if row is None:
            raise
        return _duplicate(row)
    return _result(report.report_id, status, micros, reason)
