import uuid
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models.user import User
from app.core.security import decode_access_token, decode_typed_token

bearer = HTTPBearer(auto_error=False)

def _credentials(credentials):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return credentials.credentials

def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_access_token(_credentials(credentials))
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid or inactive user")
    return user

def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required")
    if settings.ADMIN_2FA_REQUIRED and not user.totp_enabled:
        raise HTTPException(status_code=403, detail="Administrator access requires enabled two-factor authentication")
    return user

def require_admin_setup(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                        db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_typed_token(_credentials(credentials), "admin_2fa_setup")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid or expired setup session")
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.role != "admin" or user.totp_enabled:
        raise HTTPException(status_code=403, detail="Setup session is not permitted")
    return user
