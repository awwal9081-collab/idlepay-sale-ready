import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from app.config import settings
from app.core.clock import utcnow

password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_PASSWORD_HASH = password_hasher.hash("Idlepay-Dummy-Password-Not-A-Real-Account-123!")

def hash_password(password: str) -> str:
    return password_hasher.hash(password)

def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        encoded = DUMMY_PASSWORD_HASH
    try:
        return password_hasher.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False

def generate_random_token() -> str:
    return secrets.token_urlsafe(48)

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def create_access_token(user_id: str) -> str:
    now = utcnow()
    payload = {"sub": str(user_id), "type": "access", "iat": now,
               "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES),
               "jti": secrets.token_hex(16)}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")

def create_admin_setup_token(user_id: str) -> str:
    now = utcnow()
    payload = {"sub": str(user_id), "type": "admin_2fa_setup", "iat": now,
               "exp": now + timedelta(minutes=5), "jti": secrets.token_hex(16)}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")

def decode_typed_token(token: str, expected_type: str) -> dict:
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"],
                         options={"require": ["sub", "type", "exp", "iat", "jti"]})
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Wrong token type")
    uuid.UUID(payload["sub"])
    return payload

def decode_access_token(token: str) -> dict:
    return decode_typed_token(token, "access")

def encrypt_refresh_token(token: str) -> bytes:
    key = settings.refresh_grace_key_bytes
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, token.encode("utf-8"), b"idlepay-refresh-grace-v1")

def decrypt_refresh_token(ciphertext: bytes) -> str:
    key = settings.refresh_grace_key_bytes
    nonce, encrypted = ciphertext[:12], ciphertext[12:]
    return AESGCM(key).decrypt(nonce, encrypted, b"idlepay-refresh-grace-v1").decode("utf-8")


def encrypt_payout_destination(value: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(settings.payout_data_key_bytes).encrypt(nonce, value.encode("utf-8"), b"idlepay-payout-destination-v1")

def decrypt_payout_destination(blob: bytes) -> str:
    return AESGCM(settings.payout_data_key_bytes).decrypt(blob[:12], blob[12:], b"idlepay-payout-destination-v1").decode("utf-8")
