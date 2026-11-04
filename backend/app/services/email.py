"""Outgoing email over SMTP.

Flow: the request handler calls `queue_email` inside its transaction, which
writes an EmailLog row (no body). After the response is sent, `deliver` runs as a
background task, retries a few times, and records the outcome. The message body
(which may hold a temporary password) lives only in memory.
"""

import logging
import smtplib
import ssl
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from html import escape

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import EmailLog

log = logging.getLogger("yuva.email")

# Filled by the "memory" backend; tests read it.
OUTBOX: list[EmailMessage] = []


@dataclass
class OutgoingEmail:
    log_id: uuid.UUID
    message: EmailMessage = field(repr=False)


def _render(template: str, ctx: dict) -> tuple[str, str, str]:
    s = get_settings()
    org = s.organization_name
    if template == "invite":
        subject = f"Your {s.app_name} account"
        text = (
            f"Hello {ctx['full_name']},\n\n"
            f"An account has been created for you at {org}.\n\n"
            f"Employee ID (username): {ctx['employee_code']}\n"
            f"Temporary password: {ctx['temp_password']}\n\n"
            f"Sign in here: {ctx['login_url']}\n\n"
            f"The temporary password works once and expires in {ctx['expires_hours']} hours. "
            "You will be asked to choose your own password when you sign in.\n\n"
            "If you were not expecting this email, please contact HR.\n"
        )
        html = (
            f"<p>Hello {escape(ctx['full_name'])},</p>"
            f"<p>An account has been created for you at {escape(org)}.</p>"
            f"<p><strong>Employee ID (username):</strong> {escape(ctx['employee_code'])}<br>"
            f"<strong>Temporary password:</strong> <code>{escape(ctx['temp_password'])}</code></p>"
            f"<p><a href=\"{escape(ctx['login_url'])}\">Sign in to {escape(s.app_name)}</a></p>"
            f"<p>The temporary password works once and expires in {ctx['expires_hours']} hours. "
            "You will be asked to choose your own password when you sign in.</p>"
            "<p>If you were not expecting this email, please contact HR.</p>"
        )
    elif template == "password_reset":
        subject = f"Reset your {s.app_name} password"
        text = (
            f"Hello {ctx['full_name']},\n\n"
            f"Use this link to set a new password. It expires in {ctx['expires_minutes']} minutes and works once:\n"
            f"{ctx['reset_url']}\n\n"
            "If you did not ask for this, you can ignore this email.\n"
        )
        html = (
            f"<p>Hello {escape(ctx['full_name'])},</p>"
            f"<p><a href=\"{escape(ctx['reset_url'])}\">Set a new password</a>. "
            f"The link expires in {ctx['expires_minutes']} minutes and works once.</p>"
            "<p>If you did not ask for this, you can ignore this email.</p>"
        )
    else:
        raise ValueError(f"unknown email template {template}")
    return subject, text, html


def queue_email(
    db: Session, *, to: str, template: str, context: dict, related_user_id: uuid.UUID | None = None
) -> OutgoingEmail:
    s = get_settings()
    subject, text, html = _render(template, context)
    entry = EmailLog(
        id=uuid.uuid4(), to_address=to, template=template, subject=subject, status="queued", related_user_id=related_user_id
    )
    db.add(entry)
    msg = EmailMessage()
    msg["From"] = s.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return OutgoingEmail(log_id=entry.id, message=msg)


def _send(msg: EmailMessage) -> None:
    s = get_settings()
    if s.email_backend == "memory":
        OUTBOX.append(msg)
        return
    if s.email_backend == "console":
        log.warning("EMAIL (console backend, not sent)\nTo: %s\nSubject: %s\n\n%s", msg["To"], msg["Subject"],
                    msg.get_body(("plain",)).get_content())
        return
    context = ssl.create_default_context()
    if s.smtp_ssl:
        server: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context)
    else:
        server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
    with server:
        if s.smtp_starttls and not s.smtp_ssl:
            server.starttls(context=context)
        if s.smtp_username:
            server.login(s.smtp_username, s.smtp_password or "")
        server.send_message(msg)


def deliver(email: OutgoingEmail) -> None:
    """Background task: send with retries and record the result."""
    s = get_settings()
    error: str | None = None
    attempts = 0
    for attempt in range(1, s.email_max_attempts + 1):
        attempts = attempt
        try:
            _send(email.message)
            error = None
            break
        except Exception as exc:  # noqa: BLE001 - any SMTP/network failure is retried and logged
            error = f"{type(exc).__name__}: {exc}"[:1000]
            log.warning("email send attempt %s failed: %s", attempt, error)
            if attempt < s.email_max_attempts and s.email_backend == "smtp":
                time.sleep(2 ** (attempt - 1))
    with SessionLocal() as db:
        entry = db.get(EmailLog, email.log_id)
        if entry is None:  # the request's transaction rolled back; nothing to record
            return
        entry.attempts = attempts
        if error is None:
            entry.status = "sent"
            entry.sent_at = datetime.now(timezone.utc)
            entry.last_error = None
        else:
            entry.status = "failed"
            entry.last_error = error
        db.commit()
