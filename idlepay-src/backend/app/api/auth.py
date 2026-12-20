import ipaddress
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.models.auth_token import EmailVerificationToken, RefreshToken
from app.schemas.auth import (RegisterIn, LoginIn, RefreshIn, VerifyIn, ResendIn, MessageOut,
                              TokenOut, LoginOut, TwoFactorVerifyIn)
from app.core.security import (DUMMY_PASSWORD_HASH, create_access_token, create_admin_setup_token,
    decrypt_refresh_token, encrypt_refresh_token, generate_random_token, hash_password,
    hash_token, utcnow, verify_password)
from app.core.dependencies import get_current_user, require_admin, require_admin_setup
from app.services.audit import log_event
from app.services.rate_limit import enforce_rate_limit
from app.services.email import build_email_sender
from app.services.two_factor import consume_totp, new_totp_secret
from app.services.verification import create_verification_token, verification_url

router = APIRouter(prefix="/auth", tags=["authentication"])
# Raises at startup outside development unless a reviewed provider is configured.
email_sender = build_email_sender(settings.ENVIRONMENT, settings.EMAIL_PROVIDER)
GENERIC_LOGIN_ERROR = "Invalid email or password"
REGISTRATION_RESPONSE = MessageOut(message="If registration is possible, verification instructions will be sent.")
RESEND_RESPONSE = MessageOut(message="If the account is awaiting verification, new instructions will be sent.")
INVALID_REFRESH = "Invalid or expired refresh token"


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    trusted = []
    for entry in settings.trusted_proxy_entries:
        try:
            trusted.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue
    if not any(peer_ip in network for network in trusted):
        return peer
    chain = []
    for item in request.headers.get("x-forwarded-for", "").split(","):
        try:
            chain.append(ipaddress.ip_address(item.strip()))
        except ValueError:
            return peer
    if not chain:
        return peer
    # Walk from the nearest hop towards the client, skipping trusted proxies.
    candidate = chain[-1]
    for address in reversed(chain):
        candidate = address
        if not any(address in network for network in trusted):
            break
    return str(candidate)


def _issue_refresh(db: Session, user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> str:
    raw = generate_random_token()
    db.add(RefreshToken(user_id=user_id, family_id=family_id or uuid.uuid4(), token_hash=hash_token(raw),
                        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_DAYS)))
    return raw


def _clear_grace(db: Session, now: datetime, family_id: uuid.UUID | None = None) -> None:
    """Drop stored replacement-token ciphertext once its grace window has passed.

    There are no background jobs, so this runs opportunistically: the caller's
    family is always cleaned, plus a bounded batch of other expired rows. The
    caller commits.
    """
    cleared = {"replacement_token_ciphertext": None, "grace_until": None}
    options = {"synchronize_session": False}
    expired = RefreshToken.grace_until.is_not(None) & (RefreshToken.grace_until < now)
    if family_id is not None:
        db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id, expired)
                   .values(**cleared), execution_options=options)
    batch = select(RefreshToken.id).where(expired).limit(100)
    db.execute(update(RefreshToken).where(RefreshToken.id.in_(batch)).values(**cleared),
               execution_options=options)


def _revoke_family(db: Session, family_id: uuid.UUID, now: datetime) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id)
               .values(revoked_at=now, replacement_token_ciphertext=None, grace_until=None))


@router.post("/register", response_model=MessageOut, status_code=202)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    email = body.email.lower()
    enforce_rate_limit("register-ip", ip, settings.REGISTER_LIMIT * 4, settings.RATE_WINDOW_SECONDS)
    enforce_rate_limit("register-email-ip", f"{email}:{ip}", settings.REGISTER_LIMIT, settings.RATE_WINDOW_SECONDS)
    if not body.age_confirmed:
        raise HTTPException(status_code=400, detail="Age confirmation is required")
    if body.terms_version != settings.TERMS_VERSION:
        raise HTTPException(status_code=400, detail="Current terms acceptance is required")
    # Hash before the existence check so every branch does the same password work.
    encoded = hash_password(body.password)
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        if existing.email_verified or not existing.is_active or existing.role != "user":
            log_event("register", "ignored", ip=ip, email=email, reason="existing_account")
            return REGISTRATION_RESPONSE
        # Unverified account: the latest registration wins, so a pre-registration
        # by someone else cannot hold the address. The old token is replaced, and
        # /auth/verify also requires the password, so the person who verifies is
        # the person who knows the stored password.
        existing.password_hash = encoded
        existing.age_confirmed = True
        existing.terms_version = body.terms_version
        existing.consented_at = utcnow()
        raw_token = create_verification_token(db, existing.id)
        db.commit()
        log_event("register", ip=ip, user_id=existing.id, email=email, reason="unverified_replaced")
        email_sender.send_verification(email, verification_url(raw_token))
        return REGISTRATION_RESPONSE
    user = User(email=email, password_hash=encoded, age_confirmed=True,
                terms_version=body.terms_version, consented_at=utcnow())
    try:
        db.add(user)
        db.flush()
        raw_token = create_verification_token(db, user.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        # A competing registration inserted the same email first. Only that case
        # gets the generic response; unrelated integrity failures propagate.
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            return REGISTRATION_RESPONSE
        raise
    log_event("register", ip=ip, user_id=user.id, email=email, reason="created")
    email_sender.send_verification(email, verification_url(raw_token))
    return REGISTRATION_RESPONSE


@router.post("/resend-verification", response_model=MessageOut, status_code=202)
def resend_verification(body: ResendIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    email = body.email.lower()
    enforce_rate_limit("resend-ip", ip, settings.RESEND_LIMIT * 4, settings.RATE_WINDOW_SECONDS)
    enforce_rate_limit("resend-email", email, settings.RESEND_LIMIT * 2, settings.RATE_WINDOW_SECONDS)
    enforce_rate_limit("resend-email-ip", f"{email}:{ip}", settings.RESEND_LIMIT, settings.RATE_WINDOW_SECONDS)
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and not user.email_verified and user.is_active and user.role == "user":
        raw_token = create_verification_token(db, user.id)
        db.commit()
        log_event("resend_verification", ip=ip, user_id=user.id, email=email)
        email_sender.send_verification(email, verification_url(raw_token))
    return RESEND_RESPONSE


@router.post("/verify", response_model=MessageOut)
def verify_email(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    digest = hash_token(body.token)
    record = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == digest))
    verification_user = db.get(User, record.user_id) if record is not None else None
    email_identity = verification_user.email if verification_user is not None else digest
    ip = _client_ip(request)
    enforce_rate_limit("verify-ip", ip, settings.VERIFY_LIMIT * 4, settings.RATE_WINDOW_SECONDS)
    enforce_rate_limit("verify-email-ip", f"{email_identity}:{ip}", settings.VERIFY_LIMIT, settings.RATE_WINDOW_SECONDS)
    # Always run one Argon2 check so the response time does not reveal whether the token exists.
    password_ok = verify_password(body.password, verification_user.password_hash if verification_user else DUMMY_PASSWORD_HASH)
    if (record is None or record.used_at is not None or _aware(record.expires_at) <= utcnow()
            or verification_user is None or not password_ok):
        log_event("verify", "failure", ip=ip, reason="invalid")
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    record.used_at = utcnow()
    verification_user.email_verified = True
    db.commit()
    log_event("verify", ip=ip, user_id=verification_user.id)
    return MessageOut(message="Email verified successfully")


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    ip = _client_ip(request)
    enforce_rate_limit("login-ip", ip, settings.LOGIN_LIMIT * 6, settings.RATE_WINDOW_SECONDS)
    enforce_rate_limit("login-email-ip", f"{email}:{ip}", settings.LOGIN_LIMIT, settings.RATE_WINDOW_SECONDS)
    user = db.scalar(select(User).where(User.email == email))
    # Always perform one Argon2 verification, including for unknown users.
    password_ok = verify_password(body.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if user is None or not password_ok or not user.email_verified or not user.is_active:
        reason = ("unknown_user" if user is None else "bad_password" if not password_ok
                  else "unverified" if not user.email_verified else "inactive")
        log_event("login", "failure", ip=ip, email=email, user_id=user.id if user else None, reason=reason)
        raise HTTPException(status_code=401, detail=GENERIC_LOGIN_ERROR)
    if user.role == "admin" and not user.totp_enabled and settings.ADMIN_2FA_REQUIRED:
        log_event("login", ip=ip, user_id=user.id, email=email, reason="admin_setup_session")
        return LoginOut(setup_token=create_admin_setup_token(user.id), requires_2fa_setup=True)
    setup_token = None
    if user.role == "admin" and not user.totp_enabled:
        # Development only: 2FA is optional, but enrollment is still offered.
        setup_token = create_admin_setup_token(user.id)
    if user.role == "admin" and user.totp_enabled:
        enforce_rate_limit("totp-user", str(user.id), settings.TOTP_LIMIT, settings.RATE_WINDOW_SECONDS)
        status = consume_totp(db, user, body.totp_code) if body.totp_code else "missing"
        if status != "ok":
            log_event("login", "failure", ip=ip, email=email, user_id=user.id, reason=f"totp_{status}")
            raise HTTPException(status_code=401, detail=GENERIC_LOGIN_ERROR)
    _clear_grace(db, utcnow())
    raw_refresh = _issue_refresh(db, user.id)
    db.commit()
    log_event("login", ip=ip, user_id=user.id, email=email)
    return LoginOut(access_token=create_access_token(user.id), refresh_token=raw_refresh, setup_token=setup_token)


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    digest = hash_token(body.refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest).with_for_update())
    now = utcnow()
    if record is None:
        log_event("refresh", "failure", ip=ip, reason="unknown_token")
        raise HTTPException(status_code=401, detail=INVALID_REFRESH)
    if record.revoked_at is not None:
        log_event("refresh", "failure", ip=ip, user_id=record.user_id, reason="revoked")
        raise HTTPException(status_code=401, detail=INVALID_REFRESH)
    if record.used_at is not None:
        grace_until = _aware(record.grace_until) if record.grace_until else None
        if grace_until is not None and now <= grace_until and record.replacement_token_ciphertext:
            try:
                replacement = decrypt_refresh_token(record.replacement_token_ciphertext)
            except Exception:
                raise HTTPException(status_code=401, detail=INVALID_REFRESH)
            user = db.get(User, record.user_id)
            if user is None or not user.is_active:
                raise HTTPException(status_code=401, detail=INVALID_REFRESH)
            log_event("refresh", ip=ip, user_id=user.id, reason="grace_duplicate")
            return TokenOut(access_token=create_access_token(user.id), refresh_token=replacement)
        # A used token outside the grace window is a replay: revoke the whole
        # family, wipe stored grace data, and commit before returning 401.
        _revoke_family(db, record.family_id, now)
        db.commit()
        log_event("refresh_replay", "failure", ip=ip, user_id=record.user_id, reason="used_token_reused")
        raise HTTPException(status_code=401, detail=INVALID_REFRESH)
    if _aware(record.expires_at) <= now:
        log_event("refresh", "failure", ip=ip, user_id=record.user_id, reason="expired")
        raise HTTPException(status_code=401, detail=INVALID_REFRESH)
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        log_event("refresh", "failure", ip=ip, user_id=record.user_id, reason="inactive")
        raise HTTPException(status_code=401, detail=INVALID_REFRESH)
    _clear_grace(db, now, record.family_id)  # before this token's own grace data is set
    replacement = _issue_refresh(db, user.id, record.family_id)
    record.used_at = now
    record.grace_until = now + timedelta(seconds=settings.REFRESH_GRACE_SECONDS)
    record.replacement_token_ciphertext = encrypt_refresh_token(replacement)
    db.commit()
    log_event("refresh", ip=ip, user_id=user.id)
    return TokenOut(access_token=create_access_token(user.id), refresh_token=replacement)


@router.post("/logout", response_model=MessageOut)
def logout(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if record is not None:
        _revoke_family(db, record.family_id, utcnow())
        db.commit()
        log_event("logout", ip=_client_ip(request), user_id=record.user_id)
    return MessageOut(message="Logged out")


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email, "role": user.role, "email_verified": user.email_verified}


@router.post("/admin/2fa/setup")
def setup_admin_2fa(request: Request, user: User = Depends(require_admin_setup), db: Session = Depends(get_db)):
    import pyotp
    secret = new_totp_secret()
    user.totp_secret = secret
    user.totp_enabled = False
    user.totp_last_used_step = None
    db.commit()
    log_event("admin_2fa_setup", ip=_client_ip(request), user_id=user.id)
    return {"secret": secret, "provisioning_uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="Idlepay")}


@router.post("/admin/2fa/enable", response_model=MessageOut)
def enable_admin_2fa(body: TwoFactorVerifyIn, request: Request, user: User = Depends(require_admin_setup),
                     db: Session = Depends(get_db)):
    ip = _client_ip(request)
    enforce_rate_limit("totp-user", str(user.id), settings.TOTP_LIMIT, settings.RATE_WINDOW_SECONDS)
    status = consume_totp(db, user, body.code) if user.totp_secret else "invalid"
    if status != "ok":
        log_event("admin_2fa_enable", "failure", ip=ip, user_id=user.id, reason=status)
        raise HTTPException(status_code=400, detail="Invalid code")
    user.totp_enabled = True
    db.commit()
    log_event("admin_2fa_enable", ip=ip, user_id=user.id)
    return MessageOut(message="Two-factor authentication enabled")


@router.get("/admin/check")
def admin_check(user: User = Depends(require_admin)):
    return {"admin": True}
