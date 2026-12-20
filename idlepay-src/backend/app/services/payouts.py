"""Payout requests and review. A payout reserves its gross amount in the ledger the moment it is requested,
so the same earnings can never be withdrawn twice. The fee is computed here, never taken from the client."""
import hashlib
import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.clock import utcnow
from app.core.money import MICROS_PER_CENT, MIN_PAYOUT_CENTS, fee_cents, net_cents
from app.core.security import decrypt_payout_destination, encrypt_payout_destination
from app.models.ledger import LedgerEntry, Payout, PayoutEvent
from app.models.user import User
from app.services.audit import log_event
from app.services.ledger import balance_micros, lock_user
from app.services.payout_providers import PROVIDERS

CRYPTO_METHODS = frozenset({"USDC", "USDT_TRON", "USDT_BSC"})
METHODS = ("PayPal", "Bank transfer", "USDC", "USDT_TRON", "USDT_BSC")


class PayoutError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def valid_destination(method: str, destination: str) -> bool:
    if method == "PayPal":
        return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", destination) is not None
    if method == "Bank transfer":
        return len(destination) >= 8
    if method == "USDT_TRON":
        return re.fullmatch(r"T[1-9A-HJ-NP-Za-km-z]{33}", destination) is not None
    if method == "USDT_BSC":
        return re.fullmatch(r"0x[a-fA-F0-9]{40}", destination) is not None
    return len(destination) >= 26  # legacy provider-defined USDC address; network must be provider-verified


def mask_destination(method: str, destination: str) -> str:
    if method == "PayPal":
        local, _, domain = destination.partition("@")
        return f"{local[:1]}***@{domain}"
    return f"…{destination[-4:]}"


def _request_hash(method: str, destination: str, gross_cents: int) -> str:
    return hashlib.sha256(f"{method}\x00{destination}\x00{gross_cents}".encode()).hexdigest()


def _by_key(db: Session, user_id: uuid.UUID, key: str) -> Payout | None:
    return db.scalar(select(Payout).where(Payout.user_id == user_id, Payout.idempotency_key == key))


def _replay(existing: Payout, request_hash: str) -> tuple[Payout, bool]:
    if existing.request_hash != request_hash:
        raise PayoutError(409, "This Idempotency-Key was already used with different payout details")
    return existing, False


def _transition(db: Session, payout: Payout, to_status: str, actor: User | None, note: str | None = None) -> None:
    db.add(PayoutEvent(payout_id=payout.id, from_status=payout.status, to_status=to_status,
                       actor_user_id=actor.id if actor else None, note=note))
    payout.status = to_status
    payout.updated_at = utcnow()


def create_payout(db: Session, user: User, key: str, method: str, destination: str, gross_cents: int) -> tuple[Payout, bool]:
    """Returns (payout, created). A repeat of the same key and details returns the original with created=False."""
    destination = destination.strip()
    request_hash = _request_hash(method, destination, gross_cents)
    existing = _by_key(db, user.id, key)
    if existing is not None:
        return _replay(existing, request_hash)
    if method not in METHODS:
        raise PayoutError(422, "Unsupported payout method")
    if method in CRYPTO_METHODS and method not in settings.crypto_allowed_payout_assets:
        raise PayoutError(422, "This crypto asset/network is not enabled for this provider")
    if gross_cents < MIN_PAYOUT_CENTS:
        raise PayoutError(400, "Minimum payout is $5.00")
    if not valid_destination(method, destination):
        raise PayoutError(400, "Check your payout account details")

    lock_user(db, user.id)  # serialize this user's balance changes
    existing = _by_key(db, user.id, key)
    if existing is not None:
        db.rollback()
        return _replay(existing, request_hash)
    if gross_cents * MICROS_PER_CENT > balance_micros(db, user.id):
        db.rollback()
        raise PayoutError(400, "Amount is more than your available balance")

    prior = db.scalar(select(func.count()).select_from(Payout).where(Payout.user_id == user.id, Payout.status != "rejected"))
    reasons = (["first_payout"] if not prior else []) + (["large_amount"] if gross_cents >= settings.LARGE_PAYOUT_CENTS else [])
    fee = fee_cents(gross_cents)
    payout = Payout(user_id=user.id, idempotency_key=key, request_hash=request_hash, method=method,
                    destination_ciphertext=encrypt_payout_destination(destination),
                    destination_hint=mask_destination(method, destination), gross_cents=gross_cents, fee_cents=fee,
                    net_cents=net_cents(gross_cents), status="pending_review", review_reasons=",".join(reasons))
    try:
        db.add(payout)
        db.flush()
        db.add(LedgerEntry(user_id=user.id, kind="payout_reserve", amount_micros=-gross_cents * MICROS_PER_CENT, payout_id=payout.id))
        db.add(PayoutEvent(payout_id=payout.id, from_status=None, to_status="pending_review", actor_user_id=None))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _by_key(db, user.id, key)
        if existing is None:
            raise
        return _replay(existing, request_hash)
    log_event("payout_request", user_id=user.id, ref=str(payout.id))
    return payout, True


def _locked_payout(db: Session, payout_id: uuid.UUID) -> Payout:
    payout = db.scalar(select(Payout).where(Payout.id == payout_id).with_for_update())
    if payout is None:
        raise PayoutError(404, "Payout not found")
    return payout


def approve(db: Session, payout_id: uuid.UUID, admin: User) -> Payout:
    payout = _locked_payout(db, payout_id)
    if payout.user_id == admin.id:
        db.rollback()
        raise PayoutError(403, "Administrators cannot review their own payouts")
    if payout.status != "pending_review":
        db.rollback()
        raise PayoutError(409, f"Payout is {payout.status}, not pending review")
    _transition(db, payout, "approved", admin)
    db.commit()
    log_event("payout_approve", user_id=admin.id, ref=str(payout.id))
    return payout


def reject(db: Session, payout_id: uuid.UUID, admin: User, reason: str) -> Payout:
    payout = _locked_payout(db, payout_id)
    if payout.user_id == admin.id:
        db.rollback()
        raise PayoutError(403, "Administrators cannot review their own payouts")
    if payout.status not in ("pending_review", "approved"):
        db.rollback()
        raise PayoutError(409, f"Payout is {payout.status} and cannot be rejected")
    # Return the reserved amount to the user's balance with one reversal row (unique per payout).
    db.add(LedgerEntry(user_id=payout.user_id, kind="payout_reversal", amount_micros=payout.gross_cents * MICROS_PER_CENT,
                       payout_id=payout.id))
    _transition(db, payout, "rejected", admin, reason[:200])
    db.commit()
    log_event("payout_reject", user_id=admin.id, ref=str(payout.id))
    return payout


def send(db: Session, payout_id: uuid.UUID, admin: User) -> Payout:
    if not settings.PAYOUTS_ENABLED:
        raise PayoutError(409, "Payouts are disabled")
    factory = PROVIDERS.get(settings.PAYOUT_PROVIDER)
    if factory is None:
        raise PayoutError(409, "No payout provider is configured")
    payout = _locked_payout(db, payout_id)
    if payout.method in CRYPTO_METHODS and not settings.CRYPTO_PAYOUTS_ENABLED:
        db.rollback()
        raise PayoutError(409, "Crypto payouts are disabled pending provider, compliance and security approval")
    if payout.status != "approved":
        db.rollback()
        raise PayoutError(409, f"Payout is {payout.status}, not approved")
    try:
        external_id = factory().send(payout_id=str(payout.id), method=payout.method,
                                     destination=decrypt_payout_destination(payout.destination_ciphertext),
                                     amount_cents=payout.net_cents)
    except Exception:
        db.rollback()
        log_event("payout_send", "failure", user_id=admin.id, ref=str(payout.id), reason="provider_error")
        raise PayoutError(502, "Provider error. The payout stays approved and can be retried.")
    payout.external_id = str(external_id)[:100]
    _transition(db, payout, "sent", admin)
    db.commit()
    log_event("payout_send", user_id=admin.id, ref=str(payout.id))
    return payout
