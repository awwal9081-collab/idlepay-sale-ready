"""Prints fresh random secrets for deploy/.env. Writes nothing; copy the lines yourself."""
import base64
import secrets

print("POSTGRES_PASSWORD=" + secrets.token_urlsafe(24))
print("JWT_SECRET=" + secrets.token_urlsafe(48))
print("REFRESH_GRACE_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode())
print("PAYOUT_DATA_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode())
