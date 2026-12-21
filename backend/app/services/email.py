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
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import EmailLog
from app.services import ms_oauth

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
            f"{_button(ctx['login_url'], f'Sign in to {s.app_name}')}"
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
            f"<p>The link below expires in {ctx['expires_minutes']} minutes and works once.</p>"
            f"{_button(ctx['reset_url'], 'Set a new password')}"
            "<p>If you did not ask for this, you can ignore this email.</p>"
        )
    elif (
        template in ONBOARDING_EMAILS
        or template in LEAVE_EMAILS
        or template in PAYROLL_EMAILS
        or template in TRAINING_EMAILS
        or template in ATTENDANCE_EMAILS
        or template in TIMESHEET_EMAILS
        or template in REIMBURSEMENT_EMAILS
    ):
        subject, paragraphs = (
            ONBOARDING_EMAILS.get(template)
            or LEAVE_EMAILS.get(template)
            or PAYROLL_EMAILS.get(template)
            or TRAINING_EMAILS.get(template)
            or ATTENDANCE_EMAILS.get(template)
            or TIMESHEET_EMAILS.get(template)
            or REIMBURSEMENT_EMAILS[template]
        )(ctx, s)
        link = ctx.get("link") or f"{s.frontend_url}/login"
        text = f"Hello {ctx['full_name']},\n\n" + "\n\n".join(paragraphs) + f"\n\nSign in: {link}\n"
        html = f"<p>Hello {escape(ctx['full_name'])},</p>" + "".join(f"<p>{escape(p)}</p>" for p in paragraphs) + _button(
            link, f"Sign in to {s.app_name}")
    else:
        raise ValueError(f"unknown email template {template}")
    return subject, text, _layout(html, s)


# YUVA's look in email: Indigo #454E87 header and button, an orange #FF9E01 strap line, as on yuva-ai.com.
# Tables and inline styles only, so it renders the same in Gmail, Outlook and phone mail apps.
INDIGO, ORANGE, INK, MUTED = "#454e87", "#ff9e01", "#1a1c2e", "#4a4f68"
# The Y from the YUVA logo on a white circle, as in the browser tab and the app's menu (12 Nov 2026).
# Sent inside the email (a CID attachment), so it shows without loading anything from the web.
LOGO_CID = "yuva-logo"
LOGO_PNG = (Path(__file__).resolve().parent.parent / "assets" / "yuva-y-circle-96.png").read_bytes()


def _button(href: str, label: str) -> str:
    return (f'<p style="margin:24px 0"><a href="{escape(href)}" style="display:inline-block;background:{INDIGO};color:#ffffff;'
            f'text-decoration:none;font-weight:600;padding:12px 22px;border-radius:10px">{escape(label)}</a></p>')


def _layout(body: str, s) -> str:
    return (
        '<!doctype html><html><body style="margin:0;padding:0;background:#f6f7fb">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f7fb;padding:24px 12px">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;'
        'border-radius:16px;overflow:hidden;border:1px solid #e4e6ef">'
        f'<tr><td style="background:{INDIGO};padding:18px 28px">'
        f'<img src="cid:{LOGO_CID}" width="32" height="32" alt="YUVA" style="display:inline-block;width:32px;height:32px;'
        f'border:0;vertical-align:middle;border-radius:16px;background:#ffffff">'
        f'<span style="color:#ffffff;font:700 17px Arial,sans-serif;vertical-align:middle;margin-left:10px">{escape(s.app_name)}</span>'
        f'</td></tr><tr><td style="height:4px;background:{ORANGE};font-size:0;line-height:0">&nbsp;</td></tr>'
        f'<tr><td style="padding:24px 28px;font:15px/1.55 Arial,sans-serif;color:{INK}">{body}</td></tr>'
        f'<tr><td style="padding:16px 28px 22px;border-top:1px solid #e4e6ef;font:12.5px/1.5 Arial,sans-serif;color:{MUTED}">'
        f'{escape(s.organization_name)} · This message was sent automatically by {escape(s.app_name)}. For any questions, please contact HR.'
        '</td></tr></table></td></tr></table></body></html>'
    )


ONBOARDING_EMAILS = {
    "onboarding_reminder": lambda c, s: (
        f"Reminder: complete your {s.app_name} onboarding",
        [f"Your joining date is {c['joining']}. Your onboarding isn't finished yet.",
         "Sign in with your Employee ID to add your details and documents, then submit them for HR to review.",
         f"Employee ID: {c['employee_code']}",
         "If your temporary password has expired, ask HR to send you a new invite."],
    ),
    "onboarding_returned": lambda c, s: (
        f"Changes needed in your {s.app_name} onboarding",
        ["HR has reviewed your onboarding and needs a few changes.", f"HR’s note: {c['note']}",
         "Sign in, make the changes and submit again."],
    ),
    "document_requested": lambda c, s: (
        f"Please upload your {c['title']}",
        [f"HR has asked you to upload your {c['title']}.", f"HR’s reason: {c['reason']}",
         "Sign in with your Employee ID, open My profile, then Documents, and upload the file there."],
    ),
    "offer_released": lambda c, s: (
        f"Your offer letter from {s.organization_name}",
        ["HR has verified your details and documents. Your offer letter is attached to this email.",
         "If you accept the offer, sign a copy and upload the signed scanned copy on your onboarding page.",
         "Your account becomes fully active once HR has approved your signed copy."],
    ),
    "offer_signed_returned": lambda c, s: (
        "Please upload your signed offer letter again",
        ["HR couldn’t accept the signed offer letter you uploaded.", f"HR’s note: {c['note']}",
         "Sign in and upload the signed copy again. The offer letter is on your onboarding page."],
    ),
    "exit_letter": lambda c, s: (
        f"Your relieving and experience letters from {s.organization_name}",
        ["Your relieving and experience letter(s) are attached to this email as PDFs.",
         "Please keep them safe. If anything needs correcting, please contact HR."],
    ),
    "resignation_accepted": lambda c, s: (
        f"Resignation accepted — {s.organization_name}",
        [f"Hi {c['full_name']},",
         f"Your resignation has been accepted. Your last working day is {c['last_working_day']}.",
         c["buyout_line"]],
    ),
    "onboarding_completed": lambda c, s: (
        f"Welcome to {s.organization_name}",
        ["HR has verified your onboarding. Your account is now fully active.",
         "Sign in to see your profile and everything else available to you."],
    ),
    "onboarding_manager_new_joiner": lambda c, s: (
        f"New team member: {c['joiner_name']} ({c['joiner_code']})",
        [f"{c['joiner_name']}’s onboarding is complete and they report to you.",
         f"Name: {c['joiner_name']}\n"
         f"Employee ID: {c['joiner_code']}\n"
         f"Designation: {c['designation']}\n"
         f"Department: {c['department']}\n"
         f"Joining date: {c['joining_date']}\n"
         f"Total experience: {c['experience']}"],
    ),
    "onboarding_probation_ending": lambda c, s: (
        f"Probation ending soon: {c['employee_name']} ({c['employee_code']})",
        [f"{c['employee_name']} ({c['employee_code']}) completes their 3-month probation on {c['probation_end']}.",
         f"Joining date: {c['joining_date']}",
         "Please review their progress and confirm their employment."],
    ),
    "invite_reminder": lambda c, s: (
        f"Reminder: your {s.app_name} account is waiting",
        [f"HR sent you an invite to {s.app_name} on {c['invited_on']}. You haven’t signed in yet.",
         f"Employee ID (username): {c['employee_code']}",
         "Use the temporary password from that earlier email. It still works until "
         f"{c['expires_at']}. You will be asked to choose your own password when you sign in.",
         "If you can’t find that email, ask HR to send you a new invite."],
    ),
    "onboarding_docs_purge_warning": lambda c, s: (
        f"Documents for cancelled onboarding {c['employee_name']} ({c['employee_code']}) will be deleted on {c['purge_date']}",
        [f"{c['employee_name']} ({c['employee_code']})’s onboarding was cancelled on {c['cancelled_date']}.",
         f"Reason: {c['reason']}",
         f"Their uploaded documents will be permanently deleted on {c['purge_date']} (7 days after cancellation). "
         "The employee record, Employee ID, cancel reason and audit log will be kept."],
    ),
}


LEAVE_EMAILS = {
    "leave_requested": lambda c, s: (
        f"Leave request: {c['employee_name']}, {c['when']}",
        [f"{c['employee_name']} ({c['employee_code']}) has applied for {c['leave_type']}: {c['when']}, {c['days']}.",
         f"Reason: {c['reason']}", "Sign in to approve or reject it."],
    ),
    "leave_manager_approved": lambda c, s: (
        f"Leave approved by manager: {c['when']}",
        [f"Your manager ({c['reviewer']}) approved your {c['leave_type']} for {c['when']} ({c['days']}).",
         "Your request has been forwarded to HR for final approval.",
         *([f"Manager note: {c['note']}"] if c.get("note") else [])],
    ),
    "leave_waiting_hr": lambda c, s: (
        f"Leave awaiting HR approval: {c['employee_name']}, {c['when']}",
        [f"{c['employee_name']} ({c['employee_code']})'s leave ({c['leave_type']}, {c['when']}) was approved by manager {c['reviewer']}.",
         "Sign in to HR to review and finalize."],
    ),
    "leave_approved": lambda c, s: (
        f"Leave approved: {c['when']}",
        [f"Your {c['leave_type']} for {c['when']} ({c['days']}) has been approved by {c['reviewer']}.",
         *([f"Note: {c['note']}"] if c.get("note") else [])],
    ),
    "leave_rejected": lambda c, s: (
        f"Leave not approved: {c['when']}",
        [f"Your {c['leave_type']} for {c['when']} was not approved by {c['reviewer']}.", f"Reason: {c['note']}"],
    ),
    "leave_cancelled": lambda c, s: (
        f"Leave cancelled: {c['when']}",
        [f"{c['reviewer']} cancelled {c['partial']}your {c['leave_type']} ({c['when']}).",
         *([f"Reason: {c['note']}"] if c.get("note") else [])],
    ),
}


PAYROLL_EMAILS = {
    "payroll_submitted": lambda c, s: (
        f"Payroll ready for verification: {c['month']}",
        [f"HR has submitted the {c['month']} payroll run for Finance verification.",
         "Sign in to Payroll to review and verify it."],
    ),
    "payroll_verified": lambda c, s: (
        f"Payroll waiting for approval: {c['month']}",
        [f"Finance has verified the {c['month']} payroll run.",
         "Sign in to Payroll to review and approve it."],
    ),
    "payroll_approved": lambda c, s: (
        f"Payroll approved for payment: {c['month']}",
        [f"The Director has approved the {c['month']} payroll run.",
         "Sign in to Payroll to download the bank-transfer file and record the payment."],
    ),
    "payroll_returned": lambda c, s: (
        f"Payroll returned to HR: {c['month']}",
        [f"{c['by']} returned the {c['month']} payroll run to HR.",
         f"Note: {c['note']}",
         "Sign in to Payroll to review and resubmit it."],
    ),
    "payroll_reopen_requested": lambda c, s: (
        f"Reopen requested for {c['month']} payroll",
        [f"{c['by']} asked to reopen the {c['month']} payroll run.",
         f"Reason: {c['reason']}",
         "Sign in to Payroll to approve or refuse the request."],
    ),
    "payroll_reopen_approved": lambda c, s: (
        f"Payroll reopen approved: {c['month']}",
        [f"{c['by']} approved reopening the {c['month']} payroll run.",
         "Sign in to Payroll to edit and resubmit it."],
    ),
    "payroll_reopen_refused": lambda c, s: (
        f"Payroll reopen refused: {c['month']}",
        [f"{c['by']} refused reopening the {c['month']} payroll run.",
         f"Note: {c['note']}"],
    ),
    "salary_change_submitted": lambda c, s: (
        f"Pay change waiting for approval: {c['employee_name']}",
        [f"{c['by']} added a salary change for {c['employee_name']} ({c['employee_code']}) effective {c['effective_from']}.",
         "Sign in to Payroll to approve or return it."],
    ),
    "salary_change_approved": lambda c, s: (
        f"Pay change approved: {c['employee_name']}",
        [f"{c['by']} approved the salary change for {c['employee_name']} ({c['employee_code']}) effective {c['effective_from']}."],
    ),
    "salary_change_returned": lambda c, s: (
        f"Pay change returned: {c['employee_name']}",
        [f"{c['by']} returned the salary change for {c['employee_name']} ({c['employee_code']}) effective {c['effective_from']}.",
         f"Note: {c['note']}"],
    ),
    "payslip_ready": lambda c, s: (
        f"Your payslip for {c['month']}" + (" (corrected)" if c.get("corrected") else ""),
        [f"Your payslip for {c['month']} is ready." if not c.get("corrected") else
         f"HR has corrected payroll for {c['month']}. Your updated payslip is ready.",
         "Sign in and open My payslips to view or download it."],
    ),
}

REIMBURSEMENT_EMAILS = {
    "reimbursement_submitted": lambda c, s: (
        f"Reimbursement claim submitted: {c['employee_name']}",
        [f"{c['employee_name']} ({c['employee_code']}) submitted a reimbursement claim for {c['claim_type']} ({c['expense_date']}).",
         "Sign in to review it."],
    ),
    "reimbursement_manager_approved": lambda c, s: (
        f"Reimbursement claim approved by manager: {c['employee_name']}",
        [f"{c['by']} approved {c['employee_name']} ({c['employee_code']})'s reimbursement claim.",
         "Sign in to Finance to verify and arrange payment."],
    ),
    "reimbursement_returned": lambda c, s: (
        f"Reimbursement claim returned: {c['expense_date']}",
        [f"{c['by']} returned your reimbursement claim ({c['claim_type']}).",
         f"Note: {c['note']}",
         "Sign in to fix and resend it."],
    ),
    "reimbursement_rejected": lambda c, s: (
        f"Reimbursement claim not approved: {c['expense_date']}",
        [f"{c['by']} did not approve your reimbursement claim ({c['claim_type']}).",
         f"Note: {c['note']}"],
    ),
    "reimbursement_verified": lambda c, s: (
        f"Reimbursement claim verified: {c['expense_date']}",
        [f"Finance ({c['by']}) verified your reimbursement claim ({c['claim_type']}).",
         f"Payout: {c['payout_info']}."],
    ),
    "reimbursement_paid": lambda c, s: (
        f"Reimbursement paid: {c['expense_date']}",
        [f"Your reimbursement claim ({c['claim_type']}) has been paid."],
    ),
}

TRAINING_EMAILS = {
    "training_assigned": lambda c, s: (
        "New training assigned: " + c["titles"][0] if len(c["titles"]) == 1 else f"{len(c['titles'])} trainings assigned to you",
        [("You have been assigned this training: " if len(c["titles"]) == 1 else "You have been assigned these trainings: ")
         + "; ".join(c["titles"]) + ".",
         f"Please finish it by {c['due']}." if c.get("due") else "There is no due date.",
         "Sign in and open My training to start."],
    ),
    "training_overdue_reminder": lambda c, s: (
        f"Training overdue: {c['title']}",
        [f"Your assigned training ({c['title']}) was due on {c['due_date']}.",
         "Please complete it as soon as possible."],
    ),
    "training_overdue_escalation_manager": lambda c, s: (
        f"Overdue training: {c['employee_name']} — {c['title']}",
        [f"{c['employee_name']} has not completed {c['title']}, which was due on {c['due_date']}."],
    ),
    "training_overdue_escalation_hr": lambda c, s: (
        f"Overdue training escalated: {c['employee_name']} ({c['employee_code']}) — {c['title']}",
        [f"{c['employee_name']} ({c['employee_code']}) has not completed {c['title']} (due {c['due_date']})."],
    ),
    "training_director_escalation": lambda c, s: (
        f"Training non-compliance escalated: {c['employee_name']} ({c['employee_code']}) — {c['title']}",
        [f"HR ({c['by']}) escalated overdue training for {c['employee_name']} ({c['employee_code']}): {c['title']}.",
         f"Note: {c['note']}"],
    ),
}

TIMESHEET_EMAILS = {
    "monthly_timesheet_submitted": lambda c, s: (c["subject"], [c["body"]]),
    "monthly_timesheet_waiting_hr": lambda c, s: (c["subject"], [c["body"]]),
    "monthly_timesheet_returned": lambda c, s: (c["subject"], [c["body"]]),
    "monthly_timesheet_approved": lambda c, s: (c["subject"], [c["body"]]),
    "monthly_timesheet_deadline": lambda c, s: (c["subject"], [c["body"]]),
}

ATTENDANCE_EMAILS = {
    "attendance_request_created": lambda c, s: (
        f"{c['employee_name']} requested {c['kind_label']} ({c['when']})",
        [f"{c['employee_name']} ({c['employee_code']}) requested {c['kind_label']} for {c['when']}.",
         f"Reason: {c['reason']}",
         "Sign in to approve or reject it."],
    ),
    "attendance_request_approved": lambda c, s: (
        f"Your {c['kind_label']} request ({c['when']}) was approved",
        [f"Your {c['kind_label']} request for {c['when']} was approved."],
    ),
    "attendance_request_rejected": lambda c, s: (
        f"Your {c['kind_label']} request ({c['when']}) was not approved",
        [f"Your {c['kind_label']} request for {c['when']} was not approved.",
         f"Reason: {c['note']}"],
    ),
}


def queue_email(
    db: Session, *, to: str, template: str, context: dict, related_user_id: uuid.UUID | None = None,
    attachments: list[tuple[str, bytes]] | None = None,
) -> OutgoingEmail:
    """`attachments`: (filename, PDF bytes) pairs, e.g. the offer letter (19 Nov 2026)."""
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
    msg.get_payload()[1].add_related(LOGO_PNG, maintype="image", subtype="png", cid=f"<{LOGO_CID}>", filename="yuva.png")
    for filename, data in attachments or []:
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=filename)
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
        if s.smtp_auth == "microsoft":
            _microsoft_login(server, s)
        elif s.smtp_username:
            server.login(s.smtp_username, s.smtp_password or "")
        server.send_message(msg)


def _microsoft_login(server: smtplib.SMTP, s) -> None:
    """Sign in to Microsoft 365 with an OAuth token (see app/services/ms_oauth.py)."""
    token = ms_oauth.get_token(s)
    server.ehlo_or_helo_if_needed()

    def answer(challenge: bytes | None = None) -> str:
        # First call: the sign-in string. If Microsoft refuses, it sends a challenge with the
        # reason and expects an empty reply, then fails with 535.
        return ms_oauth.xoauth2(s.smtp_username, token) if challenge is None else ""

    try:
        server.auth("XOAUTH2", answer)
    except smtplib.SMTPAuthenticationError:
        ms_oauth.forget_token()  # the next attempt fetches a fresh token
        raise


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
