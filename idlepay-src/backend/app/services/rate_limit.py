import hashlib
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.core.clock import utcnow
from app.database import SessionLocal
from app.models.auth_token import RateLimitBucket
from app.services.audit import log_event

def identity_key(scope: str, identity: str) -> str:
    return hashlib.sha256(f"{scope}:{identity}".encode("utf-8")).hexdigest()

def enforce_rate_limit(scope: str, identity: str, limit: int, window_seconds: int) -> None:
    """Commit one atomic counter in its own short transaction before continuing.

    PostgreSQL and SQLite both support the ON CONFLICT upsert used here. The
    returned count comes from the write statement, not an ORM read. The counter
    commits even if the caller later rejects the request. Any database failure
    fails closed with HTTP 503.
    """
    now = utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    key = identity_key(scope, identity)
    session = None
    try:
        session = SessionLocal()
        dialect = session.get_bind().dialect.name
        insert_fn = pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
        if insert_fn is None:
            raise RuntimeError(f"Unsupported rate-limit database dialect: {dialect}")
        stmt = insert_fn(RateLimitBucket).values(key=key, count=1, window_start=now)
        expired = RateLimitBucket.window_start < cutoff
        stmt = stmt.on_conflict_do_update(
            index_elements=[RateLimitBucket.key],
            set_={
                "count": case((expired, 1), else_=RateLimitBucket.count + 1),
                "window_start": case((expired, now), else_=RateLimitBucket.window_start),
            },
        ).returning(RateLimitBucket.count)
        with session.begin():
            count = session.execute(stmt).scalar_one()
    except Exception as exc:
        log_event("rate_limit_unavailable", "failure", scope=scope)
        raise HTTPException(status_code=503, detail="Rate limiting temporarily unavailable") from exc
    finally:
        if session is not None:
            session.close()
    if count > limit:
        log_event("rate_limited", "blocked", scope=scope)
        raise HTTPException(status_code=429, detail="Too many requests")
