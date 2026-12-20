"""Manual administration commands. Never run automatically.

  python -m app.cli create-partner NAME      prints the partner API key ONCE; only its hash is stored
  python -m app.cli deactivate-partner NAME  stops that partner's key from working
"""
import secrets
import sys

from sqlalchemy import select

from app.core.security import hash_token
from app.database import SessionLocal
from app.models.ledger import Partner


def create_partner(name: str) -> str:
    key = "ipk_" + secrets.token_urlsafe(32)
    with SessionLocal() as db:
        if db.scalar(select(Partner).where(Partner.name == name)) is not None:
            raise SystemExit(f"A partner named {name!r} already exists.")
        db.add(Partner(name=name, api_key_hash=hash_token(key)))
        db.commit()
    return key


def deactivate_partner(name: str) -> None:
    with SessionLocal() as db:
        partner = db.scalar(select(Partner).where(Partner.name == name))
        if partner is None:
            raise SystemExit(f"No partner named {name!r}.")
        partner.is_active = False
        db.commit()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[0] not in ("create-partner", "deactivate-partner"):
        print(__doc__, file=sys.stderr)
        return 2
    if args[0] == "create-partner":
        print("Partner API key (shown once, store it securely):")
        print(create_partner(args[1]))
    else:
        deactivate_partner(args[1])
        print("Partner deactivated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
