from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import _client_ip
from app.config import settings
from app.core.security import hash_token
from app.database import get_db
from app.models.ledger import Partner
from app.schemas.ledger import UsageBatchIn, UsageBatchOut
from app.services.audit import log_event
from app.services.hub import hub
from app.services.ledger import process_report
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/partner", tags=["partner"])


def get_partner(request: Request, x_partner_key: str | None = Header(default=None), db: Session = Depends(get_db)) -> Partner:
    enforce_rate_limit("partner-ip", _client_ip(request), settings.PARTNER_REQUEST_LIMIT, settings.RATE_WINDOW_SECONDS)
    partner = None
    if x_partner_key:
        partner = db.scalar(select(Partner).where(Partner.api_key_hash == hash_token(x_partner_key), Partner.is_active.is_(True)))
    if partner is None:
        log_event("partner_auth", "failure", ip=_client_ip(request), reason="bad_key")
        raise HTTPException(status_code=401, detail="Invalid partner credentials")
    return partner


@router.post("/usage", response_model=UsageBatchOut)
def ingest_usage(body: UsageBatchIn, partner: Partner = Depends(get_partner), db: Session = Depends(get_db)):
    """The only way earnings are created. Users cannot report their own traffic."""
    enforce_rate_limit("partner", str(partner.id), settings.PARTNER_REQUEST_LIMIT, settings.RATE_WINDOW_SECONDS)
    results, touched = [], set()
    for report in body.reports:
        result = process_report(db, partner.id, report)
        results.append(result)
        if result["credited_micros"] > 0:
            touched.add(report.user_ref)
    for user_id in touched:
        hub.notify(user_id)
    log_event("partner_usage", ref=str(partner.id), scope="batch")
    return {"results": results}
