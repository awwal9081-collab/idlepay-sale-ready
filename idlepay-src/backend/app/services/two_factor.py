import hmac

import pyotp
from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.core.clock import timestamp
from app.models.user import User


def new_totp_secret() -> str:
    return pyotp.random_base32()


def find_matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    """Return the 30-second step that `code` matches (current step +/- 1), or None."""
    code = (code or "").strip()
    if not secret or not (code.isascii() and code.isdigit()):
        return None
    totp = pyotp.TOTP(secret)
    current = int((timestamp() if now is None else now) // totp.interval)
    matched = None
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp.generate_otp(step), code):
            matched = step
    return matched


def consume_totp(db: Session, user: User, code: str) -> str:
    """Check a TOTP code and mark its time step as used. Returns "ok", "invalid" or "reused".

    The step is recorded with an atomic conditional UPDATE so two concurrent
    requests cannot both succeed with the same code. The caller commits.
    """
    step = find_matching_step(user.totp_secret or "", code)
    if step is None:
        return "invalid"
    result = db.execute(
        update(User)
        .where(User.id == user.id)
        .where(or_(User.totp_last_used_step.is_(None), User.totp_last_used_step < step))
        .values(totp_last_used_step=step),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        return "reused"
    user.totp_last_used_step = step
    return "ok"
