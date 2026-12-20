"""Structured authentication event logging.

Each event is one JSON line on the "idlepay.auth" logger. Only the fields below
are ever written. Passwords, tokens, TOTP secrets/codes and full email
addresses are never logged: emails appear only as a masked hint, and callers
pass fixed `reason` strings, never user-supplied text. IP addresses are personal
data under GDPR/CCPA, so apply your approved log-retention policy.
"""
import json
import logging
from typing import Any

logger = logging.getLogger("idlepay.auth")


def email_hint(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}***@{domain}"


def log_event(event: str, outcome: str = "success", *, user_id: Any = None, email: str | None = None,
              ip: str | None = None, reason: str | None = None, scope: str | None = None, ref: str | None = None) -> None:
    record: dict[str, str] = {"event": event, "outcome": outcome}
    if user_id is not None:
        record["user_id"] = str(user_id)
    if email:
        record["email_hint"] = email_hint(email)
    if ip:
        record["ip"] = ip
    if reason:
        record["reason"] = reason
    if scope:
        record["scope"] = scope
    if ref:
        record["ref"] = ref  # opaque identifier such as a payout id; never personal data
    level = logging.INFO if outcome in ("success", "ignored") else logging.WARNING
    logger.log(level, json.dumps(record, sort_keys=True))


def configure_audit_logging() -> None:
    """Make auth events visible without changing the root logger.

    Adds a stream handler only when nothing else is configured; propagation
    stays on so a deployment's own logging configuration still applies.
    """
    logger.setLevel(logging.INFO)
    if not logging.getLogger().handlers and not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(message)s"))
        logger.addHandler(handler)
