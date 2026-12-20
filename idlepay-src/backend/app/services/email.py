import json
import logging
import urllib.request
import smtplib
import ssl
from email.message import EmailMessage
from typing import Callable, Protocol

from app.config import settings

logger = logging.getLogger("idlepay.email")


class EmailSender(Protocol):
    def send_verification(self, email: str, verification_url: str) -> None: ...


class DevelopmentEmailSender:
    """Local-only stub. Sends nothing and never logs the address, token or URL.

    Use `python -m app.dev_verify EMAIL` to get a verification link locally.
    """

    def send_verification(self, email: str, verification_url: str) -> None:
        logger.info("Development verification message handled; delivery is not configured.")


class ResendEmailSender:
    """Send verification email through the Resend HTTPS API."""
    def __init__(self) -> None:
        if not settings.RESEND_API_KEY or not settings.RESEND_FROM:
            raise RuntimeError("EMAIL_PROVIDER=resend requires RESEND_API_KEY and RESEND_FROM")

    def send_verification(self, email: str, verification_url: str) -> None:
        payload = json.dumps({
            "from": settings.RESEND_FROM,
            "to": [email],
            "subject": "Confirm your Idlepay email",
            "text": "Open this link within 24 hours, then enter the password you chose to confirm your email:\n\n" + verification_url + "\n\nIf you did not create an Idlepay account, ignore this message.",
        }).encode('utf-8')
        request = urllib.request.Request(
            "https://api.resend.com/emails", data=payload,
            headers={"Authorization": "Bearer " + settings.RESEND_API_KEY, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status >= 300:
                    raise RuntimeError("Resend rejected the email request")
        except Exception:
            logger.error("Verification email delivery failed.")

class SmtpEmailSender:
    """Sends mail through your own SMTP server using only the standard library (set EMAIL_PROVIDER=smtp).

    Delivery failures are logged without the address, token or link and are never shown to the caller, so the
    registration response stays identical whether or not an address exists.
    """

    def __init__(self) -> None:
        missing = [name for name in ("SMTP_HOST", "SMTP_FROM") if not getattr(settings, name)]
        if missing:
            raise RuntimeError(f"EMAIL_PROVIDER=smtp requires {', '.join(missing)}")
        if bool(settings.SMTP_USER) != bool(settings.SMTP_PASSWORD):
            raise RuntimeError("Set both SMTP_USER and SMTP_PASSWORD, or neither")

    def send_verification(self, email: str, verification_url: str) -> None:
        message = EmailMessage()
        message["Subject"] = "Confirm your Idlepay email"
        message["From"] = settings.SMTP_FROM
        message["To"] = email
        message.set_content(
            "Open this link within 24 hours, then enter the password you chose to confirm your email:\n\n"
            f"{verification_url}\n\nIf you didn't create an Idlepay account, you can ignore this message.\n")
        try:
            if settings.SMTP_PORT == 465:  # implicit TLS
                server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10, context=ssl.create_default_context())
            else:
                server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            with server:
                if settings.SMTP_PORT != 465 and settings.SMTP_STARTTLS:
                    server.starttls(context=ssl.create_default_context())
                if settings.SMTP_USER:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(message)
        except Exception:
            logger.error("Verification email delivery failed.")


# Real providers must be added here after review: name -> factory returning an
# EmailSender. Nothing is registered by default, so non-development startup
# fails until a provider is deliberately added and EMAIL_PROVIDER names it.
PROVIDERS: dict[str, Callable[[], EmailSender]] = {"smtp": SmtpEmailSender, "resend": ResendEmailSender}


def build_email_sender(environment: str, provider: str = "") -> EmailSender:
    if environment == "development" and provider in ("", "development"):
        return DevelopmentEmailSender()
    factory = PROVIDERS.get(provider)
    if factory is None:
        raise RuntimeError(
            "No real email sender is configured. Set EMAIL_PROVIDER to a reviewed provider "
            "registered in app/services/email.py (the development sender is development-only)."
        )
    return factory()
