import uuid
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.clock import utcnow


class UsageReportIn(BaseModel):
    report_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    user_ref: uuid.UUID
    bytes: int = Field(ge=0, le=10**12)
    period_start: datetime
    period_end: datetime

    @model_validator(mode="after")
    def check_period(self):
        if self.period_start.tzinfo is None or self.period_end.tzinfo is None:
            raise ValueError("Periods must include a timezone")
        now = utcnow()
        if self.period_end < self.period_start:
            raise ValueError("period_end is before period_start")
        if self.period_end > now + timedelta(minutes=5):
            raise ValueError("period_end is in the future")
        if self.period_start < now - timedelta(days=7):
            raise ValueError("period_start is more than 7 days old")
        return self


class UsageBatchIn(BaseModel):
    reports: list[UsageReportIn] = Field(min_length=1, max_length=500)


class UsageResultOut(BaseModel):
    report_id: str
    status: Literal["credited", "capped", "rejected", "duplicate"]
    credited_micros: int
    reason: str | None = None
    original_status: str | None = None


class UsageBatchOut(BaseModel):
    results: list[UsageResultOut]


class SharingOut(BaseModel):
    active: bool
    daily_cap_gb: int
    current_policy_version: str
    consented_policy_version: str | None = None


class ConsentIn(BaseModel):
    policy_version: str = Field(min_length=1, max_length=50)
    daily_cap_gb: int | None = Field(default=None, ge=1, le=100)


class SharingSettingsIn(BaseModel):
    daily_cap_gb: int = Field(ge=1, le=100)


class SummaryOut(BaseModel):
    balance_micros: int
    today_micros: int
    daily_cap_micros: int
    shared_gb: float
    used_today_gb: float
    cap_gb: float


class LedgerEntryOut(BaseModel):
    id: int
    kind: str
    amount_micros: int
    bytes_credited: int
    created_at: datetime


class LedgerPageOut(BaseModel):
    entries: list[LedgerEntryOut]
    next_before_id: int | None = None


class PayoutIn(BaseModel):
    method: Literal["PayPal", "Bank transfer", "USDC", "USDT_TRON", "USDT_BSC"]
    destination: str = Field(min_length=3, max_length=200)
    gross_cents: int = Field(ge=1, le=100_000_000)


class PayoutOut(BaseModel):
    id: uuid.UUID
    method: str
    destination_hint: str
    gross_cents: int
    fee_cents: int
    net_cents: int
    status: str
    review_reasons: list[str]
    created_at: datetime
    updated_at: datetime
    user_id: uuid.UUID | None = None  # shown to administrators only


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)
