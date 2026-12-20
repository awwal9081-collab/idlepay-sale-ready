import asyncio
import uuid

import anyio
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.clock import timestamp
from app.core.dependencies import get_current_user
from app.core.security import decode_access_token
from app.database import SessionLocal, get_db
from app.models.ledger import LedgerEntry
from app.models.user import User
from app.schemas.ledger import LedgerEntryOut, LedgerPageOut, SummaryOut
from app.services.hub import hub, load_snapshot
from app.services.ledger import snapshot

router = APIRouter(tags=["earnings"])


@router.get("/earnings/summary", response_model=SummaryOut)
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return snapshot(db, user.id)


@router.get("/earnings/ledger", response_model=LedgerPageOut)
def ledger(limit: int = Query(50, ge=1, le=200), before_id: int | None = Query(None, ge=1),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(LedgerEntry).where(LedgerEntry.user_id == user.id)
    if before_id is not None:
        query = query.where(LedgerEntry.id < before_id)
    rows = list(db.scalars(query.order_by(LedgerEntry.id.desc()).limit(limit + 1)))
    page = rows[:limit]
    return LedgerPageOut(entries=[LedgerEntryOut(id=r.id, kind=r.kind, amount_micros=r.amount_micros,
                                                 bytes_credited=r.bytes_credited, created_at=r.created_at) for r in page],
                         next_before_id=page[-1].id if len(rows) > limit else None)


def _user_is_active(user_id: uuid.UUID) -> bool:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        return bool(user and user.is_active)


async def _close(ws: WebSocket, code: int) -> None:
    try:
        await ws.close(code=code)
    except Exception:
        pass


@router.websocket("/ws/earnings")
async def earnings_socket(ws: WebSocket):
    """Live balance. The access token is sent as the first message (never in the URL, which would be logged).

    The socket closes when that token expires; the client reconnects with a fresh one.
    """
    origin = ws.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins:
        await ws.close(code=1008)
        return
    await ws.accept()
    user_id: uuid.UUID | None = None
    try:
        try:
            message = await asyncio.wait_for(ws.receive_json(), timeout=5)
            if message.get("type") != "auth":
                raise ValueError("expected auth message")
            payload = decode_access_token(message["token"])
            user_id, expires_at = uuid.UUID(payload["sub"]), float(payload["exp"])
        except Exception:
            await _close(ws, 1008)
            return
        if not await anyio.to_thread.run_sync(_user_is_active, user_id):
            await _close(ws, 1008)
            user_id = None
            return
        if not hub.register(user_id, ws):
            await _close(ws, 1013)
            user_id = None
            return
        await ws.send_json({"type": "balance", **(await anyio.to_thread.run_sync(load_snapshot, user_id))})
        while True:
            remaining = expires_at - timestamp()
            if remaining <= 0:
                await _close(ws, 1008)
                return
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=remaining)
            except asyncio.TimeoutError:
                await _close(ws, 1008)
                return
    except WebSocketDisconnect:
        pass
    finally:
        if user_id is not None:
            hub.unregister(user_id, ws)
