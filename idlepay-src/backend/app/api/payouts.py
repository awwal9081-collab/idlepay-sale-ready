import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.dependencies import get_current_user, require_admin
from app.database import get_db
from app.models.ledger import Payout
from app.models.user import User
from app.schemas.ledger import PayoutIn, PayoutOut, RejectIn
from app.services import payouts as service
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/payouts", tags=["payouts"])
admin_router = APIRouter(prefix="/admin/payouts", tags=["admin"])


def _out(p: Payout, admin: bool = False) -> PayoutOut:
    return PayoutOut(id=p.id, method=p.method, destination_hint=p.destination_hint, gross_cents=p.gross_cents,
                     fee_cents=p.fee_cents, net_cents=p.net_cents, status=p.status,
                     review_reasons=[r for r in p.review_reasons.split(",") if r], created_at=p.created_at,
                     updated_at=p.updated_at, user_id=p.user_id if admin else None)


def _run(call):
    try:
        return call()
    except service.PayoutError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)


@router.post("", response_model=PayoutOut, status_code=201)
def request_payout(body: PayoutIn, response: Response,
                   idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$"),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit("payout-user", str(user.id), settings.PAYOUT_REQUEST_LIMIT, settings.RATE_WINDOW_SECONDS)
    payout, created = _run(lambda: service.create_payout(db, user, idempotency_key, body.method, body.destination, body.gross_cents))
    if not created:
        response.status_code = 200  # same key and details: return the original payout
    return _out(payout)


@router.get("", response_model=list[PayoutOut])
def list_payouts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payout).where(Payout.user_id == user.id).order_by(Payout.created_at.desc()).limit(100))
    return [_out(p) for p in rows]


@router.get("/{payout_id}", response_model=PayoutOut)
def get_payout(payout_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payout = db.get(Payout, payout_id)
    if payout is None or payout.user_id != user.id:
        raise HTTPException(status_code=404, detail="Payout not found")
    return _out(payout)


@admin_router.get("", response_model=list[PayoutOut])
def admin_list(status: str | None = Query(None, pattern="^(pending_review|approved|sent|rejected)$"),
               limit: int = Query(50, ge=1, le=200), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(Payout).order_by(Payout.created_at.desc()).limit(limit)
    if status:
        query = query.where(Payout.status == status)
    return [_out(p, admin=True) for p in db.scalars(query)]


@admin_router.post("/{payout_id}/approve", response_model=PayoutOut)
def admin_approve(payout_id: uuid.UUID, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _out(_run(lambda: service.approve(db, payout_id, admin)), admin=True)


@admin_router.post("/{payout_id}/reject", response_model=PayoutOut)
def admin_reject(payout_id: uuid.UUID, body: RejectIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _out(_run(lambda: service.reject(db, payout_id, admin, body.reason)), admin=True)


@admin_router.post("/{payout_id}/send", response_model=PayoutOut)
def admin_send(payout_id: uuid.UUID, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _out(_run(lambda: service.send(db, payout_id, admin)), admin=True)
