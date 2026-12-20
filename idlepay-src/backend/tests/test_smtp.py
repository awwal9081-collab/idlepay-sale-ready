import json
import logging

import pytest

from app.config import settings
from app.services import email as email_module
from app.services.email import SmtpEmailSender, build_email_sender

URL = "https://app.example.com/verify#token=SECRET-TOKEN-VALUE"


class FakeSMTP:
    instances = []
    fail = False

    def __init__(self, host, port, **kwargs):
        self.host, self.port, self.kwargs, self.calls, self.sent = host, port, kwargs, [], []
        FakeSMTP.instances.append(self)
        if FakeSMTP.fail:
            raise OSError("connection refused")

    def __enter__(self): return self
    def __exit__(self, *exc): return False
    def starttls(self, context=None): self.calls.append("starttls")
    def login(self, user, password): self.calls.append(("login", user))
    def send_message(self, message): self.sent.append(message)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSMTP.instances, FakeSMTP.fail = [], False
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_module.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_FROM", "Idlepay <no-reply@example.com>")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USER", "mailer")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "mail-password")


def test_smtp_sends_link_with_starttls_and_login():
    SmtpEmailSender().send_verification("person@example.com", URL)
    server = FakeSMTP.instances[0]
    assert server.calls == ["starttls", ("login", "mailer")]
    message = server.sent[0]
    assert message["To"] == "person@example.com" and "no-reply@example.com" in message["From"]
    assert URL in message.get_content()


def test_port_465_uses_implicit_tls_without_starttls(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_PORT", 465)
    SmtpEmailSender().send_verification("person@example.com", URL)
    assert "starttls" not in FakeSMTP.instances[0].calls


def test_delivery_failure_is_swallowed_and_logged_without_secrets(caplog):
    FakeSMTP.fail = True
    caplog.set_level(logging.INFO)
    SmtpEmailSender().send_verification("person@example.com", URL)  # must not raise
    assert "delivery failed" in caplog.text
    assert "person@example.com" not in caplog.text and "SECRET-TOKEN-VALUE" not in caplog.text


def test_smtp_requires_host_and_from(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    with pytest.raises(RuntimeError):
        SmtpEmailSender()


def test_smtp_user_and_password_go_together(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    with pytest.raises(RuntimeError):
        SmtpEmailSender()


def test_smtp_is_selectable_outside_development():
    assert isinstance(build_email_sender("production", "smtp"), SmtpEmailSender)


def test_resend_sends_verification_email_with_real_line_breaks(monkeypatch):
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test_key")
    monkeypatch.setattr(settings, "RESEND_FROM", "Idlepay <no-reply@example.com>")

    class Response:
        status = 202
        def __enter__(self): return self
        def __exit__(self, *exc): return False

    captured = []
    def fake_urlopen(request, timeout):
        captured.append((request, timeout))
        return Response()

    monkeypatch.setattr(email_module.urllib.request, "urlopen", fake_urlopen)
    email_module.ResendEmailSender().send_verification("person@example.com", URL)

    request, timeout = captured[0]
    payload = json.loads(request.data.decode("utf-8"))
    assert timeout == 10
    assert request.get_header("Authorization") == "Bearer re_test_key"
    assert payload["to"] == ["person@example.com"]
    assert payload["text"] == (
        "Open this link within 24 hours, then enter the password you chose to confirm your email:\n\n"
        + URL + "\n\nIf you did not create an Idlepay account, ignore this message."
    )
