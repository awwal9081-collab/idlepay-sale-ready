from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import settings
from app.core.clock import utcnow
from app.core.security import generate_random_token, hash_token
from app.models.auth_token import EmailVerificationToken


def verification_url(token: str) -> str:
    # The token lives in the URL fragment so it is not sent to servers or logs.
    return f"{settings.FRONTEND_URL.rstrip('/')}/verify#token={quote(token)}"


def create_verification_token(db: Session, user_id) -> str:
    """Replace every outstanding verification token for the user with a fresh one.

    The caller commits. Only the SHA-256 hash is stored.
    """
    db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user_id))
    raw = generate_random_token()
    db.add(EmailVerificationToken(user_id=user_id, token_hash=hash_token(raw),
                                  expires_at=utcnow() + timedelta(hours=24)))
    return raw
