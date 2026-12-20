import uuid
from datetime import date, datetime

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
                        LargeBinary, String, UniqueConstraint, Uuid)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utcnow
from app.database import Base

# BIGSERIAL on PostgreSQL, plain autoincrementing INTEGER on SQLite (tests).
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class Partner(Base):
    __tablename__ = "partners"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SharingSettings(Base):
    __tablename__ = "sharing_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    daily_cap_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (CheckConstraint("daily_cap_gb >= 1 AND daily_cap_gb <= 100", name="ck_sharing_cap_range"),)


class ConsentRecord(Base):
    """Append-only consent history. The latest row per user and kind is the current state."""
    __tablename__ = "consent_records"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(50), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_consent_user_kind", "user_id", "kind", "id"),)


class UsageReport(Base):
    """One partner-reported usage record. Immutable audit trail; (partner_id, report_id) is idempotent."""
    __tablename__ = "usage_reports"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    partner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("partners.id"), nullable=False)
    report_id: Mapped[str] = mapped_column(String(100), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    bytes_reported: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bytes_credited: Mapped[int] = mapped_column(BigInteger, nullable=False)
    micros_credited: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # credited | capped | rejected
    reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("partner_id", "report_id", name="uq_usage_partner_report"),)


class LedgerEntry(Base):
    """Append-only. Never updated or deleted (a PostgreSQL trigger enforces this). Balance = SUM(amount_micros)."""
    __tablename__ = "ledger_entries"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # earning | payout_reserve | payout_reversal
    amount_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bytes_credited: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    day: Mapped[date | None] = mapped_column(Date, nullable=True)
    usage_report_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usage_reports.id"), nullable=True, unique=True)
    payout_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("payouts.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (
        UniqueConstraint("payout_id", "kind", name="uq_ledger_payout_kind"),
        CheckConstraint("(kind = 'earning' AND amount_micros >= 0) OR (kind = 'payout_reserve' AND amount_micros < 0) "
                        "OR (kind = 'payout_reversal' AND amount_micros > 0)", name="ck_ledger_kind_sign"),
        Index("ix_ledger_user_id_id", "user_id", "id"),
        Index("ix_ledger_user_day", "user_id", "day"),
    )


class Payout(Base):
    __tablename__ = "payouts"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    destination_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    destination_hint: Mapped[str] = mapped_column(String(40), nullable=False)
    gross_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    fee_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    net_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # pending_review | approved | sent | rejected
    review_reasons: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_payout_user_key"),
        CheckConstraint("gross_cents > 0 AND net_cents = gross_cents - fee_cents AND fee_cents >= 0", name="ck_payout_amounts"),
    )


class PayoutEvent(Base):
    """Status history for each payout."""
    __tablename__ = "payout_events"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    payout_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("payouts.id"), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
