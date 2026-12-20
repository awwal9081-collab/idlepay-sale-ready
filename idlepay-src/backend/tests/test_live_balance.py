import threading
from datetime import timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from app.config import settings
from app.core.clock import utcnow
from app.core.money import GB


def usage(user_id, report_id, nbytes):
    now = utcnow()
    return {"report_id": report_id, "user_ref": user_id, "bytes": nbytes,
            "period_start": (now - timedelta(hours=1)).isoformat(), "period_end": now.isoformat()}


def token_of(headers):
    return headers["Authorization"].split(" ", 1)[1]


def receive(ws, seconds=10):
    """Receive one message, failing instead of hanging if nothing arrives."""
    timer = threading.Timer(seconds, ws.close)
    timer.start()
    try:
        return ws.receive_json()
    finally:
        timer.cancel()


def test_socket_sends_balance_then_live_updates(client, auth_headers, partner_key, user_id):
    client.post("/sharing/consent", headers=auth_headers, json={"policy_version": "1.0"})
    with client.websocket_connect("/ws/earnings") as ws:
        ws.send_json({"type": "auth", "token": token_of(auth_headers)})
        first = receive(ws)
        assert first["type"] == "balance" and first["balance_micros"] == 0
        client.post("/partner/usage", headers={"X-Partner-Key": partner_key}, json={"reports": [usage(user_id, "ws1", 2 * GB)]})
        update = receive(ws)
        assert update["balance_micros"] == 200_000 and update["used_today_gb"] == 2.0


def test_socket_rejects_bad_token(client):
    with client.websocket_connect("/ws/earnings") as ws:
        ws.send_json({"type": "auth", "token": "junk"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_socket_rejects_wrong_first_message(client, auth_headers):
    with client.websocket_connect("/ws/earnings") as ws:
        ws.send_json({"type": "hello", "token": token_of(auth_headers)})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_socket_rejects_foreign_origin(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/earnings", headers={"origin": "https://evil.example"}):
            pass


def test_socket_connection_limit_per_user(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "WS_MAX_PER_USER", 1)
    with client.websocket_connect("/ws/earnings") as first:
        first.send_json({"type": "auth", "token": token_of(auth_headers)})
        assert receive(first)["type"] == "balance"
        with client.websocket_connect("/ws/earnings") as second:
            second.send_json({"type": "auth", "token": token_of(auth_headers)})
            with pytest.raises(WebSocketDisconnect):
                second.receive_json()
