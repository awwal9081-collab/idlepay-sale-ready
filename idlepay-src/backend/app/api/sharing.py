from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.core.clock import utcnow
from app.core.money import DEFAULT_USER_CAP_GB
from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.ledger import ConsentRecord, SharingSettings
from app.models.user import User
from app.schemas.auth import MessageOut
from app.schemas.ledger import ConsentIn, SharingOut, SharingSettingsIn
from app.services.audit import log_event
from app.services.ledger import CONSENT_KIND, current_consent, daily_cap_gb, lock_user

router = APIRouter(prefix="/sharing", tags=["sharing"])


def _state(db: Session, user: User) -> SharingOut:
    record = current_consent(db, user.id)
    active = bool(record and record.granted)
    return SharingOut(active=active, daily_cap_gb=daily_cap_gb(db, user.id), current_policy_version=settings.SHARING_POLICY_VERSION,
                      consented_policy_version=record.policy_version if active else None)


def _set_cap(db: Session, user_id, cap: int) -> None:
    row = db.get(SharingSettings, user_id)
    if row is None:
        db.add(SharingSettings(user_id=user_id, daily_cap_gb=cap, updated_at=utcnow()))
    else:
        row.daily_cap_gb = cap
        row.updated_at = utcnow()


@router.get("", response_model=SharingOut)
def get_sharing(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _state(db, user)


@router.post("/consent", response_model=SharingOut)
def grant_consent(body: ConsentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.policy_version != settings.SHARING_POLICY_VERSION:
        raise HTTPException(status_code=400, detail="Please review the current sharing policy before consenting")
    lock_user(db, user.id)
    db.add(ConsentRecord(user_id=user.id, kind=CONSENT_KIND, policy_version=body.policy_version, granted=True))
    _set_cap(db, user.id, body.daily_cap_gb or daily_cap_gb(db, user.id) or DEFAULT_USER_CAP_GB)
    db.commit()
    log_event("sharing_consent", user_id=user.id, reason="granted")
    return _state(db, user)


@router.post("/withdraw", response_model=MessageOut)
def withdraw_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Takes effect immediately: later partner reports for this user are rejected as no_consent."""
    lock_user(db, user.id)
    record = current_consent(db, user.id)
    if record is not None and record.granted:
        db.add(ConsentRecord(user_id=user.id, kind=CONSENT_KIND, policy_version=record.policy_version, granted=False))
        db.commit()
    else:
        db.rollback()
    log_event("sharing_consent", user_id=user.id, reason="withdrawn")
    return MessageOut(message="Sharing consent withdrawn")


@router.put("/settings", response_model=SharingOut)
def update_settings(body: SharingSettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set_cap(db, user.id, body.daily_cap_gb)
    db.commit()
    return _state(db, user)
