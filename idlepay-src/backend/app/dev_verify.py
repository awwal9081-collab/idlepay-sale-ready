"""Development-only helper: python -m app.dev_verify EMAIL

Creates a fresh verification link for an existing unverified account and prints
it, so the signup flow can be tested locally without an email provider. It
refuses to run unless ENVIRONMENT=development AND the database is local. It is
never invoked automatically.
"""
import sys

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.config import settings
from app.database import SessionLocal
from app.models.user import User
from app.services.verification import create_verification_token, verification_url

LOCAL_HOSTS = {None, "", "localhost", "127.0.0.1", "::1"}


def refusal_reason() -> str | None:
    if settings.ENVIRONMENT != "development":
        return "Refusing to run: ENVIRONMENT is not 'development'."
    if make_url(settings.DATABASE_URL).host not in LOCAL_HOSTS:
        return "Refusing to run: DATABASE_URL does not point at a local database."
    return None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python -m app.dev_verify EMAIL", file=sys.stderr)
        return 2
    reason = refusal_reason()
    if reason:
        print(reason, file=sys.stderr)
        return 1
    email = args[0].strip().lower()
    session = SessionLocal()
    try:
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            print("No account with that email.", file=sys.stderr)
            return 1
        if user.email_verified:
            print("Account is already verified.")
            return 0
        token = create_verification_token(session, user.id)
        session.commit()
        print(verification_url(token))
        print("Open the link's page in your frontend, or POST the token and the account password to /auth/verify.")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
