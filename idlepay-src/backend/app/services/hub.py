"""In-process fan-out of balance changes to open WebSockets.

This works for a single server process. Running several workers needs a shared channel (for example
Redis pub/sub); until then a worker only notifies sockets connected to itself.
"""
import asyncio
import threading
import uuid

import anyio
from fastapi import WebSocket

from app.config import settings
from app.database import SessionLocal
from app.services.ledger import snapshot


def load_snapshot(user_id: uuid.UUID) -> dict:
    with SessionLocal() as db:
        return snapshot(db, user_id)


class EarningsHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connections: dict[uuid.UUID, set[WebSocket]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def register(self, user_id: uuid.UUID, ws: WebSocket) -> bool:
        with self._lock:
            self._loop = asyncio.get_running_loop()
            sockets = self._connections.setdefault(user_id, set())
            if len(sockets) >= settings.WS_MAX_PER_USER:
                return False
            sockets.add(ws)
            return True

    def unregister(self, user_id: uuid.UUID, ws: WebSocket) -> None:
        with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is not None:
                sockets.discard(ws)
                if not sockets:
                    self._connections.pop(user_id, None)

    def notify(self, user_id: uuid.UUID) -> None:
        """Called from request worker threads after a ledger commit."""
        with self._lock:
            listening = bool(self._connections.get(user_id))
            loop = self._loop
        if listening and loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(self._push(user_id), loop)

    async def _push(self, user_id: uuid.UUID) -> None:
        data = await anyio.to_thread.run_sync(load_snapshot, user_id)
        with self._lock:
            targets = list(self._connections.get(user_id, ()))
        for ws in targets:
            try:
                await ws.send_json({"type": "balance", **data})
            except Exception:
                self.unregister(user_id, ws)


hub = EarningsHub()
